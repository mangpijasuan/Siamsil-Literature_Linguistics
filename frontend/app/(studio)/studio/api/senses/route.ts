import { listParams, withOwner } from "@/lib/studio/route";

export const dynamic = "force-dynamic";
export const fetchCache = "force-no-store";

export function GET(request: Request) {
  return withOwner(() => {
    const parsed = listParams(request.url);
    return parsed ? { kind: "senses", ...parsed } : null;
  });
}
