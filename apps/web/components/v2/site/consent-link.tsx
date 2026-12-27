import type { ReactNode } from "react";

/**
 * A consent sentence with its link INSIDE it: the words in [square brackets] are the link ("I have read the [Privacy notice]."), so the name is said once, in the person's own word order (owner, 27 Dec 2026).
 */
export function ConsentSentence({ text, href }: { text: string; href: string }): ReactNode {
  return text.split(/(\[[^\]]+\])/).map((part, i) =>
    part.startsWith("[") && part.endsWith("]") ? (
      <a key={i} href={href} target="_blank" rel="noopener" className="font-semibold text-brand-text underline underline-offset-2">
        {part.slice(1, -1)}
      </a>
    ) : (
      part
    ),
  );
}
