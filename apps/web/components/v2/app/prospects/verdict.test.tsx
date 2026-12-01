// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { parseProspect, parseStats } from "@/lib/api/lead-finder";
import { PROSPECT } from "@/lib/api/lead-finder-fixtures";
import { buildRadar } from "@/lib/lead-finder/radar";
import { reasonLine } from "@/lib/lead-finder/types";

import { makeT } from "../words";
import { ProspectContact } from "./ProspectContact";
import ResearcherCard from "./ResearcherCard";

afterEach(cleanup);
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => /^(lf|jobs|apierr)\./.test(k)));
const t = makeT(words);
const labelled = (over: Record<string, unknown> = {}) =>
  parseProspect({ ...PROSPECT, fit_score: null, fit_reason: null, label: "check_first", reasons: [{ code: "buyer_type", buyer: "Boutique" }, { code: "may_need", items: ["Silk sarees"] }, { code: "distance", km: 4 }, { code: "new_code" }], warnings: ["possible_competitor", "something_new"], blocks: [], ...over });

describe("four labels instead of points (find-customers-labels.md)", () => {
  it("reads the label, at most three reasons, and leaves out codes it does not know; no label = the old answer", () => {
    const p = labelled();
    expect(p.verdict).toMatchObject({ label: "check_first", warnings: ["possible_competitor"], blocks: [] });
    expect(p.verdict?.reasons).toHaveLength(3);
    expect(parseProspect(PROSPECT).verdict).toBeUndefined();
    expect(labelled({ label: "brand_new_label" }).verdict).toBeUndefined();
    expect(reasonLine(p, t)).toBe("Check first");
    expect(parseStats({ total: 3, by_status: {}, by_label: { strong_match: 2, not_a_match: 1 } }).byLabel).toEqual({ strong_match: 2, possible_match: 0, check_first: 0, not_a_match: 1 });
    expect(parseStats({ total: 3, by_status: {} }).byLabel).toBeUndefined();
  });
  it("the card says the label, the warning and the reasons, with no score, ring or fit words", () => {
    render(<ResearcherCard prospect={labelled()} words={words} base="/app/tenants/T" />);
    expect(document.querySelector("[data-label]")).toHaveTextContent("Check first");
    for (const s of ["May be a competitor", "A kind of buyer you look for: Boutique", "May need: Silk sarees", "About 4 km away"]) expect(screen.getByText(s)).toBeInTheDocument();
    expect(document.querySelector('[data-part="fit-ring"], [data-part="fit-chip"], [data-part="why-it-fits"]')).toBeNull();
    expect(document.body.textContent).not.toMatch(/ready to call|\bfit\b|lf\./i);
  });
  it("on the do-not-call list: the number and website are dropped as they are read, and no way to contact is drawn", () => {
    const p = labelled({ phone: "+91 90000 00000", website: "https://example.test", blocks: ["do_not_call"] });
    expect([p.phone, p.website]).toEqual([null, null]);
    render(<ResearcherCard prospect={p} words={words} base="/app/tenants/T" mark={vi.fn()} />);
    expect(screen.getByText("On your do-not-call list")).toBeInTheDocument();
    expect(document.querySelector('[data-part="prospect-contact"]')).toBeNull();
    expect(screen.queryAllByRole("link")).toHaveLength(0);
    expect(screen.queryAllByRole("button")).toHaveLength(0);
    cleanup();
    const { container } = render(<ProspectContact prospect={p} words={words} base="/app/tenants/T" />);
    expect(container).toBeEmptyDOMElement();
  });
  it("'No phone number' is said once", () => {
    render(<ResearcherCard prospect={labelled({ phone: null, blocks: ["no_phone"] })} words={words} base="/app/tenants/T" />);
    expect(screen.getAllByText(/no phone number/i)).toHaveLength(1);
  });
  it("our own map never shows a Google row", () => {
    const rows = [0, 1, 2].map((i) => labelled({ lat: 12.9 + i * 0.03, lng: 77.5 }));
    expect(buildRadar(rows.map((p) => ({ ...p, source: "fixture" as const })))?.pins).toHaveLength(3);
    expect(buildRadar(rows.map((p) => ({ ...p, source: "google_maps" as const })))).toBeNull();
  });
});
