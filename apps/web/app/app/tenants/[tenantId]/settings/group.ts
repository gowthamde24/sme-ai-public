import { notFound, redirect } from "next/navigation";

import type { SettingsRow } from "@/components/v2/app/settings-groups/SettingsRows";
import { wordsFor } from "@/i18n/app-words";
import { getLang } from "@/i18n/get-lang";
import { ApiAuthError, ApiRequestError, fetchTenant } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { escalate } from "@/lib/api/failure";
import { requireUser } from "@/lib/auth/session";

/** What every settings group page needs: the signed-in person, their role in this workspace, the language and the words (`sg.`). A rejected session goes to sign-in; an unknown workspace is a 404. */
export async function groupContext(tenantId: string): Promise<{ lang: Awaited<ReturnType<typeof getLang>>; role: string; admin: boolean; base: string; words: Record<string, string> }> {
  const user = await requireUser();
  if (!isCanonicalUuid(tenantId)) notFound();
  let role: string;
  try {
    role = (await fetchTenant(user.accessToken, tenantId)).role;
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    if (error instanceof ApiRequestError && error.status === 404) notFound();
    escalate(error);
    throw error;
  }
  const lang = await getLang();
  return { lang, role, admin: role === "owner" || role === "admin", base: `/app/tenants/${tenantId}`, words: wordsFor(lang, ["sg."]) };
}

/** A row from the group's words: `sg.row.<id>` is the title and `sg.row.<id>.d` the one plain sentence. */
export const rowOf = (words: Record<string, string>, id: string, href: string): SettingsRow => ({ id, title: words[`sg.row.${id}`] ?? id, line: words[`sg.row.${id}.d`] ?? "", href });
