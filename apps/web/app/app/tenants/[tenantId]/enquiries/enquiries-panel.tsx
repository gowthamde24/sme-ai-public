import Link from "next/link";

import { RowsLeftOut } from "@/components/v2/app/RowsLeftOut";
import { type Enquiry } from "@/lib/api/enquiries";
import { skippedRows } from "@/lib/api/shape";

import { LocalTime } from "../../../local-time";
import { captureEnquiryAction } from "./actions";
import { PasteEnquiryForm } from "./paste-enquiry-form";
import { AddButton } from "@/components/v2/app/AddButton";
import { Card } from "@/components/v2/app/Card";
import { alertBox, hintInline, link, listPlain, mutedText } from "@/components/v2/app/ui";
import { makeT, type Words } from "@/components/v2/app/words";

const rowItem = "border-t border-line pt-3 first:border-t-0 first:pt-0"; // an item of a Card: a row between hairlines, not a box inside the box

/**
 * The "Enquiries" section of a lead page: the enquiries pasted onto this lead, and (for an owner, admin or sales user) the form to paste a
 * new one. The text of an enquiry is the customer's and is never shown here, only on the enquiry's own page as plain text.
 */
export function EnquiriesPanel({
  tenantId,
  leadId,
  enquiries,
  canWrite,
  formId, words,
}: {
  tenantId: string;
  leadId: string;
  /** null = the API could not be reached / returned something unexpected. */
  enquiries: Enquiry[] | null;
  canWrite: boolean;
  formId: string; words?: Words;
}) {
  const t = makeT(words);
  return (
    <Card aria-labelledby="enquiries-heading" className="mt-6" headingId="enquiries-heading" title={t("enq.enquiries")}>
      <p className={mutedText}>
        {t("enq.paste_an_e_mail_or_whatsapp")}
      </p>
      {enquiries === null ? (
        <p role="alert" className={alertBox}>
          {t("enq.could_not_load_the_enquiries_from")}
        </p>
      ) : enquiries.length === 0 ? (
        <p>{t("enq.no_enquiries_yet")}</p>
      ) : (
        <ul className={listPlain}>
          {enquiries.map((e) => (
            <li key={e.id} className={rowItem}>
              <Link href={`/app/tenants/${tenantId}/enquiries/${e.id}`} className={link}>
                {t("enq.enquiry_suffix", { channel: t(`enq.channel.${e.channel}`) })}
              </Link>{" "}
              <span className={hintInline}>
                {t("enq.received_word")} <LocalTime iso={e.received_at} />
              </span>
            </li>
          ))}
        </ul>
      )}
      <RowsLeftOut n={skippedRows(enquiries)} text={t("rows.left_out", { n: skippedRows(enquiries) })} />
      {canWrite ? (
        <div className="mt-4">
          <AddButton label={t("enq.add_enquiry")}>
            <PasteEnquiryForm words={words} action={captureEnquiryAction.bind(null, tenantId, leadId)} enquiryId={formId} />
          </AddButton>
        </div>
      ) : (
        <p className={mutedText}>{t("enq.only_an_owner_admin_or_sales")}</p>
      )}
    </Card>
  );
}
