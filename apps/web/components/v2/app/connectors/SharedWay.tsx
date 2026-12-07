"use client";

import * as React from "react";

import type { Card } from "@/lib/api/crm-push";

import { copyToClipboard } from "../lead-desk/CopyBox";
import { btnMain, btnQuiet, fieldInput, fieldLabel } from "../ui";
import { makeT, type Words } from "../words";

/**
 * Google Sheets, the NO-SCRIPT way (only where the API offers it, i.e. where our service-account key exists): the shop shares its sheet with OUR address as Editor and pastes the sheet's address; nothing to deploy, no Google sign-in. The address is shown as text with a
 * Copy button, never followed. Its own chunk (ConnectorCard loads it only for a Sheets card that has the shared way).
 */
export default function SharedWay({ card, words, busy, onSave }: { card: Card; words: Words; busy: boolean; onSave: (v: { credentials: Record<string, string>; settings: Record<string, string> }) => void }) {
  const t = makeT(words);
  const shared = card.shared;
  const [link, setLink] = React.useState("");
  const [copied, setCopied] = React.useState(false);
  if (!shared) return null;
  const f = shared.credentials[0];
  const id = `${card.type}-shared-${f.key}`;
  return (
    <div className="flex flex-col gap-3" data-part="connector-shared">
      <h3 className="m-0 text-[15px] font-semibold text-ink">{t("crm.shared.title")}</h3>
      <p className="m-0 text-[15px] text-muted">{t("crm.shared.t")}</p>
      <div className="flex flex-wrap items-center gap-2">
        <code lang="en" className="rounded-md border border-line bg-surface-2 px-2 py-1 text-[15px] [overflow-wrap:anywhere]" data-part="share-address">
          {shared.address}
        </code>
        <button type="button" className={btnQuiet} onClick={async () => setCopied(await copyToClipboard(shared.address))}>
          {copied ? t("crm.shared.copied") : t("crm.shared.copy")}
        </button>
      </div>
      <p className="m-0 text-[15px] text-muted">{t("crm.shared.how")}</p>
      <form
        className="flex flex-col gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (link.trim()) onSave({ credentials: { [f.key]: link.trim() }, settings: {} });
        }}
      >
        <label htmlFor={id} className={fieldLabel}>
          {f.label}
        </label>
        <input id={id} lang="en" inputMode="url" autoComplete="off" spellCheck={false} maxLength={400} placeholder={f.example} value={link} onChange={(e) => setLink(e.target.value)} className={fieldInput} />
        {f.help ? <span className="text-sm text-muted">{f.help}</span> : null}
        <button type="submit" disabled={busy || link.trim() === ""} className={`${btnMain} self-start`}>
          {t("crm.save.connect")}
        </button>
      </form>
    </div>
  );
}
