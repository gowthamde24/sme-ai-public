import type { Metadata } from "next";

import { AnalysisScreen } from "@/components/v2/app/staff/AnalysisScreen";

export const metadata: Metadata = { title: "Customer health · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

/** Staff console, "Customer health" (work order item 3; read only, numbers only; the API decides who may and logs the read). */
export default async function Page({ searchParams }: PageProps<"/staff/health">) {
  return <AnalysisScreen kind="health" query={await searchParams} />;
}
