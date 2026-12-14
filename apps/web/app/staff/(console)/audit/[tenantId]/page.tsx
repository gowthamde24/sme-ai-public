import type { Metadata } from "next";

import { AuditScreen } from "@/components/v2/app/staff/AuditScreen";

export const metadata: Metadata = { title: "Audit log · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Staff console, the audit log of ONE business: the business is the address. */
export default async function AuditForBusinessPage({ params, searchParams }: PageProps<"/staff/audit/[tenantId]">) {
  const { tenantId } = await params;
  return <AuditScreen tenantId={UUID.test(tenantId) ? tenantId : null} query={await searchParams} />;
}
