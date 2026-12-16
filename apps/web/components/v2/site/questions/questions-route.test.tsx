import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { notFoundMock } from "@/test/helpers";

vi.mock("next/navigation", () => ({ notFound: () => notFoundMock(), usePathname: () => "/questions", useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }) }));
vi.mock("next/headers", () => ({ cookies: async () => ({ get: () => undefined }), headers: async () => ({ get: () => null }) }));

import { QuestionScreen, QuestionsHub, questionsMetadata } from "./QuestionsScreens";

afterEach(() => {
  cleanup();
  vi.unstubAllEnvs();
});

describe("/questions and /questions/<slug>", () => {
  it("are a plain 404 until QUESTIONS_PAGES=1", async () => {
    await expect(QuestionsHub()).rejects.toThrow();
    expect(await questionsMetadata(null)).toEqual({});
  });
  it("the hub lists each group with its questions, each a link to its own page", async () => {
    vi.stubEnv("QUESTIONS_PAGES", "1");
    render(await QuestionsHub());
    expect(screen.getByRole("heading", { level: 1, name: "Questions and answers" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Pricing and cost" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "How much does Stack19 cost?" })).toHaveAttribute("href", "/questions/how-much-does-stack19-cost");
    expect(screen.queryByRole("heading", { name: "About Stack19" })).toBeNull(); // a group without questions is not drawn
  });
  it("a question page: the short answer first, the details, one product link, related questions, and FAQ data with exactly that answer", async () => {
    vi.stubEnv("QUESTIONS_PAGES", "1");
    const { container } = render(await QuestionScreen({ slug: "can-i-delete-my-data" }));
    expect(screen.getByRole("heading", { level: 1, name: "Can I delete my data?" })).toBeInTheDocument();
    expect(container.querySelector('[data-part="short-answer"]')).toHaveTextContent(/^Yes, at any time\./);
    expect(container.querySelector('[data-part="product-link"]')).toHaveAttribute("href", "/data-deletion");
    expect(container.querySelector('[data-part="product-link"]')).toHaveTextContent("Delete your data");
    expect(screen.getByRole("link", { name: "Where is my data kept?" })).toBeInTheDocument();
    const ld = [...container.querySelectorAll('script[type="application/ld+json"]')].map((s) => JSON.parse(s.textContent ?? "{}"));
    expect(ld.find((d) => d["@type"] === "FAQPage").mainEntity[0].name).toBe("Can I delete my data?");
    const meta = await questionsMetadata("can-i-delete-my-data");
    expect(meta.title).toBe("Can I delete my data? · Stack19");
    expect(meta.alternates?.canonical).toBe("/questions/can-i-delete-my-data");
  });
  it("an unknown question is a 404", async () => {
    vi.stubEnv("QUESTIONS_PAGES", "1");
    await expect(QuestionScreen({ slug: "nope-nope" })).rejects.toThrow();
  });
});
