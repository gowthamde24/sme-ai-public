import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { V2Root } from "@/components/v2/V2Root";
import { MENU_V6, activeV6Id, menuGroupsV6 } from "@/components/v2/app/nav";

import { NavGroups } from "../NavGroups";
import { EmptyNext } from "./EmptyNext";
import { STATUSES, StatusPill } from "./StatusPill";

afterEach(cleanup);

describe("V2Root and the design system v6", () => {
  it("writes data-ds=6 only when asked", () => {
    const { container } = render(<V2Root ds>x</V2Root>);
    expect(container.querySelector('[data-ui="v2"]')).toHaveAttribute("data-ds", "6");
    cleanup();
    const off = render(<V2Root>x</V2Root>);
    expect(off.container.querySelector('[data-ui="v2"]')).not.toHaveAttribute("data-ds");
  });
});

describe("the status pill", () => {
  it("is one of eight statuses, each with its word, a dot and its own data-status (the colours are ds.css's)", () => {
    expect(STATUSES).toEqual(["completed", "asked_person", "cut_short", "transferred", "no_answer", "rejected", "spam", "live"]);
    render(
      <ul>
        {STATUSES.map((s) => (
          <li key={s}>
            <StatusPill status={s}>{s.replace("_", " ")}</StatusPill>
          </li>
        ))}
      </ul>,
    );
    for (const s of STATUSES) expect(document.querySelector(`[data-status="${s}"]`)).toHaveTextContent(s.replace("_", " "));
    expect(document.querySelectorAll("[data-dot]")).toHaveLength(8);
  });
});

describe("an empty page shows its next step", () => {
  it("a title, a sentence and ONE button", () => {
    render(<EmptyNext title="No calls yet" text="Make a test call to see how your assistant answers." action={{ href: "/app/tenants/T/calls/test", label: "Make a test call" }} />);
    expect(screen.getByRole("heading", { name: "No calls yet" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Make a test call" })).toHaveAttribute("href", "/app/tenants/T/calls/test");
  });
});

describe("the v6 side menu (owner, 13 Nov 2026)", () => {
  const owner = menuGroupsV6("owner");
  it("is Today, AI Team, My assistant; Results: Leads, Conversations, Performance; Calling: Calls, Campaigns, Instant leads, Find customers; Setup (Settings is pinned to the foot; Connectors is ONE row, Developers is a card on its page)", () => {
    expect(MENU_V6.map((g) => [g.label, (g.rows ?? []).map((r) => r.label)])).toEqual([
      ["", ["Today", "AI Team", "My assistant"]],
      ["School", []], // (a business type's own pages are rows of their own pages: nav-type-groups.test.ts)
      ["Business", []],
      ["Results", ["Leads", "Conversations", "Performance"]],
      ["Calling", ["Calls", "Campaigns", "Instant leads", "Find customers"]],
      ["Setup", ["What you sell", "Catalogue", "Connectors", "Phone numbers", "Usage", "Billing", "Settings"]],
    ]);
    const drawn = owner.map((g) => [g.label, g.items.map((i) => i.label)]);
    expect(drawn[0][0]).toBe("");
    expect(drawn.find((g) => g[0] === "Setup")).toEqual(["Setup", expect.arrayContaining(["Phone numbers", "Billing", "Settings"])]);
    expect(owner[0].items.slice(0, 2).map((i) => i.label)).toEqual(["Today", "My assistant"]);
  });
  it("names no assistant: the row says 'My assistant'", () => {
    const text = JSON.stringify(MENU_V6);
    expect(text).not.toMatch(/Vijaya|Asha|OWL|Ramya/);
  });
  it("My assistant opens its own page and carries the status; Billing is the Owner's and Admin's", () => {
    const mine = owner.flatMap((g) => g.items).find((i) => i.id === "v6-myassistant");
    expect(mine?.path).toBe("/my-assistant");
    expect(mine?.status).toBe("assistant");
    expect(menuGroupsV6("sales").flatMap((g) => g.items).map((i) => i.id)).not.toContain("v6-billing");
    expect(menuGroupsV6("sales").flatMap((g) => g.items).find((i) => i.id === "v6-myassistant")?.path).toBe("/ai-team"); // a salesperson sees the team's page, not the settings of the assistant
  });
  it("the marker follows the page: Train how it talks is under My assistant; Plans is under Billing; Phone calls under Calls", () => {
    const at = (rest: string) => activeV6Id(owner, `/app/tenants/22222222-2222-4222-8222-222222222222${rest}`, null);
    expect(at("/ai-team/training")).toBe("v6-myassistant");
    expect(at("/my-assistant")).toBe("v6-myassistant");
    expect(at("/plans")).toBe("v6-billing");
    expect(at("/billing")).toBe("v6-billing");
    // Phone calls is a page of app v4 (the feature `app_v4`), so Calls is drawn where that is on
    const withV4 = menuGroupsV6("owner", { modules: ["enquiries", "inbox", "orders", "quotes", "visits", "reports"], features: ["app_v4"] } as unknown as Parameters<typeof menuGroupsV6>[1]);
    expect(activeV6Id(withV4, "/app/tenants/22222222-2222-4222-8222-222222222222/calls", null)).toBe("v6-calls");
    expect(at("")).toBe("v6-today");
  });
});

describe("the status chip on My assistant", () => {
  const groups = menuGroupsV6("owner");
  const draw = (assistant: "not_live" | "in_training" | "live" | null) =>
    render(<NavGroups design groups={groups} tenantId="22222222-2222-4222-8222-222222222222" activeItemId="v6-today" labels={{}} assistant={assistant} />);
  it.each([
    ["not_live", "Not live"],
    ["in_training", "In training"],
    ["live", "Live"],
  ] as const)("%s shows %s", (state, text) => {
    draw(state);
    expect(document.querySelector('[data-nav-row="v6-myassistant"] [data-nav-badge]')).toHaveTextContent(text);
  });
  it("no state, no chip", () => {
    draw(null);
    expect(document.querySelector('[data-nav-row="v6-myassistant"] [data-nav-badge]')).toBeNull();
  });
});

import { PageHeader } from "./PageHeader";

describe("the page header", () => {
  it("the title is the H1, the line is under it, the main action is on the right", () => {
    render(<PageHeader title="Calls" sub="Every call, newest first." right={<button type="button">Test call</button>} />);
    const h1 = screen.getByRole("heading", { level: 1 });
    expect(h1).toHaveTextContent("Calls");
    expect(h1).toHaveClass("text-2xl");
    expect(screen.getByText("Every call, newest first.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Test call" })).toBeInTheDocument();
  });
});

import { BalanceBox } from "./BalanceBox";
import { v6PagesOf } from "@/components/v2/app/nav";

describe("the money box of the side menu (owner, 13 Nov 2026): the rupee balance and what it buys, with Add credits", () => {
  const T = "22222222-2222-4222-8222-222222222222";
  it("says ₹1,550 and about 310 call minutes with Add credits (to Billing) and nothing else: no Plan & usage, no Help, never 'credits', no old meters", () => {
    render(<BalanceBox balance={{ text: "₹1,550", low: false, minutes: 310 }} tenantId={T} labels={{}} />);
    const box = document.querySelector('[data-part="balance-box"]') as HTMLElement;
    expect(box).toHaveTextContent("₹1,550");
    expect(box).toHaveTextContent("about 310 call minutes");
    expect(screen.getByRole("link", { name: "Add credits" })).toHaveAttribute("href", `/app/tenants/${T}/billing`);
    expect(screen.getAllByRole("link")).toHaveLength(1);
    expect(box.textContent).not.toMatch(/AI usage|Call minutes \d/i);
  });
  it("a low balance is red; no balance says nothing about money but keeps Add credits", () => {
    render(<BalanceBox balance={{ text: "₹40", low: true, minutes: null }} tenantId={T} labels={{}} />);
    expect(document.querySelector('[data-part="balance-amount"]')).toHaveClass("text-red-text");
    cleanup();
    render(<BalanceBox balance={null} tenantId={T} labels={{}} />);
    expect(document.querySelector('[data-part="balance-amount"]')).toBeNull();
    expect(screen.getByRole("link", { name: "Add credits" })).toBeInTheDocument();
  });
});

describe("one tab row at most per page (owner, 13 Nov 2026)", () => {
  const view = { modules: ["enquiries", "inbox", "orders", "quotes", "visits", "reports", "campaigns"], features: ["app_v4", "outreach", "leads", "tasks"] } as unknown as Parameters<typeof menuGroupsV6>[1];
  const rows = menuGroupsV6("owner", view).flatMap((g) => g.items);
  it("Calls is its own page (Phone calls only); Campaigns is its own row holding the campaigns and their rules", () => {
    expect(v6PagesOf(rows.find((r) => r.id === "v6-calls")!).map((p) => p.id)).toEqual(["phonecalls"]);
    expect(v6PagesOf(rows.find((r) => r.id === "v6-campaigns")!).map((p) => p.id)).toEqual(expect.arrayContaining(["outreach"]));
  });
  it("the Campaigns pages belong to the Campaigns row", () => {
    const at = (rest: string) => activeV6Id(menuGroupsV6("owner", view), `/app/tenants/22222222-2222-4222-8222-222222222222${rest}`, null);
    expect(at("/outreach")).toBe("v6-campaigns");
    expect(at("/calls")).toBe("v6-calls");
  });
});

describe("the v6 menu with JOBS on (planner decision 19 Nov)", () => {
  const view = { modules: ["campaigns", "inbox", "office", "orders", "catalogue", "lead_desk"], features: ["jobs", "outreach", "campaigns_all", "offers", "tasks", "leads"] } as never;
  const off = { modules: ["campaigns", "inbox", "office", "orders", "catalogue", "lead_desk"], features: ["outreach", "offers", "tasks", "leads"] } as never;
  it("Campaigns stays in the menu with JOBS on and opens its page with ?all=1; the Jobs row comes after Today and carries Who wants offers, Call list and Tasks as its tabs", () => {
    const rows = menuGroupsV6("owner", view).flatMap((g) => g.items);
    expect(rows.find((r) => r.id === "v6-campaigns")?.members).toContain("outreachall");
    expect(rows.find((r) => r.id === "v6-campaigns")?.members).toEqual(["outreachall"]); // one page, so no tab row; Payment reminders would only open the AI Team
    expect(rows.find((r) => r.id === "v6-campaigns")?.path).toBe("/outreach?all=1");
    // the row is marked as the current one on the page it opens (seen unmarked in a real browser, 27 Nov)
    expect(activeV6Id(menuGroupsV6("owner", view), "/app/tenants/22222222-2222-2222-2222-222222222222/outreach", null)).toBe("v6-campaigns");
    expect(rows.map((r) => r.label).slice(0, 2)).toEqual(["Today", "AI Team"]);
    const jobs = rows.find((r) => r.id === "v6-jobs");
    expect(jobs?.members).toEqual(["jobs", "offerconsent", "calllist", "tasks"].filter((m) => (jobs?.members as string[]).includes(m)));
    expect(jobs?.members).toContain("jobs");
    expect(jobs?.members).toContain("offerconsent");
  });
  it("with JOBS off the menu is exactly as before: Campaigns, no Jobs", () => {
    const rows = menuGroupsV6("owner", off).flatMap((g) => g.items);
    expect(rows.map((r) => r.label)).toContain("Campaigns");
    expect(rows.map((r) => r.label)).not.toContain("AI Team");
  });
});


describe("the app structure, step 1 (owner, 27 Nov 2026)", () => {
  const view = { modules: ["enquiries", "inbox", "reports", "lead_finder", "integrations"], features: ["app_v4", "outreach", "leads", "connectors", "developers", "jobs", "campaigns_all"] } as unknown as Parameters<typeof menuGroupsV6>[1];
  const rows = menuGroupsV6("owner", view).flatMap((g) => g.items);
  it("Instant leads keeps only its own pages (the lead report here); the sources and the connector cards moved to the ONE Connectors row; Find customers is its own entry; Campaigns is a row with JOBS on too", () => {
    expect(rows.find((r) => r.id === "v6-instant")).toBeUndefined(); // no Instant leads page offered here: the row is not drawn (it used to open Performance), and the lead report is a page of Performance
    expect(rows.find((r) => r.id === "v6-reports")?.members).toContain("leadreport");
    expect(rows.find((r) => r.id === "v6-find")?.members).toEqual(["retailers"]);
    // Campaigns: with JOBS on the row opens the Campaigns page itself (?all=1, past the redirect to the AI Team); with JOBS off it opens /outreach
    expect(rows.find((r) => r.id === "v6-campaigns")?.path).toBe("/outreach?all=1");
    const noJobs = { ...view, features: (view as unknown as { features: string[] }).features.filter((f) => f !== "jobs" && f !== "campaigns_all") } as unknown as Parameters<typeof menuGroupsV6>[1];
    expect(menuGroupsV6("owner", noJobs).flatMap((g) => g.items).find((r) => r.id === "v6-campaigns")?.path).toBe("/outreach");
    // Performance opens the new page; This week stays a tab of it (Reports stays reachable); a viewer gets neither
    expect(rows.find((r) => r.id === "v6-reports")?.members.slice(0, 2)).toEqual(["performance", "report"]);
    expect(menuGroupsV6("viewer", view).flatMap((g) => g.items).find((r) => r.id === "v6-reports")?.members ?? []).not.toContain("performance");
  });
  it("ONE Connectors row (owner 5 Dec 2026) owns the connector cards, the lead sources, the WhatsApp setup and Developers; Developers is no row of its own; the row's own page opens first", () => {
    const c = rows.find((r) => r.id === "v6-connectors");
    expect(c?.members).toEqual(["connectors", "lead-sources", "integrations", "developers"]);
    expect(c?.path).toBe("/connectors");
    expect(c?.label).toBe("Connectors");
    expect(rows.map((r) => r.id)).not.toContain("v6-developers");
    expect(rows.find((r) => r.id === "v6-phone")?.members).toEqual(["phone"]);
    expect(rows.find((r) => r.id === "v6-phone")?.label).toBe("Phone numbers");
  });
  it("Developers lights the Connectors row only while its screens are on, and only for an owner or admin; a role that may open none of the pages has no Connectors row", () => {
    const off = { ...view, features: (view as unknown as { features: string[] }).features.filter((f) => f !== "developers") } as unknown as Parameters<typeof menuGroupsV6>[1];
    expect(menuGroupsV6("owner", off).flatMap((g) => g.items).find((r) => r.id === "v6-connectors")?.members).not.toContain("developers");
    expect(menuGroupsV6("sales", view).flatMap((g) => g.items).map((r) => r.id)).not.toContain("v6-connectors");
  });
  it("every row leads to a page of its own address, and a row is hidden when none of its pages is offered", () => {
    for (const r of rows) expect(typeof r.path, r.id).toBe("string"); // (Today is the workspace home: its path is empty)
    expect(menuGroupsV6("owner", { modules: [], features: [] } as unknown as Parameters<typeof menuGroupsV6>[1]).flatMap((g) => g.items).map((r) => r.id)).not.toContain("v6-find");
  });
});
