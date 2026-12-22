import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { MissingCard } from "@/components/v2/app/staff/MissingCard";
import { ExpiryForm, ExpiryRemove } from "@/components/v2/app/staff/NumbersForms";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { WaitingForNumbers } from "@/components/v2/app/staff/WaitingForNumbers";
import { CTL } from "@/lib/staff/control-words";
import { dateTime, shortDate } from "@/lib/staff/format";
import { loadStaff } from "@/lib/staff/load";
import { type ProviderExpiry, type TelephonyStock, canChangeExpiries, canSeeNumbers, canTellWaiting, readExpiries, readStock, readWaiting } from "@/lib/staff/numbers";
import { NUM, rupees } from "@/lib/staff/numbers-words";
import Link from "next/link";
import { TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Numbers and channels · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

const when = (iso: string | null) => (iso ? ` · ${NUM.seen(dateTime(iso))}` : "");
const dayText = (d: string) => shortDate(`${d}T00:00:00Z`);
const left = (n: number) => (n < 0 ? `${-n} day${n === -1 ? "" : "s"} ago` : n === 0 ? "today" : `in ${n} day${n === 1 ? "" : "s"}`);

function Stock({ s }: { s: TelephonyStock }) {
  const provider = s.walletProvider ? (NUM.provider[s.walletProvider] ?? s.walletProvider) : NUM.walletUnknownProvider;
  const retired = s.walletProvider === "plivo";
  const low = !retired && s.walletInr !== null && s.walletInr < s.lowLimitInr;
  const forSale = s.forSale ? NUM.forSaleText(s.forSale.mobile === null ? NUM.notRead : s.forSale.atLeast && s.forSale.mobile >= 100 ? NUM.orMore(s.forSale.mobile) : String(s.forSale.mobile), s.forSale.landline === null ? NUM.notRead : s.forSale.atLeast && s.forSale.landline >= 100 ? NUM.orMore(s.forSale.landline) : String(s.forSale.landline)) : null;
  return (
    <>
      <section className="sc-card sc-pad" aria-label={NUM.stockTitle} data-part="stock">
        <h2 className="sc-h2">{NUM.stockTitle}</h2>
        <ul className="sc-list">
          <li className="sc-li"><span>{NUM.freeChannels}</span><b data-part="free-channels">{s.freeChannels === null ? NUM.notRead : s.freeChannels}<small>{when(s.channelsSeenAt)}</small></b></li>
          <li className="sc-li">
            <span>{retired ? NUM.retiredWallet : NUM.plivoWallet(provider)}</span>
            <b data-part="wallet">{s.walletInr === null ? NUM.notRead : rupees(s.walletInr)} {low ? <span className="sc-pill bad">{NUM.belowLimit}</span> : null}<small>{when(s.walletSeenAt)}</small></b>
          </li>
        </ul>
        {retired ? null : <p className="sc-note">{NUM.lowLimit(rupees(s.lowLimitInr))}</p>}
      </section>
      <section className="sc-card sc-pad" aria-label={NUM.vlTitle} data-part="voicelink">
        <h2 className="sc-h2">{NUM.vlTitle}</h2>
        {s.voicelinkReason ? <p className="sc-note-inline" data-part="voicelink-reason">{NUM.reason[s.voicelinkReason]}</p> : null}
        <ul className="sc-list">
          <li className="sc-li"><span>{NUM.vlWallet}</span><b data-part="vl-wallet">{s.voicelinkWalletInr === null ? NUM.notRead : rupees(s.voicelinkWalletInr)}</b></li>
          <li className="sc-li"><span>{NUM.vlChannels}</span><b>{s.voicelinkFreeChannels === null ? NUM.notRead : s.voicelinkFreeChannels}</b></li>
          <li className="sc-li"><span>{NUM.forSale}</span><b data-part="for-sale">{forSale ?? NUM.notRead}<small>{s.forSale ? when(s.forSale.seenAt) : ""}</small></b></li>
        </ul>
        <h3 className="sc-h2">{NUM.ourTitle}</h3>
        {s.ourNumbers.length === 0 ? <p className="sc-mut">{NUM.ourNone}</p> : (
          <ul className="sc-rows" data-part="our-numbers">
            {s.ourNumbers.map((n) => (
              <li key={n.display}>
                <div><b>{n.display}</b><small className="sc-mut">{n.type ?? ""}{n.type ? " · " : ""}{n.expiresOn ? NUM.expiresOn(`${dayText(n.expiresOn)}${n.daysLeft === null ? "" : ` (${left(n.daysLeft)})`}`) : NUM.noDate}</small></div>
                <div className="sc-rowtags">
                  {n.expired ? <span className="sc-pill bad">{NUM.expired}</span> : null}
                  <span className={`sc-pill ${n.inUse ? "ok" : ""}`}>{n.inUse ? NUM.inUse : NUM.free}</span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  );
}

const TONE = { ok: "ok", warn: "warn", soon: "bad", past: "bad" } as const;
const toneOf = (state: keyof typeof TONE) => TONE[state];
function Expiries({ items, owner }: { items: ProviderExpiry[]; owner: boolean }) {
  return (
    <section className="sc-card sc-pad" aria-label={NUM.expTitle} data-part="expiries">
      <h2 className="sc-h2">{NUM.expTitle}</h2>
      <p className="sc-note">{NUM.expIntro}</p>
      {items.length === 0 ? <p className="sc-mut">{NUM.expNone}</p> : (
        <ul className="sc-rows">
          {items.map((x) => (
            <li key={x.id} data-expiry={x.id}>
              <div><b>{x.label}</b><small className="sc-mut">{NUM.provider[x.provider]} · {NUM.kind[x.kind]} · {NUM.expiresOn(`${dayText(x.expiresOn)} (${left(x.daysLeft)})`)}</small></div>
              <div className="sc-rowtags">
                {x.state ? <span className={`sc-pill ${toneOf(x.state)}`}>{NUM.state[x.state]}</span> : null}
                {owner ? <ExpiryRemove id={x.id} label={x.label} /> : null}
              </div>
            </li>
          ))}
        </ul>
      )}
      {owner ? (
        <>
          <h3 className="sc-h2">{NUM.setTitle}</h3>
          <p className="sc-note">{NUM.setIntro}</p>
          <ExpiryForm />
        </>
      ) : null}
    </section>
  );
}

/**
 * Staff console, "Numbers and channels" (C1's admin-numbers-channels.md, 16 Dec 2026): the free channels and the provider balance as the worker last recorded them (today the Plivo account), VoiceLink's live wallet, channels,
 * numbers for sale and our numbers with their dates (and in words why a live figure is empty), and the expiry dates. Read: owner, support, finance; the owner sets and removes dates. The platform switches moved to the Platform page (18 Dec 2026). A read this server does not have yet says
 * "Not available yet" in its place.
 */
export default async function NumbersPage() {
  const state = await loadStaff();
  if (!state.ok) return null;
  const { overview, keep } = state.data;
  const role = overview.role;
  if (!canSeeNumbers(role)) return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  const [stock, expiries, waiting] = await Promise.all([readStock(role), readExpiries(role), readWaiting(role)]);
  if ([stock, expiries, waiting].some((r) => !r.ok && r.failure === "signed_out")) redirect("/staff/signed-out");
  return (
    <>
      <Topbar title={NUM.title} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="numbers">
        <p className="sc-note">{NUM.intro}</p>
        {stock.ok ? <Stock s={stock.data} /> : <MissingCard got={stock} title={NUM.stockTitle} />}
        {/* the businesses waiting for mobile numbers (C1's PR-12); a server without the read (404) shows nothing */}
        {waiting.ok ? <WaitingForNumbers items={waiting.data} can={canTellWaiting(role)} /> : waiting.failure === "not_found" ? null : <MissingCard got={waiting} title={CTL.waitingTitle} />}
        {expiries.ok ? <Expiries items={expiries.data} owner={canChangeExpiries(role)} /> : <MissingCard got={expiries} title={NUM.expTitle} />}
        <p className="sc-note" data-part="switches-moved">The number picker and the WhatsApp brake are on the <Link href={`/staff/platform${keep}`} prefetch={false}>Platform</Link> page, with the other platform switches.</p>
      </div>
    </>
  );
}
