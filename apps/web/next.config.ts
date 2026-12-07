import path from "node:path";

import type { NextConfig } from "next";

import { securityHeaders } from "./lib/security/headers";

const PUBLIC_FILE_CACHE = "public, max-age=86400, stale-while-revalidate=604800";
// the sample list (100 KB, the same for everyone) was asked for again on every visit (max-age=0): five minutes is fresh, a day may be served while it is checked (site audit 5 Dec 2026, A7)
const SAMPLE_LIST_CACHE = "public, max-age=300, stale-while-revalidate=86400";

// job DE: the container image is built with NEXT_OUTPUT=standalone (deploy/Dockerfile.web): Next then traces what the server needs into .next/standalone, so the image holds that instead of the whole repository and every
// development package (1.3 GB to a fraction), which is most of a Cloud Run cold start. Off by default: `next dev`, `next start` and the demo scripts are unchanged. The tracing root is the repository for the same reason as the turbopack root below.
const repoRoot = path.resolve(import.meta.dirname, "../..");
const standalone = process.env.NEXT_OUTPUT === "standalone";

const nextConfig: NextConfig = {
  ...(standalone ? { output: "standalone" as const, outputFileTracingRoot: repoRoot } : {}),
  // Never advertise the framework.
  poweredByHeader: false,
  // job CL: `forbidden()` (a 403 page for a part the business type does not have, app/app/tenants/[tenantId]/template.tsx) is Next.js 16 experimental and off until asked for
  // the file upload (20 MB, base64 in the API call) goes through the proxy: Next buffers at most 10 MB of a body unless told otherwise
  experimental: { authInterrupts: true, proxyClientMaxBodySize: "30mb" },
  // job CM: the public paver calculator imports the quote engine's TypeScript (packages/quote-engine/ts, one level above this app, alias @quote-engine/construction); the bundler only reads files inside its root, so the root is the repository
  turbopack: { root: repoRoot },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: securityHeaders(process.env.NODE_ENV === "production"),
      },
      // the offline worker (job BL): always asked for again, so a new version is picked up at once; it may control the whole site
      {
        source: "/sw.js",
        headers: [
          { key: "Cache-Control", value: "no-cache, no-store, must-revalidate" },
          { key: "Service-Worker-Allowed", value: "/" },
        ],
      },
      // the app icons and the share pictures (job CF): Next serves files of public/ with "max-age=0", so a returning visitor on a slow phone asked for every icon again. They are not fingerprinted (the manifest
      // and the page heads name them by path), so a day is fresh and a week may be served while it is checked in the background; a changed icon reaches people within a day. The hashed files under /_next/static are already "immutable".
      { source: "/icons/:path*", headers: [{ key: "Cache-Control", value: PUBLIC_FILE_CACHE }] },
      { source: "/og/:path*", headers: [{ key: "Cache-Control", value: PUBLIC_FILE_CACHE }] },
      // the baked sample calls: public files, named with their version (…-v2.mp3), so a day is fresh and a week may be served while it is checked; the list is short-lived so a new release shows soon
      { source: "/samples/manifest.json", headers: [{ key: "Cache-Control", value: SAMPLE_LIST_CACHE }] },
      { source: "/samples/:path*.mp3", headers: [{ key: "Cache-Control", value: PUBLIC_FILE_CACHE }] },
    ];
  },
};

export default nextConfig;
