import type { SiteLang } from "@/i18n/lang";
import type { SiteT } from "@/i18n/site";
import { sampleCalls } from "@/lib/site/sample-calls";
import type { SampleCall } from "@/lib/site/sample-calls-types";

import { SampleCallsLazy } from "./lazy";

/** The home page's "Sample calls" section: drawn only when there is something to play (lib/site/sample-calls.ts; off by default). `samples` is for tests. */
export function V9SampleCalls({ t, lang, samples = sampleCalls() }: { t: SiteT; lang: SiteLang; samples?: readonly SampleCall[] }) {
  if (samples.length === 0) return null;
  return (
    <section className="sec sec-white" id="sample-calls" aria-labelledby="sample-calls-h">
      <div className="wrap">
        <header className="sec-head">
          <p className="sec-eye">{t("v9.smp.eye")}</p>
          <h2 id="sample-calls-h" className="sec-h2">{t("v9.smp.h")}</h2>
          <p className="sec-sub">{t("v9.smp.sub")}</p>
        </header>
        <SampleCallsLazy
          samples={samples}
          titleLang={lang}
          words={{ play: t("v9.smp.play"), pause: t("v9.smp.pause"), seek: t("v9.smp.seek"), time: t("v9.smp.time"), show: t("v9.smp.show"), hide: t("v9.smp.hide"), label: t("v9.smp.label"), failed: t("v9.smp.failed"), who: { assistant: t("v9.smp.who.assistant"), customer: t("v9.smp.who.customer") } }}
        />
      </div>
    </section>
  );
}
