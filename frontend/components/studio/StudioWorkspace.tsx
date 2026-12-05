"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import BrandWordmark from "@/components/BrandWordmark";
import { displayState, type HistoryItem, type SenseDetail, type SensePage, type SenseRow, type Summary } from "./types";

type Filters = { status: string; review_status: string; entry_type: string; usage_tier: string };
const NO_FILTERS: Filters = { status: "", review_status: "", entry_type: "", usage_tier: "" };
const STATUSES = ["draft", "in_review", "approved", "rejected", "deferred", "published"];
const REVIEW_STATUSES = ["unreviewed", "in_review", "needs_correction", "approved", "rejected"];
const ENTRY_TYPES = ["word", "term", "name", "phrase"];
const LABEL: Record<string, string> = {
  draft: "Draft", in_review: "In review", approved: "Approved", rejected: "Rejected", deferred: "Deferred", published: "Published",
  unreviewed: "Unreviewed", needs_correction: "Needs correction",
};

type Failure = { code: string; message: string } | null;

async function call<T>(path: string, init?: RequestInit): Promise<{ ok: true; data: T } | { ok: false; error: NonNullable<Failure> }> {
  try {
    const response = await fetch(path, { ...init, cache: "no-store", credentials: "same-origin", redirect: "error" });
    const body = await response.json().catch(() => null);
    if (response.ok) return { ok: true, data: body as T };
    const error = body?.error;
    return { ok: false, error: { code: String(error?.code ?? "unavailable"), message: String(error?.message ?? "The review service is unavailable. Try again shortly.") } };
  } catch {
    return { ok: false, error: { code: "unavailable", message: "The review service could not be reached." } };
  }
}

function params(filters: Filters, cursor?: string | null) {
  const query = new URLSearchParams({ limit: "50" });
  for (const [name, value] of Object.entries(filters)) if (value) query.set(name, value);
  if (cursor) query.set("cursor", cursor);
  return query.toString();
}

function StateBadge({ row }: { row: Pick<SenseRow, "status" | "review_status" | "approval_currency"> }) {
  const state = displayState(row);
  return <span className={`studio-badge studio-badge-${state.key}`}><span aria-hidden="true">{state.icon}</span> {state.label}</span>;
}

export default function StudioWorkspace() {
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [draft, setDraft] = useState("");
  const [applied, setApplied] = useState("");
  const [items, setItems] = useState<SenseRow[]>([]);
  const [next, setNext] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [listError, setListError] = useState<Failure>(null);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState<SenseDetail | null>(null);
  const [history, setHistory] = useState<HistoryItem[] | null>(null);
  const [detailError, setDetailError] = useState<Failure>(null);
  const [pane, setPane] = useState<"list" | "detail">("list");
  const [ended, setEnded] = useState(false);
  const listRequest = useRef(0);
  const detailRequest = useRef(0);
  const searchRef = useRef<HTMLInputElement>(null);
  const backRef = useRef<HTMLButtonElement>(null);
  const rowRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  const endSession = useCallback(() => {
    // Nothing from the owner's data stays in this page once the session is over.
    setItems([]); setNext(null); setDetail(null); setHistory(null); setSummary(null); setSelected(null); setEnded(true);
  }, []);

  const load = useCallback(async (reset: boolean, cursor: string | null) => {
    const id = ++listRequest.current;
    setLoading(true);
    setListError(null);
    const result = applied
      ? await call<SensePage>(`/studio/api/senses/search?${params(filters, cursor)}`, {
          method: "POST", headers: { "content-type": "application/json", "x-studio-request": "1" }, body: JSON.stringify({ q: applied }),
        })
      : await call<SensePage>(`/studio/api/senses?${params(filters, cursor)}`);
    if (id !== listRequest.current) return; // a newer request replaced this one
    setLoading(false);
    if (!result.ok) {
      if (result.error.code === "session_expired") return endSession();
      return setListError(result.error);
    }
    setItems((current) => (reset ? result.data.items : [...current, ...result.data.items]));
    setNext(result.data.next_cursor);
  }, [applied, filters, endSession]);

  useEffect(() => {
    const frame = requestAnimationFrame(() => void load(true, null));
    return () => cancelAnimationFrame(frame);
  }, [load]);

  useEffect(() => {
    let live = true;
    void call<Summary>("/studio/api/summary").then((result) => {
      if (!live) return;
      if (result.ok) setSummary(result.data);
      else if (result.error.code === "session_expired") endSession();
    });
    return () => { live = false; };
  }, [endSession]);

  // A page restored from the back-forward cache after sign-out must not show private data.
  useEffect(() => {
    const restored = (event: PageTransitionEvent) => { if (event.persisted) { endSession(); window.location.reload(); } };
    window.addEventListener("pageshow", restored);
    return () => window.removeEventListener("pageshow", restored);
  }, [endSession]);

  async function open(id: string) {
    const request = ++detailRequest.current;
    setSelected(id); setPane("detail"); setDetail(null); setHistory(null); setDetailError(null);
    const [one, past] = await Promise.all([
      call<SenseDetail>(`/studio/api/senses/${id}`), call<{ items: HistoryItem[] }>(`/studio/api/senses/${id}/history`),
    ]);
    if (request !== detailRequest.current) return;
    if (!one.ok) {
      if (one.error.code === "session_expired") return endSession();
      return setDetailError(one.error);
    }
    setDetail(one.data);
    setHistory(past.ok ? past.data.items : []);
    backRef.current?.focus();
  }

  function closeDetail() {
    setPane("list");
    const id = selected;
    requestAnimationFrame(() => { if (id) rowRefs.current[id]?.focus(); });
  }

  async function signOut() {
    await call("/studio/logout", { method: "POST", headers: { "x-studio-request": "1" } });
    endSession();
    window.location.replace("/studio/signed-out");
  }

  function submitSearch(event: React.FormEvent) {
    event.preventDefault();
    const text = draft.normalize("NFC").trim().replace(/\s+/g, " ");
    if (text.length === 1) { setListError({ code: "invalid_request", message: "Type at least two characters to search." }); return; }
    setApplied(text);
  }

  const count = `${items.length}${next ? "+" : ""} ${items.length === 1 ? "sense" : "senses"}`;

  if (ended) {
    return (
      <main className="studio-plain" role="alert">
        <BrandWordmark />
        <h1>Session ended</h1>
        <p>Your session has ended, and nothing from it remains on this page.</p>
        <p><a className="studio-button" href="/studio/login">Sign in again</a></p>
      </main>
    );
  }

  return (
    <div className="studio-shell" data-pane={pane}>
      <header className="studio-header">
        <BrandWordmark />
        <span className="studio-title">Owner review<span className="studio-private"> (private)</span></span>
        <button type="button" className="studio-button studio-signout" onClick={signOut}>Sign out</button>
      </header>
      <div className="studio-body">
       <div className="studio-grid">
        <aside className="studio-pane studio-filters" aria-label="Search and filters">
          <form role="search" onSubmit={submitSearch} className="studio-search">
            <label htmlFor="studio-q">Search headwords, definitions and Zomi</label>
            <div className="studio-search-row">
              <input id="studio-q" ref={searchRef} type="search" value={draft} onChange={(e) => setDraft(e.target.value)} autoComplete="off" spellCheck={false} maxLength={100} />
              <button type="submit" className="studio-button">Search</button>
            </div>
            {applied ? (
              <p className="studio-hint">Showing results for the search.{" "}
                <button type="button" className="studio-link" onClick={() => { setApplied(""); setDraft(""); }}>Clear search</button></p>
            ) : null}
          </form>
          <details className="studio-filter-drawer" open>
            <summary>Filters</summary>
            <label>Status
              <select value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
                <option value="">Any</option>{STATUSES.map((s) => <option key={s} value={s}>{LABEL[s]}</option>)}
              </select></label>
            <label>Review status
              <select value={filters.review_status} onChange={(e) => setFilters({ ...filters, review_status: e.target.value })}>
                <option value="">Any</option>{REVIEW_STATUSES.map((s) => <option key={s} value={s}>{LABEL[s]}</option>)}
              </select></label>
            <label>Entry type
              <select value={filters.entry_type} onChange={(e) => setFilters({ ...filters, entry_type: e.target.value })}>
                <option value="">Any</option>{ENTRY_TYPES.map((s) => <option key={s} value={s}>{s}</option>)}
              </select></label>
            <label>Usage tier
              <input value={filters.usage_tier} maxLength={2} onChange={(e) => setFilters({ ...filters, usage_tier: e.target.value.toUpperCase() })} />
            </label>
            <button type="button" className="studio-link" onClick={() => setFilters(NO_FILTERS)}>Clear filters</button>
          </details>
          {summary ? (
            <section aria-label="Progress" className="studio-progress">
              <h2>Progress</h2>
              <p>{summary.senses.toLocaleString()} senses in {summary.entries.toLocaleString()} entries</p>
              <ul>{Object.entries(summary.senses_by_status).map(([name, n]) => <li key={name}>{LABEL[name] ?? name}: {n.toLocaleString()}</li>)}</ul>
            </section>
          ) : null}
        </aside>

        <section className="studio-pane studio-list" aria-label="Senses">
          <p className="studio-count" aria-live="polite">{loading && items.length === 0 ? "Loading…" : count}</p>
          {listError ? <p role="alert" className="studio-error">{listError.message}</p> : null}
          <ul className="studio-rows">
            {items.map((row) => (
              <li key={row.id}>
                <button type="button" ref={(el) => { rowRefs.current[row.id] = el; }} className="studio-row" aria-current={row.id === selected ? "true" : undefined} onClick={() => void open(row.id)}>
                  <span className="studio-row-id">{row.id}</span>
                  <span className="studio-row-head">{row.headword}{row.part_of_speech ? <span className="studio-pos"> ({row.part_of_speech})</span> : null}</span>
                  <StateBadge row={row} />
                </button>
              </li>
            ))}
          </ul>
          {!loading && items.length === 0 && !listError ? <p className="studio-empty">No senses match.</p> : null}
          {next ? <button type="button" className="studio-button studio-more" disabled={loading} onClick={() => void load(false, next)}>{loading ? "Loading…" : "Load more"}</button> : null}
        </section>

        <section className="studio-pane studio-detail" aria-label="Sense detail">
          <button type="button" ref={backRef} className="studio-link studio-back" onClick={closeDetail}>← Back to list</button>
          {detailError ? <p role="alert" className="studio-error">{detailError.message}</p> : null}
          {!selected && !detailError ? <p className="studio-empty">Choose a sense to see it here.</p> : null}
          {selected && !detail && !detailError ? <p>Loading…</p> : null}
          {detail ? <Detail detail={detail} history={history} /> : null}
        </section>
       </div>
      </div>
    </div>
  );
}

function Detail({ detail, history }: { detail: SenseDetail; history: HistoryItem[] | null }) {
  return (
    <article className="studio-article">
      <h2><span lang="ctd">{detail.headword}</span>{detail.part_of_speech ? <span className="studio-pos"> ({detail.part_of_speech})</span> : null}</h2>
      <p><StateBadge row={detail} /> <span className="studio-meta">{detail.id} · {detail.entry_id} · version {detail.row_version}</span></p>
      {detail.approval_currency === "stale" ? <p className="studio-note" role="note">An earlier approval no longer matches the current content.</p> : null}
      <dl className="studio-fields">
        <dt>English</dt><dd lang="en">{detail.definition_en ?? "—"}</dd>
        <dt>Zomi</dt><dd lang="ctd">{detail.zomi || "—"}</dd>
        {detail.explanation_ctd ? <><dt>Zomi explanation</dt><dd lang="ctd">{detail.explanation_ctd}</dd></> : null}
        <dt>Usage tier</dt><dd>{detail.usage_tier ?? "—"}</dd>
        <dt>Domain</dt><dd>{detail.domain ?? "—"}</dd>
        <dt>Source</dt><dd>{detail.source_title ?? detail.source_id}</dd>
      </dl>
      {detail.equivalents.length ? (<section><h3>Equivalents</h3><ul>{detail.equivalents.map((e) => <li key={`${e.language}${e.position}`}><span className="studio-meta">{e.language} · {e.kind}</span> <span lang={e.language === "ctd" ? "ctd" : undefined}>{e.text}</span></li>)}</ul></section>) : null}
      {detail.examples.length ? (<section><h3>Examples</h3><ul>{detail.examples.map((x) => <li key={`${x.kind}${x.position}`}>{x.english ? <span lang="en">{x.english}</span> : null}{x.ctd ? <span lang="ctd"> {x.ctd}</span> : null}</li>)}</ul></section>) : null}
      <section><h3>Rights</h3>
        <p className="studio-meta">{Object.entries(detail.rights).map(([k, v]) => `${k}: ${v}`).join(" · ") || "No rights status recorded."}</p>
        <p className="studio-note">{detail.rights_notice}</p></section>
      <section><h3>History</h3>
        {history === null ? <p>Loading…</p> : history.length === 0 ? <p className="studio-empty">No decisions or revisions yet.</p> : (
          <ol className="studio-history">{history.map((h, i) => <li key={i}><span className="studio-meta">{h.at ? new Date(h.at).toLocaleString() : "imported"}</span> {h.kind === "audit" && typeof h.detail.action === "string" ? h.detail.action.replace(/^dictionary\./, "").replace(/_/g, " ") : h.kind}{typeof h.detail.decision === "string" ? ` · ${h.detail.decision}` : ""}{typeof h.detail.actor_code === "string" ? ` · ${h.detail.actor_code}` : ""}</li>)}</ol>)}
      </section>
    </article>
  );
}
