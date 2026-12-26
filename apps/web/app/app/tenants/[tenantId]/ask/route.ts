import { type NextRequest } from "next/server";

import { sendAssistantMessage } from "@/lib/api/assistant";
import { REPLY_LANGUAGES, sendTurn, type ReplyLanguage } from "@/lib/api/turns";
import { browserVoice } from "@/lib/screens/flag";
import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { fetchQuote } from "@/lib/api/quotes";
import { requireUser } from "@/lib/auth/session";

import { fromThisSite, ndjsonResponse } from "./ask-response";
import { refusalCode, toAskEvents, type QuoteLookup } from "./ask-stream";
import { appT } from "@/i18n/app";
import { getLang } from "@/i18n/get-lang";
import { politeSentence } from "@/lib/lead-finder/types";

export const dynamic = "force-dynamic";

const MAX_BODY = 20_000;

/**
 * "Ask your team": the box on Today posts the person's question here; this route asks the Agent OWL (Job AG) with the person's OWN token, which the browser never holds, and passes the answer
 * on as one JSON event per line in the box's shape (ask-types.ts), with every `target` already turned into a path inside this workspace. Nothing is decided here: the API checks the person's
 * role, the kill switches and the daily cost cap, and the Agent OWL only reads and leaves drafts. A refusal arrives as one `error` event with a code the box has a sentence for.
 */
/**
 * The conversation endpoint when the API has it (`POST /assistant/turns`); an API that does not have it yet (404 or 405 before anything was said) answers the same question through the written Ask (`POST /assistant/messages`, which keeps working): the box never stops answering
 * because the two sides are deployed a few minutes apart. Anything else, or a failure after the answer began, is passed on as it is.
 */
async function* turnOrMessage(token: string, tenantId: string, input: { messageId: string; conversationId: string | null; text: string; language?: ReplyLanguage | null; attachmentIds?: string[]; employeeId?: string }) {
  let began = false;
  try {
    for await (const event of sendTurn(token, tenantId, input)) {
      began = true;
      yield event;
    }
    return;
  } catch (error) {
    if (began || input.employeeId || !(error instanceof ApiRequestError && (error.status === 404 || error.status === 405))) throw error;
  }
  yield* sendAssistantMessage(token, tenantId, { messageId: input.messageId, conversationId: input.conversationId ?? undefined, text: input.text });
}

export async function POST(request: NextRequest, { params }: { params: Promise<{ tenantId: string }> }) {
  const { tenantId } = await params;
  if (!isCanonicalUuid(tenantId)) return new Response("Not found", { status: 404 });
  if (!fromThisSite(request)) return new Response("Forbidden", { status: 403 });

  let user;
  try {
    user = await requireUser();
  } catch {
    return new Response("Unauthorized", { status: 401 }); // requireUser redirects to sign-in; a fetch needs a plain answer
  }

  const raw = await request.text();
  let body: unknown;
  try {
    body = raw.length <= MAX_BODY ? JSON.parse(raw) : null;
  } catch {
    body = null;
  }
  const b = typeof body === "object" && body !== null ? (body as Record<string, unknown>) : null;
  const text = typeof b?.text === "string" ? b.text.trim() : "";
  const messageId = b?.messageId;
  const conversationId = b?.conversationId;
  const language: ReplyLanguage | null = typeof b?.language === "string" && (REPLY_LANGUAGES as readonly string[]).includes(b.language) ? (b.language as ReplyLanguage) : null; // the pill; anything else is ignored
  // the files that go with the message (the assistant does the work; C1's contract, docs/contracts/assistant-tools.md): upload ids only, at most 5, each a canonical uuid; anything else is dropped
  const attachmentIds = Array.isArray(b?.attachmentIds) ? b.attachmentIds.filter((x): x is string => typeof x === "string" && isCanonicalUuid(x)).slice(0, 5) : [];
  // said on the page of one AI employee: the API changes that one (it checks that the id is this workspace's own); an id that is not one is dropped with the whole request, never sent on as "nobody"
  const employeeId = b?.employeeId;
  if (employeeId !== undefined && employeeId !== null && (typeof employeeId !== "string" || !isCanonicalUuid(employeeId))) return new Response("Bad request", { status: 400 });
  if (!b || text.length < 1 || text.length > 4000 || typeof messageId !== "string" || !isCanonicalUuid(messageId) || (conversationId !== undefined && conversationId !== null && (typeof conversationId !== "string" || !isCanonicalUuid(conversationId)))) {
    return new Response("Bad request", { status: 400 });
  }

  const base = `/app/tenants/${tenantId}`;
  const enquiries = new Map<string, string | null>();
  const enquiryOfQuote: QuoteLookup = async (id) => {
    if (!enquiries.has(id)) {
      try {
        enquiries.set(id, (await fetchQuote(user.accessToken, tenantId, id)).enquiry_id);
      } catch (error) {
        if (error instanceof ApiAuthError) throw error;
        enquiries.set(id, null);
      }
    }
    return enquiries.get(id) ?? null;
  };

  // where the conversation panel is on (BROWSER_VOICE) the ONE conversation endpoint decides what the message is (answer, plan to confirm, one question); otherwise the written Ask as before
  const events = browserVoice() || typeof employeeId === "string" // (the older endpoint knows no employee)
    ? toAskEvents(turnOrMessage(user.accessToken, tenantId, { messageId, conversationId: typeof conversationId === "string" ? conversationId : null, text, ...(typeof employeeId === "string" ? { employeeId } : {}), ...(language ? { language } : {}), ...(attachmentIds.length > 0 ? { attachmentIds } : {}) }), base, enquiryOfQuote, { individuals: await individualsWords(language) })
    : toAskEvents(sendAssistantMessage(user.accessToken, tenantId, { messageId, conversationId: typeof conversationId === "string" ? conversationId : undefined, text }), base, enquiryOfQuote);
  return ndjsonResponse(events, (error) => (error instanceof ApiRequestError ? (error.status === 403 ? "forbidden" : refusalCode(error.code, error.extra?.payer === true)) : undefined));
}

/** The reply to a Lead Finder search that names people (C1 #319: 422 `individuals_not_allowed`, any business type): the API's polite sentence as it is; ours (in the chat's language, else the person's) only when it gave none. */
async function individualsWords(pill: ReplyLanguage | null): Promise<(message: string) => string> {
  const app = await getLang();
  const lang = pill && pill !== "auto" ? pill : app;
  const ours = appT((["en", "te", "hi", "kn"] as const).find((l) => l === lang) ?? app)("lf.err.individuals");
  return (message) => politeSentence(message) ?? ours;
}
