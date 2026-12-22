import { describe, expect, it } from "vitest";

import app from "@/i18n/strings/app.json";

import { leadOrigin, sourceName } from "./lead-origin";

const W = app as unknown as Record<string, { en: string }>;
const t = (k: string, v: Record<string, string | number> = {}) => Object.entries(v).reduce((s, [a, b]) => s.replace(`{${a}}`, String(b)), W[k]?.en ?? k);

describe("how a lead was added", () => {
  it("a lead from a lead source says where it came from, never 'Imported from a file'", () => {
    expect(leadOrigin(t, "import", "meta_lead_ads")).toBe("From Meta lead ads");
    expect(leadOrigin(t, "import", "website_form")).toBe("From Your website form");
    expect(leadOrigin(t, "import", "google_ads")).toBe("From Google Ads form");
    expect(leadOrigin(t, "import", "email_forward")).toBe("From Portal e-mail");
    expect(leadOrigin(t, "import", "indiamart")).toBe("From IndiaMART");
  });
  it("a real file or sheet stays 'Imported from a file'; the other ways keep their words", () => {
    for (const s of ["excel_upload", "google_sheet", "pasted_list", "vcard", null]) expect(leadOrigin(t, "import", s)).toBe("Imported from a file");
    expect(leadOrigin(t, "manual", "meta_lead_ads")).toBe(t("lead.origin.manual"));
    expect(leadOrigin(t, "agent", null)).toBe(t("lead.origin.agent"));
  });
  it("the source row shows a plain name, not the tag", () => {
    expect(sourceName(t, "meta_lead_ads")).toBe("Meta lead ads");
    expect(sourceName(t, "someone_new")).toBe("someone_new");
    expect(sourceName(t, null)).toBeNull();
  });
});
