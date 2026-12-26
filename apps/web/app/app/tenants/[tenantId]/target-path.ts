import { ApiAuthError } from "@/lib/api/client";
import { fetchQuote, fetchQuotes } from "@/lib/api/quotes";
import { summaryEnquiry } from "@/lib/api/today-summary";
import type { Target } from "@/lib/api/today";
import { jobsScreens } from "@/lib/screens/flag";

/**
 * "Open" for something the API names by `target` ({type, id}): the page of this workspace that decides it. An order, a lead (its follow-ups) and an enquiry have a page; a QUOTE has no page
 * of its own and opens the enquiry it belongs to, found from the newest 50 quotes (`fetchQuotes`) or, for an older one, from the quote itself; if neither can be read it opens the list of quotes.
 * One call for all the targets of a screen. Never throws except for a rejected session.
 */
export async function targetPaths(accessToken: string, tenantId: string, targets: readonly Target[]): Promise<(target: Target) => string> {
  const base = `/app/tenants/${tenantId}`;
  const enquiryOfQuote = await findEnquiries(accessToken, tenantId, targets.flatMap((t) => (t.type === "quote" ? [t.id] : [])));
  return (target) => {
    switch (target.type) {
      case "order":
        return `${base}/orders/${target.id}`;
      case "lead":
        return `${base}/leads/${target.id}`;
      case "enquiry":
        return `${base}/enquiries/${target.id}`;
      case "quote": {
        const enquiry = enquiryOfQuote.get(target.id);
        return enquiry ? `${base}/enquiries/${enquiry}?quote=${target.id}` : `${base}/quotes`;
      }
      case "outreach_batch":
        return `${base}/outreach/batches/${target.id}`;
      case "material_quote": // the building-materials quote has its own page
        return `${base}/quotes/${target.id}`;
      case "campaign":
        return `${base}/campaigns/${target.id}`;
      case "fees": // the school's list of who has fees pending (the id is the workspace's own)
        return `${base}/fees/pending`;
      case "calls": // outreach paused because 2+ people asked to stop (the id is the workspace's own): the Do-Not-Call list (JOBS), else the chats
        return jobsScreens() === "off" ? `${base}/chats` : `${base}/do-not-call`;
      case "message": // a WhatsApp message sent back by WhatsApp: Chats > Templates shows why
        return `${base}/chats/templates`;
      case "price_list": // the phone assistant has no price list to answer prices from (the id is the workspace's own): the price list page
        return `${base}/price-list`;
      case "billing": // the voice credits' warning (the id is the workspace's own): Settings > Plan & usage
        return `${base}/settings?section=plan`;
      case "connectors": // a connected CRM or sheet is not receiving results: Connectors shows why
        return `${base}/connectors`;
      case "lead_sources": // the IndiaMART key was refused: Lead sources is where the new key is pasted
        return `${base}/lead-sources`;
      case "security": // the two-step sign-in heads-up (the id is the workspace's own): Settings > Security is where "Turn on two-step sign-in" is
        return `${base}/settings?section=security`;
      case "support_access": // support asks to look at the account (C1's support-visit-requests; the id is the workspace's own): Settings > Privacy > Support visits, where Allow and Not now are
        return `${base}/settings/all?section=privacy#support-visits`;
      case "whatsapp": // the shop's WhatsApp account has no payment method at Meta (the id is the workspace's own): the chats are where the first message is sent again
        return `${base}/chats`;
      case "outbox_message":
      case "call_request":
      case "phone_call":
        return `${base}#needs-you`; // decided on Today itself (job AU)
    }
  };
}

/** quote id -> the id of its enquiry, for the quotes asked about. Never throws except for a rejected session: a quote it cannot place is simply missing from the map. */
async function findEnquiries(accessToken: string, tenantId: string, quoteIds: string[]): Promise<Map<string, string>> {
  const found = new Map<string, string>();
  if (quoteIds.length === 0) return found;
  try {
    for (const q of await fetchQuotes(accessToken, tenantId, 50)) found.set(q.id, q.enquiry_id);
  } catch (error) {
    if (error instanceof ApiAuthError) throw error;
  }
  const missing = [...new Set(quoteIds)].filter((id) => !found.has(id));
  // the Today summary (TODAY_SUMMARY_SCREENS) names the enquiry of an older quote itself; only what it does not hold is read one by one
  const asked = await Promise.all(missing.map((id) => summaryEnquiry(tenantId, id)));
  missing.forEach((id, i) => {
    const e = asked[i];
    if (typeof e === "string") found.set(id, e);
  });
  const rest = missing.filter((_, i) => asked[i] === undefined);
  const each = await Promise.allSettled(rest.map((id) => fetchQuote(accessToken, tenantId, id)));
  each.forEach((r, i) => {
    if (r.status === "fulfilled") found.set(rest[i], r.value.enquiry_id);
    else if (r.reason instanceof ApiAuthError) throw r.reason;
  });
  return found;
}
