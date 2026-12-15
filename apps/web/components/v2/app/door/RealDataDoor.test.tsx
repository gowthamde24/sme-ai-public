import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { BRAND_NAME } from "@/design/brand";
import { appDict } from "@/i18n/app";
import { DOOR_VERSION, parseDoor } from "@/lib/door/door";

import { RealDataDoor } from "./RealDataDoor";

afterEach(cleanup);
const door = parseDoor({ open: false, available: true, statements_version: DOOR_VERSION, accepted_version: null, accepted_at: null, needs_special_review: false, can_accept: true });
const action = async () => undefined;

describe("Before you add your real customers", () => {
  for (const lang of ["en", "te", "hi", "kn"] as const) {
    it(`${lang}: four required, unticked statements in the language, and the button`, () => {
      const words = appDict(lang) as Record<string, string>;
      render(<RealDataDoor door={door} role="owner" words={words} action={action} answer={null} />);
      const boxes = screen.getAllByRole("checkbox");
      expect(boxes).toHaveLength(4);
      for (const b of boxes) {
        expect(b).not.toBeChecked();
        expect(b).toBeRequired();
      }
      for (const n of [1, 2, 3, 4]) expect(screen.getByText(words[`door.s${n}`].replaceAll("{brand}", BRAND_NAME))).toBeTruthy(); // the store says {brand}, the page says the name
      expect(screen.getByRole("button", { name: words["door.button"] })).toBeTruthy();
      if (lang === "kn") for (const n of [1, 2, 3, 4]) expect(words[`door.s${n}`]).not.toMatch(/ಸ್ಟ್ಯಾಕ್/); // Stack19 stays Stack19
      expect(document.body.textContent).not.toContain("{brand}");
    });
  }
  it("others are told only the Owner can; done says so; an open door shows nothing", () => {
    const words = appDict("en") as Record<string, string>;
    const { container, rerender } = render(<RealDataDoor door={door} role="sales" words={words} action={action} answer={null} />);
    expect(screen.getByText(words["door.ask_owner"])).toBeTruthy();
    expect(screen.queryByRole("checkbox")).toBeNull();
    rerender(<RealDataDoor door={door} role="owner" words={words} action={action} answer="done" />);
    expect(screen.getByRole("status")).toHaveTextContent(words["door.done"]);
    rerender(<RealDataDoor door={parseDoor({ open: true, available: true, statements_version: DOOR_VERSION, accepted_version: DOOR_VERSION, accepted_at: "2026-12-14T10:00:00Z", needs_special_review: false, can_accept: false })} role="owner" words={words} action={action} answer={null} />);
    expect(container.textContent).toBe("");
  });
});
