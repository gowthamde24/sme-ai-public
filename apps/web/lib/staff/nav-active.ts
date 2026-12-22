/**
 * Which menu item an address belongs to (13 Dec 2026: the owner could not see which page was open). One rule for the server's first paint and the browser's every move (NavLink reads it with usePathname: the console's layout is
 * NOT drawn again between pages, so the server's answer alone went stale). Nested addresses keep their area lit: /staff/businesses/<id> is Businesses. Small on purpose: it is in every staff page's JavaScript.
 */
const AREAS: [string, string][] = [
  ["/staff/businesses", "businesses"],
  ["/staff/support-numbers", "support-numbers"],
  ["/staff/support", "support"],
  ["/staff/invoices", "money"],
  ["/staff/promo-codes", "promo-codes"],
  ["/staff/contacts", "contacts"],
  ["/staff/early-access", "early-access"],
  ["/staff/signups", "signups"],
  ["/staff/funnel", "funnel"],
  ["/staff/usage", "usage"],
  ["/staff/ai-watch", "ai-watch"],
  ["/staff/health", "health"],
  ["/staff/team", "team"],
  ["/staff/alerts", "alerts"],
  ["/staff/numbers", "numbers"],
  ["/staff/privacy", "privacy"],
  ["/staff/notices", "notices"],
  ["/staff/audit", "audit"],
  ["/staff/compliance", "compliance"],
  ["/staff/launch", "launch"],
  ["/staff/platform", "platform"],
  ["/staff/outbound", "outbound"],
];
export function activeNav(path: string): string {
  const p = path.split("?")[0] ?? "";
  for (const [prefix, key] of AREAS) if (p === prefix || p.startsWith(`${prefix}/`)) return key;
  return "overview";
}
