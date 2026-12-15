import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { redirectMock, redirectTarget } from "@/test/helpers";

const requireUser = vi.fn();
const fetchMe = vi.fn();
const fetchAccountSetup = vi.fn();
const atWorkspaceLimit = vi.fn();
const isStaffAccount = vi.fn();

vi.mock("next/navigation", () => ({
  redirect: (to: string) => redirectMock(to),
}));
vi.mock("@/lib/auth/session", () => ({ requireUser: () => requireUser() }));
vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/client")>()),
  fetchMe: (token: string) => fetchMe(token),
}));
vi.mock("@/lib/api/account", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api/account")>()), fetchAccountSetup: (...a: unknown[]) => fetchAccountSetup(...a) }));
vi.mock("@/lib/api/plan", () => ({ atWorkspaceLimit: (...a: unknown[]) => atWorkspaceLimit(...a) }));
vi.mock("@/lib/staff/is-staff", () => ({ isStaffAccount: (...a: unknown[]) => isStaffAccount(...a), staffConsoleHref: () => "https://ops.example.test/staff" }));
vi.mock("./actions", () => ({ signOut: vi.fn(), createTenantAction: vi.fn() }));

import AppPage from "./page";

const USER = {
  id: "11111111-1111-1111-1111-111111111111",
  email: "owner@example.test",
  accessToken: "tok",
};
const TENANT = {
  id: "22222222-2222-2222-2222-222222222222",
  name: "Acme Silks",
  slug: "acme-silks",
};
const SECOND = { id: "33333333-3333-3333-3333-333333333333", name: "Second Shop", slug: "second-shop" };

describe("/app page", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    requireUser.mockResolvedValue(USER);
    fetchAccountSetup.mockResolvedValue({ state: "none", tenantId: null, businessName: null });
    atWorkspaceLimit.mockResolvedValue(false);
    isStaffAccount.mockResolvedValue(false);
  });

  it("an Owner already at their workspace limit sees no \"Add a workspace\" (owner, 15 Dec 2026: never the refusal sentence); below it the button is there", async () => {
    fetchMe.mockResolvedValue({ user_id: USER.id, memberships: [{ role: "owner", tenant: TENANT }, { role: "viewer", tenant: SECOND }] });
    atWorkspaceLimit.mockResolvedValue(true);
    render(await AppPage());
    expect(atWorkspaceLimit).toHaveBeenCalledWith("tok", [TENANT.id]); // only the workspaces the person owns
    expect(screen.queryByText("Add a workspace")).toBeNull();
    document.body.innerHTML = "";
    atWorkspaceLimit.mockResolvedValue(false);
    render(await AppPage());
    expect(screen.getByText("Add a workspace")).toBeInTheDocument();
  });

  it("a staff account with no workspace gets \"Open the staff console\" (to the console's own host) instead of \"Add a workspace\", and is not sent to set-up", async () => {
    fetchMe.mockResolvedValue({ user_id: USER.id, memberships: [] });
    fetchAccountSetup.mockResolvedValue({ state: "needed", tenantId: null, businessName: null });
    isStaffAccount.mockResolvedValue(true);
    render(await AppPage());
    expect(isStaffAccount).toHaveBeenCalledWith("tok");
    expect(screen.getByRole("link", { name: "Open the staff console" })).toHaveAttribute("href", "https://ops.example.test/staff");
    expect(screen.queryByText("Add a workspace")).toBeNull();
    expect(fetchAccountSetup).not.toHaveBeenCalled();
  });

  it("asks whether someone is staff only when they have no workspace", async () => {
    fetchMe.mockResolvedValue({ user_id: USER.id, memberships: [{ role: "owner", tenant: TENANT }, { role: "viewer", tenant: SECOND }] });
    render(await AppPage());
    expect(isStaffAccount).not.toHaveBeenCalled();
    expect(screen.queryByRole("link", { name: "Open the staff console" })).toBeNull();
  });

  it("renders the real memberships returned by /v1/me, fetched with the user's token", async () => {
    fetchMe.mockResolvedValue({
      user_id: USER.id,
      memberships: [{ role: "owner", tenant: TENANT }, { role: "viewer", tenant: SECOND }], // two: with one the page goes straight to Today
    });
    render(await AppPage());
    expect(fetchMe).toHaveBeenCalledWith("tok");
    expect(
      screen.getByRole("cell", { name: "Acme Silks" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("cell", { name: "acme-silks" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "owner" })).toBeInTheDocument();
    expect(screen.getByText(/owner@example.test/)).toBeInTheDocument();
  });

  it("links each workspace to its tenant page", async () => {
    fetchMe.mockResolvedValue({
      user_id: USER.id,
      memberships: [{ role: "owner", tenant: TENANT }, { role: "viewer", tenant: SECOND }],
    });
    render(await AppPage());
    expect(screen.getByRole("link", { name: "Acme Silks" })).toHaveAttribute(
      "href",
      `/app/tenants/${TENANT.id}`,
    );
  });

  it("one subscriber is one business: with exactly one workspace there is no list, the person goes to its Today", async () => {
    fetchMe.mockResolvedValue({ user_id: USER.id, memberships: [{ role: "owner", tenant: TENANT }] });
    expect(await redirectTarget(() => AppPage())).toBe(`/app/tenants/${TENANT.id}`);
  });

  it("a confirmed account with no business yet goes to the set-up screen", async () => {
    fetchMe.mockResolvedValue({ user_id: USER.id, memberships: [] });
    fetchAccountSetup.mockResolvedValue({ state: "needed", tenantId: null, businessName: "Asha Silks" });
    expect(await redirectTarget(() => AppPage())).toBe("/setup");
    expect(fetchAccountSetup).toHaveBeenCalledWith("tok");
  });

  it("does not ask about set-up for anyone who has a workspace, whether one or several", async () => {
    fetchMe.mockResolvedValue({ user_id: USER.id, memberships: [{ role: "owner", tenant: TENANT }] });
    await redirectTarget(() => AppPage());
    fetchMe.mockResolvedValue({ user_id: USER.id, memberships: [{ role: "owner", tenant: TENANT }, { role: "viewer", tenant: SECOND }] });
    render(await AppPage());
    expect(fetchAccountSetup).not.toHaveBeenCalled();
  });

  it("an invited person with no workspace yet (nothing to set up), or a set-up state that cannot be read, sees the empty list, not the set-up screen", async () => {
    fetchMe.mockResolvedValue({ user_id: USER.id, memberships: [] });
    render(await AppPage());
    expect(screen.getByText(/do not belong to a workspace yet/i)).toBeInTheDocument();
    document.body.innerHTML = "";
    fetchAccountSetup.mockRejectedValue(new ApiRequestError(503, "api_unreachable", "down"));
    render(await AppPage());
    expect(screen.getByText(/do not belong to a workspace yet/i)).toBeInTheDocument();
  });

  it("a rejected session while reading the set-up state goes to /login", async () => {
    fetchMe.mockResolvedValue({ user_id: USER.id, memberships: [] });
    fetchAccountSetup.mockRejectedValue(new ApiAuthError("expired"));
    expect(await redirectTarget(() => AppPage())).toBe("/login");
  });

  it("explains an empty state instead of inventing data", async () => {
    fetchMe.mockResolvedValue({ user_id: USER.id, memberships: [] });
    render(await AppPage());
    expect(
      screen.getByText(/do not belong to a workspace yet/i),
    ).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("shows an error, not fake data, when the API is down", async () => {
    fetchMe.mockRejectedValue(
      new ApiRequestError(503, "api_unreachable", "down"),
    );
    render(await AppPage());
    expect(screen.getByRole("alert")).toHaveTextContent(/could not load/i);
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("sends the user back to /login when the API rejects the session", async () => {
    fetchMe.mockRejectedValue(new ApiAuthError("expired"));
    expect(await redirectTarget(() => AppPage())).toBe("/login");
  });

  it("refuses to render when the API and Supabase Auth disagree about who this is", async () => {
    fetchMe.mockResolvedValue({
      user_id: "99999999-9999-9999-9999-999999999999",
      memberships: [],
    });
    expect(await redirectTarget(() => AppPage())).toBe("/login");
  });

  it("an unauthenticated visitor never reaches the API call", async () => {
    requireUser.mockImplementation(() => redirectMock("/login"));
    expect(await redirectTarget(() => AppPage())).toBe("/login");
    expect(fetchMe).not.toHaveBeenCalled();
  });
});
