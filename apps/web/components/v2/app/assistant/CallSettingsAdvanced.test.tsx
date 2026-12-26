import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: () => undefined }) }));

import { appDict } from "@/i18n/app";
import { NOT_USED_YET } from "@/lib/call-settings/campaign";
import { defaultCallSettings, type CallSettings } from "@/lib/call-settings/types";

import { CallSettingsAdvanced } from "./CallSettingsAdvanced";

const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("calls.") || k.startsWith("asst.hours") || k.startsWith("asst.day.") || k.startsWith("today.err.")));
const save = vi.fn(async (input: unknown) => (void input, { ok: true }) as { ok: true } | { ok: false; error: string });
const draw = (over: Partial<{ initial: CallSettings; canEdit: boolean; mock: boolean }> = {}) =>
  render(<CallSettingsAdvanced words={words} initial={over.initial ?? defaultCallSettings(null)} canEdit={over.canEdit ?? true} mock={over.mock ?? false} saved={false} actions={{ save }} />);
const submit = async () => act(async () => void fireEvent.click(screen.getByRole("button", { name: "Save call settings" })));

beforeEach(() => {
  save.mockClear();
  refresh.mockReset();
});
afterEach(cleanup);

describe("Settings > AI assistant > Advanced (call settings)", () => {
  it("is a closed part with a plain heading, the groups of the contract and the shop's defaults in it", () => {
    draw();
    const part = document.querySelector("details[data-settings='call-settings']")!;
    expect(part).not.toHaveAttribute("open");
    expect(within(part as HTMLElement).getByText("Advanced: how calls behave")).toBeInTheDocument();
    for (const g of ["Trying again", "When it calls", "Who takes over a call"]) expect(screen.getByText(g)).toBeInTheDocument();
    for (const g of ["On the line", "Names and words", "Safety", "What it may call about"]) expect(screen.queryByText(g), g).toBeNull();
    expect(screen.getAllByLabelText("Tries (0 = never again)").map((i) => (i as HTMLInputElement).value)).toEqual(["2", "3", "2"]);
    // what no call reads is not offered (owner's rule for the launch, 25 Dec 2026)
    expect(document.querySelector("form")!.textContent).not.toMatch(/same time|voicemail|Silence|Longest call|interrupt|hmm|Remember|phone menu|pause by itself|Said as|listen for/i);
    expect(screen.getByLabelText("Same hours as your assistant")).toBeChecked();
    expect(screen.queryByLabelText("From")).toBeNull(); // own hours only when chosen
  });
  it("saves the whole value after a few changes: a retry, own hours, a holiday; what is not shown is sent as it was", async () => {
    const was: CallSettings = { ...defaultCallSettings(["programmes"]), detect_phone_menu: false, pronunciations: [{ written: "Kanchipuram", spoken: "Kanchi-puram" }], keywords: ["pattu"], auto_pause_refusals_per_hour: 25 };
    draw({ initial: was });
    fireEvent.change(screen.getAllByLabelText("Tries (0 = never again)")[0], { target: { value: "4" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    fireEvent.click(screen.getByLabelText("Same hours as your assistant"));
    fireEvent.change(screen.getByLabelText("From"), { target: { value: "10:15" } });
    await submit();
    expect(save).toHaveBeenCalledTimes(1);
    const sent = save.mock.calls[0][0] as CallSettings;
    expect(sent.retry_busy).toEqual({ count: 4, gap_minutes: 30 });
    expect(sent.holidays).toHaveLength(1);
    expect(sent.hours).toMatchObject({ from_minute: 615, to_minute: 1140, days: [1, 2, 3, 4, 5, 6] });
    for (const k of NOT_USED_YET) expect(sent[k], k).toEqual(was[k]); // not drawn, and sent as it was
    expect(sent.allowed_purposes).toEqual(was.allowed_purposes);
    expect(await screen.findByRole("status")).toHaveTextContent("Saved.");
    expect(refresh).toHaveBeenCalled();
  });
  it("a hand-over person: a topic goes to one person; the phone needs + and digits, else Save is off", async () => {
    draw();
    fireEvent.click(screen.getAllByRole("button", { name: "Add a person" }).at(-1)!);
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "Ravi" } });
    expect(screen.getByLabelText("Phone number (starts with +91)")).toHaveValue("+91");
    expect(screen.getByRole("button", { name: "Save call settings" })).toBeDisabled(); // +91 alone is not a number
    fireEvent.change(screen.getByLabelText("Phone number (starts with +91)"), { target: { value: "+91 98765-43210" } });
    expect(screen.getByLabelText("Phone number (starts with +91)")).toHaveValue("+919876543210");
    expect(screen.getByRole("button", { name: "Save call settings" })).toBeEnabled();
    expect(screen.getByText(/Only the Owner and Admin see these names and numbers/)).toBeInTheDocument();
  });
  it("only the Owner saves: for anyone else every field and Save are off", () => {
    draw({ canEdit: false });
    expect(screen.getByRole("button", { name: "Save call settings" })).toBeDisabled();
    expect(screen.getAllByLabelText("Tries (0 = never again)")[0]).toBeDisabled();
  });
  it("a refusal is said in our words: the second factor (with the way to Security), a locked call, a closed plan, anything else", async () => {
    for (const [error, text] of [["mfa", /authenticator app/], ["locked", /A school cannot switch that on/], ["read_only", /read-only/], ["invalid", /That did not save/]] as const) {
      cleanup();
      save.mockResolvedValueOnce({ ok: false, error });
      draw();
      await submit();
      expect(await screen.findByRole("alert")).toHaveTextContent(text);
      if (error === "mfa") expect(screen.getByRole("link", { name: /Security|authenticator/i })).toHaveAttribute("href", "/app/security");
    }
  });
  it("test mode says the choices stay on this device", () => {
    draw({ mock: true });
    expect(screen.getByRole("note")).toHaveTextContent("Test mode: these choices are kept on this device only.");
  });
});
