import type { ReactNode } from "react";

import { StaffIcon } from "./StaffIcon";

/** The menu's icons for the areas added on 13 Dec 2026, kept out of StaffIcon.tsx (the search box loads that one in the browser; the menu is server markup). Anything else is StaffIcon's. Decorative. */
const MORE: Record<string, ReactNode> = {
  signups: (
    <>
      <path d="M4 20V9M9 20V13M14 20V6M19 20V11" />
      <path d="M3 20h18" />
    </>
  ),
  funnel: <path d="M3 4h18l-7 8v7l-4 2v-9z" />,
  "ai-watch": (
    <>
      <path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12z" />
      <circle cx="12" cy="12" r="2.5" />
    </>
  ),
  notices: (
    <>
      <path d="M4 10v4h3l6 4V6L7 10H4z" />
      <path d="M17 9a4 4 0 0 1 0 6" />
    </>
  ),
  "promo-codes": (
    <>
      <path d="M3 9V5h4l11 11-4 4L3 9z" />
      <circle cx="7.5" cy="8.5" r="1.3" />
    </>
  ),
  launch: (
    <>
      <path d="M12 3c3 2 4.5 5 4.5 9l-2 4h-5l-2-4c0-4 1.5-7 4.5-9z" />
      <path d="M9.5 16l-2.5 4M14.5 16l2.5 4M12 9v2" />
    </>
  ),
  outbound: (
    <>
      <path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z" />
      <path d="M15 3h6v6M21 3l-6 6" />
    </>
  ),
  "support-numbers": (
    <>
      <path d="M4 5h16v11H8l-4 4z" />
      <path d="M9 9v3M12 8v4M15 10v2" />
    </>
  ),
  numbers: (
    <>
      <path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a1 1 0 0 1-1 1A16 16 0 0 1 4 5a1 1 0 0 1 1-1z" />
    </>
  ),
  privacy: (
    <>
      <path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6z" />
      <path d="M9.5 12l2 2 3.5-4" />
    </>
  ),
  team: (
    <>
      <circle cx="9" cy="8" r="3.5" />
      <circle cx="17" cy="9" r="2.5" />
      <path d="M2.5 20c.6-3.6 3.2-5.5 6.5-5.5s5.9 1.9 6.5 5.5M15.5 14.6c2.8-.3 5 1.4 5.5 4.4" />
    </>
  ),
};

export function NavIcon({ name, size = 17 }: { name: string; size?: number }) {
  const more = MORE[name];
  if (!more) return <StaffIcon name={name} size={size} />;
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      {more}
    </svg>
  );
}
