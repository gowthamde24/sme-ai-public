import type { SetupFacts } from "@/components/v2/app/setup/types";
import { ApiAuthError } from "@/lib/api/client";
import { listCatalogueItems } from "@/lib/api/catalogue";
import { fetchMembers } from "@/lib/api/orders";
import { getOutboxSettings } from "@/lib/api/outbox";
import { getVisitSettings } from "@/lib/api/visits";
import { getHowSpeaks } from "@/lib/api/how-speaks";
import { getTalkTraining } from "@/lib/api/talk-training";
import { BUSINESS_LANGUAGES } from "@/lib/api/profile";
import { getWorkspaceProfile } from "@/lib/api/workspace";
import { contextMode } from "@/lib/context/server";
import { sellsPhotoItems } from "@/lib/packs/item-words";
import { readPackCached } from "@/lib/packs/read";
import { jobsScreens, speaksPanelScreens, talkTrainingScreens } from "@/lib/screens/flag";
import { liveSource, styleOfPack } from "@/lib/sell/style";

/** One read that may fail: null, except a rejected session, which the caller sends to sign-in. */
async function maybe<T>(read: () => Promise<T>): Promise<T | null> {
  try {
    return await read();
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return null;
  }
}

/**
 * The facts the setup wizard and the checklist on Today stand on (job BJ; Owner only): the shop hours (and whether the business has saved its own), whether the catalogue has a saree, the outbox's
 * automatic-sending switch and quiet hours, the number of members. Existing endpoints only; each read stands alone, so one that fails leaves the others, and an unknown part is null.
 */
export async function readSetupFacts(accessToken: string, tenantId: string, shop: string, guided: Guided | null = null): Promise<SetupFacts> {
  const [hours, sarees, outbox, members, extra] = await Promise.all([
    maybe(() => getVisitSettings(accessToken, tenantId)),
    maybe(() => listCatalogueItems(accessToken, tenantId, { limit: 1, includeInactive: true })),
    maybe(() => getOutboxSettings(accessToken, tenantId)),
    maybe(() => fetchMembers(accessToken, tenantId)),
    guided ? readGuidedFacts(accessToken, tenantId, guided) : Promise.resolve(null),
  ]);
  return {
    ...(extra ?? {}),
    shop,
    hours: hours ? { settings: hours, saved: !hours.is_default } : null,
    sarees: sarees ? sarees.items.length : null,
    sending: outbox ? { auto: outbox.auto_send_enabled, quietStart: outbox.quiet_hours_start, quietEnd: outbox.quiet_hours_end, platformOn: outbox.platform_switch_on } : null,
    members: members ? members.length : null,
  };
}

/** Who asks for the guided questions (guided setup v1): the role (the address is the Owner's) and the language of the screen (the business's languages stand in only when the profile has none: its save needs one). */
export type Guided = { role: "owner" | "admin"; lang: string };

/**
 * The facts of the guided questions (guided setup v1, owner 22 Dec 2026), each read on its own like the others (one that fails leaves its question out, never a guess):
 *  - the business profile (`GET /workspace/profile`): the name, the town, the languages and the street address;
 *  - how the business lists what it sells (its pack's style; for products, whether the list is the catalogue). A pack that cannot be read leaves the saree step of job BJ (undefined); with JOBS off the other styles cannot be saved, so their questions are left out;
 *  - for the Owner only (only the Owner may save them): Voice & tone's talk-training document (its never-say phrases; TALK_TRAINING_SCREENS) and its "who should the assistant say it will check with" (SPEAKS_PANEL_SCREENS=1);
 *  - whether the assistant's notes test is on (ABOUT_BUSINESS_SCREENS).
 */
export async function readGuidedFacts(accessToken: string, tenantId: string, guided: Guided): Promise<Pick<SetupFacts, "role" | "profile" | "sell" | "talk" | "callback" | "canAsk">> {
  const owner = guided.role === "owner";
  const [profile, pack, talk, speaks] = await Promise.all([
    maybe(() => getWorkspaceProfile(accessToken, tenantId)),
    readPackCached(accessToken, tenantId),
    owner && talkTrainingScreens() ? maybe(() => getTalkTraining(accessToken, tenantId)) : Promise.resolve(null),
    owner && talkTrainingScreens() && speaksPanelScreens() === "on" ? maybe(() => getHowSpeaks(accessToken, tenantId)) : Promise.resolve(null),
  ]);
  const own = profile ? profile.languages.filter((l) => (BUSINESS_LANGUAGES as readonly string[]).includes(l)) : [];
  const languages = own.length > 0 ? own : (BUSINESS_LANGUAGES as readonly string[]).includes(guided.lang) ? [guided.lang] : ["en"];
  const style = pack ? styleOfPack(pack.packId, pack.sellStyle) : null;
  const sell: SetupFacts["sell"] = pack === null || style === null ? undefined : style === "products" ? { style, /* the first-item step of the setup is the saree's own: a business type with `photo_items` adds its first item from the checklist */ catalogue: liveSource("products", pack.modules) === "catalogue" && !sellsPhotoItems(pack) } : jobsScreens() === "off" ? null : { style, catalogue: false };
  return {
    role: guided.role,
    profile: profile ? { name: profile.name, town: profile.city ?? "", languages, address: { line: profile.addressLine ?? "", area: profile.area ?? "", pincode: profile.pincode ?? "" } } : null,
    ...(sell === undefined ? {} : { sell }),
    talk: talk ? { training: talk.training } : null,
    callback: speaks?.followUp ? { value: speaks.followUp.value, name: speaks.followUp.name, saved: speaks.followUp.saved } : null,
    canAsk: contextMode() !== "off",
  };
}
