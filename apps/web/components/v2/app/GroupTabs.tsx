"use client";

import dynamic from "next/dynamic";
import { usePathname } from "next/navigation";

import type { FrameData } from "./contract";
import { useFrameData } from "./frame-store";
import { word, withPackWords, type Labels } from "./labels";
import { activeV6Id, hrefOf, menuGroupsV6, menuOfPage, tabsOf, v6PagesOf, type NavItem, menuItemId } from "./nav";
import { SectionTabs } from "./parts";
import { splitTabs } from "./tabs-more";

const MoreMenu = dynamic(() => import("./TabsMoreMenu"));
import { useNavCounts } from "./use-nav-counts";
import { useWorkspace, type Membership } from "./use-workspace";

/**
 * The tabs of the menu item a page belongs to (job DQ part 0): Customers is Leads, Customers, Find retailers ...; Chats is the customer chats and the Outbox; Calls is Follow-ups, the call list and Campaigns; Sales is Quotes, Store visits,
 * Orders (and Fees, Admission board, Dues for a school or a builder's merchant); Catalogue is the catalogue, prices and products; Settings is Settings, Team, Office and Integrations. Drawn above the page, only when the item has more than one
 * page the role and the business type are offered. Every page keeps its own address: the tabs are plain links, so nothing moved needs a redirect.
 */
/** On a phone a tab row scrolls sideways, so the current tab is brought into view when the row appears (it may be the last one: the open page is always drawn as a tab, e.g. Payment reminders on the New offer page, owner 18 Nov). A callback ref: the row can appear after the first paint, once the frame's data says v4. */
function toCurrent(el: HTMLDivElement | null): void {
  const row = el?.querySelector("nav");
  const on = row?.querySelector<HTMLElement>('[aria-current="page"]');
  if (row && on) row.scrollLeft = Math.max(0, on.offsetLeft - row.offsetLeft - 16);
}

export function GroupTabs({ memberships, labels: given_labels, frame: given }: { memberships: readonly Membership[]; labels?: Labels; frame: FrameData }) {
  const { current, active, tab } = useWorkspace(memberships);
  const frame = useFrameData(given);
  const path = usePathname() ?? "";
  const labels = withPackWords(given_labels, frame.pack);
  // the menu's numbers (the one shared poll, no request of its own): `followups_on` false hides Leads > Follow-ups (C1 #1709, item 24) unless it is the page open now
  const off = useNavCounts(current?.id ?? null).followupsOn === false;
  if (!current || !active) return null;
  // design system v6 (owner, 13 Nov 2026): ONE row of tabs at most, made of the pages of the side-menu row the page belongs to; a single page draws none
  if (frame.ds) {
    const groups = menuGroupsV6(current.role, frame.pack, !!frame.connect);
    const rowId = activeV6Id(groups, path, tab);
    if (frame.settingsOpen && rowId === "v6-settings") return null; // Settings is one page of sections (owner, 25 Nov): no Settings | Team row
    const item = groups.flatMap((g) => g.items).find((i) => i.id === rowId);
    const pages = item ? v6PagesOf(item).filter((p) => p.id !== "live" && !(!!frame.connect && (p.id === "connectors" || p.id === "integrations")) && !(off && p.id === "followups" && p.id !== active.item.id) && p.id !== "report" && p.id !== "leadreport") : [];
    // Today draws no tab row (the menu already has My assistant): the band comes first (the final Today design)
    // Performance (owner, 23 Dec 2026): ONE page of that name. The old addresses /report and /lead-report lead to it, so they are no tabs of their own; a business type's own report (/report/<code>) lights its tab. My assistant draws its ONE row everywhere (Overview | Train how it talks | Office; owner, 18 Nov 2026)
    if (pages.length < 2 || rowId === "v6-today") return null;
    const here = active.item.id === "report" ? "performance" : active.item.id;
    const { shown, more } = splitTabs(rowId, pages, here);
    if (shown.length + more.length < 2) return null; // (what is left may be the page itself: AI Team without the call list)
    // My assistant row (owner, 18 Nov): the page and the menu say "My assistant", so its first tab says "Overview" (no two tabs, or a tab and the menu, with one name)
    const tabWord = (t: { id: string; label: string }): string => (rowId === "v6-myassistant" && t.id === "myassistant" ? word(labels, "nav.tab.overview", "Overview") : frame.connect && t.id === "lead-sources" ? frame.connect : word(labels, `nav.item.${t.id}`, t.label));
    const tabItems = shown.map((t) => ({ key: t.id, label: tabWord(t), href: hrefOf(t, current.id), current: t.id === here }));
    return (
      <div data-frame="group-tabs" data-tabs="v6" className="mx-auto w-full max-w-[1200px] space-y-1 px-4 md:px-8 print:hidden">
        {more.length > 0 ? (
          <div className="flex items-end gap-2">
            <div ref={toCurrent} className="min-w-0 flex-1">
              <SectionTabs scroll label={word(labels, "nav.tabs.label", "Parts of this section")} items={tabItems} />
            </div>
            <MoreMenu label={word(labels, "nav.more", "More")} items={more.map((t) => ({ key: t.id, label: tabWord(t), href: hrefOf(t, current.id) }))} />
          </div>
        ) : (
          <div ref={toCurrent}>
            <SectionTabs scroll label={word(labels, "nav.tabs.label", "Parts of this section")} items={tabItems} />
          </div>
        )}
      </div>
    );
  }
  const menu = menuOfPage(active.item.id);
  if (!menu) return null;
  // app v4: one customer's or one call's own page draws no page tabs (only the sections): it is one thing, not one of the section's pages
  const own = frame.v4 && /\/(customers|calls)\/[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(path);
  const tabs: NavItem[] = own ? [] : tabsOf(menu, current.role, frame.pack);
  if (tabs.length < 2) return null;
  const label = word(labels, "nav.tabs.label", "Parts of this section");
  return (
    <div data-frame="group-tabs" className="mx-auto w-full max-w-[1200px] space-y-1 px-4 md:px-8 print:hidden">
      {tabs.length >= 2 ? <SectionTabs label={label} items={tabs.map((t) => ({ key: t.id, label: word(labels, `nav.item.${t.id}`, t.label), href: hrefOf(t, current.id), current: t.id === active.item.id }))} /> : null}
    </div>
  );
}

