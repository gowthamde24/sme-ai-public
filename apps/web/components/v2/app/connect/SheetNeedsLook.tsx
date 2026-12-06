"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import { copyToClipboard } from "../lead-desk/CopyBox";
import { btnMain, btnQuiet } from "../ui";
import { makeT, type Words } from "../words";

export type SheetFix = {
  linkId: string;
  lastError: "sheet_not_public" | "columns_changed" | "unreachable" | "too_large" | null;
  /** the address of our service account to share the sheet with (null = our key does not exist yet: the sentence then says "share it with us") */
  address: string | null;
  resume: (linkId: string) => Promise<{ ok: true } | { ok: false; error: string }>;
};

/**
 * A linked Google Sheet that needs a look (owner and C1, 5 Dec 2026), under its row: the plain sentence for what stopped it, and ONE button "Check again" (the link's own `resume`: reads the sheet now). When the sheet is not shared
 * with us the sentence names the address, with a Copy button and the two things to choose in Google ("Viewer", and untick "Notify people"). Nothing else: no steps, no technical word.
 */
export function SheetNeedsLook({ fix, words }: { fix: SheetFix; words?: Words }) {
  const t = makeT(words);
  const router = useRouter();
  const [busy, setBusy] = React.useState(false);
  const [copied, setCopied] = React.useState(false);
  const [said, setSaid] = React.useState<string | null>(null);
  const shared = fix.lastError === "sheet_not_public" || fix.lastError === null;
  const check = async () => {
    setBusy(true);
    setSaid(null);
    const r = await fix.resume(fix.linkId);
    setBusy(false);
    if (r.ok) {
      setSaid(t("cx.sf.checked"));
      router.refresh(); // the row says Connected when the sheet could be read
    } else setSaid(t("cx.sf.failed"));
  };
  return (
    <div className="flex flex-col gap-2 border-t border-line px-3.5 py-3" data-part="sheet-needs-look">
      {shared ? (
        <>
          <p className="m-0 text-[15px] text-ink">{fix.address ? t("cx.sf.public") : t("cx.sf.public.us")}</p>
          {fix.address ? (
            <div className="flex flex-wrap items-center gap-2">
              <code className="rounded-md border border-line bg-surface-2 px-2 py-1 text-[15px] [overflow-wrap:anywhere]" lang="en" data-part="share-address">
                {fix.address}
              </code>
              <button type="button" className={btnQuiet} onClick={async () => setCopied(await copyToClipboard(fix.address as string))}>
                {copied ? t("lsrc.copied") : t("lsrc.copy")}
              </button>
            </div>
          ) : null}
          <p className="m-0 text-[15px] text-muted">{t("cx.sf.how")}</p>
        </>
      ) : (
        <p className="m-0 text-[15px] text-ink">{fix.lastError === "columns_changed" ? t("cx.sf.columns") : fix.lastError === "too_large" ? t("cx.sf.toobig") : t("cx.sf.unreachable")}</p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" disabled={busy} onClick={() => void check()} className={btnMain}>
          {t("cx.sf.check")}
        </button>
        {said ? (
          <span role="status" className="text-[15px] text-muted">
            {said}
          </span>
        ) : null}
      </div>
    </div>
  );
}
