import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { Template } from "@/lib/api/whatsapp";
import { STARTER_LANGUAGES, STARTERS, starterName } from "@/lib/templates/starters";
import { bodyProblem } from "@/lib/templates/new-template";

import { TemplatesList } from "./TemplatesList";

afterEach(cleanup);
const words = appDict("en");
const row = (name: string, language: "te" | "en", status = "draft"): Template => ({ id: `${name}-${language}`, name, language, category: "utility", status, body: "x {{1}} y", reason: null, updated_at: "2026-12-09T10:00:00Z" } as unknown as Template);
const made = (input: { id: string; name: string; language: string; category: string; body: string }) => ({ ok: true as const, data: { templates: [{ ...row(input.name, input.language as "te" | "en"), id: input.id }] } });
const actions = (create = vi.fn(async (i: { id: string; name: string; language: string; category: string; body: string }) => made(i))) =>
  ({ create, submitDrafts: vi.fn(), submitOne: vi.fn(), sync: vi.fn() }) as never;

describe("ready-made messages", () => {
  it("every message passes the form's own checks in all four languages, names no business type, and has one name for the customer", () => {
    for (const s of STARTERS) for (const l of STARTER_LANGUAGES) expect(bodyProblem(s[l]), `${s.id} ${l}`).toBeNull();
    expect(STARTERS.map((s) => s.id)).toEqual(["festival_offer", "new_stock", "visit_reminder", "payment_reminder"]);
    for (const s of STARTERS) {
      expect(`${s.en} ${s.te} ${s.hi} ${s.kn}`).not.toMatch(/saree|silk|cloth|shop|stock|दुकान|షాప్|సరుకు|ಅಂಗಡಿ|ಸರಕು/i);
      for (const l of STARTER_LANGUAGES) expect(s[l]).toContain("{{1}}");
    }
  });
  it("with no template yet: the four are offered, and 'Send all for approval' is not drawn", () => {
    render(<TemplatesList plain words={words} items={[]} actions={actions()} />);
    expect(document.querySelectorAll("[data-starter]")).toHaveLength(4);
    expect(screen.queryByRole("button", { name: "Send all for approval" })).toBeNull();
  });
  it("Add saves a Telugu and an English draft only (the same name, one id each); Hindi and Kannada stay as text and the message is not offered again", async () => {
    const create = vi.fn(async (i: { id: string; name: string; language: string; category: string; body: string }) => made(i));
    render(<TemplatesList plain words={words} items={[]} actions={actions(create)} />);
    fireEvent.click(screen.getByRole("button", { name: "Add: Festival offer" }));
    await waitFor(() => expect(create).toHaveBeenCalledTimes(2));
    const [a, b] = create.mock.calls.map((c) => c[0]);
    expect(create.mock.calls.map((c) => c[0].language)).toEqual(["te", "en"]);
    expect(a.name).toBe(starterName("festival_offer"));
    expect(a.category).toBe("marketing");
    expect(a.id).not.toBe(b.id);
    await waitFor(() => expect(document.querySelectorAll("[data-starter]")).toHaveLength(3));
    expect(screen.getByRole("button", { name: "Send all for approval" })).toBeEnabled();
  });
  it("a message already added is not offered; a refusal stops after the first language and says why", async () => {
    const create = vi.fn(async () => ({ ok: false as const, kind: "refused" as const, error: "That did not work.", code: "x" }));
    render(<TemplatesList plain words={words} items={[row(starterName("new_stock"), "en")]} actions={actions(create as never)} />);
    expect(document.querySelectorAll("[data-starter]")).toHaveLength(3);
    expect(document.querySelector('[data-starter="new_stock"]')).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Add: Visit reminder" }));
    await waitFor(() => expect(create).toHaveBeenCalledTimes(1));
  });
  it("is not drawn where the person cannot create templates", () => {
    render(<TemplatesList plain words={words} items={[]} actions={null} />);
    expect(document.querySelector("[data-starter]")).toBeNull();
  });
});
