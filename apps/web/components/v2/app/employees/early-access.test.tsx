import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({ default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a> }));

import { wordsFor } from "@/i18n/app-words";

import { EmployeeList } from "./EmployeeList";

afterEach(cleanup);
const words = wordsFor("en", ["emp."]);
const list = (early: boolean, limit = 1) => render(<EmployeeList employees={[]} limit={limit} words={words} base="/b" actions={null} canAdd early={early} />);
const line = () => document.querySelector('[data-part="emp-limit"]');

describe("the AI employees limit", () => {
  it("in free early access speaks of no trial and no paid plan", () => {
    list(true, 0);
    expect(line()).toHaveTextContent("You have 1 AI employee."); // the owner-approved launch words (14 Dec 2026)
    expect(line()).not.toHaveTextContent(/trial|paid/i);
  });
  it("outside early access says what it said", () => {
    list(false, 0);
    expect(line()).toHaveTextContent("Your trial has 1 AI employee. A paid plan has up to 5.");
  });
});
