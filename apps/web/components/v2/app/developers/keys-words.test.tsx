// @vitest-environment jsdom
import { cleanup, render } from "@testing-library/react";
import { readFileSync } from "node:fs";
import path from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }) }));

import { DeveloperKeysCard } from "@/components/v2/app/settings/DeveloperKeysCard";
import { appDict } from "@/i18n/app";
import { wordsFor } from "@/i18n/app-words";
import { DEVELOPER_PAGE_WORDS } from "@/lib/developer/page-words";

afterEach(cleanup);
const RAW = /\b(sv6|jobs|today|apierr|dvp|dev|dta)\.[a-z0-9_]+(\.[a-z0-9_]+)*\b/;

describe("Developers > API keys has every word it draws (the owner's rule: never a raw key on a screen)", () => {
  it("covers every key the card names in its source", () => {
    const source = readFileSync(path.join(process.cwd(), "components/v2/app/settings/DeveloperKeysCard.tsx"), "utf8");
    const named = [...source.matchAll(/\bt\("([a-z0-9_]+(?:\.[a-z0-9_]+)+)"/g)].map((m) => m[1]);
    expect(named.length).toBeGreaterThan(20);
    const all = appDict("en") as Record<string, string>;
    for (const key of named) {
      expect(all[key], key).toBeTruthy();
      expect(DEVELOPER_PAGE_WORDS.some((p) => key.startsWith(p)), key).toBe(true);
    }
  });
  it.each(["en", "te"] as const)("draws no raw key with the page's own words (%s)", (lang) => {
    const actions = { create: vi.fn(), rotate: vi.fn(), revoke: vi.fn() };
    for (const simple of [false, true]) {
      const { container } = render(<DeveloperKeysCard words={wordsFor(lang, [...DEVELOPER_PAGE_WORDS])} lang={lang} keys={[]} usage={{ today: 0, month: 0 } as never} mock actions={actions as never} simple={simple} />);
      expect(container.textContent).not.toMatch(RAW);
      cleanup();
    }
  });
});
