import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { studioConfig } from "@/lib/studio/config";
import "./studio.css";

// The owner's private Studio. No public navigation, no indexing, no caching; every request is rendered fresh.
export const dynamic = "force-dynamic";
export const fetchCache = "force-no-store";
export const metadata: Metadata = {
  title: { absolute: "Siamsil Studio" },
  robots: { index: false, follow: false, nocache: true, noarchive: true },
  referrer: "no-referrer",
};

export default function StudioLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  if (!studioConfig().enabled) notFound();
  return <div className="studio-root">{children}</div>;
}
