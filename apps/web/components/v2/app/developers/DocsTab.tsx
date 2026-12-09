import Link from "next/link";
import type { ReactNode } from "react";

import { fill } from "@/i18n/fill";
import { answerSample, ERRORS, errorSample, EVENTS, hookSample, REQUESTS, requestSample, rootAddress, ROUTES, TEST_DIGITS } from "@/lib/developer/docs";
import { LABEL, LANGS, type Lang } from "@/lib/developer/overview";

import { cardBox } from "../Card";
import type { Words } from "../words";
import { CodeBlock } from "./CodeBlock";

/** The static downloads (public/developer-api/*, copies of docs/contracts/developer-api.openapi.json and developer-api.postman_collection.json: a test holds them equal). */
export const DOWNLOADS = [
  { href: "/developer-api/openapi.json", file: "stack19-developer-api.openapi.json", label: "dvd.dl.openapi" },
  { href: "/developer-api/postman_collection.json", file: "stack19-developer-api.postman_collection.json", label: "dvd.dl.postman" },
] as const;

const SECTIONS = [
  ["dl", "dvd.dl.title"],
  ["start", "dvd.qs.title"],
  ["auth", "dvd.auth.title"],
  ["calls", "dvd.calls.title"],
  ["hooks", "dvd.hooks.title"],
  ["errors", "dvd.err.title"],
  ["limits", "dvd.lim.title"],
  ["modes", "dvd.mode.title"],
] as const;

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-h`} data-part={`docs-${id}`} className={`${cardBox} flex flex-col gap-3 scroll-mt-4`}>
      <h2 id={`${id}-h`} className="m-0 text-[17px] font-semibold text-ink">
        {title}
      </h2>
      {children}
    </section>
  );
}
const p = "m-0 text-[15px] text-muted";
const table = "w-full border-collapse text-left text-[14px]";
const th = "border-b border-ink py-2 pr-3 font-semibold text-muted";
const td = "border-b border-line py-2 pr-3 align-top text-ink";

/**
 * The Docs and downloads tab of the Developers page: downloads (OpenAPI and Postman, static files), quick start, signing in, the main requests in cURL, Node and Python with their answers, webhook events and how to check the signature (Node and Python), errors,
 * limits, and test keys against live keys. The page's own words come from `words` (`dvd.*`, four languages); the reference text and the code are English on purpose (`lang="en"`). Every route, event and error is the contract's (lib/developer/docs.ts). Server component.
 */
export function DocsTab({ words, base, address, lang }: { words: Words; base: string; address: string; lang: Lang }) {
  const root = rootAddress(address);
  return (
    <div className="flex flex-col gap-4" data-part="dev-docs">
      <p className="m-0 text-[15px] text-muted">{words["dvd.sub"]}</p>
      <nav aria-label={words["dvd.nav"]} className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <span className="text-sm font-bold text-ink">{words["dvd.nav"]}</span>
        {SECTIONS.map(([id, key]) => (
          <a key={id} href={`#${id}`} className="inline-flex min-h-11 items-center text-[15px] font-semibold text-ink underline underline-offset-4">
            {words[key]}
          </a>
        ))}
      </nav>

      <Section id="dl" title={words["dvd.dl.title"]}>
        <p className={p}>{words["dvd.dl.t"]}</p>
        <ul className="m-0 flex list-none flex-wrap gap-3 p-0">
          {DOWNLOADS.map((d) => (
            <li key={d.href}>
              <a href={d.href} download={d.file} className="inline-flex min-h-11 items-center rounded-lg border border-ink px-4 text-[15px] font-semibold text-ink">
                {words[d.label]}
              </a>
            </li>
          ))}
        </ul>
        <p className={p}>{fill(words["dvd.dl.base"] ?? "", { address: root })}</p>
      </Section>

      <Section id="start" title={words["dvd.qs.title"]}>
        <ol className="m-0 flex list-none flex-col border-t border-line p-0">
          {(["dvd.qs.1", "dvd.qs.2", "dvd.qs.3"] as const).map((k, i) => (
            <li key={k} className="grid grid-cols-[34px_minmax(0,1fr)] gap-3 border-b border-line py-3">
              <span aria-hidden="true" className={`grid size-[30px] place-items-center rounded-full border text-[15px] font-bold ${i === 0 ? "border-ink bg-ink text-surface" : "border-line text-muted"}`}>
                {i + 1}
              </span>
              <span className="text-[15px] text-ink">{words[k]}</span>
            </li>
          ))}
        </ol>
        <Link href={`${base}?tab=keys`} className="inline-flex min-h-11 items-center self-start text-[15px] font-semibold text-ink underline underline-offset-4">
          {words["dvp.tab.keys"]}
        </Link>
      </Section>

      <Section id="auth" title={words["dvd.auth.title"]}>
        <p className={p}>{words["dvd.auth.t"]}</p>
        <CodeBlock code={'Authorization: Bearer YOUR_KEY\nIdempotency-Key: your-own-id-001   # on every request that writes'} words={words} />
        <p className={p}>{words["dvd.auth.idem"]}</p>
      </Section>

      <Section id="calls" title={words["dvd.calls.title"]}>
        <p className={p}>{words["dvd.calls.t"]}</p>
        <div role="group" aria-label={words["dvd.lang"]} className="inline-flex self-start rounded-md border border-line p-[3px]">
          {LANGS.map((l) => (
            <Link key={l} href={`${base}?tab=docs&lang=${l}#calls`} aria-current={lang === l ? "true" : undefined} className={`inline-flex min-h-10 items-center rounded-md px-4 text-[15px] font-semibold ${lang === l ? "bg-ink text-surface" : "text-body"}`}>
              {LABEL[l]}
            </Link>
          ))}
        </div>
        <ol className="m-0 flex list-none flex-col gap-5 p-0">
          {REQUESTS.map((r) => (
            <li key={r.id} data-part={`docs-call-${r.id}`} className="flex flex-col gap-2 border-t border-line pt-4">
              <h3 lang="en" className="m-0 font-mono text-[15px] font-semibold text-ink">
                {r.route}
              </h3>
              <p lang="en" className={p}>
                {r.text}
              </p>
              <h4 className="m-0 text-sm font-bold text-ink">{words["dvd.send"]}</h4>
              <CodeBlock code={requestSample(r.id, lang, address)} words={words} />
              <h4 className="m-0 text-sm font-bold text-ink">{words["dvd.get"]}</h4>
              <CodeBlock code={answerSample(r.answer)} words={words} />
            </li>
          ))}
        </ol>
        <h3 className="m-0 text-[15px] font-semibold text-ink">{words["dvd.routes.title"]}</h3>
        <p className={p}>{fill(words["dvd.routes.t"] ?? "", { address })}</p>
        <div className="overflow-x-auto" lang="en">
          <table className={table}>
            <thead>
              <tr>
                <th scope="col" className={th}>
                  {words["dvd.col.route"]}
                </th>
                <th scope="col" className={th}>
                  {words["dvd.col.scope"]}
                </th>
                <th scope="col" className={th}>
                  {words["dvd.col.what"]}
                </th>
              </tr>
            </thead>
            <tbody>
              {ROUTES.map((r) => (
                <tr key={r.route}>
                  <td className={`${td} font-mono`}>{r.route}</td>
                  <td className={`${td} font-mono`}>{r.scope}</td>
                  <td className={td}>{r.text}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <Section id="hooks" title={words["dvd.hooks.title"]}>
        <p className={p}>{words["dvd.hooks.t"]}</p>
        <h3 className="m-0 text-[15px] font-semibold text-ink">{words["dvd.hooks.events"]}</h3>
        <ul lang="en" className="m-0 flex list-none flex-col border-t border-line p-0">
          {EVENTS.map((e) => (
            <li key={e.event} className="flex flex-col gap-0.5 border-b border-line py-2.5 sm:flex-row sm:gap-4">
              <b className="shrink-0 font-mono text-[14px] text-ink sm:w-44">{e.event}</b>
              <span className="text-[15px] text-muted">{e.text}</span>
            </li>
          ))}
        </ul>
        <h3 className="m-0 text-[15px] font-semibold text-ink">{words["dvd.hooks.req"]}</h3>
        <CodeBlock code={hookSample("headers")} words={words} />
        <h3 className="m-0 text-[15px] font-semibold text-ink">{words["dvd.hooks.sample"]}</h3>
        <CodeBlock code={hookSample("lead_created")} words={words} />
        <CodeBlock code={hookSample("call_completed")} words={words} />
        <p className={p}>{words["dvd.hooks.phone"]}</p>
        <p className={p}>{words["dvd.hooks.retry"]}</p>
        <h3 className="m-0 text-[15px] font-semibold text-ink">{words["dvd.hooks.verify"]}</h3>
        <p className={p}>{words["dvd.hooks.verify.t"]}</p>
        <h4 className="m-0 text-sm font-bold text-ink">Node</h4>
        <CodeBlock code={hookSample("verify_node")} words={words} />
        <h4 className="m-0 text-sm font-bold text-ink">Python</h4>
        <CodeBlock code={hookSample("verify_python")} words={words} />
      </Section>

      <Section id="errors" title={words["dvd.err.title"]}>
        <p className={p}>{words["dvd.err.t"]}</p>
        <CodeBlock code={errorSample()} words={words} />
        <div className="overflow-x-auto" lang="en">
          <table className={table}>
            <thead>
              <tr>
                <th scope="col" className={th}>
                  {words["dvd.col.code"]}
                </th>
                <th scope="col" className={th}>
                  {words["dvd.col.status"]}
                </th>
                <th scope="col" className={th}>
                  {words["dvd.col.means"]}
                </th>
              </tr>
            </thead>
            <tbody>
              {ERRORS.map((e) => (
                <tr key={e.code}>
                  <td className={`${td} font-mono`}>{e.code}</td>
                  <td className={td}>{e.status}</td>
                  <td className={td}>{e.text}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>

      <Section id="limits" title={words["dvd.lim.title"]}>
        <p className={p}>{words["dvd.lim.t"]}</p>
        <p className={p}>{words["dvd.lim.429"]}</p>
        <Link href={`${base}?tab=activity`} className="inline-flex min-h-11 items-center self-start text-[15px] font-semibold text-ink underline underline-offset-4">
          {words["dvp.tab.activity"]}
        </Link>
      </Section>

      <Section id="modes" title={words["dvd.mode.title"]}>
        <p className={p}>{words["dvd.mode.test"]}</p>
        <p lang="en" className={p}>
          {TEST_DIGITS}
        </p>
        <p className={p}>{words["dvd.mode.live"]}</p>
      </Section>
    </div>
  );
}
