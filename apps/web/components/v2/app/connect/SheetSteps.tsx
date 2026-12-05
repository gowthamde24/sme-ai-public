"use client";

import * as React from "react";

import type { SheetAccess, SheetLink } from "@/lib/lead-desk/imports/types";

import { LazyAddLeads } from "../lead-desk/LazyAddLeads";
import { SheetLinkRow } from "../lead-desk/SheetLinkRow";
import type { ImportActions } from "../lead-desk/ImportScreen";
import Link from "next/link";

import { indiaClock, indiaDay } from "../today/time";
import { btnMain, btnQuiet } from "../ui";
import { makeT, type Words } from "../words";
import { Step, Steps, TechLine } from "./steps";

const whenOf = (iso: string) => `${indiaDay(iso)} ${indiaClock(iso)}`;

/**
 * Google Sheet, three steps. Shared by link works today; the share-with-our-address step stays out until the API has the key for it (docs/contracts/connectors-v2.md, C1's answer 2): 1 share the sheet, 2 add it (the Add leads box that
 * already finds the columns and asks for the permission to contact), 3 Test it (read the sheet now and say what came). Sheets already linked are listed above, with their own Read now.
 */
export function SheetSteps({ words, base, role, test, fileEndpoint, actions, sheets }: { words: Words; base: string; role: "owner" | "admin"; test: boolean; fileEndpoint: string; actions: ImportActions; sheets: { access: SheetAccess; links: SheetLink[] } | null }) {
  const t = makeT(words);
  const [step, setStep] = React.useState<1 | 2 | 3>(1);
  const [links, setLinks] = React.useState<SheetLink[]>(sheets?.links ?? []);
  const [fresh, setFresh] = React.useState<SheetLink | null>(null);
  const [more, setMore] = React.useState(false);
  const linked = links.length > 0 && !more;
  if (sheets === null) {
    return (
      <p role="status" className="m-0 text-base" data-part="sheets-unavailable">
        {t("cx.sheet.unavail")}{" "}
        <Link href={`${base}/import`} className="font-semibold text-brand-text underline underline-offset-4">
          {t("cx.sheet.addleads")}
        </Link>
      </p>
    );
  }
  return (
    <>
      {linked ? (
        <section aria-labelledby="cx-sheets" className="flex flex-col gap-3" data-part="linked-sheets">
          <h2 id="cx-sheets" className="m-0 text-xs font-bold uppercase tracking-[0.07em] text-muted">
            {t("cx.sheet.yours")}
          </h2>
          <ul className="m-0 flex list-none flex-col gap-3 p-0">
            {links.map((l) => (
              <SheetLinkRow key={l.id} words={words} link={l} whenOf={whenOf} actions={{ linkAct: actions.linkAct, listLinks: actions.listLinks }} onLink={(next) => setLinks((all) => all.map((x) => (x.id === next.id ? next : x)))} />
            ))}
          </ul>
          <div>
            <button type="button" className={btnQuiet} onClick={() => setMore(true)}>
              {t("cx.sheet.another")}
            </button>
          </div>
        </section>
      ) : (
        <Steps>
          <Step n={1} title={t("cx.sheet.s1")} state={step === 1 ? "now" : "done"} words={words}>
            <p className="m-0 text-base">{t("cx.sheet.s1p")}</p>
            <div>
              <button type="button" className={btnMain} onClick={() => setStep(2)}>
                {t("cx.s.next")}
              </button>
            </div>
          </Step>
          <Step n={2} title={t("cx.sheet.s2")} state={step === 2 ? "now" : step === 3 ? "done" : "later"} words={words}>
            <p className="m-0 text-base">{t("cx.sheet.s2p")}</p>
            <LazyAddLeads
              words={words}
              base={base}
              role={role}
              test={test}
              fileEndpoint={fileEndpoint}
              actions={actions}
              sheets={sheets}
              start="sheet"
              onDone={(d) => {
                if (d.kind === "link") {
                  setFresh(d.link);
                  setStep(3);
                } else setStep(3);
              }}
            />
          </Step>
          <Step n={3} title={t("cx.sheet.s3")} state={step === 3 ? "now" : "later"} words={words}>
            <p className="m-0 text-base">{t("cx.sheet.s3p")}</p>
            {fresh ? <SheetLinkRow words={words} link={fresh} whenOf={whenOf} actions={{ linkAct: actions.linkAct, listLinks: actions.listLinks }} onLink={(next) => setFresh(next)} /> : null}
          </Step>
        </Steps>
      )}
      <TechLine words={words} text={t("cx.sheet.adv")} />
    </>
  );
}
