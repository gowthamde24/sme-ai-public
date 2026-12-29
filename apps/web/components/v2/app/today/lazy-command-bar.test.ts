import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

/** 29 Dec 2026 (speed table): the older command bar of Today is drawn only when the new design is off, yet it was 13 KB of script on every phone; it is a lazy chunk now. */
const dir = join(process.cwd(), "components/v2/app/today");
describe("Today's older command bar is a lazy chunk", () => {
  it("the Today view imports it from the lazy file, never directly", () => {
    const view = readFileSync(join(dir, "TodayView.tsx"), "utf8");
    expect(view).toMatch(/import \{ CommandBar \} from "\.\/LazyCommandBar";/);
    expect(view).not.toMatch(/from "\.\/CommandBar"/);
  });
  it("the lazy file loads it with next/dynamic and nothing else", () => {
    const lazy = readFileSync(join(dir, "LazyCommandBar.tsx"), "utf8");
    expect(lazy).toContain('dynamic(() => import("./CommandBar")');
  });
});
