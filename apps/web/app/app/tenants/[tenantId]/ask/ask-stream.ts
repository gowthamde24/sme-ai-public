import { ERROR_CODES, type AskEvent } from "@/components/v2/app/today/ask/ask-types";
import type { Target } from "@/lib/api/assistant";
import type { ApiRequestError } from "@/lib/api/client";
import type { TurnEvent } from "@/lib/api/turns";
import type { VoiceAssistantEvent } from "@/lib/api/voice";

/** What one answer may carry to the browser. The box keeps the same limits; keeping them here too bounds the lookups a single answer can cause. */
export const MAX_SOURCES = 8;
export const MAX_DRAFTS = 5;

/** The enquiry a quote belongs to (a quote has no page of its own), or null when it cannot be read. */
export type QuoteLookup = (quoteId: string) => Promise<string | null>;

/**
 * The page of THIS workspace that a `target` ({type, id} from the Agent OWL) opens. The path is built here from a type the API cannot invent (the parser accepts only these eight) and
 * an id that is a canonical uuid: no part of it is text from the answer. A quote opens the enquiry it belongs to; when that cannot be found it opens the list of quotes.
 */
export async function pathFor(target: Target | null, base: string, enquiryOfQuote: QuoteLookup): Promise<string | null> {
  if (target === null) return null;
  switch (target.type) {
    case "order":
      return `${base}/orders/${target.id}`;
    case "lead":
      return `${base}/leads/${target.id}`;
    case "enquiry":
      return `${base}/enquiries/${target.id}`;
    case "quote": {
      const enquiry = await enquiryOfQuote(target.id);
      return enquiry ? `${base}/enquiries/${enquiry}?quote=${target.id}` : `${base}/quotes`;
    }
    case "outbox_message":
    case "call_request":
      return `${base}#needs-you`; // decided on Today itself (job AU): the link goes to the list of what needs the person
    case "store_visit":
      return `${base}/visits?visit=${target.id}`; // the Visits page opens on the day of that visit (job AV)
    case "catalogue_item":
      return `${base}/catalogue/${target.id}`; // the saree's page (job BC)
  }
}

/** A code the box has a fixed sentence for, or nothing: the API's own sentence is English and is never passed on. */
export function knownCode(code: string): string | undefined {
  return (ERROR_CODES as readonly string[]).includes(code) ? code : undefined;
}

/** The same, telling a paying workspace's daily AI cap apart (C1, 14 Dec 2026: `payer: true` on `ai_paused_until`): the calm payer sentence. */
export const refusalCode = (code: string, payer: boolean): string | undefined => (code === "ai_paused_until" && payer ? "ai_paused_payer" : knownCode(code));

/** The API's refusal of a RECORDING as a code the box has a sentence for (job BF). The API's own sentences are English and are never passed on. */
export function voiceErrorCode(error: ApiRequestError): string | undefined {
  if (error.status === 403) return "forbidden";
  switch (error.code) {
    case "audio_too_long":
    case "audio_too_large":
      return "voice_too_long";
    case "audio_too_short":
      return "voice_too_short";
    case "no_speech":
      return "voice_no_speech";
    case "voice_unavailable":
    case "speech_unavailable":
      return "voice_unavailable";
    case "api_unreachable":
      return "network";
    case "voice_failed":
    case "voice_timeout":
    case "audio_unsupported":
    case "audio_unreadable":
    case "language_unsupported":
    case "validation_error":
      return "voice_failed";
    default:
      return refusalCode(error.code, error.extra?.payer === true);
  }
}

/**
 * The Agent OWL's events (Job AG) as the Ask box's events: a `target` becomes a path inside the workspace, the fields the box does not draw (`status`, `kind` of a source, the chat's ids)
 * are dropped, the number of sources and drafts is capped, and an error keeps only its code if the box knows it. Anything thrown while reading the stream ends the answer with an error event,
 * so the browser always gets a last word and never a half-open answer.
 */
export async function* toAskEvents(
  events: AsyncIterable<VoiceAssistantEvent | TurnEvent>,
  base: string,
  enquiryOfQuote: QuoteLookup,
  options: { voice?: boolean; /** The words for a Lead Finder search that names people (`individuals_not_allowed`, C1 5 Nov) from the API's own sentence: the route keeps it when it is in the person's language, else gives ours. */ individuals?: (message: string) => string } = {},
): AsyncGenerator<AskEvent> {
  try {
    yield* readAskEvents(events, base, enquiryOfQuote, options);
  } catch (error) {
    // the same refusal as a plain answer of the API (a 422 before the stream began): the sentence, no card
    const e = error as { code?: unknown; message?: unknown } | null;
    if (!options.individuals || e?.code !== "individuals_not_allowed") throw error;
    yield { type: "text", delta: options.individuals(typeof e.message === "string" ? e.message : "") };
    yield { type: "done" };
  }
}

async function* readAskEvents(events: AsyncIterable<VoiceAssistantEvent | TurnEvent>, base: string, enquiryOfQuote: QuoteLookup, options: { voice?: boolean; individuals?: (message: string) => string }): AsyncGenerator<AskEvent> {
  let sources = 0;
  // the words of this turn so far: a `clarify` that repeats what was already said as text is not said twice ("…say?What should…say?", owner test 14 Nov)
  let said = "";
  let clarified = "";
  let late = "";
  let drafts = 0;
  let steps = 0;
  let finished = false;
  for await (const e of events) {
    if (finished && e.type !== "audio" && e.type !== "audio_error") continue; // voice: after `done` only the spoken answer may still come
    switch (e.type) {
      case "step":
        if (!steps++) yield { type: "step" }; // one is enough to open the stream; the rest only keep the line warm on the API side
        break;
      case "transcript":
        yield { type: "heard", text: e.text.slice(0, 4000) };
        break;
      case "audio":
        yield { type: "audio", contentType: e.contentType, data: e.data };
        break;
      case "audio_error":
        yield { type: "audio_error", code: e.code };
        break;
      case "text":
        // the question already came as a `clarify` and the same words follow as text: keep only the first copy
        if (clarified !== "") {
          late += e.delta;
          if (clarified.startsWith(late.trim())) break;
          clarified = "";
          const held = late;
          late = "";
          said += held;
          yield { type: "text", delta: held };
          break;
        }
        said += e.delta;
        yield { type: "text", delta: e.delta };
        break;
      case "source":
        // a saree has no `target` from the API: its page is built from the source's own id (a canonical uuid, checked by the parser), never from text
        if (sources++ < MAX_SOURCES) yield { type: "source", label: e.label, href: e.target ? await pathFor(e.target, base, enquiryOfQuote) : e.kind === "catalogue_item" ? `${base}/catalogue/${e.id}` : null };
        break;
      case "draft":
        if (drafts++ < MAX_DRAFTS)
          yield { type: "draft", id: e.id, kind: e.kind, title: e.title, summary: e.summary, href: await pathFor(e.target, base, enquiryOfQuote), language: e.language, gloss: e.gloss_en, machine: e.machine_draft };
        break;
      case "intent":
        break; // what the router decided is for the API's own logs: the box shows nothing for it
      case "confirm_action":
        yield { type: "confirm_action", action: e.action };
        break;
      case "chain":
        if (e.remaining.length > 0) yield { type: "chain", remaining: e.remaining };
        break;
      case "work_card":
        yield { type: "work_card", card: e.card }; // read strictly in the browser (parseWorkCard), with this workspace's base for its links
        break;
      case "lead_finder":
        yield { type: "lead_finder", card: e.card }; // already read by the SearchOut reader (lib/api/lead-finder-card.ts); its links are built by the card itself from the workspace's own address
        break;
      case "clarify": {
        // one short question is simply the assistant's message; the next message answers it in the same conversation. When the text already said it, nothing more is added.
        const q = e.question.trim();
        if (q !== "" && said.includes(q)) break;
        clarified = q;
        said += e.question;
        yield { type: "text", delta: e.question };
        break;
      }
      case "error":
        if (e.code === "individuals_not_allowed" && options.individuals) {
          // a search for parents or families (C1, 5 Nov): the polite sentence is the reply, and no card is drawn (no search was planned)
          yield { type: "text", delta: options.individuals(e.message) };
          yield { type: "done" };
          return;
        }
        yield { type: "error", code: refusalCode(e.code, e.payer === true) };
        return;
      case "done":
        yield { type: "done", conversationId: e.conversation_id, ...(e.kind === "answer" || e.kind === "confirm_action" || e.kind === "clarify" ? { kind: e.kind } : {}) };
        if (!options.voice) return;
        finished = true; // the API speaks AFTER it has said `done`: go on reading for the audio
        break;
    }
  }
  if (!finished) yield { type: "error" }; // the stream ended with neither `done` nor `error`: the answer is not known to be whole
}
