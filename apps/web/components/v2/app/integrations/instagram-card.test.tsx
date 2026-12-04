// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { INSTAGRAM_OFF, instagramReturn, parseInstagram, parseInstagramAccounts, type InstagramState } from "@/lib/api/instagram";

import { InstagramCard, type InstagramActions } from "./InstagramCard";

afterEach(cleanup);
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("ig.")));
const state = (over: Partial<InstagramState>): InstagramState => ({ ...INSTAGRAM_OFF, state: "not_connected", ...over });
const acts = (over: Partial<InstagramActions> = {}): InstagramActions => ({
  connect: vi.fn(async () => ({ ok: true as const, data: "https://www.instagram.com/oauth/authorize?x=1" })),
  accounts: vi.fn(async () => ({ ok: true as const, data: [{ id: "17", name: "sample_shop", selected: false }] })),
  select: vi.fn(async () => ({ ok: true as const, data: state({ state: "connected", username: "sample_shop" }) })),
  disconnect: vi.fn(async () => ({ ok: true as const, data: state({}) })),
  ...over,
});
const draw = (s: InstagramState, a: InstagramActions | undefined = acts(), back: Parameters<typeof InstagramCard>[0]["back"] = null, open = vi.fn()) => {
  render(<InstagramCard words={words} initial={s} back={back} when={null} actions={a} open={open} />);
  return { a: a as InstagramActions, open };
};
const clean = () => expect(document.body.textContent).not.toMatch(/\big\.[a-z_.]+/);

describe("the Instagram card (instagram-dm.md screens 1 to 4)", () => {
  it("coming soon: no button at all", () => {
    draw(INSTAGRAM_OFF);
    expect(screen.getByText("Coming soon.")).toBeInTheDocument();
    expect(screen.queryAllByRole("button")).toHaveLength(0);
    clean();
  });
  it("not connected: says what the shop needs; Connect works only after the tick, and opens Meta's address", async () => {
    const { a, open } = draw(state({}));
    expect(screen.getByText(/Instagram professional account linked to a Facebook Page/)).toBeInTheDocument();
    expect(screen.getByText(/Nothing is sent by itself/)).toBeInTheDocument();
    const go = screen.getByRole("button", { name: "Connect Instagram" });
    expect(go).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(go);
    await waitFor(() => expect(open).toHaveBeenCalledWith("https://www.instagram.com/oauth/authorize?x=1"));
    expect(a.connect).toHaveBeenCalledTimes(1);
    clean();
  });
  it("back from Meta with yes: the account is offered and chosen; another way back says why in words", async () => {
    const { a } = draw(state({}), acts(), "connected");
    fireEvent.click(await screen.findByRole("button", { name: "Use this account" }));
    expect(await screen.findByText("Connected: @sample_shop")).toBeInTheDocument();
    expect(a.select).toHaveBeenCalledWith("17");
    cleanup();
    draw(state({}), acts(), "not_professional");
    expect(screen.getByRole("alert")).toHaveTextContent("not a professional account");
    expect(instagramReturn("nonsense")).toBeNull();
  });
  it("connected: Disconnect asks first and says conversations stay; needs attention names the problem and offers Connect again", async () => {
    const { a } = draw(state({ state: "connected", username: "sample_shop", conversations7d: 3 }));
    expect(screen.getByText(/No message yet · Conversations in the last 7 days: 3/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Disconnect" }));
    expect(screen.getByText(/Conversations already received stay/)).toBeInTheDocument();
    expect(a.disconnect).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Yes, disconnect" }));
    expect(await screen.findByRole("button", { name: "Connect Instagram" })).toBeDisabled();
    cleanup();
    draw(state({ state: "needs_attention", problem: "messages_access_off" }));
    expect(screen.getByRole("alert")).toHaveTextContent("is switched off in the Instagram app");
    expect(screen.getByRole("button", { name: "Connect again" })).toBeDisabled();
    clean();
  });
  it("without actions (the sample) nothing can be changed; a refused move says so", async () => {
    draw(state({}), undefined);
    cleanup();
    render(<InstagramCard words={words} initial={state({})} back={null} when={null} />);
    fireEvent.click(screen.getByRole("checkbox"));
    expect(screen.getByRole("button", { name: "Connect Instagram" })).toBeDisabled();
    cleanup();
    draw(state({}), acts({ connect: vi.fn(async () => ({ ok: false as const, error: "mfa" as const })) }));
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(screen.getByRole("button", { name: "Connect Instagram" }));
    expect(await screen.findByText(/authenticator code first/)).toBeInTheDocument();
  });
  it("reads the API's answer: an unknown problem still needs attention; an odd account id is refused", () => {
    expect(parseInstagram({ state: "needs_attention", account: { username: "a" }, problem: "new_one", last_message_at: null, conversations_7d: 0 })).toMatchObject({ state: "needs_attention", problem: null });
    expect(() => parseInstagram({ state: "on" })).toThrow();
    expect(() => parseInstagramAccounts({ items: [{ id: "a/b", name: "x", selected: false }] })).toThrow();
  });
});
