import { settle } from "@/lib/api/part";
import { connectionState, getWhatsappAccount } from "@/lib/api/whatsapp";
import { readChannels } from "@/lib/employees/channels";

/**
 * Whether this business can send on WhatsApp right now, asked before a person types in a chat (owner, 23 Dec 2026). Owner and Admin read the account itself; Sales may not, so for them it is the workspace's channels, which any member may read.
 * `connected` null = it could not be read: nothing is claimed and the box works as before. `phoneApp` = the shop kept its WhatsApp Business app on its phone (coexistence), so a customer's photo can be opened there. SERVER ONLY.
 */
export type WhatsappLink = { connected: boolean | null; phoneApp: boolean };
export async function readWhatsappLink(token: string, tenantId: string, decider: boolean): Promise<WhatsappLink> {
  if (!decider) return { connected: (await readChannels(token, tenantId))?.whatsappConnection.connected ?? null, phoneApp: false };
  const account = await settle(() => getWhatsappAccount(token, tenantId));
  if (!account.ok) return { connected: null, phoneApp: false };
  return { connected: connectionState(account.data).state === "connected", phoneApp: account.data.configured && account.data.coexistence };
}
