import type { Metadata } from "next";
import { cookies } from "next/headers";
import type { ReactNode } from "react";

import { V2Root } from "@/components/v2/V2Root";
import { LANG_COOKIE, THEME_COOKIE, readLang, readTheme } from "@/i18n/preferences";

/**
 * The frame of the SMALL pages outside the app (a sign-in at another tool coming back, `/connect/done`): only the colours, the fonts and the person's language. No menu, no header, no workspace: the page says one thing and is done.
 * It reads the two preference cookies and nothing else; the page itself checks the session.
 */
export const metadata: Metadata = { robots: { index: false, follow: false }, referrer: "no-referrer" };

export default async function ConnectLayout({ children }: { children: ReactNode }) {
  const jar = await cookies();
  return (
    <V2Root ds jobs theme={readTheme(jar.get(THEME_COOKIE)?.value)} lang={readLang(jar.get(LANG_COOKIE)?.value)} className="min-h-dvh bg-bg text-ink">
      {/* a flat page: the design's dot grid is only behind the landing; a solid layer covers it here (owner, 5 Dec 2026) */}
      <div className="min-h-dvh bg-bg">{children}</div>
    </V2Root>
  );
}
