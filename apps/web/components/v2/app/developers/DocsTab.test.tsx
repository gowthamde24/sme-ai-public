// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("next/link", () => ({ default: ({ href, children, ...rest }: { href: string; children: React.ReactNode }) => <a href={href} {...rest}>{children}</a> }));

import { wordsFor } from "@/i18n/app-words";
import { DEVELOPER_PAGE_WORDS } from "@/lib/developer/page-words";

import { DevelopersView } from "./DevelopersView";
import { DocsTab } from "./DocsTab";
import { FirstRequest } from "./FirstRequest";

afterEach(cleanup);
const ADDRESS = "https://api.example/api/v1";
const RAW = /\b(dvd|dvh|dvp)\.[a-z0-9_]+(\.[a-z0-9_]+)*\b/;
const words = (lang: "en" | "te" | "hi" | "kn") => wordsFor(lang, [...DEVELOPER_PAGE_WORDS]);

describe("Docs and downloads", () => {
  it("has every section the owner asked for, and the two downloads", () => {
    const { container } = render(<DocsTab words={words("en")} base="/d" address={ADDRESS} lang="curl" />);
    for (const id of ["dl", "start", "auth", "calls", "hooks", "errors", "limits", "modes"]) expect(container.querySelector(`#${id}`), id).not.toBeNull();
    const openapi = screen.getByRole("link", { name: "OpenAPI file (JSON)" });
    expect(openapi).toHaveAttribute("href", "/developer-api/openapi.json");
    expect(screen.getByRole("link", { name: "Postman collection" })).toHaveAttribute("href", "/developer-api/postman_collection.json");
    expect(container).toHaveTextContent("set base_url to https://api.example");
    expect(container).toHaveTextContent("60 requests a minute, 10 calls a minute");
    expect(container).toHaveTextContent("Idempotency-Key");
    expect(container).toHaveTextContent("sk_test_");
    expect(container).toHaveTextContent("Every answer says Stack19-Mode: test.");
  });
  it("shows the requests in the chosen language, with this environment's address, and the signature check in Node and Python", () => {
    const { container, rerender } = render(<DocsTab words={words("en")} base="/d" address={ADDRESS} lang="curl" />);
    expect(container).toHaveTextContent(`curl ${ADDRESS}/me`);
    rerender(<DocsTab words={words("en")} base="/d" address={ADDRESS} lang="python" />);
    expect(container).toHaveTextContent("requests.get(");
    expect(container).toHaveTextContent(`"${ADDRESS}/me"`);
    expect(container).toHaveTextContent("hmac.compare_digest");
    expect(container).toHaveTextContent("crypto.timingSafeEqual");
    expect(screen.getByRole("link", { name: "Node" })).toHaveAttribute("href", "/d?tab=docs&lang=node#calls");
  });
  it("says first that webhooks are not open yet", () => {
    const { container } = render(<DocsTab words={words("en")} base="/d" address={ADDRESS} lang="curl" />);
    const note = container.querySelector('#hooks [data-part="docs-hooks-soon"]') as HTMLElement;
    expect(note).toHaveTextContent("Webhooks are not open yet.");
  });
  it("copies a sample", async () => {
    const writeText = vi.fn(async () => undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const { container } = render(<DocsTab words={words("en")} base="/d" address={ADDRESS} lang="curl" />);
    const block = container.querySelector('[data-part="docs-call-me"]') as HTMLElement;
    fireEvent.click(within(block).getAllByRole("button", { name: "Copy" })[0]);
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(expect.stringContaining(`curl ${ADDRESS}/me`)));
    expect(await within(block).findByRole("button", { name: "Copied" })).toBeInTheDocument();
  });
  it.each(["en", "te", "hi", "kn"] as const)("draws no raw word key (%s)", (lang) => {
    const { container } = render(<DocsTab words={words(lang)} base="/d" address={ADDRESS} lang="node" />);
    expect(container.textContent).not.toMatch(RAW);
    expect(container.textContent).not.toMatch(/\{(address|header)\}/);
  });
  it("the tab on the page is this, not a 'not open yet' note", () => {
    render(<DevelopersView words={words("en")} ui="en" base="/d" tab="docs" lang="curl" keys={null} />);
    expect(document.body).not.toHaveTextContent("Not open yet");
    expect(screen.getByRole("heading", { name: "Quick start" })).toBeInTheDocument();
  });
});

describe("the empty states: the first request to run", () => {
  it("API keys: says to make a key first, shows GET /me with a Copy button, says test keys call no one, links to Docs", () => {
    const { container } = render(<FirstRequest words={words("en")} base="/d" address={ADDRESS} where="keys" />);
    expect(container).toHaveTextContent("You have no key yet");
    expect(container).toHaveTextContent(`curl ${ADDRESS}/me`);
    expect(container).toHaveTextContent("Test keys never call anyone");
    expect(screen.getByRole("button", { name: "Copy" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Docs and downloads/ })).toHaveAttribute("href", "/d?tab=docs");
  });
  it("API activity: says what will appear here", () => {
    const { container } = render(<FirstRequest words={words("te")} base="/d" address={ADDRESS} where="activity" plain />);
    expect(container.textContent).not.toMatch(RAW);
    expect(container).toHaveTextContent(`curl ${ADDRESS}/me`);
  });
});
