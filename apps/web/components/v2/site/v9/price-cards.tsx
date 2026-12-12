import type { SiteKey, SiteT } from "@/i18n/site";
import { PUBLIC_PLANS, planVars } from "@/lib/site/plans";

const Tick = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="m20 6-11 11-5-5" />
  </svg>
);
const ticks = (t: SiteT, keys: readonly SiteKey[]) => (
  <ul>
    {keys.map((key) => (
      <li key={key}>
        <Tick />
        <span>{t(key)}</span>
      </li>
    ))}
  </ul>
);
const PAYG: readonly SiteKey[] = ["v9.price.inc.1", "v9.price.inc.2", "v9.price.inc.3", "v9.price.inc.4", "v9.price.inc.5", "v9.price.inc.6", "v9.price.inc.7"];
const VOLUME: readonly SiteKey[] = ["v9.price.vol.1", "v9.price.vol.2", "v9.price.vol.3"];

/**
 * The two ways to buy, the same on the home page and on /pricing (owner, 11 Dec 2026): Pay per use with its two prices (the minute first, the number under it) and what it includes, and High volume, whose price is
 * asked for. The numbers are lib/site/plans.ts. Server markup, no script.
 */
export function PriceCards({ t, start, talk, as: Name = "h3" }: { t: SiteT; start: { href: string; label: string }; /** the contact page */ talk: string; /** the heading level of a card's name */ as?: "h2" | "h3" }) {
  const v = planVars();
  const Sub = Name === "h2" ? "h3" : "h4";
  return (
    <>
      <p className="plan2-pill">{t("v9.price.free")}</p>
      <div className="plans2" data-part="plans">
        <article className="plan2 is-main" data-plan="payg">
          <Name>{PUBLIC_PLANS[0].name}</Name>
          <p className="plan2-for">{t("v9.price.payg.for")}</p>
          <p className="plan2-price" data-part="call-price">
            <b>₹{v.minute}</b> <span>{t("v9.price.minute")}</span>
          </p>
          <p className="plan2-plus" data-part="number-price">{t("v9.price.plus", v)}</p>
          <a href={start.href} className="btn-primary">
            {start.label}
          </a>
          <Sub>{t("v9.pricing.26")}</Sub>
          {ticks(t, PAYG)}
        </article>
        <article className="plan2" data-plan="volume">
          <Name>{t("v9.price.volume")}</Name>
          <p className="plan2-for">{t("v9.price.volume.for")}</p>
          <p className="plan2-price">
            <b>{t("v9.price.custom")}</b>
          </p>
          <p className="plan2-plus" aria-hidden="true"></p>
          <a href={talk} className="plan2-quiet">
            {t("v9.price.talk")}
          </a>
          {ticks(t, VOLUME)}
        </article>
      </div>
      <p className="plan2-fine">{t("v9.price.fine")}</p>
    </>
  );
}
