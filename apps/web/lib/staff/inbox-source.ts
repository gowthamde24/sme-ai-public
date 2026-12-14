import { ApiRequestError, apiRequest } from "@/lib/api/client";
import { bool, list, rec, str } from "@/lib/api/shape";
import { requireUser } from "@/lib/auth/session";
import { staffConsole } from "@/lib/screens/flag";

import { type InboxDetail, type InboxKind, type InboxList, apiInboxDetail, apiInboxList, parseInboxDetail, parseInboxList, sampleDetailJson, sampleInboxJson } from "./inbox";
import { type Result, attempt } from "./source";
import type { StaffRole } from "./types";

/** The inbox reads (owner and support; C1's admin-console-inbox.md) and the saved replies for the reply box (GET /v1/admin/support/canned). The sample refuses what the API refuses. SERVER ONLY. */
export type Canned = { id: string; title: string; body: string };
const SAMPLE_CANNED = [
  { id: "c1", title: "Thanks, we will call", body: "Hello, thank you for writing to us. We will call you tomorrow between 10 am and 1 pm. If another time suits you better, reply to this e-mail." },
  { id: "c2", title: "Early access: next steps", body: "Hello, thank you for asking for early access. We are opening to businesses one by one; we will tell you when your place is ready and set it up with you." },
];
export function parseCanned(raw: unknown): Canned[] {
  return list(rec(raw, "canned").items, "canned.items", 200)
    .map((r) => rec(r, "canned item"))
    .filter((x) => !(x.archived !== undefined && bool(x.archived, "archived")))
    .map((x) => ({ id: str(x.id, "id", 80), title: str(x.title, "title", 80), body: str(x.body, "body", 2000) }));
}

const may = (role: StaffRole) => {
  if (role !== "owner" && role !== "support") throw new ApiRequestError(403, "forbidden", "Not allowed for this role.");
};

export async function readInboxList(kind: InboxKind, status: string, role: StaffRole, marker: string | null = null): Promise<Result<InboxList>> {
  if (staffConsole() === "on") {
    const user = await requireUser();
    return attempt(() => apiInboxList(user.accessToken, kind, status, marker), "inbox");
  }
  return attempt(async () => (may(role), parseInboxList(sampleInboxJson(kind, status, new Date()), kind)), "inbox");
}

export async function readInboxDetail(kind: InboxKind, id: string, role: StaffRole): Promise<Result<InboxDetail>> {
  if (staffConsole() === "on") {
    const user = await requireUser();
    return attempt(() => apiInboxDetail(user.accessToken, kind, id), "inbox");
  }
  return attempt(async () => {
    may(role);
    const json = sampleDetailJson(kind, id, new Date());
    if (!json) throw new ApiRequestError(404, "not_found", "Not found.");
    return parseInboxDetail(json, kind);
  }, "inbox");
}

/** Saved replies; none (not an error) when the route is off or refuses. */
export async function readCanned(): Promise<Canned[]> {
  if (staffConsole() !== "on") return SAMPLE_CANNED;
  const user = await requireUser();
  const got = await attempt(async () => parseCanned(await apiRequest("/v1/admin/support/canned", user.accessToken)), "canned");
  return got.ok ? got.data : [];
}
