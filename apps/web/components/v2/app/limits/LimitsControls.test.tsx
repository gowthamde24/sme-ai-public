import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

import { wordsFor } from "@/i18n/app-words";
import { parseLimits } from "@/lib/api/limits";

import { LimitsControls, type PutLimits } from "./LimitsControls";

const W = wordsFor("en", ["lim."], ["li.reload"]);
const RAW = {
  workspace: { on: true, field: "workspace_on", platform_on: true },
  assistant_saved: true,
  kinds: [
    { kind: "message_routine", field: "messages_alone", mode: "alone", locked: false, can_tighten: true },
    { kind: "message_sensitive", field: null, mode: "needs_ok", locked: true, can_tighten: false },
    { kind: "call_prices", field: "call_prices", mode: "needs_ok", locked: false, can_tighten: true },
    { kind: "call_visits", field: "call_visits", mode: "alone", locked: false, can_tighten: true },
    { kind: "payment", field: null, mode: "needs_ok", locked: true, can_tighten: false },
  ],
  caps: [
    { key: "messages_per_customer_per_day", field: "message_daily_limit", value: 3, unit: "messages", can_tighten: true },
    { key: "call_discount_percent", field: "call_discount_percent", value: 10, unit: "percent", can_tighten: true },
    { key: "call_big_order_paise", field: "call_big_order_paise", value: 1_000_000, unit: "paise", can_tighten: true },
  ],
  quiet_hours: { messages: { start_hour: 21, end_hour: 9, field: "message_quiet_hours" }, calls: { days: [1, 2, 3, 4, 5, 6], from_minute: 600, to_minute: 1140, source: "assistant", field: "call_hours", can_tighten: true } },
};
afterEach(() => {
  cleanup();
  refresh.mockReset();
  vi.unstubAllGlobals();
});
const draw = (put: PutLimits, over: Record<string, unknown> = {}, isOwner = true) => render(<LimitsControls words={W} limits={parseLimits({ ...RAW, ...over })} isOwner={isOwner} put={put} />);
const ok = (): PutLimits => vi.fn(async () => ({ ok: true as const }));
const press = async (name: string | RegExp, root: HTMLElement | Document = document.body) => act(async () => void fireEvent.click(within(root as HTMLElement).getByRole("button", { name })));

describe("Settings > Limits: only the Owner can make a limit tighter", () => {
  it("an Admin sees one plain line and no control at all", () => {
    draw(ok(), {}, false);
    expect(screen.getByText("Only the Owner can make limits tighter.")).toBeInTheDocument();
    expect(screen.queryByRole("button")).toBeNull();
  });
  it("says what the page can do and never does: nothing here allows more, sends, calls or changes a price", () => {
    draw(ok());
    expect(screen.getByText(/To allow more, use the settings page that holds the limit/)).toBeInTheDocument();
    expect(screen.getByText("Nothing on this page allows more, sends a message, places a call or changes a price.")).toBeInTheDocument();
  });
  it("a LOCKED kind (quotes, prices, payments, deleting, sensitive messages) has no control; a kind that already asks has none either", () => {
    draw(ok());
    const ask = document.querySelector('[data-part="ctl-ask"]') as HTMLElement;
    expect([...ask.querySelectorAll("li")].map((l) => l.getAttribute("data-kind"))).toEqual(["message_routine", "call_visits"]); // call_prices already asks; the locked ones are not here
    expect(within(ask).getAllByRole("button", { name: "Ask me first" })).toHaveLength(2);
  });
});

describe("switches only go OFF, and each press sends ONE change", () => {
  it("'Ask me first' sends that kind's own field set to false, then the page is read again and says it is tighter", async () => {
    const put = ok();
    draw(put);
    const li = document.querySelector('[data-kind="call_visits"]') as HTMLElement;
    await press("Ask me first", li);
    expect(put).toHaveBeenCalledTimes(1);
    expect(put).toHaveBeenCalledWith({ call_visits: false });
    expect(within(li).getByRole("status")).toHaveTextContent("Saved. It is tighter now.");
    expect(refresh).toHaveBeenCalled();
  });
  it("'Switch off all helpers' asks first ('Switch them off?') and sends workspace_on false only after Yes; No sends nothing", async () => {
    const put = ok();
    draw(put);
    await press("Switch off all helpers");
    expect(put).not.toHaveBeenCalled();
    expect(screen.getByText(/stops the assistant and every helper from doing anything by themselves/)).toBeInTheDocument();
    await press("No, keep them on");
    expect(put).not.toHaveBeenCalled();
    await press("Switch off all helpers");
    await press("Yes, switch them off");
    expect(put).toHaveBeenCalledWith({ workspace_on: false });
  });
  it("no 'switch off' when the workspace's helpers are already off, or off for everyone", () => {
    draw(ok(), { workspace: { on: false, platform_on: true } });
    expect(screen.queryByRole("button", { name: "Switch off all helpers" })).toBeNull();
    cleanup();
    draw(ok(), { workspace: { on: true, platform_on: false } });
    expect(screen.queryByRole("button", { name: "Switch off all helpers" })).toBeNull();
  });
});

describe("numbers only go DOWN", () => {
  it("daily messages: only values below today's 3 are offered; choose one and press Lower it", async () => {
    const put = ok();
    draw(put);
    const box = document.querySelector('[data-control="msg"]') as HTMLElement;
    const select = within(box).getByRole("combobox") as HTMLSelectElement;
    expect([...select.options].map((o) => o.value)).toEqual(["", "1", "2"]);
    expect(within(box).getByRole("button", { name: "Lower it" })).toBeDisabled();
    fireEvent.change(select, { target: { value: "2" } });
    await press("Lower it", box);
    expect(put).toHaveBeenCalledWith({ message_daily_limit: 2 });
  });
  it("discount: 0 to 9 when today's is 10", () => {
    draw(ok());
    const select = within(document.querySelector('[data-control="disc"]') as HTMLElement).getByRole("combobox") as HTMLSelectElement;
    expect([...select.options].map((o) => o.value).slice(1)).toEqual(["0", "1", "2", "3", "4", "5", "6", "7", "8", "9"]);
  });
  it("a limit that cannot go lower says so instead of drawing a useless control", () => {
    draw(ok(), { caps: [{ key: "messages_per_customer_per_day", field: "message_daily_limit", value: 1, unit: "messages", can_tighten: true }] });
    expect(document.querySelector('[data-control="msg"]')).toHaveTextContent("it cannot go any lower here.");
    expect(screen.queryByRole("button", { name: "Lower it" })).toBeNull();
  });
  it("a cap the API says cannot be tightened has no control", () => {
    draw(ok(), { caps: [{ key: "call_discount_percent", field: "call_discount_percent", value: 10, unit: "percent", can_tighten: false }] });
    expect(document.querySelector('[data-control="disc"]')).toBeNull();
  });
  it("big orders: whole rupees, sent as paise; above today's limit is refused on the spot and nothing is sent", async () => {
    const put = ok();
    draw(put);
    const box = document.querySelector('[data-control="big"]') as HTMLElement;
    const input = within(box).getByLabelText("Hand over big orders on calls") as HTMLInputElement;
    fireEvent.change(input, { target: { value: "20000" } }); // today's limit is 10,000 rupees (1,000,000 paise)
    expect(box).toHaveTextContent("That is above the limit you have now. This page can only lower it.");
    expect(within(box).getByRole("button", { name: "Set the limit" })).toBeDisabled();
    fireEvent.change(input, { target: { value: "ab" } });
    expect(box).toHaveTextContent("Write the amount in whole rupees.");
    fireEvent.change(input, { target: { value: "5000" } });
    await press("Set the limit", box);
    expect(put).toHaveBeenCalledWith({ call_big_order_paise: 500_000 });
  });
  it("with no big-order limit yet any amount is a tighter one", async () => {
    const put = ok();
    draw(put, { caps: [{ key: "call_big_order_paise", field: "call_big_order_paise", value: null, unit: "paise", can_tighten: true }] });
    const box = document.querySelector('[data-control="big"]') as HTMLElement;
    fireEvent.change(within(box).getByLabelText("Hand over big orders on calls"), { target: { value: "99999" } });
    await press("Set the limit", box);
    expect(put).toHaveBeenCalledWith({ call_big_order_paise: 9_999_900 });
  });
});

describe("hours only get SHORTER", () => {
  it("message quiet hours: start earlier (19 to today's 9 pm), end later (9 am to 10 am); nothing to send until something changes", async () => {
    const put = ok();
    draw(put);
    const box = document.querySelector('[data-control="quiet"]') as HTMLElement;
    const [from, to] = within(box).getAllByRole("combobox") as HTMLSelectElement[];
    expect([...from.options].map((o) => o.value)).toEqual(["19", "20", "21"]);
    expect([...to.options].map((o) => o.value)).toEqual(["9", "10"]);
    expect(within(box).getByRole("button", { name: "Make it longer" })).toBeDisabled();
    fireEvent.change(from, { target: { value: "20" } });
    fireEvent.change(to, { target: { value: "10" } });
    await press("Make it longer", box);
    expect(put).toHaveBeenCalledWith({ message_quiet_hours: { start_hour: 20, end_hour: 10 } });
  });
  it("call hours: only the days that are on can be taken away, the hours only shrink; sent in the API's own names", async () => {
    const put = ok();
    draw(put);
    const box = document.querySelector('[data-control="calls"]') as HTMLElement;
    expect(within(box).getAllByRole("checkbox")).toHaveLength(6); // Mon..Sat: no day that is off can be turned on here
    fireEvent.click(within(box).getByRole("checkbox", { name: "Sat" }));
    const [from, to] = within(box).getAllByRole("combobox") as HTMLSelectElement[];
    fireEvent.change(from, { target: { value: "660" } });
    fireEvent.change(to, { target: { value: "1080" } });
    await press("Shorten", box);
    expect(put).toHaveBeenCalledWith({ call_hours: { days: [1, 2, 3, 4, 5], from_minute: 660, to_minute: 1080 } });
  });
  it("the hours control cannot ask for no day at all", () => {
    draw(ok());
    const box = document.querySelector('[data-control="calls"]') as HTMLElement;
    for (const c of within(box).getAllByRole("checkbox")) fireEvent.click(c);
    expect(within(box).getByRole("button", { name: "Shorten" })).toBeDisabled();
  });
  it("call hours held by the call settings: no control, a plain line says where to change them", () => {
    draw(ok(), { quiet_hours: { ...RAW.quiet_hours, calls: { ...RAW.quiet_hours.calls, source: "call_settings", can_tighten: false } } });
    expect(document.querySelector('[data-control="calls"]')).toBeNull();
    expect(document.querySelector('[data-part="ctl-hours-elsewhere"]')).toHaveTextContent("Your call hours are set in Call settings. Change them there.");
  });
});

describe("what a refusal says (never the API's own text)", () => {
  const failWith = async (error: string) => {
    draw(vi.fn(async () => ({ ok: false as const, error })));
    await press("Ask me first", document.querySelector('[data-kind="call_visits"]') as HTMLElement);
    return screen.getByRole("alert");
  };
  it("would_loosen, not_saved and the rest each read as their own sentence", async () => {
    expect(await failWith("would_loosen")).toHaveTextContent("Limits can only be made tighter here. To allow more, use the settings page that holds this limit.");
    cleanup();
    expect(await failWith("not_saved")).toHaveTextContent("Save your assistant's settings first, then come back.");
    cleanup();
    expect(await failWith("forbidden")).toHaveTextContent("Only the Owner can change limits.");
    cleanup();
    expect(await failWith("something_new")).toHaveTextContent("That was not accepted. Nothing was changed.");
  });
  it("a failure that may have been applied says so, offers Reload, reads the page again, and says pressing again is safe", async () => {
    const reload = vi.fn();
    vi.stubGlobal("location", { ...window.location, reload });
    const alert = await failWith("unconfirmed");
    expect(alert).toHaveTextContent("We could not confirm it. Reload to see the limits as they are now. Pressing again is safe: this page can only make limits tighter.");
    expect(alert).not.toHaveTextContent("Nothing was changed");
    expect(refresh).toHaveBeenCalled();
    fireEvent.click(within(alert).getByRole("button", { name: "Reload the page" }));
    expect(reload).toHaveBeenCalledTimes(1);
  });
  it("a refusal does not read the page again and shows nothing as saved", async () => {
    await failWith("would_loosen");
    expect(refresh).not.toHaveBeenCalled();
    expect(document.querySelector('[data-part="limit-saved"]')).toBeNull();
  });
  it("while a change is being made every control is off (one change at a time)", async () => {
    let finish: (v: unknown) => void = () => undefined;
    const put = vi.fn(() => new Promise((r) => (finish = r)));
    draw(put as never);
    fireEvent.click(within(document.querySelector('[data-kind="call_visits"]') as HTMLElement).getByRole("button", { name: "Ask me first" }));
    expect(screen.getByRole("button", { name: "Switch off all helpers" })).toBeDisabled();
    await act(async () => finish({ ok: true }));
  });
});
