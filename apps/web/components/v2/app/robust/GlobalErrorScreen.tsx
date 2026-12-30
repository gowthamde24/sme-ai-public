"use client";

import { ProblemView } from "@/components/v2/app/robust/ProblemView";
import { SiteRoot } from "@/components/v2/SiteRoot";

/** The body of the root error page (app/global-error.tsx): the owl, the plain sentence and a reload. Its own file so that the page's first load does not carry it (the route-JS budget counts what every page loads): it is fetched only when this error happens.
 * SiteRoot, not V2Root: the root layout already loads the website's stylesheet, so nothing has to be fetched for it; with V2Root the address of the app's stylesheet stands in the first load of every page. */
export function GlobalErrorScreen({ error, retry }: { error: Error & { digest?: string }; retry: () => void }) {
  return (
    <SiteRoot className="min-h-dvh bg-bg text-ink">
            <ProblemView
              kind={500}
              reference={error.digest}
              action={
                <button type="button" onClick={() => retry()} className="inline-flex min-h-12 items-center justify-center rounded-md border border-brand-edge bg-brand px-6 text-base font-bold text-on-brand hover:brightness-95">
                  Try again
                </button>
              }
            />
          </SiteRoot>
  );
}
