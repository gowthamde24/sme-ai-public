import Link from "next/link";

import { BRAND_NAME } from "@/design/brand";
import type { Invoice } from "@/lib/api/credits";
import { rupeesInWords } from "@/lib/credits/words";
import { ADDRESSES, DOMAIN } from "@/lib/site/business";

import { btnQuiet } from "../ui";
import { BrandMark } from "../frame-parts";
import { makeT, type Words } from "../words";
import { EmailInvoiceButton } from "./EmailInvoiceButton";
import { PrintButton } from "./PrintButton";

const label = "m-0 text-xs font-semibold uppercase tracking-wide text-muted";
const box = "rounded-[var(--v2-r-card)] border border-line p-4";
const num = "text-right font-mono tabular-nums";

/**
 * One GST invoice as a proper A4 TAX INVOICE (owner, 27 Nov 2026: "like the receipts of Claude, ChatGPT or PhonePe"): the logo and the seller on the left, the title, number, date and status on the right, a big "Paid" line, the Bill-to and Place-of-supply boxes, the line-items table, the totals, the amount in words,
 * the payment box and the footer. An invoice is a legal document: it stays in English with Indian number grouping (the amounts are the API's own text). The toolbar and everything around the sheet are hidden when printing (design/ds.css `@media print`). The Draft note shows ONLY while the seller's tax details are
 * missing. Fields the API does not send are left out, never invented.
 */
export function InvoiceView({ invoice, words, back, pdfHref = null, pdfFailed = false, email = null }: { invoice: Invoice; words: Words; back: string; /** this invoice's PDF download */ pdfHref?: string | null; /** the last download did not work */ pdfFailed?: boolean; /** "E-mail me this invoice" (Owner, Admin): absent = no button */ email?: (() => Promise<import("@/lib/api/credits").InvoiceMailReply>) | null }) {
  const t = makeT(words);
  const date = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", day: "numeric", month: "short", year: "numeric" }) : null);
  const credit = invoice.kind === "credit_note";
  const title = credit ? "Credit note" : invoice.sellerGstin ? "Tax invoice" : "Bill of supply";
  const paid = !credit && invoice.status !== "unpaid" && invoice.status !== "void";
  const split = invoice.split;
  const taxColumn = split === "cgst_sgst" ? "CGST 9% + SGST 9%" : split === "igst" ? "IGST 18%" : `GST${invoice.gstPercent ? ` ${invoice.gstPercent}%` : ""}`;
  const taxValue = split === "cgst_sgst" ? [invoice.cgstText, invoice.sgstText].filter(Boolean).join(" + ") : split === "igst" ? invoice.igstText ?? invoice.gstText : invoice.gstText;
  const words2 = invoice.totalPaise !== null ? rupeesInWords(invoice.totalPaise) : "";
  const buyerState = [invoice.buyerState, invoice.buyerStateCode ? `(${invoice.buyerStateCode})` : null].filter(Boolean).join(" ");
  const when = date(invoice.issuedAt);
  // the place of supply is shown only when the buyer's state is known (the API leaves it null until then)
  const showSupply = Boolean(invoice.placeOfSupply || buyerState);
  // a payment reference joined as "cf_<order>.<payment id>" is shown short: the id after the last dot (the full one is the tooltip), with the provider in front
  // unless the Method row already names it (the API says just the provider when it does not know the method)
  const shortRef = invoice.paymentReference ? (/^cf_/.test(invoice.paymentReference) && invoice.paymentReference.includes(".") ? `${/cashfree/i.test(invoice.paymentMethod ?? "") ? "" : "Cashfree · "}${invoice.paymentReference.split(".").pop()}` : invoice.paymentReference) : null;
  return (
    <div className="mx-auto flex w-full max-w-[210mm] flex-col gap-3" data-part="invoice">
      <div className="flex flex-wrap items-center justify-between gap-3 print:hidden" data-part="invoice-toolbar">
        <Link href={back} className="inline-flex min-h-11 items-center text-[15px] font-semibold text-muted hover:text-ink">
          {t("cr.inv.back")}
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          {pdfHref ? (
            <a href={pdfHref} download data-part="invoice-pdf" className={btnQuiet}>
              {t("cr.inv.pdf")}
            </a>
          ) : null}
          {email ? <EmailInvoiceButton words={words} send={email} /> : null}
          <PrintButton label={t("cr.inv.print")} />
        </div>
      </div>
      {pdfFailed ? (
        <p role="alert" className="m-0 text-[15px] font-semibold text-ink print:hidden">
          {t("cr.inv.pdf.unavailable")}
        </p>
      ) : null}
      {invoice.draft ? (
        <p role="note" className="m-0 rounded-[var(--v2-r-card)] border border-amber-text bg-amber-bg px-4 py-3 text-[15px] font-semibold text-amber-text print:hidden">
          {t("cr.inv.draft")}
        </p>
      ) : null}
      <article data-part="invoice-sheet" lang="en" className="rounded-[var(--v2-r-card)] border border-line bg-white p-6 text-[#16181d] shadow-[var(--v2-shadow)] sm:p-10 print:rounded-none print:border-0 print:p-0 print:shadow-none">
        {/* the header: logo and seller on the left, the title block on the right */}
        <div className="flex flex-wrap items-start justify-between gap-6">
          <div className="min-w-0">
            <div className="flex items-center gap-2.5" data-part="invoice-logo">
              <BrandMark px={32} />
              <span className="font-display text-2xl font-extrabold tracking-tight">{BRAND_NAME}</span>
            </div>
            <div className="mt-3 text-[13px] leading-relaxed text-[#5f6672]">
              {invoice.sellerName ? <p className="m-0 font-semibold text-[#16181d]">{invoice.sellerName}</p> : null}
              {invoice.sellerAddress ? <p className="m-0 whitespace-pre-line">{invoice.sellerAddress}</p> : null}
              {invoice.sellerGstin ? <p className="m-0">GSTIN: <span className="font-mono">{invoice.sellerGstin}</span></p> : null}
              {invoice.sellerPan ? <p className="m-0">PAN: <span className="font-mono">{invoice.sellerPan}</span></p> : null}
              {invoice.sellerEmail ? <p className="m-0">{invoice.sellerEmail}</p> : null}
            </div>
          </div>
          <div className="text-right">
            <h1 className="m-0 font-display text-3xl font-extrabold tracking-tight">{title}</h1>
            <p className="m-0 mt-1 font-mono text-[15px] tabular-nums">{invoice.number}</p>
            {when ? <p className="m-0 text-[13px] text-[#5f6672]">{when}</p> : null}
            {credit && invoice.againstNumber ? <p className="m-0 text-[13px] text-[#5f6672]">Against {invoice.againstNumber}</p> : null}
            {paid ? <p data-part="invoice-status" className="m-0 mt-2 inline-block rounded border border-[#15803d] px-2 py-0.5 text-xs font-bold uppercase tracking-wide text-[#15803d]">Paid</p> : null}
          </div>
        </div>

        {/* the big line, like a receipt */}
        <div className="mt-8 border-y border-[#e3e6ee] py-5" data-part="invoice-summary">
          <p className={label}>{credit ? "Credit note total" : paid ? "Amount paid" : "Amount due"}</p>
          <p className="m-0 mt-1 font-display text-4xl font-extrabold tracking-tight">
            {credit ? "" : paid ? "Paid " : ""}
            <span className="tabular-nums">{invoice.totalText}</span>
          </p>
          <p className="m-0 mt-1 text-[13px] text-[#5f6672]">{invoice.description}</p>
        </div>

        <div className={`mt-6 grid gap-4 ${showSupply ? "sm:grid-cols-2" : ""}`}>
          <div className={box} data-part="invoice-billto">
            <p className={label}>Bill to</p>
            <p className="m-0 mt-1 font-semibold">{invoice.buyerName ?? "—"}</p>
            {invoice.buyerAddress ? <p className="m-0 whitespace-pre-line text-[13px] text-[#5f6672]">{invoice.buyerAddress}</p> : null}
            {buyerState ? <p className="m-0 text-[13px] text-[#5f6672]">State: {buyerState}</p> : null}
            {invoice.buyerGstin ? <p className="m-0 text-[13px] text-[#5f6672]">GSTIN: <span className="font-mono">{invoice.buyerGstin}</span></p> : null}
          </div>
          {showSupply ? (
          <div className={box} data-part="invoice-supply">
            <p className={label}>Place of supply</p>
            <p className="m-0 mt-1 font-semibold">{invoice.placeOfSupply ?? buyerState}</p>
            <p className="m-0 text-[13px] text-[#5f6672]">{split === "igst" ? "Inter-state supply: IGST applies" : split === "cgst_sgst" ? "Within the state: CGST and SGST apply" : "Tax as shown"}</p>
          </div>
          ) : null}
        </div>

        {/* the line items */}
        <div className="mt-6 overflow-x-auto">
          <table className="w-full min-w-[560px] border-collapse text-left text-[13px]" data-part="invoice-items">
            <thead>
              <tr className="border-y border-[#16181d] text-xs uppercase tracking-wide text-[#5f6672]">
                <th scope="col" className="py-2 pr-2 font-semibold">Description</th>
                {invoice.sellerSac ? <th scope="col" className="px-2 py-2 font-semibold">SAC</th> : null}
                <th scope="col" className={`text-right px-2 py-2 font-semibold`}>Qty</th>
                <th scope="col" className={`text-right px-2 py-2 font-semibold`}>Rate</th>
                <th scope="col" className={`text-right px-2 py-2 font-semibold`}>Taxable value</th>
                <th scope="col" className={`text-right px-2 py-2 font-semibold`}>{taxColumn}</th>
                <th scope="col" className={`text-right py-2 pl-2 font-semibold`}>Amount</th>
              </tr>
            </thead>
            <tbody>
              <tr className="border-b border-[#e3e6ee] align-top">
                <td className="py-3 pr-2">{invoice.description}</td>
                {invoice.sellerSac ? <td className="px-2 py-3 font-mono">{invoice.sellerSac}</td> : null}
                <td className={`${num} px-2 py-3`}>1</td>
                <td className={`${num} px-2 py-3`}>{invoice.subtotalText}</td>
                <td className={`${num} px-2 py-3`}>{invoice.subtotalText}</td>
                <td className={`${num} px-2 py-3`}>{taxValue}</td>
                <td className={`${num} py-3 pl-2 font-semibold`}>{invoice.totalText}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div className="mt-4 flex flex-wrap items-start justify-between gap-6">
          <div className="max-w-[60%] text-[13px]" data-part="invoice-words">
            <p className={label}>Amount in words</p>
            <p className="m-0 mt-1 font-semibold">{words2 || "—"}</p>
          </div>
          <dl className={`${box} m-0 ml-auto w-full text-[13px] sm:w-[16rem]`} data-part="invoice-totals">
            <div className="flex justify-between py-1"><dt className="text-[#5f6672]">Taxable value</dt><dd className="m-0 font-mono tabular-nums">{invoice.subtotalText}</dd></div>
            {split === "cgst_sgst" ? (
              <>
                <div className="flex justify-between py-1"><dt className="text-[#5f6672]">CGST 9%</dt><dd className="m-0 font-mono tabular-nums">{invoice.cgstText}</dd></div>
                <div className="flex justify-between py-1"><dt className="text-[#5f6672]">SGST 9%</dt><dd className="m-0 font-mono tabular-nums">{invoice.sgstText}</dd></div>
              </>
            ) : (
              <div className="flex justify-between py-1"><dt className="text-[#5f6672]">{split === "igst" ? "IGST 18%" : taxColumn}</dt><dd className="m-0 font-mono tabular-nums">{invoice.igstText ?? invoice.gstText}</dd></div>
            )}
            <div className="mt-1 flex justify-between border-t border-[#16181d] pt-2 text-[15px] font-bold"><dt>Total</dt><dd className="m-0 font-mono tabular-nums">{invoice.totalText}</dd></div>
          </dl>
        </div>
        {invoice.reverseCharge !== null ? <p className="m-0 mt-2 text-right text-[13px]" data-part="invoice-reverse-charge">Tax payable on reverse charge: {invoice.reverseCharge ? "Yes" : "No"}</p> : null}

        {invoice.paymentMethod || invoice.paymentReference || invoice.paidAt ? (
          <div className={`${box} mt-6 text-[13px]`} data-part="invoice-payment">
            <p className={label}>Payment</p>
            <dl className="m-0 mt-1 flex flex-col">
              {invoice.paymentMethod ? <div className="flex flex-wrap justify-between gap-x-4 border-t border-[#e3e6ee] py-1.5 first:border-t-0"><dt className="text-[#5f6672]">Method</dt><dd className="m-0 whitespace-nowrap font-semibold">{invoice.paymentMethod}</dd></div> : null}
              {shortRef ? <div className="flex flex-wrap justify-between gap-x-4 border-t border-[#e3e6ee] py-1.5 first:border-t-0"><dt className="text-[#5f6672]">Reference</dt><dd className="m-0 whitespace-nowrap font-mono" title={invoice.paymentReference ?? undefined} data-part="invoice-ref">{shortRef}</dd></div> : null}
              {invoice.paidAt ? <div className="flex flex-wrap justify-between gap-x-4 border-t border-[#e3e6ee] py-1.5 first:border-t-0"><dt className="text-[#5f6672]">Paid on</dt><dd className="m-0 whitespace-nowrap font-semibold">{date(invoice.paidAt)}</dd></div> : null}
            </dl>
          </div>
        ) : null}

        <div className="mt-8 border-t border-[#e3e6ee] pt-4 text-center text-xs text-[#5f6672]" data-part="invoice-footer">
          <p className="m-0">This is a computer-generated invoice and needs no signature.</p>
          <p className="m-0 mt-1">
            <span className="font-semibold text-[#16181d]">{BRAND_NAME}</span> · {DOMAIN} · {ADDRESSES.support}
          </p>
        </div>
      </article>
    </div>
  );
}
