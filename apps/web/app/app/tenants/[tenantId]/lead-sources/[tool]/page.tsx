import { notFound } from "next/navigation";

import { StepScreen } from "@/components/v2/app/connect/steps";
import { BRAND_NAME } from "@/design/brand";
import { getLang } from "@/i18n/get-lang";
import { readSetupState } from "@/lib/api/support-requests";
import { STEP_TOOLS } from "@/lib/connectors/unified";

import { sendSetupRequestAction } from "../../support-request-actions";
import { connectV2Screens } from "@/lib/screens/flag";

import { leadDeskContext } from "../../lead-desk-prelude";
import { stepContent, type StepTool } from "../../step-content";

export const metadata = { title: `Connect your tools · ${BRAND_NAME}` };
export const dynamic = "force-dynamic";

/**
 * /app/tenants/[tenantId]/lead-sources/[tool] (Owner and Admin; CONNECT_V2_SCREENS): the step screen of one tool: `sheet`, `form`, `facebook` or `whatsapp`. A numbered list, the step you are on open, the exact thing to copy in a quiet box,
 * Test it with a plain result. It calls what the old pages call (this app's cards route, the Add leads actions); nothing new on the API. Any other name is "not found".
 */
export default async function ConnectToolRoute({ params, searchParams }: PageProps<"/app/tenants/[tenantId]/lead-sources/[tool]">) {
  const { tenantId, tool } = await params;
  const { meta } = await searchParams;
  if (!connectV2Screens() || !(STEP_TOOLS as readonly string[]).includes(tool)) notFound();
  const got = await leadDeskContext(tenantId, ["owner", "admin"]);
  if (!got.ok) return got.page;
  const token = got.ctx.accessToken;
  const role = got.ctx.role === "owner" ? "owner" : "admin";
  const lang = await getLang();
  const base = `/app/tenants/${tenantId}`;
  const content = await stepContent({ tenantId, tool: tool as StepTool, token, role, lang, meta: typeof meta === "string" ? meta : undefined });
  if (!content) notFound();
  const { body, aside, words, titleKey, sub } = content;
  const requests = await readSetupState(token, tenantId);
  const setupBox = requests ? { send: sendSetupRequestAction.bind(null, tenantId), byTool: requests } : null;
  return (
    <StepScreen words={words} base={base} title={words[titleKey] ?? ""} sub={sub} aside={aside.map((k) => words[k] ?? "")} setupTool={tool} setupBox={setupBox}>
      {body}
    </StepScreen>
  );
}
