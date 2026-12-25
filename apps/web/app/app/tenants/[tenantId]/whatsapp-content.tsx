import Link from "next/link";
import { redirect } from "next/navigation";
import type { ComponentType } from "react";

import { PartProblem } from "@/components/v2/app/cc/PartProblem";
import { doorNote } from "@/components/v2/app/door/DoorNote";
import type { ConnectWhatsapp } from "@/components/v2/app/whatsapp/ConnectWhatsapp";
import { FullLoadGuard } from "@/components/v2/app/whatsapp/FullLoadGuard";
import { appT } from "@/i18n/app";
import { wordsFor } from "@/i18n/app-words";
import type { Lang } from "@/i18n/lang";
import { ApiAuthError } from "@/lib/api/client";
import { escalate } from "@/lib/api/failure";
import { settle } from "@/lib/api/part";
import { getConnectConfig, getWhatsappAccount, listIgnoredNumbers } from "@/lib/api/whatsapp";
import { IgnoredNumbers, NumberUseCard } from "@/components/v2/app/whatsapp/NumberUse";

import { setNumberUseAction, unignoreNumberAction } from "./chats/customer-actions";
import { sendOnRequestScreens, waProviderScreens } from "@/lib/screens/flag";

import { activateWhatsappAction, connectWithFacebookAction, disableWhatsappAction, disconnectWhatsappAction, saveWhatsappAction } from "./integrations/whatsapp/actions";

/**
 * The WhatsApp number's whole setup (job CC): its state, the Owner's details and switches, and the links to what goes with it. ONE function so the WhatsApp page and the panel of "Connect your tools" show exactly the same thing.
 * `Form` is the client form: the page imports it directly, the panel passes a lazy one (it is not part of the list's first load). Callers check the role first (Owner and Admin).
 */
export async function whatsappContent({ tenantId, token, role, lang, Form }: { tenantId: string; token: string; role: string; lang: Lang; Form: ComponentType<React.ComponentProps<typeof ConnectWhatsapp>> }) {
  const t = appT(lang);
  let account, config, door;
  try {
    // the real-data door's one line (the Owner only): a new workspace ignores real customers' WhatsApp messages until its Owner opens it (the owner's own test, 17 Dec 2026)
    // (no "needs your second step first" line any more: the API asks for the second code only from people who turned it on, and the sign-in asks them; audit, 17 Dec 2026)
    [account, config, door] = await Promise.all([settle(() => getWhatsappAccount(token, tenantId)), role === "owner" ? getConnectConfig(token, tenantId) : Promise.resolve(null), doorNote({ token, tenantId, role, lang })]);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    escalate(error);
    throw error;
  }
  const words = wordsFor(lang, ["wa.", "apierr.", "problem.", "today.lang.", "nu.", "ig."], ["dta.btn.working", "nc.err", "nc.unknown", "nc.forbidden", "nc.confirm.cancel", "today.err.mfa"]);
  // "Do you also use this number for private chats?" for an ACTIVE number (Owner, Admin) on an API that has the question (an older one has no `number_use`: nothing is drawn); the Owner's ignored numbers whatever the account's state (review of #1733)
  const askUse = account.ok && account.data.configured && account.data.status === "active" && account.data.number_moved !== true && account.data.number_use !== undefined && (role === "owner" || role === "admin");
  const ignoredRead = role === "owner" && account.ok ? await settle(() => listIgnoredNumbers(token, tenantId)) : null;
  // a 404 = an API from before #1719 (nothing is drawn); any other failure says in one line that the list can't be shown
  const ignored = ignoredRead === null || (!ignoredRead.ok && ignoredRead.kind === "not_found") ? null : ignoredRead;
  return (
    <>
      <FullLoadGuard /> {/* Meta's popup answers back only on a page loaded for real (#1699): reloads once after an in-app move */}
      {door}
      {account.ok ? (
        <Form
          words={words}
          account={account.data}
          canEdit={role === "owner"}
          door={door}
          signup={{ config, connect: connectWithFacebookAction.bind(null, tenantId) }}
          actions={{ save: saveWhatsappAction.bind(null, tenantId), activate: activateWhatsappAction.bind(null, tenantId), disable: disableWhatsappAction.bind(null, tenantId), disconnect: disconnectWhatsappAction.bind(null, tenantId) }}
        />
      ) : (
        <PartProblem kind={account.kind} retryAfter={account.retryAfter} words={words} title={t("wa.state.title")} />
      )}
      {askUse && account.ok && account.data.configured ? <NumberUseCard words={words} initial={account.data.number_use ?? null} set={setNumberUseAction.bind(null, tenantId)} /> : null}
      {ignored ? <IgnoredNumbers words={words} items={ignored.ok ? ignored.data : null} undo={unignoreNumberAction.bind(null, tenantId)} /> : null}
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
