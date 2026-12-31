import { cache } from "react";

import { getBillingAccess } from "@/lib/api/billing-access";

/** The billing-access answer (its `demo` word) read ONCE per request: the menu row, the back words, the hub, the form and the check page all ask, and they share the one answer. A failed read is the same failure for all of them. */
export const billingAccessOnce = cache((accessToken: string, tenantId: string) => getBillingAccess(accessToken, tenantId));

/**
 * "Messages to parents" for a school (30 Dec 2026; docs/contracts/school-messages.md), per business. SCHOOL_MESSAGES_SCREENS: unset = off (the older Announcements pages for everybody); `demo` = ONLY for a business the API says is a demo business (`GET /billing/access` carries `demo: true`); `1` (or `mock`) = for everybody (later, when sending to real parents works). If `demo` cannot be read, the older pages: a real school is never given a form that cannot send. SERVER ONLY.
 */
export type SchoolMessagesMode = "off" | "demo" | "on";
export const schoolMessagesMode = (value: string | undefined = process.env.SCHOOL_MESSAGES_SCREENS): SchoolMessagesMode => (value === "demo" ? "demo" : value === "1" || value === "mock" ? "on" : "off");

/** Whether THIS business gets the new screens. Reads the demo word only in `demo` mode. */
export async function schoolMessagesEnabled(accessToken: string, tenantId: string, value?: string | undefined): Promise<boolean> {
  const mode = schoolMessagesMode(arguments.length >= 3 ? value : process.env.SCHOOL_MESSAGES_SCREENS);
  if (mode === "on") return true;
  if (mode === "off") return false;
  return billingAccessOnce(accessToken, tenantId).then((a) => a.demo === true).catch(() => false);
}
