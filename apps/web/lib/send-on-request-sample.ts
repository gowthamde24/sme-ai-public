import type { SendLog, SendSettings } from "@/lib/api/send-on-request";

/** SEND_ON_REQUEST_SCREENS=mock (review pictures and tests only): made-up rows, in the contract's shapes. */
export const SAMPLE_SEND_SETTINGS: SendSettings = { types: { photos: true, catalogue: false, booking_details: false, quote: false }, dailyLimit: 5, sending: { connected: false, reason: "whatsapp_not_connected" } };
const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
export const SAMPLE_SEND_LOG: SendLog = {
  items: [
    { id: id(1), at: "2026-12-01T05:10:00Z", leadId: id(11), name: "Sample Person A", type: "photos", what: ["Sample maroon saree"], outcome: "not_sent", reason: "not_connected" },
    { id: id(2), at: "2026-11-30T12:40:00Z", leadId: id(12), name: null, type: "quote", what: [], outcome: "asked_you", reason: "money" },
  ],
  nextCursor: null,
};
