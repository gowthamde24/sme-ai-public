import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import ConsoleError from "./(console)/error";
import ConsoleLoading from "./(console)/loading";

afterEach(cleanup);

describe("the console's loading and error screens", () => {
  it("loading: the shape of a page, announced once as Loading…", () => {
    render(<ConsoleLoading />);
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("Loading…");
    expect(status.querySelectorAll('[aria-hidden="true"]').length).toBeGreaterThan(0);
    expect(status.className).toContain("sc-loading");
  });
  it("error: plain words, the reference for support, and Try again asks again; never the error's own words", () => {
    const retry = vi.fn();
    const error = Object.assign(new Error("relation admin.secret does not exist"), { digest: "1234567890" });
    render(<ConsoleError error={error} retry={retry} />);
    expect(screen.getByRole("heading", { name: "The staff console could not load" })).toBeInTheDocument();
    expect(screen.getByText("1234567890")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/relation|secret/);
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(retry).toHaveBeenCalledOnce();
  });
  it("error without a reference draws no reference line", () => {
    render(<ConsoleError error={new Error("x")} retry={vi.fn()} />);
    expect(document.querySelector('[data-part="reference"]')).toBeNull();
  });
});
