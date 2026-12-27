import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import { parseNewVersions } from "@/lib/api/new-versions";

import { NewVersions, type SubmitNewVersions } from "./NewVersions";

type State = [string, string | null, string | null];
const LANGS = ["te", "hi", "kn"] as const;
const api = (states: Partial<Record<(typeof LANGS)[number], State>> = {}, toSend = 0) => ({
  to_send: toSend,
  messages: ["visit_reminder", "visit_confirmation", "visit_booked"].map((replaces) => ({
    name: `${replaces}_spoken`,
    replaces,
    languages: LANGS.map((language) => {
      const [state, reject_code, in_use] = states[language] ?? ["new", null, "old"];
      return { language, text: `{{1}} ${language} {{2}} {{3}} .`, state, reject_code, in_use };
    }),
  })),
});
const READY = parseNewVersions(api({}, 9));
const words = wordsFor("en", ["wa.", "apierr.", "problem.", "today.lang."], ["dta.btn.working"]);
const draw = (data = READY, submit: SubmitNewVersions = vi.fn(), w = words) => render(<NewVersions words={w} data={data} business="City Dental" submit={submit} />);
const row = (message: string, language: string) => document.querySelector(`[data-version="${message}"] [data-language="${language}"]`);
const button = () => screen.queryByRole("button", { name: "Send to WhatsApp for approval" });

describe("new versions of our messages", () => {
  it("nothing new: nothing is drawn", () => {
    draw(parseNewVersions({ to_send: 0, messages: [] }));
    expect(document.querySelector('[data-part="new-versions"]')).toBeNull();
  });
  it("says how many are ready, shows the words as a customer gets them, and has one real button", () => {
    draw();
    expect(screen.getByRole("heading", { level: 2, name: "New versions of 3 messages are ready" })).toBeInTheDocument();
    expect(row("visit_booked", "te")).toHaveTextContent("Ravi te City Dental Wed 04 Nov, 03:00 PM .");
    expect(row("visit_booked", "te")).toHaveTextContent("Not sent yet");
    expect(screen.getAllByRole("button")).toHaveLength(1);
    expect(button()?.className).not.toContain("underline");
  });
  it("two quick presses send once; then every language waits and the button is gone", async () => {
    let done: (v: Awaited<ReturnType<SubmitNewVersions>>) => void = () => undefined;
    const submit = vi.fn(() => new Promise<Awaited<ReturnType<SubmitNewVersions>>>((r) => (done = r)));
    draw(READY, submit);
    const b = button()!;
    fireEvent.click(b);
    fireEvent.click(b);
    expect(submit).toHaveBeenCalledTimes(1);
    const waiting: State = ["waiting", null, "old"];
    await act(async () => done({ ok: true, data: { submitted: 9, failed: [], versions: parseNewVersions(api({ te: waiting, hi: waiting, kn: waiting })) } }));
    expect(screen.getByRole("status")).toHaveTextContent("Sent. WhatsApp usually answers within a day.");
    expect(document.querySelectorAll('[data-state="waiting"]')).toHaveLength(9);
    expect(button()).toBeNull();
    expect(screen.getByRole("heading", { level: 2, name: "New versions of your messages" })).toBeInTheDocument();
  });
  it("Telugu approved, Hindi waits, Kannada refused: each says which version customers get", () => {
    draw(parseNewVersions(api({ te: ["approved", null, "new"], hi: ["waiting", null, "old"], kn: ["refused", "TAG_CONTENT_MISMATCH", "old"] })));
    expect(row("visit_booked", "te")).toHaveTextContent("Approved");
    expect(row("visit_booked", "te")).toHaveTextContent("Customers get this version now.");
    expect(row("visit_booked", "hi")).toHaveTextContent("Waiting for WhatsApp");
    expect(row("visit_booked", "hi")).not.toHaveTextContent("Customers get this version now.");
    expect(row("visit_booked", "kn")).toHaveTextContent("Not accepted");
    expect(row("visit_booked", "kn")).toHaveTextContent("WhatsApp says it is another kind of message. The old version stays in use.");
    expect(button()).toBeNull();
  });
  it("a refusal without a reason, or with a word we do not know, never shows the word", () => {
    draw(parseNewVersions(api({ te: ["refused", null, null], hi: ["refused", "SOMETHING_NEW", "old"], kn: ["stopped", null, "old"] })));
    expect(row("visit_booked", "te")).toHaveTextContent("WhatsApp did not give a reason.");
    expect(row("visit_booked", "te")).not.toHaveTextContent("The old version stays in use.");
    expect(row("visit_booked", "hi")).not.toHaveTextContent("SOMETHING_NEW");
    expect(row("visit_booked", "kn")).toHaveTextContent("Stopped by WhatsApp");
  });
  it("what WhatsApp did not take is said and the button stays for it; a failed call says so", async () => {
    const failed = (code: string) => ({ id: "x", name: "visit_booked_spoken", language: "kn", code, reason: "r", metaMessage: null });
    const submit = vi.fn<SubmitNewVersions>().mockResolvedValueOnce({ ok: true, data: { submitted: 6, failed: [failed("rate_limited"), failed("unavailable"), failed("invalid_content")], versions: parseNewVersions(api({ te: ["waiting", null, "old"], hi: ["waiting", null, "old"] }, 3)) } });
    submit.mockResolvedValueOnce({ ok: false, kind: "unavailable", error: "It did not work. Try again." });
    draw(READY, submit);
    await act(async () => void fireEvent.click(button()!));
    expect(screen.getByRole("status")).toHaveTextContent("WhatsApp did not take 2 yet. Press the button again in a few minutes. WhatsApp did not accept 1. The old version stays in use.");
    await act(async () => void fireEvent.click(button()!));
    expect(screen.getByRole("alert")).toBeInTheDocument();
    expect(button()).toBeEnabled();
  });
  it.each(["en", "te", "hi", "kn"] as const)("every word is there in %s", (lang) => {
    const w = wordsFor(lang, ["wa.", "apierr.", "problem.", "today.lang."], ["dta.btn.working"]);
    draw(parseNewVersions(api({ te: ["approved", null, "new"], hi: ["stopped", null, "old"], kn: ["refused", "INVALID_FORMAT", "old"] }, 1)), vi.fn(), w);
    expect(document.querySelector('[data-part="new-versions"]')?.textContent).not.toMatch(/wa\.|today\.lang/);
  });
});
