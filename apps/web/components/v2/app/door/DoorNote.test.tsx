import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { appDict } from "@/i18n/app";
import { DOOR_VERSION, parseDoor } from "@/lib/door/door";

import { DoorNote } from "./DoorNote";

afterEach(cleanup);
const closed = parseDoor({ open: false, available: true, statements_version: DOOR_VERSION, accepted_version: null, accepted_at: null, needs_special_review: false, can_accept: true });
const open = parseDoor({ open: true, available: true, statements_version: DOOR_VERSION, accepted_version: DOOR_VERSION, accepted_at: "2026-12-14T10:00:00Z", needs_special_review: false, can_accept: false });
const href = "/app/tenants/t1/add-lead#door";

describe("the real-data door's one line (Today, the WhatsApp panel)", () => {
  for (const lang of ["en", "te", "hi", "kn"] as const) {
    it(`${lang}: the Owner of a closed workspace is told what is ignored and gets the link to the four ticks`, () => {
      const words = appDict(lang) as Record<string, string>;
      render(<DoorNote door={closed} role="owner" words={words} href={href} />);
      const note = screen.getByRole("note");
      expect(note).toHaveTextContent(words["door.note.title"]);
      expect(note).toHaveTextContent(words["door.note.body"]);
      expect(screen.getByRole("link", { name: words["door.note.link"] })).toHaveAttribute("href", href);
      expect(document.body.textContent).not.toMatch(/\{brand\}|door\.note/);
    });
  }
  it("nothing for anyone but the Owner, for an open door, a door in review, words of another version, or no answer", () => {
    const words = appDict("en") as Record<string, string>;
    const { container, rerender } = render(<DoorNote door={closed} role="admin" words={words} href={href} />);
    expect(container.textContent).toBe("");
    rerender(<DoorNote door={open} role="owner" words={words} href={href} />);
    expect(container.textContent).toBe("");
    rerender(<DoorNote door={closed && { ...closed, needsSpecialReview: true }} role="owner" words={words} href={href} />);
    expect(container.textContent).toBe("");
    rerender(<DoorNote door={closed && { ...closed, statementsVersion: "2099-01-01" }} role="owner" words={words} href={href} />);
    expect(container.textContent).toBe("");
    rerender(<DoorNote door={null} role="owner" words={words} href={href} />);
    expect(container.textContent).toBe("");
  });
  it("without the Leads screens the line still says it, with no link to a page that is not there", () => {
    const words = appDict("en") as Record<string, string>;
    render(<DoorNote door={closed} role="owner" words={words} href={null} />);
    expect(screen.getByRole("note")).toHaveTextContent(words["door.note.body"]);
    expect(screen.queryByRole("link")).toBeNull();
  });
});
