import type { Metadata } from "next";

import { AuditScreen } from "@/components/v2/app/staff/AuditScreen";

export const metadata: Metadata = { title: "Audit log · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

/** Staff console, "Audit log" (owner; GET /v1/admin/audit), every business. */
export default async function AuditPage({ searchParams }: PageProps<"/staff/audit">) {
  return <AuditScreen tenantId={null} query={await searchParams} />;
}
