import Link from "next/link";

import type { BusinessProfile } from "@/lib/api/gstin";
import type { WorkspaceProfile } from "@/lib/api/workspace";

import { Card } from "../Card";
import { makeT, type Words } from "../words";
import { BillingAddressForm } from "./LazyBillingAddressForm";
import type { SaveAddressResult } from "@/app/app/tenants/[tenantId]/billing/billing-address-actions";

export type AddressEdit = { save: (input: unknown) => Promise<SaveAddressResult>; securityHref: string };

/**
 * The Billing details tab: what is printed on the invoices, read only (the business name, the address, the PIN code and the GSTIN), from the business profile Settings already keeps; Settings > Business is where they change. A part that could not be read is said, never made up;
 * one that is not set says "Not set". Server markup.
 */
export function BillingDetails({ workspace, business, base, words, address: edit = null }: { workspace: WorkspaceProfile | null; business: BusinessProfile | null; base: string; words: Words; address?: AddressEdit | null }) {
  const t = makeT(words);
  const unset = t("cr.det.unset");
  const address = workspace ? [workspace.addressLine, workspace.area, workspace.city].filter((x): x is string => !!x).join(", ") : "";
  const rows: { key: string; label: string; value: string | null; known: boolean }[] = [
    { key: "name", label: t("cr.det.name"), value: workspace?.name ?? null, known: workspace !== null },
    { key: "address", label: t("cr.det.address"), value: address || null, known: workspace !== null },
    { key: "pin", label: t("cr.det.pin"), value: workspace?.pincode ?? null, known: workspace !== null },
    { key: "gstin", label: t("cr.det.gstin"), value: business?.gstin ? (business.state ? `${business.gstin} (${business.state})` : business.gstin) : null, known: business !== null },
  ];
  return (
    <Card aria-labelledby="cr-det" headingId="cr-det" title={t("cr.details")} data-part="billing-details">
      <p className="m-0 mb-2 text-[15px] text-muted">{t("cr.details.t")}</p>
      <dl className="m-0 border-t border-line">
        {rows.map((r) => (
          <div key={r.key} data-row={r.key} className="grid gap-0.5 border-b border-line py-3 sm:grid-cols-[10rem_minmax(0,1fr)] sm:gap-x-4">
            <dt className="text-sm text-muted">{r.label}</dt>
            <dd className="m-0 min-w-0 break-words text-[16px] font-semibold text-ink">{!r.known ? <span className="font-normal text-muted">{t("cr.err.unavailable")}</span> : (r.value ?? <span className="font-normal text-muted">{unset}</span>)}</dd>
          </div>
        ))}
      </dl>
      <Link href={`${base}/settings?section=business`} className="mt-2 inline-flex min-h-11 items-center text-[15px] font-semibold text-ink underline underline-offset-4">
        {t("cr.details.go")}
      </Link>
      {business && edit ? <BillingAddressForm business={business} words={words} save={edit.save} securityHref={edit.securityHref} /> : null}
    </Card>
  );
}
