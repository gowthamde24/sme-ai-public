import { describe, expect, it } from "vitest";

import { exportsOfWorkspace, parseExports } from "./privacy";

const A = "11111111-1111-4111-8111-111111111111";
const B = "22222222-2222-4222-8222-222222222222";
const row = (n: number, scope: "person" | "workspace", tenant: string | null) => ({ id: `00000000-0000-4000-8000-00000000000${n}`, scope, tenant_id: tenant, status: "ready", requested_at: "2026-12-07T10:00:00Z", ready_at: null, expires_at: null, size_bytes: null, error_code: null });
/** `GET /v1/me/data-exports` for ONE person who owns TWO workspaces: it answers with everything they asked for. */
const answer = { exports: [row(1, "person", null), row(2, "workspace", A), row(3, "workspace", B)] };
const shown = (workspace: string) => parseExports(exportsOfWorkspace(answer, workspace)).map((e) => e.id.slice(-1));

describe("one person, two workspaces: the data exports a workspace's page shows", () => {
  it("their own account copy and this workspace's copy, never the other workspace's", () => {
    expect(shown(B)).toEqual(["1", "3"]);
    expect(shown(A.toUpperCase())).toEqual(["1", "2"]);
  });
  it("a workspace copy that does not say which workspace is not shown, and no workspace id travels on to the screen", () => {
    expect(parseExports(exportsOfWorkspace({ exports: [row(4, "workspace", null)] }, A))).toEqual([]);
    expect(JSON.stringify(parseExports(exportsOfWorkspace(answer, A)))).not.toContain(A);
  });
});
