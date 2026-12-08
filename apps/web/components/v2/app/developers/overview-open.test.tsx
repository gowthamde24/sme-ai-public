import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({ default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a> }));

import { DevelopersView } from "./DevelopersView";

afterEach(cleanup);
const words = { "dvp.title": "Developers", "dvp.soon": "Not open yet." };
const view = (open?: boolean) => render(<DevelopersView words={words} ui="en" base="/d" tab="overview" lang="curl" keys={null} open={open} />);

describe("under the first samples", () => {
  it("says 'Not open yet' only where the developer API does not answer", () => {
    view(false);
    expect(document.body).toHaveTextContent("Not open yet.");
    cleanup();
    view(true);
    expect(document.body).not.toHaveTextContent("Not open yet.");
  });
});
