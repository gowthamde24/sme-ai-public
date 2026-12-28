import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { Card } from "@/lib/sources/types";

import type { CardsBody, CardsPost } from "./cards-post";
import { SourceCards } from "./SourceCards";

/**
 * The API's rule (services/ai-api/app/lead_sources/consent_tick.py): with JOBS on, EVERY card's connect (a card's `connect`, the IndiaMART key, Facebook's start) needs `consent_confirmed: true`, else 422 `consent_required` and nothing is
 * connected. 27 Dec 2026: Google Ads, missed calls and the portals' e-mail posted without it and could not be turned on. This walks through every card that can be connected here against that rule, so no card can lose its tick again.
 */
const base = { detail: null, received7d: 0, receivedTotal: 0, lastReceivedAt: null, problem: null, available: true, state: "off" as const, canTest: false, canDisconnect: false, testLabel: null, costPerLeadPaise: null, costSource: null, status: "not_connected" as const, headline: "Not connected" };
const CARDS: Record<string, Card> = {
  website: { ...base, kind: "website", action: "copy_snippet" } as Card,
  missed_calls: { ...base, kind: "missed_calls", action: "copy_address" } as Card,
  google_ads: { ...base, kind: "google_ads", action: "copy_address" } as Card,
  email_forward: { ...base, kind: "email_forward", action: "copy_address", testLabel: "Send a test e-mail" } as Card,
  indiamart: { ...base, kind: "indiamart", action: "paste_key" } as Card,
  meta: { ...base, kind: "meta", action: "oauth" } as Card,
};
/** what the user presses first (cards that open a panel), and the button that connects (English: no words given) */
const FLOW: Record<string, { open: string | null; connect: string; op: string }> = {
  website: { open: "Get the snippet", connect: "Turn on the website form", op: "connect" },
  missed_calls: { open: null, connect: "Turn on", op: "connect" },
  google_ads: { open: null, connect: "Turn on", op: "connect" },
  email_forward: { open: null, connect: "Turn on", op: "connect" },
  indiamart: { open: "Paste your key", connect: "Save key", op: "indiamart_key" },
  meta: { open: "Connect", connect: "Continue with Facebook", op: "meta_connect" },
};
let calls: CardsBody[] = [];
const api = (async (b: CardsBody) => {
  calls.push(b);
  if (b.op === "cards") return { ok: true, data: [] };
  if (b.op === "connect" || b.op === "indiamart_key" || b.op === "meta_connect") return "consentConfirmed" in b && b.consentConfirmed === true ? { ok: true, data: b.op === "meta_connect" ? "https://example.test/x" : b.op === "indiamart_key" ? { status: "connected", hint: "" } : null } : { ok: false, error: "consent_required" };
  return { ok: true, data: null };
}) as unknown as CardsPost;
afterEach(() => {
  cleanup();
  calls = [];
});

describe("every card's connect against the API's consent rule", () => {
  it.each(Object.keys(CARDS))("%s: the button waits for the tick, then sends the tick and is accepted", async (kind) => {
    const flow = FLOW[kind];
    render(<SourceCards initial={[CARDS[kind]]} endpoint="/e" base="/app/tenants/T" metaReturn={false} post={api} consentTick openCard={flow.open ? (kind as never) : null} />);
    if (flow.open) {
      const opener = screen.queryByRole("button", { name: flow.open });
      if (opener && opener.getAttribute("aria-expanded") === "false") fireEvent.click(opener);
    }
    const go = await screen.findByRole("button", { name: flow.connect });
    if (kind === "indiamart") fireEvent.change(document.getElementById("sc-key") as HTMLInputElement, { target: { value: "abcdefgh1234" } });
    expect(go).toBeDisabled();
    expect(document.querySelector('[data-part="consent-tick"]')).not.toBeNull();
    fireEvent.click(document.querySelector('[data-part="consent-tick"] input[type="checkbox"]') as HTMLInputElement);
    expect(go).toBeEnabled();
    fireEvent.click(go);
    await waitFor(() => expect(calls.some((c) => c.op === flow.op)).toBe(true));
    const sent = calls.find((c) => c.op === flow.op) as { consentConfirmed?: true };
    expect(sent.consentConfirmed).toBe(true);
    expect(screen.queryByRole("alert")).toBeNull();
  });
  it("without the tick flag (JOBS off) nothing is asked and nothing extra is sent", async () => {
    render(<SourceCards initial={[CARDS.google_ads]} endpoint="/e" base="/app/tenants/T" metaReturn={false} post={api} />);
    const go = await screen.findByRole("button", { name: "Turn on" });
    expect(go).toBeEnabled();
    fireEvent.click(go);
    await waitFor(() => expect(calls.some((c) => c.op === "connect")).toBe(true));
    expect((calls.find((c) => c.op === "connect") as { consentConfirmed?: true }).consentConfirmed).toBeUndefined();
  });
  it("Google Ads shows the steps for somebody who has never done it, with a key word ready to copy and the consent box named", () => {
    render(<SourceCards initial={[CARDS.google_ads]} endpoint="/e" base="/app/tenants/T" metaReturn={false} post={api} consentTick />);
    expect(document.querySelectorAll('[data-part="google-steps"] ol li')).toHaveLength(6);
    expect(document.getElementById("sc-ga-key")).not.toBeNull();
  });
});
