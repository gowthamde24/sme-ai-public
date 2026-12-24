import type { FailedTemplate, RenamedTemplate, Template, Thread, WhatsappAccount } from "@/lib/api/whatsapp";

import type { Failed } from "../cc/kit";

export type Out<T> = { ok: true; data: T } | Failed;
export interface AccountActions {
  save: (f: { wabaId: string; phoneNumberId: string; displayPhone: string; coexistence: boolean; tokenRef: string }) => Promise<Out<WhatsappAccount>>;
  activate: () => Promise<Out<WhatsappAccount>>;
  disable: () => Promise<Out<WhatsappAccount>>;
  /** Disconnect: off and out of the account's webhooks; optional so a screen drawn without it shows no such button. */
  disconnect?: () => Promise<Out<WhatsappAccount>>;
}
/** What a reply came to: the outbox's own state and closed reason (the policy decides; the screen only says it). */
export interface ReplyResult {
  status: string;
  reason: string;
  /** when a queued message goes out (quiet hours: the morning); absent from older answers */
  scheduledFor?: string | null;
  /** WhatsApp's failure word of a failed message */
  failure?: string | null;
  /** one press: `mfa` = the approve needs the second step (the message waits); `unconfirmed` = the answer was lost and the message could not be read again */
  note?: "mfa" | "unconfirmed" | "window_closed" | null;
}
export interface ChatActions {
  reply: (messageId: string, text: string, language: string) => Promise<Out<ReplyResult>>;
  approve: (messageId: string) => Promise<Out<ReplyResult>>;
  reject: (messageId: string) => Promise<Out<ReplyResult>>;
  refresh: () => Promise<Out<Thread>>;
  markRead: () => Promise<Out<null>>;
}
/** What a template action answers: the templates as they stand now (the rows are drawn from them), and the counts the API gave. */
export interface TemplatesOut {
  templates: Template[];
  submitted?: number;
  refused?: number;
  /** The drafts WhatsApp did not accept, each with its reason (never silent). */
  failed?: FailedTemplate[];
  /** The drafts sent under a new name because WhatsApp already held the old one. */
  renamed?: RenamedTemplate[];
  changed?: number;
}
export interface TemplateActions {
  submitDrafts: () => Promise<Out<TemplatesOut>>;
  submitOne: (templateId: string) => Promise<Out<TemplatesOut>>;
  /** Save a new template as a draft (the form "New template"). Absent = no form. */
  create?: (input: import("@/lib/templates/new-template").NewTemplate) => Promise<Out<TemplatesOut>>;
  sync: () => Promise<Out<TemplatesOut>>;
}
/** What became of one reply: `none` = it was never saved. */
export type ReplyState = "none" | "queued" | "needs_approval" | "sent" | "blocked" | "failed";
