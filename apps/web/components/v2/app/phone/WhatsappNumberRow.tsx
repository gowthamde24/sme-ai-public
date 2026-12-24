import Link from "next/link";
import type { ReactElement } from "react";

import { connectionState, type WhatsappAccount } from "@/lib/api/whatsapp";

type Words = Record<string, string | undefined>;
const w = (words: Words, k: string) => words[k] ?? k;
const TONE: Record<string, string> = { connected: "text-green-text", connecting: "text-amber-text", needs_attention: "text-red-text", not_connected: "text-muted" };

/**
 * The WhatsApp number on the Phone numbers page (owner's complaint, 17 Dec 2026: the page said "No phone number yet" and nothing of the connected WhatsApp number). One row next to the numbers for calls: the number as Meta
 * shows it and its state in the words of the WhatsApp page (`wa.state.*`), with the link to that page. The number for calls and the WhatsApp number are different things; this row only shows, it changes nothing.
 * `account` null = it could not be read: no row (never a claim either way).
 */
export function WhatsappNumberRow({ account, words, href }: { account: WhatsappAccount | null; words: Words; href: string }): ReactElement | null {
  if (!account) return null;
  const { state, why } = connectionState(account);
  // switched off (by the shop or by Meta, when the API says which) or moved: the next step is to connect it again
  const again = why === "disabled" || why === "moved" || why === "by_owner" || why === "by_meta";
  const who = why === "by_owner" || why === "by_meta" ? words[`wa.state.needs_attention.${why}`] : undefined; // an older API: no reason, no sentence
  const phone = account.configured ? account.display_phone : null;
  return (
    <section data-part="wa-number" aria-labelledby="wa-number-title" className="mt-6 max-w-2xl border-y border-line py-4">
      <h2 id="wa-number-title" className="m-0 text-base font-semibold text-ink">
        {w(words, "phn.wa.title")}
      </h2>
      <p className="mt-1 mb-0 text-[15px] text-ink">
        {phone ? <span className="font-semibold">{phone} · </span> : null}
        <span className={`font-semibold ${TONE[state] ?? "text-muted"}`}>{w(words, `wa.state.${state}`)}</span>
      </p>
      {who ? (
        <p data-part="wa-why" className="mt-1 mb-0 text-[15px] text-ink">
          {who}
        </p>
      ) : null}
      <p className="mt-1 mb-0 text-[15px] text-muted">{w(words, "phn.wa.body")}</p>
      <p className="m-0">
        <Link href={href} prefetch={false} className="inline-flex min-h-11 items-center text-[15px] font-semibold text-brand-text underline underline-offset-4">
          {w(words, again ? "phn.wa.again" : state === "not_connected" ? "phn.wa.connect" : "phn.wa.open")}
        </Link>
      </p>
    </section>
  );
}
