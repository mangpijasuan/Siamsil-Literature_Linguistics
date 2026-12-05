"use client";
import { useState, useEffect, useRef } from "react";
import Link from "next/link";
import type { DictionaryEntry, TranslateMatch } from "@/lib/api";
import { getDictionaryEntry, suggestDictionaryWords, suggestZomiWords } from "@/lib/api";
import { pushHistory, useRecentSearches, useSavedWords } from "@/lib/localData";
import { IconSwap } from "@/components/Icons";
import { useWordCompletions } from "@/lib/useWordCompletions";
import { completeTrailingWord, completionPrefix, usefulCompletions } from "@/lib/wordComplete";

const EXAMPLE_WORDS = ["water", "house", "mother", "eat", "love"];
// Completion follows the search direction: English headwords, or Zomi words as Zomi writers use them.
const completeEnglish = (prefix: string) =>
  suggestDictionaryWords(prefix).then((data) => data.results.map((item) => item.source_word));
const completeZomi = (prefix: string) => suggestZomiWords(prefix).then((data) => data.words.map((item) => item.word));
const LETTERS = ["A","B","C","D","E","F","G","H","I","J","K","L","M","N","O","P","Q","R","S","T","U","V","W","X","Y","Z"];

function IconSearch() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>
    </svg>
  );
}
function IconBookmark({ filled }: { filled?: boolean }) {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill={filled ? "currentColor" : "none"} stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/>
    </svg>
  );
}
function IconVerified() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>
    </svg>
  );
}
function IconClose() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round">
      <line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>
    </svg>
  );
}

type Props = {
  entries: DictionaryEntry[];
  query: string;
  activeLetter: string;
  direction: "en-ctd" | "ctd-en";
  letters: Array<{ letter: string; count: number }>;
  error: string | null;
};

export default function DictionaryShell({ entries, query, activeLetter, direction, letters, error }: Props) {
  const [selected, setSelected] = useState<DictionaryEntry | null>(entries[0] ?? null);
  const [detailOpen, setDetailOpen] = useState(false);
  const [exampleState, setExampleState] = useState<{ entryId: number; items: TranslateMatch[] } | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const alphabetRef = useRef<HTMLElement>(null);
  const mobileAlphabetRef = useRef<HTMLElement>(null);
  const { isSaved, toggle } = useSavedWords();
  const recent = useRecentSearches("dictionary");
  const letterSet = new Set(letters.map((item) => item.letter));
  const hasLetter = (letter: string) => letter === "All" || letters.length === 0 || letterSet.has(letter);
  const selectedId = selected?.id;
  const examples = exampleState && exampleState.entryId === selectedId ? exampleState.items : [];
  const [typed, setTyped] = useState(query);
  const typedPrefix = completionPrefix(typed);
  const completions = usefulCompletions(
    useWordCompletions(typedPrefix, direction === "ctd-en" ? completeZomi : completeEnglish),
    typedPrefix ?? "",
  );

  useEffect(() => {
    if (!selectedId) return;
    let cancelled = false;
    getDictionaryEntry(selectedId)
      .then((entry) => {
        if (!cancelled) {
          setSelected((current) => (current && current.id === entry.id ? { ...current, ...entry } : current));
          setExampleState({ entryId: entry.id, items: entry.examples ?? [] });
        }
      })
      .catch(() => {
        if (!cancelled) setExampleState({ entryId: selectedId, items: [] });
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  useEffect(() => {
    if (query) pushHistory("dictionary", query);
  }, [query]);

  useEffect(() => {
    const rail = alphabetRef.current;
    const active = rail?.querySelector<HTMLElement>('[aria-current="true"]');
    if (rail && active && rail.clientHeight > 0) {
      const position = active.getBoundingClientRect().top - rail.getBoundingClientRect().top + rail.scrollTop;
      if (position < rail.scrollTop || position + active.offsetHeight > rail.scrollTop + rail.clientHeight) {
        rail.scrollTop = Math.max(0, position - rail.clientHeight / 2 + active.offsetHeight / 2);
      }
    }
    const strip = mobileAlphabetRef.current;
    const current = strip?.querySelector<HTMLElement>('[aria-current="true"]');
    if (strip && current && strip.clientWidth > 0) {
      const position = current.getBoundingClientRect().left - strip.getBoundingClientRect().left + strip.scrollLeft;
      if (position < strip.scrollLeft || position + current.offsetWidth > strip.scrollLeft + strip.clientWidth) {
        strip.scrollLeft = Math.max(0, position - strip.clientWidth / 2 + current.offsetWidth / 2);
      }
    }
  }, [activeLetter]);

  useEffect(() => {
    const handler = (e: KeyboardEvent) => { if (e.key === "Escape") setDetailOpen(false); };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  function selectEntry(entry: DictionaryEntry) {
    setSelected(entry);
    setDetailOpen(true);
  }

  function hrefFor(next: { letter?: string; dir?: string; q?: string }) {
    const params = new URLSearchParams();
    const qValue = next.q ?? query;
    const letterValue = next.letter ?? (activeLetter !== "All" ? activeLetter : "");
    const dirValue = next.dir ?? direction;
    if (qValue) params.set("q", qValue);
    if (letterValue && letterValue !== "All") params.set("letter", letterValue);
    if (dirValue === "ctd-en") params.set("dir", "ctd-en");
    const qs = params.toString();
    return qs ? `/zomidictionary?${qs}` : "/zomidictionary";
  }

  const showEmpty = !error && !query && activeLetter === "All" && entries.length === 0;
  const showNoResults = !error && (query || activeLetter !== "All") && entries.length === 0;

  return (
    <div className="dict-root">
      {/* ── Page header ── */}
      <div className="dict-header">
        <h1 className="font-playfair dict-h1">Zomi Dictionary</h1>

        <Link
          href={hrefFor({ dir: direction === "en-ctd" ? "ctd-en" : "en-ctd" })}
          className="tr-langs dict-langs"
          aria-label={direction === "en-ctd" ? "English to Zomi. Switch to Zomi to English" : "Zomi to English. Switch to English to Zomi"}
        >
          <span className="dict-active-language">{direction === "en-ctd" ? "English" : "Zomi"}</span>
          <span className="dict-swap-icon" aria-hidden="true"><IconSwap /></span>
          <span>{direction === "en-ctd" ? "Zomi" : "English"}</span>
        </Link>
        <p className="dict-direction-note">{direction === "en-ctd" ? "English → Zomi" : "Zomi → English"} · Bidirectional lookup · <span>ISO 639-3: ctd</span></p>

        <div className="dict-search-row">
          <form action="/zomidictionary" method="GET" className="dict-search-form" role="search" aria-label="Dictionary lookup">
            <span className="dict-search-icon"><IconSearch /></span>
            <input
              name="q"
              id="dictionary-query"
              type="search"
              defaultValue={query}
              placeholder="Search English or Zomi…"
              aria-label={direction === "en-ctd" ? "Search English headwords" : "Search Zomi words"}
              className="dict-search-input"
              list="dict-word-completions"
              autoComplete="off"
              lang={direction === "ctd-en" ? "ctd" : "en"}
              onChange={(event) => setTyped(event.target.value)}
            />
            <datalist id="dict-word-completions">
              {completions.map((word) => (
                <option key={word} value={completeTrailingWord(typed, word).trimEnd()} />
              ))}
            </datalist>
            {direction === "ctd-en" && <input type="hidden" name="dir" value="ctd-en" />}
            {activeLetter !== "All" && <input type="hidden" name="letter" value={activeLetter} />}
            {query && (
              <Link href={hrefFor({ q: "", letter: "All" })} className="dict-search-clear" aria-label="Clear search">
                <IconClose />
              </Link>
            )}
            <button type="submit" className="dict-primary-submit">Search</button>
          </form>

        </div>
      </div>

      {/* ── Three-column body ── */}
      <div className="dict-body">

        {/* ── Word list ── */}
        <div className="dict-list-col" ref={listRef}>
          {/* Alphabet strip (horizontal on mobile, hidden on desktop — replaced by A-Z rail) */}
          <nav className="alpha-strip dict-alpha-strip-mobile" ref={mobileAlphabetRef} aria-label="English headword index">
            {["All", ...LETTERS].map(l => hasLetter(l) ? (
              <Link key={l} href={hrefFor({ letter: l })} aria-current={activeLetter === l ? "true" : undefined} className={`alpha-chip${activeLetter === l ? " active" : ""}`}>{l}</Link>
            ) : <span key={l} className="alpha-chip dict-letter-unavailable" aria-disabled="true" title={`No English headwords for ${l}`}>{l}</span>)}
          </nav>

          {error && (
            <div className="dict-error">{error}</div>
          )}

          {showEmpty && (
            <div className="dict-empty">
              <div className="dict-empty-icon">
                <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="var(--gray2)" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>
                </svg>
              </div>
              <p className="font-playfair" style={{ fontSize: 16, fontWeight: 700, color: "var(--ds-ink)", marginBottom: 4 }}>Search the Zomi Dictionary</p>
              <p style={{ fontSize: 13, color: "var(--gray)" }}>Type a word above or tap a letter</p>
              {recent.length > 0 && (
                <div className="dict-suggest-group">
                  <div className="word-section-label">Recent</div>
                  <div className="dict-suggestions">
                    {recent.map((word) => (
                      <Link key={word} href={hrefFor({ q: word, letter: "All" })} className="dict-suggestion">{word}</Link>
                    ))}
                  </div>
                </div>
              )}
              <div className="dict-suggest-group">
                <div className="word-section-label">{direction === "ctd-en" ? "Try English" : "Try"}</div>
                <div className="dict-suggestions">
                  {EXAMPLE_WORDS.map((word) => (
                    <Link key={word} href={hrefFor({ q: word, letter: "All", dir: "en-ctd" })} className="dict-suggestion">{word}</Link>
                  ))}
                </div>
              </div>
            </div>
          )}

          {showNoResults && (
            <div className="dict-empty">
              <p className="font-playfair" style={{ fontSize: 16, fontWeight: 700, color: "var(--ds-ink)" }}>No results for &ldquo;{query || activeLetter}&rdquo;</p>
              <p style={{ fontSize: 13, color: "var(--gray)" }}>
                {direction === "en-ctd" ? "Try searching from Zomi instead, or check the spelling." : "Try searching from English instead, or check the spelling."}
              </p>
              <div className="dict-suggestions">
                <Link href={hrefFor({ dir: direction === "en-ctd" ? "ctd-en" : "en-ctd" })} className="dict-suggestion">
                  {direction === "en-ctd" ? "Search Zomi → English" : "Search English → Zomi"}
                </Link>
                {query && (
                  <Link href={`/zomitranslate?q=${encodeURIComponent(query)}`} className="dict-suggestion">Try Translate</Link>
                )}
                <Link href="/zomidictionary" className="dict-suggestion">Clear search</Link>
              </div>
            </div>
          )}

          {entries.length > 0 && (
            <>
              <div className="word-section-label" style={{ padding: "14px 20px 6px" }}>
                {query ? `${entries.length} results` : `${activeLetter} — ${entries.length} entries`}
              </div>
              {entries.map((entry) => (
                <button
                  key={entry.id}
                  type="button"
                  className={`word-item dict-word-btn${selected?.id === entry.id ? " featured" : ""}`}
                  onClick={() => selectEntry(entry)}
                  aria-pressed={selected?.id === entry.id}
                >
                  <div style={{ flex: 1, minWidth: 0, textAlign: "left" }}>
                    <div className="font-playfair" style={{ fontSize: 17, fontWeight: 700, color: "var(--ds-ink)", lineHeight: 1.2 }}>{entry.english}</div>
                    {entry.zomi && <div lang="ctd" style={{ fontSize: 14.5, color: "var(--ds-link)", fontStyle: "italic", marginTop: 2 }}>{entry.zomi}</div>}
                    {entry.definition && entry.definition !== entry.zomi && (
                      <div style={{ fontSize: 13.5, color: "var(--gray)", marginTop: 3, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", maxWidth: "100%" }}>
                        {entry.definition}
                      </div>
                    )}
                  </div>
                  <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end", gap: 3, flexShrink: 0 }}>
                    {entry.part_of_speech && (
                      <span className="badge badge-cream">{entry.part_of_speech}</span>
                    )}
                    {entry.verified && !entry.flagged && (
                      <span className="dict-list-verified" aria-label="Verified entry"><IconVerified /></span>
                    )}
                  </div>
                </button>
              ))}
            </>
          )}
        </div>

        {/* ── A–Z index rail (desktop only) ── */}
        <nav className="dict-az-rail" ref={alphabetRef} aria-label="English headword index">
          {["All", ...LETTERS].map(l => {
            return hasLetter(l) ? (
              <Link
                key={l}
                href={hrefFor({ letter: l })}
                className={`dict-az-letter${activeLetter === l ? " active" : ""}`}
                title={l === "All" ? "All English headwords" : `English headwords beginning with ${l}`}
                aria-current={activeLetter === l ? "true" : undefined}
              >{l}</Link>
            ) : <span key={l} className="dict-az-letter dim" aria-disabled="true" title={`No English headwords for ${l}`}>{l}</span>;
          })}
        </nav>

        {/* ── Detail panel (desktop sticky, mobile modal) ── */}
        <>
          {/* Mobile backdrop */}
          <div
            className={`dict-detail-backdrop${detailOpen ? " visible" : ""}`}
            onClick={() => setDetailOpen(false)}
          />
          <aside className={`dict-detail${detailOpen ? " mobile-open" : ""}`} aria-label="Dictionary entry and reference guide">
            {selected ? (
              <>
                {/* Mobile close */}
                <button
                  type="button"
                  className="dict-detail-close"
                  onClick={() => setDetailOpen(false)}
                  aria-label="Close"
                >
                  <IconClose />
                </button>

                {/* Word + POS row */}
                <div className="dict-detail-top">
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <p className="dict-entry-kicker">ENGLISH HEADWORD</p>
                    <h2 className="font-playfair dict-detail-word">{selected.english}</h2>
                    {selected.pronunciation && <p className="dict-entry-pronunciation">Pronunciation: {selected.pronunciation}</p>}
                  </div>
                  <button
                    type="button"
                    className={`dict-save-btn${isSaved(selected.id) ? " saved" : ""}`}
                    onClick={() => toggle({
                      id: selected.id,
                      english: selected.english,
                      zomi: selected.zomi ?? null,
                    })}
                    aria-label={isSaved(selected.id) ? "Unsave" : "Save word"}
                    aria-pressed={isSaved(selected.id)}
                    title={isSaved(selected.id) ? "Saved on this device" : "Save word on this device"}
                  >
                    <IconBookmark filled={isSaved(selected.id)} />
                  </button>
                </div>

                {/* Tags row */}
                <div className="dict-detail-tags">
                  {(selected.part_of_speech_full || selected.part_of_speech) && (
                    <span className="badge badge-navy">{selected.part_of_speech_full || selected.part_of_speech}</span>
                  )}
                  {selected.domain && (
                    <span className="badge badge-cream">{selected.domain}</span>
                  )}
                  {selected.verified && !selected.flagged && (
                    <span className="badge dict-verified-badge">
                      <IconVerified /> Verified
                    </span>
                  )}
                  {selected.flagged && (
                    <span className="badge dict-review-badge">Needs review</span>
                  )}
                  {!selected.verified && !selected.flagged && (
                    <span className="badge badge-cream">Unreviewed</span>
                  )}
                </div>
                <div className="dict-entry-language"><span>Zomi lookup · ISO 639-3 <code>ctd</code></span>{selected.dialect && <span>Dialect: {selected.dialect}</span>}{selected.version && <span>Version: {selected.version}</span>}</div>

                {/* Definition */}
                {(selected.zomi || selected.definition) && (
                  <div className="dict-detail-section">
                    <h3 className="dict-detail-label">Meaning / definition</h3>
                    {selected.zomi && selected.definition && selected.definition !== selected.zomi ? (
                      <>
                        <p className="dict-detail-zomi" lang="ctd" style={{ marginBottom: 8 }}>{selected.zomi}</p>
                        <p className="dict-detail-def">{selected.definition}</p>
                      </>
                    ) : (
                      <p className="dict-detail-def" lang={selected.zomi && (!selected.definition || selected.definition === selected.zomi) ? "ctd" : undefined}>{selected.definition || selected.zomi}</p>
                    )}
                  </div>
                )}

                {selected.usage_notes && <section className="dict-detail-section"><h3 className="dict-detail-label">Usage notes</h3><p className="dict-detail-def">{selected.usage_notes}</p></section>}

                {selected.suggested_correction && (
                  <div className="dict-detail-section">
                    <h3 className="dict-detail-label">Suggested correction · not an adopted correction</h3>
                    <p className="dict-detail-source">{selected.suggested_correction}</p>
                  </div>
                )}

                {examples.length > 0 && (
                  <div className="dict-detail-section">
                    <h3 className="dict-detail-label">Example sentences</h3>
                    {examples.map((example, index) => (
                      <blockquote key={`${example.english}-${index}`} className="dict-detail-quote" style={{ marginBottom: 8 }}>
                        <div>{example.english}</div>
                        <div lang="ctd" style={{ marginTop: 4 }}>{example.zomi}</div>
                        <div style={{ marginTop: 6, fontSize: 12, fontStyle: "normal", color: "var(--gray)" }}>
                          {example.label ?? (example.flagged ? "Needs review" : example.verified ? "Verified example" : "Unreviewed example")} · Source: {example.source}{example.reference ? ` · ${example.reference}` : ""}
                        </div>
                      </blockquote>
                    ))}
                  </div>
                )}

                {/* Source */}
                <section className="dict-detail-section dict-source-panel">
                  <h3 className="dict-detail-label">Source & provenance</h3>
                  <dl><div><dt>Source</dt><dd>{selected.source || "Not provided"}</dd></div>{selected.source_reference && <div><dt>Reference</dt><dd>{selected.source_reference}</dd></div>}<div><dt>Review status</dt><dd>{selected.flagged ? "Needs review" : selected.verified ? "Verified" : "Unreviewed"}</dd></div></dl>
                  <Link href="/resources">About our sources →</Link>
                </section>
                <div className="dict-entry-actions"><Link href={`/zomitranslate?q=${encodeURIComponent(selected.english)}`}>Explore translation →</Link><Link href="/workspace">Saved words →</Link></div>
              </>
            ) : (
              <div className="dict-detail-empty">
                <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="var(--gray2)" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/><polyline points="10 9 9 9 8 9"/>
                </svg>
                <div className="dict-reference-guide"><p className="dict-entry-kicker">DICTIONARY REFERENCE</p><h2>Explore a full entry</h2><p>Select a result or browse the English headword index to read the meaning, usage and source information.</p><ul><li><strong>Headword & meaning</strong><span>English and Zomi, with part of speech when available.</span></li><li><strong>Source & review status</strong><span>Verified and unreviewed entries are distinguished.</span></li><li><strong>Save for later</strong><span>Keep words on this device in Workspace.</span></li></ul><Link href="/resources">Learn about dictionary sources →</Link></div>
              </div>
            )}
          </aside>
        </>
      </div>
    </div>
  );
}
