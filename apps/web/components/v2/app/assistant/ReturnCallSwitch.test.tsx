import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import strings from "@/i18n/strings/app.json";

import { ReturnCallSwitch } from "./ReturnCallSwitch";

afterEach(cleanup);

describe("the assistant calls back who hung up: the Owner's switch", () => {
  it("is off, says in one sentence what it does, and turns on only by the button", async () => {
    const change = vi.fn().mockResolvedValue({ ok: true, data: { available: true, enabled: true } });
    render(<ReturnCallSwitch words={wordsFor("en", ["rcs."])} initial={{ available: true, enabled: false }} change={change} />);
    expect(screen.getByText("Off")).toBeInTheDocument();
    expect(screen.getByText(/calls that person back once, within 2 hours/)).toBeInTheDocument();
    expect(change).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    expect(await screen.findByRole("status")).toBeInTheDocument();
    expect(change).toHaveBeenCalledExactlyOnceWith(true);
    expect(screen.getByText("On")).toBeInTheDocument();
  });
  it("stays as it was when the change is refused, and says so", async () => {
    render(<ReturnCallSwitch words={wordsFor("en", ["rcs."])} initial={{ available: true, enabled: false }} change={async () => ({ ok: false, error: "not_available" })} />);
    fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByText("Off")).toBeInTheDocument();
  });
  it("has every sentence in four languages, Kannada in Kannada letters", () => {
    const rows = Object.entries(strings as Record<string, Record<string, unknown>>).filter(([k]) => k.startsWith("rcs."));
    expect(rows.length).toBe(12);
    for (const [k, v] of rows) for (const l of ["te", "hi", "kn"]) expect(String(v[l]), `${k} ${l}`).not.toMatch(/[A-Za-z]/);
  });
});
