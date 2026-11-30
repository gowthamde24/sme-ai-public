import { permanentRedirect } from "next/navigation";

/**
 * /refund-policy used to show a longer legal draft. There is ONE refund page now: /refunds, with the owner's policy (30 Nov 2026: payments are non-refundable, with four exceptions). The old address leads
 * there, so no link or bookmark breaks.
 */
export default function RefundPolicyPage(): never {
  permanentRedirect("/refunds");
}
