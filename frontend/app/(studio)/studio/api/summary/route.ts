import { withOwner } from "@/lib/studio/route";

export const dynamic = "force-dynamic";
export const fetchCache = "force-no-store";

export function GET() {
  return withOwner(() => ({ kind: "summary" }));
}
