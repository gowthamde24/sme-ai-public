import { BRAND_NAME } from "@/design/brand";
import { requireUser } from "@/lib/auth/session";
import { isCanonicalUuid } from "@/lib/api/crm";
import { sellsPhotoItems } from "@/lib/packs/item-words";
import { readPackCached } from "@/lib/packs/read";

import { catalogueWords } from "./catalogue-words";

/** The browser tab of the add and edit pages: "Add a saree" as ever, or the business type's own word ("Add a dish"). English, like every tab title. */
export async function formTitle(tenantId: string, saree: string, key: string): Promise<string> {
  const user = await requireUser();
  const pack = isCanonicalUuid(tenantId) ? await readPackCached(user.accessToken, tenantId).catch(() => null) : null;
  return `${sellsPhotoItems(pack) ? (catalogueWords("en", false, pack)[key] ?? "Catalogue") : saree} · ${BRAND_NAME}`;
}
