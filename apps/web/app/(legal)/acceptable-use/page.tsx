import type { Metadata } from "next";

import { SiteRoute, siteMetadataFor } from "../../site-route";

export async function generateMetadata(): Promise<Metadata> {
  return siteMetadataFor(["acceptable-use"]);
}

export const dynamic = "force-dynamic";

/**
 * /acceptable-use: the public site's short page (the one the footer links to); it links to the full policy at /acceptable-use/policy. This address has a route file of its own, which is chosen before the
 * public site's catch-all: while it answered 404 off staging, the footer link was dead on stack19.com (found 30 Nov 2026).
 */
export default function AcceptableUsePage() {
  return <SiteRoute segments={["acceptable-use"]} />;
}
