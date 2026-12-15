import { makeT, type Words } from "../words";

/**
 * "How paying works" on Billing (owner, 14 Dec 2026: how does a customer pay for the phone number?): three plain lines. Rupees only when credits are added (Cashfree); calls, messages and the business number's monthly
 * fee are then taken from the credits (the number by the monthly rent, NUMBER_RENT); real phone calls need a business number, which our team helps to get; free credit is used first, never refunded, and pays no
 * earlier debt (C1's docs/contracts/promo-codes.md). Server markup; the number's fee is the site's own fact, never typed here.
 * `payable` (the API's checkout_ready; planner, 14 Dec 2026): until payments open it promises nothing about paying: only the calm "payments open soon" and the free-credit line.
 */
export function HowYouPay({ words, numberFee, payable }: { words: Words; numberFee: string; payable: boolean }) {
  const t = makeT(words);
  if (!payable)
    return (
      <section aria-labelledby="pay-how" className="mt-6 max-w-2xl" data-part="how-you-pay" data-payable="no">
        <h2 id="pay-how" className="m-0 text-lg font-bold text-ink">
          {t("payhow.title")}
        </h2>
        <ul className="m-0 mt-2 flex list-disc flex-col gap-1.5 pl-5 text-[15px] text-ink">
          <li>{t("payhow.soon")}</li>
          <li>{t("payhow.free")}</li>
        </ul>
      </section>
    );
  return (
    <section aria-labelledby="pay-how" className="mt-6 max-w-2xl" data-part="how-you-pay">
      <h2 id="pay-how" className="m-0 text-lg font-bold text-ink">
        {t("payhow.title")}
      </h2>
      <ul className="m-0 mt-2 flex list-disc flex-col gap-1.5 pl-5 text-[15px] text-ink">
        <li>{t("payhow.topup")}</li>
        <li>{t("payhow.number", { number: numberFee })}</li>
        <li>{t("payhow.free")}</li>
      </ul>
    </section>
  );
}
