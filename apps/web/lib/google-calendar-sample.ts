import type { CalendarStatus } from "@/lib/api/google-calendar";

/** GOOGLE_CALENDAR_SCREENS=mock (review pictures and tests only): a made-up connected calendar in the contract's shape. Nothing is sent. */
export const SAMPLE_CALENDAR: CalendarStatus = { configured: true, connected: true, status: "connected", googleEmail: "sample.owner@example.com", writeEvents: true, blockBusy: false, lastSyncedAt: "2026-12-01T10:00:00Z", lastError: null };
