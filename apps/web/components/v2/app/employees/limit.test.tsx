import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({ default: ({ href, children, prefetch: _p, ...rest }: { href: string; children: React.ReactNode; prefetch?: boolean }) => <a href={href} {...rest}>{children}</a> }));

import { parseEmployee } from "@/lib/api/employees";
import { wordsFor } from "@/i18n/app-words";

import { EmployeeList } from "./EmployeeList";

afterEach(cleanup);
const words = wordsFor("en", ["emp."]);
const list = (limit: number, n: number) =>
  render(<EmployeeList employees={Array.from({ length: n }, (_, i) => parseEmployee({ id: `33333333-3333-4333-8333-33333333333${i}`, name: `A${i}`, role_code: "receptionist", status: "on", is_default: i === 0, languages: ["en"], calls_today: 0 }))} limit={limit} words={words} base="/b" actions={null} canAdd />);
const part = (p: string) => document.querySelector(`[data-part="${p}"]`);

describe("the AI employees limit on the AI Team page (owner, 23 Dec 2026)", () => {
  it("a shop with one employee sees its card only: no count, no 'You have 1 AI employee', no word on others", () => {
    list(1, 1);
    expect(part("emp-card")).toHaveTextContent("Answers calls and chats from customers");
    for (const p of ["emp-count", "emp-limit", "emp-new"]) expect(part(p), p).toBeNull();
    expect(document.body.textContent).not.toMatch(/You have 1|another AI employee|trial|paid/i);
  });
  it("with room for more it offers New AI employee; at the limit the plan's sentence", () => {
    list(5, 2);
    expect(part("emp-new")).toHaveAttribute("href", "/b/employees/new");
    expect(part("emp-limit")).toBeNull();
    cleanup();
    list(2, 2);
    expect(part("emp-new")).toBeNull();
    expect(part("emp-limit")).toHaveTextContent("You have all 2 AI employees your plan allows.");
  });
});
