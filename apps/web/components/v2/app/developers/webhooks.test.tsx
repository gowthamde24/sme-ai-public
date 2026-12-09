import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { parseDeliveries, parseEndpoint, type Endpoint, type EventKind } from "@/lib/api/webhooks-out";

import { ActivityTab } from "./ActivityTab";
import { WebhooksTab, type HookActions } from "./WebhooksTab";

vi.mock("next/link", () => ({ default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a> }));

afterEach(cleanup);
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("dvh.") || k.startsWith("apierr.")));
const EVENTS: EventKind[] = [{ event: "call.completed", description: "A call ended" }, { event: "lead.created", description: "A lead arrived" }, { event: "test.ping", description: "Test" }];
const raw = (over: Record<string, unknown> = {}) => ({ id: "11111111-1111-4111-8111-111111111111", url: "https://example.com/hook", events: ["call.completed"], send_transcript: false, active: true, secret_last4: "k3Fq", secret_version: 1, created_at: "2026-11-25T10:00:00Z", created_by: "x", rotated_at: null, health: { status: "ok", failing_since: null, dead_letters_7d: 0, last_delivered_at: null }, ...over });
const HOOK: Endpoint = parseEndpoint(raw());
const actions = (over: Partial<HookActions> = {}): HookActions => ({ create: vi.fn(), change: vi.fn(), rotate: vi.fn(), remove: vi.fn(), test: vi.fn(async () => ({ ok: true as const })), replay: vi.fn(async () => ({ ok: true as const })), log: vi.fn(), ...over });

describe("Webhooks tab", () => {
  it("a failing address is the neutral notice with the address in it", () => {
    render(<WebhooksTab words={words} endpoints={[parseEndpoint(raw({ health: { status: "failing", failing_since: "2026-11-25T09:00:00Z", dead_letters_7d: 3, last_delivered_at: null } }))]} events={EVENTS} owner actions={actions()} />);
    expect(screen.getByRole("status")).toHaveTextContent("Some events could not be delivered to https://example.com/hook after every retry.");
  });
  it("adds an address, shows the secret once and hides it after 'I have saved it'", async () => {
    const created = { webhook: parseEndpoint(raw({ id: "22222222-2222-4222-8222-222222222222", url: "https://new.example.com/x" })), secret: "whsec_abcdefghijklmnopqrstuvwxyz012345" };
    const create = vi.fn(async () => ({ ok: true as const, created }));
    render(<WebhooksTab words={words} endpoints={[]} events={EVENTS} owner actions={actions({ create })} />);
    expect(screen.getByText("No address yet. Add one to start getting events.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Add an address" }));
    fireEvent.change(screen.getByLabelText("Your address (https)"), { target: { value: "https://new.example.com/x" } });
    expect(screen.queryByText("test.ping")).toBeNull(); // the test event is not a thing to subscribe to
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(create).toHaveBeenCalledWith({ url: "https://new.example.com/x", events: ["call.completed", "lead.created"], sendTranscript: false, sendPhone: false }));
    expect(await screen.findByText("whsec_abcdefghijklmnopqrstuvwxyz012345")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "I have saved it" }));
    expect(screen.queryByText("whsec_abcdefghijklmnopqrstuvwxyz012345")).toBeNull();
    expect(screen.getByText("https://new.example.com/x")).toBeInTheDocument();
  });
  it("a refused address says why in one plain sentence", async () => {
    const create = vi.fn(async () => ({ ok: false as const, error: "url" as const, reason: "private" }));
    render(<WebhooksTab words={words} endpoints={[]} events={EVENTS} owner actions={actions({ create })} />);
    fireEvent.click(screen.getByRole("button", { name: "Add an address" }));
    fireEvent.change(screen.getByLabelText("Your address (https)"), { target: { value: "https://10.0.0.1/hook" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That address points inside a private network. Use a public one.");
  });
  it("only the Owner sees the transcript choice", () => {
    const { rerender } = render(<WebhooksTab words={words} endpoints={[]} events={EVENTS} owner={false} actions={actions()} />);
    fireEvent.click(screen.getByRole("button", { name: "Add an address" }));
    expect(screen.queryByLabelText(/Include the call transcript/)).toBeNull();
    rerender(<WebhooksTab words={words} endpoints={[]} events={EVENTS} owner actions={actions()} />);
    expect(screen.getByLabelText(/Include the call transcript/)).toBeInTheDocument();
  });
  it("sends a test, reads the log with plain words and deletes after a confirmation", async () => {
    const test = vi.fn(async () => ({ ok: true as const }));
    const log = vi.fn(async () => ({ ok: true as const, log: { items: [{ id: "33333333-3333-4333-8333-333333333333", event: "lead.created", status: "dead" as const, attempts: 6, code: 503, error: "status" as const, nextAt: null, createdAt: "2026-11-25T10:00:00Z", deliveredAt: null }], nextBefore: null } }));
    const remove = vi.fn(async () => ({ ok: true as const }));
    render(<WebhooksTab words={words} endpoints={[HOOK]} events={EVENTS} owner actions={actions({ test, log, remove })} />);
    fireEvent.click(screen.getByRole("button", { name: "Send a test event" }));
    expect(await screen.findByText("A test event will be sent within a minute.")).toBeInTheDocument();
    // the log opens by itself, so the person sees the result of the test
    const part = await screen.findByText("lead.created");
    expect(log).toHaveBeenCalledWith(HOOK.id, null);
    expect(part.closest("li")).toHaveTextContent("Gave up · 6 tries · 503 · Your server answered with an error");
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    expect(remove).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Yes, delete" }));
    await waitFor(() => expect(remove).toHaveBeenCalledWith(HOOK.id));
    await waitFor(() => expect(screen.queryByText("https://example.com/hook")).toBeNull());
  });
});

describe("Webhooks tab: what webhooks are, and the test result", () => {
  it("with no address yet it explains what webhooks do, lists the events and shows an example; with an address it does not", () => {
    const primer = { sample: '{"type": "lead.created"}', docsHref: "/d?tab=docs" };
    const { rerender } = render(<WebhooksTab words={words} endpoints={[]} events={EVENTS} owner actions={actions()} primer={primer} />);
    expect(screen.getByText("What webhooks do")).toBeInTheDocument();
    expect(screen.getByText("A new lead arrived.")).toBeInTheDocument();
    expect(screen.getByText('{"type": "lead.created"}')).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /How to check the signature/ })).toHaveAttribute("href", "/d?tab=docs");
    rerender(<WebhooksTab words={words} endpoints={[HOOK]} events={EVENTS} owner actions={actions()} primer={primer} />);
    expect(screen.queryByText("What webhooks do")).toBeNull();
  });
  it("Refresh in the delivery log reads the log again", async () => {
    const log = vi.fn(async () => ({ ok: true as const, log: parseDeliveries({ items: [], next_before: null }) }));
    render(<WebhooksTab words={words} endpoints={[HOOK]} events={EVENTS} owner actions={actions({ log })} />);
    fireEvent.click(screen.getByRole("button", { name: "Delivery log" }));
    await waitFor(() => expect(log).toHaveBeenCalledTimes(1));
    fireEvent.click(await screen.findByRole("button", { name: "Refresh" }));
    await waitFor(() => expect(log).toHaveBeenCalledTimes(2));
  });
});

describe("Activity tab", () => {
  const usage = { today: { requests: 12, leads: 3, calls: 1, campaigns: 0, errors: 2 }, month: { requests: 1500, leads: 40, calls: 9, campaigns: 1, errors: 7 }, limits: { requestsPerMinute: 60, callsPerMinute: 10, campaignsPerMinute: 5, concurrentCalls: 10 } };
  const row = (id: string, status = 200) => ({ id, keyName: "Website", method: "POST", route: "/api/v1/leads", status, latencyMs: 120, at: "2026-11-25T10:00:00Z" });
  it("shows the counts, the limits and the requests, and reads earlier ones on request", async () => {
    const load = vi.fn(async () => ({ ok: true as const, activity: { items: [row("c", 201)], nextBefore: null } }));
    render(<ActivityTab words={words} usage={usage} first={{ items: [row("a"), row("b", 422)], nextBefore: "n1" }} load={load} />);
    const table = screen.getByRole("table");
    expect(within(table).getByText("1,500")).toBeInTheDocument();
    expect(screen.getByText("Limits for each key: 60 requests a minute, 10 calls a minute, 10 calls at once.")).toBeInTheDocument();
    expect(screen.getAllByText("POST /api/v1/leads")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "Show earlier" }));
    await waitFor(() => expect(screen.getAllByText("POST /api/v1/leads")).toHaveLength(3));
    expect(load).toHaveBeenCalledWith("n1");
  });
});

describe("Webhooks tab: send the phone number, paused, replay", () => {
  const D = (over: Record<string, unknown> = {}) => ({ id: "33333333-3333-4333-8333-333333333333", endpoint_id: HOOK.id, event: "lead.created", event_id: "44444444-4444-4444-8444-444444444444", status: "dead", attempts: 6, last_status_code: 503, last_error: "status", next_attempt_at: null, created_at: "2026-12-05T08:00:00Z", delivered_at: null, ...over });
  const logOf = (...items: Record<string, unknown>[]) => vi.fn(async () => ({ ok: true as const, log: parseDeliveries({ items: items.map((i) => D(i)), next_before: null }) }));
  it("'Send the phone number' is an On/Off switch that is OFF unless the shop turns it on, in the new address form and on each row; the row switch changes only that", async () => {
    const create = vi.fn(async () => ({ ok: false as const, error: "other" as const }));
    const change = vi.fn(async () => ({ ok: true as const, hook: parseEndpoint(raw({ send_phone: true })) }));
    render(<WebhooksTab words={words} endpoints={[HOOK]} events={EVENTS} owner actions={actions({ create, change })} />);
    const row = screen.getByRole("switch", { name: "Send the phone number" });
    expect(row).toHaveAttribute("aria-checked", "false");
    fireEvent.click(row);
    await waitFor(() => expect(change).toHaveBeenCalledWith(HOOK.id, { sendPhone: true }));
    await waitFor(() => expect(screen.getByRole("switch", { name: "Send the phone number" })).toHaveAttribute("aria-checked", "true"));
    fireEvent.click(screen.getByRole("button", { name: "Add an address" }));
    const form = screen.getAllByRole("switch", { name: "Send the phone number" }).at(-1) as HTMLElement;
    expect(form).toHaveAttribute("aria-checked", "false");
    fireEvent.click(form);
    fireEvent.change(screen.getByLabelText("Your address (https)"), { target: { value: "https://new.example.com/x" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(create).toHaveBeenCalledWith(expect.objectContaining({ sendPhone: true })));
  });
  it("an address that stopped after ten failed sends says so in one sentence (the plain 'failing' notice is only for one that is still on)", () => {
    const failing = { status: "failing", failing_since: "2026-12-05T09:00:00Z", dead_letters_7d: 10, last_delivered_at: null };
    const { rerender } = render(<WebhooksTab words={words} endpoints={[parseEndpoint(raw({ active: false, health: failing }))]} events={EVENTS} owner actions={actions()} />);
    expect(screen.getByText("Paused after ten failed sends. Fix your server, switch it on again, then replay what you missed.")).toBeInTheDocument();
    expect(screen.queryByText(/after every retry/)).toBeNull();
    rerender(<WebhooksTab words={words} endpoints={[parseEndpoint(raw({ active: true, health: failing }))]} events={EVENTS} owner actions={actions()} />);
    expect(screen.queryByText(/Paused after ten/)).toBeNull();
    expect(screen.getByText(/after every retry/)).toBeInTheDocument();
  });
  it("Replay is only on a DEAD send (never a pending, delivered or test one), and asks the API to queue that one again", async () => {
    const replay = vi.fn(async () => ({ ok: true as const }));
    const log = logOf({}, { id: "55555555-5555-4555-8555-555555555555", status: "delivered", attempts: 1, last_error: null }, { id: "66666666-6666-4666-8666-666666666666", event: "test.ping" });
    render(<WebhooksTab words={words} endpoints={[HOOK]} events={EVENTS} owner actions={actions({ log, replay })} />);
    fireEvent.click(screen.getByRole("button", { name: "Delivery log" }));
    const buttons = await screen.findAllByRole("button", { name: /^Replay/ });
    expect(buttons).toHaveLength(1);
    fireEvent.click(buttons[0]);
    await waitFor(() => expect(replay).toHaveBeenCalledWith(HOOK.id, "33333333-3333-4333-8333-333333333333"));
    expect(await screen.findByText("Queued again. We will try it within a minute.")).toBeInTheDocument();
  });
  it("a replay the API refuses is said in plain words: switch the address on first / too old", async () => {
    const log = logOf({});
    const off = vi.fn(async () => ({ ok: false as const, error: "off" as const }));
    const { unmount } = render(<WebhooksTab words={words} endpoints={[HOOK]} events={EVENTS} owner actions={actions({ log, replay: off })} />);
    fireEvent.click(screen.getByRole("button", { name: "Delivery log" }));
    fireEvent.click(await screen.findByRole("button", { name: /^Replay/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Switch the address on first, then replay.");
    unmount();
    const gone = vi.fn(async () => ({ ok: false as const, error: "gone" as const }));
    render(<WebhooksTab words={words} endpoints={[HOOK]} events={EVENTS} owner actions={actions({ log, replay: gone })} />);
    fireEvent.click(screen.getByRole("button", { name: "Delivery log" }));
    fireEvent.click(await screen.findByRole("button", { name: /^Replay/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("That send is too old or is no longer there.");
  });
});
