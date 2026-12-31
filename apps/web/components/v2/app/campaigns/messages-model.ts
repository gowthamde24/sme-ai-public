import type { Kind } from "@/lib/api/campaigns";

/**
 * "Messages to parents" (30 Dec 2026; docs/contracts/school-messages.md): the choices of its first step, as data. A tile is one thing a school may tell: it opens the form of its kind (a campaign: the class is the next step, then the
 * preview with the real text, one approval and the result) or the marks screen. Pure: no request, nothing here sends.
 */
export type MessageTile = { kind: Kind | "marks"; href: string };
const ORDER: readonly (Kind | "marks")[] = ["fee_due", "exam", "event", "holiday", "ptm", "info", "marks"];

/** The tiles a business may use: a campaign kind needs its module (`fees` for the fee reminder, `programmes` for the rest), the marks screen needs the school module and the Owner's or Admin's role. */
export function messageTiles(base: string, modules: readonly string[], opts: { marks: boolean }): MessageTile[] {
  const school = modules.includes("programmes");
  return ORDER.flatMap((kind): MessageTile[] => {
    if (kind === "fee_due") return modules.includes("fees") ? [{ kind, href: `${base}/announcements/new?kind=fee_due` }] : [];
    if (kind === "marks") return school && opts.marks ? [{ kind, href: `${base}/marks` }] : [];
    return school ? [{ kind, href: `${base}/announcements/new?kind=${kind}` }] : [];
  });
}

/** The kinds of campaign the list "Your messages" shows: what this screen makes (a money reminder of a builder is not one of them). */
export const MESSAGE_KINDS: readonly string[] = ["fee_due", "exam", "event", "holiday", "ptm", "info"];

/** A kind from the address (`?kind=`): only one the form offers, else none. */
export const kindFromAddress = (raw: unknown, offered: readonly Kind[]): Kind | null => (typeof raw === "string" && (offered as readonly string[]).includes(raw) ? (raw as Kind) : null);
