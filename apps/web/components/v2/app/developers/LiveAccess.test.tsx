import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { parseLive, PROMISES, type Live } from "@/lib/api/developer-live";

import { LiveAccess, type LiveActions } from "./LiveAccess";

afterEach(cleanup);
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("dvl.")));
const live = (over: Record<string, unknown> = {}): Live => parseLive({ status: "off", kyc_verified: true, contract_version: null, current_contract_version: "2026-12-05", promise_ids: [...PROMISES], has_own_number: true, available: true, a2p_declared_on: null, a2p_operator: null, hours_end: null, ...over });
const actions = (over: Partial<LiveActions> = {}): LiveActions => ({ enable: vi.fn(async () => ({ ok: true as const, live: live({ status: "enabled", a2p_declared_on: "2026-12-04", a2p_operator: "Airtel", hours_end: "21:00" }) })), disable: vi.fn(async () => ({ ok: true as const, live: live() })), ...over });
const fill = () => {
  fireEvent.change(screen.getByLabelText("The day you told your phone company"), { target: { value: "2026-12-04" } });
  fireEvent.change(screen.getByLabelText("Your phone company's name"), { target: { value: "Airtel" } });
  fireEvent.change(screen.getByLabelText("Latest calling hour"), { target: { value: "21:00" } });
};
const tickAll = () => PROMISES.forEach((_, i) => fireEvent.click(screen.getAllByRole("checkbox")[i]));

describe("Live access card", () => {
  it("says what a live key is and is not, and shows the form with seven promises in C1's own sentences", () => {
    render(<LiveAccess words={words} live={live()} owner actions={actions()} />);
    expect(screen.getByText("Live access is off.")).toBeInTheDocument();
    expect(screen.getByText(/A live key sends real leads from your website or app into your real list\. It cannot start a call by itself/)).toBeInTheDocument();
    const boxes = screen.getAllByRole("checkbox");
    expect(boxes).toHaveLength(7);
    expect(boxes.every((b) => !(b as HTMLInputElement).checked)).toBe(true); // nothing is ticked for the person
    for (const s of ["I may sign for this business.", "I have read the Stack19 data contract and accept it.", "I have told my phone company that we use automated (AI) calls.", "Calls only between 10:00 and 21:00, and they stop at once when a person asks."]) expect(screen.getByText(s)).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "10:00" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "21:00" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "22:00" })).toBeNull();
  });
  it("the button stays off until the day, the name, the hour and every one of the seven lines are given; then it asks the API with exactly those", async () => {
    const a = actions();
    render(<LiveAccess words={words} live={live()} owner actions={a} />);
    const button = screen.getByRole("button", { name: "Switch live access on" });
    expect(button).toBeDisabled();
    fill();
    expect(button).toBeDisabled();
    for (let i = 0; i < 6; i++) fireEvent.click(screen.getAllByRole("checkbox")[i]);
    expect(button).toBeDisabled(); // six of seven is not enough
    fireEvent.click(screen.getAllByRole("checkbox")[6]);
    expect(button).toBeEnabled();
    fireEvent.click(button);
    await waitFor(() => expect(a.enable).toHaveBeenCalledWith({ contractVersion: "2026-12-05", declaredOn: "2026-12-04", operator: "Airtel", hoursEnd: "21:00", promiseIds: [...PROMISES] }));
    expect(await screen.findByText("Live access is on.")).toBeInTheDocument();
    expect(screen.getByText("Phone company: Airtel, told on 2026-12-04. Latest calling hour: 21:00.")).toBeInTheDocument();
    expect(screen.queryAllByRole("checkbox")).toHaveLength(0);
  });
  it("our own check first: no switch-on while the business is not verified or has no own number; no contract version = not ready yet; an Admin cannot switch it on", () => {
    const { rerender } = render(<LiveAccess words={words} live={live({ kyc_verified: false })} owner actions={actions()} />);
    expect(screen.getByText("We check your business first; we will tell you.")).toBeInTheDocument();
    fill();
    tickAll();
    expect(screen.getByRole("button", { name: "Switch live access on" })).toBeDisabled();
    rerender(<LiveAccess words={words} live={live({ has_own_number: false })} owner actions={actions()} />);
    expect(screen.getByText("Live access needs your own phone number first.")).toBeInTheDocument();
    rerender(<LiveAccess words={words} live={live({ current_contract_version: null })} owner actions={actions()} />);
    expect(screen.getByText("Live access is not ready yet. We will tell you.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Switch live access on" })).toBeNull();
    rerender(<LiveAccess words={words} live={live()} owner={false} actions={actions()} />);
    expect(screen.getByText("Only the owner can switch live access on.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Switch live access on" })).toBeNull();
  });
  it("a refusal of the API is one plain sentence and nothing changes", async () => {
    const enable = vi.fn(async () => ({ ok: false as const, error: "verify" as const }));
    render(<LiveAccess words={words} live={live()} owner actions={actions({ enable })} />);
    fill();
    tickAll();
    fireEvent.click(screen.getByRole("button", { name: "Switch live access on" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("We check your business first; we will tell you.");
    expect(screen.getByText("Live access is off.")).toBeInTheDocument();
  });
  it("switching it off asks once, says every live key stops at once, then calls the API", async () => {
    const a = actions();
    render(<LiveAccess words={words} live={live({ status: "enabled", a2p_declared_on: "2026-12-04", a2p_operator: "Airtel", hours_end: "21:00" })} owner={false} actions={a} />);
    fireEvent.click(screen.getByRole("button", { name: "Switch live access off" }));
    expect(a.disable).not.toHaveBeenCalled();
    const box = screen.getAllByText(/every live key stops at once/).at(-1) as HTMLElement;
    fireEvent.click(within(box.closest("p") as HTMLElement).getByRole("button", { name: "Yes, switch it off" }));
    await waitFor(() => expect(a.disable).toHaveBeenCalledTimes(1));
    expect(await screen.findByText("Live access is off.")).toBeInTheDocument();
  });
  it("a promise this screen has no words for (a new contract version) is never guessed: the card says it is not ready instead of a form", () => {
    render(<LiveAccess words={words} live={live({ promise_ids: [...PROMISES, "something_new"] })} owner actions={actions()} />);
    expect(screen.getByText("Live access is not ready yet. We will tell you.")).toBeInTheDocument();
    expect(screen.queryAllByRole("checkbox")).toHaveLength(0);
  });
  it("a suspended workspace is told in one sentence, with a way to switch it off", () => {
    render(<LiveAccess words={words} live={live({ status: "suspended" })} owner actions={actions()} />);
    expect(screen.getByRole("status")).toHaveTextContent("Live access is suspended. Tell our team and we will look at it.");
    expect(screen.getByRole("button", { name: "Switch live access off" })).toBeInTheDocument();
  });
});
