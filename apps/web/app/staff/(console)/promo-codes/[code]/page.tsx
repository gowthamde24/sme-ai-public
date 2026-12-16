import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";

import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { loadStaff } from "@/lib/staff/load";
import { isCode, readRedemptions } from "@/lib/staff/promo";
import { TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Who used a code · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

const rupees = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
const when = (iso: string) => (iso ? new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit", timeZone: "Asia/Kolkata" }) : "–");

/** Staff console, one promo code's redemptions (owner, support, finance): the business, when, how much free credit. Read only. */
export default async function PromoRedemptionsPage({ params }: PageProps<"/staff/promo-codes/[code]">) {
  const state = await loadStaff();
  if (!state.ok) return null;
  const { overview, keep } = state.data;
  if (overview.role === "viewer") return <InlineScreen title={TEXT.noAccessTitle} body={TEXT.noAccessBody} keep={keep} />;
  const code = (await params).code.toUpperCase();
  if (!isCode(code)) return <InlineScreen title={TEXT.unavailableTitle} body="There is no such code." keep={keep} />;
  const got = await readRedemptions(overview.role, code);
  if (!got.ok && got.failure === "signed_out") redirect("/staff/signed-out");
  const total = got.ok ? got.data.reduce((s, r) => s + r.creditPaise, 0) : 0;
  return (
    <>
      <Topbar title={`Code ${code}`} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <div className="sc-analysis" data-part="promo-redemptions">
        <p>
          <Link href={`/staff/promo-codes${keep}`} prefetch={false}>← Promo codes</Link>
        </p>
        {!got.ok ? (
          <InlineScreen title={TEXT.unavailableTitle} body={got.ref ? `${TEXT.unavailableBody} (${got.ref})` : TEXT.unavailableBody} keep={keep} />
        ) : (
          <section className="sc-card sc-pad" aria-label="Who used it">
            <h2 className="sc-h2">Who used it <span className="sc-pill">{got.data.length}</span></h2>
            <p className="sc-note">{rupees(total)} of free credit given with this code.</p>
            {got.data.length === 0 ? (
              <p className="sc-mut sc-quiet">Nobody yet.</p>
            ) : (
              <ul className="sc-rows">
                {got.data.map((r) => (
                  <li key={`${r.tenantId}-${r.redeemedAt}`}>
                    <div><b>{r.business}</b><small className="sc-mut">{when(r.redeemedAt)}</small></div>
                    <div className="sc-rowtags"><span className="sc-pill ok">{rupees(r.creditPaise)}</span></div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}
      </div>
    </>
  );
}
