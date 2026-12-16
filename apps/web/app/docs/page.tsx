import { notFound, permanentRedirect } from "next/navigation";

import { developerDocs } from "@/lib/screens/flag";

/** `/docs`: the address a developer guesses first; it leads to the developer reference (`/developers`). Off (DEVELOPER_DOCS): a 404, as before. */
export default function DocsRoute() {
  if (!developerDocs()) notFound();
  permanentRedirect("/developers");
}
