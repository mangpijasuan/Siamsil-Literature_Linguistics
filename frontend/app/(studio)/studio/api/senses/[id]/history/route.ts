import { withOwner } from "@/lib/studio/route";

export const dynamic = "force-dynamic";
export const fetchCache = "force-no-store";

export async function GET(_request: Request, context: { params: Promise<{ id: string }> }) {
  const { id } = await context.params;
  return withOwner(() => ({ kind: "history", id }));
}
