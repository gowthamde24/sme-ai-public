"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode, useEffect, useRef } from "react";

import { activeNav } from "@/lib/staff/nav-active";

/** One menu link that knows, on every move, whether it is the page being shown (aria-current = the accent bar, brighter text and background). The words and icon inside are the server's. */
export function NavLink({ area, href, prefetch, children }: { area: string; href: string; prefetch?: boolean; children: ReactNode }) {
  const here = activeNav(usePathname() ?? "") === area;
  const ref = useRef<HTMLAnchorElement>(null);
  // on a phone the menu is a row that scrolls sideways: bring the lit item into view
  useEffect(() => {
    if (here) ref.current?.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  }, [here]);
  return (
    <Link ref={ref} href={href} prefetch={prefetch} aria-current={here ? "page" : undefined} data-area={area}>
      {children}
    </Link>
  );
}
