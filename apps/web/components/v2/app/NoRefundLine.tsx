import { makeT, type Words } from "./words";

/** Under every button that pays (owner's refund policy, 30 Nov 2026): the rule and the way to read it BEFORE paying. A new tab, so the payment on the screen is not lost. */
export function NoRefundLine({ words, className = "" }: { words?: Words; className?: string }) {
  const t = makeT(words);
  return (
    <p data-part="no-refund" className={`m-0 text-sm text-muted ${className}`}>
      {t("pay.norefund")}{" "}
      <a href="/refunds" target="_blank" rel="noopener" className="font-semibold text-ink underline underline-offset-2">
        {t("pay.norefund.link")}
      </a>
    </p>
  );
}
