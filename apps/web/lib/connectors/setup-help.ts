/**
 * "Have us set it up" (owner, 5 Dec 2026): on every connector card and every guide, one plain link that opens OUR support chat on WhatsApp with one fixed sentence naming the tool (`/app/support/whatsapp?page=connectors&tool=<key>`).
 * The key comes from this CLOSED list and only the list's own name reaches the sentence: nothing typed by the person is in the address. This system sends nothing: the person presses send in their own WhatsApp.
 * (A small box that stores the request and says "we will call you" comes when the API has a route for it.)
 */
export const SETUP_TOOLS: Record<string, string> = {
  hubspot: "HubSpot",
  zoho_crm: "Zoho CRM",
  salesforce: "Salesforce",
  pipedrive: "Pipedrive",
  freshsales: "Freshsales",
  leadsquared: "LeadSquared",
  selldo: "Sell.Do",
  kylas: "Kylas",
  bitrix24: "Bitrix24",
  airtable: "Airtable",
  notion: "Notion",
  google_sheets: "Google Sheets",
  sheet: "Google Sheet",
  sheets: "Google Sheet",
  form: "my website form",
  website: "my website form",
  facebook: "Facebook lead ads",
  meta: "Facebook lead ads",
  whatsapp: "WhatsApp",
  google_ads: "Google Ads lead forms",
  indiamart: "IndiaMART",
  portals: "JustDial and other portals",
  email_forward: "JustDial and other portals",
  files: "my Excel or CSV file",
  missed_calls: "missed calls",
  click_whatsapp: "Click-to-WhatsApp ads",
  click_to_whatsapp: "Click-to-WhatsApp ads",
  web_address: "a web address for my results",
  webhooks: "a web address for my results",
  google_calendar: "Google Calendar",
  calendly: "Calendly",
  calcom: "Cal.com",
};

/** The address of the support chat for a tool, or the plain support chat when the tool is not on the list. */
/** A row's id may carry its group (`out-hubspot`): the tool is the word after it. */
const plain = (tool: string): string => tool.replace(/^(in|out|cal)[:-]/, "");
export const setupHref = (tool: string): string => (Object.hasOwn(SETUP_TOOLS, plain(tool)) ? `/app/support/whatsapp?page=connectors&tool=${plain(tool)}` : "/app/support/whatsapp?page=connectors");
/** The one fixed sentence for a tool of the list, or null for anything else. */
export const setupName = (tool: string | null): string | null => (tool !== null && Object.hasOwn(SETUP_TOOLS, plain(tool)) ? SETUP_TOOLS[plain(tool)] : null);
