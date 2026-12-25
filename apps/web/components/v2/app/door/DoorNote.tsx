import Link from "next/link";
import type { ReactElement } from "react";

import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import type { Lang } from "@/i18n/lang";
import { fetchDoor } from "@/lib/api/real-data-door";
import { doorView, type DoorState } from "@/lib/door/door";
import { leadsScreens } from "@/lib/screens/flag";

type Words = Record<string, string | undefined>;
/** The warning box of the app (ui.ts warnBox) without its top margin: the line sits in pages that space their parts themselves. */
const noteBox = "rounded-lg border border-amber-text bg-amber-bg p-3 text-sm font-medium text-amber-text";
const w = (words: Words, k: string) => (words[k] ?? k).replaceAll("{brand}", BRAND_NAME);

/**
 * The real-data door's ONE line (planner, 17 Dec 2026, after the owner's WhatsApp test was silently ignored in a new workspace): on Today and on the WhatsApp panel, for the Owner only, while the workspace takes only made-up
 * test people and the Owner can open it now. It says what is ignored and links to the four ticks (`Add one person`, where the box is). Nothing when the door is open, not offered, in special review, or not ours to show.
 */
export function DoorNote({ door, role, words, href }: { door: DoorState | null; role: string; words: Words; href: string | null }): ReactElement | null {
  if (doorView(door, role) !== "ticks") return null;
  return (
    <p role="note" data-part="door-note" className={noteBox}>
      <b>{w(words, "door.note.title")}</b> {w(words, "door.note.body")}
      {href ? (
        <>
          {" "}
          <Link href={href} prefetch={false} className="inline-flex min-h-11 items-center font-semibold text-brand-text underline underline-offset-4">
            {w(words, "door.note.link")}
          </Link>
        </>
      ) : null}
    </p>
  );
}

/** Reads the door for the Owner (one small read; nobody else reads it) and draws the line. Any failure draws nothing: never a claim either way, and the database enforces the door regardless. SERVER ONLY. */
export async function doorNote({ token, tenantId, role, lang }: { token: string; tenantId: string; role: string; lang: Lang }): Promise<ReactElement | null> {
  if (role !== "owner") return null;
  const door = await fetchDoor(token, tenantId).catch(() => null);
  const href = `/app/tenants/${tenantId}/${leadsScreens() === "off" ? "customers/new" : "add-lead"}#door`; // both pages have the box; Add one person needs the Leads screens
  return <DoorNote door={door} role={role} words={wordsFor(lang, ["door."])} href={href} />;
}
