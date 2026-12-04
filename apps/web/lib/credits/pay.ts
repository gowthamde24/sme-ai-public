import type { Paid, payOrder } from "./checkout";

/** Opens the payment provider's window (lib/credits/checkout.ts), which is loaded only when somebody pays: the Billing page does not carry it. If it cannot be loaded, that is a window that did not pay (the server is still asked, as for any other). */
export const openPayment = (order: Parameters<typeof payOrder>[0]): Promise<Paid> =>
  import("./checkout").then((m) => m.payOrder(order)).catch(() => ({ ok: false as const, reason: "failed" as const }));
