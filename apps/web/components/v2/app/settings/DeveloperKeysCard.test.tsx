import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { DevKey } from "@/lib/api/developer";

import { DeveloperKeysCard, type DeveloperActions } from "./DeveloperKeysCard";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: () => undefined }), usePathname: () => "/", useSearchParams: () => new URLSearchParams() }));
afterEach(() => {
  cleanup();
  refresh.mockClear();
});

const K1: DevKey = { id: "22222222-2222-4222-8222-222222222222", name: "Website form", mode: "test", prefix: "sk_test_ab12", last4: "wxyz", scopes: ["leads:write", "usage:read"], createdAt: "2026-11-12T05:00:00Z", lastUsedAt: "2026-11-13T05:00:00Z", rotatedAt: null, revokedAt: null, ipAllow: [] };
const K2: DevKey = { ...K1, id: "33333333-3333-4333-8333-333333333333", name: "Old key", lastUsedAt: null, revokedAt: "2026-11-13T06:00:00Z" };
const SECRET = "sk_test_fake_aaaa_bbbb_cccc";
const actions = (over: Partial<DeveloperActions> = {}): DeveloperActions => ({
  create: vi.fn(async () => ({ ok: true as const, data: { key: K1, secret: SECRET } })),
  rotate: vi.fn(async () => ({ ok: true as const, data: { key: K1, secret: SECRET } })),
  revoke: vi.fn(async () => ({ ok: true as const, data: { key: { ...K1, revokedAt: "2026-11-13T07:00:00Z" }, secret: null } })),
  ...over,
});
const show = (a = actions(), keys: DevKey[] | null = [K1, K2], mock = false) => render(<DeveloperKeysCard words={appDict("en") as Record<string, string>} lang="en" keys={keys} usage={{ today: { requests: 3, leads: 1, callsSimulated: 1 }, month: { requests: 40, leads: 9, callsSimulated: 8 } }} mock={mock} actions={a} />);

describe("Developer API keys card (test mode)", () => {
  it("lists the keys by prefix and last four with what each may do and when it was used, never a secret; a revoked key is greyed with no buttons", () => {
    show();
    const live = document.querySelector(`[data-key="${K1.id}"]`) as HTMLElement;
    expect(live).toHaveTextContent("Website form");
    expect(live).toHaveTextContent("sk_test_ab12…wxyz");
    expect(live).toHaveTextContent("Add leads, See usage");
    expect(live).toHaveTextContent("Last used Nov 13");
    const dead = document.querySelector(`[data-key="${K2.id}"]`) as HTMLElement;
    expect(dead).toHaveAttribute("data-revoked", "true");
    expect(dead).toHaveTextContent("Revoked");
    expect(dead).toHaveTextContent("Never used");
    expect(within(dead).queryAllByRole("button")).toHaveLength(0);
    expect(screen.getByText("Test use: 3 requests today, 40 this month")).toBeInTheDocument();
    expect(document.body.textContent).not.toContain(SECRET);
  });

  it("shows the active keys as the list and puts the revoked ones behind one plain line, Revoked (n), even when the API lists them first", () => {
    show(actions(), [K2, K1]);
    const keys = [...document.querySelectorAll("[data-key]")].map((e) => e.getAttribute("data-key"));
    expect(keys).toEqual([K1.id, K2.id]);
    const more = document.querySelector('details[data-part="revoked-keys"]') as HTMLElement;
    expect(more.querySelector("summary")).toHaveTextContent("Revoked (1)");
    expect(more.querySelector(`[data-key="${K2.id}"]`)).not.toBeNull();
    expect(more.querySelector(`[data-key="${K1.id}"]`)).toBeNull();
  });

  it("makes a key: sends the name, the scopes and the addresses (test only), then shows the secret ONCE with the warning and a copy button; 'I have saved it' removes it", async () => {
    const writeText = vi.fn(async () => undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    const a = actions();
    show(a, []);
    expect(screen.getByText("No keys yet")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Create a test key" }));
    fireEvent.change(screen.getByLabelText("Key name"), { target: { value: "Website form" } });
    fireEvent.click(screen.getByLabelText("Read leads"));
    fireEvent.change(screen.getByLabelText(/Allowed addresses/), { target: { value: "203.0.113.4\n\n198.51.100.0/24" } });
    fireEvent.click(screen.getByRole("button", { name: "Create key" }));
    await waitFor(() => expect(a.create).toHaveBeenCalledWith({ name: "Website form", scopes: ["leads:write", "leads:read"], ipAllow: ["203.0.113.4", "", "198.51.100.0/24"] }));
    const box = await screen.findByRole("alert");
    expect(within(box).getByText(SECRET)).toBeInTheDocument();
    expect(box).toHaveTextContent("This is the only time this key is shown.");
    expect(refresh).toHaveBeenCalled();
    fireEvent.click(within(box).getByRole("button", { name: "Copy" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(SECRET));
    expect(await within(box).findByRole("button", { name: "Copied" })).toBeInTheDocument();
    fireEvent.click(within(box).getByRole("button", { name: "I have saved it" }));
    expect(document.body.textContent).not.toContain(SECRET);
  });

  it("says a refusal in the screen's words (ten keys already) and shows no secret", async () => {
    const a = actions({ create: vi.fn(async () => ({ ok: false as const, kind: "conflict" as const, error: "x", code: "too_many_keys" })) });
    show(a, [K1]);
    fireEvent.click(screen.getByRole("button", { name: "Create a test key" }));
    fireEvent.change(screen.getByLabelText("Key name"), { target: { value: "n" } });
    fireEvent.click(screen.getByRole("button", { name: "Create key" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("You already have 10 active keys. Revoke one first.");
    expect(document.querySelector('[data-part="key-secret"]')).toBeNull();
  });

  it("Rotate asks once more, then shows the new secret once; Revoke asks once more and shows no secret", async () => {
    const a = actions();
    show(a);
    fireEvent.click(screen.getByRole("button", { name: "Rotate: Website form" }));
    expect(screen.getByText("The old key stops working at once. Rotate it?")).toBeInTheDocument();
    expect(a.rotate).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Yes, rotate" }));
    await waitFor(() => expect(a.rotate).toHaveBeenCalledWith(K1.id));
    expect(await screen.findByText(SECRET)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "I have saved it" }));
    fireEvent.click(screen.getByRole("button", { name: "Revoke: Website form" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(a.revoke).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Revoke: Website form" }));
    fireEvent.click(screen.getByRole("button", { name: "Yes, revoke" }));
    await waitFor(() => expect(a.revoke).toHaveBeenCalledWith(K1.id));
    expect(document.querySelector('[data-part="key-secret"]')).toBeNull();
  });

  it("marks test data of the browser, and says 'Not set yet' where the keys could not be read", () => {
    const { unmount } = show(actions(), [], true);
    expect(screen.getByRole("note")).toHaveTextContent("Test data kept in this browser. These keys open nothing.");
    unmount();
    show(actions(), null);
    expect(screen.getByText("Not set yet")).toBeInTheDocument();
  });
});

describe("Developer API keys card: live keys (only where live access is on)", () => {
  const LIVEKEY: DevKey = { ...K1, id: "44444444-4444-4444-8444-444444444444", name: "Order system", mode: "live", prefix: "sk_live_cd34" };
  const showLive = (a = actions(), liveKeys = true) => render(<DeveloperKeysCard words={appDict("en") as Record<string, string>} lang="en" keys={[K1, LIVEKEY]} usage={{ today: { requests: 0, leads: 0, callsSimulated: 0 }, month: { requests: 0, leads: 0, callsSimulated: 0 } }} mock={false} actions={a} liveKeys={liveKeys} />);
  it("without live access: no choice of kind, and the header says test mode, as before", () => {
    showLive(actions(), false);
    fireEvent.click(screen.getByRole("button", { name: "Create a test key" }));
    expect(screen.queryByRole("radio")).toBeNull();
    expect(document.querySelector('[data-part="key-mode"]')).toBeNull();
    expect(screen.queryByText("Live access is on")).toBeNull();
  });
  it("with live access: the form offers Test | Live (Test first), Live says it sends REAL leads and cannot start calls, and a live key may hold only the four scopes", () => {
    showLive();
    expect(screen.getByText("Live access is on")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Create a key" })); // (not "a test key": a live key can be made too)
    const kind = document.querySelector('[data-part="key-mode"]') as HTMLElement;
    const [test, live] = within(kind).getAllByRole("radio") as HTMLInputElement[];
    expect(test.checked).toBe(true);
    expect(within(kind).queryByText(/REAL leads/)).toBeNull();
    fireEvent.click(live);
    expect(within(kind).getByText("This key sends REAL leads into your workspace. Keep it secret. It cannot start calls.")).toBeInTheDocument();
    const form = document.querySelector('[data-part="key-form"]') as HTMLElement;
    expect(within(form).queryByLabelText(/Place calls|Start campaigns|Campaigns/i)).toBeNull(); // calls:write and campaigns:* are never offered to a live key
    expect(within(form).getAllByRole("checkbox").length).toBeLessThanOrEqual(4);
  });
  it("creating a live key sends mode live; a test key sends none (the API's default)", async () => {
    const create = vi.fn(async () => ({ ok: true as const, data: { key: LIVEKEY, secret: "sk_live_fake_aaaa_bbbb_cccc" } }));
    showLive(actions({ create }));
    fireEvent.click(screen.getByRole("button", { name: "Create a key" })); // (not "a test key": a live key can be made too)
    fireEvent.change(document.querySelector("#sv6-key-name") as HTMLInputElement, { target: { value: "Order system" } });
    fireEvent.click(within(document.querySelector('[data-part="key-mode"]') as HTMLElement).getAllByRole("radio")[1]);
    fireEvent.click(screen.getAllByRole("button", { name: /^Create/i }).at(-1) as HTMLElement);
    await waitFor(() => expect(create).toHaveBeenCalledWith(expect.objectContaining({ name: "Order system", mode: "live" })));
    expect(await screen.findByText("sk_live_fake_aaaa_bbbb_cccc")).toBeInTheDocument(); // shown once
  });
  it("a live key in the list says Live next to its prefix; a test key does not", () => {
    showLive();
    expect(within(document.querySelector(`[data-key="${LIVEKEY.id}"]`) as HTMLElement).getByText("Live")).toBeInTheDocument();
    expect(within(document.querySelector(`[data-key="${K1.id}"]`) as HTMLElement).queryByText("Live")).toBeNull();
  });
});

describe("Developer API keys card, the plain layout (JOBS on): a visible name field and words that follow the kind", () => {
  const showSimple = (liveKeys: boolean, a = actions()) => render(<DeveloperKeysCard words={appDict("en") as Record<string, string>} lang="en" keys={[K1]} usage={{ today: { requests: 2, leads: 1, callsSimulated: 0 }, month: { requests: 9, leads: 4, callsSimulated: 0 } }} mock={false} actions={a} liveKeys={liveKeys} simple />);
  const open = (live: boolean) => fireEvent.click(screen.getByRole("button", { name: live ? "Create a key" : "Create a test key" }));
  it("the key's name is a plain labelled field (the fill-in-the-blank sentence is gone: its pill was invisible), and typing it enables Create key", () => {
    showSimple(true);
    open(true);
    expect(screen.queryByText(/Make a test key called/)).toBeNull();
    const name = screen.getByLabelText("Key name") as HTMLInputElement;
    expect(name.tagName).toBe("INPUT");
    expect(name.className).toMatch(/border/); // a normal visible field like the others
    const create = screen.getByRole("button", { name: "Create key" });
    expect(create).toBeDisabled();
    fireEvent.change(name, { target: { value: "Order system" } });
    expect(create).toBeEnabled();
  });
  it("the sentences follow the chosen kind: test says test key, Live says LIVE key and real leads; the intro and the usage line say the same when live access is on", () => {
    showSimple(true);
    expect(screen.getByText(/Test keys use made-up data\. Live keys send real leads into your workspace and cannot start calls\./)).toBeInTheDocument();
    expect(screen.queryByText(/Only test keys exist for now/)).toBeNull();
    expect(screen.getByText("Use: 2 requests today, 9 this month")).toBeInTheDocument();
    expect(screen.queryByText(/Test use:/)).toBeNull();
    open(true);
    fireEvent.change(screen.getByLabelText("Key name"), { target: { value: "Order system" } });
    expect(screen.getByText(/It will make a test key called “Order system”/)).toBeInTheDocument();
    fireEvent.click(within(document.querySelector('[data-part="key-mode"]') as HTMLElement).getAllByRole("radio")[1]);
    expect(screen.getByText(/It will make a LIVE key called “Order system” that may: .*It sends real leads into your workspace\./)).toBeInTheDocument();
    expect(screen.queryByText(/It will make a test key/)).toBeNull();
  });
  it("without live access the old words stay (test keys only)", () => {
    showSimple(false);
    expect(screen.getByText(/Only test keys exist for now/)).toBeInTheDocument();
    expect(screen.getByText("Test use: 2 requests today, 9 this month")).toBeInTheDocument();
    open(false);
    expect(screen.queryByText(/Make a test key called/)).toBeNull(); // the plain field in this layout too
    expect(screen.getByLabelText("Key name")).toBeInTheDocument();
  });
});
