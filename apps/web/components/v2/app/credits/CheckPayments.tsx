import { btnQuiet } from "../ui";
import { makeT, type Words } from "../words";

/** What the tab was opened with after the check (`?check=ok&c=&s=&f=`, `unconfirmed`, `forbidden`); anything else is no result. Numbers are whole and small, or the result is dropped. */
export type CheckResult = { kind: "ok"; checked: number; settled: number; failed: number } | { kind: "unconfirmed" } | { kind: "forbidden" } | null;
const whole = (v: string | undefined): number | null => (v !== undefined && /^\d{1,6}$/.test(v) ? Number(v) : null);
export function checkResultOf(q: { check?: string; c?: string; s?: string; f?: string }): CheckResult {
  if (q.check === "unconfirmed" || q.check === "forbidden") return { kind: q.check };
  const [c, s, f] = [whole(q.c), whole(q.s), whole(q.f)];
  return q.check === "ok" && c !== null && s !== null && f !== null ? { kind: "ok", checked: c, settled: s, failed: f } : null;
}

/**
 * "Check my payments" (Owner; C1 invoice-and-receipt.md `POST /billing/orders/check`): for a payment made but not yet shown. A plain form (no script): the server looks up this workspace's open payments at the payment provider,
 * adds the paid ones to the balance once each, and comes back to this tab with the counts. Pressing again is safe. A failure says a payment MAY have been added (never "nothing was changed").
 */
export function CheckPayments({ words, check, result }: { words: Words; check: () => Promise<void>; result: CheckResult }) {
  const t = makeT(words);
  return (
    <div data-part="check-payments" className="flex flex-col items-start gap-3">
      <p className="m-0 text-[15px] text-muted">{t("cr.check.body")}</p>
      <form action={check}>
        <button type="submit" className={btnQuiet}>
          {t("cr.check.go")}
        </button>
      </form>
      {result?.kind === "ok" ? (
        <p role="status" data-part="check-result" className="m-0 text-[15px] font-semibold text-ink">
          {result.checked === 0 ? t("cr.check.none") : t("cr.check.counts", { c: String(result.checked), s: String(result.settled), f: String(result.failed) })}
        </p>
      ) : null}
      {result?.kind === "unconfirmed" ? (
        <p role="alert" data-part="check-result" className="m-0 text-[15px] font-semibold text-ink">
          {t("cr.check.unconfirmed")}
        </p>
      ) : null}
      {result?.kind === "forbidden" ? (
        <p role="alert" data-part="check-result" className="m-0 text-[15px] font-semibold text-ink">
          {t("cr.err.forbidden")}
        </p>
      ) : null}
    </div>
  );
}
