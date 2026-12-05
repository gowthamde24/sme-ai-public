import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: vi.fn() }) }));

import { appDict } from "@/i18n/app";

import { TypePicker } from "./TypePicker";

afterEach(() => {
  cleanup();
  refresh.mockReset();
});
const choices = [
  { id: "clinic", name: "Clinic", line: "Doctors and appointments" },
  { id: "textiles", name: "Cloth and sarees", line: "A shop with stock" },
  { id: "general_business", name: "Something else", line: "" },
];
const FULL = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("start.type.")));
const words = { ...FULL, "start.type.title": "What kind of business is this?", "start.type.sub": "Pick one.", "start.type.err": "Could not save that. Try again.", "start.type.err.role": "Only the owner can choose this.", "start.type.err.step_up": "Confirm with your code first." };

describe("What kind of business? (asked once, for a workspace made without a type)", () => {
  it("is a plain list of rows (name, a grey line, a round radio); choosing one saves its code and refreshes the page", async () => {
    const save = vi.fn(async () => ({ ok: true as const }));
    render(<TypePicker choices={choices} words={words} save={save} />);
    expect(screen.getByRole("radiogroup", { name: "What kind of business is this?" })).toBeInTheDocument();
    expect(screen.getAllByRole("radio")).toHaveLength(3);
    expect(screen.queryByText(/saree/i, { selector: "legend, p" })).toBeNull();
    // a pick is only a pick: the black border is followed by a plain line and a Continue button that was off before
    expect(screen.getByRole("button", { name: "Continue" })).toBeDisabled();
    fireEvent.click(screen.getByRole("radio", { name: /Clinic/ }));
    expect(save).not.toHaveBeenCalled();
    expect(screen.getByText(/You chose Clinic\. Press Continue/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Continue with Clinic" }));
    await waitFor(() => expect(save).toHaveBeenCalledWith("clinic", undefined));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(await screen.findByText("Saved: Clinic. Opening your first steps…")).toBeInTheDocument();
  });
  it("says why it did not save (not the owner, the two-step code is needed, or a plain failure) and leaves nothing chosen", async () => {
    const save = vi.fn(async () => ({ ok: false as const, error: "step_up" as const }));
    render(<TypePicker choices={choices} words={words} save={save} />);
    fireEvent.click(screen.getByRole("radio", { name: /Something else/ }));
    fireEvent.click(screen.getByRole("button", { name: "Continue with Something else" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Confirm with your code first.");
    expect(refresh).not.toHaveBeenCalled();
    // the alert is set inside the same async action that is still ending, so for a moment the button still reads "Saving…": wait for it, never read it in the same tick (CI failed on this at 5 Dec 2026)
    expect(await screen.findByRole("button", { name: "Continue with Something else" })).toBeEnabled(); // the choice stays, to try again
  });
  it("a single radio change (a stray tap, an arrow key) saves nothing: only Continue with <type> saves", async () => {
    const save = vi.fn(async () => ({ ok: true as const }));
    render(<TypePicker choices={choices} words={words} save={save} />);
    const radio = screen.getByRole("radio", { name: /Cloth and sarees/ });
    fireEvent.click(radio);
    fireEvent.keyDown(radio, { key: "ArrowRight" });
    fireEvent.change(screen.getByRole("radio", { name: /Something else/ }), { target: { checked: true } });
    await new Promise((r) => setTimeout(r, 30));
    expect(save).not.toHaveBeenCalled();
    expect(refresh).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("radio", { name: /Cloth and sarees/ }));
    expect(screen.getByRole("button", { name: "Continue with Cloth and sarees" })).toBeEnabled();
  });
  it("if the picker is still there a moment after saving (a cached page), the page is asked again", async () => {
    // fake timers: the retries come after 1.5, 4 and 8 s; the test moves the clock instead of waiting (it waited 1.5 s for real, and the CI slow-test guard allows 3 s per test)
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    try {
      const save = vi.fn(async () => ({ ok: true as const }));
      render(<TypePicker choices={choices} words={words} save={save} />);
      fireEvent.click(screen.getByRole("radio", { name: /Clinic/ }));
      fireEvent.click(screen.getByRole("button", { name: "Continue with Clinic" }));
      await act(async () => void (await vi.advanceTimersByTimeAsync(10)));
      expect(refresh).toHaveBeenCalledTimes(1); // asked once, at once
      await act(async () => void (await vi.advanceTimersByTimeAsync(1500)));
      expect(refresh.mock.calls.length).toBeGreaterThanOrEqual(2); // and again 1.5 s later
      await act(async () => void (await vi.advanceTimersByTimeAsync(8000)));
      expect(refresh.mock.calls.length).toBeGreaterThanOrEqual(4); // and at 4 s and at 8 s, then no more
    } finally {
      vi.useRealTimers();
    }
  });

  it("Other asks 'What kind of business is it?' inline (3 to 60 letters, an example); Continue waits for it and sends the words with the code (owner, 26 Nov 2026)", async () => {
    const save = vi.fn(async () => ({ ok: true as const }));
    const withOther = [...choices, { id: "other", name: "Other", line: "" }];
    render(<TypePicker choices={withOther} words={words} save={save} />);
    expect(screen.queryByLabelText("What kind of business is it?")).toBeNull(); // not asked for the types that need no words
    fireEvent.click(screen.getByRole("radio", { name: /Other/ }));
    const field = screen.getByLabelText("What kind of business is it?") as HTMLInputElement;
    expect(field).toHaveAttribute("placeholder", "For example: tent house");
    expect(field).toBeRequired();
    const go = screen.getByRole("button", { name: /Continue/ });
    expect(go).toBeDisabled();
    fireEvent.change(field, { target: { value: "ab" } });
    expect(go).toBeDisabled(); // too short
    fireEvent.change(field, { target: { value: "  Tent   house " } });
    expect(go).toBeEnabled();
    fireEvent.click(go);
    await waitFor(() => expect(save).toHaveBeenCalledWith("other", "  Tent   house "));
  });
});

