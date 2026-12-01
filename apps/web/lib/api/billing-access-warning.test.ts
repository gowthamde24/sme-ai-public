import { describe, expect, it } from "vitest";

import { parseAccess } from "./billing-access";

describe("the 48-hour erasure warning (C1's dpdp.md): erasure_warning_sent_at on billing/access", () => {
  const lapsed = { access: "read_only", read_only_since: "2026-09-01", delete_on: "2026-12-01", data_days_left: 1, can_resume: true };
  it("reads the day the warning was e-mailed; null or absent adds nothing", () => {
    expect(parseAccess({ ...lapsed, erasure_warning_sent_at: "2026-11-29T05:00:00Z" })).toMatchObject({ readOnly: true, erasureWarningOn: "2026-11-29" });
    expect(parseAccess({ ...lapsed, erasure_warning_sent_at: null })).not.toHaveProperty("erasureWarningOn");
    expect(parseAccess(lapsed)).not.toHaveProperty("erasureWarningOn");
    expect(parseAccess({ ...lapsed, erasure_warning_sent_at: "soon" })).not.toHaveProperty("erasureWarningOn");
  });
});
