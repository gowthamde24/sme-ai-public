import { readFileSync } from "node:fs";
import { join } from "node:path";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const live = vi.hoisted(() => ({ state: { calls: [] as unknown[], at: 0, status: "ok" } }));
vi.mock("./live-calls-store", () => ({ useLiveCalls: () => live.state }));
const where = vi.hoisted(() => ({ path: "/app/tenants/11111111-1111-4111-8111-111111111111/leads" }));
vi.mock("next/navigation", () => ({ usePathname: () => where.path, useSearchParams: () => new URLSearchParams(), useRouter: () => ({ refresh: () => undefined }) }));

import type { LiveCall } from "@/lib/live-calls/model";

import { NO_FRAME_DATA } from "../contract";
import { FrameDataSlot } from "../frame-store";
import { ASK_AFTER_MS, LiveBar, LiveIsland, LivePing } from "./LiveCallBar";

const T = "11111111-1111-4111-8111-111111111111";
const call = (n: number, o: Partial<LiveCall> = {}): LiveCall => ({ id: `33333333-3333-4333-8333-33333333333${n}`, who: "Lakshmi", named: true, elapsedS: 4, answered: true, source: "indiamart", canTakeOver: true, ...o });
const set = (calls: LiveCall[]) => (live.state = { calls, at: Date.now(), status: "ok" });
const labels = { "frame.live.bar.one": "Priya is on a call with {who}" };

beforeEach(() => {
  vi.useFakeTimers();
  set([]);
  localStorage.clear();
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("the desktop live bar", () => {
  it("draws nothing while no call is live", () => {
    const { container } = render(<LiveBar tenantId={T} enabled />);
    expect(container).toBeEmptyDOMElement();
  });
  it("one call: who, where from, a clock that counts on and Read along; no Take over (not offered at launch, owner 18 Nov); the words open the call", () => {
    set([call(1)]);
    render(<LiveBar tenantId={T} labels={labels} enabled />);
    const bar = screen.getByRole("status");
    expect(bar).toHaveTextContent("Priya is on a call with Lakshmi · IndiaMART");
    expect(bar).toHaveTextContent("00:04");
    expect(screen.getByRole("link", { name: "Read along" })).toHaveAttribute("href", `/app/tenants/${T}/calls/${call(1).id}`);
    expect(screen.queryByRole("link", { name: "Take over" })).toBeNull();
    act(() => void vi.advanceTimersByTime(3000));
    expect(bar).toHaveTextContent("00:07");
  });
  it("no Take over unless the API supports it for that call: only Read along", () => {
    set([call(1, { canTakeOver: false, source: null })]);
    render(<LiveBar tenantId={T} labels={labels} enabled />);
    expect(screen.queryByRole("link", { name: "Take over" })).toBeNull();
    expect(screen.getByRole("link", { name: "Read along" })).toBeInTheDocument();
    expect(screen.getByRole("status")).not.toHaveTextContent("·");
  });
  it("a caller with no name is shown as the API says it: Caller ending 998", () => {
    set([call(1, { who: "Caller ending 998", named: false, source: null })]);
    render(<LiveBar tenantId={T} labels={labels} enabled />);
    expect(screen.getByRole("status")).toHaveTextContent("Priya is on a call with Caller ending 998");
  });
  it("a call live for more than 10 minutes is not shown, and the bar draws nothing when the poll has failed (no stale call)", () => {
    set([call(1, { elapsedS: 601 })]);
    const { container } = render(<LiveBar tenantId={T} enabled />);
    expect(container).toBeEmptyDOMElement();
    cleanup();
    live.state = { calls: [], at: Date.now(), status: "error" };
    const again = render(<LiveIsland tenantId={T} enabled />);
    expect(again.container).toBeEmptyDOMElement();
    cleanup();
    set([call(1, { elapsedS: 598 })]);
    render(<LiveBar tenantId={T} enabled />);
    expect(screen.getByRole("status")).toBeInTheDocument();
    act(() => void vi.advanceTimersByTime(4000)); // it counts on past 10 minutes: gone
    expect(screen.queryByRole("status")).toBeNull();
  });
  it("two or more calls: '2 calls live', and it opens the Calls list", () => {
    set([call(1), call(2)]);
    render(<LiveBar tenantId={T} enabled />);
    expect(screen.getByRole("status")).toHaveTextContent("2 calls live");
    expect(screen.getByRole("link", { name: "Open calls" })).toHaveAttribute("href", `/app/tenants/${T}/calls`);
    expect(screen.queryByRole("link", { name: "Take over" })).toBeNull();
  });
  it("the sentence is the language's own words, with the source word of that language", () => {
    set([call(1)]);
    render(<LiveBar tenantId={T} labels={{ "frame.live.bar.one": "{who} తో కాల్‌లో ఉంది", "frame.live.src.indiamart": "IndiaMART" }} enabled />);
    expect(screen.getByRole("status")).toHaveTextContent("Lakshmi తో కాల్‌లో ఉంది · IndiaMART");
  });
});

describe("the phone's pill", () => {
  it("On a call · name, the clock and a headphones button; the whole pill opens the call", () => {
    set([call(1)]);
    render(<LiveIsland tenantId={T} enabled />);
    const pill = screen.getByRole("link");
    expect(pill).toHaveTextContent("On a call · Lakshmi");
    expect(pill).toHaveTextContent("00:04");
    expect(pill).toHaveAttribute("href", `/app/tenants/${T}/calls/${call(1).id}`);
    expect(screen.getByRole("img", { name: "Read along" })).toBeInTheDocument(); // a captions icon, not headphones: only the words are shown
  });
  it("two calls: the pill says so and opens the list", () => {
    set([call(1), call(2)]);
    render(<LiveIsland tenantId={T} enabled />);
    expect(screen.getByRole("link")).toHaveAttribute("href", `/app/tenants/${T}/calls`);
    expect(screen.getByRole("status")).toHaveTextContent("2 calls live");
  });
  it("draws nothing while no call is live", () => {
    const { container } = render(<LiveIsland tenantId={T} enabled />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("the notification", () => {
  const shown = vi.fn();
  const NotificationMock = Object.assign(vi.fn(), { permission: "granted" as NotificationPermission, requestPermission: vi.fn(async () => "granted" as NotificationPermission) });
  beforeEach(() => {
    shown.mockReset();
    NotificationMock.permission = "granted";
    NotificationMock.requestPermission.mockClear();
    vi.stubGlobal("Notification", NotificationMock);
    vi.stubGlobal("navigator", { ...navigator, serviceWorker: { getRegistration: async () => ({ showNotification: shown }) } });
  });
  const wait = () => act(async () => void (await vi.advanceTimersByTimeAsync(ASK_AFTER_MS)));
  const flush = () => act(async () => void (await vi.advanceTimersByTimeAsync(5)));

  it("a new call is said once, with the name, the source and two buttons, and no phone number", async () => {
    localStorage.setItem("sme-notify-calls", "on");
    set([]);
    const { rerender } = render(<LivePing tenantId={T} labels={labels} enabled />);
    live.state = { calls: [call(1, { elapsedS: 2 })], at: Date.now(), status: "ok" };
    rerender(<LivePing tenantId={T} labels={labels} enabled />);
    await flush();
    rerender(<LivePing tenantId={T} labels={labels} enabled />);
    await flush();
    expect(shown).toHaveBeenCalledTimes(1);
    const [title, options] = shown.mock.calls[0] as [string, { body: string; actions: { action: string }[]; data: { url: string } }];
    expect(title).toBe("Live call");
    expect(options.body).toBe("Priya is on a call with Lakshmi (IndiaMART)");
    expect(options.actions.map((a) => a.action)).toEqual(["read", "takeover"]);
    expect(options.data.url).toBe(`/app/tenants/${T}/calls/${call(1).id}`);
    expect(options.body).not.toMatch(/\d{5,}/);
  });
  it("a caller with no name is 'a new caller' in the notification: never the number or the ending", async () => {
    localStorage.setItem("sme-notify-calls", "on");
    set([call(1, { who: "Caller ending 998", named: false, elapsedS: 1 })]);
    render(<LivePing tenantId={T} enabled />);
    await flush();
    expect(shown).toHaveBeenCalledTimes(1);
    expect((shown.mock.calls[0][1] as { body: string }).body).toBe("{assistant} is on a call with a new caller (IndiaMART)".replace("{assistant}", "your assistant"));
  });
  it("Sales is offered only Read along", async () => {
    localStorage.setItem("sme-notify-calls", "on");
    set([call(1, { canTakeOver: false, elapsedS: 1 })]);
    render(<LivePing tenantId={T} enabled />);
    await flush();
    expect((shown.mock.calls[0][1] as { actions: { action: string }[] }).actions.map((a) => a.action)).toEqual(["read"]);
  });
  it("a call already running when the page opened is not announced, and neither is anything while the switch is off", async () => {
    localStorage.setItem("sme-notify-calls", "on");
    set([call(1, { elapsedS: 300 })]);
    render(<LivePing tenantId={T} enabled />);
    await flush();
    expect(shown).not.toHaveBeenCalled();
    cleanup();
    localStorage.setItem("sme-notify-calls", "off");
    set([call(2, { elapsedS: 1 })]);
    render(<LivePing tenantId={T} enabled />);
    await flush();
    expect(shown).not.toHaveBeenCalled();
  });
  it("another tab that already said it keeps this one quiet", async () => {
    localStorage.setItem("sme-notify-calls", "on");
    localStorage.setItem("sme-notify-calls-seen", JSON.stringify([call(1).id]));
    set([call(1, { elapsedS: 1 })]);
    render(<LivePing tenantId={T} enabled />);
    await flush();
    expect(shown).not.toHaveBeenCalled();
  });
  it("the first question is a friendly card, shown only while a call is live and the browser has not been asked; Yes asks the browser, Not now turns it off", async () => {
    NotificationMock.permission = "default";
    NotificationMock.requestPermission.mockImplementation(async () => {
      NotificationMock.permission = "granted";
      return "granted";
    });
    set([call(1)]);
    render(<LivePing tenantId={T} enabled />);
    await flush();
    expect(screen.queryByRole("dialog")).toBeNull(); // it comes a moment later, in the corner: never over the page's title
    await wait();
    expect(screen.getByRole("dialog").className).toMatch(/right-4/);
    expect(screen.getByRole("dialog").className).not.toMatch(/(^| )top-/);
    expect(screen.getByRole("dialog")).toHaveTextContent("Get a notification when a call starts?");
    expect(screen.getByRole("dialog")).toHaveTextContent("Never a phone number");
    expect(NotificationMock.requestPermission).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Yes, tell me" }));
    await flush();
    expect(NotificationMock.requestPermission).toHaveBeenCalledTimes(1);
    expect(localStorage.getItem("sme-notify-calls")).toBe("on");
    expect(screen.queryByRole("dialog")).toBeNull();
  });
  it("Not now remembers the answer", async () => {
    NotificationMock.permission = "default";
    set([call(1)]);
    render(<LivePing tenantId={T} enabled />);
    await flush();
    await wait();
    fireEvent.click(screen.getByRole("button", { name: "Not now" }));
    await flush();
    expect(localStorage.getItem("sme-notify-calls")).toBe("off");
    expect(screen.queryByRole("dialog")).toBeNull();
  });
  it("no question without a live call, and none where the browser cannot or will not", async () => {
    NotificationMock.permission = "default";
    set([]);
    const { rerender } = render(<LivePing tenantId={T} enabled />);
    await flush();
    expect(screen.queryByRole("dialog")).toBeNull();
    NotificationMock.permission = "denied";
    set([call(1)]);
    rerender(<LivePing tenantId={T} enabled />);
    await flush();
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});


describe("a call that is still ringing (11 Nov 2026)", () => {
  const withLabels = { "frame.live.bar.one": "Priya is on a call with {who}", "frame.live.calling": "Calling {name}", "frame.live.island": "On a call · {who}" };
  it("the bar says Calling, shows no clock and no Read along; at the answer it becomes the usual line with the clock", () => {
    set([call(1, { who: "Test call", named: false, answered: false, elapsedS: 0, source: null, canTakeOver: false })]);
    const { rerender } = render(<LiveBar tenantId={T} labels={withLabels} enabled />);
    const bar = screen.getByRole("status");
    expect(bar).toHaveTextContent("Calling Test call");
    expect(bar).not.toHaveTextContent("on a call");
    expect(bar).not.toHaveTextContent(/\d\d:\d\d/);
    act(() => void vi.advanceTimersByTime(5000));
    expect(bar).not.toHaveTextContent(/\d\d:\d\d/);
    expect(screen.queryByRole("link", { name: "Read along" })).toBeNull();
    set([call(1, { who: "Test call", named: false, answered: true, elapsedS: 1, source: null, canTakeOver: false })]);
    rerender(<LiveBar tenantId={T} labels={withLabels} enabled />);
    expect(screen.getByRole("status")).toHaveTextContent("Priya is on a call with Test call");
    expect(screen.getByRole("status")).toHaveTextContent("00:01");
  });
  it("the phone pill says Calling and has no clock until the call is answered", () => {
    set([call(1, { who: "Test call", named: false, answered: false, elapsedS: 0, source: null })]);
    render(<LiveIsland tenantId={T} labels={withLabels} enabled />);
    const pill = screen.getByRole("status");
    expect(pill).toHaveTextContent("Calling Test call");
    expect(pill).not.toHaveTextContent(/\d\d:\d\d/);
  });
});

describe("the design system v6: no assistant name, and no bar on Today", () => {
  const ds = <FrameDataSlot data={{ ...NO_FRAME_DATA, ds: true }} />;
  beforeEach(() => {
    where.path = `/app/tenants/${T}/leads`;
  });
  it("says 'Your assistant is on a call with {who}' (never a name, never the placeholder), in the bar, the pill and the notification", () => {
    set([call(1)]);
    const { unmount } = render(<>{ds}<LiveBar tenantId={T} labels={{ "frame.live.bar.one.v6": "Your assistant is on a call with {who}", "frame.live.bar.one": "Priya is on a call with {who}" }} enabled /></>);
    expect(screen.getByRole("status")).toHaveTextContent("Your assistant is on a call with Lakshmi");
    expect(screen.getByRole("status")).not.toHaveTextContent("Priya");
    unmount();
    set([call(1, { named: false, who: "Caller ending 998" })]);
    render(<>{ds}<LiveBar tenantId={T} enabled /></>);
    expect(screen.getByRole("status")).toHaveTextContent("Your assistant is on a call with Caller ending 998");
  });
  it("the English fallback never has the {assistant} placeholder or a name", () => {
    set([call(1)]);
    render(<>{ds}<LiveBar tenantId={T} enabled /></>);
    expect(screen.getByRole("status").textContent).not.toMatch(/\{assistant\}/);
    expect(screen.getByRole("status")).toHaveTextContent("Your assistant is on a call with Lakshmi");
  });
  it("is not drawn on Today, on a desktop or on a phone: the band's first line says it", () => {
    where.path = `/app/tenants/${T}`;
    set([call(1)]);
    const { container } = render(<>{ds}<LiveBar tenantId={T} enabled /><LiveIsland tenantId={T} enabled /></>);
    expect(container.querySelector("[data-live-bar]")).toBeNull();
    expect(container.querySelector("[data-live-island]")).toBeNull();
  });
  it("without the design system nothing changes: the bar is on Today too, with its old words", () => {
    where.path = `/app/tenants/${T}`;
    set([call(1)]);
    render(<LiveBar tenantId={T} labels={labels} enabled />);
    expect(screen.getByRole("status")).toHaveTextContent("Priya is on a call with Lakshmi");
  });
});

describe("the live bar in a narrow top bar (1000 px and below, 28 Dec 2026)", () => {
  it("carries the hooks the narrow-bar rules in design/live.css need, and no per-page class text for them", () => {
    set([call(1)]);
    render(<LiveBar tenantId={T} labels={labels} enabled />);
    const bar = screen.getByRole("status");
    expect(bar.querySelector("a")?.getAttribute("href")).toContain("/calls"); // the first link of the bar is its words: design/live.css stretches it over the pill
    expect(bar.querySelector('[data-part="read"]')).not.toBeNull();
    expect(bar.className).not.toContain("max-[1100px]");
    expect(bar.className).not.toContain("min-w-0"); // its !important would beat the minimum width in design/live.css
  });
  it("design/live.css: minimum width and clipping, whole pill is the link and the button goes below 1280 px, the words give way below 1100 px, the search field shrinks first", () => {
    const css = readFileSync(join(process.cwd(), "design/live.css"), "utf8");
    expect(css).toMatch(/\[data-live-bar\] \{[^}]*min-width: 8\.5rem;[^}]*overflow: hidden;/);
    expect(css).toMatch(/max-width: 1279\.98px\)[\s\S]*?@layer theme \{\s*\[data-live-bar\] \[data-part="read"\] \{\s*display: none !important;/); // in the theme layer: the utilities' !important is in a later layer and would win
    expect(css).toMatch(/a:first-of-type::after \{[^}]*inset: 0;/);
    expect(css).toMatch(/max-width: 1100px\)[\s\S]*?a:first-of-type \{\s*max-width: 0;/);
    expect(css).toMatch(/\[data-top="search"\] \{[^}]*flex-shrink: 8;/);
  });
  it("design/live.css: between 768 and 1100 px the language control is only its globe, so the avatar keeps its place", () => {
    const css = readFileSync(join(process.cwd(), "design/live.css"), "utf8");
    expect(css).toMatch(/@media \(min-width: 768px\) and \(max-width: 1100px\) \{[^@]*header\[data-scrolled\] select \{\s*width: 2\.75rem;\s*\}/);
    expect(css).toMatch(/header\[data-scrolled\] \[data-top="search"\] kbd \{\s*display: none;/);
  });
});

describe("the 768 px rules find the controls they are written for, and only those", () => {
  it("the selector matches the language select of the app's top bar, and NOT a select in another header (login, public site, legal pages)", async () => {
    const { readFileSync } = await import("node:fs");
    const { join } = await import("node:path");
    const { LangSelect } = await import("@/components/v2/controls/LangSelect");
    const css = readFileSync(join(process.cwd(), "design/live.css"), "utf8");
    const block = css.slice(css.indexOf("@media (min-width: 768px) and (max-width: 1100px)"), css.indexOf("\n}\n", css.indexOf("@media (min-width: 768px) and (max-width: 1100px)")));
    const selectors = [...block.matchAll(/\n {2,4}([^\n{/@]+?) \{/g)].map((m) => m[1]);
    expect(selectors).toEqual(["header[data-scrolled] select", 'header[data-scrolled]:has([data-live-bar]) [data-top="docs"]', 'header[data-scrolled] [data-top="search"] kbd']); // the docs icon rule (inside @layer theme) only matches while a live bar is drawn
    const app = render(<header data-scrolled="false"><LangSelect lang="en" label="Language" className="x" /><button data-top="search"><kbd>K</kbd></button></header>);
    expect(app.container.querySelector("select")?.matches(selectors[0])).toBe(true);
    expect(app.container.querySelector("kbd")?.matches(selectors[2])).toBe(true);
    cleanup();
    const other = render(<header><LangSelect lang="en" label="Language" className="x" /></header>); // the login, public and legal headers carry no data-scrolled
    expect(other.container.querySelector("select")?.matches(selectors[0])).toBe(false);
  });
});

describe("the phone pill: a link that stays a link, and the number of calls (planner, 29 Dec 2026)", () => {
  it("the status role stands on the row, the pill itself is a link a screen reader announces as a link", () => {
    set([call(1)]);
    const { container } = render(<LiveIsland tenantId={T} labels={labels} enabled />);
    const row = container.querySelector("[data-live-island-row]") as HTMLElement;
    expect(row).toHaveAttribute("role", "status");
    expect(row).toHaveAttribute("aria-live", "polite");
    const pill = container.querySelector("[data-live-island]") as HTMLElement;
    expect(pill.tagName).toBe("A");
    expect(pill).not.toHaveAttribute("role");
    expect(screen.getByRole("link")).toBe(pill);
  });
  it("with two calls the pill carries the number (shown when its words are hidden, hidden from a screen reader: the words say it); with one call there is none", () => {
    set([call(1), call(2)]);
    const two = render(<LiveIsland tenantId={T} labels={labels} enabled />);
    const n = two.container.querySelector("[data-island-count]") as HTMLElement;
    expect(n).toHaveTextContent("2");
    expect(n).toHaveAttribute("aria-hidden", "true");
    expect(two.container.querySelector("[data-island-words]")).toHaveTextContent("2 calls live");
    cleanup();
    set([call(1)]);
    const one = render(<LiveIsland tenantId={T} labels={labels} enabled />);
    expect(one.container.querySelector("[data-island-count]")).toBeNull();
  });
  it("design/live.css: the count is hidden unless the words are hidden", async () => {
    const { readFileSync } = await import("node:fs");
    const { join } = await import("node:path");
    const css = readFileSync(join(process.cwd(), "design/live.css"), "utf8");
    expect(css).toMatch(/\[data-live-island\] \[data-island-phone\],\s*\[data-live-island\] \[data-island-count\] \{\s*display: none;/);
    expect(css.slice(css.indexOf("@container (max-width: 12.5rem)"))).toMatch(/\[data-island-count\] \{\s*display: block;/);
  });
});

describe("the top bar at 768 to 1100 px during a call (planner, 29 Dec 2026)", () => {
  it("with several calls the bar carries their number (hidden from a screen reader: the words say it; shown only below 1100 px); with one call there is none", () => {
    set([call(1), call(2)]);
    const two = render(<LiveBar tenantId={T} enabled />);
    const n = two.container.querySelector("[data-bar-count]") as HTMLElement;
    expect(n).toHaveTextContent("2");
    expect(n).toHaveAttribute("aria-hidden", "true");
    expect(screen.getByRole("link", { name: "Open calls" })).toHaveAttribute("data-part", "open");
    cleanup();
    set([call(1)]);
    const one = render(<LiveBar tenantId={T} enabled />);
    expect(one.container.querySelector("[data-bar-count]")).toBeNull();
  });
  it("design/live.css: below 1100 px the Open calls button goes (the whole pill is the link), the count shows, and the documentation icon steps aside only while a call is live", async () => {
    const { readFileSync } = await import("node:fs");
    const { join } = await import("node:path");
    const css = readFileSync(join(process.cwd(), "design/live.css"), "utf8");
    expect(css).toMatch(/\[data-bar-count\] \{\s*display: none;/);
    const small = css.slice(css.indexOf("@media (max-width: 1100px)"));
    expect(small).toMatch(/\[data-live-bar\] \[data-part="open"\] \{\s*display: none !important;/);
    expect(small).toMatch(/\[data-live-bar\] \[data-bar-count\] \{\s*display: inline;/);
    expect(css).toMatch(/header\[data-scrolled\]:has\(\[data-live-bar\]\) \[data-top="docs"\] \{\s*display: none !important;/);
  });
});

