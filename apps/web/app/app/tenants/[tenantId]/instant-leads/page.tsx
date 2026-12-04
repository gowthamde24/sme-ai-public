import { BRAND_NAME } from "@/design/brand";

import { InstantLeadsView } from "./view";

export const metadata = { title: `Instant leads · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

export default async function InstantLeadsActivityRoute({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/instant-leads">) {
  return InstantLeadsView({ view: "activity", tenantId: (await params).tenantId, query: await searchParams });
}
