import type { ReactNode } from "react";

/** Text a person wrote, drawn as written: line breaks kept, long words wrapped (the console's `.sc-pre`, app/staff/staff.css). */
export function PreText({ children, part }: { children: ReactNode; part?: string }) {
  return (
    <p className="sc-pre" data-part={part}>
      {children}
    </p>
  );
}
