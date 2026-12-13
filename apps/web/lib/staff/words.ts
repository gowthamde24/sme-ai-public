/**
 * The words of the staff console. English only, on purpose: it is Stack19's own internal screen (owner, 13 Nov 2026), not the shop app, so it has no entries in i18n/strings and no Telugu, Kannada or Hindi. Internal screens MAY name providers and show our costs; the shop
 * app never does. Client-safe: no request API, nothing imported.
 */
export const NAV = [
  { key: "overview", label: "Overview", href: "/staff" },
  { key: "businesses", label: "Businesses", href: "/staff/businesses" },
  { key: "support", label: "Support", href: "/staff/support" },
  { key: "money", label: "Money", href: "/staff/invoices" },
  { key: "contacts", label: "Contact requests", href: "/staff/contacts" },
  { key: "early-access", label: "Early access requests", href: "/staff/early-access" },
  // the owner's analysis (13 Dec 2026, work order item 3): a group of its own in the menu; a viewer sees only these
  { key: "signups", label: "Sign-ups", href: "/staff/signups", group: "Analysis" },
  { key: "funnel", label: "Funnel", href: "/staff/funnel" },
  { key: "usage", label: "Usage & cost", href: "/staff/usage" },
  { key: "health", label: "Customer health", href: "/staff/health" },
  { key: "support-numbers", label: "Support numbers", href: "/staff/support-numbers" },
  { key: "team", label: "Team", href: "/staff/team", group: "Admin" },
  { key: "compliance", label: "Compliance" },
  { key: "audit", label: "Audit log" },
] as const;
export type NavKey = (typeof NAV)[number]["key"];

/** The menu items each role may open (the API decides again on every read); anything else is drawn greyed out, and not at all for a viewer. */
/** What a viewer may open (C1: counts only, sign-ups and funnel). */
export const ANALYSIS_KEYS: readonly NavKey[] = ["signups", "funnel"];
export function navOpen(key: NavKey, role: string): boolean {
  if (role === "viewer") return ANALYSIS_KEYS.includes(key);
  if (key === "money") return role !== "support";
  if (key === "contacts" || key === "early-access") return role !== "finance";
  if (key === "signups" || key === "funnel") return role === "owner";
  if (key === "usage") return role === "owner" || role === "finance";
  if (key === "health" || key === "support-numbers") return role === "owner" || role === "support";
  if (key === "team") return role === "owner";
  return true;
}

export const CONTACTS = {
  title: "Contact requests",
  logged: "Messages from the public “Talk to us” form, newest first. Every time this page is read, it is written to the staff log.",
  empty: "No messages.",
  ist: "IST",
  goodTime: "Good time:",
  callOk: "Ticked: may be called about this enquiry.",
  callNo: "Did not tick “call me”: reply in writing.",
  notRoleTitle: "Not for your role",
  notRole: "Contact requests are read by the owner and support staff.",
};

export const ROLE_BADGE: Record<string, string> = { owner: "OWNER", support: "SUPPORT", finance: "FINANCE", viewer: "VIEWER" };

export const CHANNEL: Record<string, string> = { phone: "Phone", whatsapp: "WhatsApp", chat: "Chat", email: "Email" };
export const PRIORITY: Record<string, string> = { urgent: "Urgent", high: "High", normal: "Normal" };
export const STATUS: Record<string, string> = { not_live: "Not live", in_training: "In training", live: "Live", paused: "Paused" };

/** Our providers as the console names them (internal only) and what each does for us. */
export const PROVIDER: Record<string, string> = { cartesia: "Cartesia", sarvam: "Sarvam", voicelink: "VoiceLink", anthropic: "Anthropic", meta: "Meta", google: "Google" };
export const PROVIDER_ROLE: Record<string, string> = {
  voice: "Voice (TTS)",
  speech_to_text: "Speech-to-text",
  calls_and_numbers: "Calls & numbers",
  ai_model: "AI model",
  whatsapp: "WhatsApp",
  lead_search: "Lead search",
};

export const HEALTH_WORD: Record<string, string> = { healthy: "Healthy", degraded: "Degraded", down: "Down", unknown: "Not measured" };

/** The status of a ticket, as the inbox writes it. */
export const TICKET_STATUS: Record<string, string> = { active: "Active", open: "Open", waiting: "Waiting for the shop", closed: "Closed" };

/** Phase 2 screens (support inbox + thread, businesses, pause / resume, goodwill credit, unmask). */
export const SUP = {
  inboxTitle: "Support",
  inboxNone: "No tickets here.",
  inboxMore: (n: number) => `${n} more not shown`,
  notForRole: "This area is not for your role.",
  notForRoleBody: "Support tickets are for the owner and support staff.",
  back: "← Support",
  threadNone: "No messages yet. Write the first one below.",
  savedNotSent: "Saved on the ticket, not sent yet",
  noteTag: "Internal note",
  replyTag: "Reply",
  requestTag: "From the business",
  replyLabel: "Write a reply or a note",
  sendReply: "Save reply",
  sendNote: "Save internal note",
  kindReply: "Reply to the shop",
  kindNote: "Internal note (staff only)",
  replyHelp: "On a question from the app's Get help, the shop reads your reply there. On other tickets a reply is saved here only.",
  replyEmpty: "Write something first (up to 4,000 characters).",
  replyClosed: "This ticket is closed. Reopen it first.",
  replyFailed: "Could not save. Try again.",
  statusLabel: "Status",
  assignLabel: "Assigned to",
  assignMe: "Assign to me",
  unassign: "Unassign",
  unassigned: "Nobody",
  changeFailed: "Could not change that. Try again.",
  notFound: "That ticket was not found.",
  listBusiness: "Business",
  listSubject: "What it is about",
  listWaiting: "Waiting",
  listAssignee: "Assigned to",
  businessesTitle: "Businesses",
  businessesSearch: "Search by business name, town or id",
  businessesSearchGo: "Search",
  businessesNone: "No businesses found.",
  businessesMore: "More businesses than shown. Narrow the search.",
  colBusiness: "Business",
  colPlan: "Plan",
  colBalance: "Balance",
  colStatus: "Status",
  colActivity: "Last activity",
  colAction: "Action",
  pause: "Pause assistant",
  resume: "Resume assistant",
  pauseTitle: (name: string) => `Pause the assistant of ${name}?`,
  pauseIntro: "It stops answering inbound calls until you resume it. The shop owner sees \"Stack19 support paused your assistant\" with your reason, and cannot go live again meanwhile.",
  resumeTitle: (name: string) => `Resume the assistant of ${name}?`,
  resumeIntro: "It goes back to what it was before the pause. The shop owner sees \"Stack19 support resumed your assistant\" with your reason.",
  pauseGo: "Pause now",
  resumeGo: "Resume now",
  resumeNothing: "There is nothing of support's to lift here (the shop owner paused it themselves).",
  pauseFailed: "Could not do that. Try again.",
  credit: "Goodwill credit",
  creditTitle: (name: string) => `Add a goodwill credit to ${name}`,
  creditIntro: "A gesture on the balance: no invoice, no GST. Up to ₹1,000 a time and ₹3,000 per business in 30 days. The shop owner sees \"Stack19 added a goodwill credit to your balance\".",
  creditAmount: "Amount in ₹ (100 to 1,000)",
  creditAgain: "Type the amount again",
  creditReason: "Why? (always needed for money, 3 to 300 characters)",
  creditGo: "Add credit",
  creditBadAmount: "Enter a whole number of rupees from 100 to 1,000.",
  creditMismatch: "The two amounts are not the same.",
  creditNeedReason: "Choose a reason and say why, in 3 to 300 characters.",
  creditLimit: "That would pass the limit: ₹1,000 a time and ₹3,000 per business in 30 days.",
  creditFailed: "Could not add the credit. Nothing was added. Try again.",
  creditDone: (credited: string, balance: string) => `Added ${credited}. The balance is now ${balance}.`,
  creditReplayed: "This credit was already added. Nothing more was added.",
  codeTitle: "Enter your authenticator code again",
  codeIntro: "Money needs a fresh code. Enter the 6 digits from your authenticator app.",
  codeLabel: "6-digit code",
  codeGo: "Confirm and add credit",
  codeWrong: "That code did not work. Check it and try again.",
  unmask: "Show real names and numbers",
  unmaskTitle: "Why do you need the real names and numbers?",
  unmaskIntro: "This is a second reason. One look, one log entry; nothing is remembered, so every look asks again. The shop owner sees that support looked at their customers' contact details.",
  unmaskNote: "Say what for (3 to 300 characters)",
  unmaskGo: "Show for this look",
  unmaskBannerTitle: "Unmasked for this look",
  unmaskBannerBody: "Real names and numbers are shown for the calls and chats below. Reload or go back and they are masked again.",
  unmaskHide: "Hide again",
  unmaskFailed: "Could not show them. Try again.",
  accessExpired: "Your access to this business ended. Open it again from the list.",
  supportViewPaused: "Support has paused this assistant.",
} as const;

/** The invoice register and credit notes. */
export const MONEY = {
  title: "Invoices",
  intro: "Every invoice and credit note we issued. Totals are for the whole period and filters, not only this page. CGST, SGST and IGST are 0 while our GSTIN is not set.",
  periods: { month: "Month", quarter: "Quarter", fy: "Financial year", dates: "Dates" },
  month: "Month",
  fy: "Financial year",
  quarter: "Quarter",
  quarters: ["Q1: April to June", "Q2: July to September", "Q3: October to December", "Q4: January to March"],
  from: "From",
  to: "To",
  kind: "Type",
  kindAll: "All types",
  kinds: { subscription: "Plan", topup: "Top-up", payg_fee: "Pay-as-you-go fee", credit_note: "Credit note" },
  search: "Business name or invoice number",
  show: "Show",
  totals: "Totals",
  totalsRows: { invoices: "Invoices", creditNotes: "Credit notes", net: "Invoices less credit notes" },
  cols: { number: "Number", date: "Date", type: "Type", business: "Business", gstin: "GSTIN", taxable: "Taxable", cgst: "CGST", sgst: "SGST", igst: "IGST", gst: "GST", total: "Total", notes: "Credit notes", action: "Action", count: "Count" },
  none: "No invoice or credit note in this period with these filters.",
  next: "Next page",
  first: "Back to the first page",
  csv: "Download CSV",
  zip: "Download ZIP (CSV and PDFs)",
  downloadNote: "The CSV and the ZIP hold every invoice and credit note of the period. The type and search filters do not apply to them.",
  download: { too_many: "That period has more than 200 documents, the most one ZIP holds. Choose a shorter period, or take the CSV.", pdf: "The PDFs cannot be made right now. The CSV download still works.", failed: "The download did not work. Try again in a moment." } as Record<string, string>,
  against: (n: string) => `against ${n}`,
  left: (amount: string) => `${amount} can still be credited`,
  fully: "Fully credited",
  notRoleTitle: "This area is not for your role.",
  notRole: "This area is for the owner and finance staff.",
  raise: "Credit note",
  raiseTitle: (n: string, b: string) => `Credit note against ${n} (${b})`,
  raiseIntro: "A credit note corrects the invoice. It moves no money and no credits: make the refund separately.",
  amount: "Amount in rupees, GST included",
  amountMax: (amount: string) => `At most ${amount}.`,
  refund: "Cashfree refund id (only if the money was already refunded there)",
  reason: "What happened (3 to 300 characters)",
  go: "Raise credit note",
  codeGo: "Confirm and raise credit note",
  done: (n: string, amount: string, against: string) => `Credit note ${n} for ${amount} was raised against ${against}. It moves no money: make the refund separately.`,
  replayed: (n: string) => `This credit note was already raised: ${n}. Nothing new was made.`,
  errAmount: "Enter an amount above zero, with at most two decimal places.",
  errTooLarge: "That is more than can still be credited on this invoice.",
  errRefundId: "A refund id uses letters, numbers, - and _ (6 to 62 characters).",
  errBusy: "A refund of this payment is being processed. Wait a few minutes, then try again.",
  errReason: "Choose a reason and say what happened (3 to 300 characters).",
  errAccess: "Your role cannot raise a credit note.",
  errUnknown: "We could not tell whether the note was raised. Press the button again: the same note is never raised twice.",
  checkGo: "Check open payments",
  checked: (checked: number, settled: number, failed: number) => `Looked up ${checked} open payment${checked === 1 ? "" : "s"}: ${settled} settled, ${failed} failed.`,
  checkFailed: "The payments could not be checked. Try again in a moment.",
} as const;

export const TEXT = {
  tag: "Staff console",
  brand: "Stack19",
  signedOutTitle: "Your staff session ended",
  signedOutBody: "A staff session ends after 30 minutes without activity. Sign in again to continue.",
  signedOutButton: "Sign in again",
  noAccessTitle: "Staff access is required",
  noAccessBody: "This area is for Stack19 staff. If you should have access, ask the owner.",
  unavailableTitle: "The staff console could not load",
  unavailableBody: "Something went wrong on our side. Try again in a minute.",
  tryAgain: "Try again",
  reference: "Reference for support:",
  backToOverview: "Back to Overview",
  privacy: "Every view of a business is logged with a reason. Customer phone numbers and transcripts are masked unless you unmask them (logged separately). The business can see each support view in its own activity log.",
  costsSince: (date: string) => `Costs counted since ${date}. This month's margin is partial.`,
  searchPlaceholder: "Search business, phone, invoice or ticket",
  searchLabel: "Search the staff console",
  searchNone: "Nothing found",
  searchBusinesses: "Businesses",
  searchInvoices: "Invoices",
  searchTickets: "Tickets",
  searchFailed: "Search is not available right now",
  reasonTitle: (name: string) => `Why are you opening ${name}?`,
  reasonIntro: "This is a read-only support view. Your reason is logged, and the business can see that support looked.",
  reasonLegend: "Reason",
  reasonPick: "Choose a reason",
  reasonNote: "What for?",
  reasonNoteMore: "Add a note (optional)",
  reasonChoose: "Choose a reason before you continue.",
  reasonSayWhat: "Say what for, in 3 to 300 characters.",
  reasonOwnerOk: "The business owner must approve support access first.",
  reasonNoAccess: "You do not have access to open this business.",
  reasonFailed: "Could not open the business. Try again.",
  reasonOpen: "Open read-only view",
  reasonCancel: "Cancel",
  view: "View",
  banner: "Support view",
  bannerBody: "Customer names and numbers are masked. This visit is logged with your reason, and the business can see it.",
  accessRequiredTitle: "Open this business from the Overview first",
  accessRequiredBody: "A support view needs a reason, given first. Your access lasts 15 minutes.",
  ownerOkTitle: "The business owner must approve support access first",
  ownerOkBody: "This business asked to approve each support visit. Ask the owner to approve, then open it again.",
} as const;
