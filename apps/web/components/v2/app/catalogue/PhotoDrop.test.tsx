import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("./LazyItemFieldsClassic", async () => ({ ItemFieldsClassic: (await import("./ItemFieldsClassic")).ItemFieldsClassic }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }) }));

import { ITEM } from "@/lib/api/materials-fixtures";

import { ProductEditor, type EditorActions } from "../materials/ProductEditor";
import { WORDS as MAT_WORDS, BASE as MAT_BASE } from "../materials/mat-test-kit";
import { BASE, WORDS, file, makeWorld } from "./catalogue-test-kit";
import { ItemEditor } from "./ItemEditor";
import { PhotoDrop, holdsFiles } from "./PhotoDrop";

const ID = "c27a36f2-ef14-5f33-b10f-3e03bade04aa";
let n = 0;
beforeEach(() => {
  n = 0;
  vi.spyOn(crypto, "randomUUID").mockImplementation(() => `0f8a927d-7777-4a77-8a77-${String(++n).padStart(12, "0")}` as `${string}-${string}-${string}-${string}-${string}`);
  URL.createObjectURL = vi.fn((f: Blob) => `blob:${(f as File).name}`);
  URL.revokeObjectURL = vi.fn();
});
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const zone = () => document.querySelector('[data-drop="photos"]') as HTMLElement;
const tray = () => Array.from(document.querySelectorAll("[data-tray=photos] > li"));
const drag = (files: File[], types = ["Files"]) => ({ dataTransfer: { files, types, dropEffect: "none" } });
function catalogue() {
  const world = makeWorld(null);
  render(<ItemEditor base={BASE} itemId={ID} item={null} role="owner" words={WORDS} uploadUrl={`${BASE}/catalogue/${ID}/photos`} actions={world.actions} uploader={world.uploader} prepare={async (f) => ({ ok: true as const, blob: f as Blob })} go={vi.fn()} />);
}
/** A drop event on the window that is not handled by any drop area. */
function strayDrop(types: string[]) {
  const e = new Event("drop", { bubbles: true, cancelable: true });
  Object.defineProperty(e, "dataTransfer", { value: { types, files: [] } });
  window.dispatchEvent(e);
  return e;
}

describe("dropping photos on an item's photo section (owner, 22 Dec 2026: upload button AND drag and drop)", () => {
  it("a drop goes the same way as Choose photos: each photo shows at once, the first as the cover", () => {
    catalogue();
    fireEvent.drop(zone(), drag([file("a.jpg"), file("b.png", "image/png")]));
    expect(tray()).toHaveLength(2);
    expect(tray()[0]).toHaveTextContent("Cover");
    expect(screen.getAllByRole("img").map((i) => i.getAttribute("src"))).toEqual(["blob:a.jpg", "blob:b.png"]);
  });

  it("a file that is not a photo is refused in words and the good ones are kept", () => {
    catalogue();
    fireEvent.drop(zone(), drag([file("notes.pdf", "application/pdf"), file("b.jpg")]));
    expect(screen.getByRole("alert")).toHaveTextContent("notes.pdf: Use a JPEG, PNG or WebP photo.");
    expect(tray()).toHaveLength(1);
  });

  it("the section shows a dashed border only while files are over it; dragged text does not light it", () => {
    catalogue();
    fireEvent.dragEnter(zone(), drag([], ["text/plain"]));
    expect(zone()).not.toHaveAttribute("data-over");
    fireEvent.dragEnter(zone(), drag([file("a.jpg")]));
    expect(zone()).toHaveAttribute("data-over", "true");
    expect(zone().className).toContain("border-brand-edge");
    fireEvent.dragLeave(zone(), drag([file("a.jpg")]));
    expect(zone()).not.toHaveAttribute("data-over");
  });

  it("while the form is open, files dropped anywhere else on the page are caught (the browser does not open the photo and lose the form); text drops and a closed form are left alone", () => {
    catalogue();
    expect(strayDrop(["Files"]).defaultPrevented).toBe(true);
    expect(strayDrop(["text/plain"]).defaultPrevented).toBe(false);
    cleanup();
    expect(strayDrop(["Files"]).defaultPrevented).toBe(false);
  });

  it("the keyboard way is unchanged: the drop area is not a control, and Choose photos is still the button that opens the picker", () => {
    catalogue();
    expect(zone()).not.toHaveAttribute("tabindex");
    expect(zone()).not.toHaveAttribute("role");
    expect(zone().tagName).toBe("SECTION");
    expect(zone()).toHaveAccessibleName("Photos");
    const input = document.querySelector("input[data-input=choose]") as HTMLInputElement;
    const opened = vi.spyOn(input, "click");
    const button = screen.getByRole("button", { name: "Choose photos" });
    button.focus();
    expect(button).toHaveFocus();
    fireEvent.click(button);
    expect(opened).toHaveBeenCalledTimes(1);
  });

  it("building materials: the same drop on the product form", () => {
    const actions = { save: vi.fn(), saveCustom: vi.fn(), remove: vi.fn(), reorder: vi.fn() } as unknown as EditorActions;
    render(<ProductEditor base={MAT_BASE} itemId={ITEM} item={null} role="owner" words={MAT_WORDS} actions={actions} uploadUrl={`${MAT_BASE}/materials/${ITEM}/material-photos`} go={vi.fn()} uploader={vi.fn() as never} prepare={async (f) => ({ ok: true, blob: f })} />);
    fireEvent.drop(zone(), drag([file("paver.jpg")]));
    expect(tray()).toHaveLength(1);
  });

  it("while the form is busy (saving), a drop adds nothing", () => {
    const got = vi.fn();
    render(
      <PhotoDrop labelledBy="x" disabled onFiles={got}>
        <h2 id="x">Photos</h2>
      </PhotoDrop>,
    );
    fireEvent.dragEnter(zone(), drag([file("a.jpg")]));
    expect(zone()).not.toHaveAttribute("data-over");
    fireEvent.drop(zone(), drag([file("a.jpg")]));
    expect(got).not.toHaveBeenCalled();
  });

  it("holdsFiles reads the dragged types", () => {
    expect(holdsFiles(["Files"])).toBe(true);
    expect(holdsFiles(["text/plain", "text/uri-list"])).toBe(false);
    expect(holdsFiles(undefined)).toBe(false);
  });
});
