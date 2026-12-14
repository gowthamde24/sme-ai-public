import type { Metadata } from "next";

import { CallScreen } from "@/components/v2/app/staff/CallsScreens";
import { loadStaff } from "@/lib/staff/load";

export const metadata: Metadata = { title: "Call · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

/** Staff console, one call (metadata only, masked; no audio, transcript or summary). */
export default async function Page({ params, searchParams }: PageProps<"/staff/businesses/[tenantId]/calls/[callId]">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { tenantId, callId } = await params;
  return <CallScreen tenantId={tenantId} callId={callId} query={await searchParams} state={state.data} />;
}
