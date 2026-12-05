import Link from "next/link";

import { btnMain } from "../ui";
import { makeT, type Words } from "../words";
import { Step, Steps } from "./steps";

/** WhatsApp: the number itself is set up under Integrations (Meta's own sign-up), so this screen is one step that says so and leads there. Server-drawn. */
export function WhatsAppSteps({ words, base }: { words?: Words; base: string }) {
  const t = makeT(words);
  return (
    <Steps>
      <Step n={1} title={t("cx.wa.s1")} state="now" words={words}>
        <p className="m-0 text-base">{t("cx.wa.s1p")}</p>
        <div>
          <Link href={`${base}/integrations`} className={`${btnMain} inline-flex min-h-12 items-center`}>
            {t("cx.wa.open")}
          </Link>
        </div>
      </Step>
    </Steps>
  );
}
