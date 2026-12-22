import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }) }));

import { appDict } from "@/i18n/app";
import { wordsFor } from "@/i18n/app-words";
import { parseStatus, type KycStatus } from "@/lib/api/business-kyc";
import { parseOwn, parseOwnListAndRent } from "@/lib/api/numbers";
import { callsPaused, type OwnNumber } from "@/lib/phone-picker/types";

import { Forwarding } from "./Forwarding";
import { KycInline, holdShort, type VerifyActions } from "./KycFlow";
import { PhoneNumberSimple } from "./PhoneNumberSimple";
import { PhonePicker } from "./PhonePicker";
import { VerifyBusiness } from "./VerifyBusiness";

afterEach(cleanup);
const WORDS = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("pick.") || k.startsWith("phn.")));
const PAUSED = "While your business is being checked, calls are paused.";
const ROW = { number: "+919429492465", display: "+91 94294 92465", type: "mobile", state: "kyc_pending", label: null };
const own = (over: Partial<OwnNumber> = {}): OwnNumber => ({ number: "+919429492465", display: "+91 94294 92465", type: "mobile", state: "kyc_pending", label: null, ...over });
const STATUS = (over: Partial<KycStatus> = {}): KycStatus => ({ state: "not_started", accountType: null, step: null, steps: {}, missing: [], reason: null, ...over });
const actions = (over: Partial<VerifyActions> = {}): VerifyActions => ({
  status: vi.fn(async () => null),
  start: vi.fn(async () => ({ ok: true as const, data: STATUS({ state: "created" }) })),
  details: vi.fn(),
  pan: vi.fn(),
  gst: vi.fn(),
  aadhaar: vi.fn(),
  submit: vi.fn(),
  uploadUrl: "/up",
  creditsHref: "/app/tenants/t1/billing",
  ...over,
}) as VerifyActions;

describe("GET /numbers takes_real_calls (C1's #1709, app audit item 15): read only as a real true/false", () => {
  it("keeps true and false, and leaves a missing or odd value out (never read as false)", () => {
    expect(parseOwn({ ...ROW, takes_real_calls: true }).takesRealCalls).toBe(true);
    expect(parseOwn({ ...ROW, takes_real_calls: false }).takesRealCalls).toBe(false);
    expect("takesRealCalls" in parseOwn(ROW)).toBe(false);
    expect("takesRealCalls" in parseOwn({ ...ROW, takes_real_calls: "true" })).toBe(false);
    expect("takesRealCalls" in parseOwn({ ...ROW, takes_real_calls: null })).toBe(false);
  });
  it("'calls are paused' only for false AND the state kyc_pending", () => {
    expect(callsPaused(own({ takesRealCalls: false }))).toBe(true);
    expect(callsPaused(own())).toBe(false); // missing
    expect(callsPaused(own({ takesRealCalls: true }))).toBe(false);
    expect(callsPaused(own({ takesRealCalls: false, state: "calls_on" }))).toBe(false);
    expect(callsPaused(null)).toBe(false);
  });
  it("the list and the rent come from the same answer; no rent fields = no rent warning", () => {
    expect(parseOwnListAndRent({ numbers: [ROW] }).rent).toBeNull();
    expect(parseOwnListAndRent({ numbers: [ROW], next_rent_paise: 49900, next_rent_due_on: "2027-01-18", rent_shortfall_paise: 41100 }).rent).toEqual({ duePaise: 49900, dueOn: "2027-01-18", shortfallPaise: 41100 });
  });
});

describe("the forwarding codes ('Keep your shop number too')", () => {
  it("shows the code for the number and the switch-off code; Jio says where to look", () => {
    render(<Forwarding words={WORDS} number="+919429492465" />);
    expect(document.querySelector('[data-part="code-on"]')?.textContent).toBe("**61*+919429492465#");
    fireEvent.change(screen.getByLabelText("Your phone company"), { target: { value: "jio" } });
    expect(document.querySelector('[data-part="code-none"]')).not.toBeNull();
  });
  it("the picker still shows them for a working number, and not while the business is checked", () => {
    const actionsP = { search: vi.fn(), claim: vi.fn(), poll: vi.fn(async () => null) };
    render(<PhonePicker words={WORDS} actions={actionsP} own={own({ state: "calls_on", takesRealCalls: true })} canEdit />);
    expect(document.querySelector('[data-part="forwarding"]')).not.toBeNull();
    cleanup();
    render(<PhonePicker words={WORDS} actions={actionsP} own={own({ takesRealCalls: false })} canEdit />);
    expect(document.querySelector('[data-part="forwarding"]')).toBeNull();
    expect(document.querySelector('[data-part="ready-line"]')?.textContent).toBe(PAUSED);
    cleanup();
    // takes_real_calls missing: today's words
    render(<PhonePicker words={WORDS} actions={actionsP} own={own()} canEdit />);
    expect(document.querySelector('[data-part="ready-line"]')?.textContent).toBe("+91 94294 92465 is yours. It starts working after your business is verified.");
  });
});

describe("'While your business is being checked, calls are paused' on the other number views", () => {
  it("Verify your business: the note says paused for false + kyc_pending, today's note otherwise", () => {
    render(<VerifyBusiness words={WORDS} status={STATUS({ state: "created", accountType: "individual" })} own={own({ takesRealCalls: false })} canEdit actions={actions()} buyHref="/b" />);
    expect(document.querySelector('[data-part="verify-note"]')?.textContent).toBe(PAUSED);
    cleanup();
    render(<VerifyBusiness words={WORDS} status={STATUS({ state: "created", accountType: "individual" })} own={own()} canEdit actions={actions()} buyHref="/b" />);
    expect(document.querySelector('[data-part="verify-note"]')?.textContent).toBe(appDict("en")["pick.kyc.blocked"]);
  });
  it("the page without a picker: the calls row says paused only with the API's false", () => {
    const w = wordsFor("en", ["phn.", "pick.type.short.", "pick.paused"]);
    render(<PhoneNumberSimple words={w} own={own({ takesRealCalls: false })} />);
    expect(document.querySelector('[data-part="calls-state"]')?.textContent).toBe(PAUSED);
    cleanup();
    render(<PhoneNumberSimple words={w} own={own()} />);
    expect(document.querySelector('[data-part="calls-state"]')?.textContent).toBe("Not active until verified");
  });
});

describe("KYC hold (C1's #1709 hold_paise, can_afford; app audit item 13)", () => {
  it("reads the two fields only when they have the right type", () => {
    const base = { state: "not_started", account_type: null, step: null, steps: {}, missing: [], reason: null };
    expect(parseStatus({ ...base, hold_paise: 49900, can_afford: false })).toMatchObject({ holdPaise: 49900, canAfford: false });
    const none = parseStatus(base);
    expect("holdPaise" in none || "canAfford" in none).toBe(false);
    const odd = parseStatus({ ...base, hold_paise: "499", can_afford: "no" });
    expect("holdPaise" in odd || "canAfford" in odd).toBe(false);
    expect("holdPaise" in parseStatus({ ...base, hold_paise: 499.5 })).toBe(false);
  });
  it("short only with can_afford false AND an amount above 0", () => {
    expect(holdShort(STATUS({ canAfford: false, holdPaise: 49900 }))).toBe(49900);
    expect(holdShort(STATUS({ canAfford: true, holdPaise: 49900 }))).toBeNull();
    expect(holdShort(STATUS({ holdPaise: 49900 }))).toBeNull();
    expect(holdShort(STATUS({ canAfford: false }))).toBeNull(); // no amount: never guessed
    expect(holdShort(STATUS({ canAfford: false, holdPaise: 0 }))).toBeNull();
  });
  it("Verify your business: 'You need ₹499 in credits first' and Add credits instead of Start, with the API's amount", () => {
    render(<VerifyBusiness words={WORDS} status={STATUS({ canAfford: false, holdPaise: 49900 })} own={own()} canEdit actions={actions()} buyHref="/b" />);
    expect(screen.getByText("You need ₹499 in credits first.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Add credits" })).toHaveAttribute("href", "/app/tenants/t1/billing");
    expect(document.querySelector('[data-part="start-account"]')).toBeNull();
    cleanup();
    render(<VerifyBusiness words={WORDS} status={STATUS({ canAfford: false, holdPaise: 12345 })} own={own()} canEdit actions={actions()} buyHref="/b" />);
    expect(screen.getByText("You need ₹123.45 in credits first.")).toBeInTheDocument();
  });
  it.each([
    ["can_afford true", { canAfford: true, holdPaise: 49900 }],
    ["both missing", {}],
    ["can_afford false without an amount", { canAfford: false }],
  ])("Verify your business, %s: Start as today", (_n, over) => {
    render(<VerifyBusiness words={WORDS} status={STATUS(over as Partial<KycStatus>)} own={own()} canEdit actions={actions()} buyHref="/b" />);
    expect(document.querySelector('[data-part="start-account"]')).not.toBeNull();
    expect(document.querySelector('[data-part="hold-short"]')).toBeNull();
  });
  it("the inline verification in Get a phone number does the same", () => {
    const t = (k: string, v?: Record<string, string | number>) => (WORDS[k] ?? k).replace(/\{(\w+)\}/g, (_, n) => String(v?.[n] ?? ""));
    render(<KycInline t={t} status={STATUS({ canAfford: false, holdPaise: 49900 })} actions={actions()} canEdit account="individual" fullName="Asha" onState={() => undefined} />);
    expect(screen.getByText("You need ₹499 in credits first.")).toBeInTheDocument();
    expect(document.querySelector('[data-part="start-inline"]')).toBeNull();
    cleanup();
    render(<KycInline t={t} status={STATUS()} actions={actions()} canEdit account="individual" fullName="Asha" onState={() => undefined} />);
    expect(document.querySelector('[data-part="start-inline"]')).not.toBeNull();
  });
});
