import type { ReplyResult } from "../../whatsapp/wa-types";
import { indiaClock } from "../../today/time";
import type { makeT, Words } from "../../words";

/**
 * The one sentence a person sees after pressing Send in a chat: the outbox's real state (review of #1716, 23 Dec). Sent; queued (with the time when it waits for the morning: the planner's quiet-hours decision); waiting for an OK; not sent (why);
 * failed (WhatsApp's reason); and the two one-press notes: the second step is needed, or the answer was lost and the state could not be read ("check the chat before sending again", never "waiting"). `now` comes in (the moment of the answer by default).
 */
export function replyWords(r: ReplyResult, t: ReturnType<typeof makeT>, words: Words, now: number = Date.now()): string {
  if (r.note === "unconfirmed") return t("chats6.said.unconfirmed");
  if (r.status === "sent") return t("wa.said.sent");
  if (r.status === "failed") return words[`outbox.failure.${r.failure ?? "other"}`] ?? words["outbox.failure.other"] ?? t("wa.derr.other_error"); // WhatsApp's reason is the whole sentence
  if (r.status === "queued") {
    const at = r.scheduledFor ? Date.parse(r.scheduledFor) : Number.NaN;
    if (!Number.isNaN(at) && at > now + 60_000) return t("chats6.said.at", { time: indiaClock(r.scheduledFor as string) });
    return t(r.reason === "quiet_hours" ? "wa.said.held" : "wa.said.queued");
  }
  if (r.status === "needs_approval") return r.note === "mfa" ? t("chats6.said.mfa") : t("wa.said.waiting");
  return t("wa.said.blocked", { why: words[`outbox.reason.${r.reason}`] ?? t("wa.derr.other_error") });
}
