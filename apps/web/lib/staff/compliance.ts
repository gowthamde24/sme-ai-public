import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { bool, int, list, rec, str, uuid } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * Compliance (13 Dec 2026, the menu item that pointed nowhere): the calling rules' numbers (docs/contracts/call-compliance.md: `GET /v1/admin/compliance/abandoned-calls?hours=`; owner, support, finance): answered outgoing calls
 * that ended without a person, the rate against the 3% line, per business, and businesses with calling complaints (10 days; 5 or more pauses outgoing calls). The privacy work in progress is the Overview's count. SERVER ONLY.
 */
export type Abandoned = {
  hours: number;
  answered: number;
  abandoned: number;
  ratePercent: number | null;
  alarm: boolean;
  byBusiness: { tenantId: string; name: string; answered: number; abandoned: number }[];
  complaints: { tenantId: string; name: string; complaints10d: number; paused: boolean }[];
};
export function parseAbandoned(raw: unknown): Abandoned {
  const o = rec(raw, "abandoned calls");
  return {
    hours: int(o.hours, "hours"),
    answered: int(o.answered, "answered"),
    abandoned: int(o.abandoned, "abandoned"),
    ratePercent: typeof o.rate_percent === "number" && Number.isFinite(o.rate_percent) ? o.rate_percent : null,
    alarm: bool(o.alarm, "alarm"),
    byBusiness: list(o.by_business, "by_business", 200).map((r) => {
      const x = rec(r, "by_business row");
      return { tenantId: uuid(x.tenant_id, "tenant_id"), name: str(x.business_name, "business_name", 200), answered: int(x.answered, "answered"), abandoned: int(x.abandoned, "abandoned") };
    }),
    complaints: list(o.complaints, "complaints", 200).map((r) => {
      const x = rec(r, "complaints row");
      return { tenantId: uuid(x.tenant_id, "tenant_id"), name: str(x.business_name, "business_name", 200), complaints10d: int(x.complaints_10d, "complaints_10d"), paused: bool(x.paused, "paused") };
    }),
  };
}
export const HOURS = [24, 168] as const;

export function sampleAbandonedJson(hours: number) {
  return {
    hours,
    answered: 46,
    abandoned: 2,
    rate_percent: 4.3,
    alarm: true,
    by_business: [{ tenant_id: "00000000-0000-4000-8000-000000000002", business_name: "Sample Bricks", answered: 30, abandoned: 2 }],
    complaints: [{ tenant_id: "00000000-0000-4000-8000-000000000003", business_name: "Sample Depot", complaints_10d: 2, paused: false }],
  };
}

export async function readAbandoned(role: StaffRole, hours: number): Promise<Result<Abandoned>> {
  if (staffConsole() === "on") {
    const t = (await requireUser()).accessToken;
    return attempt(async () => parseAbandoned(await apiRequest(`/v1/admin/compliance/abandoned-calls?hours=${hours}`, t)), "compliance");
  }
  return attempt(async () => {
    if (role === "viewer") throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
    return parseAbandoned(sampleAbandonedJson(hours));
  }, "compliance");
}
