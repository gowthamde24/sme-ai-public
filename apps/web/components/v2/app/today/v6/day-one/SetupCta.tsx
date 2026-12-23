import Link from "next/link";

import { btnMainLink } from "../../../ui";

/**
 * Guided setup v1 (owner 22 Dec 2026: impossible to miss): the FIRST thing on Today for a new shop whose Owner has neither finished nor skipped the guided setup: one big link to /setup, "Set up your assistant, about N
 * minutes" (or "Continue setup" once started), above the day-one checklist and the band. A server component: a plain link, no script of its own. The page decides when it is drawn (today-v6.tsx `setupCtaOf`).
 */
export function SetupCta({ href, label, sub }: { href: string; label: string; sub: string }) {
  return (
    <section data-part="setup-cta" aria-label={label} className="order-first mb-4 flex min-w-0 flex-col gap-2 rounded-xl border border-brand-edge bg-brand-bg p-4">
      <Link href={href} className={`${btnMainLink} min-h-14 w-full justify-center text-[17px]`}>
        {label}
      </Link>
      <p className="m-0 text-center text-[14px] text-muted">{sub}</p>
    </section>
  );
}
