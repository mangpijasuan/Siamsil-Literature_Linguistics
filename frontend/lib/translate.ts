/**
 * Translation direction for Zomi Translate. Pure functions only, so they can be
 * unit-tested without a browser.
 *
 * en-ctd: the user types English and reads Zomi. ctd-en: the reverse. Zomi's code is ctd
 * (ISO 639-3, Tedim); links from before 2026-10-27 say zom-en, which still works.
 * Links without a direction (from before the selector existed) read as en-ctd.
 */

// Mirror the supported pairs in backend/services/language_catalog.py. Reference-only languages
// must not appear in translation pickers. New pairs also need backend/API and orientPair support.
export const LANGUAGE_REGISTRY = {
  en: { code: "en", name: "English", pickerName: "English" },
  ctd: { code: "ctd", name: "Zomi", pickerName: "Zomi (ctd)" },
} as const;
export type LanguageCode = keyof typeof LANGUAGE_REGISTRY;
export type Language = (typeof LANGUAGE_REGISTRY)[LanguageCode];
export const TRANSLATION_DIRECTIONS = {
  "en-ctd": { source: "en", target: "ctd" },
  "ctd-en": { source: "ctd", target: "en" },
} as const satisfies Record<string, { source: LanguageCode; target: LanguageCode }>;
export type Direction = keyof typeof TRANSLATION_DIRECTIONS;

export const DEFAULT_DIRECTION: Direction = "en-ctd";

const DIRECTIONS = Object.keys(TRANSLATION_DIRECTIONS) as Direction[];

export function languageOptions(side: "source" | "target"): Language[] {
  return [...new Set(DIRECTIONS.map(direction => TRANSLATION_DIRECTIONS[direction][side]))].map(code => LANGUAGE_REGISTRY[code]);
}

/** Select a valid pair, retaining the other language when that pair exists. */
export function selectLanguage(direction: Direction, side: "source" | "target", code: string): Direction {
  const current = TRANSLATION_DIRECTIONS[direction];
  const other = side === "source" ? "target" : "source";
  const candidates = DIRECTIONS.filter(candidate => TRANSLATION_DIRECTIONS[candidate][side] === code);
  return candidates.find(candidate => TRANSLATION_DIRECTIONS[candidate][other] === current[other]) ?? candidates[0] ?? direction;
}

export function parseDirection(value: string | string[] | undefined | null): Direction {
  const raw = Array.isArray(value) ? value[0] : value;
  const canonical = raw === "zom-en" ? "ctd-en" : raw === "en-zom" ? "en-ctd" : raw;
  return DIRECTIONS.find(direction => direction === canonical) ?? DEFAULT_DIRECTION;
}

export function reverseDirection(direction: Direction): Direction {
  const pair = TRANSLATION_DIRECTIONS[direction];
  return DIRECTIONS.find(candidate => TRANSLATION_DIRECTIONS[candidate].source === pair.target && TRANSLATION_DIRECTIONS[candidate].target === pair.source) ?? direction;
}

export function languages(direction: Direction): { source: Language; target: Language } {
  const pair = TRANSLATION_DIRECTIONS[direction];
  return { source: LANGUAGE_REGISTRY[pair.source], target: LANGUAGE_REGISTRY[pair.target] };
}

/** Only display lookup results that belong to the currently selected pair and submitted text. */
export function isCurrentLookup(text: string, selected: Direction, query: string, direction: Direction): boolean {
  return !!query && text.trim() === query && selected === direction;
}

/** Linguistic review and source type are independent labels. Published Bible text is not a Siamsil-approved translation. */
export function matchProvenance(match: { source: string; label?: string | null; verified: boolean; flagged?: boolean | null }) {
  const source = match.source === "daily_use" ? (match.verified && !match.flagged ? "Reviewed phrase" : "Daily-use phrase") :
    ({ dictionary: "Dictionary", translation_pair: "Workbook pair", bible: "Bible", parallel_corpus: "Corpus example" } as Record<string, string>)[match.source] ?? match.label ?? match.source;
  const status = match.flagged ? "Needs review" : match.source === "bible" ? "Published text" : match.verified ? "Verified" : "Unreviewed";
  return { source, status };
}

/** A stored English–Zomi pair, read in the order of the chosen direction. */
export function orientPair<T extends { english: string; zomi: string }>(
  match: T,
  direction: Direction,
): { source: string; target: string } {
  return direction === "en-ctd"
    ? { source: match.english, target: match.zomi }
    : { source: match.zomi, target: match.english };
}

/** URL for a lookup. The default direction is written out too, so links stay unambiguous. */
export function translateHref(query: string, direction: Direction): string {
  const value = query.trim();
  const params = new URLSearchParams();
  if (value) params.set("q", value);
  params.set("dir", direction);
  return `/zomitranslate?${params.toString()}`;
}

/**
 * Swapping languages, as in other translators: the shown translation becomes the new
 * input, so the user can check it the other way. With no translation shown, the typed
 * text stays and only the direction changes.
 */
export function swapState(
  text: string,
  direction: Direction,
  shownTarget: string | null | undefined,
): { text: string; direction: Direction } {
  const next = reverseDirection(direction);
  const target = shownTarget?.trim();
  return { text: target ? target : text, direction: next };
}
