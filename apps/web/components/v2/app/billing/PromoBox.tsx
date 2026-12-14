import { type PromoAnswer, promoKey } from "@/lib/billing/promo";

import { btnMain, fieldInput, fieldLabel } from "../ui";
import { makeT, type Words } from "../words";

/**
 * "Have a code?" on Billing (owner, 14 Dec 2026): folded until clicked (a native <details>, no script); the Owner types the code and presses Add the credit (a plain server-action form). After it, one sentence says what
 * happened, in the app's language: the free credit added, or why not (expired, used up, not for this business...; the closed reasons of C1's promo route, never the API's own words). Customers never see a list of codes.
 */
export function PromoBox({ words, action, answer, credit }: { words: Words; action: (formData: FormData) => Promise<void>; answer: PromoAnswer | null; credit: string }) {
  const t = makeT(words);
  const good = answer === "ok" || answer === "again";
  return (
    <details id="promo" className="mt-6 max-w-xl rounded-xl border border-line bg-surface p-4" data-part="promo-box" open={answer !== null || undefined}>
      <summary className="flex min-h-11 cursor-pointer items-center text-base font-semibold text-brand-text">{t("promo.ask")}</summary>
      {answer ? (
        <p role="status" className={`mt-2 text-base font-semibold ${good ? "text-green-text" : "text-red-text"}`} data-part="promo-answer" data-answer={answer}>
          {t(promoKey(answer), { credit: credit || "" })}
        </p>
      ) : null}
      {answer === "ok" ? null : (
        <form action={action} className="mt-3 flex flex-wrap items-end gap-3">
          <label className="flex min-w-0 flex-1 flex-col">
            <span className={fieldLabel}>{t("promo.label")}</span>
            <input name="code" className={fieldInput} required maxLength={24} autoComplete="off" autoCapitalize="characters" spellCheck={false} />
          </label>
          <button type="submit" className={btnMain}>
            {t("promo.go")}
          </button>
        </form>
      )}
    </details>
  );
}
