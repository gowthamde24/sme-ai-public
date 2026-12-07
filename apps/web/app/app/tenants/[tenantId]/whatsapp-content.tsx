import Link from "next/link";
import { redirect } from "next/navigation";
import type { ComponentType } from "react";

import { PartProblem } from "@/components/v2/app/cc/PartProblem";
import { SecondStepNotice } from "@/components/v2/app/security/SecondStepNotice";
import type { ConnectWhatsapp } from "@/components/v2/app/whatsapp/ConnectWhatsapp";
import { appT } from "@/i18n/app";
import { wordsFor } from "@/i18n/app-words";
import type { Lang } from "@/i18n/lang";
import { ApiAuthError } from "@/lib/api/client";
import { escalate } from "@/lib/api/failure";
import { getAccountSecurity } from "@/lib/api/pack";
import { settle } from "@/lib/api/part";
import { getConnectConfig, getWhatsappAccount } from "@/lib/api/whatsapp";
import { sendOnRequestScreens, waProviderScreens } from "@/lib/screens/flag";

import { activateWhatsappAction, connectWithFacebookAction, disableWhatsappAction, disconnectWhatsappAction, saveWhatsappAction } from "./integrations/whatsapp/actions";

/**
 * The WhatsApp number's whole setup (job CC): its state, the Owner's details and switches, and the links to what goes with it. ONE function so the WhatsApp page and the panel of "Connect your tools" show exactly the same thing.
 * `Form` is the client form: the page imports it directly, the panel passes a lazy one (it is not part of the list's first load). Callers check the role first (Owner and Admin).
 */
export async function whatsappContent({ tenantId, token, role, lang, Form }: { tenantId: string; token: string; role: string; lang: Lang; Form: ComponentType<React.ComponentProps<typeof ConnectWhatsapp>> }) {
  const t = appT(lang);
  let account, security, config;
  try {
    [account, security, config] = await Promise.all([settle(() => getWhatsappAccount(token, tenantId)), getAccountSecurity(token).catch(() => null), role === "owner" ? getConnectConfig(token, tenantId) : Promise.resolve(null)]);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    escalate(error);
    throw error;
  }
  const words = wordsFor(lang, ["wa.", "apierr.", "problem.", "today.lang."], ["dta.btn.working"]);
  return (
    <>
      {security?.level === "aal1" && security.neededFor.includes("whatsapp_connect") && role === "owner" ? <SecondStepNotice message={t("sec.notice.whatsapp")} t={t} /> : null}
      {account.ok ? (
        <Form
          words={words}
          account={account.data}
          canEdit={role === "owner"}
          signup={{ config, connect: connectWithFacebookAction.bind(null, tenantId) }}
          actions={{ save: saveWhatsappAction.bind(null, tenantId), activate: activateWhatsappAction.bind(null, tenantId), disable: disableWhatsappAction.bind(null, tenantId), disconnect: disconnectWhatsappAction.bind(null, tenantId) }}
        />
      ) : (
        <PartProblem kind={account.kind} retryAfter={account.retryAfter} words={words} title={t("wa.state.title")} />
      )}
      {sendOnRequestScreens() === "off" ? null : (
        <p className="m-0 text-base">
          <Link href={`/app/tenants/${tenantId}/integrations/whatsapp/send-on-request`} prefetch={false} className="inline-flex min-h-11 items-center font-semibold text-brand-text underline underline-offset-4">
            {wordsFor(lang, ["so.link"])["so.link"]}
          </Link>
        </p>
      )}
      {waProviderScreens() === "off" ? null : (
        <p className="m-0 text-base">
          <Link href={`/app/tenants/${tenantId}/integrations/whatsapp/providers`} prefetch={false} className="inline-flex min-h-11 items-center font-semibold text-brand-text underline underline-offset-4">
            {wordsFor(lang, ["wp.link"])["wp.link"]}
          </Link>
        </p>
      )}
      <p className="m-0 text-base text-muted" data-part="templates-moved">
        {t("wa.tpl.moved")}{" "}
        <Link href={`/app/tenants/${tenantId}/chats/templates`} className="font-semibold text-brand-text underline underline-offset-4">
          {t("wa.tpl.moved.link")}
        </Link>
      </p>
    </>
  );
}
