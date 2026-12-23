"use server";

import { MAX_SETUP_TEXT, type ConfirmOutcome, type DraftOutcome } from "@/components/v2/app/setup/onego/logic";
import { LANGS } from "@/i18n/lang";
import { readKnows, type Knows } from "@/lib/api/assistant-knows";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { confirmSetup, draftRefusalOf, draftSetup, exactValue, isSetupField, refusalOf, type Refusal } from "@/lib/api/setup-draft";
import { requireUser } from "@/lib/auth/session";

/**
 * The server actions of "talk once, confirm" (OneGoStart), bound to the workspace by the page: `setupDraftAction.bind(null, tenantId)`. For the Owner and an Admin: the role is read again on every call, and which answers only the Owner may save is
 * the API's rule (403 `forbidden_field`). Answers are closed words, never the API's own text;
 * an expired sign-in is one too (`signed_out`) and never a move to the sign-in page, which would lose what was typed. What the owner wrote goes to the API and nowhere else: nothing here logs it. (A file goes through ./setup-draft/route.ts.)
 */
type Who = { ok: true; token: string } | { ok: false; code: Refusal };

function refused(error: unknown): { ok: false; code: Refusal } {
  return { ok: false, code: error instanceof ApiAuthError ? "signed_out" : refusalOf(error) };
}

async function who(tenantId: string): Promise<Who> {
  if (!isCanonicalUuid(tenantId)) return { ok: false, code: "failed" };
  let token: string;
  try {
    token = (await requireUser()).accessToken;
  } catch {
    return { ok: false, code: "signed_out" }; // (its redirect, held back)
  }
  try {
    const { role } = await fetchTenant(token, tenantId);
    return role === "owner" || role === "admin" ? { ok: true, token } : { ok: false, code: "forbidden" };
  } catch (error) {
    return refused(error);
  }
}

export async function setupDraftAction(tenantId: string, input: { text: string; language: string }): Promise<DraftOutcome> {
  const me = await who(tenantId);
  if (!me.ok) return me;
  const { text } = input;
  if (typeof text !== "string" || text.trim() === "" || text.length > MAX_SETUP_TEXT) return { ok: false, code: "invalid" };
  try {
    const draft = await draftSetup(me.token, tenantId, { kind: "text", text: text.trim(), language: LANGS.find((l) => l === input.language) ?? "en" });
    // nothing usable in it: the owner says it again instead of getting a page with nothing on it
    return draft.answers.length > 0 ? { ok: true, draft } : { ok: false, code: "nothing_found" };
  } catch (error) {
    return error instanceof ApiAuthError ? refused(error) : { ok: false, code: draftRefusalOf(error) };
  }
}

export async function setupConfirmAction(tenantId: string, input: { draftId: string; field: string; value: unknown }): Promise<ConfirmOutcome> {
  const me = await who(tenantId);
  if (!me.ok) return me;
  const { draftId, field } = input;
  if (typeof draftId !== "string" || draftId === "" || !isSetupField(field)) return { ok: false, code: "invalid" };
  const value = exactValue(field, input.value);
  if (value === null) return { ok: false, code: "invalid" };
  let skipped: number | undefined;
  try {
    skipped = (await confirmSetup(me.token, tenantId, { draftId, field, value })).skipped;
  } catch (error) {
    // 404 = this draft id is not one of this person's here: the same way back as an expired one
    return error instanceof ApiRequestError && error.status === 404 ? { ok: false, code: "draft_expired" } : refused(error);
  }
  // it is saved: whatever happens to this read, the answer stays "saved"
  return { ok: true, knows: await readKnows(me.token, tenantId).catch(() => null), ...(skipped ? { skipped } : {}) };
}

export async function setupKnowsAction(tenantId: string): Promise<Knows | null> {
  const me = await who(tenantId);
  if (!me.ok) return null;
  return readKnows(me.token, tenantId).catch(() => null);
}
