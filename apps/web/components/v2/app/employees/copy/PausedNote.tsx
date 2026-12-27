import Link from "next/link";

import { quietButton } from "@/components/v2/quiet-button";
import { BRAND_NAME } from "@/design/brand";
import type { PausedBy } from "@/lib/employees/copy";

import { makeT, type Words } from "../../words";

/** Nobody answers while the shop's assistant is paused: said wherever a screen says who answers. */
export function PausedNote({ by, words, base }: { by: PausedBy | undefined; words: Words; base: string }) {
  const t = makeT(words);
  if (!by) return null;
  return (
    <div data-part="copy-paused" className="rounded-xl border border-amber-text bg-amber-bg p-3 text-amber-text">
      <p className="m-0 font-medium">{by === "support" ? t("emp.copy.paused.support", { brand: BRAND_NAME }) : t("emp.copy.paused")}</p>
      {by === "support" ? null : (
        <Link href={`${base}/my-assistant`} prefetch={false} className={quietButton}>
          {t("emp.copy.paused.go")}
        </Link>
      )}
    </div>
  );
}
