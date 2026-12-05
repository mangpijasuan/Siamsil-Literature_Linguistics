import { redirect } from "next/navigation";

import StudioWorkspace from "@/components/studio/StudioWorkspace";
import { currentSession } from "@/lib/studio/guard";

export const dynamic = "force-dynamic";

export default async function StudioPage() {
  if (!(await currentSession())) redirect("/studio/login");
  return <StudioWorkspace />;
}
