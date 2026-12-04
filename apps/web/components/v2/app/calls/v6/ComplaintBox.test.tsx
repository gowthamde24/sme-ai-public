import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import type { ComplaintAnswer } from "@/lib/calls/complaints";

import { ComplaintBox, type ReportComplaint } from "./ComplaintBox";

const W = wordsFor("en", ["cpl.", "calls6."], ["li.reload"]);
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
const ans = (n: number): ComplaintAnswer => ({ id: "c1", complaints10d: n, warn: n >= 3, paused: n >= 5 });
const draw = (report: ReportComplaint) => render(<ComplaintBox words={W} report={report} />);
const open = () => fireEvent.click(screen.getByRole("button", { name: "Report a complaint about this call" }));
const send = async () => act(async () => void fireEvent.click(screen.getByRole("button", { name: "Record the complaint" })));

describe("Report a complaint on a finished call", () => {
  it("is one quiet button; it opens three plain choices and says what it does BEFORE it records", () => {
    draw(vi.fn());
    expect(document.querySelector('[data-part="complaint-form"]')).toBeNull();
    open();
    const group = screen.getByRole("radiogroup", { name: "Who told you about the complaint?" });
    expect(within(group).getAllByRole("radio").map((r) => r.textContent)).toEqual(["The person complained to us", "The person complained to our phone company", "The person complained to the regulator (for example TRAI)"]);
    expect(screen.getByText(/At 3 complaints in 10 days you get a warning; at 5, your real outbound calls pause by themselves/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Record the complaint" })).toBeDisabled(); // nothing is chosen for the person
  });
  it("records the chosen kind ONCE; the first one says how many are on record and the form is gone", async () => {
    const report = vi.fn(async () => ({ ok: true as const, answer: ans(1) }));
    draw(report);
    open();
    fireEvent.click(screen.getByRole("radio", { name: "The person complained to the regulator (for example TRAI)" }));
    expect(screen.getByRole("radio", { name: /regulator/ })).toHaveAttribute("aria-checked", "true");
    await send();
    expect(report).toHaveBeenCalledTimes(1);
    expect(report).toHaveBeenCalledWith("regulator");
    expect(screen.getByRole("status")).toHaveTextContent("Recorded. It is the only complaint on record in the last 10 days.");
    expect(document.querySelector('[data-part="complaint-form"]')).toBeNull();
    expect(screen.queryByRole("button", { name: "Report a complaint about this call" })).toBeNull();
  });
  it("from 3 complaints it warns; from 5 it says the real outbound calls are paused and when they start again", async () => {
    draw(vi.fn(async () => ({ ok: true as const, answer: ans(3) })));
    open();
    fireEvent.click(screen.getAllByRole("radio")[0]);
    await send();
    expect(screen.getByRole("alert")).toHaveTextContent("Recorded. 3 complaints are on record in the last 10 days.");
    expect(screen.getByRole("alert")).toHaveTextContent("Careful: at 5 complaints in 10 days your real outbound calls pause by themselves.");
    cleanup();
    draw(vi.fn(async () => ({ ok: true as const, answer: ans(5) })));
    open();
    fireEvent.click(screen.getAllByRole("radio")[1]);
    await send();
    const alert = screen.getByRole("alert");
    expect(alert).toHaveAttribute("data-level", "paused");
    expect(alert).toHaveTextContent("Real outbound calls are paused: 5 complaints in the last 10 days. They start again by themselves when the older ones are more than 10 days old.");
    expect(alert).not.toHaveTextContent("Careful:");
  });
  it("while it records the button is off and says so (a second press would count twice)", async () => {
    let finish: (v: unknown) => void = () => undefined;
    const report = vi.fn(() => new Promise((r) => (finish = r)));
    draw(report as never);
    open();
    fireEvent.click(screen.getAllByRole("radio")[0]);
    fireEvent.click(screen.getByRole("button", { name: "Record the complaint" }));
    expect(await screen.findByRole("button", { name: "Recording…" })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Recording…" }));
    expect(report).toHaveBeenCalledTimes(1);
    await act(async () => finish({ ok: true, answer: ans(1) }));
  });
  it("a failure that may have saved it says so and offers Reload, never 'Nothing was changed'", async () => {
    const reload = vi.fn();
    vi.stubGlobal("location", { ...window.location, reload });
    draw(vi.fn(async () => ({ ok: false as const, error: "unconfirmed" })));
    open();
    fireEvent.click(screen.getAllByRole("radio")[2]);
    await send();
    const err = screen.getByRole("alert");
    expect(err).toHaveTextContent("We could not confirm it. It may have been recorded: reload the page and check before you try again, so it is not counted twice.");
    expect(err).not.toHaveTextContent("Nothing was changed");
    fireEvent.click(screen.getByRole("button", { name: "Reload the page" }));
    expect(reload).toHaveBeenCalledTimes(1);
  });
  it("a refusal that recorded nothing keeps its own sentence and no Reload; Cancel closes the form", async () => {
    draw(vi.fn(async () => ({ ok: false as const, error: "forbidden" })));
    open();
    fireEvent.click(screen.getAllByRole("radio")[0]);
    await send();
    expect(screen.getByRole("alert")).toHaveTextContent("Only the Owner or an Admin can record a complaint.");
    expect(screen.queryByRole("button", { name: "Reload the page" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(document.querySelector('[data-part="complaint-form"]')).toBeNull();
  });
  it("the chosen kind is filled with a tick and every choice is a 44 px target", () => {
    draw(vi.fn());
    open();
    fireEvent.click(screen.getAllByRole("radio")[1]);
    expect(screen.getAllByRole("radio")[1].textContent).toContain("✓");
    expect(screen.getAllByRole("radio")[1].className).toContain("bg-ink");
    for (const r of screen.getAllByRole("radio")) expect(r.className).toContain("min-h-[44px]");
  });
});
