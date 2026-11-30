"use client";

import dynamic from "next/dynamic";

/** Business billing details as a chunk of its own: only the Billing details tab draws it (Owner, Admin), and the route-JS budget counts the first load of Billing. */
export const BillingAddressForm = dynamic(() => import("./BillingAddressForm").then((m) => m.BillingAddressForm));
