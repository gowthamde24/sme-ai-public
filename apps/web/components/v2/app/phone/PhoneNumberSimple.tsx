import type { RowAnswer } from "@/lib/employees/copy";
import { callsPaused, type OwnNumber } from "@/lib/phone-picker/types";

import { makeT, type Words } from "../words";
import { KycPendingNotice } from "./KycPendingNotice";
import { cardBox } from "../Card";
import { ADDRESSES } from "@/lib/site/business";
import { btnMainLink } from "../ui";

/**
 * The Phone numbers page where there is no picker (owner, 29 Nov 2026: the numbers come from VoiceLink only; no registration, no city to pick, no number to give back): the number the assistant answers, what type it is and
 * whether calls are on, as three open rows; or ONE line, "We set up your number for you." The words come from the string store (`phn.`); the number is shown as `+91 XXXXX XXXXX` and never with a price.
 */
export function PhoneNumberSimple({ words, own, verifyHref, unread = false, proven, answer }: { /** who answers when that is not "your assistant" (a paused business, another AI employee) */ answer?: (n: OwnNumber) => RowAnswer; words: Words; own: OwnNumber | null; verifyHref?: string; unread?: boolean; /** phone_number_state is "ready"; false = on but not proven yet; undefined = an older API */ proven?: boolean }) {
  const t = makeT(words);
  // the number could not be read just now: say so, never "No phone number yet" (the line may be there)
  if (!own && unread) {
    return (
      <div data-part="phone-unread" role="status" className={`${cardBox} m-0 mt-5 flex max-w-2xl flex-col gap-3`}>
        <p className="m-0 text-[20px] font-semibold text-ink">{t("phn.unread.title")}</p>
        <p className="m-0 text-[17px] text-ink">{t("phn.unread")}</p>
      </div>
    );
  }
  if (!own) {
    return (
      <div data-part="phone-setup" className={`${cardBox} m-0 mt-5 flex max-w-2xl flex-col gap-3`}>
        <p className="m-0 text-[20px] font-semibold text-ink">{t("phn.none.title")}</p>
        <p className="m-0 text-[17px] text-ink">{t("phn.setup")}</p>
        <div>
          <a className={btnMainLink} href={`mailto:${ADDRESSES.hello}?subject=${encodeURIComponent(t("phn.ask.subject"))}`}>
            {t("phn.ask")}
          </a>
        </div>
      </div>
    );
  }
  const calls = own.state === "getting_ready" ? "getting" : own.state === "kyc_pending" ? "pending" : own.state === "calls_on" ? "on" : "off";
  // while it is getting ready, say why (C1, 18 Dec 2026): the phone network can take hours, so never "about a minute" and never "ready" before a working call proved it
  // C1's #1709: the API's `takes_real_calls: false` while the business is checked = "calls are paused" (missing = the words as they were)
  const callsKey = callsPaused(own) ? "pick.paused" : calls === "getting" && own.readyHint ? `phn.calls.getting.${own.readyHint}` : calls === "on" && proven === false ? "phn.calls.checking" : `phn.calls.${calls}`;
  const by = calls === "on" ? (answer?.(own) ?? null) : null;
  return (
    <>
    {own.state === "kyc_pending" && verifyHref ? (
      <div className="mt-5 max-w-2xl">
        <KycPendingNotice words={words} verifyHref={verifyHref} />
      </div>
    ) : null}
    <dl data-part="phone-own" className={`${cardBox} m-0 mt-5 flex max-w-2xl flex-col`}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-line pb-4">
        <dt className="text-[15px] text-muted">{t("phn.number")}</dt>
        <dd className="m-0 text-[22px] font-semibold tabular-nums text-ink" data-part="my-number">
          {own.display}
        </dd>
      </div>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-line py-4">
        <dt className="text-[15px] text-muted">{t("phn.type")}</dt>
        <dd className="m-0 text-[17px] font-semibold text-ink" data-part="number-type">
          {t(`pick.type.short.${own.type}` as "pick.type.short.mobile")}
        </dd>
      </div>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 pt-4">
        <dt className="text-[15px] text-muted">{t("phn.calls")}</dt>
        <dd className="m-0 text-[17px] font-semibold text-ink" data-part="calls-state" data-calls={calls} data-hint={calls === "getting" ? (own.readyHint ?? undefined) : undefined}>
          {by && (proven !== false || !by.name) ? t(by.key, { name: by.name ?? "" }) : t(callsKey as "phn.calls.on")}
        </dd>
      </div>
    </dl>
    </>
  );
}
