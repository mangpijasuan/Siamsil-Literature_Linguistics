import { sameOriginRequest } from "@/lib/studio/origin";
import { genericError } from "@/lib/studio/api";
import { listParams, respond, withOwner } from "@/lib/studio/route";

export const dynamic = "force-dynamic";
export const fetchCache = "force-no-store";

// The search text travels in the request body only, so it never reaches a URL, a referrer or a request log.
export async function POST(request: Request) {
  if (!sameOriginRequest(request)) return respond(genericError(403));
  if (Number(request.headers.get("content-length") ?? 0) > 4_096) return respond(genericError(422));
  let text: unknown;
  try {
    text = ((await request.json()) as { q?: unknown })?.q;
  } catch {
    return respond(genericError(422));
  }
  const q = typeof text === "string" ? text.normalize("NFC").trim().replace(/\s+/g, " ") : "";
  if (q.length < 2 || q.length > 100) return respond(genericError(422));
  return withOwner(() => {
    const parsed = listParams(request.url);
    return parsed ? { kind: "search", q, ...parsed } : null;
  });
}
