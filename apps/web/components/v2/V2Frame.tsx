import type { ReactNode } from "react";

import { v2FontClassName } from "@/design/fonts";

export type V2Theme = "light" | "dark";
export type V2FrameProps = { children: ReactNode; theme?: V2Theme; lang?: string; className?: string; /** The public site (kept for the callers: since 21 Nov 2026 EVERY page draws in the one sans face, so it changes nothing here). */ site?: boolean; /** Design system v6 (DESIGN_V6): the new tokens, background and status colours of design/ds.css. */ ds?: boolean; /** JOBS (decision-ai-team, 19 Nov): the one design system of design/jobs.css: round ticks, solid status chips, the branded loading. */ jobs?: boolean };

/**
 * The element every design-v2 page is drawn in (ADR 0060), WITHOUT a stylesheet: use it through V2Root (the app: design/v2.css) or SiteRoot (the public website: design/v2-site.css). It carries the attribute that scopes the v2
 * tokens and reset, and the font variables. `theme` is an explicit choice; without it the page follows the system colour scheme. `lang` is the language of the content.
 */
export function V2Frame({ children, theme, lang, className, ds = false, jobs = false }: V2FrameProps) {
  // The workspace (ds) always carries all three Indic fonts: a Telugu spoken line or plan sentence can sit in an English app, and the browser downloads a font only when a letter of its script is shown (unicode-range).
  const fonts = v2FontClassName(ds ? undefined : lang);
  return (
    <div data-ui="v2" data-theme={theme} {...(ds ? { "data-ds": "6" } : {})} {...(ds && jobs ? { "data-jobs": "1" } : {})} lang={lang} className={className ? `${fonts} ${className}` : fonts}>
      {children}
    </div>
  );
}
