import { ApiRequestError } from "@/lib/api/client";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import {
  type Funnel,
  type Health,
  type Period,
  type Signups,
  type SupportNumbers,
  type Usage,
  apiFunnel,
  apiHealth,
  apiSignups,
  apiSupportNumbers,
  apiUsage,
  parseFunnel,
  parseHealth,
  parseSignups,
  parseSupportNumbers,
  parseUsage,
  sampleFunnelJson,
  sampleHealthJson,
  sampleSignupsJson,
  sampleSupportNumbersJson,
  sampleUsageJson,
} from "./analysis";
import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/**
 * Where the analysis pages read from: C1's routes (`STAFF_CONSOLE=1`; switch ADMIN_ANALYSIS, off = 404 = "not switched on yet") or the made-up sample (`mock`), which refuses what the API refuses for a role.
 * Who may read what (C1, 13 Dec 2026): Sign-ups and Funnel = owner, viewer (a viewer sees no names); Usage = owner, finance, viewer; Health and Support numbers = owner, support, viewer. SERVER ONLY.
 */
export type AnalysisKind = "signups" | "funnel" | "usage" | "health" | "support";
export const ANALYSIS_ROLES: Record<AnalysisKind, readonly StaffRole[]> = {
  signups: ["owner", "viewer"],
  funnel: ["owner", "viewer"],
  usage: ["owner", "finance", "viewer"],
  health: ["owner", "support", "viewer"],
  support: ["owner", "support", "viewer"],
};

export interface AnalysisSource {
  signups(p: Period): Promise<Result<Signups>>;
  funnel(p: Period): Promise<Result<Funnel>>;
  usage(p: Period): Promise<Result<Usage>>;
  health(): Promise<Result<Health>>;
  supportNumbers(p: Period): Promise<Result<SupportNumbers>>;
}

export function makeAnalysisSource(mode: "on" | "mock", token: string, role: StaffRole, now: () => Date = () => new Date()): AnalysisSource {
  if (mode === "on") {
    return {
      signups: (p) => attempt(() => apiSignups(token, p), "analysis"),
      funnel: (p) => attempt(() => apiFunnel(token, p), "analysis"),
      usage: (p) => attempt(() => apiUsage(token, p), "analysis"),
      health: () => attempt(() => apiHealth(token), "analysis"),
      supportNumbers: (p) => attempt(() => apiSupportNumbers(token, p), "analysis"),
    };
  }
  const may = (kind: AnalysisKind) => {
    if (!ANALYSIS_ROLES[kind].includes(role)) throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
  };
  return {
    signups: (p) => attempt(async () => (may("signups"), parseSignups(sampleSignupsJson(p, role !== "viewer"))), "analysis"),
    funnel: (p) => attempt(async () => (may("funnel"), parseFunnel(sampleFunnelJson(p))), "analysis"),
    usage: (p) => attempt(async () => (may("usage"), parseUsage(sampleUsageJson(p))), "analysis"),
    health: () => attempt(async () => (may("health"), parseHealth(sampleHealthJson(now()))), "analysis"),
    supportNumbers: (p) => attempt(async () => (may("support"), parseSupportNumbers(sampleSupportNumbersJson(p))), "analysis"),
  };
}

/** The analysis source for this request (the console's own 404 when it is off is the layout's; here only the mode and the token). */
export async function analysisSource(role: StaffRole): Promise<AnalysisSource> {
  const mode = staffConsole();
  const user = await requireUser();
  return makeAnalysisSource(mode === "on" ? "on" : "mock", user.accessToken, role);
}
