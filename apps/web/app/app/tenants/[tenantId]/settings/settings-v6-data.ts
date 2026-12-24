import { connectionState, getWhatsappAccount, listTemplates, type ConnectionState } from "@/lib/api/whatsapp";
import { getBusinessProfile } from "@/lib/api/gstin";
import { listSources } from "@/lib/api/lead-sources";
import { settle } from "@/lib/api/part";
import { getTeam, type MemberRole } from "@/lib/api/team";
import { getWorkspaceProfile } from "@/lib/api/workspace";
import { getVisitSettings, type StoreSettings } from "@/lib/api/visits";
import type { DevKey, Usage } from "@/lib/api/developer";
import { getLive } from "@/lib/api/developer-live";
import { readDeveloper } from "@/lib/developer/source";
import { readNumber, readOwnAll } from "@/lib/phone-picker/source";
import { phonePicker } from "@/lib/screens/flag";
import { readAssistantStatus } from "@/lib/assistant-status/source";

/**
 * What the Settings overview of design system v6 shows (owner 13 Nov 2026), read from the readers the old tabs already use. Each part stands on its own: one that cannot be read is null and its card says "Not set yet" (never an invented value). The connections are
 * read for the Owner and Admin only. A rejected session is passed on (settle throws it). No secret is read here: the WhatsApp number's display phone, a count of live lead sources and the business number's state are all the page gets.
 */
export type SettingsV6Data = {
  business: { name: string; city: string | null; phone: string | null; addressLine: string | null; area: string | null; pincode: string | null; /** undefined from an older API (no Maps box) */ mapsUrl?: string | null; languages: string[]; logoUrl: string | null } | null;
  gstin: string | null | undefined;
  team: { name: string | null; role: MemberRole; you: boolean }[] | null;
  whatsapp: { state: ConnectionState; phone: string | null } | null;
  /** The message templates in two numbers (Connections: "6 approved · 4 under review"); null = not read. */
  templates: { approved: number; review: number } | null;
  /** active = live sources; total = every source the business has (19 Dec 2026: a paused source is not "no source"; 23 Dec 2026: a disconnected one is) */
  sources: { active: number; total: number } | null;
  /** the business number, from the SAME numbers list as the Phone numbers page (C1's /numbers); null = could not be read (never "no number" on a failed read) */
  phone: { state: BizNumberState; number: string | null } | null;
  /** The week of opening hours (the visits settings; Owner and Admin read them); null = not read. */
  hours: StoreSettings | null;
  /** The test keys card: null = DEVELOPER_KEYS_SCREENS is off (or not an Owner or Admin); `keys` null = the keys could not be read. */
  developer: { keys: DevKey[] | null; usage: Usage | null; mock: boolean; /** live access is ON for the workspace (the keys card then offers Live keys) */ live: boolean } | null;
};

/**
 * The business number's state, worded like the rows of the Phone numbers page (19 Dec 2026: Settings read the old job-B6 phone module, which answers "unavailable" whenever PHONE_NUMBER_SCREENS=1, so every shop with a working number saw
 * "No business number for calls yet"): `none` = no number; `on` = calls are answered; `kyc_pending` = bought, waiting for the business's verification; `getting_ready` = being set up or switched on; `off` = there, calls not answered yet.
 */
export type BizNumberState = "none" | "getting_ready" | "kyc_pending" | "checking" | "on" | "off";
/** `checking` (ONE phone rule, planner 19 Dec 2026): calls are on but C1's phone_number_state is not "ready" yet (no working call has proved the number); an older API without the state keeps "on". */
export async function readBusinessNumber(token: string, tenantId: string, phoneState?: string): Promise<{ state: BizNumberState; number: string | null } | null> {
  // the picker's staging sample keeps its number in a cookie (readOwnAll); otherwise the API's list, which tells a failed read ("unread") from "no number"
  const got = phonePicker() === "mock" ? { mode: "ok" as const, own: (await readOwnAll(token, tenantId))[0] ?? null } : await readNumber(token, tenantId);
  if (got.mode !== "ok") return null;
  const n = got.own;
  if (!n) return { state: "none", number: null };
  return { number: n.display, state: n.state === "calls_on" ? (phoneState === undefined || phoneState === "ready" ? "on" : "checking") : n.state === "kyc_pending" ? "kyc_pending" : n.state === "getting_ready" ? "getting_ready" : "off" };
}

export async function readSettingsV6(token: string, tenantId: string, admin: boolean): Promise<SettingsV6Data> {
  const [profile, gst, team, wa, sources, phone, hours, developer, tpls] = await Promise.all([
    settle(() => getWorkspaceProfile(token, tenantId)),
    settle(() => getBusinessProfile(token, tenantId)),
    settle(() => getTeam(token, tenantId)),
    admin ? settle(() => getWhatsappAccount(token, tenantId)) : null,
    admin ? settle(() => listSources(token, tenantId)) : null,
    admin ? readAssistantStatus(token, tenantId).catch(() => null).then((st) => readBusinessNumber(token, tenantId, st?.phoneNumberState)) : null,
    admin ? settle(() => getVisitSettings(token, tenantId)) : null,
    admin ? readDeveloper(token, tenantId) : null,
    admin ? settle(() => listTemplates(token, tenantId)) : null,
  ]);
  // live keys are offered only where live access is on (the API says; any failure = not offered, as before)
  const live = developer?.mode === "ok" && !developer.mock ? ((await getLive(token, tenantId).catch(() => null))?.status === "enabled") : false;
  return {
    business: profile.ok ? { name: profile.data.name, city: profile.data.city, phone: profile.data.phone, addressLine: profile.data.addressLine, ...(profile.data.mapsUrl !== undefined ? { mapsUrl: profile.data.mapsUrl } : {}), area: profile.data.area, pincode: profile.data.pincode, languages: profile.data.languages, logoUrl: profile.data.logoUrl } : null,
    gstin: gst.ok ? gst.data.gstin : undefined,
    team: team.ok ? team.data.members.map((m) => ({ name: m.display_name, role: m.role, you: m.is_you })) : null,
    whatsapp: wa?.ok ? { state: connectionState(wa.data).state, phone: wa.data.configured ? wa.data.display_phone : null } : null,
    templates: tpls?.ok ? { approved: tpls.data.filter((x) => x.status === "approved").length, review: tpls.data.filter((x) => x.status === "submitted").length } : null,
    sources: sources?.ok ? { active: sources.data.filter((s) => s.status === "active").length, total: sources.data.filter((s) => s.status !== "disconnected").length } : null,
    phone,
    hours: hours?.ok ? hours.data : null,
    developer: developer?.mode === "ok" ? { keys: developer.keys, usage: developer.usage, mock: developer.mock, live } : null,
  };
}
