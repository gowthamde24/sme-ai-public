"use client";

import dynamic from "next/dynamic";

/** "Your numbers" on Billing, loaded as its OWN chunk only when it is drawn (31 Dec 2026): with NUMBER_RENEW_NOW off Billing never draws it, so its first load does not carry the card (a dynamic `import()` in the page itself still listed its client parts). */
export const NumberRenewalsLazy = dynamic(() => import("./NumberRenewals").then((m) => m.NumberRenewals));
