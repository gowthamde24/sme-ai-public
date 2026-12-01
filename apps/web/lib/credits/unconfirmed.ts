import type { StartFail } from "@/lib/api/credits";

/**
 * A payment the server has not confirmed (billing-cashfree.md: 402 = "not paid yet", try again in a few seconds; the signed webhook may settle it first). Asking again is safe: nothing is paid twice.
 * `hold` = do not offer to pay again: the money may have gone. It is set whenever the provider's window said "paid", and whenever the server could not be asked at all, or could not ask the provider (`unchecked`). Only the server answering "no payment seen" after a window that did NOT say
 * "paid" lets the owner pay again. Nothing here ever says "nothing was charged": until the server says so it is not known.
 */
export type Unconfirmed = { readonly line: "cr.pay.notyet" | "cr.pay.nopay" | "cr.pay.unknown" | "cr.pay.mfa"; readonly hold: boolean };
export function unconfirmed(error: StartFail["error"], providerSaidPaid: boolean): Unconfirmed {
  if (error === "not_verified") return providerSaidPaid ? { line: "cr.pay.notyet", hold: true } : { line: "cr.pay.nopay", hold: false };
  return { line: error === "mfa" ? "cr.pay.mfa" : "cr.pay.unknown", hold: true };
}
