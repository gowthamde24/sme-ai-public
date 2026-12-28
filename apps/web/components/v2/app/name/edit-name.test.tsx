import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { wordsFor } from "@/i18n/app-words";
import type { EditNameResult } from "@/lib/names/edit-name";

import { EditName } from "./EditName";

const W = wordsFor("en", ["ename."]);
afterEach(cleanup);
const draw = (save = vi.fn(async (): Promise<EditNameResult> => ({ ok: true })), name = "Suneeta") => {
  render(<EditName words={W} name={name} save={save} />);
  return save;
};
const open = async () => {
  fireEvent.click(screen.getByRole("button", { name: "Edit name" }));
  return (await screen.findByLabelText("Name")) as HTMLInputElement;
};

describe("Edit name", () => {
  it("is a button, and opens a box with the present name, Save and Cancel", async () => {
    draw();
    const box = await open();
    expect(box).toHaveValue("Suneeta");
    expect(box).toHaveFocus();
    expect(screen.getAllByRole("button").map((b) => b.textContent)).toEqual(["Save", "Cancel"]);
  });
  it("Enter saves the tidied name, says so, and gives the focus back to the button", async () => {
    const save = draw();
    const box = await open();
    fireEvent.change(box, { target: { value: "  సునీత   రెడ్డి " } });
    fireEvent.submit(box.form!);
    expect(await screen.findByText("Name saved.")).toHaveAttribute("role", "status");
    expect(save.mock.calls).toEqual([["సునీత రెడ్డి"]]);
    await waitFor(() => expect(screen.getByRole("button", { name: "Edit name" })).toHaveFocus());
  });
  it("Esc cancels, saves nothing, and does not reach the page behind it", async () => {
    const save = draw();
    const behind = vi.fn();
    window.addEventListener("keydown", behind);
    const box = await open();
    fireEvent.change(box, { target: { value: "Other" } });
    fireEvent.keyDown(box, { key: "Escape" });
    window.removeEventListener("keydown", behind);
    expect(screen.queryByLabelText("Name")).toBeNull();
    expect(save).not.toHaveBeenCalled();
    expect(behind).not.toHaveBeenCalled();
    expect(await open()).toHaveValue("Suneeta");
  });
  it.each([["  ", "Type the name first."], ["12345", "A name needs letters, not only numbers or signs."], ["a".repeat(81), "This name is too long. Make it shorter."]])("refuses %s with a plain sentence, without asking the server", async (typed, sentence) => {
    const save = draw();
    const box = await open();
    fireEvent.change(box, { target: { value: typed } });
    fireEvent.submit(box.form!);
    expect(screen.getByRole("alert")).toHaveTextContent(sentence);
    expect(box).toHaveAttribute("aria-invalid", "true");
    expect(save).not.toHaveBeenCalled();
  });
  it("the same name again just closes", async () => {
    const save = draw();
    fireEvent.submit((await open()).form!);
    expect(screen.queryByLabelText("Name")).toBeNull();
    expect(save).not.toHaveBeenCalled();
  });
  it.each([["forbidden", "You cannot change names. Ask the owner."], ["gone", "This person is not in your list any more. Refresh the page."], ["down", "The name was not saved. Try again."]] as const)("%s: the typed name stays, with the reason", async (error, sentence) => {
    draw(vi.fn(async (): Promise<EditNameResult> => ({ ok: false, error })));
    const box = await open();
    fireEvent.change(box, { target: { value: "Sunitha" } });
    fireEvent.submit(box.form!);
    expect(await screen.findByRole("alert")).toHaveTextContent(sentence);
    expect(box).toHaveValue("Sunitha");
  });
  it("a request that breaks says the name was not saved", async () => {
    draw(vi.fn(async (): Promise<EditNameResult> => { throw new Error("offline"); }));
    const box = await open();
    fireEvent.change(box, { target: { value: "Sunitha" } });
    fireEvent.submit(box.form!);
    expect(await screen.findByRole("alert")).toHaveTextContent("The name was not saved. Try again.");
  });
});
