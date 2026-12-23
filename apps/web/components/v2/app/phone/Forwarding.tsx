"use client";

import * as React from "react";

import { COMPANIES, forwardCode, type Company } from "@/lib/phone-picker/types";

import { fieldInput, fieldLabel } from "../ui";
import { makeT, type Words } from "../words";

/**
 * "Keep your shop number too": the phone company and its forwarding code for unanswered calls (standard GSM `**61*<number>#`; Jio has none, the text says where to look). Used by the picker's step 3 and,
 * as soon as the API says the number takes real calls (C1's #1709 `takes_real_calls: true`, app audit item 15), on the Phone numbers page while the business is still being verified.
 */
export function Forwarding({ words, number, idPrefix = "pick" }: { words: Words; number: string; idPrefix?: string }) {
  const t = makeT(words);
  const [company, setCompany] = React.useState<Company>("airtel");
  const code = forwardCode(company, number);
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
