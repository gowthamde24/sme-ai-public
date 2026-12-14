import type { Metadata } from "next";

import { AnalysisScreen } from "@/components/v2/app/staff/AnalysisScreen";

export const metadata: Metadata = { title: "Funnel · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

/** Staff console, "Funnel" (work order item 3; read only, numbers only; the API decides who may and logs the read). */
export default async function Page({ searchParams }: PageProps<"/staff/funnel">) {
  return <AnalysisScreen kind="funnel" query={await searchParams} />;
}
