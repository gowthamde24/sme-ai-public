import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { ProductView } from "../materials/ProductView";
import { ProductsView } from "../materials/ProductsView";
import { appDict } from "@/i18n/app";
import { parseItem as parseMaterial, parseItemSummary as parseMaterialSummary } from "@/lib/api/materials";
import { ITEM_JSON, LIST_JSON } from "@/lib/api/materials-fixtures";

import { AssistantSwitch } from "./AssistantSwitch";
import { CatalogueView } from "./CatalogueView";
import { EMPTY_QUERY } from "./catalogue-logic";
import { BASE, WORDS, rows } from "./catalogue-test-kit";

const router = vi.hoisted(() => ({ replace: vi.fn(), refresh: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => router }));
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

it.each(["en", "te", "hi", "kn"] as const)("%s: one switch and one line; pressing it saves that alone and says so", async (lang) => {
  const words = appDict(lang) as Record<string, string>;
  const set = vi.fn(async () => ({ ok: true as const }));
  render(<AssistantSwitch on set={set} words={words} />);
  const box = screen.getByRole("switch", { name: words["catalogue.tell.label"] });
  expect(box).toHaveAccessibleDescription(words["catalogue.tell.help"]);
  fireEvent.click(box);
  expect(await screen.findByRole("status")).toHaveTextContent(words["catalogue.tell.off"]);
  expect(set).toHaveBeenCalledExactlyOnceWith(false);
  expect(box).not.toBeChecked();
  expect(router.refresh).toHaveBeenCalledOnce();
});

it("a refusal is said and the switch stays as it was saved", async () => {
  render(<AssistantSwitch on={false} set={async () => ({ ok: false, error: "Only the owner may do this." })} words={WORDS} />);
  fireEvent.click(screen.getByRole("switch"));
  expect(await screen.findByRole("alert")).toHaveTextContent("Only the owner may do this.");
  await waitFor(() => expect(screen.getByRole("switch")).toBeEnabled());
  expect(screen.getByRole("switch")).not.toBeChecked();
});

it("the list says it only when it is not what one expects, and nothing when the API does not send it", () => {
  const [a] = rows();
  for (const [active, field, text] of [[false, true, "Assistant talks about it"], [true, false, "Assistant does not mention it"], [true, true, null], [false, false, null], [false, undefined, null], [true, undefined, null]] as const) {
    cleanup();
    const item = { ...a, active, ...(field === undefined ? {} : { assistant_may_tell: field }) };
    render(<CatalogueView ds base={BASE} words={WORDS} role="owner" query={EMPTY_QUERY} items={[item]} more={null} lead={null} />);
    expect(document.querySelector('[data-badge="assistant"]')?.textContent ?? null, `${active} ${field}`).toBe(text);
    expect(document.querySelector('[data-note="drafts"]')?.textContent?.includes("The assistant can already tell callers about 1 of them.") ?? false).toBe(!active && field === true);
  }
});

it("building materials: the same switch and the same word in the list", () => {
  const base = { base: BASE, words: WORDS, fields: [], custom: {}, saved: false };
  const known = { active: false, assistant_may_tell: true };
  render(<ProductView {...base} role="owner" item={parseMaterial({ ...ITEM_JSON, ...known })} tell={async () => ({ ok: true })} />);
  expect(screen.getByRole("switch")).toBeChecked();
  cleanup();
  render(<ProductView {...base} role="sales" item={parseMaterial({ ...ITEM_JSON, assistant_may_tell: false })} />);
  expect(screen.queryByRole("switch")).toBeNull();
  expect(screen.getByText("Assistant does not mention it")).toBeInTheDocument();
  cleanup();
  render(<ProductsView base={BASE} words={WORDS} role="owner" items={[parseMaterialSummary({ ...LIST_JSON.items[0], ...known })]} more={null} inStockOnly={false} />);
  expect(screen.getByText("Assistant talks about it")).toBeInTheDocument();
});
