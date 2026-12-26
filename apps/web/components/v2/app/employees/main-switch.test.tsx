import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("next/link", () => ({ default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a> }));

import { wordsFor } from "@/i18n/app-words";
import { parseEmployee } from "@/lib/api/employees";
import type { AssistantStatus } from "@/lib/assistant-status/types";

import { EmployeeList } from "./EmployeeList";

afterEach(cleanup);
const words = wordsFor("en", ["emp.", "outcome.cat.", "nav.assistant.", "mya.pause", "mya.live", "mya.err.", "mya.missing."], ["mya.g.sub.held"]);
const vijaya = parseEmployee({ id: "33333333-3333-4333-8333-333333333333", name: "Vijaya", role_code: "receptionist", status: "on", is_default: true, languages: ["en"], calls_today: 0 });
const LIVE: AssistantStatus = { state: "live", canGoLive: true, missing: [], usingDefaults: [] };
const draw = (over: Partial<AssistantStatus> = {}, owner = true, callsStart: string | null = "te") => {
  const status = { ...LIVE, ...over };
  const act = vi.fn(async (what: "go-live" | "pause") => ({ ok: true as const, state: what === "pause" ? ("paused" as const) : ("live" as const) }));
  render(<EmployeeList employees={[vijaya]} limit={1} words={words} base="/b" actions={null} canAdd={false} assistant={status.state} main={{ status, act: owner ? act : null, callsStart }} />);
  return act;
};
const card = () => document.querySelector('[data-part="emp-card"]') as HTMLElement;

describe("the main assistant's card (owner, 24 Dec 2026)", () => {
  it("says 'Main assistant' on its own line (a phone left a loose dot after the name), without 'Receptionist', and names the language calls start in", () => {
    draw();
    expect(screen.getByRole("heading", { level: 2 })).toHaveTextContent(/^Vijaya$/);
    expect(card()).toHaveTextContent("Main assistant");
    expect(card()).toHaveTextContent(String(words["emp.role.receptionist.d"]));
    expect(card()).not.toHaveTextContent("Receptionist");
    expect(card()).toHaveTextContent("తెలుగు · No calls today");
    expect(card()).not.toHaveTextContent("English");
  });
  it("while it is off, it does not say that it answers every call", () => {
    draw({ state: "paused" });
    expect(card()).not.toHaveTextContent(String(words["emp.role.receptionist.d"]));
  });
  it("names no language when it is not known where calls start", () => {
    draw({}, true, null);
    expect(card()).not.toHaveTextContent(/English|తెలుగు/);
  });
  it("turning off is asked once; 'Keep it on' changes nothing, 'Turn off calls' pauses", async () => {
    const act = draw();
    const sw = screen.getByRole("switch", { name: "Vijaya" });
    expect(sw).toHaveAttribute("aria-checked", "true");
    fireEvent.click(sw);
    expect(card()).toHaveTextContent("Calls to your number will not be answered while your assistant is off. WhatsApp and website messages continue as set. It takes a few minutes.");
    fireEvent.click(screen.getByRole("button", { name: "Keep it on" }));
    expect(act).not.toHaveBeenCalled();
    fireEvent.click(sw);
    fireEvent.click(screen.getByRole("button", { name: "Turn off calls" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(act).toHaveBeenCalledWith("pause");
  });
  it("paused: the switch is off and turns it on again at once", async () => {
    const act = draw({ state: "paused" });
    const sw = screen.getByRole("switch", { name: "Vijaya" });
    expect(sw).toHaveAttribute("aria-checked", "false");
    expect(sw).toHaveTextContent("Off");
    fireEvent.click(sw);
    await waitFor(() => expect(act).toHaveBeenCalledWith("go-live"));
  });
  it("something missing: the switch cannot be pressed and the way to fix it is there", () => {
    draw({ state: "not_live", canGoLive: false, missing: ["phone_number"] });
    expect(screen.getByRole("switch")).toBeDisabled();
    expect(screen.getByRole("link", { name: "Open Phone numbers" })).toHaveAttribute("href", "/b/phone-number");
  });
  it("held by support: no switch, and who to write to", () => {
    draw({ state: "paused", heldBySupport: true });
    expect(screen.queryByRole("switch")).toBeNull();
    expect(card()).toHaveTextContent(/support has turned your assistant off/);
  });
  it("anyone but the Owner reads the state and has no switch", () => {
    draw({}, false);
    expect(screen.queryByRole("switch")).toBeNull();
    expect(document.querySelector('[data-part="emp-status"]')).toHaveTextContent("On");
  });
});
