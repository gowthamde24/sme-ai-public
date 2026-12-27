"use server";

import { revalidatePath } from "next/cache";

import type { Out, TemplatesOut } from "@/components/v2/app/whatsapp/wa-types";
import { appT } from "@/i18n/app";
import { getLang } from "@/i18n/get-lang";
import { isCanonicalUuid } from "@/lib/api/crm";
import { ApiRequestError } from "@/lib/api/client";
import { failureOf } from "@/lib/api/failure";
import { saveTemplate, submitTemplate, submitTemplateDrafts, syncTemplates, type FailedTemplate } from "@/lib/api/whatsapp";
import { submitNewVersions, type NewVersions } from "@/lib/api/new-versions";
import { NEW_TEMPLATE_CATEGORIES, NEW_TEMPLATE_LANGUAGES, bodyProblem, nameProblem, type NewTemplate } from "@/lib/templates/new-template";
import { hasAuthenticator, requireUser } from "@/lib/auth/session";

/**
 * The message templates, what the Owner or an Admin does (C1, 16 Nov): send the drafts to WhatsApp for review (all, or one), and ask what WhatsApp answered. Sending needs the second factor (the API asks: a closed `mfa` word with the way to Security); checking does not. Each answer is the templates as they stand now.
 */
async function runTemplates<T>(tenantId: string, ids: string[], work: (token: string) => Promise<T>, own?: (error: ApiRequestError) => Out<T> | null): Promise<Out<T>> {
  const user = await requireUser();
  const t = appT(await getLang());
  if (!isCanonicalUuid(tenantId) || ids.some((i) => !isCanonicalUuid(i))) return { ok: false, kind: "invalid", error: t("apierr.invalid") };
  try {
    const data = await work(user.accessToken);
    revalidatePath(`/app/tenants/${tenantId}/chats/templates`);
    revalidatePath(`/app/tenants/${tenantId}/settings`);
    return { ok: true, data };
  } catch (error) {
    // WhatsApp refused one template: the API's own sentence ("... WhatsApp says: ...") is shown as it is, never swallowed (C1, 16 Nov)
    if (error instanceof ApiRequestError && error.code === "whatsapp_refused" && error.message.trim() !== "") return { ok: false, kind: "other", error: error.message.trim().slice(0, 500), code: "whatsapp_refused" };
    if (error instanceof ApiRequestError) {
      const said = own?.(error);
      if (said) return said;
    }
    return failureOf(error, t);
  }
}
export async function submitDraftsAction(tenantId: string): Promise<Out<TemplatesOut>> {
  return runTemplates(tenantId, [], async (token) => submitTemplateDrafts(token, tenantId, !(await hasAuthenticator())));
}
/** The new versions of our own messages, only those (27 Dec 2026). Pressing twice sends once: the API sends what WhatsApp has not taken yet. */
export async function submitNewVersionsAction(tenantId: string): Promise<Out<{ submitted: number; failed: FailedTemplate[]; versions: NewVersions }>> {
  return runTemplates(tenantId, [], async (token) => submitNewVersions(token, tenantId, !(await hasAuthenticator())));
}
export async function submitTemplateAction(tenantId: string, templateId: string): Promise<Out<TemplatesOut>> {
  return runTemplates(tenantId, [templateId], async (token) => ({ templates: [await submitTemplate(token, tenantId, templateId, !(await hasAuthenticator()))] }));
}
/** A new template, saved as a draft. The same rules as the form are checked again; a name already used and a template that may no longer be changed are said in plain words. */
export async function createTemplateAction(tenantId: string, input: NewTemplate): Promise<Out<TemplatesOut>> {
  const t = appT(await getLang());
  const language = (NEW_TEMPLATE_LANGUAGES as readonly string[]).includes(input.language);
  const category = (NEW_TEMPLATE_CATEGORIES as readonly string[]).includes(input.category);
  if (!language || !category || nameProblem(input.name, input.language, []) !== null || bodyProblem(input.body) !== null) return { ok: false, kind: "invalid", error: t("apierr.invalid") };
  const out = await runTemplates(tenantId, [input.id], async (token) => ({ templates: [await saveTemplate(token, tenantId, { ...input, body: input.body.trim() })] }), (error) =>
    error.status === 409 ? { ok: false, kind: "other", error: t(error.code === "whatsapp_template_state" ? "wa.tpl.new.err.state" : "wa.tpl.new.err.name_used"), code: error.code === "whatsapp_template_state" ? "template_state" : "name_used" } : null,
  );
  return out;
}
export async function syncTemplatesAction(tenantId: string): Promise<Out<TemplatesOut>> {
  return runTemplates(tenantId, [], (token) => syncTemplates(token, tenantId));
}
