/**
 * The optional "Mobile for the payment page" in Add credits (C1's #1494, 16 Dec 2026): the payer's own Indian mobile, passed to the payment page so it can fill it in. The API passes it on and never stores or logs it; the
 * web keeps it only in the open dialog. The same rule as the API's Cashfree buyer (app/billing/cashfree.py `_MOBILE`): spaces and dashes ignored, an optional +91, 91 or 0, then 10 digits starting 6 to 9.
 *
 * Returns "" for an empty field (nothing is sent; the payment page shows our own placeholder number), the 10 digits for a good number, or null for anything else (the dialog says so and pays nothing).
 */
export function payerPhone(raw: unknown): string | null {
  if (raw === undefined || raw === null) return "";
  if (typeof raw !== "string" || raw.length > 20) return null;
  const v = raw.replace(/[\s-]/g, "");
  if (v === "") return "";
  const m = /^(?:\+91|91|0)?([6-9]\d{9})$/.exec(v);
  return m ? m[1] : null;
}
