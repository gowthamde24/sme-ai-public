
import { staffSignOutAction } from "@/app/staff/actions";
import { NAV, navOpen, type NavKey } from "@/lib/staff/nav";
import { ROLE_BADGE, TEXT } from "@/lib/staff/words";
import Link from "next/link";
import { Fragment } from "react";
import { count } from "@/lib/staff/format";
import type { Overview, StaffMe } from "@/lib/staff/types";

import { NavIcon } from "./NavIcon";
import { NavLink } from "./NavLink";

/** The initials of a name: "Gowtham" -> "G", "Anu S." -> "AS". */
export function initialsOf(name: string): string {
  const parts = name.replace(/[^\p{L}\s]/gu, " ").split(/\s+/).filter(Boolean);
  return (parts.length > 1 ? parts[0][0] + parts[1][0] : (parts[0] ?? "?").slice(0, 1)).toUpperCase();
}

/**
 * The dark side menu of the staff console: the product mark with the "Staff console" tag, the eight areas (only Overview exists yet: the others are drawn quiet and are not links, so nothing leads to a page that is not there), the badge counts from the API (a zero is not
 * drawn), and who is signed in: name, "2FA on", the role badge, My account and Sign out. A server component: no script.
 */
/** `active` is kept for the callers; the lit item comes from the address (NavLink), which follows every move between pages. */
export function StaffSidebar({ me, overview, keep }: { me: StaffMe; overview: Overview; keep: string; active?: NavKey }) {
  const b = overview.badges;
  const badge: Partial<Record<NavKey, { n: number; tone: "n" | "w" | "plain" }>> = {
    businesses: { n: b.businesses, tone: "plain" },
    support: { n: b.supportOpen, tone: "n" },
    // system checks that are degraded or down, plus open alerts when the API sends them (13 Dec 2026: this count is not about customers)
    alerts: { n: b.healthIssues + (b.alertsOpen ?? 0), tone: "w" },
    compliance: { n: b.complianceOpen, tone: "n" },
  };
  return (
    <aside className="sc-side" aria-label="Staff console">
      <div className="sc-logo">
        <svg width="22" height="22" viewBox="0 0 96 96" aria-hidden="true" focusable="false">
          <rect x="14" y="14" width="46" height="18" rx="9" />
          <rect x="14" y="39" width="68" height="18" rx="9" />
          <rect x="36" y="64" width="46" height="18" rx="9" />
        </svg>
        {TEXT.brand}
      </div>
      <div className="sc-tag">
        <i aria-hidden="true" />
        {TEXT.tag}
      </div>
      <nav className="sc-nav" aria-label="Staff areas">
        {NAV.filter((item) => overview.role !== "viewer" || navOpen(item.key, "viewer")).map((item) => {
          const shown = badge[item.key];
          const mark = shown && shown.n > 0 ? shown.tone === "plain" ? <em>{count(shown.n)}</em> : <em><b className={shown.tone}>{count(shown.n)}</b></em> : null;
          const inner = (
            <>
              <NavIcon name={item.key} />
              <span>{item.label}</span>
              {mark}
            </>
          );
          const closed = !navOpen(item.key, overview.role);
          const heading = "group" in item ? <p className="sc-navh">{item.group}</p> : null;
          return (
            <Fragment key={item.key}>
              {heading}
              {"href" in item && !closed ? (
            // reading the contact messages and the early access requests is written to the staff log: never fetched before somebody asks for it
            <NavLink key={item.key} area={item.key} href={`${item.href}${keep}`} prefetch={item.key === "contacts" || item.key === "early-access" ? false : undefined}>
              {inner}
            </NavLink>
          ) : (
            <span key={item.key} className="sc-item sc-soon" title={"href" in item ? "Not for your role" : "Not built yet"}>
              {inner}
            </span>
              )}
            </Fragment>
          );
        })}
      </nav>
      <div className="sc-me">
        <span className="sc-av" aria-hidden="true">{initialsOf(me.name)}</span>
        <div>
          <b>{me.name}</b>
          <small>{me.secondFactor ? "2FA on" : "2FA off"}</small>
        </div>
        <span className="sc-role">{ROLE_BADGE[overview.role] ?? overview.role.toUpperCase()}</span>
        <div className="sc-acts">
          {/* the person's own two-step page; it answers on the console's host too (lib/staff/ops-host.ts) */}
          <Link href="/app/security" prefetch={false} data-part="my-account">{TEXT.myAccount}</Link>
          {/* the only way to a fresh sign-in code (owner actions ask for one); a plain form, so it works without script */}
          <form action={staffSignOutAction}>
            <button type="submit" data-part="sign-out">{TEXT.signOut}</button>
          </form>
        </div>
      </div>
    </aside>
  );
}
