import { withPackGoalWords } from "@/lib/outreach/goals";
import Link from "next/link";
import { notFound } from "next/navigation";

import { BatchView } from "@/components/v2/app/outreach/BatchView";
import { PageTop } from "@/components/v2/app/parts";
import { backLink, pageMain } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { isCanonicalUuid } from "@/lib/api/crm";
import { readBatch, readItems } from "@/lib/outreach/source";
import { notSentWords } from "@/lib/outbox/not-sent-words";
import { channelNames } from "@/lib/outreach/words";
import { outreachScreens } from "@/lib/screens/flag";

import { leadContext } from "../../../lead-context";
import { approveBatchAction, batchControlAction, excludeAction } from "../../../outreach-actions";

export const metadata = { title: `A plan for your leads · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * /app/tenants/[tenantId]/outreach/batches/[batchId] (night 4, part A3): ONE plan, the way it is shown wherever it comes from. While it waits it is the plan card with ONE "Approve all" (Owner, second factor); once approved it shows
 * the progress and the people, with pause, resume and cancel. In test mode the calls are simulated and the card says so.
 */
export default async function BatchPage({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/outreach/batches/[batchId]">) {
  const { tenantId, batchId } = await params;
  if (!isCanonicalUuid(batchId)) notFound();
  const got = await leadContext(tenantId, { roles: ["owner", "admin", "sales"], on: outreachScreens() !== "off" });
  if (!got.ok) return got.page;
  const { accessToken, userId, tenant } = got.ctx;
  const ctx = { token: accessToken, tenantId, userId };
  // the people come 50 at a time: ?after= is the API's own cursor. The first page is read as well then: the plan card counts the people left out there
  const query = await searchParams;
  const after = typeof query.after === "string" && query.after.length <= 200 && query.after !== "" ? query.after : null;
  const [answer, items, first] = await Promise.all([readBatch(ctx, batchId), readItems(ctx, batchId, after), after ? readItems(ctx, batchId) : null]);
  if (!answer) notFound();
  const lang = await getLang();
  const words = withPackGoalWords({ ...wordsFor(lang, ["ol.", "pc.", "ld.goal.", "ld.source.", "tk.ms."], ["il.first_page", "cv6.retry"]), ...notSentWords(lang) }, got.ctx.pack?.packId);
  const base = `/app/tenants/${tenantId}`;
  const { batch, plan } = answer;
  // a plan that has run has no days left to name: say the hours, never "to , in your calling hours"
  const when = plan.windowFrom && plan.windowTo ? (words["ol.when"] ?? "{from} to {to}").replace("{from}", plan.windowFrom).replace("{to}", plan.windowTo) : (words["ol.when.hours"] ?? "In your calling hours");
  return (
    <main className={pageMain} lang={lang}>
      <PageTop title={batch.name} sub={words["ol.batch.sub"] ?? ""} />
      <p className="mt-3">
        <Link href={`${base}/outreach`} className={backLink}>
          {words["ol.back"]}
        </Link>
      </p>
      <div className="mt-6 max-w-3xl">
        <BatchView
          key={after ?? "first"}
          words={words}
          initial={answer}
          items={items?.items ?? null}
          leftOut={first?.items}
          paging={{ open: after !== null || query.people === "1", first: after ? "?people=1#people" : null, next: items?.nextCursor ? `?people=1&after=${encodeURIComponent(items.nextCursor)}#people` : null }}
          canApprove={tenant.role === "owner"}
          canDecide={tenant.role === "owner" || tenant.role === "admin"}
          canCancel={tenant.role === "owner"}
          simulated
          channelWords={channelNames(words)}
          goalWord={`ld.goal.${batch.goal}`}
          whenText={when}
          securityHref="/app/security"
          addLeadsHref={`${base}/import`}
          actions={{ exclude: excludeAction.bind(null, tenantId, batchId), approve: approveBatchAction.bind(null, tenantId, batchId), control: batchControlAction.bind(null, tenantId, batchId) }}
        />
      </div>
    </main>
  );
}
