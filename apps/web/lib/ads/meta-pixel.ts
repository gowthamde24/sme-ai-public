/**
 * Meta's pixel for the early-access form's optional "Tell Meta that I signed up" tick (docs/contracts/ad-measurement.md, the browser half; owner's words of 11 Dec 2026). The pixel is loaded ONLY after the visitor
 * ticks the box, is given no form data (no advanced matching, `autoConfig` off so it reads no buttons or fields) and sends one thing: `Lead`, with the same `eventID` the server sends, so Meta counts the two as one.
 * The dataset id is a run setting (`META_PIXEL_ID`, read on the server: lib/ads/meta-pixel-setting.ts), never written here.
 */

type Fbq = ((...args: unknown[]) => void) & { queue?: unknown[][]; loaded?: boolean; version?: string; push?: unknown; callMethod?: (...args: unknown[]) => void };
declare global {
  interface Window {
    fbq?: Fbq;
    _fbq?: Fbq;
  }
}

const SRC = "https://connect.facebook.net/en_US/fbevents.js";
let started: string | null = null;

/** Loads the pixel once for `pixelId` (Meta's own queue stub, then its script) and initialises it without reading the page. Safe to call again. */
export function loadPixel(pixelId: string): void {
  if (typeof window === "undefined") return;
  if (started === pixelId) {
    window.fbq?.("consent", "grant"); // ticked again after an untick
    return;
  }
  started = pixelId;
  if (!window.fbq) {
    const q: Fbq = Object.assign(
      (...args: unknown[]) => {
        if (q.callMethod) q.callMethod(...args);
        else (q.queue ??= []).push(args);
      },
      { queue: [] as unknown[][], loaded: true, version: "2.0" },
    );
    q.push = q;
    window.fbq = q;
    window._fbq = q;
    const s = document.createElement("script");
    s.async = true;
    s.src = SRC;
    document.head.appendChild(s); // our own nonced code adds it: the page's policy ('strict-dynamic') trusts it
  }
  window.fbq("consent", "grant");
  window.fbq("set", "autoConfig", false, pixelId);
  window.fbq("init", pixelId); // no third argument: no advanced matching
}

/** The visitor unticked: Meta's pixel stops sending anything on this page (Meta's own consent call); a new tick grants it again. */
export function revokePixel(): void {
  window.fbq?.("consent", "revoke");
}

/** The sign-up went through: one `Lead`, with the id the server sent too. */
export function trackLead(eventId: string): void {
  window.fbq?.("track", "Lead", {}, { eventID: eventId });
}

/** One id for the browser's event and the server's (8 to 64 of A-Z a-z 0-9 . _ : -). */
export const newEventId = (): string => (typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2, 12)}`);
