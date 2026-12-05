const FILTERS = ["status", "review_status", "usage_tier", "source_id", "entry_type", "part_of_speech", "domain"];

/** Filters, limit and cursor from a URL; anything else (including text) is refused, never echoed. */
export function listParams(url: string): { filters: Record<string, string>; limit?: number; cursor?: string } | null {
  const params = new URL(url).searchParams;
  const filters: Record<string, string> = {};
  let limit: number | undefined;
  let cursor: string | undefined;
  for (const [name, value] of params) {
    if (FILTERS.includes(name)) filters[name] = value;
    else if (name === "limit" && /^[0-9]{1,3}$/.test(value)) limit = Number(value);
    else if (name === "cursor" && value.length <= 600) cursor = value;
    else return null;
  }
  return { filters, limit, cursor };
}
