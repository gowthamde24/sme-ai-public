import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { formKey } from "../robust/guards";

describe("a second chat message is not taken for a second press", () => {
  it.each([["components/v2/app/today/v6/TodayBand.tsx", "phone-ask"], ["components/v2/app/today/v6/CommandBar6.tsx", "ask-input"], ["components/v2/app/today/ask/ChatPanel.tsx", "chat-input"]])("%s: the message box has a name", (file, id) => {
    expect(readFileSync(file, "utf8")).toMatch(new RegExp(`id="${id}"\\s+name="message"`));
  });
  it("the guard sees two different messages as two different forms, and the same one as the same", () => {
    const form = document.createElement("form");
    const box = form.appendChild(document.createElement("textarea"));
    box.name = "message";
    box.value = "Who called today?";
    const first = formKey(form);
    expect(formKey(form)).toBe(first);
    box.value = "And yesterday?";
    expect(formKey(form)).not.toBe(first);
  });
});

describe("Today's typing bar sits on the tab bar's real height", () => {
  it("measures the tab bar itself, from Today's own code (the tab bar is on every page and carries none of it)", () => {
    const band = readFileSync("components/v2/app/today/v6/TodayBand.tsx", "utf8");
    expect(band).toContain('document.querySelector("[data-bar-tab]")?.closest("nav")?.parentElement');
    expect(band).toContain("ref={onTabBar}");
    expect(band).toContain("bottom-[var(--tabbar-h,calc(4rem+env(safe-area-inset-bottom)))]");
    expect(readFileSync("components/v2/app/TabBar.tsx", "utf8")).not.toContain("ResizeObserver");
  });
});
