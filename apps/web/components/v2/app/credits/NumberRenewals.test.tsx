import { readFileSync } from "node:fs";
import path from "node:path";

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import app from "@/i18n/strings/app.json";
import type { PlannedNumber } from "@/lib/phone-picker/renewal";

import { NumberRenewals } from "./NumberRenewals";

/** The REAL words of the app, exactly the ones the Billing page hands down (every `ren.` key): a word the buttons need that is not among them shows as a raw key on the screen, so this test never adds a word of its own. */
const dict = app as unknown as Record<string, Record<string, string>>;
const wordsOf = (lang: string) => Object.fromEntries(Object.entries(dict).filter(([k]) => k.startsWith("ren.")).map(([k, v]) => [k, v[lang]]));
const WORDS = wordsOf("en");
const ID = "00000000-0000-4000-8000-0000000000a1";
const N = (over: Partial<PlannedNumber> = {}): PlannedNumber => ({ id: ID, number: "+914071234567", display: "040 7123 4567", type: "landline", lifecycle: "active", renewal: "on", renewsOn: "2027-01-15", endsOn: null, rentText: "₹499", state: "active", paidUntil: "2027-01-14", releaseOn: null, ...over });
const draw = (numbers: PlannedNumber[], o: { renewNow?: unknown; renew?: unknown; releasePart?: boolean } = {}) =>
  render(<NumberRenewals words={WORDS} locale="en-IN" numbers={numbers} renew={(o.renew ?? vi.fn(async () => ({ ok: true }))) as never} renewNow={(o.renewNow === undefined ? vi.fn() : o.renewNow) as never} releasePart={o.releasePart} />);

describe("Your numbers on Billing", () => {
  it("shows the renewal day, the price and the paid-until day, with Stop renewing and no Renew now for a healthy number", () => {
    draw([N()]);
    const box = document.querySelector("[data-part=number-renewals]") as HTMLElement;
    expect(box).toHaveTextContent("Renews on 15 January 2027 · ₹499 from your credits");
    expect(box).toHaveTextContent("Paid until 14 January 2027");
    expect(screen.getByRole("button", { name: "Stop renewing" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Renew now/ })).toBeNull();
  });
  it("Renew now names the price and takes nothing in one press: a step asks once, then a line says the new last day", async () => {
    const renewNow = vi.fn(async () => ({ ok: true as const, number: N({ paidUntil: "2027-02-14" }) }));
    draw([N({ state: "due_soon" })], { renewNow });
    fireEvent.click(screen.getByRole("button", { name: "Renew now · ₹499" }));
    expect(renewNow).not.toHaveBeenCalled();
    expect(screen.getByText("Take ₹499 from your credits now and renew this number for another month?")).toBeInTheDocument();
    fireEvent.click(document.querySelector("[data-part=renew-now-yes]") as HTMLElement);
    await waitFor(() => expect(renewNow).toHaveBeenCalledWith(ID));
    expect(await screen.findByRole("status")).toHaveTextContent("Renewed. Paid until 14 February 2027.");
  });
  it("credits short, the second code and 'only the owner' are said in the app's own words (never a raw key), and nothing changes", async () => {
    for (const [error, said] of [["credits", /credits are too low/], ["step_up", /second code/], ["forbidden", /Only the owner/], ["no_rent", /no monthly rent/], ["released", /already been released/]] as const) {
      const renewNow = vi.fn(async () => ({ ok: false as const, error }));
      const { unmount } = draw([N({ state: "due_soon" })], { renewNow });
      fireEvent.click(screen.getByRole("button", { name: "Renew now · ₹499" }));
      fireEvent.click(document.querySelector("[data-part=renew-now-yes]") as HTMLElement);
      const alert = await screen.findByRole("alert");
      expect(alert, error).toHaveTextContent(said);
      expect(alert.textContent, error).not.toMatch(/\b(ren|pick)\.[a-z]/);
      unmount();
    }
  });
  it("a held number says so; its last day and 'answers calls until' only once C1's release part works", () => {
    const held = N({ lifecycle: "held", state: "held", releaseOn: "2027-01-31" });
    draw([held]);
    expect(document.body).toHaveTextContent("Your credits are too low to renew this number. It still answers calls; add credits to keep it.");
    expect(document.body).not.toHaveTextContent("31 January 2027");
    expect(screen.getAllByRole("button", { name: "Renew now · ₹499" })).toHaveLength(1);
    document.body.innerHTML = "";
    draw([held], { releasePart: true });
    expect(document.body).toHaveTextContent("It still answers calls until 31 January 2027; add credits before then to keep it.");
  });
  it("an ending number has Keep this number; a released one is not listed; no number draws nothing", () => {
    draw([N({ id: "00000000-0000-4000-8000-0000000000b2", lifecycle: "ending", renewal: "off", endsOn: "2027-01-14" }), N({ id: "00000000-0000-4000-8000-0000000000b3", lifecycle: "released" })]);
    expect(screen.getByRole("button", { name: "Keep this number" })).toBeInTheDocument();
    expect(document.body).not.toHaveTextContent("Released.");
    document.body.innerHTML = "";
    draw([]);
    expect(document.querySelector("[data-part=number-renewals]")).toBeNull();
  });
  it("Stop renewing explains first, and says 'then it is released' only once C1's release part works", async () => {
    const renew = vi.fn(async () => ({ ok: true }));
    draw([N()], { renew });
    fireEvent.click(screen.getByRole("button", { name: "Stop renewing" }));
    expect(screen.getByText(/It keeps working until 14 January 2027\. Nothing more is taken/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/then it is released/);
    expect(renew).not.toHaveBeenCalled();
    fireEvent.click(document.querySelector("[data-part=stop-now]") as HTMLElement);
    await waitFor(() => expect(renew).toHaveBeenCalledWith(ID, false));
    document.body.innerHTML = "";
    draw([N()], { releasePart: true });
    fireEvent.click(screen.getByRole("button", { name: "Stop renewing" }));
    expect(screen.getByText(/It keeps answering calls until 14 January 2027, then it is released\./)).toBeInTheDocument();
  });
});

describe("the words of the two buttons are all among the `ren.` words the pages hand down", () => {
  const SRC = ["../phone/RenewalAct.tsx", "../phone/RenewNowAct.tsx"].map((f) => readFileSync(path.resolve(import.meta.dirname, f), "utf8")).join("\n");
  it("no word of another family (pick.*) is looked up by them, and every `ren.` word has all four languages", () => {
    expect(SRC).not.toMatch(/"pick\./);
    const used = [...new Set([...SRC.matchAll(/"(ren\.[a-z_.]+)"/g)].map((m) => m[1]))];
    expect(used.length).toBeGreaterThan(10);
    for (const k of used) for (const lang of ["en", "te", "hi", "kn"]) expect(dict[k]?.[lang], `${k} ${lang}`).toBeTruthy();
  });
});
