import { apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { parseFailedTemplate, type FailedTemplate } from "./whatsapp";
import { bad, int, list, oneOf, optStr, readRows, rec, str, word } from "./shape";

/**
 * New words for messages the business already uses (27 Dec 2026): `GET /whatsapp/templates/new-versions` and `POST .../new-versions/submit`. An approved message is never edited: the new words are a message of their own, and the old
 * one stays in use, language by language, until WhatsApp has approved the new one. No messages = nothing to show. Server side only.
 */
export const VERSION_STATES = ["new", "waiting", "approved", "refused", "stopped"] as const;
export type VersionState = (typeof VERSION_STATES)[number];
export interface VersionLanguage {
  language: string;
  text: string;
  state: VersionState;
  /** WhatsApp's own closed reason word when it refused or stopped it (INVALID_FORMAT ...), or null. */
  rejectCode: string | null;
  /** Which version customers get now; null = neither is approved. */
  inUse: "new" | "old" | null;
}
export interface NewVersionMessage {
  /** The name of the message it takes over from ("visit_booked"): its words for the page come from it. */
  replaces: string;
  languages: VersionLanguage[];
}
export interface NewVersions {
  toSend: number;
  messages: NewVersionMessage[];
}

export const parseNewVersions = (json: unknown): NewVersions => {
  const x = rec(json, "new versions");
  return {
    toSend: int(x.to_send, "to_send", 0, 400),
    messages: list(x.messages, "messages", 50).map((m) => {
      const y = rec(m, "message");
      return {
        replaces: word(y.replaces, "replaces", 80),
        languages: list(y.languages, "languages", 10).map((l) => {
          const z = rec(l, "language");
          return {
            language: word(z.language, "language", 10),
            text: str(z.text, "text", 1100),
            state: oneOf(z.state, VERSION_STATES, "state"),
            rejectCode: optStr(z.reject_code, "reject_code", 40),
            inUse: z.in_use === "new" || z.in_use === "old" ? z.in_use : null,
          };
        }),
      };
    }),
  };
};

const path = (tenantId: string): string => {
  if (!isCanonicalUuid(tenantId)) bad("workspace id");
  return `/v1/tenants/${tenantId}/whatsapp/templates/new-versions`;
};
export async function listNewVersions(token: string, tenantId: string): Promise<NewVersions> {
  return parseNewVersions(await apiRequest(path(tenantId), token));
}
/** Sends the new versions and nothing else; pressing again sends only what WhatsApp has not taken yet. */
export async function submitNewVersions(token: string, tenantId: string, confirm = false): Promise<{ submitted: number; failed: FailedTemplate[]; versions: NewVersions }> {
  const x = rec(await apiRequest(`${path(tenantId)}/submit`, token, { method: "POST", ...(confirm ? { body: JSON.stringify({ confirm: true }) } : {}) }), "submit new versions");
  return { submitted: int(x.submitted, "submitted", 0, 400), failed: x.failed === undefined ? [] : readRows(x.failed, "failed templates", parseFailedTemplate, 100), versions: parseNewVersions(x) };
}
