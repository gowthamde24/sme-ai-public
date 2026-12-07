/**
 * The places a lead can come from, as the API's closed words for "Which leads to send" (C1's crm-push.md). A module of its own on purpose: the choice lives in the card's lazy chunk, and this list must not ride into the first load with the rest of lib/api/crm-push.
 */
export const SEND_SOURCES = ["manual", "website_form", "meta_lead_ads", "indiamart", "justdial", "excel_upload", "google_sheet", "pasted_list", "vcard", "walk_in", "whatsapp", "phone_call", "developer_api", "developer_api_unproven", "crm_import"] as const;
export type SendSource = (typeof SEND_SOURCES)[number];
