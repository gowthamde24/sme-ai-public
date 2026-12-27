import { Check } from "lucide-react";
import Link from "next/link";

import { cardBox } from "../Card";
import { btnMainLink } from "../ui";
import { makeT, type Words } from "../words";

/** A business without a number: ONE friendly start (owner, 27 Dec 2026): what it gets, the price, one button to the steps (which stay as they are; nothing is bought before the last one). Only the Owner can take a number. */
export function NumberStart({ words, price, href, owner, steps }: { words: Words; price: string; href: string; owner: boolean; /** the four steps with the verification come next */ steps: boolean }) {
  const t = makeT(words);
  return (
    <section data-part="no-number" aria-labelledby="start-title" className={cardBox}>
      <h2 id="start-title" className="m-0 font-display text-xl font-extrabold leading-snug text-ink">
        {t("pick.buy.title")}
      </h2>
      <p className="m-0 mt-2 max-w-2xl text-[15px] text-muted">{t("phone.none.body")}</p>
      <ul className="m-0 mt-4 flex list-none flex-col gap-2 p-0 text-base text-ink">
        {["nrow.start.answers", "nrow.start.line"].map((k) => (
          <li key={k} className="flex items-start gap-2.5">
            <Check aria-hidden="true" className="mt-1 size-4 shrink-0 text-green-text" strokeWidth={2.6} />
            <span className="min-w-0">{t(k)}</span>
          </li>
        ))}
      </ul>
      <p data-part="start-price" className="m-0 mt-4 text-lg font-semibold text-ink">
        {t("nrow.price", { price })}
      </p>
      {owner ? (
        <>
          <p className="m-0 mt-4">
            <Link href={href} prefetch={false} data-part="start-go" className={btnMainLink}>
              {t("nrow.start.go")}
            </Link>
          </p>
          {steps ? <p className="m-0 mt-3 text-sm text-muted">{t("pick.buy.sub")}</p> : null}
        </>
      ) : (
        <p data-part="start-owner" className="m-0 mt-4 text-[15px] text-ink">
          {t("pick.err.forbidden")}
        </p>
      )}
    </section>
  );
}
