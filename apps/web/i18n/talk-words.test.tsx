import fs from "node:fs";
import path from "node:path";
import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { TalkLiveBody } from "@/components/v2/app/ds/talk/TalkLive";
import type { TalkLive } from "@/components/v2/app/ds/talk/use-talk-live";
import { TALK_WORDS } from "@/lib/browser-voice/talk-words";

import app from "./strings/app.json";
import { wordsFor } from "./app-words";

afterEach(cleanup);
const WEB = path.resolve(__dirname, "..");
const TALK = path.join(WEB, "components/v2/app/ds/talk");
const files = fs.readdirSync(TALK).filter((f) => /\.tsx?$/.test(f) && !/\.test\./.test(f)).map((f) => fs.readFileSync(path.join(TALK, f), "utf8"));
const store = Object.keys(app as Record<string, unknown>);

describe("the words of the live talk view", () => {
  it("every key its files name is in the string store and inside one of TALK_WORDS' groups", () => {
    const named = [...new Set(files.flatMap((s) => [...s.matchAll(/["`]((?:dst|bv|tv6)\.[a-z0-9_.]*[a-z0-9_])["`]/g)].map((m) => m[1])))];
    expect(named.length).toBeGreaterThan(30);
    expect(named.filter((k) => !store.includes(k) && !store.some((s) => s.startsWith(`${k}.`))), "not in the store").toEqual([]);
    expect(named.filter((k) => !TALK_WORDS.some((g) => k.startsWith(g) || `${k}.`.startsWith(g))), "not loaded by TALK_WORDS").toEqual([]);
  });
  it("every screen that draws the view loads the whole list", () => {
    const hosts = ["app/app/tenants/[tenantId]/calls/calls-v6-data.tsx", "app/app/tenants/[tenantId]/employees/[employeeId]/page.tsx", "app/app/tenants/[tenantId]/employees/new/page.tsx", "app/app/tenants/[tenantId]/my-assistant/view.tsx", "app/app/tenants/[tenantId]/today-v6.tsx"];
    for (const f of hosts) expect(fs.readFileSync(path.join(WEB, f), "utf8"), f).toContain("...TALK_WORDS");
    const drawn: string[] = [];
    const walk = (d: string) => fs.readdirSync(d, { withFileTypes: true }).forEach((e) => (e.isDirectory() ? walk(path.join(d, e.name)) : /\.tsx$/.test(e.name) && !/\.test\./.test(e.name) && /<TalkLiveBody\b/.test(fs.readFileSync(path.join(d, e.name), "utf8")) ? drawn.push(e.name) : undefined));
    walk(path.join(WEB, "components"));
    expect(drawn.sort(), "a new screen that draws the view: add its page to `hosts` above").toEqual(["HearItYourself.tsx", "LiveBar.tsx", "OutgoingPractice.tsx", "PracticePanel.tsx", "ReadyScreen.tsx"]);
  });
  it.each(["en", "te", "hi", "kn"] as const)("a running conversation shows no raw key in %s, with the jump button there too", (lang) => {
    const live = {
      real: true, active: true, state: "listening", seconds: 12, muted: false, plan: null, answer: null, connecting: false, problem: null, turnProblem: null, notice: { kind: "ending", seconds: 30 }, analyser: null, step: null,
      lines: [{ who: "owner", text: "Hello" }, { who: "assistant", text: "Namaste", cut: true }], start: vi.fn(), end: vi.fn(), toggleMute: vi.fn(), decide: vi.fn(), finished: false, language: "te", setLanguage: vi.fn(),
    } as unknown as TalkLive;
    for (const variant of ["card", "bar"] as const) {
      const { container } = render(<TalkLiveBody live={live} words={wordsFor(lang, TALK_WORDS)} language="Telugu" onType={() => undefined} variant={variant} voiceHref="/v" />);
      const everything = `${container.textContent} ${[...container.querySelectorAll("[aria-label], [title]")].map((e) => `${e.getAttribute("aria-label")} ${e.getAttribute("title")}`).join(" ")}`;
      expect(everything.match(/\b(?:dst|bv|tv6|pr|cpn)\.[a-z0-9_]+(?:\.[a-z0-9_]+)*/g) ?? [], variant).toEqual([]);
      cleanup();
    }
  });
});
