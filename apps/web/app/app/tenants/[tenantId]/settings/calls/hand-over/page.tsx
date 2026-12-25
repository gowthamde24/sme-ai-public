import Link from "next/link";
import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { HandOverChoice } from "@/components/v2/app/hand-over/LazyHandOverChoice";
import { PageTop } from "@/components/v2/app/parts";
import { link, mutedText, pageMain, surface } from "@/components/v2/app/ui";
import { BRAND_NAME } from "@/design/brand";
import { getHandOver } from "@/lib/api/hand-over";
import { requireUser } from "@/lib/auth/session";

import { saveHandOverAction } from "../../../hand-over-actions";
import { groupContext } from "../../group";

export const metadata: Metadata = { title: `When a caller asks for a person · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/** Settings > Calls and messages > When a caller asks for a person (Owner and Admin read, the Owner saves). Not there while the deployment cannot connect calls; a read that fails says so. */
export default async function HandOverRoute({ params }: PageProps<"/app/tenants/[tenantId]/settings/calls/hand-over">) {
  const { tenantId } = await params;
  const { words, admin, role, base, lang } = await groupContext(tenantId);
  if (!admin) notFound();
  const user = await requireUser();
  const setting = await getHandOver(user.accessToken, tenantId).catch(() => null);
  if (setting && !setting.available) notFound();
  return (
    <main className={pageMain}>
      <PageTop title={words["sg.ho.title"] ?? "When a caller asks for a person"} />
      <p className="mt-3">
        <Link href={`${base}/settings/calls`} className={link}>
          {words["sg.tr.back"] ?? "Back"}
        </Link>
      </p>
      <section className={`${surface} mt-4 max-w-3xl`}>
        {setting ? <HandOverChoice words={words} lang={lang} initial={setting} canEdit={role === "owner"} save={saveHandOverAction.bind(null, tenantId)} /> : <p className={`${mutedText} m-0`}>{words["sg.v.unread"]}</p>}
      </section>
    </main>
  );
}
