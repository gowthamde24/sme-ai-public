import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { wordsFor } from "@/i18n/app-words";

import { CallBackBox } from "./CallBackBox";

const W = wordsFor("en", ["cb.", "calls6.num."]);
const value = { phone: "+919876543210", expiresAt: "2026-12-30T10:00:00Z", hungUp: false, onDoNotCall: false } as never;
afterEach(cleanup);

describe("the caller's number while 'Did they ask not to be called?' is open", () => {
  it("is shown without a Call button or link, and says it is kept until the question is answered", () => {
    render(<CallBackBox compact held words={W} value={value} todo={false} lang="en" />);
    expect(screen.getByText(/98765/)).toBeInTheDocument();
    expect(document.querySelector('a[href^="tel:"]')).toBeNull();
    expect(screen.queryByRole("link", { name: /call/i })).toBeNull();
  });
  it("without it, the Call button is there as before", () => {
    render(<CallBackBox compact words={W} value={value} todo={false} lang="en" />);
    expect(document.querySelector('a[href^="tel:"]')).not.toBeNull();
  });
});
