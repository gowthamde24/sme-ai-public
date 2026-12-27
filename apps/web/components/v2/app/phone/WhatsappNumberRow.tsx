import Link from "next/link";
import type { ReactElement } from "react";

import { connectionState, type WhatsappAccount } from "@/lib/api/whatsapp";
import { quietButton } from "@/components/v2/quiet-button";

import { cardBox } from "../Card";
import { Badge, type Tone } from "./Badge";

type Words = Record<string, string | undefined>;
const w = (words: Words, k: string) => words[k] ?? k;
const TONE: Record<string, Tone> = { connected: "green", connecting: "amber", needs_attention: "red", not_connected: "grey" };

/**
 * The WhatsApp number on the Phone numbers page (owner's complaint, 17 Dec 2026: the page said "No phone number yet" and nothing of the connected WhatsApp number). One card beside the numbers for calls, in their style: the number as Meta
 * shows it and its state in the words of the WhatsApp page (`wa.state.*`), with the link to that page. The number for calls and the WhatsApp number are different things; this card only shows, it changes nothing.
 * `account` null = it could not be read: no card (never a claim either way).
 */
export function WhatsappNumberRow({ account, words, href }: { account: WhatsappAccount | null; words: Words; href: string }): ReactElement | null {
  if (!account) return null;
  const { state, why } = connectionState(account);
  // switched off (by the shop or by Meta, when the API says which) or moved: the next step is to connect it again
  const again = why === "disabled" || why === "moved" || why === "by_owner" || why === "by_meta";
  const who = why === "by_owner" || why === "by_meta" ? words[`wa.state.needs_attention.${why}`] : undefined; // an older API: no reason, no sentence
  const phone = account.configured ? account.display_phone : null;
  return (
    <section data-part="wa-number" aria-labelledby="wa-number-title" className={cardBox}>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h2 id="wa-number-title" className="m-0 font-display text-[17px] font-extrabold text-ink">
          {w(words, "phn.wa.title")}
        </h2>
        <Badge tone={TONE[state] ?? "grey"}>{w(words, `wa.state.${state}`)}</Badge>
      </div>
      {phone ? <p className="m-0 mt-2 text-lg font-semibold tabular-nums text-ink">{phone}</p> : null}
      {who ? (
        <p data-part="wa-why" className="mt-2 mb-0 text-[15px] text-ink">
          {who}
        </p>
      ) : null}
      <p className="mt-2 mb-0 text-[15px] text-muted">{w(words, "phn.wa.body")}</p>
      <p className="m-0 mt-4">
        <Link href={href} prefetch={false} className={quietButton}>
          {w(words, again ? "phn.wa.again" : state === "not_connected" ? "phn.wa.connect" : "phn.wa.open")}
        </Link>
      </p>
    </section>
  );
}
