import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";

import { CheckPayments, checkResultOf } from "./CheckPayments";
import { StatementRange } from "./StatementRange";

const W = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("cr.")));
afterEach(cleanup);
const stmt = (o: Record<string, unknown> = {}) => ({ items: [], hasMore: false, nextBefore: null, balanceText: "₹5", openingText: null, closingText: null, ...o }) as never;

describe("Check my payments", () => {
  it("a form with one button; the counts and the failure each have their own plain line", () => {
    const { rerender } = render(<CheckPayments words={W} check={vi.fn(async () => undefined)} result={null} />);
    expect(screen.getByRole("button", { name: "Check my payments" })).toBeInTheDocument();
    expect(screen.getByText(/pressing again is safe/)).toBeInTheDocument();
    rerender(<CheckPayments words={W} check={vi.fn(async () => undefined)} result={{ kind: "ok", checked: 3, settled: 1, failed: 0 }} />);
    expect(screen.getByRole("status")).toHaveTextContent("Open payments checked: 3. Paid and added now: 1. Failed: 0.");
    rerender(<CheckPayments words={W} check={vi.fn(async () => undefined)} result={{ kind: "ok", checked: 0, settled: 0, failed: 0 }} />);
    expect(screen.getByRole("status")).toHaveTextContent("No payment is waiting.");
    rerender(<CheckPayments words={W} check={vi.fn(async () => undefined)} result={{ kind: "unconfirmed" }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("A payment may have been added");
    expect(screen.getByRole("alert").textContent).not.toMatch(/nothing was changed/i);
    rerender(<CheckPayments words={W} check={vi.fn(async () => undefined)} result={{ kind: "forbidden" }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Only the Owner");
  });
  it("what the tab was opened with is read strictly: whole small numbers or nothing", () => {
    expect(checkResultOf({ check: "ok", c: "3", s: "1", f: "0" })).toEqual({ kind: "ok", checked: 3, settled: 1, failed: 0 });
    expect(checkResultOf({ check: "unconfirmed" })).toEqual({ kind: "unconfirmed" });
    expect(checkResultOf({ check: "forbidden" })).toEqual({ kind: "forbidden" });
    for (const bad of [{}, { check: "ok" }, { check: "ok", c: "x", s: "1", f: "0" }, { check: "ok", c: "-1", s: "1", f: "0" }, { check: "ok", c: "1234567", s: "1", f: "0" }, { check: "<b>", c: "1", s: "1", f: "1" }]) expect(checkResultOf(bad)).toBeNull();
  });
});

describe("the statement's period", () => {
  it("two date fields that reload the tab (a GET form with the tab kept); no period shows no balances line", () => {
    const { container } = render(<StatementRange words={W} range={null} bad={false} statement={stmt()} tabHref="/x?tab=statement" />);
    const form = container.querySelector("form") as HTMLFormElement;
    expect(form.method).toBe("get");
    expect(form.querySelector("input[name=tab]")).toHaveValue("statement");
    expect(screen.getByLabelText("From")).toHaveAttribute("type", "date");
    expect(screen.getByLabelText("To")).toHaveAttribute("type", "date");
    expect(screen.queryByText(/balance at the start/)).toBeNull();
    expect(screen.queryByRole("link", { name: "Show everything" })).toBeNull();
  });
  it("with a period: the dates stay in the fields, the opening and closing balances are said, and there is a way back to everything", () => {
    render(<StatementRange words={W} range={{ from: "2026-11-01", to: "2026-11-30" }} bad={false} statement={stmt({ openingText: "₹100", closingText: "₹80" })} tabHref="/x?tab=statement" />);
    expect(screen.getByLabelText("From")).toHaveValue("2026-11-01");
    expect(screen.getByLabelText("To")).toHaveValue("2026-11-30");
    expect(screen.getByText("From 2026-11-01 to 2026-11-30: balance at the start ₹100, at the end ₹80.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Show everything" })).toHaveAttribute("href", "/x?tab=statement");
  });
  it("dates that cannot be used are said", () => {
    render(<StatementRange words={W} range={null} bad statement={stmt()} tabHref="/x" />);
    expect(screen.getByRole("alert")).toHaveTextContent("Those dates cannot be used.");
  });
});
