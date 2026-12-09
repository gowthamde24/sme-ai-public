import { Contact, FileSpreadsheet, Globe, Link2, Mail, PhoneMissed, type LucideIcon } from "lucide-react";

import { markOf, type Mark } from "@/lib/connectors/tool-marks";

import { OwnMarkSvg } from "./own-marks";

const ICONS: Record<Extract<Mark, { kind: "icon" }>["name"], LucideIcon> = { globe: Globe, file: FileSpreadsheet, mail: Mail, missed: PhoneMissed, contact: Contact, link: Link2 };

/**
 * The picture of one tool: a square tile (40 px, the same corners for all), the tool's own mark in the middle in the BRAND's colours (the vendor's artwork, or the one-colour mark in the brand colour) on a light tile, so it reads the same in light and dark. The mark comes from the app's own files (public/marks, lib/connectors/marks.ts);
 * a tool without one gets its first letter, a thing that is not a brand gets a line icon. The tile is ONE picture with the tool's name as its label. Server-drawn: no script.
 */
export function ToolMark({ id, name }: { id: string; name: string }) {
  const mark = markOf(id, name);
  const Icon = mark.kind === "icon" ? ICONS[mark.name] : null;
  return (
    <span role="img" aria-label={name} data-mark={mark.kind} data-tool-mark={id} className={`grid size-10 shrink-0 place-items-center rounded-lg border border-line ${mark.kind === "path" || mark.kind === "image" || mark.kind === "own" ? "bg-white" : "bg-surface-2"} text-ink`}>
      {mark.kind === "own" ? (
        <OwnMarkSvg name={mark.name} />
      ) : mark.kind === "path" ? (
        <svg aria-hidden="true" viewBox="0 0 24 24" className="size-[22px]" fill={mark.hex} focusable="false">
          <path d={mark.d} />
        </svg>
      ) : mark.kind === "image" ? (
        // eslint-disable-next-line @next/next/no-img-element -- a small static file of ours, drawn at a fixed size; the tile is the one picture and carries the name
        <img src={mark.src} alt="" width={26} height={26} className="size-[26px] object-contain" decoding="async" />
      ) : Icon ? (
        <Icon aria-hidden="true" className="size-5" strokeWidth={1.7} />
      ) : mark.kind === "letter" ? (
        <span aria-hidden="true" className="text-base font-bold leading-none">
          {mark.text}
        </span>
      ) : null}
    </span>
  );
}
