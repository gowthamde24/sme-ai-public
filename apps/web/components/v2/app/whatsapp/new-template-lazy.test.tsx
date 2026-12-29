import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { NewTemplate } from "./NewTemplate";

afterEach(cleanup);

it("the form comes with the press: first a quiet box, then the form", async () => {
  render(<NewTemplate taken={[]} create={vi.fn()} onSaved={vi.fn()} words={{ "wa.tpl.new.open": "New template", "wa.tpl.new.body": "Message" }} />);
  fireEvent.click(screen.getByRole("button", { name: "New template" }));
  expect(document.querySelector('[data-part="new-template-coming"]')).not.toBeNull();
  expect(await screen.findByLabelText("Message", {}, { timeout: 15_000 })).toBeVisible();
  expect(document.querySelector('[data-part="new-template-coming"]')).toBeNull();
});

it("a page opened with the form open brings it by itself, without a press", async () => {
  render(<NewTemplate startOpen taken={[]} create={vi.fn()} onSaved={vi.fn()} words={{ "wa.tpl.new.open": "New template", "wa.tpl.new.body": "Message" }} />);
  expect(screen.queryByRole("button", { name: "New template" })).toBeNull();
  expect(await screen.findByLabelText("Message", {}, { timeout: 15_000 })).toBeVisible();
});
