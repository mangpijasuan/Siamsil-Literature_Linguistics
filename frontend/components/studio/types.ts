export type SenseRow = {
  id: string; entry_id: string; headword: string; part_of_speech: string | null; entry_type: string; source_id: string;
  definition_en: string | null; zomi: string; usage_tier: string | null; domain: string | null; status: string;
  review_status: string; row_version: number; content_hash: string; approval_currency: "none" | "current" | "stale" | "unrecorded";
};
export type SensePage = { items: SenseRow[]; next_cursor: string | null };
export type SenseDetail = SenseRow & {
  explanation_ctd: string | null; sense_number: number | null; equivalents: { language: string; kind: string; position: number; text: string }[];
  examples: { kind: string; position: number; english: string | null; ctd: string | null }[]; source_title: string | null;
  rights: Record<string, string>; rights_notice: string;
};
export type HistoryItem = { kind: string; at: string | null; detail: Record<string, unknown> };
export type Summary = { entries: number; senses: number; senses_by_status: Record<string, number>; senses_by_review_status: Record<string, number>; decision_records: Record<string, number> };

export type Display = { key: string; label: string; icon: string };

/** One status vocabulary (design section 8.2): colour is never the only signal, so each state has an icon and a word. */
export function displayState(row: Pick<SenseRow, "status" | "review_status" | "approval_currency">): Display {
  if (row.approval_currency === "stale" && row.status !== "rejected") return { key: "stale", label: "Stale", icon: "⚠" };
  switch (row.status) {
    case "approved": return { key: "approved", label: "Approved", icon: "✓" };
    case "rejected": return { key: "rejected", label: "Rejected", icon: "✕" };
    case "deferred": return { key: "deferred", label: "Deferred", icon: "⏸" };
    case "published": return { key: "published", label: "Published (read-only)", icon: "▣" };
    case "in_review": return { key: "in-review", label: "In review", icon: "◐" };
    default:
      return row.review_status === "needs_correction"
        ? { key: "in-review", label: "Needs correction", icon: "◐" }
        : { key: "unreviewed", label: "Unreviewed", icon: "○" };
  }
}
