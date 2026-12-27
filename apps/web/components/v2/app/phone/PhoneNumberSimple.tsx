import { makeT, type Words } from "../words";
import { cardBox } from "../Card";
import { ADDRESSES } from "@/lib/site/business";
import { btnMainLink } from "../ui";

/**
 * The Phone numbers page where there is no picker and no number to show (owner, 29 Nov 2026: no registration, no city to pick): ONE line, "We set up your number for you", or, when the number could not be read just now,
 * that, and never "No phone number yet" (the line may be there). A number the business has is a card of `NumberCards`.
 */
export function PhoneNumberSimple({ words, unread = false }: { words: Words; unread?: boolean }) {
  const t = makeT(words);
  if (unread) {
    return (
      <div data-part="phone-unread" role="status" className={`${cardBox} flex flex-col gap-3`}>
        <p className="m-0 text-[20px] font-semibold text-ink">{t("phn.unread.title")}</p>
        <p className="m-0 text-[17px] text-ink">{t("phn.unread")}</p>
      </div>
    );
  }
  return (
    <div data-part="phone-setup" className={`${cardBox} flex flex-col gap-3`}>
      <p className="m-0 text-[20px] font-semibold text-ink">{t("phn.none.title")}</p>
      <p className="m-0 text-[17px] text-ink">{t("phn.setup")}</p>
      <div>
        <a className={btnMainLink} href={`mailto:${ADDRESSES.hello}?subject=${encodeURIComponent(t("phn.ask.subject"))}`}>
          {t("phn.ask")}
        </a>
      </div>
    </div>
  );
}
