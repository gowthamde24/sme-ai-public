import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { AskOwner } from "@/components/v2/app/staff/AskOwner";
import { BusinessControls } from "@/components/v2/app/staff/BusinessControls";
import { HealthStrip, Timeline, WhyNotAnswering } from "@/components/v2/app/staff/Business360";
import { BusinessNotes } from "@/components/v2/app/staff/BusinessNotes";
import { NumberToolsCard } from "@/components/v2/app/staff/NumberToolsCard";
import { parseNumberTools } from "@/lib/staff/number-tools";
import { DncAddCard } from "@/components/v2/app/staff/DncAddCard";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { SupportViewBody } from "@/components/v2/app/staff/SupportViewBody";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { CTL } from "@/lib/staff/control-words";
import { readControls } from "@/lib/staff/controls-source";
import { pageMarker } from "@/lib/staff/biz360";
import { readDiagnosis, readProfile360, readTimeline } from "@/lib/staff/biz360-source";
import { parseBusinessSettings, readMore, readSettingsJson } from "@/lib/staff/business-settings";
import { BusinessSettings } from "@/components/v2/app/staff/BusinessSettings";
import { AccessItemsCard } from "@/components/v2/app/staff/AccessItemsCard";
import { readAccessItems } from "@/lib/staff/access-items";
import { PausableCard } from "@/components/v2/app/staff/PausableCard";
import { readPausable } from "@/lib/staff/pausable";
import { readProfileNow } from "@/lib/staff/billing-details";
import { readTypeList } from "@/lib/packs/type-list";
import { MissingCard } from "@/components/v2/app/staff/MissingCard";
import { readNotes } from "@/lib/staff/ops-source";
import { loadStaff, staffSource } from "@/lib/staff/load";
import { TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Support view · Staff console · Stack19" };
export const dynamic = "force-dynamic";

/**
 * The read-only support view of one business. It is reached only through the reason box (`POST /v1/admin/access`, then `?access=<access_id>`): without a valid access the API says 403 access_required and this page says to open the business from the Overview.
 * 409 owner_ok_required (the business wants its owner's OK first) has its own plain sentence and "Ask the owner" (a support-visit request with a reason). Never an edit control.
 */
export default async function SupportViewPage({ params, searchParams }: PageProps<"/staff/businesses/[tenantId]">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { tenantId } = await params;
  const query = await searchParams;
  const access = query.access;
  const { keep, overview } = state.data;
  const accessId = typeof access === "string" && access.length > 0 && access.length <= 80 ? access : null;
  if (!accessId) return <InlineScreen title={TEXT.accessRequiredTitle} body={TEXT.accessRequiredBody} keep={keep} />;
  const { source } = await staffSource();
  const view = await source.view(tenantId, accessId);
  if (!view.ok) {
    if (view.failure === "signed_out") redirect("/staff/signed-out");
    if (view.failure === "owner_ok_required")
      return (
        <>
          <InlineScreen title={TEXT.ownerOkTitle} body={TEXT.ownerOkBody} keep={keep} />
          <section className="sc-card sc-pad" data-part="ask-owner-card"><AskOwner tenantId={tenantId} reason={null} /></section>
        </>
      );
    if (view.failure === "no_access") return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
    if (view.failure === "access_required") return <InlineScreen title={TEXT.accessRequiredTitle} body={TEXT.accessRequiredBody} keep={keep} />;
    return <InlineScreen title={TEXT.unavailableTitle} body={TEXT.unavailableBody} keep={keep} />;
  }
  // the controls of work order item 2 (owner and support; ADMIN_ACTIONS, off = 404 = a one-line note)
  const role = state.data.me.role;
  const staffRole = role === "owner" || role === "support";
  // the whole business (C1's business views, ADMIN_ACTIONS): each part drawn only when its read answered
  const marker = pageMarker(query, "before_key");
  // + every setting of the business in ONE read (staff console P0, C1's #1572 + #1574 + PR-5; 18 Dec 2026): the Settings card and the number tools are both drawn from it, so a look writes one read row
  const [controls, p360, diag, tl, notes, settingsJson, accessItems, pausable, profileNow, more, typeList] = staffRole
    ? await Promise.all([readControls(tenantId, role), readProfile360(role, tenantId, accessId), readDiagnosis(role, tenantId, accessId), readTimeline(role, tenantId, accessId, marker), readNotes(role, tenantId), readSettingsJson(role, tenantId, accessId), readAccessItems(role, tenantId, accessId), readPausable(role, tenantId, accessId), readProfileNow(role, tenantId, accessId), readMore(role, tenantId, accessId), readTypeList("en").catch(() => null)])
    : [null, null, null, null, null, null, null, null, null, null, null];
  const settings = settingsJson ? (settingsJson.ok ? { ok: true as const, data: parseBusinessSettings(settingsJson.data) } : settingsJson) : null;
  const numberTools = settingsJson?.ok ? parseNumberTools(settingsJson.data) : null;
  const mockRole = new URLSearchParams(keep.replace(/^\?/, "")).get("role");
  const here = (extra: Record<string, string> = {}) => `/staff/businesses/${tenantId}?${new URLSearchParams({ access: accessId, ...(mockRole ? { role: mockRole } : {}), ...extra }).toString()}`;
  const callsHref = `/staff/businesses/${tenantId}/calls?${new URLSearchParams({ access: accessId, ...(mockRole ? { role: mockRole } : {}) }).toString()}`;
  const callHref = (id: string) => `/staff/businesses/${tenantId}/calls/${encodeURIComponent(id)}?${new URLSearchParams({ access: accessId, ...(mockRole ? { role: mockRole } : {}) }).toString()}`;
  return (
    <>
      <Topbar title={view.data.business?.name ?? "Business"} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      {p360?.ok ? <HealthStrip p={p360.data} /> : null}
      {diag?.ok ? <WhyNotAnswering d={diag.data} callHref={callHref} /> : null}
      <SupportViewBody view={view.data} keep={keep} tenantId={tenantId} accessId={accessId} role={role} />
      {settings ? (settings.ok ? <BusinessSettings groups={settings.data} /> : <MissingCard got={settings} title="Settings" />) : null}
      {/* more about the business, view only (C1's P2-A): voices, pronunciations, jobs, team, knowledge, imports, exports, consent, notifications, take-over; a server without the read (404) shows nothing */}
      {more ? (more.ok ? <BusinessSettings groups={more.data} title="More about this business" note="Voices, what it was taught, its jobs and campaigns, its team, what the assistant knows, imports and exports, marketing consent, notifications and live take-over. Read-only; no names, e-mails or numbers. This look is in the Audit log." part="business-more" /> : more.failure === "not_found" ? null : <MissingCard got={more} title="More about this business" />) : null}
      {tl?.ok ? <Timeline items={tl.data.items} older={tl.data.next ? `${here()}&${tl.data.next}#timeline` : null} newest={marker ? `${here()}#timeline` : null} callsHref={callsHref} /> : null}
      {notes?.ok ? <BusinessNotes notes={notes.data} tenantId={tenantId} access={accessId} done={query.done === "note"} failed={query.failed === "note"} /> : null}
      {numberTools ? <NumberToolsCard tools={numberTools} tenantId={tenantId} role={role} /> : null}
      {/* add a number to the business's do-not-call list after a complaint to us (owner and support; C1's #1576) */}
      {staffRole ? <DncAddCard tenantId={tenantId} /> : null}
      {/* API keys and calendar links (C1's PR-7; owner and support see, the Owner revokes); a server without the read (404) shows nothing */}
      {accessItems ? (accessItems.ok ? <AccessItemsCard items={accessItems.data} tenantId={tenantId} owner={role === "owner"} /> : accessItems.failure === "not_found" ? null : <MissingCard got={accessItems} title={CTL.accessTitle} />) : null}
      {/* pause what floods (C1's PR-6; owner and support); a server without the read (404) shows nothing */}
      {pausable ? (pausable.ok ? <PausableCard p={pausable.data} tenantId={tenantId} can={staffRole} /> : pausable.failure === "not_found" ? null : <MissingCard got={pausable} title="Pause what floods" />) : null}
      {controls?.ok ? <BusinessControls c={controls.data} owner={role === "owner"} support={role === "support"} finance={role === "finance"} profileNow={profileNow?.ok ? profileNow.data : null} packs={typeList ? [...new Map(typeList.groups.flatMap((g) => g.options).map((o) => [o.id, { id: o.id, label: o.name }])).values()] : []} /> : controls && !controls.ok && controls.failure === "not_found" ? <p className="sc-note" data-part="controls-off">{CTL.notOnTitle}.</p> : null}
    </>
  );
}
