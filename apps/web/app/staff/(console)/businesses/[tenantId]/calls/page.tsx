import type { Metadata } from "next";

import { CallsScreen } from "@/components/v2/app/staff/CallsScreens";
import { loadStaff } from "@/lib/staff/load";

export const metadata: Metadata = { title: "Calls · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

/** Staff console, one business's calls (metadata only, masked; the open access from the business page). */
export default async function Page({ params, searchParams }: PageProps<"/staff/businesses/[tenantId]/calls">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  return <CallsScreen tenantId={(await params).tenantId} query={await searchParams} state={state.data} />;
}
