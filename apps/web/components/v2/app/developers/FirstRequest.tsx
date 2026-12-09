import Link from "next/link";

import { requestSample } from "@/lib/developer/docs";

import { cardBox } from "../Card";
import type { Words } from "../words";
import { CodeBlock } from "./CodeBlock";

/**
 * The empty state of API keys and API activity: the exact first request to run (`GET /me`, with a Copy button), one sentence that test keys never call anyone, and a link to Docs and downloads. `where` says what the person has not done yet:
 * `keys` (no key: make one first, then look at the activity) or `activity` (a key exists, nothing has called the API yet). Server component; the address comes from the page (`developerApiBase`).
 */
export function FirstRequest({ words, base, address, where, plain = false }: { words: Words; base: string; address: string; where: "keys" | "activity"; /** inside another card (API activity): no box of its own, only a line above */ plain?: boolean }) {
  return (
    <section data-part="dev-first" aria-labelledby="dev-first-title" className={`${plain ? "border-t border-line pt-4" : cardBox} flex flex-col gap-3`}>
      <h2 id="dev-first-title" className="m-0 text-[17px] font-semibold text-ink">
        {words["dvh.first.title"]}
      </h2>
      <p className="m-0 text-[15px] text-muted">{where === "keys" ? words["dvh.first.keys"] : words["dvh.first.act"]}</p>
      <p className="m-0 text-[15px] text-muted">{words["dvh.first.t"]}</p>
      <CodeBlock code={requestSample("me", "curl", address)} words={words} part="dev-first-code" />
      {where === "keys" ? <p className="m-0 text-[14px] text-muted">{words["dvh.first.after"]}</p> : null}
      <Link href={`${base}?tab=docs`} className="inline-flex min-h-11 items-center self-start text-[15px] font-semibold text-ink underline underline-offset-4">
        {words["dvh.first.docs"]}
      </Link>
    </section>
  );
}
