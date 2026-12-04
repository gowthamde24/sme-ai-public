"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import type { BackTarget } from "@/lib/nav/back-parent";

import { makeT, type Words } from "../words";

/** The page's path inside the workspace: no query, no trailing slash, "/" for the workspace's own home (Today). */
const inside = (path: string | null | undefined, base: string): string | null => {
  if (path === null || path === undefined) return null;
  const clean = path.split(/[?#]/)[0].replace(/\/+$/, "");
  if (!clean.startsWith(base)) return null;
  return clean.slice(base.length) || "/";
};

/**
 * The "← Back to <page>" link, decided from the ADDRESS BAR (owner bug on production, 5 Dec 2026: "← Back to AI Team" stayed on Today). A layout is not rendered again when the person moves to another page of the
 * workspace, so a link the layout drew for the page it first loaded stayed on every page after it. The layout gives the first paint (`initial`, for `initialPath`); from then on this reads the path in the browser.
 * The route table is a lazy chunk (lib/nav/back-parent.ts), loaded only for a page two or more levels deep; a top-level page (Today, Leads, Settings ...) never loads it and never shows a link.
 */
export function BackTopLive({ initialPath, initial, base, words }: { initialPath: string | null; initial: BackTarget | null; base: string; words?: Words }) {
  const pathname = usePathname();
  const rel = inside(pathname, base);
  const first = inside(base + (initialPath ?? ""), base);
  const same = rel === null || rel === first;
  const deep = rel !== null && rel.split("/").filter(Boolean).length >= 2;
  const need = !same && deep;
  const [got, setGot] = useState<{ path: string; target: BackTarget | null } | null>(null);
  useEffect(() => {
    if (!need || rel === null) return;
    let live = true;
    void import("@/lib/nav/back-parent").then((m) => {
      if (live) setGot({ path: rel, target: m.backTarget(rel) });
    });
    return () => {
      live = false;
    };
  }, [need, rel]);
  const target = same ? initial : need && got !== null && got.path === rel ? got.target : null;
  if (!target) return null;
  const t = makeT(words);
  return (
    <nav aria-label={t("bk.aria")} data-part="back-top" className="mx-auto w-full max-w-[1200px] px-4 pt-3 md:px-8">
      <Link href={`${base}${target.to}`} className="inline-flex min-h-11 items-center gap-1.5 rounded-lg text-[15px] font-semibold text-ink underline-offset-4 hover:underline">
        <svg aria-hidden="true" viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
          <path d="M19 12H5" />
          <path d="m12 19-7-7 7-7" />
        </svg>
        {t("bk.to", { name: t(`bk.n.${target.name}`) })}
      </Link>
    </nav>
  );
}
