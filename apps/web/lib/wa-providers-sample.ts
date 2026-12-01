import type { ProviderRow } from "@/lib/api/wa-providers";

/** WA_PROVIDER_SCREENS=mock (review pictures and tests only): made-up providers in the contract's shapes. Nothing is sent or stored. */
export const SAMPLE_PROVIDERS: ProviderRow[] = [
  { provider: "interakt", available: true, status: "connected", keyLast4: "a1b2", connectedAt: "2026-12-01T05:10:00Z", capabilities: { sendTemplate: true, receiveMessages: false, deliveryStatus: false }, planNote: "Needs the Growth plan or above for the API; incoming messages need Advanced.", checklist: [{ id: "provider_autoreply_off", done: true }, { id: "webhook_set", done: false }], webhookUrl: "https://api.example.invalid/v1/webhooks/interakt/sample-token-0000" },
  { provider: "aisensy", available: true, status: "not_connected", keyLast4: null, connectedAt: null, capabilities: { sendTemplate: true, receiveMessages: false, deliveryStatus: false }, planNote: "Sending only: replies to your customers are not seen here.", checklist: [{ id: "provider_autoreply_off", done: false }], webhookUrl: null },
  { provider: "wati", available: false, status: "not_connected", keyLast4: null, connectedAt: null, capabilities: { sendTemplate: false, receiveMessages: false, deliveryStatus: false }, planNote: null, checklist: [], webhookUrl: null },
  { provider: "gupshup", available: false, status: "not_connected", keyLast4: null, connectedAt: null, capabilities: { sendTemplate: false, receiveMessages: false, deliveryStatus: false }, planNote: null, checklist: [], webhookUrl: null },
];
