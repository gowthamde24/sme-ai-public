// @vitest-environment node
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { siteT } from "@/i18n/site";
import type { SampleEntry } from "@/lib/site/sample-calls-types";

import { Voices } from "./islands";

const sample = (id: string, language: "te" | "hi" | "kn" | "en", assistant: string): SampleEntry => ({
  id, file: `${id}.mp3`, language, seconds: 30, direction: "incoming", support: "live", type: "general_business", card: null, title: { en: "x" }, lines: [],
  voices: { assistant, customer: null, tuned: { assistant: false, customer: false } },
} as unknown as SampleEntry);

describe("the voices section stands still (owner, 9 Dec 2026)", () => {
  it("shows each voice once, says in which languages it has a sample and says plainly 'No sample yet' for the others", () => {
    const html = renderToStaticMarkup(<Voices t={siteT("en")} lang="en" samples={[sample("a", "te", "Ramya"), sample("b", "hi", "Ramya"), sample("c", "hi", "Meera")]} />);
    expect(html.match(/class="vpill"/g)).toHaveLength(8);
    expect(html).toContain("Sample: తెలుగు · हिन्दी");
    expect(html).toContain("Sample: हिन्दी");
    expect(html.match(/data-sample="none"/g)).toHaveLength(6);
    expect(html).toContain("No sample yet");
    expect(html).not.toMatch(/Sample soon|vmq|vtrack/);
  });
  it("speaks in the page's own language", () => {
    for (const lang of ["te", "hi", "kn"] as const) {
      const html = renderToStaticMarkup(<Voices t={siteT(lang)} lang={lang} samples={[]} />);
      expect(html, lang).not.toContain("No sample yet");
      expect(html.match(/data-sample="none"/g), lang).toHaveLength(8);
    }
  });
});
