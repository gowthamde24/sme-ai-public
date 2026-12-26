import { cleanup, fireEvent, render, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({ default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a> }));

import { wordsFor } from "@/i18n/app-words";
import type { AssistantState } from "@/lib/assistant-status/types";
import { parseEmployee } from "@/lib/api/employees";

import { EmployeeList } from "./EmployeeList";

afterEach(cleanup);
const words = wordsFor("en", ["emp.", "outcome.cat.", "nav.assistant."]);
const main = parseEmployee({ id: "33333333-3333-4333-8333-333333333333", name: "Assistant", role_code: "receptionist", status: "on", is_default: true, languages: ["en"], calls_today: 0 });
const draw = (assistant: AssistantState | null | undefined) => render(<EmployeeList employees={[main]} limit={1} words={words} base="/b" actions={null} canAdd={false} assistant={assistant} />);
const chip = () => document.querySelector('[data-part="emp-status"]')?.textContent;

describe("the main assistant's card says the same as the menu (app audit, 9 Dec: 'Not on yet' in one place, 'On' in the other)", () => {
  it.each([["not_live", "Not on yet"], ["in_training", "In training"], ["paused", "Off"]] as const)("%s reads '%s', not 'On'", (state, said) => {
    draw(state);
    expect(chip()).toBe(said);
  });
  it("reads 'On' only when the assistant is live; a state that could not be read says so and is never 'On' (review of #1738)", () => {
    draw("live");
    expect(chip()).toBe("On");
    cleanup();
    draw(null);
    expect(chip()).toBe("Could not be read just now");
    expect(document.querySelector('[data-part="emp-status"]')?.className).not.toContain("green");
    cleanup();
    draw(undefined); // the status screens are off: nothing was asked, so nothing is said
    expect(chip()).toBeUndefined();
  });
});

describe("the switch of a further AI employee", () => {
  const other = parseEmployee({ id: "44444444-4444-4444-8444-444444444444", name: "Ravi", role_code: "follow_up", status: "paused", is_default: false, languages: ["en"], calls_today: 0 });
  it("what went wrong stands under the whole card, not in the narrow column beside the name (a 360 px phone)", async () => {
    render(<EmployeeList employees={[main, other]} limit={5} words={words} base="/b" actions={{ setStatus: async () => ({ ok: false, error: "unavailable" }) }} canAdd assistant="live" />);
    const card = document.querySelector(`[data-employee="${other.id}"]`) as HTMLElement;
    fireEvent.click(within(card).getByRole("switch"));
    expect(within(card).getByText("This assistant will talk to your customers. Turn on?")).toBeInTheDocument(); // asked once first
    fireEvent.click(within(card).getByRole("button", { name: "Turn on" }));
    const alert = await within(card).findByRole("alert");
    expect(alert.parentElement).toBe(card);
    expect(card.lastElementChild).toBe(alert);
  });
});
