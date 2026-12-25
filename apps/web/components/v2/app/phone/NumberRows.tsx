import Link from "next/link";
import type * as React from "react";

import type { RowAnswer } from "@/lib/employees/copy";
import type { OwnNumber } from "@/lib/phone-picker/types";

import { makeT, type Words } from "../words";
import { btnQuiet } from "../ui";

/** A rent in paise as "₹499" (before GST, as the API sends it). */
const rupees = (paise: number): string => `₹${Math.round(paise / 100).toLocaleString("en-IN")}`;
/** An ISO time as an Indian calendar day. */
const day = (iso: string, locale: string): string => new Date(iso).toLocaleDateString(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Kolkata" });

/**
 * Your numbers (C1's PR 1b, 18 Dec 2026: a business may hold many numbers). One row per number: the number and its type, where it stands in the same words as the Phone numbers page
 * (never "ready" before a working call proved it), its rent a month from the credits, and "Renews on <date>" only once the rent job has set it. "Add another number" for the Owner of a
 * verified business: the second and later numbers skip the account and verification steps (choose, confirm). `fallbackPrice`: the price we show when an older API sends none.
 */
export function NumberRows({ words, numbers, addHref, locale, fallbackPrice, proven, after = null, answer }: { /** shown under the numbers, above "Add another number": how many calls come in at once (planner, 24 Dec 2026) */ after?: React.ReactNode; /** who answers a number whose calls are on, when that is not "your assistant" (a paused business, another AI employee) */ answer?: (n: OwnNumber) => RowAnswer; words: Words; numbers: readonly OwnNumber[]; addHref: string | null; locale: string; fallbackPrice: string; /** C1's phone_number_state is "ready" (a working call proved the number); false = calls are on but not proven yet ("On. Checking it with a first call."); undefined = an older API (as before) */ proven?: boolean }) {
  const t = makeT(words);
  if (numbers.length === 0) return null;
  return (
    <section data-part="number-rows" aria-labelledby="nrow-title" className="mt-6 max-w-3xl border-t border-line pt-4">
      <h2 id="nrow-title" className="m-0 text-base font-semibold text-ink">
        {t("nrow.title")}
      </h2>
      <ul className="m-0 mt-2 flex list-none flex-col p-0">
        {numbers.map((n) => {
          const calls = n.state === "getting_ready" ? "getting" : n.state === "kyc_pending" ? "pending" : n.state === "calls_on" ? "on" : "off";
          // ONE phone rule (planner, 19 Dec 2026): everything follows phone_number_state; "answers" only once a call proved it
          const stateKey = calls === "getting" && n.readyHint ? `phn.calls.getting.${n.readyHint}` : calls === "on" && proven === false ? "phn.calls.checking" : `phn.calls.${calls}`;
          const by = calls === "on" ? (answer?.(n) ?? null) : null;
          const price = typeof n.monthlyPricePaise === "number" ? rupees(n.monthlyPricePaise) : fallbackPrice;
          return (
            <li key={n.number} data-number={n.number} data-state={n.state} className="border-b border-line py-3 last:border-b-0">
              <p className="m-0 text-[17px] font-semibold tabular-nums text-ink">
                {n.display} <small className="text-sm font-normal text-muted">{t(`pick.type.short.${n.type}` as "pick.type.short.mobile")}</small>
              </p>
              <p className="m-0 mt-1 text-[15px] text-ink" data-part="row-state">
                {by && (proven !== false || !by.name) ? t(by.key, { name: by.name ?? "" }) : t(stateKey as "phn.calls.on")}
              </p>
              {/* a number our support stopped renewing (C1's PR-3) is not charged again: no "a month from your credits", no "Renews on"; it says until when it stays on */}
              {n.renews === false ? (
                <p className="m-0 mt-1 text-[15px] text-ink" data-part="row-renew-stopped">
                  {n.paidUntil ? t("nrow.renew_stopped", { date: day(n.paidUntil, locale) }) : t("nrow.renew_stopped.short")}
                </p>
              ) : (
                <p className="m-0 mt-1 text-[15px] text-muted" data-part="row-rent">
                  {t("nrow.price", { price })}
                  {n.paidUntil ? ` · ${t("nrow.renews", { date: day(n.paidUntil, locale) })}` : ""}
                </p>
              )}
            </li>
          );
        })}
      </ul>
      {after}
      {addHref ? (
        <p className="m-0 mt-3">
          <Link href={addHref} prefetch={false} data-part="add-number" className={btnQuiet}>
            {t("nrow.add")}
          </Link>
        </p>
      ) : null}
    </section>
  );
}
