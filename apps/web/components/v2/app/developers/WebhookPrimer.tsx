import Link from "next/link";

import { cardBox } from "../Card";
import type { Words } from "../words";
import { CodeBlock } from "./CodeBlock";

/** The events a webhook address can get, and the key of their plain words (`dvh.prime.ev.*`). The names are the API's own (docs/contracts/webhooks-out.md). */
export const PRIMER_EVENTS = [
  ["call.completed", "dvh.prime.ev.call_completed"],
  ["call.missed", "dvh.prime.ev.call_missed"],
  ["lead.created", "dvh.prime.ev.lead_created"],
  ["lead.updated", "dvh.prime.ev.lead_updated"],
  ["job.outcome", "dvh.prime.ev.job_outcome"],
  ["test.ping", "dvh.prime.ev.test_ping"],
] as const;

/**
 * What webhooks are, the events a person gets and what one looks like: shown on the Webhooks tab where the feature is not switched on for the workspace (`off`), and below "No address yet" where it is on and nothing is added (`next`). Never a sentence that says
 * "not open" and stops. `sample` is the example event (lib/developer/docs `hookSample`), `docsHref` the Docs and downloads tab.
 */
export function WebhookPrimer({ words, sample, docsHref, off = false }: { words: Words; sample: string; docsHref: string; off?: boolean }) {
  return (
    <section data-part="webhook-primer" aria-labelledby="wh-prime-title" className="flex flex-col gap-3 border-t border-line pt-4">
      <h3 id="wh-prime-title" className="m-0 text-[17px] font-semibold text-ink">
        {words["dvh.prime.title"]}
      </h3>
      <p className="m-0 text-[15px] text-muted">{off ? words["dvh.off.t"] : words["dvh.prime.next"]}</p>
      <p className="m-0 text-[15px] text-muted">{words["dvh.prime.t"]}</p>
      <h4 className="m-0 text-[15px] font-semibold text-ink">{words["dvh.prime.events"]}</h4>
      <ul className="m-0 flex list-none flex-col border-t border-line p-0">
        {PRIMER_EVENTS.map(([event, key]) => (
          <li key={event} className="flex flex-col gap-0.5 border-b border-line py-2.5 sm:flex-row sm:gap-4">
            <b lang="en" className="shrink-0 font-mono text-[14px] text-ink sm:w-44">
              {event}
            </b>
            <span className="text-[15px] text-muted">{words[key]}</span>
          </li>
        ))}
      </ul>
      <h4 className="m-0 text-[15px] font-semibold text-ink">{words["dvh.prime.sample"]}</h4>
      <p className="m-0 text-[14px] text-muted">{words["dvh.prime.sample.t"]}</p>
      <CodeBlock code={sample} words={words} part="webhook-sample" />
      <Link href={docsHref} className="inline-flex min-h-11 items-center self-start text-[15px] font-semibold text-ink underline underline-offset-4">
        {words["dvh.prime.docs"]}
      </Link>
    </section>
  );
}

/** The whole "off" state of the Webhooks tab: a card with the plain headline (`dvh.off`: not switched on for this workspace yet) and the primer under it. */
export function WebhooksOff({ words, sample, docsHref }: { words: Words; sample: string; docsHref: string }) {
  return (
    <div className={`${cardBox} flex flex-col gap-3`} data-part="webhooks-off">
      <p role="note" className="m-0 text-[15px] font-semibold text-ink">
        {words["dvh.off"]}
      </p>
      <WebhookPrimer words={words} sample={sample} docsHref={docsHref} off />
    </div>
  );
}
