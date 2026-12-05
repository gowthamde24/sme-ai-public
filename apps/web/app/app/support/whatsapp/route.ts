import { type NextRequest } from "next/server";

import { requireUser } from "@/lib/auth/session";
import { BRAND_NAME } from "@/design/brand";
import { setupName } from "@/lib/connectors/setup-help";
import { chatAddress, ourWhatsappDigits } from "@/lib/site/whatsapp";

export const dynamic = "force-dynamic";

const SCREENS = ["myassistant", "calls", "chats", "leads", "campaigns", "reports", "billing", "phone", "today", "catalogue", "settings", "connectors"];

/**
 * GET /app/support/whatsapp?page=<screen>[&tool=<key>] (design system v6, owner 13 Nov 2026; `tool` only with page=connectors, from a closed list: "Have us set it up"): the "?" of a page offers a chat with OUR support on WhatsApp. It answers a 302 to our own public number with one fixed sentence (the screen's name from a closed list, nothing else from the request), so no
 * number is in any page and nothing typed by the person reaches the address. Signed-in people only. THIS SYSTEM SENDS NOTHING: the person presses send in their own WhatsApp.
 */
export async function GET(request: NextRequest) {
  await requireUser();
  const page = request.nextUrl.searchParams.get("page") ?? "";
  const screen = SCREENS.includes(page) ? page : "the app";
  const digits = ourWhatsappDigits();
  // "Have us set it up" (a connector card or guide): the tool is named from a CLOSED list (lib/connectors/setup-help.ts); anything else is the plain sentence for the screen
  const tool = setupName(request.nextUrl.searchParams.get("tool"));
  const url = digits === null ? null : chatAddress(digits, tool !== null && page === "connectors" ? `Hi ${BRAND_NAME} support, please set up ${tool} for me.` : `Hi ${BRAND_NAME} support, I need help with ${screen}.`);
  if (url === null) return new Response("Not available right now.", { status: 503, headers: { "Cache-Control": "no-store" } });
  return new Response(null, { status: 302, headers: { "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex", Location: url } });
}
