"use client";

import * as React from "react";

import { dialHref } from "@/lib/phone-picker/dial";
import { COMPANIES, forwardCode, type Company } from "@/lib/phone-picker/types";

import { copyToClipboard } from "../lead-desk/CopyBox";
import { btnQuiet, fieldInput, fieldLabel } from "../ui";
import { makeT, type Words } from "../words";

/**
 * "Keep your shop number too": the phone company and its forwarding code for unanswered calls (standard GSM `**61*<number>#`; Jio has none, the text says where to look). Used by the picker's step 3 and,
 * as soon as the API says the number takes real calls (C1's #1709 `takes_real_calls: true`, app audit item 15), on the Phone numbers page while the business is still being verified.
 * "Copy" is always there; on a phone "Dial this code" beside it opens the dialler with the code. Both codes stay on the page as text: some phones refuse such a code from a link. Words: `pick.s3.`, `pick.co.`, `lsrc.cop`.
 */
export function Forwarding({ words, number, idPrefix = "pick" }: { words: Words; number: string; idPrefix?: string }) {
  const t = makeT(words);
  const [company, setCompany] = React.useState<Company>("airtel");
  const code = forwardCode(company, number);
  /** the code that was copied (another company's code is another code: "Copied" goes away) */
  const [copied, setCopied] = React.useState<{ code: string; ok: boolean } | null>(null);
  const said = code && copied?.code === code.on ? copied : null;
  return (
    <div className="mt-4 flex flex-col gap-3" data-part="forwarding">
      <div className="flex flex-col gap-1">
        <label htmlFor={`${idPrefix}-company`} className={fieldLabel}>
          {t("pick.s3.company")}
        </label>
        <select id={`${idPrefix}-company`} value={company} onChange={(e) => setCompany(e.target.value as Company)} className={`${fieldInput} w-auto`}>
          {COMPANIES.map((c) => (
            <option key={c} value={c}>
              {t(`pick.co.${c}` as "pick.co.airtel")}
            </option>
          ))}
        </select>
      </div>
      {code ? (
        <>
          <p className="m-0 text-[15px] text-ink">{t("pick.s3.code")}</p>
          <p className="m-0 font-mono text-[17px] tabular-nums text-ink" data-part="code-on">
            {code.on}
          </p>
          {/* a phone = a touch screen and a narrow window; a computer or a tablet has no dialler. "Copy" is there on both: some iPhones refuse a link with * or # */}
          <div className="flex flex-wrap gap-2">
            <div className="hidden max-md:pointer-coarse:block">
              <a href={dialHref(code.on)} data-part="dial-code" className={btnQuiet}>
                {t("pick.s3.dial")}
              </a>
            </div>
            <button type="button" data-part="copy-code" className={btnQuiet} onClick={() => void copyToClipboard(code.on).then((ok) => setCopied({ code: code.on, ok }))}>
              {t(said?.ok ? "lsrc.copied" : "lsrc.copy")}
            </button>
          </div>
          {said && !said.ok ? (
            <p role="alert" className="m-0 text-sm text-red-text">
              {t("lsrc.copy.fail")}
            </p>
          ) : null}
          <p className="m-0 text-sm text-muted">
            {t("pick.s3.off")} <span className="font-mono">{code.off}</span>
          </p>
        </>
      ) : (
        <p className="m-0 text-[15px] text-ink" data-part="code-none">
          {t("pick.s3.nocode")}
        </p>
      )}
    </div>
  );
}
