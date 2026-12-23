import { notFound, redirect } from "next/navigation";

import { isCanonicalUuid } from "@/lib/api/crm";

/** /app/tenants/[tenantId]/employees: the AI Team is ONE page now (owner, 23 Dec 2026): the assistant and its jobs are both on /jobs, so this address (bookmarks, old links) opens that page. "New AI employee" and one employee's own page stay under this address. */
export default async function EmployeesRoute({ params }: PageProps<"/app/tenants/[tenantId]/employees">) {
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId)) notFound();
  redirect(`/app/tenants/${tenantId}/jobs`);
}
