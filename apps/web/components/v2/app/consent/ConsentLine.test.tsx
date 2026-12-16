import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ConsentLine } from "./ConsentLine";

const WORDS = { title: "The line for your form", hint: "Put this sentence next to the tick box.", copy: "Copy the line", copied: "Copied", langs: { en: "English", te: "తెలుగు" } };
afterEach(cleanup);

describe("the line for a business's own form", () => {
  it("shows the exact sentence and copies it", async () => {
    const writeText = vi.fn(async () => undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    render(<ConsentLine lines={[{ lang: "en", text: "By submitting, you agree to be called and messaged by Lakshmi Silks about this enquiry." }]} words={WORDS} />);
    expect(screen.getByText(/By submitting, you agree to be called and messaged by Lakshmi Silks/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Copy the line" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith("By submitting, you agree to be called and messaged by Lakshmi Silks about this enquiry."));
    expect(await screen.findByRole("button", { name: "Copied" })).toBeInTheDocument();
  });
  it("names the language when there is more than one, and draws nothing without lines", () => {
    const { container, unmount } = render(<ConsentLine lines={[{ lang: "en", text: "A" }, { lang: "te", text: "B" }]} words={WORDS} />);
    expect(screen.getByText("తెలుగు")).toBeInTheDocument();
    expect(container.querySelectorAll("li")).toHaveLength(2);
    unmount();
    const empty = render(<ConsentLine lines={[]} words={WORDS} />);
    expect(empty.container).toBeEmptyDOMElement();
  });
});
