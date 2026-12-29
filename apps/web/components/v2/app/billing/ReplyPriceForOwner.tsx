import Link from "next/link";

import { wordsFor } from "@/i18n/app-words";
import type { Lang } from "@/i18n/lang";
import type { ReplyPrice } from "@/lib/api/reply-price";

import { btnQuiet } from "../ui";
import { ReplyPriceLines } from "./ReplyPriceLines";

/** The reply price where the Automatic replies switch is (settings, My assistant). SERVER ONLY. "Add credits" goes to Billing, where the Owner tops up; nobody else is offered it. */
export function ReplyPriceForOwner({ price, lang, base, owner }: { price: ReplyPrice; lang: Lang; base: string; owner: boolean }) {
  const words = wordsFor(lang, ["rp."], ["cr.add"]);
  return <ReplyPriceLines price={price} words={words} lang={lang} add={owner ? <Link href={`${base}/billing`} prefetch={false} className={btnQuiet}>{words["cr.add"]}</Link> : null} />;
}
