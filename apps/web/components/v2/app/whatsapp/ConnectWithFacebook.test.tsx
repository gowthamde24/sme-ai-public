import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import type { FbLoginResponse, FbSdk } from "@/lib/whatsapp/embedded-signup";

import { ConnectWithFacebook, HALF_ANSWER_MS } from "./ConnectWithFacebook";
import { needsFullLoad, reloadDue } from "./ConnectWithFacebook";

afterEach(cleanup);
const WORDS = wordsFor("en", ["wa.", "apierr."]);
const CONFIG = { appId: "APP1", configId: "CFG1", graphVersion: "v25.0" };
const finish = { type: "WA_EMBEDDED_SIGNUP", event: "FINISH", data: { waba_id: "123456789", phone_number_id: "987654321" } };
const post = (data: unknown, origin = "https://www.facebook.com") => act(() => void window.dispatchEvent(new MessageEvent("message", { data: JSON.stringify(data), origin })));

/** A fake Meta SDK: `login` keeps its callback so a test answers when it wants (before or after the window message). */
function fake() {
  let cb: ((r: FbLoginResponse) => void) | null = null;
  const login = vi.fn((c: (r: FbLoginResponse) => void, _options?: Record<string, unknown>) => {
    cb = c;
  });
  const sdk = vi.fn(async () => ({ init: vi.fn(), login }) as FbSdk);
  return { sdk, login, answer: (r: FbLoginResponse) => act(() => cb?.(r)) };
}
const connect = (over?: object) => vi.fn(async (_f?: object) => ({ ok: true as const, data: { connected: true, displayPhone: "+91 98765 43210", verifiedName: "Neelambari Silks", status: "active", ...over } }));
const view = (f: ReturnType<typeof fake>, c = connect(), onConnected = vi.fn()) => {
  render(<ConnectWithFacebook words={WORDS} config={CONFIG} connect={c} onConnected={onConnected} sdk={f.sdk} />);
  return { c, onConnected };
};
const press = async () => {
  await waitFor(() => expect(screen.getByRole("button", { name: "Connect with Facebook" })).toBeEnabled()); // the button is on once the page has checked how it was loaded
    fireEvent.click(screen.getByRole("button", { name: "Connect with Facebook" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Opening Meta…" })).toBeDisabled());
};

describe("Connect with Facebook", () => {
  it("opens Meta's window with our configuration; the code first and then the message connects once, and says the number and the name", async () => {
    const f = fake();
    const { c, onConnected } = view(f);
    expect(f.sdk).not.toHaveBeenCalled();
    await waitFor(() => expect(screen.getByRole("button", { name: "Connect with Facebook" })).toBeEnabled()); // the button is on once the page has checked how it was loaded
    fireEvent.click(screen.getByRole("button", { name: "Connect with Facebook" }));
    await waitFor(() => expect(f.login).toHaveBeenCalled());
    expect(f.sdk).toHaveBeenCalledWith("APP1", "v25.0");
    expect(f.login.mock.calls[0][1]).toMatchObject({ config_id: "CFG1", response_type: "code", extras: { featureType: "whatsapp_business_app_onboarding", sessionInfoVersion: "3" } });
    f.answer({ authResponse: { code: "AQBcodecodecode1234" } });
    expect(c).not.toHaveBeenCalled();
    await post(finish);
    await waitFor(() => expect(c).toHaveBeenCalledWith({ code: "AQBcodecodecode1234", wabaId: "123456789", phoneNumberId: "987654321" }));
    expect(c).toHaveBeenCalledTimes(1);
    expect(await screen.findByText("Connected: +91 98765 43210 Neelambari Silks")).toBeInTheDocument();
    expect(onConnected).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("button", { name: "Connect with Facebook" })).toBeNull();
  });
  it("the message first and then the code works too, and a second FINISH does not connect twice", async () => {
    const f = fake();
    const { c } = view(f);
    await press();
    await post(finish);
    await post(finish);
    expect(c).not.toHaveBeenCalled();
    f.answer({ authResponse: { code: "AQBcodecodecode1234" } });
    await waitFor(() => expect(c).toHaveBeenCalledTimes(1));
  });
  it("a message from another address is ignored", async () => {
    const f = fake();
    const { c } = view(f);
    await press();
    f.answer({ authResponse: { code: "AQBcodecodecode1234" } });
    await post(finish, "https://evil.example");
    expect(c).not.toHaveBeenCalled();
  });
  it("closing the window says nothing was connected: by the CANCEL message, or by a login answer with no code; and the button works again", async () => {
    const f = fake();
    const { c } = view(f);
    await press();
    await post({ type: "WA_EMBEDDED_SIGNUP", event: "CANCEL", data: { current_step: "PHONE" } });
    expect(await screen.findByText(/You closed Meta's window, so nothing was connected/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Connect with Facebook" })).toBeEnabled();
    await waitFor(() => expect(screen.getByRole("button", { name: "Connect with Facebook" })).toBeEnabled()); // the button is on once the page has checked how it was loaded
    fireEvent.click(screen.getByRole("button", { name: "Connect with Facebook" }));
    await waitFor(() => expect(f.login).toHaveBeenCalledTimes(2));
    f.answer({ authResponse: null, status: "unknown" });
    expect(await screen.findByText(/You closed Meta's window/)).toBeInTheDocument();
    expect(c).not.toHaveBeenCalled();
  });
  it("Meta's own reason is shown in words; without one the plain sentence", async () => {
    const f = fake();
    view(f);
    await press();
    await post({ type: "WA_EMBEDDED_SIGNUP", event: "ERROR", data: { error_message: "This number is already registered" } });
    expect(await screen.findByText("It did not work. Meta said: This number is already registered")).toBeInTheDocument();
    cleanup();
    const g = fake();
    view(g);
    await press();
    await post({ type: "WA_EMBEDDED_SIGNUP", event: "ERROR", data: {} });
    expect(await screen.findByText("It did not work. Nothing was connected.")).toBeInTheDocument();
  });
  it("when the SDK cannot be loaded (blocked) it says so and nothing is sent", async () => {
    const c = connect();
    render(<ConnectWithFacebook words={WORDS} config={CONFIG} connect={c} sdk={async () => Promise.reject(new Error("sdk_blocked"))} />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Connect with Facebook" })).toBeEnabled()); // the button is on once the page has checked how it was loaded
    fireEvent.click(screen.getByRole("button", { name: "Connect with Facebook" }));
    expect(await screen.findByText("It did not work. Nothing was connected.")).toBeInTheDocument();
    expect(c).not.toHaveBeenCalled();
  });
  it("a refusal of our API is said in our words (the signup could not be checked) and the button is back", async () => {
    const f = fake();
    const refuse = vi.fn(async () => ({ ok: false as const, kind: "conflict" as const, code: "whatsapp_signup_invalid", error: "x" }));
    render(<ConnectWithFacebook words={WORDS} config={CONFIG} connect={refuse as never} sdk={f.sdk} />);
    await press();
    f.answer({ authResponse: { code: "AQBcodecodecode1234" } });
    await post(finish);
    expect(await screen.findByText("That sign-up could not be checked. Connect again.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Connect with Facebook" })).toBeEnabled();
  });
  it("coexistence: only the app-onboarding event AND an API that supports it send coexistence:true; otherwise the field is left out (the API's model is strict)", async () => {
    const appOnboarding = { ...finish, event: "FINISH_WHATSAPP_BUSINESS_APP_ONBOARDING" };
    const run = async (config: typeof CONFIG & { coexistence?: boolean }, message: unknown) => {
      const f = fake();
      const c = connect();
      render(<ConnectWithFacebook words={WORDS} config={config} connect={c} sdk={f.sdk} />);
      await press();
      f.answer({ authResponse: { code: "AQBcodecodecode1234" } });
      await post(message);
      await waitFor(() => expect(c).toHaveBeenCalledTimes(1));
      const sent = c.mock.calls[0][0];
      cleanup();
      return sent;
    };
    expect(await run({ ...CONFIG, coexistence: true }, appOnboarding)).toEqual({ code: "AQBcodecodecode1234", wabaId: "123456789", phoneNumberId: "987654321", coexistence: true });
    expect(await run({ ...CONFIG, coexistence: false }, appOnboarding)).not.toHaveProperty("coexistence");
    expect(await run({ ...CONFIG, coexistence: true }, finish)).not.toHaveProperty("coexistence");
    expect(await run(CONFIG, appOnboarding)).not.toHaveProperty("coexistence");
  });
  it("Meta's script is NOT in the page before the click, and is added once on the first press (privacy: nothing from Meta loads before that)", async () => {
    const isThere = () => document.querySelector('script[src*="facebook.net"]') !== null;
    delete window.FB;
    expect(isThere()).toBe(false);
    render(<ConnectWithFacebook words={WORDS} config={CONFIG} connect={connect()} />);
    await new Promise((r) => setTimeout(r, 20));
    expect(isThere()).toBe(false);
    expect(window.FB).toBeUndefined();
    await waitFor(() => expect(screen.getByRole("button", { name: "Connect with Facebook" })).toBeEnabled()); // the button is on once the page has checked how it was loaded
    fireEvent.click(screen.getByRole("button", { name: "Connect with Facebook" }));
    await waitFor(() => expect(isThere()).toBe(true));
    document.head.querySelectorAll("script").forEach((el) => el.remove());
  });
});

describe("Connect with Facebook, Embedded Signup version 5 (20 Oct 2026)", () => {
  const V5 = { appId: "APP1", configId: "CFG1", graphVersion: "v25.0", launchExtras: { setup: {}, version: "v5" } };
  const render5 = (f: ReturnType<typeof fake>, c = connect(), config: typeof V5 & { coexistence?: boolean } = V5) => {
    render(<ConnectWithFacebook words={WORDS} config={config} connect={c} sdk={f.sdk} />);
    return c;
  };

  it("passes the API's launch extras to Meta as they are, and sends the account by messaging_account_ids (no waba_id, no number) with is_on_biz_app", async () => {
    const f = fake();
    const c = render5(f);
    await waitFor(() => expect(screen.getByRole("button", { name: "Connect with Facebook" })).toBeEnabled()); // the button is on once the page has checked how it was loaded
    fireEvent.click(screen.getByRole("button", { name: "Connect with Facebook" }));
    await waitFor(() => expect(f.login).toHaveBeenCalled());
    expect(f.login.mock.calls[0][1]).toMatchObject({ config_id: "CFG1", response_type: "code", override_default_response_type: true, extras: { setup: {}, version: "v5" } });
    expect((f.login.mock.calls[0][1]?.extras as Record<string, unknown>).featureType).toBeUndefined();
    f.answer({ authResponse: { code: "AQBcodecodecode1234" } });
    await post({ type: "WA_EMBEDDED_SIGNUP", event: "FINISH", data: { messaging_account_ids: ["111222333"], primary_waac_ids: ["777888999"], is_on_biz_app: false } });
    await waitFor(() => expect(c).toHaveBeenCalledWith({ code: "AQBcodecodecode1234", messagingAccountIds: ["111222333"], isOnBizApp: false }));
    expect(c).toHaveBeenCalledTimes(1);
  });
  it("a number that stays on the WhatsApp Business app (FINISH_WHATSAPP_BUSINESS_APP_ONBOARDING, is_on_biz_app true) says so to the API", async () => {
    const f = fake();
    const c = render5(f);
    await waitFor(() => expect(screen.getByRole("button", { name: "Connect with Facebook" })).toBeEnabled()); // the button is on once the page has checked how it was loaded
    fireEvent.click(screen.getByRole("button", { name: "Connect with Facebook" }));
    await waitFor(() => expect(f.login).toHaveBeenCalled());
    await post({ type: "WA_EMBEDDED_SIGNUP", event: "FINISH_WHATSAPP_BUSINESS_APP_ONBOARDING", data: { messaging_account_ids: ["111222333"], phone_number_id: "987654321", is_on_biz_app: true } });
    f.answer({ authResponse: { code: "AQBcodecodecode1234" } });
    await waitFor(() => expect(c).toHaveBeenCalledWith({ code: "AQBcodecodecode1234", messagingAccountIds: ["111222333"], phoneNumberId: "987654321", isOnBizApp: true }));
  });
  it("the older v4 payload still works against a v5 page (waba_id and the number)", async () => {
    const f = fake();
    const c = render5(f);
    await waitFor(() => expect(screen.getByRole("button", { name: "Connect with Facebook" })).toBeEnabled()); // the button is on once the page has checked how it was loaded
    fireEvent.click(screen.getByRole("button", { name: "Connect with Facebook" }));
    await waitFor(() => expect(f.login).toHaveBeenCalled());
    f.answer({ authResponse: { code: "AQBcodecodecode1234" } });
    await post(finish);
    await waitFor(() => expect(c).toHaveBeenCalledWith({ code: "AQBcodecodecode1234", wabaId: "123456789", phoneNumberId: "987654321" }));
  });
});

describe("a page reached by an in-app move is loaded once for real, so Meta's popup can answer back (22 Dec 2026)", () => {
  const store = () => { const m = new Map<string, string>(); return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), removeItem: (k: string) => void m.delete(k) }; };
  const T = "22222222-2222-4222-8222-222222222222";
  const page = `/app/tenants/${T}/lead-sources/whatsapp`;
  it("loaded directly on the page: no reload", () => {
    expect(needsFullLoad(page, `https://app.stack19.com${page}?x=1`, store())).toBe(false);
  });
  it("loaded on another page (Today) and moved here in the app: reload once; a second time in this tab: never (no loop)", () => {
    const s = store();
    expect(needsFullLoad(page, `https://app.stack19.com/app/tenants/${T}`, s)).toBe(true);
    expect(needsFullLoad(page, `https://app.stack19.com/app/tenants/${T}`, s)).toBe(false);
  });
  it("a later visit in the same tab works again: a real load of the page clears the mark, so the next in-app move reloads once more", () => {
    const s = store();
    expect(needsFullLoad(page, `https://app.stack19.com/app/tenants/${T}`, s)).toBe(true); // in-app move: reload once
    expect(needsFullLoad(page, `https://app.stack19.com${page}`, s)).toBe(false); // the reloaded page (a good load) clears the mark
    expect(needsFullLoad(page, `https://app.stack19.com/app/tenants/${T}`, s)).toBe(true); // a later in-app move in this tab: reload again
    expect(needsFullLoad(page, `https://app.stack19.com/app/tenants/${T}`, s)).toBe(false); // but never twice in a row (no loop)
  });
  it("the button is on at once when no reload is due (no timer), and off while a reload is due", () => {
    expect(reloadDue(page, `https://app.stack19.com${page}`, store())).toBe(false);
    expect(reloadDue(page, `https://app.stack19.com/app/tenants/${T}`, store())).toBe(true);
  });
  it("loaded on the other connect page: no reload (it already has the popup-friendly policy); not a connect page or no load entry or no storage: no reload", () => {
    expect(needsFullLoad(page, `https://app.stack19.com/app/tenants/${T}/integrations/whatsapp`, store())).toBe(false);
    expect(needsFullLoad(`/app/tenants/${T}/settings/all`, `https://app.stack19.com/app/tenants/${T}`, store())).toBe(false);
    expect(needsFullLoad(page, null, store())).toBe(false);
    expect(needsFullLoad(page, `https://app.stack19.com/app/tenants/${T}`, null)).toBe(false);
  });
});

describe("the button is on in the FIRST render, no timer (the screen texts must never depend on timing; CI race on main, 22 Dec 2026)", () => {
  it("20 renders in a row: the button is enabled right after render, without waiting", () => {
    for (let i = 0; i < 20; i++) {
      const { unmount } = render(<ConnectWithFacebook words={WORDS} config={CONFIG} connect={vi.fn()} sdk={vi.fn()} />);
      expect(screen.getByRole("button", { name: "Connect with Facebook" }), `render ${i + 1}`).toBeEnabled();
      unmount();
    }
  });
});

describe("once this document has started its reload, the button stays off (planner's review)", () => {
  it("a render after the reload began (the old page is still there for a moment) has the button off; blocked storage still means no reload and the button on", async () => {
    const { resetReloadState, startReload } = await import("./FullLoadGuard");
    const reload = vi.fn();
    startReload(reload);
    expect(reload).toHaveBeenCalledTimes(1);
    render(<ConnectWithFacebook words={WORDS} config={CONFIG} connect={vi.fn()} sdk={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Connect with Facebook" })).toBeDisabled();
    cleanup();
    resetReloadState();
    render(<ConnectWithFacebook words={WORDS} config={CONFIG} connect={vi.fn()} sdk={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Connect with Facebook" })).toBeEnabled();
    expect(needsFullLoad("/app/tenants/t/lead-sources/whatsapp", "https://app.stack19.com/app/tenants/t", null)).toBe(false); // storage blocked: no reload
  });
});

describe("refusals of the connect say what helps (first-day walk, 25 Dec 2026)", () => {
  const refused = async (code: string) => {
    const f = fake();
    const c = vi.fn(async () => ({ ok: false as const, kind: "conflict" as const, code, error: WORDS["apierr.conflict"] }));
    render(<ConnectWithFacebook words={WORDS} config={CONFIG} connect={c as never} sdk={f.sdk} />);
    await press();
    f.answer({ authResponse: { code: "AQBcodecodecode1234" } });
    await post(finish);
    return (await waitFor(() => document.querySelector('[data-part="fb-failed"]')!)) as HTMLElement;
  };
  it.each([
    ["whatsapp_number_pin", /Turn off two-step verification for it in WhatsApp Manager, then connect again/],
    ["whatsapp_number_wait", /Wait a while before you connect it again/],
    ["whatsapp_coexistence_off", /Use a number that is not in the app/],
    ["conflict", /could not be connected to this business\. If it is already connected to another business in this app, disconnect it there first/],
  ])("%s", async (code, says) => {
    const box = await refused(code);
    expect(box).toHaveTextContent(says);
    expect(box).not.toHaveTextContent(/Reload the page/);
    expect(box).not.toHaveTextContent(/More choices/);
  });
  it("'wait a while' is not followed by 'press the button again'", async () => {
    expect(await refused("whatsapp_number_wait")).not.toHaveTextContent(/press the button again/);
  });
});

describe("when only one half of Meta's answer arrives (first-day walk, 25 Dec 2026)", () => {
  afterEach(() => void vi.useRealTimers());
  const open = async () => {
    const f = fake();
    const c = connect();
    view(f, c);
    await press();
    vi.useFakeTimers();
    return { f, c };
  };
  const wait = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)));
  const slow = () => document.querySelector('[data-part="fb-slow"]');
  const failed = () => document.querySelector('[data-part="fb-failed"]');

  it.each(["the code", "the account"])("only %s: after a minute it says that Meta has not finished and the button is on again", async (half) => {
    const { f, c } = await open();
    if (half === "the code") f.answer({ authResponse: { code: "AQBcodecodecode1234" } });
    else await post(finish);
    await wait(HALF_ANSWER_MS - 1000);
    expect(slow()).toBeNull();
    await wait(1000);
    expect(slow()).toHaveTextContent("Meta has not finished yet. If its window is still open, finish there. Otherwise press the button again.");
    expect(failed()).toBeNull();
    expect(screen.getByRole("button", { name: "Connect with Facebook" })).toBeEnabled();
    expect(c).not.toHaveBeenCalled();
  });
  it("the account, then a login answer without a code: the same", async () => {
    const { f } = await open();
    await post(finish);
    f.answer({ authResponse: null, status: "unknown" });
    await wait(HALF_ANSWER_MS);
    expect(slow()).not.toBeNull();
  });
  it("Meta's own reason stands when a code still comes after it", async () => {
    const { f } = await open();
    await post({ type: "WA_EMBEDDED_SIGNUP", event: "ERROR", data: { error_message: "This number is already registered" } });
    f.answer({ authResponse: { code: "AQBcodecodecode1234" } });
    await wait(HALF_ANSWER_MS * 2);
    expect(failed()).toHaveTextContent("Meta said: This number is already registered");
  });
  it("nothing yet (the shop is still in Meta's window): no time limit", async () => {
    await open();
    await wait(30 * 60_000);
    expect(slow()).toBeNull();
    expect(failed()).toBeNull();
    expect(screen.getByRole("button", { name: "Opening Meta…" })).toBeDisabled();
  });
  it("a slow second half still connects, before the limit and also after it", async () => {
    for (const late of [HALF_ANSWER_MS - 1000, HALF_ANSWER_MS + 90_000]) {
      const { f, c } = await open();
      await post(finish);
      await wait(late);
      f.answer({ authResponse: { code: "AQBcodecodecode1234" } });
      await wait(0);
      expect(c).toHaveBeenCalledTimes(1);
      expect(screen.getByText(/^Connected: /)).toBeInTheDocument();
      await wait(HALF_ANSWER_MS * 2);
      expect(slow()).toBeNull();
      expect(failed()).toBeNull();
      vi.useRealTimers();
      cleanup();
    }
  });
  it("after a new press, a late answer of the first try is not mixed into the second", async () => {
    const { f, c } = await open();
    await post(finish);
    await wait(HALF_ANSWER_MS);
    const first = f.login.mock.calls[0][0];
    fireEvent.click(screen.getByRole("button", { name: "Connect with Facebook" }));
    await wait(0);
    expect(f.login).toHaveBeenCalledTimes(2);
    act(() => first({ authResponse: { code: "OLDcodecodecode1234" } }));
    await post(finish);
    await wait(0);
    expect(c).not.toHaveBeenCalled();
    f.answer({ authResponse: { code: "NEWcodecodecode1234" } });
    await wait(0);
    expect(c).toHaveBeenCalledWith(expect.objectContaining({ code: "NEWcodecodecode1234" }));
  });
});

describe("after Connected: the way to the four ticks while the shop is not open for real customers (first-day walk, 25 Dec 2026)", () => {
  it("shown only once the number is connected, and only when given", async () => {
    const f = fake();
    render(<ConnectWithFacebook words={WORDS} config={CONFIG} connect={connect()} sdk={f.sdk} door={<a href="https://shop.test/ticks">Open it for my real customers</a>} />);
    expect(screen.queryByRole("link")).toBeNull();
    await press();
    f.answer({ authResponse: { code: "AQBcodecodecode1234" } });
    await post(finish);
    expect(await screen.findByText(/^Connected: /)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open it for my real customers" })).toHaveAttribute("href", "https://shop.test/ticks");
  });
});
