import { BRAND_NAME } from "@/design/brand";
import { formatRupeesShort } from "@/lib/money";

/**
 * A "Needs you" card's sentence in the person's own language (9 Dec 2026). The API makes an English sentence from a kind and a `ref` (C1 #1273: a number, a closed word, a time or a template name) and sends both; here the same
 * sentence is made from the app's own words, so Telugu, Hindi and Kannada owners read their language. English keeps the API's own sentence (the caller does not use this for English). Returns null when the kind or its `ref` is
 * not one it knows: the caller shows the API's sentence then. Pure and small: Today's cards import it.
 */
type Words = Readonly<Record<string, string>>;
export type NeedsSentenceItem = { kind: string; ref?: string; amount_paise: number | null; summary: string };

const fill = (text: string, vars: Record<string, string>): string => text.replace(/\{(\w+)\}/g, (m, k: string) => (k in vars ? vars[k] : m));
/** The brand names of the connected tools: the same in every language. */
const TOOLS: Readonly<Record<string, string>> = { hubspot: "HubSpot", zoho_crm: "Zoho CRM", leadsquared: "LeadSquared", selldo: "Sell.Do", pipedrive: "Pipedrive", freshsales: "Freshsales", kylas: "Kylas", bitrix24: "Bitrix24", salesforce: "Salesforce", google_sheets: "Google Sheets", airtable: "Airtable", notion: "Notion" };
const CAMPAIGNS = ["payment_due", "fee_due", "delivery_update", "event", "exam", "holiday"];

export function needsSentence(item: NeedsSentenceItem, w: Words, when: (iso: string) => string): string | null {
  const ref = item.ref;
  const word = (key: string): string => w[`today.ns.${key}`] ?? "";
  const has = (...keys: string[]): boolean => keys.every((k) => w[`today.ns.${k}`] !== undefined);
  const money = (none: string): string => (item.amount_paise === null ? word(none) : formatRupeesShort(item.amount_paise));
  switch (item.kind) {
    case "quote_approval":
      return ref === undefined || !has("quote", "amount.none") ? null : fill(word("quote"), { ref, amount: money("amount.none") });
    case "material_quote_approval":
      return ref === undefined || !has("matquote", "amount.none") ? null : fill(word("matquote"), { ref, amount: money("amount.none") });
    case "followup_due":
      return ref === undefined || !has("followup") ? null : fill(word("followup"), { ref });
    case "outbox_approval":
      return has("outbox") ? word("outbox") : null;
    case "call_approval":
      return has("call") ? word("call") : null;
    case "outreach_paused":
      if (ref === "complaints") return has("paused.complaints") ? word("paused.complaints") : null;
      return ref === undefined ? null : (w[ref === "cap_minutes" ? "today.sum.cap.minutes" : "today.sum.cap.calls"] ?? null);
    case "hot_lead_waiting":
      return has("hot") ? word("hot") : null;
    case "indiamart_key_expired":
      return has("indiamart") ? word("indiamart") : null;
    case "two_step_off":
      return has("two_step") ? word("two_step") : null;
    case "phone_needs_prices":
      return has("prices") ? word("prices") : null;
    case "whatsapp_payment_needed":
      if (ref === "payment_replies") return has("payment_replies") ? word("payment_replies") : null;
      return has("payment") ? word("payment") : null;
    case "auto_replies_paused":
      if (ref === "away_message") return has("away_paused") ? word("away_paused") : null;
      return has("replies_paused") ? word("replies_paused") : null;
    case "support_asks":
      return has("support") ? fill(word("support"), { brand: BRAND_NAME }) : null;
    case "crm_push_failing":
      return ref === undefined || !has("crm", "crm.unknown") ? null : fill(word("crm"), { tool: TOOLS[ref] ?? word("crm.unknown") });
    case "line_renewal":
      return has("line") ? word("line") : null;
    case "credits_low":
      return has("credits.low") ? word("credits.low") : null;
    case "voice_credits":
      return has("balance.low") ? word("balance.low") : null;
    case "campaign_approval":
      return ref === undefined || !has("campaign", "campaign.other") ? null : fill(word("campaign"), { campaign: word(CAMPAIGNS.includes(ref) ? `campaign.${ref}` : "campaign.other") });
    case "visit_requested":
      return ref === undefined || !has("visit", "visit.unclear") ? null : fill(word("visit"), { when: Number.isNaN(Date.parse(ref)) ? word("visit.unclear") : when(ref) });
    case "follow_up_owed": {
      if (ref === undefined) return null;
      const bar = ref.indexOf("|");
      const why = bar < 0 ? ref : ref.slice(0, bar);
      const at = bar < 0 ? "" : ref.slice(bar + 1);
      if (why === "asked_to_be_called") {
        if (at && !Number.isNaN(Date.parse(at))) return has("owed.call.time") ? fill(word("owed.call.time"), { when: when(at) }) : null;
        return has("owed.call") ? word("owed.call") : null;
      }
      return has("owed.find") ? word("owed.find") : null;
    }
    case "person_requested":
      return has("person") ? word("person") : null;
    case "fees_overdue": {
      if (ref === undefined || !has("fees", "fees.one", "fees.other", "fees.total.none")) return null;
      return fill(word("fees"), { accounts: ref === "1" ? word("fees.one") : fill(word("fees.other"), { n: ref }), total: money("fees.total.none") });
    }
    case "order_money_held":
      return ref === undefined || !has("held", "held.none") ? null : fill(word("held"), { ref, held: money("held.none") });
    default:
      return null;
  }
}
