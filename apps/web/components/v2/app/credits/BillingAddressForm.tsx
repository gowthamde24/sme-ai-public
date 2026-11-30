"use client";

import { useRouter } from "next/navigation";
import * as React from "react";

import type { SaveAddressResult } from "@/app/app/tenants/[tenantId]/billing/billing-address-actions";
import type { BusinessProfile } from "@/lib/api/gstin";
import { readBillingAddress, type AddressField } from "@/lib/billing-address";
import { GST_STATES } from "@/lib/gst-states";

import { btnMain, fieldHelp, fieldInput, fieldLabel } from "../ui";
import { makeT, type Words } from "../words";

/**
 * Business billing details (C1's docs/contracts/invoice-and-receipt.md): the name and address printed on the invoice, and the state, which decides the GST. Plain labelled fields; the state is a list.
 * Without a GSTIN or a chosen state the API takes no payment (`billing_state_required`). Owner or Admin with the second factor.
 */
export function BillingAddressForm({ business, words, save, securityHref }: { business: BusinessProfile; words: Words; save: (input: unknown) => Promise<SaveAddressResult>; securityHref: string }) {
  const t = makeT(words);
  const router = useRouter();
  const [v, setV] = React.useState({ legalName: business.legalName ?? "", address: business.address ?? "", city: business.city ?? "", stateCode: business.stateCode ?? "", pin: business.pin ?? "" });
  const [wrong, setWrong] = React.useState<AddressField | null>(null);
  const [line, setLine] = React.useState<{ text: string; bad: boolean; mfa?: boolean } | null>(null);
  const [busy, setBusy] = React.useState(false);
  const set = (k: AddressField) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => {
    setV((now) => ({ ...now, [k]: e.target.value }));
    setWrong(null);
    setLine(null);
  };
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const read = readBillingAddress(v);
    if (!read.ok) return setWrong(read.field);
    setBusy(true);
    setLine(null);
    const out = await save(v).catch((): SaveAddressResult => ({ ok: false, error: "unavailable" }));
    setBusy(false);
    if (out.ok) {
      setLine({ text: t("cr.addr.saved"), bad: false });
      return router.refresh();
    }
    if (out.error === "invalid") return setWrong(out.field);
    setLine({ text: t(out.error === "mfa" ? "cr.addr.mfa" : out.error === "forbidden" ? "cr.addr.forbidden" : "cr.err.unavailable"), bad: true, mfa: out.error === "mfa" });
  };
  const field = (k: AddressField, label: string, control: (id: string, extra: { "aria-invalid"?: true; "aria-describedby"?: string }) => React.ReactNode) => {
    const id = `cr-addr-${k}`;
    return (
      <div>
        <label htmlFor={id} className={fieldLabel}>
          {label}
        </label>
        {control(id, wrong === k ? { "aria-invalid": true, "aria-describedby": `${id}-err` } : {})}
        {wrong === k ? (
          <p id={`${id}-err`} role="alert" className="m-0 mt-1 text-sm font-semibold text-red-text">
            {t(`cr.addr.err.${k}` as "cr.addr.err.pin")}
          </p>
        ) : null}
      </div>
    );
  };
  return (
    <form onSubmit={(e) => void submit(e)} noValidate className="mt-4 flex max-w-xl flex-col gap-3 border-t border-line pt-4" data-part="billing-address">
      <h3 className="m-0 font-display text-[17px] font-bold text-ink">{t("cr.addr.title")}</h3>
      <p className={`${fieldHelp} m-0`}>{t("cr.addr.sub")}</p>
      {field("stateCode", t("cr.addr.state"), (id, extra) => (
        <select id={id} value={v.stateCode} onChange={set("stateCode")} className={fieldInput} {...extra}>
          <option value="">{t("cr.addr.state.choose")}</option>
          {GST_STATES.map((s) => (
            <option key={s.code} value={s.code} lang="en">
              {s.name}
            </option>
          ))}
        </select>
      ))}
      {field("legalName", t("cr.addr.name"), (id, extra) => <input id={id} value={v.legalName} onChange={set("legalName")} maxLength={200} autoComplete="organization" className={fieldInput} {...extra} />)}
      {field("address", t("cr.addr.address"), (id, extra) => <textarea id={id} value={v.address} onChange={set("address")} maxLength={300} rows={3} autoComplete="street-address" className={fieldInput} {...extra} />)}
      {field("city", t("cr.addr.city"), (id, extra) => <input id={id} value={v.city} onChange={set("city")} maxLength={80} autoComplete="address-level2" className={fieldInput} {...extra} />)}
      {field("pin", t("cr.addr.pin"), (id, extra) => <input id={id} value={v.pin} onChange={set("pin")} maxLength={6} inputMode="numeric" autoComplete="postal-code" className={fieldInput} {...extra} />)}
      <button type="submit" disabled={busy} className={`${btnMain} self-start disabled:opacity-60 max-sm:w-full`}>
        {t("cr.addr.save")}
      </button>
      {line ? (
        <p role={line.bad ? "alert" : "status"} className={`m-0 text-[15px] font-semibold ${line.bad ? "text-red-text" : "text-ink"}`}>
          {line.text}{" "}
          {line.mfa ? (
            <a href={securityHref} className="underline underline-offset-4">
              {t("cr.addr.mfa.go")}
            </a>
          ) : null}
        </p>
      ) : null}
    </form>
  );
}
