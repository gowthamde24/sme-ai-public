"use client";

import * as React from "react";

import type { SetupAnswer } from "@/app/app/tenants/[tenantId]/support-request-actions";
import { supportToolOf } from "@/lib/api/support-requests";
import { setupHref } from "@/lib/connectors/setup-help";

import { btnMain, btnQuiet, fieldInput, fieldLabel } from "../ui";
import { makeT, type Words } from "../words";

/** What the page knows when "Have us set it up" can store a request: the action, and each tool's request state (open or done). Absent = the plain support chat link. */
export type SetupBox = { send: (tool: string, note?: string) => Promise<SetupAnswer>; byTool: Partial<Record<string, "open" | "done">> };
const THANKS: Record<string, string> = { rate_limited: "crm.setup.limit", sensitive: "crm.setup.sensitive", forbidden: "crm.fail.forbidden", invalid: "crm.fail.other", down: "crm.fail.other" };

/**
 * "Have us set it up" (owner, 5 Dec 2026), at the bottom of every connector card and guide. With the API's request route it is a small box ("Anything we should know?", optional, 300 characters) that stores ONE request for our team; the
 * card then says "Requested" (and "Set up by us" when our team has done it) instead of the button. Where the route is not available (the API says so) it is the plain link to OUR support chat on WhatsApp with one fixed sentence naming the tool
 * (lib/connectors/setup-help.ts: a closed list; the person presses send there). Nothing is sent to the shop.
 */
export function SetUpForMe({ tool, words, box }: { tool: string; words?: Words; box?: SetupBox | null }) {
  const t = makeT(words);
  const [open, setOpen] = React.useState(false);
  const [note, setNote] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [said, setSaid] = React.useState<string | null>(null);
  const [fallback, setFallback] = React.useState(false);
  const apiTool = supportToolOf(tool);
  const link = (
    <a href={setupHref(tool)} target="_blank" rel="noopener noreferrer" data-tool={tool} className="inline-flex min-h-11 items-center text-[15px] font-semibold text-brand-text underline underline-offset-4">
      {t("crm.setup.help")}{" "}
      <span className="sr-only">({t("crm.setup.note")})</span>
    </a>
  );
  if (!box || !apiTool || fallback) return <p className="m-0" data-part="set-up-for-me">{link}</p>;
  const state = box.byTool[apiTool];
  if (state === "done") return <p className="m-0 text-[15px] font-semibold text-green-text" data-part="set-up-for-me" data-state="done">{t("crm.setup.done")}</p>;
  if (state === "open" || said === "crm.setup.thanks" || said === "crm.setup.exists") {
    const key = said === "crm.setup.thanks" || said === "crm.setup.exists" ? said : "crm.setup.requested";
    return (
      <p role="status" className="m-0 text-[15px] font-semibold text-ink" data-part="set-up-for-me" data-state="open">
        {t(key)}
      </p>
    );
  }
  const send = async () => {
    setBusy(true);
    setSaid(null);
    const r = await box.send(tool, note.trim() === "" ? undefined : note.trim());
    setBusy(false);
    if (r.ok) {
      setSaid(r.exists ? "crm.setup.exists" : "crm.setup.thanks");
      return;
    }
    if (r.error === "unavailable") return setFallback(true); // the API does not have it (any more): the plain link
    setSaid(THANKS[r.error] ?? "crm.fail.other");
  };
  return (
    <div className="flex flex-col gap-2" data-part="set-up-for-me" data-state="ask">
      <div>
        <button type="button" aria-expanded={open} onClick={() => setOpen((v) => !v)} className="inline-flex min-h-11 cursor-pointer items-center bg-transparent px-0 text-[15px] font-semibold text-brand-text underline underline-offset-4">
          {t("crm.setup.help")}
        </button>
      </div>
      {open ? (
        <div className="flex max-w-xl flex-col gap-2" data-part="set-up-box">
          <label htmlFor={`setup-note-${tool}`} className={fieldLabel}>
            {t("crm.setup.note.label")}
          </label>
          <textarea id={`setup-note-${tool}`} rows={2} maxLength={300} value={note} disabled={busy} onChange={(e) => setNote(e.target.value)} className={fieldInput} />
          <p className="m-0 text-sm text-muted">{t("crm.setup.note.hint")}</p>
          <div className="flex flex-wrap items-center gap-3">
            <button type="button" disabled={busy} onClick={() => void send()} className={btnMain}>
              {t("crm.setup.send")}
            </button>
            <button type="button" disabled={busy} onClick={() => { setOpen(false); setSaid(null); }} className={btnQuiet}>
              {t("crm.setup.cancel")}
            </button>
          </div>
          {said ? (
            <p role="alert" className="m-0 text-[15px] font-semibold text-ink">
              {t(said as "crm.fail.other")}
            </p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
