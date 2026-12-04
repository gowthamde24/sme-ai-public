import { describe, expect, it } from "vitest";

import { startOf } from "./start";

describe("which source the import page opens on (?source=, from the Lead sources cards and the Leads page)", () => {
  it("sheet, file, paste and vcf (a contacts file) each open their own source", () => {
    expect(startOf("sheet")).toBe("sheet");
    expect(startOf("file")).toBe("file");
    expect(startOf("paste")).toBe("paste");
    expect(startOf("vcf")).toBe("vcard");
  });
  it("anything else, nothing, or a list of values opens the file (the first of a list counts)", () => {
    for (const v of [undefined, "", "pdf", "SHEET", 5, null, ["x"]]) expect(startOf(v)).toBe("file");
    expect(startOf(["sheet", "file"])).toBe("sheet");
  });
});
