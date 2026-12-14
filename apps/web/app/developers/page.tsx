import type { Metadata } from "next";

import { DevDocsScreen, devDocsMetadata } from "@/components/v2/site/v9/dev-docs-route";

/** `/developers`: the public developer reference in English, behind DEVELOPER_DOCS=1 (`/te|hi|kn/developers`: app/[first]/[second]). Off: a 404. */
export async function generateMetadata(): Promise<Metadata> {
  return devDocsMetadata("en");
}

export default async function DevelopersRoute() {
  return DevDocsScreen({ lang: "en" });
}
