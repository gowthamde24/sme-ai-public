import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import choices from "@/lib/wa-providers/choices.json";

import { WaChooser } from "./WaChooser";

afterEach(cleanup);
const words = wordsFor("en", ["wp.", "wa.ch.", "crm.setup."]);

describe("How is your WhatsApp set up? (the chooser)", () => {
  it("eight answers from data, none chosen to start; it says WhatsApp messaging is not on yet", () => {
    render(<WaChooser words={words} />);
    expect(choices.choices).toHaveLength(8);
    expect(screen.getAllByRole("radio")).toHaveLength(8);
    expect(screen.getAllByRole("radio").every((r) => !(r as HTMLInputElement).checked)).toBe(true);
    expect(screen.getByText(/WhatsApp messaging is not switched on yet/)).toBeInTheDocument();
    expect(document.querySelector('[data-part="wa-guide"]')).toBeNull();
  });
  it("a provider the page can connect points to its card below; the others say 'We set this up with you' and offer the request", () => {
    render(<WaChooser words={words} />);
    fireEvent.click(screen.getByRole("radio", { name: "I use Interakt" }));
    expect(screen.getByRole("link", { name: "Connect Interakt below" })).toHaveAttribute("href", "#wp-interakt");
    expect(screen.queryByText("We set this up with you.")).toBeNull();
    fireEvent.click(screen.getByRole("radio", { name: "I use Wati" }));
    expect(screen.getByText("We set this up with you.")).toBeInTheDocument();
    expect(document.querySelector('[data-part="set-up-for-me"]')).not.toBeNull();
    expect(screen.queryByRole("link", { name: /Connect/ })).toBeNull();
  });
  it("every answer has its guide and what it needs, in all four languages", () => {
    for (const lang of ["en", "te", "hi", "kn"] as const) {
      const w = wordsFor(lang, ["wa.ch."]);
      for (const c of choices.choices) for (const k of [`wa.ch.${c.id}`, `wa.ch.${c.id}.d`, `wa.ch.${c.id}.need`]) expect(w[k], `${lang} ${k}`).toBeTruthy();
    }
  });
  it("no claim that WhatsApp is live, and no answer promises what is not built", () => {
    render(<WaChooser words={words} />);
    for (const c of choices.choices) {
      fireEvent.click(screen.getByRole("radio", { name: words[`wa.ch.${c.id}`] }));
      const guide = (document.querySelector('[data-part="wa-guide"]') as HTMLElement).textContent ?? "";
      expect(guide, c.id).not.toMatch(/is live|already works|will keep working/i);
    }
  });
});
