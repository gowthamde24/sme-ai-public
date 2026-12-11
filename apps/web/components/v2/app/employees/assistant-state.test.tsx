import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({ default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a> }));

import { wordsFor } from "@/i18n/app-words";
import type { AssistantState } from "@/lib/assistant-status/types";
import { parseEmployee } from "@/lib/api/employees";

import { EmployeeList } from "./EmployeeList";

afterEach(cleanup);
const words = wordsFor("en", ["emp.", "outcome.cat.", "nav.assistant."]);
const main = parseEmployee({ id: "33333333-3333-4333-8333-333333333333", name: "Assistant", role_code: "receptionist", status: "on", is_default: true, languages: ["en"], calls_today: 0 });
const draw = (assistant: AssistantState | null) => render(<EmployeeList employees={[main]} limit={1} words={words} base="/b" actions={null} canAdd={false} assistant={assistant} />);
const chip = () => document.querySelector('[data-part="emp-status"]')?.textContent;

describe("the main assistant's card says the same as the menu (app audit, 9 Dec: 'Not live' in one place, 'On' in the other)", () => {
  it.each([["not_live", "Not live"], ["in_training", "In training"], ["paused", "Paused"]] as const)("%s reads '%s', not 'On'", (state, said) => {
    draw(state);
    expect(chip()).toBe(said);
  });
  it("reads 'On' when the assistant is live, or when its state is not known", () => {
    draw("live");
    expect(chip()).toBe("On");
    cleanup();
    draw(null);
    expect(chip()).toBe("On");
  });
});
