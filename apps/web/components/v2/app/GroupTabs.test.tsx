import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const nav = { pathname: "/app/tenants/22222222-2222-2222-2222-222222222222/orders", search: "" };
vi.mock("next/navigation", () => ({ usePathname: () => nav.pathname, useSearchParams: () => new URLSearchParams(nav.search), useRouter: () => ({ refresh: vi.fn() }) }));

// the menu's numbers come from the frame's one shared poll: here a value the test sets (no request)
const counts = vi.hoisted(() => ({ value: {} as Record<string, unknown> }));
vi.mock("./use-nav-counts", () => ({ useNavCounts: () => counts.value }));

import { otherPackIds, workspacePack } from "@/lib/packs/pack-test-kit";
import { packFrame } from "@/lib/packs/resolve";

import { NO_FRAME_DATA } from "./contract";
import { GroupTabs } from "./GroupTabs";
import type { Membership } from "./use-workspace";

const A = "22222222-2222-2222-2222-222222222222";
const only = (role: Membership["role"]): Membership[] => [{ id: A, name: "Acme", role }];
const draw = (role: Membership["role"], pack = NO_FRAME_DATA.pack) => render(<GroupTabs memberships={only(role)} frame={{ ...NO_FRAME_DATA, pack }} />);
const tabs = () => within(screen.getByRole("navigation", { name: "Parts of this section" })).getAllByRole("link");

beforeEach(() => {
  counts.value = {};
  nav.pathname = `/app/tenants/${A}/orders`;
  nav.search = "";
});
afterEach(cleanup);

describe("the tabs of a menu row (sidebar v2)", () => {
  it("Leads: Leads and Customers, the page we are on marked, every tab a plain link inside the workspace", () => {
    nav.pathname = `/app/tenants/${A}`;
    nav.search = "tab=companies";
    draw("owner");
    expect(tabs().map((a) => a.textContent)).toEqual(["Leads", "Customers"]);
    expect(tabs().map((a) => a.getAttribute("href"))).toEqual([`/app/tenants/${A}/review`, `/app/tenants/${A}?tab=companies`]);
    expect(screen.getByRole("link", { name: "Customers" })).toHaveAttribute("aria-current", "page");
  });
  it("is the same strip on every page of the row: Chats, Catalogue, Phone number, Settings", () => {
    nav.pathname = `/app/tenants/${A}/outbox`;
    draw("owner");
    expect(tabs().map((a) => a.textContent)).toEqual(["Conversations", "Outbox", "Templates"]);
    cleanup();
    nav.pathname = `/app/tenants/${A}/price-list`;
    draw("owner");
    expect(tabs().map((a) => a.textContent)).toEqual(["Products", "Price lists"]);
    cleanup();
    nav.pathname = `/app/tenants/${A}/integrations`;
    draw("owner");
    expect(tabs().map((a) => a.textContent)).toEqual(["Phone numbers", "Integrations"]);
    expect(screen.getByRole("link", { name: "Integrations" })).toHaveAttribute("aria-current", "page");
    cleanup();
    nav.pathname = `/app/tenants/${A}/team`;
    draw("sales");
    expect(tabs().map((a) => a.textContent)).toEqual(["Settings", "Team"]);
  });
  it("is not drawn when the row has only one page for this role (Today, Orders, Reports), or on a page no row holds", () => {
    for (const p of ["", "/orders", "/report", "/help"]) {
      nav.pathname = `/app/tenants/${A}${p}`;
      draw("owner");
      expect(screen.queryByRole("navigation"), p).toBeNull();
      cleanup();
    }
  });
  it("a business type brings its own words into the tabs (a school: its words for Leads and Customers)", () => {
    const school = otherPackIds().find((i) => workspacePack(i).coreTab === "fees")!;
    const frame = packFrame(workspacePack(school, "signup"), "en");
    nav.pathname = `/app/tenants/${A}`;
    nav.search = "tab=companies";
    draw("owner", frame);
    const names = tabs().map((a) => a.textContent);
    expect(names).toContain(frame.labels["nav.item.customers"] ?? "Customers");
    expect(names).not.toContain("Quotes");
  });
});

describe("the design system v6: Today draws no tab row (the final Today design)", () => {
  it("the Today page has no 'Today / Talk to assistant' row, so the band comes first; another row with several pages keeps its tabs", () => {
    nav.pathname = `/app/tenants/${A}`;
    const { container, unmount } = render(<GroupTabs memberships={only("owner")} frame={{ ...NO_FRAME_DATA, ds: true }} />);
    expect(container.querySelector('[data-frame="group-tabs"]')).toBeNull();
    unmount();
    nav.pathname = `/app/tenants/${A}/leads`;
    const again = render(<GroupTabs memberships={only("owner")} frame={{ ...NO_FRAME_DATA, ds: true }} />);
    expect(again.container.querySelector('[data-tabs="v6"]')).not.toBeNull();
  });
  it("Leads (product audit): 'Add leads' is not a tab (the big button does it), Map sits under More, Find customers is a tab, an open page is always a tab (tabs-more.test.ts)", () => {
    nav.pathname = `/app/tenants/${A}/leads`;
    const { container, unmount } = render(<GroupTabs memberships={only("owner")} frame={{ ...NO_FRAME_DATA, ds: true }} />);
    const tabs = [...container.querySelectorAll('[data-tabs="v6"] nav a')].map((a) => a.textContent);
    expect(tabs).not.toContain("Add leads");
    expect(tabs).not.toContain("Map");
    // Find customers is its own row of the menu now (Calling > Find customers), no longer a tab of Leads (app structure step 1, 27 Nov 2026)
    expect([...container.querySelectorAll('[data-tabs="v6"] nav a')].some((a) => a.getAttribute("href")?.endsWith("/retailers"))).toBe(false);
    unmount();
  });
  it("the My assistant row (owner, 18 Nov): the first tab says Overview, the menu says My assistant, and no two tabs share a name", () => {
    nav.pathname = `/app/tenants/${A}/ai-team`;
    const { container } = render(<GroupTabs memberships={only("owner")} frame={{ ...NO_FRAME_DATA, ds: true }} />);
    const tabs = [...container.querySelectorAll('[data-tabs="v6"] nav a')].map((a) => a.textContent);
    expect(tabs[0]).toBe("Overview");
    expect(tabs).toContain("Office");
    expect(tabs).not.toContain("My assistant");
    expect(new Set(tabs).size).toBe(tabs.length);
  });
  it("ONE row on every page of My assistant: Overview | Train how it talks | Office, the open one marked (the page's own second row is gone: owner, 18 Nov)", () => {
    for (const [path, open] of [["/my-assistant", "Overview"], ["/ai-team/training", "Train how it talks"], ["/ai-team", "Office"]] as const) {
      nav.pathname = `/app/tenants/${A}${path}`;
      const { container, unmount } = render(<GroupTabs memberships={only("owner")} frame={{ ...NO_FRAME_DATA, ds: true }} />);
      expect([...container.querySelectorAll('[data-tabs="v6"] nav a')].map((a) => a.textContent), path).toEqual(["Overview", "Train how it talks", "Office"]);
      expect(container.querySelector('[data-tabs="v6"] nav a[aria-current="page"]')?.textContent, path).toBe(open);
      unmount();
    }
  });
});

describe("Settings without the Settings | Team row (SETTINGS_OPEN)", () => {
  it("draws no tab row on Settings or Team when the frame says so; the other rows keep theirs", () => {
    nav.pathname = `/app/tenants/${A}/settings`;
    const off = render(<GroupTabs memberships={only("owner")} frame={{ ...NO_FRAME_DATA, ds: true }} />);
    expect(off.container.querySelector('[data-tabs="v6"]')).not.toBeNull();
    off.unmount();
    const on = render(<GroupTabs memberships={only("owner")} frame={{ ...NO_FRAME_DATA, ds: true, settingsOpen: true }} />);
    expect(on.container.querySelector('[data-tabs="v6"]')).toBeNull();
    on.unmount();
    nav.pathname = `/app/tenants/${A}/team`;
    const team = render(<GroupTabs memberships={only("owner")} frame={{ ...NO_FRAME_DATA, ds: true, settingsOpen: true }} />);
    expect(team.container.querySelector('[data-tabs="v6"]')).toBeNull();
  });
});

describe("the Connectors row's tabs (CONNECT_V2_SCREENS)", () => {
  const pack = { modules: ["enquiries", "inbox", "reports", "lead_finder", "integrations"], features: ["app_v4", "outreach", "leads", "connectors", "developers", "jobs", "campaigns_all", "instant_leads"], labels: {} } as unknown as typeof NO_FRAME_DATA.pack;
  it("flag on: no tab row on the new page or on Developers, which opens from the technical fold of that page (owner, 23 Dec 2026)", () => {
    for (const path of ["lead-sources", "developers"]) {
      nav.pathname = `/app/tenants/${A}/${path}`;
      const { container, unmount } = render(<GroupTabs memberships={only("owner")} frame={{ ...NO_FRAME_DATA, ds: true, connect: "Connect your tools", pack }} />);
      expect(container.querySelector('[data-frame="group-tabs"]'), path).toBeNull();
      unmount();
    }
  });
  it("flag off: the four tabs as before", () => {
    nav.pathname = `/app/tenants/${A}/lead-sources`;
    render(<GroupTabs memberships={only("owner")} frame={{ ...NO_FRAME_DATA, ds: true, pack }} />);
    expect(tabs().map((a) => a.textContent)).toEqual(["Connectors", "Sources", "Integrations", "Developers"]); // (the words of the store turn "Sources" into "Where leads come from"; this test draws without them)
  });
});

describe("Leads > Follow-ups follows the menu's followups_on (C1 #1709, app audit item 24)", () => {
  const pack = { modules: ["enquiries", "inbox", "reports"], features: ["app_v4", "leads"], labels: {} } as unknown as typeof NO_FRAME_DATA.pack;
  const leadsTabs = () => {
    const { container, unmount } = render(<GroupTabs memberships={only("owner")} frame={{ ...NO_FRAME_DATA, ds: true, pack }} />);
    const hrefs = [...container.querySelectorAll('[data-frame="group-tabs"] a')].map((a) => a.getAttribute("href") ?? "");
    unmount();
    return hrefs;
  };
  it("true, null or missing (an older API): the tab as before; false: no Follow-ups tab", () => {
    nav.pathname = `/app/tenants/${A}/leads`;
    for (const v of [true, null, undefined]) {
      counts.value = v === undefined ? {} : { followupsOn: v };
      expect(leadsTabs().some((h) => h.endsWith("/followups")), String(v)).toBe(true);
    }
    counts.value = { followupsOn: false };
    expect(leadsTabs().some((h) => h.endsWith("/followups"))).toBe(false);
  });
  it("false but the Follow-ups page is the one open (an old link): its tab stays, so the row still marks where the person is", () => {
    counts.value = { followupsOn: false };
    nav.pathname = `/app/tenants/${A}/followups`;
    expect(leadsTabs().some((h) => h.endsWith("/followups"))).toBe(true);
  });
});

describe("Performance is one page (owner, 23 Dec 2026)", () => {
  const pack = { modules: ["enquiries", "inbox", "reports"], features: ["app_v4", "outreach", "leads"], labels: {} } as unknown as typeof NO_FRAME_DATA.pack;
  it.each(["/performance", "/report", "/report/construction.quotes"])("%s: two tabs, no two with one name, Performance marked", (path) => {
    nav.pathname = `/app/tenants/${A}${path}`;
    render(<GroupTabs memberships={only("owner")} frame={{ ...NO_FRAME_DATA, ds: true, pack }} />);
    expect(tabs().map((a) => a.textContent)).toEqual(["Performance", "Everything it did"]);
    expect(tabs()[0]).toHaveAttribute("aria-current", "page");
    expect(tabs()[0]).toHaveAttribute("href", `/app/tenants/${A}/performance`);
  });
  it("Everything it did keeps the same two tabs and marks its own", () => {
    nav.pathname = `/app/tenants/${A}/everything`;
    render(<GroupTabs memberships={only("owner")} frame={{ ...NO_FRAME_DATA, ds: true, pack }} />);
    expect(tabs().map((a) => a.getAttribute("aria-current"))).toEqual([null, "page"]);
  });
});
