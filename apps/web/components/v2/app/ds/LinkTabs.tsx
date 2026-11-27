import Link from "next/link";

import { tabsBar, tabsItem, tabsItemIdle, tabsItemOn } from "../ui";

export type LinkTab = { key: string; label: string; href: string; current: boolean; /** a number shown after the name (null/undefined: none) */ count?: number | null };

/**
 * A row of tabs that are REAL links (the open one is in the address: `?tab=`, `?bucket=`), so a tab can be shared, reloaded and walked back. Server markup, no script. Sharp underline, no pills. `count` is shown after the name as it is (never added up with the others).
 */
export function LinkTabs({ label, tabs, part, className }: { label: string; tabs: readonly LinkTab[]; part: string; className?: string }) {
  return (
    <nav aria-label={label} data-part={part} className={`${tabsBar} ${className ?? ""}`.trim()}>
      {tabs.map((x) => (
        <Link key={x.key} href={x.href} prefetch={false} aria-current={x.current ? "page" : undefined} data-tab={x.key} className={`${tabsItem} ${x.current ? tabsItemOn : tabsItemIdle}`}>
          {x.label}
          {x.count !== undefined && x.count !== null ? <span className="ml-1.5 text-sm font-normal text-muted">{x.count.toLocaleString("en-IN")}</span> : null}
        </Link>
      ))}
    </nav>
  );
}
