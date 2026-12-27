"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { correctCall, getCall } from "@/lib/api/calls";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid, updateContactName } from "@/lib/api/crm";
import { fetchLeadContactId } from "@/lib/api/lead-contact";
import { requireUser } from "@/lib/auth/session";
import { mayEditName } from "@/lib/names/may-edit";
import { nameProblem, tidyName, type EditNameResult } from "@/lib/names/edit-name";

/**
 * "Edit name" (owner, 27 Dec 2026). A saved person: their contact's name (`PATCH /contacts/{id}`), which every screen, the next message and the next call read. A call whose caller is not saved: the correction of that call
 * (`POST /calls/{id}/correction`), added to what was corrected on it before. The workspace and the row are the ones the page bound; the role is checked here and again by the API. The name is never logged.
 */
async function change(tenantId: string, rowId: string, raw: unknown, write: (token: string, name: string) => Promise<void>): Promise<EditNameResult> {
  if (!isCanonicalUuid(tenantId) || !isCanonicalUuid(rowId)) return { ok: false, error: "gone" };
  const name = tidyName(typeof raw === "string" ? raw : "");
  const problem = nameProblem(name);
  if (problem) return { ok: false, error: problem };
  const user = await requireUser();
  try {
    if (!mayEditName((await fetchTenant(user.accessToken, tenantId)).role)) return { ok: false, error: "forbidden" };
    await write(user.accessToken, name);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    const status = error instanceof ApiRequestError ? error.status : 0;
    return { ok: false, error: status === 403 ? "forbidden" : status === 404 || status === 409 ? "gone" : "down" };
  }
  revalidatePath(`/app/tenants/${tenantId}`, "layout"); // the lists, the chats, Today, the Outbox and the visits all show this name
  return { ok: true };
}

export async function editContactNameAction(tenantId: string, contactId: string, name: string): Promise<EditNameResult> {
  return change(tenantId, contactId, name, (token, clean) => updateContactName(token, tenantId, contactId, clean));
}

export async function editCallerNameAction(tenantId: string, callId: string, name: string): Promise<EditNameResult> {
  return change(tenantId, callId, name, async (token, clean) => {
    const call = await getCall(token, tenantId, callId);
    const contactId = call.contactId ?? (call.leadId ? await fetchLeadContactId(token, tenantId, call.leadId) : null);
    if (contactId) await updateContactName(token, tenantId, contactId, clean);
    else await correctCall(token, tenantId, callId, { captured: { ...call.correction?.captured, name: clean } }); // the API replaces the corrected facts as a whole: the earlier ones go along
  });
}
