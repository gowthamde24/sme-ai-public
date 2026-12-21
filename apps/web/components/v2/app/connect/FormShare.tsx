"use client";

import { createPortal } from "react-dom";

import type { FormQr, WebsiteForm } from "@/lib/sources/types";

import { CopyBox } from "../lead-desk/CopyBox";
import { btnQuiet } from "../ui";
import { makeT, type Words } from "../words";

/** Black on white in both themes: a scanner needs the contrast. The moves come from this app's own server (lib/sources/form-qr.ts), with the empty border already in `size`. */
function QrCode({ qr, label, className }: { qr: FormQr; label: string; className: string }) {
  return (
    <svg viewBox={`0 0 ${qr.size} ${qr.size}`} role="img" aria-label={label} shapeRendering="crispEdges" className={className}>
      <rect width={qr.size} height={qr.size} fill="#ffffff" />
      <path d={qr.path} fill="#000000" />
    </svg>
  );
}

/**
 * The form's own page, for a shop to share: the link, its QR code and Print. Drawn only when the API gives a link; without a code (not an https link) only the link is there.
 * The sheet that is printed sits at the top of the page's root, hidden on screen; the print rules in design/ds.css leave everything else out of the print.
 */
export function FormShare({ words, site }: { words?: Words; site: WebsiteForm }) {
  const t = makeT(words);
  if (!site.formLink) return null;
  return (
    <section aria-labelledby="cx-form-share" data-part="form-share" className="mt-4 flex flex-col gap-3 rounded-xl border border-line bg-surface p-4">
      <h2 id="cx-form-share" className="m-0 text-base font-bold text-ink">
        {t("cx.form.share")}
      </h2>
      <p className="m-0 text-base">{t("cx.form.share.p")}</p>
      <CopyBox words={words ?? {}} id="cx-form-link" label={t("cx.form.link")} value={site.formLink} />
      {site.qr ? (
        <>
          <QrCode qr={site.qr} label={t("cx.form.qr")} className="size-48 rounded-lg border border-line bg-white" />
          <div>
            <button type="button" className={btnQuiet} onClick={() => window.print()}>
              {t("cx.form.print")}
            </button>
            <p data-part="qr-note" className="m-0 mt-2 text-sm text-muted">{t("cx.form.print.note")}</p>
          </div>
          {createPortal(
            <div data-part="form-qr-sheet" className="hidden flex-col items-center gap-8 bg-white pt-16 text-center text-black print:flex">
              {site.businessName ? <p className="m-0 text-4xl font-bold [overflow-wrap:anywhere]">{site.businessName}</p> : null}
              <QrCode qr={site.qr} label={t("cx.form.qr")} className="size-[110mm]" />
              <p className="m-0 text-2xl font-semibold">{t("cx.form.scan")}</p>
            </div>,
            document.querySelector('[data-ui="v2"]') ?? document.body,
          )}
        </>
      ) : null}
    </section>
  );
}
