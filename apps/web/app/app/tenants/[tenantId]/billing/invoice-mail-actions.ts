"use server";

import { redirect } from "next/navigation";

import { ApiAuthError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { emailInvoice, type InvoiceMailReply } from "@/lib/api/credits";
import { requireUser } from "@/lib/auth/session";

/** "E-mail me this invoice": the Owner's and the Admin's (the API checks too); the invoice goes to the signed-in person's own address, never to one typed here. */
export async function emailInvoiceAction(tenantId: string, number: string): Promise<InvoiceMailReply> {
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId)) return { ok: false, error: "missing" };
  try {
    const role = (await fetchTenant(user.accessToken, tenantId)).role;
    if (role !== "owner" && role !== "admin") return { ok: false, error: "forbidden" };
    return await emailInvoice(user.accessToken, tenantId, number);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    return { ok: false, error: "down" };
  }
}
