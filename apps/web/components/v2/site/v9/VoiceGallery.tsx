import type { SiteT } from "@/i18n/site";
import type { SiteLang } from "@/i18n/lang";
import { voiceGalleryOn } from "@/lib/site/voice-gallery";

import { GalleryOpenerLazy } from "./lazy";

/** The home page's "Hear all the voices" section: drawn only when the gallery is switched on and its files are there (lib/site/voice-gallery.ts). Only a button is in the page: the list and the player come when it is pressed. */
export function V9VoiceGallery({ t, lang, on = voiceGalleryOn() }: { t: SiteT; lang: SiteLang; on?: boolean }) {
  if (!on) return null;
  return (
    <section className="sec sec-white" id="all-voices" aria-labelledby="all-voices-h">
      <div className="wrap">
        <header className="sec-head">
          <p className="sec-eye">{t("v9.vg.eye")}</p>
          <h2 id="all-voices-h" className="sec-h2">{t("v9.vg.h")}</h2>
          <p className="sec-sub">{t("v9.vg.sub")}</p>
        </header>
        <GalleryOpenerLazy
          first={lang}
          words={{ open: t("v9.vg.open"), close: t("v9.vg.close"), label: t("v9.vg.label"), tag: t("v9.vg.tag"), play: t("v9.vg.play"), stop: t("v9.vg.stop"), lang: t("v9.vg.lang"), female: t("v9.vg.female"), male: t("v9.vg.male"), loading: t("v9.vg.loading"), failed: t("v9.vg.failed"), failedOne: t("v9.vg.failedone") }}
        />
      </div>
    </section>
  );
}
