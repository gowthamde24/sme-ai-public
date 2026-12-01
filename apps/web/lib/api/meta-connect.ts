import { instagramDmScreens, metaConnectScreens, type ScreenMode } from "@/lib/screens/flag";

import { ApiAuthError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";

/**
 * Which of the "connect with Meta" screens THIS workspace gets (C1, 1 Dec 2026: while Meta reviews the other app, only the workspaces the API names may see the new cards, and every other one must look exactly as with META_CONNECT_SCREENS unset).
 * The web keeps no list of its own: `GET /v1/tenants/{t}/meta-connect` (any member) answers 200 `{facebook, instagram}` for a named workspace. A 404, any other refusal or an answer that is not that = off, both. With the switch off nothing is asked.
 * Each part then follows the web's own switch (`1` or `mock`); Instagram needs `INSTAGRAM_DM_SCREENS=1` as well, whatever the API answers (paused). SERVER ONLY; a rejected session is the caller's.
 */
export type MetaHere = { readonly facebook: ScreenMode; readonly instagram: ScreenMode };
const NOWHERE: MetaHere = { facebook: "off", instagram: "off" };

export async function metaConnectHere(token: string, tenantId: string, flag: ScreenMode = metaConnectScreens()): Promise<MetaHere> {
  if (flag === "off" || !isCanonicalUuid(tenantId)) return NOWHERE;
  try {
    const answer: unknown = await apiRequest(`/v1/tenants/${tenantId}/meta-connect`, token);
    const may = typeof answer === "object" && answer !== null ? (answer as { facebook?: unknown; instagram?: unknown }) : {};
    return { facebook: may.facebook === true ? flag : "off", instagram: may.instagram === true && instagramDmScreens() ? flag : "off" };
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
    return NOWHERE;
  }
}
