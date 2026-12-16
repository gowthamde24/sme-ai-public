import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { parseNotices } from "@/lib/notices/notices";

import { NoticeBar } from "./NoticeBar";
import { noticeProps } from "./NoticeSlot";

afterEach(cleanup);
const LATER = new Date(Date.now() + 3_600_000).toISOString();

describe("the notice bar", () => {
  it("one status line per notice, in the person's language; info and maintenance can be hidden, an incident cannot", () => {
    const notices = parseNotices({ items: [
      { id: "i", kind: "info", text: { en: "New: Get help", te: "కొత్తది" }, ends_at: LATER },
      { id: "x", kind: "incident", text: { en: "Calls are slow" }, ends_at: LATER },
    ] });
    const { container } = render(<NoticeBar {...noticeProps(notices, "te")} />);
    const lines = screen.getAllByRole("status");
    expect(lines).toHaveLength(2);
    expect(lines[0]).toHaveAttribute("data-kind", "incident");
    expect(lines[0]).toHaveTextContent("Calls are slow");
    expect(lines[1]).toHaveTextContent("కొత్తది");
    expect(screen.getAllByRole("button")).toHaveLength(1); // only the info line has Hide
    fireEvent.click(screen.getByRole("button"));
    expect(screen.getAllByRole("status")).toHaveLength(1);
    expect(container.innerHTML).not.toMatch(/rounded-(full|xl|2xl)/);
  });
  it("draws nothing without notices", () => {
    const { container } = render(<NoticeBar {...noticeProps([], "en")} />);
    expect(container).toBeEmptyDOMElement();
  });
});
