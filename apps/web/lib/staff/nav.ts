/** The staff console's menu: the areas, their addresses and who may open each (server markup: kept out of words.ts, which the dialogs load in the browser). */
export const NAV = [
  { key: "overview", label: "Overview", href: "/staff" },
  { key: "businesses", label: "Businesses", href: "/staff/businesses" },
  { key: "support", label: "Support", href: "/staff/support" },
  { key: "money", label: "Money", href: "/staff/invoices" },
  { key: "promo-codes", label: "Promo codes", href: "/staff/promo-codes" },
  { key: "contacts", label: "Contact requests", href: "/staff/contacts" },
  { key: "early-access", label: "Waitlist", href: "/staff/early-access" },
  // the owner's analysis (13 Dec 2026, work order item 3): a group of its own in the menu; a viewer sees only these
  { key: "signups", label: "Sign-ups", href: "/staff/signups", group: "Analysis" },
  { key: "funnel", label: "Funnel", href: "/staff/funnel" },
  { key: "usage", label: "Usage & cost", href: "/staff/usage" },
  { key: "ai-watch", label: "AI watch", href: "/staff/ai-watch" },
  { key: "health", label: "Customer health", href: "/staff/health" },
  { key: "support-numbers", label: "Support stats", href: "/staff/support-numbers" },
  { key: "launch", label: "Launch", href: "/staff/launch", group: "Admin" },
  { key: "platform", label: "Platform", href: "/staff/platform" },
  { key: "outbound", label: "Outgoing calls", href: "/staff/outbound" },
  { key: "alerts", label: "Alerts", href: "/staff/alerts" },
  { key: "numbers", label: "Numbers and channels", href: "/staff/numbers" },
  { key: "notices", label: "Notices", href: "/staff/notices" },
  { key: "team", label: "Team", href: "/staff/team" },
  { key: "compliance", label: "Compliance", href: "/staff/compliance" },
  { key: "privacy", label: "Privacy", href: "/staff/privacy" },
  { key: "audit", label: "Audit log", href: "/staff/audit" },
] as const;
export type NavKey = (typeof NAV)[number]["key"];

/** The menu items each role may open (the API decides again on every read); anything else is drawn greyed out, and not at all for a viewer. */
/** What a viewer may open (C1: counts only, sign-ups and funnel). */
export const ANALYSIS_KEYS: readonly NavKey[] = ["signups", "funnel"];
export function navOpen(key: NavKey, role: string): boolean {
  if (role === "viewer") return ANALYSIS_KEYS.includes(key);
  if (key === "money") return role !== "support";
  if (key === "promo-codes") return role === "owner" || role === "support" || role === "finance";
  if (key === "contacts" || key === "early-access") return role !== "finance";
  if (key === "signups" || key === "funnel") return role === "owner";
  if (key === "usage") return role === "owner" || role === "finance";
  if (key === "health" || key === "support-numbers" || key === "ai-watch" || key === "notices") return role === "owner" || role === "support";
  if (key === "team" || key === "audit") return role === "owner";
  // 16 Dec 2026 (C1's admin-privacy-requests.md, admin-numbers-channels.md): privacy is owner and support; numbers and channels may be read by finance too (only the owner changes dates)
  if (key === "privacy") return role === "owner" || role === "support";
  if (key === "numbers") return role === "owner" || role === "support" || role === "finance";
  // 18 Dec 2026 (staff console parity, P0): Alerts opens to everyone the database lets read and acknowledge the list (owner, support, finance; acknowledge for support from C1's migration 998390)
  if (key === "alerts") return role === "owner" || role === "support" || role === "finance";
  if (key === "launch") return role === "owner" || role === "support";
  // 18 Dec 2026 (staff console P0, C1's #1572): the Platform page is read by owner, support and finance
  if (key === "platform") return role === "owner" || role === "support" || role === "finance";
  if (key === "outbound") return role === "owner" || role === "support" || role === "finance";
  return true;
}
