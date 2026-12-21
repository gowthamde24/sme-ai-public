import Link from "next/link";

import { mutedText, pageH3, surface } from "../ui";
import { makeT, type Words } from "../words";

/**
 * "Add leads": ONE button, four ways (owner, 14 Dec 2026: "Customer can't do all this. We have to make more simplified adding lists": in 10 seconds, in the app language, no field names): add one person (a name and a phone),
 * paste a list (one person per line, name and phone in any order), upload Excel or CSV (the columns are found for you), or a phone contacts file / a Google Sheet. Server markup, no script: each card is a link to the
 * import screen opened on that way (`?source=`), or to Add one person.
 */
export function AddLeadsChooser({ words, base, visits = false }: { words: Words; base: string; /** People who visited the shop and agreed to a call: a card of its own while the API has that part switched on. */ visits?: boolean }) {
  const t = makeT(words);
  const card = `${surface} flex min-h-32 flex-col gap-1 no-underline hover:bg-surface-2`;
  return (
    <section aria-labelledby="li-choose" className="mt-6 max-w-3xl" data-part="add-leads-choose">
      <h2 id="li-choose" className={pageH3 + " !mt-0"}>
        {t("li.choose.title")}
      </h2>
      <ul className="m-0 mt-3 grid list-none gap-3 p-0 sm:grid-cols-2">
        <li>
          <Link href={`${base}/add-lead`} className={card} data-way="one">
            <span className="text-lg font-semibold text-ink">{t("li.choose.one.t")}</span>
            <span className={mutedText + " !mt-0"}>{t("li.choose.one.d")}</span>
          </Link>
        </li>
        <li>
          <Link href={`${base}/import?source=paste`} className={card} data-way="paste">
            <span className="text-lg font-semibold text-ink">{t("li.choose.paste.t")}</span>
            <span className={mutedText + " !mt-0"}>{t("li.choose.paste.d")}</span>
          </Link>
        </li>
        <li>
          <Link href={`${base}/import?source=file`} className={card} data-way="file">
            <span className="text-lg font-semibold text-ink">{t("li.choose.file.t")}</span>
            <span className={mutedText + " !mt-0"}>{t("li.choose.file.d")}</span>
          </Link>
        </li>
        {visits ? (
          <li>
            <Link href={`${base}/visit-list`} className={card} data-way="visits">
              <span className="text-lg font-semibold text-ink">{t("li.choose.visits.t")}</span>
              <span className={mutedText + " !mt-0"}>{t("li.choose.visits.d")}</span>
            </Link>
          </li>
        ) : null}
        <li>
          <div className={`${surface} flex min-h-32 flex-col gap-1`} data-way="more">
            <span className="text-lg font-semibold text-ink">{t("li.choose.more.t")}</span>
            <span className={mutedText + " !mt-0"}>{t("li.choose.more.d")}</span>
            <span className="mt-1 flex flex-wrap gap-4">
              <Link href={`${base}/import?source=vcf`} className="inline-flex min-h-11 items-center font-semibold text-brand-text underline underline-offset-4">
                {t("li.choose.contacts")}
              </Link>
              <Link href={`${base}/import?source=sheet`} className="inline-flex min-h-11 items-center font-semibold text-brand-text underline underline-offset-4">
                {t("li.choose.sheet")}
              </Link>
            </span>
          </div>
        </li>
      </ul>
    </section>
  );
}
