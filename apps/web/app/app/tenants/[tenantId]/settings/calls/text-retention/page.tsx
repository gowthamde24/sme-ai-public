import Link from "next/link";
import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { PageTop } from "@/components/v2/app/parts";
import { TextRetentionChoice } from "@/components/v2/app/text-retention/LazyTextRetentionChoice";
import { link, mutedText, pageMain, surface } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { getTextRetention } from "@/lib/api/text-retention";
import { requireUser } from "@/lib/auth/session";

import { saveTextRetentionAction } from "../../../retention-actions";
import { groupContext } from "../../group";

export const metadata: Metadata = { title: `How long call text is kept · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * Settings > Calls and messages > How long call text is kept (Owner and Admin read, the Owner saves; C1's GET/PUT /calls/text-retention). One honest line, five choices, ONE Save. A read that fails says so and draws no choices (never a guess
 * of what is kept).
 */
export default async function TextRetentionRoute({ params }: PageProps<"/app/tenants/[tenantId]/settings/calls/text-retention">) {
  const { tenantId } = await params;
  const { words, admin, role, base } = await groupContext(tenantId);
  if (!admin) notFound();
  const user = await requireUser();
  const retention = await getTextRetention(user.accessToken, tenantId).catch(() => null);
  return (
    <main className={pageMain}>
      <PageTop title={words["sg.tr.title"] ?? "How long call text is kept"} />
      <p className="mt-3">
        <Link href={`${base}/settings/calls`} className={link}>
          {words["sg.tr.back"] ?? "Back"}
        </Link>
      </p>
      <section className={`${surface} mt-4 max-w-3xl`}>
        {retention ? <TextRetentionChoice words={words} initial={retention} canEdit={role === "owner"} save={saveTextRetentionAction.bind(null, tenantId)} setupHref={`${base}/settings/all?section=assistant`} /> : <p className={`${mutedText} m-0`}>{words["sg.v.unread"]}</p>}
      </section>
    </main>
  );
}
