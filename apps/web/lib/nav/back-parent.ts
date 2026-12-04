/**
 * The way back from a sub-page, one pattern for the whole app (owner, 5 Dec 2026: "no way to go back"): a small arrow and "Back to <the page it came from>" at the TOP of the page. Pure: the path of the page (relative to its
 * workspace, no query) in, the parent address and the word for the parent's name out, or null when the page is a top-level page or already draws its own back link (a page that does is NOT in this table, so nothing shows twice).
 * Server only: the workspace layout reads the path from the proxy's `x-sme-path` header, so this table is never sent to the browser.
 */
export type BackTarget = { to: string; name: string };

/** [pattern, parent (with $1 for a captured part), the name word `bk.n.<name>`], first match wins. */
const TABLE: readonly (readonly [RegExp, string, string])[] = [
  [/^\/settings\/(?:account|all|assistant|business|calls|money)$/, "/settings", "settings"],
  [/^\/settings\/calls\/text-retention$/, "/settings/calls", "calls_settings"],
  [/^\/admissions\/new$/, "/admissions", "admissions"],
  [/^\/announcements\/new$/, "/announcements", "announcements"],
  [/^\/billing\/invoices\/[^/]+$/, "/billing", "billing"],
  [/^\/calls\/(?!search$)[^/]+$/, "/calls", "calls"],
  [/^\/campaigns\/(?:new|new-offer)$/, "/campaigns", "campaigns"],
  [/^\/campaigns\/([^/]+)\/edit$/, "/campaigns/$1", "campaign"],
  [/^\/chats\/templates$/, "/chats", "chats"],
  [/^\/customers\/(?:new|[^/]+)$/, "/customers", "customers"],
  [/^\/dues\/receipt\/[^/]+$/, "/dues", "dues"],
  [/^\/employees\/new$/, "/employees", "employees"],
  [/^\/fees\/receipt\/[^/]+$/, "/fees", "fees"],
  [/^\/help\/[^/]+$/, "/help", "help"],
  [/^\/instant-leads\/queue$/, "/instant-leads", "instant"],
  [/^\/integrations\/whatsapp\/templates$/, "/integrations", "channels"],
  [/^\/jobs\/(?:new|[^/]+)$/, "/jobs", "jobs"],
  [/^\/office\/live$/, "/office", "office"],
  [/^\/orders\/trips$/, "/orders", "orders"],
  [/^\/orders\/trips\/([^/]+)\/challan$/, "/orders/trips/$1", "trip"],
  [/^\/outreach\/rules$/, "/outreach", "campaigns"],
  [/^\/products\/new$/, "/products", "products"],
  [/^\/quotes\/([^/]+)\/print$/, "/quotes/$1", "quote"],
  [/^\/report\/[^/]+$/, "/report", "report"],
  [/^\/students\/([^/]+)\/edit$/, "/students/$1", "student"],
  [/^\/students\/(?:new|(?!import$)[^/]+)$/, "/students", "students"],
  [/^\/what-you-sell\/lists\/new$/, "/what-you-sell", "sell"],
  [/^\/what-you-sell\/lists\/([^/]+)\/columns$/, "/what-you-sell/lists/$1", "list"],
  [/^\/ai-team\/training$/, "/ai-team", "jobs"],
];

export function backTarget(path: string | null | undefined): BackTarget | null {
  if (!path) return null;
  const clean = path.split(/[?#]/)[0].replace(/\/+$/, "");
  for (const [re, parent, name] of TABLE) {
    const m = re.exec(clean);
    if (m) return { to: parent.replace("$1", m[1] ?? ""), name };
  }
  return null;
}

/** The words a name key stands for: `bk.n.<name>`. */
export const BACK_NAMES = [...new Set(TABLE.map((r) => r[2]))];
