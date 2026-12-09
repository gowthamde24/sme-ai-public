import type * as React from "react";

/**
 * Pictures we drew ourselves for tools whose brand mark we do not show (the vendor asks first, or only a wordmark exists): a plain spreadsheet, a contact card, a calendar, a megaphone, a speech bubble, a shop front, a
 * book. They show WHAT the tool is, in a colour that suits it, and copy no logo. One 24 x 24 picture each, drawn inside the same tile as every other tool (ToolMark). Server-drawn: no script.
 */
export type OwnMark = "sheet" | "crm-red" | "crm" | "calendar" | "megaphone" | "chat" | "shop" | "book";

const W = "#fff";
export const OWN_MARK_NAMES: readonly OwnMark[] = ["sheet", "crm-red", "crm", "calendar", "megaphone", "chat", "shop", "book"];

const card = (fill: string): React.ReactNode => (
  <>
    <rect x="3.5" y="4" width="17" height="16" rx="3" fill={fill} />
    <circle cx="12" cy="10.2" r="2.6" fill={W} />
    <path d="M6.9 17.6c.8-2.5 2.7-3.7 5.1-3.7s4.3 1.2 5.1 3.7z" fill={W} />
  </>
);

const DRAW: Record<OwnMark, React.ReactNode> = {
  sheet: (
    <>
      <rect x="4" y="3" width="16" height="18" rx="2.6" fill="#2E9E5B" />
      <path d="M7.6 9h8.8M7.6 13h8.8M7.6 17h8.8M12 9v8" stroke={W} strokeWidth="1.6" strokeLinecap="round" fill="none" />
    </>
  ),
  "crm-red": card("#E0443E"),
  crm: card("#475569"),
  calendar: (
    <>
      <rect x="3.5" y="5" width="17" height="15.5" rx="3" fill="#3B6FE0" />
      <rect x="6.5" y="10.5" width="11" height="7" rx="1.2" fill={W} />
      <path d="M8.5 3v4M15.5 3v4" stroke="#3B6FE0" strokeWidth="2" strokeLinecap="round" fill="none" />
    </>
  ),
  megaphone: (
    <>
      <path d="M4 9.5v5h3l7 4V5.5l-7 4z" fill="#E8A21C" />
      <path d="M17 9a4 4 0 0 1 0 6" stroke="#E8A21C" strokeWidth="1.8" strokeLinecap="round" fill="none" />
    </>
  ),
  chat: <path d="M5.5 4.5h13A2 2 0 0 1 20.5 6.5v8a2 2 0 0 1-2 2H12l-4.5 3.5v-3.5h-2a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2z" fill="#6B4FBB" />,
  shop: (
    <>
      <path d="M4 9l1.6-4.5h12.8L20 9z" fill="#0E8F8F" />
      <rect x="5.5" y="9" width="13" height="10.5" rx="1" fill="#0E8F8F" />
      <rect x="10.2" y="13" width="3.6" height="6.5" rx=".8" fill={W} />
    </>
  ),
  book: (
    <>
      <rect x="5" y="3.5" width="14" height="17" rx="2.2" fill="#E8742A" />
      <path d="M8.5 8.5h7M8.5 12h7M8.5 15.5h4" stroke={W} strokeWidth="1.6" strokeLinecap="round" fill="none" />
    </>
  ),
};

export function OwnMarkSvg({ name, className = "size-[24px]", size }: { name: OwnMark; className?: string; size?: number }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className={className} width={size} height={size} focusable="false">
      {DRAW[name]}
    </svg>
  );
}
