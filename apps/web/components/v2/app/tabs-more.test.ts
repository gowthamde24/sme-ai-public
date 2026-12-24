import { describe, expect, it } from "vitest";

import { splitTabs } from "./tabs-more";

const page = (id: string) => ({ id });
const LEADS = ["leaddesk", "leads", "followups", "visits", "map", "retailers", "import", "sites"].map(page);

describe("the Leads row", () => {
  it("keeps the daily pages, puts Map and Sites under More (Find customers is a tab: the Lead Finder is on every plan), and drops the repeated Add leads", () => {
    const { shown, more } = splitTabs("v6-leads", LEADS, "leads");
    expect(shown.map((p) => p.id)).toEqual(["leaddesk", "leads", "followups", "visits", "retailers"]);
    expect(more.map((p) => p.id)).toEqual(["map", "sites"]);
  });
  it("always draws the open page as a tab, wherever it normally sits", () => {
    expect(splitTabs("v6-leads", LEADS, "import").shown.map((p) => p.id)).toContain("import");
    const onMap = splitTabs("v6-leads", LEADS, "map");
    expect(onMap.shown.map((p) => p.id)).toContain("map");
    expect(onMap.more.map((p) => p.id)).toEqual(["sites"]);
  });
  it("leaves every other row exactly as it is", () => {
    const calls = ["calls", "outreach"].map(page);
    expect(splitTabs("v6-calls", calls, "calls")).toEqual({ shown: calls, more: [] });
    expect(splitTabs(null, calls, "calls").shown).toEqual(calls);
  });
});

describe("the Campaigns row (owner, 17 Nov)", () => {
  const CAMPAIGNS = ["outreach", "outreachrules", "campaigns", "calllist", "tasks"].map(page);
  it("shows Campaigns and Rules, and puts the payment reminders, the call list and the tasks under More", () => {
    const { shown, more } = splitTabs("v6-campaigns", CAMPAIGNS, "outreach");
    expect(shown.map((p) => p.id)).toEqual(["outreach", "outreachrules"]);
    expect(more.map((p) => p.id)).toEqual(["campaigns", "calllist", "tasks"]);
  });
  it("draws the open page as a tab even when it normally sits under More", () => {
    const onTasks = splitTabs("v6-campaigns", CAMPAIGNS, "tasks");
    expect(onTasks.shown.map((p) => p.id)).toEqual(["outreach", "outreachrules", "tasks"]);
    expect(onTasks.more.map((p) => p.id)).toEqual(["campaigns", "calllist"]);
  });
});


describe("the AI Team row (owner, 23 Dec 2026)", () => {
  const TEAM = ["jobs", "offerconsent", "calllist", "tasks"].map(page);
  it("has no Call list tab (the page has a row for it while somebody is on the list), unless the call list is the page that is open", () => {
    const { shown, more } = splitTabs("v6-jobs", TEAM, "jobs");
    expect(shown.map((p) => p.id)).toEqual(["jobs", "offerconsent", "tasks"]);
    expect(more).toEqual([]);
    expect(splitTabs("v6-jobs", TEAM, "calllist").shown.map((p) => p.id)).toContain("calllist");
  });
});
