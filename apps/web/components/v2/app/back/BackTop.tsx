import { ArrowLeft } from "lucide-react";
import Link from "next/link";

import { backTarget } from "@/lib/nav/back-parent";

import { makeT, type Words } from "../words";

/**
 * "← Back to <page>" at the top-left of a sub-page: one pattern for every sub-page and edit screen. A server component (no script of its own); it shows only for a page the table in lib/nav/back-parent.ts names, so a page that draws
 * its own back link is left alone. `path` is the page's path inside the workspace (the layout reads it from the proxy's header).
 */
export function BackTop({ path, base, words }: { path: string | null; base: string; words?: Words }) {
  const target = backTarget(path);
  if (!target) return null;
  const t = makeT(words);
  return (
    <nav aria-label={t("bk.aria")} data-part="back-top" className="mx-auto w-full max-w-[1200px] px-4 pt-3 md:px-8">
      <Link href={`${base}${target.to}`} className="inline-flex min-h-11 items-center gap-1.5 rounded-lg text-[15px] font-semibold text-ink underline-offset-4 hover:underline">
        <ArrowLeft aria-hidden="true" className="size-4" />
        {t("bk.to", { name: t(`bk.n.${target.name}`) })}
      </Link>
    </nav>
  );
}
