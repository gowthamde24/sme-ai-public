import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: vi.fn() }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));

import type { ProviderReply } from "@/app/app/tenants/[tenantId]/integrations/whatsapp/providers/actions";
import { appDict } from "@/i18n/app";
import { connectBody, parseProviders } from "@/lib/api/wa-providers";
import { SAMPLE_PROVIDERS } from "@/lib/wa-providers-sample";

import { WaProviders, type ProviderActions } from "./WaProviders";

const W = appDict("en") as Record<string, string>;
afterEach(() => {
  cleanup();
  refresh.mockReset();
});
const ok: ProviderReply = { ok: true };
const actions = (over: Partial<ProviderActions> = {}): ProviderActions => ({ connect: vi.fn(async () => ok), test: vi.fn(async () => ok), disconnect: vi.fn(async () => ok), checklist: vi.fn(async () => ok), ...over });
const view = (o: { owner?: boolean; a?: ProviderActions | undefined } = {}) => render(<WaProviders words={W} rows={SAMPLE_PROVIDERS} isOwner={o.owner ?? true} actions={"a" in o ? o.a : actions()} />);
const card = (p: string) => document.querySelector(`[data-provider="${p}"]`) as HTMLElement;

describe("the providers' answer (C1's wa-provider-connectors.md)", () => {
  const raw = { providers: [{ provider: "interakt", available: true, status: "connected", key_last4: "a1b2", connected_at: "2026-12-01T05:00:00Z", capabilities: { send_template: true, receive_messages: false, delivery_status: false }, plan_note: "Needs the Growth plan or above for the API.", checklist: [{ id: "provider_autoreply_off", done: false }, { id: "mystery", done: true }] }, { provider: "wati", available: false, status: "not_connected", key_last4: null, connected_at: null, capabilities: {}, plan_note: null, checklist: [] }] };
  it("reads the rows; a checklist item it does not know is left out; only the last characters of a key are kept", () => {
    const [i, w] = parseProviders(raw);
    expect(i).toMatchObject({ provider: "interakt", status: "connected", keyLast4: "a1b2", capabilities: { sendTemplate: true, receiveMessages: false, deliveryStatus: false } });
    expect(i.checklist).toEqual([{ id: "provider_autoreply_off", done: false }]);
    expect(w).toMatchObject({ provider: "wati", available: false });
    expect(parseProviders({ providers: [{ ...raw.providers[0], key_last4: "a-very-long-value-that-is-not-four-characters" }] })[0].keyLast4).toBeNull();
    expect(() => parseProviders({ providers: [{ ...raw.providers[0], status: "great" }] })).toThrow();
  });
  it("what a connect sends: the key (trimmed), Interakt's webhook secret, AiSensy's campaigns; a key with spaces or too short is refused here", () => {
    expect(connectBody("interakt", { apiKey: " abcdefgh12345 ", webhookSecret: "secret-12345" })).toEqual({ api_key: "abcdefgh12345", webhook_secret: "secret-12345" });
    expect(connectBody("aisensy", { apiKey: "abcdefgh12345", campaigns: [{ template: "visit_reminder", campaignName: "Visit reminder live" }, { template: "", campaignName: "" }] })).toEqual({ api_key: "abcdefgh12345", campaigns: [{ template: "visit_reminder", campaign_name: "Visit reminder live" }] });
    for (const bad of [() => connectBody("interakt", { apiKey: "short" }), () => connectBody("interakt", { apiKey: "has some spaces in it" }), () => connectBody("aisensy", { apiKey: "abcdefgh12345", campaigns: [] }), () => connectBody("wati", { apiKey: "abcdefgh12345" })]) expect(bad).toThrow();
  });
});

describe("the providers screen", () => {
  it("says templates only, shows Interakt and AiSensy to connect and the others as Coming soon with a way to tell us", () => {
    view();
    expect(screen.getByText(/We send only approved templates through your provider, and your provider bills you/)).toBeInTheDocument();
    expect(card("interakt")).not.toHaveAttribute("data-available");
    expect(card("wati")).toHaveAttribute("data-available", "0");
    expect(card("wati")).toHaveTextContent("Coming soon");
    expect(within(card("wati")).getByRole("link", { name: /@/ })).toHaveAttribute("href", expect.stringMatching(/^mailto:/));
    expect(card("gupshup")).toHaveTextContent("Coming soon");
  });
  it("a connected provider: the status, the last four characters, the server's plan note, what it can and cannot do, and that nothing is checked or switched on yet", () => {
    view();
    const c = card("interakt");
    expect(c).toHaveTextContent("Connected");
    expect(c).toHaveTextContent("Key ending a1b2");
    expect(within(c).getByText("Needs the Growth plan or above for the API; incoming messages need Advanced.")).toHaveAttribute("lang", "en");
    expect(c.querySelector('[data-cap="wp.cap.send"]')).toHaveAttribute("data-on", "1");
    expect(c.querySelector('[data-part="wp-not-yet"]')).toHaveTextContent("The key is saved but not checked yet, and sending through this provider is not switched on yet.");
    expect(card("aisensy")).toHaveTextContent("AiSensy is sending only");
  });
  it("the key is write-only: a password box, cleared after it is sent, and never put on screen", async () => {
    const a = actions();
    view({ a });
    const c = card("aisensy");
    const key = within(c).getByLabelText("API key") as HTMLInputElement;
    expect(key.type).toBe("password");
    const go = within(c).getByRole("button", { name: "Connect" });
    expect(go).toBeDisabled();
    fireEvent.change(key, { target: { value: "abcdefgh-the-key-12345" } });
    fireEvent.change(within(c).getByLabelText("Template 1"), { target: { value: "visit_reminder" } });
    fireEvent.change(within(c).getByLabelText("Campaign name 1"), { target: { value: "Visit reminder live" } });
    await act(async () => fireEvent.click(go));
    expect(a.connect).toHaveBeenCalledWith("aisensy", { apiKey: "abcdefgh-the-key-12345", campaigns: [{ template: "visit_reminder", campaignName: "Visit reminder live" }] });
    expect(key.value).toBe("");
    expect(document.body.textContent).not.toContain("abcdefgh-the-key-12345");
    expect(refresh).toHaveBeenCalled();
  });
  it("the owner confirms on the checklist that the provider's own auto-replies are off; the tick is saved at once", async () => {
    const a = actions();
    view({ a });
    const box = within(card("interakt").querySelector('[data-check="provider_autoreply_off"]') as HTMLElement).getByRole("checkbox") as HTMLInputElement;
    expect(box.checked).toBe(true);
    await act(async () => fireEvent.click(box));
    expect(a.checklist).toHaveBeenCalledWith("interakt", "provider_autoreply_off", false);
  });
  it("a test message names a template and a language and goes to the owner's own number; a refusal is a closed sentence", async () => {
    const a = actions({ test: vi.fn(async () => ({ ok: false, error: "test_number_missing" }) as ProviderReply) });
    view({ a });
    const t = card("interakt").querySelector('[data-part="wp-test"]') as HTMLElement;
    fireEvent.change(within(t).getByLabelText("Template name"), { target: { value: "visit_reminder" } });
    await act(async () => fireEvent.click(within(t).getByRole("button", { name: "Send test" })));
    expect(a.test).toHaveBeenCalledWith("interakt", "visit_reminder", "en");
    expect(await within(card("interakt")).findByRole("alert")).toHaveTextContent("Verify your own phone number first: the test goes only to you.");
  });
  it("removing asks once, then removes", async () => {
    const a = actions();
    view({ a });
    fireEvent.click(within(card("interakt")).getByRole("button", { name: "Remove this connection" }));
    expect(a.disconnect).not.toHaveBeenCalled();
    await act(async () => fireEvent.click(within(card("interakt")).getByRole("button", { name: "Yes, remove it" })));
    expect(a.disconnect).toHaveBeenCalledWith("interakt");
  });
  it("an admin sees everything and can change nothing; in the mock every control is off", () => {
    view({ owner: false, a: undefined });
    expect(screen.getAllByText("Only the owner can connect or remove a provider.").length).toBeGreaterThan(0);
    expect(screen.queryByLabelText("API key")).toBeNull();
    cleanup();
    view({ a: undefined });
    expect(within(card("aisensy")).getByLabelText("API key")).toBeDisabled();
  });
});
