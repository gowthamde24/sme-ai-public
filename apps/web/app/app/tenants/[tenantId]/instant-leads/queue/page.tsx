import { BRAND_NAME } from "@/design/brand";

import { InstantLeadsView } from "../view";

export const metadata = { title: `Instant leads queue · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

export default async function InstantLeadsQueueRoute({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/instant-leads/queue">) {
  return InstantLeadsView({ view: "queue", tenantId: (await params).tenantId, query: await searchParams });
}
