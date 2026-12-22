import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

const FORM_ID = "11111111-1111-4111-8111-111111111111";

// the chunk itself: arrives, never arrives (a slow phone) or fails to load (a deploy swapped it). lazy-create-company-form is NOT mocked: its real next/dynamic wrapper is under test.
// Each test loads it afresh (vi.resetModules, then vi.doMock): the chunk's fate is decided when it is first asked for, and next/dynamic keeps it.
const open = async (mode: "real" | "pending" | "fail") => {
  vi.resetModules();
  vi.doUnmock("./create-company-form");
  if (mode !== "real") vi.doMock("./create-company-form", () => (mode === "pending" ? new Promise(() => {}) : Promise.reject(new Error("chunk failed"))));
  const { AddButton } = await import("@/components/v2/app/AddButton");
  const { CreateCompanyForm } = await import("./lazy-create-company-form");
  render(
    <AddButton label="Add a company">
      <CreateCompanyForm action={vi.fn()} formId={FORM_ID} />
    </AddButton>,
  );
  const button = screen.getByRole("button", { name: "Add a company" });
  fireEvent.click(button);
  await act(async () => {
    await new Promise((r) => setTimeout(r, 20));
  });
  return button;
};

afterEach(() => cleanup());

describe("the records tabs' 'Add a company' form, a chunk of its own", () => {
  it("arrives: the form opens in place and the focus is in its first field, as before", async () => {
    await open("real");
    expect(await screen.findByRole("form")).toBeInTheDocument(); // waits for the chunk (a fixed 20 ms was flaky on a busy machine)
    await waitFor(() => expect(document.activeElement).toBe(document.getElementById("company-name")));
  });
  it.each(["pending", "fail"] as const)("%s: the panel is empty (no field, no button to press), the 'Add a company' button stays and the page does not break", async (mode) => {
    const button = await open(mode);
    expect(screen.queryByRole("form")).toBeNull();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.getAllByRole("button")).toEqual([button]);
    expect(button).toHaveAttribute("aria-expanded", "true");
  });
});
