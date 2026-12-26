import fs from "node:fs";
import path from "node:path";

import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import app from "@/i18n/strings/app.json";
import { KNOWS_KEYS, parseKnows, type Knows, type KnowsKey } from "@/lib/api/assistant-knows";

import { KNOWS_WORDS, KnowsCard, KnowsList, knowsHref } from "./KnowsList";

const BASE = "/app/tenants/t1";
const LANGS = ["en", "te", "hi", "kn"] as const;
const DATA: Record<KnowsKey, unknown> = {
  name_town: { name: "Sri Silks", town: "Dharmavaram" },
  address_map: { address_set: true, map_set: true },
  hours: { days: [1, 2, 3, 4, 5, 6], from: "09:00", to: "19:00" },
  sells: { count: 18 },
  prices: { from_rupees: 500, up_to_rupees: 100000 },
  never_promise: { count: 3 },
  call_back: { name: "Lakshmi" },
};
const knows = (missing: readonly KnowsKey[] = [], data: Partial<Record<KnowsKey, unknown>> = DATA, notes_fit = true): Knows => {
  const k = parseKnows({ available: true, reason: null, notes_fit, items: KNOWS_KEYS.map((key) => ({ key, known: !missing.includes(key), summary: missing.includes(key) ? null : `server ${key}`, data: missing.includes(key) ? null : (data[key] ?? null) })) });
  if (!k) throw new Error("fixture");
  return k;
};
const props = (k: Knows | null, lang: (typeof LANGS)[number] = "en") => ({ knows: k, lang, base: BASE, words: wordsFor(lang, KNOWS_WORDS) });
const row = (key: KnowsKey) => document.querySelector(`[data-item="${key}"]`) as HTMLElement;

describe("the card on Today", () => {
  it("is not drawn when it cannot be told, or when there is no answer", () => {
    for (const k of [{ available: false } as const, null]) expect(render(<KnowsCard {...props(k)} />).container).toBeEmptyDOMElement();
  });
  it("nothing missing (who calls back never counts): the card is gone (planner, 25 Dec 2026: it stayed for ever); the full list is on My assistant", () => {
    for (const k of [knows(), knows(["call_back"], { ...DATA, call_back: null }), knows(["call_back"])]) {
      const { container, unmount } = render(<KnowsCard {...props(k)} />);
      expect(container).toBeEmptyDOMElement();
      unmount();
    }
  });
  it("something missing: one heading and only the missing lines with their Add links; no ticked lines, no 'Change'", () => {
    render(<KnowsCard {...props(knows(["hours", "prices"]))} />);
    expect(screen.getAllByRole("heading").map((h) => h.textContent)).toEqual(["Still missing for your phone assistant"]);
    expect(screen.getAllByRole("link").map((a) => [a.getAttribute("aria-label"), a.getAttribute("href")])).toEqual([["Add: Open days and hours", `${BASE}/visits?view=hours`], ["Add: Prices", `${BASE}/what-you-sell`]]);
    for (const a of screen.getAllByRole("link")) expect(a.className).toMatch(/min-h-1[12]/);
    expect(document.querySelector('[data-part="knows-known"]')).toBeNull();
  });
  it("'Change' under who calls back sits on its own line in the full list (block-level, never inline after the words) (walkthrough, 23 Dec)", () => {
    render(<KnowsList {...props(knows(["hours", "prices"]))} />);
    const change = document.querySelector('[data-part="knows-change"]') as HTMLElement;
    expect(change.className.split(" ")).toContain("flex");
    expect(change.className.split(" ")).not.toContain("inline-flex");
    expect(change.className.split(" ")).not.toContain("block");
    expect(screen.getByText("Still missing").parentElement?.querySelector('[data-item="call_back"]')).toBeNull();
  });
  it("notes too long for a call do not keep the card when nothing is missing; beside a missing item, and on My assistant, one line opens the notes (26 Dec 2026)", () => {
    const line = "On calls, the rules in your notes always go first. The rest goes along as far as there is room.";
    const href = `${BASE}/ai-team/training?section=knowledge#about`;
    const gone = render(<KnowsCard {...props(knows([], DATA, false))} />);
    expect(gone.container).toBeEmptyDOMElement();
    gone.unmount();
    const card = render(<KnowsCard {...props(knows(["hours"], DATA, false))} />);
    expect(screen.getByRole("link", { name: line })).toHaveAttribute("href", href);
    card.unmount();
    render(<KnowsList {...props(knows([], DATA, false))} />);
    expect(screen.getByRole("link", { name: line })).toHaveAttribute("href", href);
  });
});

describe("the list (the setup's last screen)", () => {
  it("says plainly that it cannot check now; draws nothing without an answer", () => {
    render(<KnowsList {...props({ available: false })} />);
    expect(screen.getByText(/We can't check now/)).toBeInTheDocument();
    expect(render(<KnowsList {...props(null)} />).container).toBeEmptyDOMElement();
  });
  it("the map link is never said to be there unless the API says so", () => {
    const { unmount } = render(<KnowsList {...props(knows([], { address_map: { address_set: true, map_set: false } }))} />);
    expect(row("address_map")).not.toHaveTextContent("Address and map link");
    expect(within(row("address_map")).getByRole("link", { name: "Add your Google Maps link" })).toHaveAttribute("href", `${BASE}/settings/all`);
    unmount();
    const odd = render(<KnowsList {...props(knows([], {}))} />);
    expect(row("address_map").textContent).toMatch(/^Address(: server address_map)?$/);
    expect(within(row("address_map")).queryByRole("link")).toBeNull();
    odd.unmount();
    render(<KnowsList {...props(knows())} />);
    expect(row("address_map")).toHaveTextContent("Address and map link");
  });
  it("hours: both forms read the same, and days with other hours stand apart", () => {
    const h = { open: "09:00", close: "19:00" };
    const week = { mon: h, tue: h, wed: h, thu: h, fri: h, sat: h, sun: null };
    for (const hours of [DATA.hours, week]) {
      const { unmount } = render(<KnowsList {...props(knows([], { hours }))} />);
      expect(row("hours")).toHaveTextContent("Mon–Sat 9 am–7 pm · Sun Closed");
      unmount();
    }
    render(<KnowsList {...props(knows([], { hours: { ...week, wed: { open: "10:00", close: "14:00" } } }))} />);
    expect(row("hours")).toHaveTextContent("Mon–Tue 9 am–7 pm · Wed 10 am–2 pm · Thu–Sat 9 am–7 pm · Sun Closed");
  });
  it.each(LANGS)("%s: every fact in its own language, rupees with Indian commas; without data only English shows the server's sentence", (lang) => {
    const w = wordsFor(lang, KNOWS_WORDS);
    const { unmount } = render(<KnowsList {...props(knows(), lang)} />);
    // no count beside what you sell and the prices (two reads counted differently; planner, 25 Dec 2026)
    expect(row("prices").textContent).not.toMatch(/\d/);
    expect(row("sells").textContent).not.toContain(w["knows.fact.sells.many"].replace("{n}", "18"));
    expect(row("hours")).toHaveTextContent("9 am");
    expect(document.body.textContent).not.toMatch(/server |knows\.|sv6\.|\{/);
    unmount();
    render(<KnowsList {...props(knows([], {}), lang)} />);
    for (const key of KNOWS_KEYS.filter((k) => k !== "call_back")) expect(row(key).textContent).toBe(`${w[key === "address_map" ? "knows.item.address" : `knows.item.${key}`]}${lang === "en" && key !== "sells" && key !== "prices" ? `: server ${key}` : ""}`);
    expect(row("call_back").textContent).toBe(`${w["knows.call_back.choose"]}${w["knows.change"]}`);
  });
});

describe("the links and the words", () => {
  it("every missing thing opens a page that exists", () => {
    for (const key of KNOWS_KEYS)
      for (const hasCatalogue of [true, false]) {
        const route = knowsHref(key, BASE, hasCatalogue).slice(BASE.length).split("?")[0];
        expect(fs.existsSync(path.join(process.cwd(), "app/app/tenants/[tenantId]", route, "page.tsx")), `${key}: ${route}`).toBe(true);
      }
  });
  it("four languages, each in its own script with the same placeholders, marked for a native reader; Kannada has no Latin letters", () => {
    const script = { te: /[ఀ-౿]/, hi: /[ऀ-ॿ]/, kn: /[ಀ-೿]/ } as const;
    const holes = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort();
    const entries = Object.entries(app as unknown as Record<string, Record<"en" | "te" | "hi" | "kn", string> & { status: Record<string, string> }>).filter(([k]) => k.startsWith("knows."));
    expect(entries).toHaveLength(35); // + knows.title.missing, knows.title.full, knows.notes.line (planner, 25 Dec 2026)
    for (const [k, e] of entries)
      for (const l of ["te", "hi", "kn"] as const) {
        expect(e[l], `${l}:${k}`).toMatch(script[l]);
        expect(holes(e[l]), `${l}:${k}`).toEqual(holes(e.en));
        expect(["draft", "reviewed"], `${l}:${k}`).toContain(e.status[l]);
        if (l === "kn") expect(e.kn.replace(/\{\w+\}/g, ""), k).not.toMatch(/[A-Za-z]/);
      }
  });
});

describe("an Admin sees what only the Owner can change, without a button", () => {
  it("address and never-promise say 'Ask the owner' for an Admin; who calls back has no 'Change'; the other missing items keep their button", () => {
    const all = ["name_town", "address_map", "hours", "never_promise", "call_back"] as const;
    render(<KnowsList {...props(knows([...all]))} owner={false} />);
    expect(within(row("call_back")).queryByRole("link")).toBeNull();
    expect(row("call_back")).toHaveTextContent("If a customer asks for a person: choose who calls back");
    expect(row("call_back")).not.toHaveTextContent("Ask the owner");
    for (const key of ["address_map", "never_promise"] as const) {
      const li = document.querySelector(`[data-item="${key}"]`) as HTMLElement;
      expect(within(li).queryByRole("link")).toBeNull();
      expect(li).toHaveTextContent("Ask the owner");
    }
    for (const key of ["name_town", "hours"] as const) expect(within(document.querySelector(`[data-item="${key}"]`) as HTMLElement).getByRole("link")).toBeInTheDocument();
  });
  it("the Owner (the default) gets a button on every missing item", () => {
    render(<KnowsList {...props(knows(["address_map", "call_back"]))} />);
    expect(screen.getAllByRole("link").length).toBeGreaterThanOrEqual(2);
    expect(screen.queryByText("Ask the owner")).toBeNull();
  });
  it("an Admin sees who calls back with no 'Change', whatever was chosen", () => {
    render(<KnowsList {...props(knows([], { ...DATA, call_back: { name: "owner", choice: "owner", saved: true } }))} owner={false} />);
    expect(row("call_back")).toHaveTextContent("If a customer asks for a person: the owner calls back");
    expect(within(row("call_back")).queryByRole("link")).toBeNull();
  });
});

describe("who calls back (23 Dec 2026): a wording choice, never 'Still missing'", () => {
  const TEAM = "If a customer asks for a person: your team calls back";
  const said = (call_back: unknown, missing: readonly KnowsKey[] = []) => {
    const { unmount } = render(<KnowsList {...props(knows(missing, { ...DATA, call_back }))} />);
    const text = row("call_back").textContent;
    const inMissing = document.querySelector('[data-part="knows-missing"] [data-item="call_back"]') !== null;
    const change = within(row("call_back")).getByRole("link", { name: "Change: Who calls back" }).getAttribute("href");
    unmount();
    return { text, inMissing, change };
  };
  it("C1's answer: the choice decides the words; the name only with the choice 'name'", () => {
    expect(said({ name: "team", choice: "team", saved: true }).text).toBe(`${TEAM}Change`);
    expect(said({ name: "owner", choice: "owner", saved: true }).text).toBe("If a customer asks for a person: the owner calls backChange");
    expect(said({ name: "Lakshmi", choice: "name", saved: true }).text).toBe("If a customer asks for a person: Lakshmi calls backChange");
    // a typed name that happens to read "owner" is still the typed name
    expect(said({ name: "owner", choice: "name", saved: true }).text).toBe("If a customer asks for a person: owner calls backChange");
  });
  it("the raw word 'team' or 'owner' in name (planner, #1709: a shop that never chose) is worded from the choice, or with no choice from the word: never printed as a name", () => {
    expect(said({ name: "team", choice: "team", saved: false }).text).toBe(`${TEAM}Change`);
    expect(said({ name: "team" }).text).toBe(`${TEAM}Change`);
    expect(said({ name: " Team " }).text).toBe(`${TEAM}Change`);
    expect(said({ name: "OWNER" }).text).toBe("If a customer asks for a person: the owner calls backChange");
    expect(said({ name: "team", choice: "staff" }).text).toBe(`${TEAM}Change`); // a choice this screen does not know
    for (const d of [{ name: "team", choice: "team" }, { name: "team" }]) expect(said(d).text).not.toMatch(/: team calls back/);
  });
  it("saved false (the business type's default) is worded from the choice too", () => {
    expect(said({ name: "team", choice: "team", saved: false }).text).toBe(`${TEAM}Change`);
    expect(said({ name: "owner", choice: "owner", saved: false }).text).toBe("If a customer asks for a person: the owner calls backChange");
  });
  it("today's live API: no data at all = 'choose who calls back' (never 'your team' as a guess), a name alone keeps its words; never in 'Still missing'", () => {
    const CHOOSE = "If a customer asks for a person: choose who calls backChange";
    expect(said(null, ["call_back"])).toEqual({ text: CHOOSE, inMissing: false, change: `${BASE}/ai-team/training?section=voice` });
    expect(said(null).text).toBe(CHOOSE);
    expect(said({ name: " " }).text).toBe(CHOOSE);
    expect(said({ name: "owner" }).text).toBe("If a customer asks for a person: the owner calls backChange");
    expect(said({ name: "Lakshmi" }).text).toBe("If a customer asks for a person: Lakshmi calls backChange");
  });
  it.each(LANGS)("%s: the four wordings in the language, the name as typed", (lang) => {
    const w = wordsFor(lang, KNOWS_WORDS);
    for (const [data, key] of [[{ choice: "team", name: "team", saved: false }, "knows.call_back.team"], [{ choice: "owner", name: "owner", saved: true }, "knows.call_back.owner"], [{ choice: "name", name: "రవి", saved: true }, "knows.call_back.name"], [null, "knows.call_back.choose"]] as const) {
      const { unmount } = render(<KnowsList {...props(knows([], { ...DATA, call_back: data }), lang)} />);
      expect(row("call_back").textContent).toBe(`${w[key].replace("{name}", "రవి")}${w["knows.change"]}`);
      unmount();
    }
  });
});

describe("My assistant's Overview: the whole list (planner, 25 Dec 2026)", () => {
  it("one heading; missing things first; every known line with Change; the notes as one line with Change; no count beside what you sell and the prices", async () => {
    const { KnowsOverview } = await import("./KnowsList");
    render(<KnowsOverview {...props(knows(["hours"]))} />);
    expect(row("hours")).toHaveTextContent("Not told yet"); // (under "What your assistant knows" a missing line says so itself)
    expect(screen.getAllByRole("heading").map((h) => h.textContent)).toEqual(["What your assistant knows"]);
    const items = [...document.querySelectorAll("[data-item]")].map((e) => e.getAttribute("data-item"));
    expect(items[0]).toBe("hours");
    expect(within(row("name_town")).getByRole("link", { name: "Change: Business name and town" })).toBeInTheDocument();
    expect(row("sells").textContent).not.toMatch(/\d/);
    expect(row("prices").textContent).not.toMatch(/\d/);
    const notes = document.querySelector('[data-part="knows-notes-line"]') as HTMLElement;
    expect(notes).toHaveTextContent("Your notes");
    expect(within(notes).getByRole("link")).toHaveAttribute("href", `${BASE}/ai-team/training?section=knowledge#about`);
  });
});
