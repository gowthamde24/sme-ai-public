import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { InvoiceRegister, type RegisterFilters } from "@/components/v2/app/staff/Invoices";
import { InlineScreen } from "@/components/v2/app/staff/PlainScreens";
import { Topbar } from "@/components/v2/app/staff/Topbar";
import { INVOICE_KINDS } from "@/lib/staff/invoices";
import { readPeriod } from "@/lib/staff/invoice-periods";
import { loadStaff, staffSource } from "@/lib/staff/load";
import { MONEY, TEXT } from "@/lib/staff/words";

export const metadata: Metadata = { title: "Invoices · Staff console · Stack19", robots: { index: false, follow: false, nocache: true } };
export const dynamic = "force-dynamic";

const one = (v: string | string[] | undefined): string | undefined => (Array.isArray(v) ? v[0] : v);

/** Staff console, the invoice register (owner and finance; the API decides): a month, quarter, financial year or two dates; totals of the whole range; CSV and ZIP; a credit note against one invoice. */
export default async function InvoicesPage({ searchParams }: PageProps<"/staff/invoices">) {
  const state = await loadStaff();
  if (!state.ok) return null; // the layout drew the reason
  const { overview, keep } = state.data;
  if (overview.role === "support") return <InlineScreen title={MONEY.notRoleTitle} body={MONEY.notRole} keep={keep} />;
  const raw = await searchParams;
  const params = Object.fromEntries(Object.entries(raw).map(([k, v]) => [k, one(v)]));
  const filters: RegisterFilters = {
    period: readPeriod(params, new Date()),
    kind: INVOICE_KINDS.find((k) => k === params.kind) ?? null,
    q: (params.q ?? "").trim().slice(0, 80),
    cursor: params.cursor && params.cursor.length <= 400 ? params.cursor : null,
    keepRole: keep ? (params.role ?? null) : null,
  };
  const { source } = await staffSource();
  const register = await source.invoices({ from: filters.period.from, to: filters.period.to, kind: filters.kind, q: filters.q, cursor: filters.cursor });
  if (!register.ok) {
    if (register.failure === "signed_out") redirect("/staff/signed-out");
    if (register.failure === "no_access") return <InlineScreen title={MONEY.notRoleTitle} body={MONEY.notRole} keep={keep} />;
    return <InlineScreen title={TEXT.unavailableTitle} body={TEXT.unavailableBody} keep={keep} />;
  }
  return (
    <>
      <Topbar title={MONEY.title} envLabel={overview.environment.label} generatedAt={overview.generatedAt} />
      <InvoiceRegister filters={filters} register={register.data} download={params.download ?? null} />
    </>
  );
}
