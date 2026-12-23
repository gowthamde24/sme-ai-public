"use client";

import { IntentLink as Link } from "./NavGroups";
import { useEffect, useRef, useState, type ReactNode } from "react";


import { AccountMenu } from "./AccountMenu";
import type { FrameData } from "./contract";
import { useFrameData } from "./frame-store";
import { frameBand } from "./frame-style";
import { SpriteIcon } from "./icons";
import { itemBase, itemCurrent, itemIdle, NavGroups, NavLink, ownWords } from "./NavGroups";
import { NavMeters } from "./LazyNavMeters";
import { BalanceBox } from "./ds/BalanceBox";
import { word, withPackWords, type Labels } from "./labels";
import { ADMINS, activeV6Id, menuGroups, menuGroupsV6 } from "./nav";
import { OPEN_PALETTE } from "./palette/open-event";
import { useNavCounts } from "./use-nav-counts";
import { BrandMark, PoweredBy } from "./frame-parts";
import { BRAND_NAME } from "@/design/brand";
import { useCollapsed } from "./use-collapsed";
import { useWorkspace, type Membership } from "./use-workspace";
import { WorkspaceSwitcher } from "./WorkspaceSwitcher";

export { itemCurrent };

/**
 * The menu beside the page on a tablet or desktop (768px and up), sidebar v2 (owner-approved design, 5 Nov 2026): the business, its plan and its type on top; the five groups of the menu table (nav.ts), each row only for the
 * roles and the business type that have it, with its live count (C1's nav-counts, asked after the page is drawn); and, fixed below, the two meters (call minutes, AI usage: Owner and Admin), "Top up · Plan & usage · Help", the
 * person and "Collapse menu". Outside a workspace the groups give way to the two account pages.
 */
export function SideNav({ memberships, labels: given_labels, frame: given, email, signOut, mark, still = false }: { memberships: readonly Membership[]; labels?: Labels; frame: FrameData; email: string | null; signOut: () => Promise<void>; mark: ReactNode; /** The demo video (job demo-video): no plan line under the business name. */ still?: boolean }) {
  const { current, pathname, tab, activeMenu } = useWorkspace(memberships);
  const frame = useFrameData(given);
  const labels = withPackWords(given_labels, frame.pack);
  // design system v6: the menu is the full menu until the person closes it (the button at its top, owner-approved mock, 26 Nov 2026) to the 72px icon rail; the choice is kept in this browser. Its foot is Settings and the money box (search is in the top bar, the person in the avatar menu)
  const [collapsed, toggle] = useCollapsed(!frame.ds);
  // the width does not slide on the first paint (a person who closed the menu would see it shrink on every full page load)
  const [settled, setSettled] = useState(false);
  useEffect(() => {
    const id = requestAnimationFrame(() => setSettled(true));
    return () => cancelAnimationFrame(id);
  }, []);
  const aria = word(labels, "frame.menu.workspace", "Workspace menu");
  const counts = useNavCounts(current?.id ?? null);
  // the current row in view (a page of AI team or Setup on a short window)
  const navRef = useRef<HTMLElement>(null);
  // again once the business type's menu has arrived (its rows are drawn then: on a first paint the current row may not exist yet)
  useEffect(() => {
    // (app v4 draws the menu twice, one for each width: the one that is shown is the one with a box)
    if (navRef.current && navRef.current.scrollHeight <= navRef.current.clientHeight + 1) return; // (a menu that is not scrolled on its own, a short window, shows all its rows: nothing to bring into view, and the header must not move)
    const nav = navRef.current;
    const rows = Array.from(nav?.querySelectorAll<HTMLElement>('[aria-current="page"]') ?? []);
    const row = rows.find((r) => r.offsetParent !== null) ?? rows[0];
    if (!nav || !row) return;
    // only the menu's own list moves (the browser's scroll-into-view call also scrolls the page and the box around the list: the owner saw the whole menu pushed up on the Performance page, 5 Dec)
    const top = row.getBoundingClientRect().top - nav.getBoundingClientRect().top;
    const bottom = row.getBoundingClientRect().bottom - nav.getBoundingClientRect().bottom;
    if (top < 0) nav.scrollTop += top;
    else if (bottom > 0) nav.scrollTop += bottom;
  }, [activeMenu, frame.ready, frame.pack]);
  // design system v6 (DESIGN_V6): ONE short menu at every width from 768 px up
  const v6 = current && frame.ds ? menuGroupsV6(current.role, frame.pack, !!frame.connect) : null;
  const badge = frame.pack && !frame.pack.validated ? frame.pack : null;
  // v6: Settings leaves its group and sits at the foot, above the money box (the group "Setup" keeps the other rows, in their order)
  // the foot (pinned): Settings (Developers is a card on the Connectors page now, owner 5 Dec 2026)
  const footIds = ["v6-settings"] as const;
  const footRows = v6 ? footIds.flatMap((id) => v6.flatMap((g) => g.items).filter((i) => i.id === id)) : [];
  const settings = footRows[0] ?? null;
  const v6rows = v6 && footRows.length ? v6.map((g) => ({ ...g, items: g.items.filter((i) => !(footIds as readonly string[]).includes(i.id)) })).filter((g) => g.items.length > 0) : v6;
  const activeV6 = v6 ? activeV6Id(v6, pathname, tab) : null;
  const closeWord = word(labels, "frame.sidebar.close", "Close the sidebar");
  const openWord = word(labels, "frame.sidebar.open", "Open the sidebar");
  const homeHref = current ? `/app/tenants/${current.id}` : "/app";
  return (
    <aside data-rail={collapsed ? "1" : undefined} className={`${frameBand} ${collapsed ? "w-[72px]" : "w-[256px]"}${frame.ds ? ` ${collapsed ? "[--dk-side-w:72px]" : ""} [--dk-side-row:40px] [@media(max-height:900px)]:[--dk-side-row:36px]` : ""}${settled ? "" : " transition-none!"} print:hidden`}>
      {frame.ds ? (
        <div data-part="menu-top" className={`flex shrink-0 items-center ${collapsed ? "flex-col gap-1 px-0 pb-1 pt-3" : "justify-between gap-2 py-2 pl-4 pr-2"}`}>
          <Link href={homeHref} data-part="menu-logo" aria-label={BRAND_NAME} title={collapsed ? BRAND_NAME : undefined} data-tip={collapsed ? BRAND_NAME : undefined} className="inline-flex min-h-11 items-center gap-2.5 rounded-xl">
            <BrandMark px={28} />
            {collapsed ? null : <span className="font-display text-xl font-extrabold tracking-tight">{BRAND_NAME}</span>}
          </Link>
          <button type="button" data-part="menu-toggle" onClick={toggle} aria-label={collapsed ? openWord : closeWord} title={collapsed ? openWord : closeWord} data-tip={collapsed ? openWord : closeWord} className="inline-flex size-11 shrink-0 items-center justify-center rounded-xl text-ink transition-colors duration-150 ease-out hover:bg-surface-2 active:bg-line">
            <SpriteIcon id={collapsed ? "panel-left-open" : "panel-left-close"} />
          </button>
        </div>
      ) : null}
      <WorkspaceSwitcher memberships={memberships} labels={labels} plan={frame.plan} wallet={frame.wallet ?? null} loading={!frame.ready} collapsed={collapsed} pack={frame.ds ? null : badge} logoUrl={frame.logoUrl} still={still} early={frame.earlyAccess === true} />
      {/* the rows scroll on their own above the fixed foot (owner's review, 5 Nov: AI team and Setup must never sit hidden under the meters): a soft shadow at an edge says there is more; the current row is scrolled into view */}
      <nav ref={navRef} aria-label={aria} data-nav-scroll="" className={`v2-scroll-hint min-h-0 flex-1 overflow-y-auto overscroll-contain [scrollbar-width:thin] ${collapsed ? "px-3 py-2" : "p-2"} lg:py-1`}>
        {current && v6 ? (
          <div data-part="menu-v6" className="lg:[&_[data-nav-row]]:min-h-10 lg:[@media(max-height:900px)]:[&_[data-nav-row]]:min-h-9">
            <NavGroups design groups={v6rows ?? v6} tenantId={current.id} activeItemId={activeV6} labels={labels} waiting={frame.waiting} counts={counts} collapsed={collapsed} own={ownWords(frame.pack, given_labels)} assistant={frame.assistant ?? null} />
          </div>
        ) : current ? (
          <NavGroups groups={menuGroups(current.role, frame.pack)} tenantId={current.id} activeItemId={activeMenu} labels={labels} waiting={frame.waiting} counts={counts} collapsed={collapsed} own={ownWords(frame.pack, given_labels)} />
        ) : (
          <div className="space-y-1">
            {[
              { href: "/app", label: word(labels, "frame.all", "All workspaces"), on: pathname === "/app" },
              { href: "/app/security", label: word(labels, "frame.security", "Security"), on: pathname.startsWith("/app/security") },
            ].map((p) => (
              <Link key={p.href} href={p.href} aria-current={p.on ? "page" : undefined} className={`${itemBase} ${p.on ? itemCurrent : itemIdle}`}>
                {p.label}
              </Link>
            ))}
          </div>
        )}
      </nav>
      {/* mt-auto: the foot (the balance and "Top up") stays at the BOTTOM of the menu even when the rows do not stretch (a short window: the rows above are `flex-none` then; owner, 19 Nov) */}
      <div data-part="menu-foot" className="mt-auto shrink-0 space-y-1.5 border-t border-line p-2">
        {frame.ds && current && settings ? (
          <div data-part="menu-foot-rows">
            {footRows.map((row) => (
              <NavLink key={row.id} item={row} tenantId={current.id} on={activeV6 === row.id} labels={labels} collapsed={collapsed} own={ownWords(frame.pack, given_labels)} design />
            ))}
          </div>
        ) : null}
        {current && collapsed && !frame.ds ? (
          <Link href={`/app/tenants/${current.id}/help`} title={word(labels, "frame.help", "Help")} className={`${itemBase} w-full justify-center px-0 ${pathname.startsWith(`/app/tenants/${current.id}/help`) ? itemCurrent : itemIdle}`}>
            <SpriteIcon id="circle-help" className="size-5 shrink-0" />
            <span className="sr-only">{word(labels, "frame.help", "Help")}</span>
          </Link>
        ) : null}
        {current && !collapsed ? (frame.earlyAccess || frame.wallet?.exempt ? null : frame.ds ? <div className="border-t border-line pt-1"><BalanceBox balance={frame.balance ?? null} tenantId={current.id} labels={labels} /></div> : <NavMeters counts={counts} tenantId={current.id} labels={labels} manages={(ADMINS as readonly string[]).includes(current.role)} />) : null}
        {frame.ds ? null : <AccountMenu email={email} role={current?.role ?? null} signOut={signOut} labels={labels} collapsed={collapsed} several={memberships.length > 1} mark={mark} />}
        {frame.ds ? null : (
          <>
        {/* the foot is short, so the rows above get the room: "Powered by" and the collapse button share one line */}
        <div className={`flex items-center gap-1 ${collapsed ? "flex-col" : "justify-between"}`}>
          <PoweredBy labels={labels} compact={collapsed} />
          <button type="button" onClick={toggle} aria-label={collapsed ? word(labels, "frame.expand", "Expand menu") : word(labels, "frame.collapse", "Collapse menu")} title={collapsed ? word(labels, "frame.expand", "Expand menu") : word(labels, "frame.collapse", "Collapse menu")} className={`inline-flex size-11 shrink-0 items-center justify-center rounded-lg ${itemIdle}`}>
            {collapsed ? <SpriteIcon id="panel-left-open" /> : <SpriteIcon id="panel-left-close" />}
          </button>
        </div>
          </>
        )}
      </div>
    </aside>
  );
}
