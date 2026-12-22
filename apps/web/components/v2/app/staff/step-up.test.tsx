import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const signOut = vi.fn(async () => undefined);
vi.mock("@/app/staff/actions", () => ({ staffSignOutAction: () => signOut() }));

import { CTL } from "@/lib/staff/control-words";
import { NUM } from "@/lib/staff/numbers-words";
import { PRIV } from "@/lib/staff/privacy-words";
import { SIGN_IN_AGAIN } from "@/lib/staff/step-up";
import { overviewJson } from "@/lib/staff/staff-fixtures";
import { parseOverview } from "@/lib/staff/types";
import { SUP } from "@/lib/staff/words";

import { StaffSidebar } from "./StaffSidebar";
import { StepUp } from "./StepUp";

afterEach(() => {
  cleanup();
  signOut.mockClear();
});

describe("a fresh sign-in code in the staff console (21 Dec 2026: there was no way to sign out)", () => {
  it("the refusal that asks for one has a button that signs out; any other message has none", async () => {
    render(<StepUp text={SIGN_IN_AGAIN} />);
    const button = screen.getByRole("button", { name: "Sign out and sign in again" });
    expect(button).toHaveAttribute("type", "button"); // inside a dialog's form it must not send that form
    fireEvent.click(button);
    await waitFor(() => expect(signOut).toHaveBeenCalledTimes(1));
    cleanup();
    render(<StepUp text="That did not go through." />);
    expect(screen.queryByRole("button")).toBeNull();
  });
  it("every screen's words for that refusal are the ones the button knows", () => {
    for (const text of [CTL.fail.second_confirm_required, NUM.fail.second_confirm_required, PRIV.fail.second_confirm_required, SUP.signInAgain]) expect(text).toBe(SIGN_IN_AGAIN);
  });
  it("the menu has Sign out and My account (the person's own two-step page) for every role", () => {
    for (const role of ["owner", "support", "viewer"] as const) {
      render(<StaffSidebar me={{ staffId: "s", name: "Anu", role, secondFactor: true } as never} overview={parseOverview(overviewJson(role))} keep="" />);
      expect(screen.getByRole("button", { name: "Sign out" })).toHaveAttribute("type", "submit");
      expect(screen.getByRole("link", { name: "My account" })).toHaveAttribute("href", "/app/security");
      cleanup();
    }
  });
});
