import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import { makeT } from "../../words";
import type { Qualification } from "@/lib/qualification/types";

import { JobQuestions } from "./JobQuestions";

afterEach(cleanup);
const t = makeT(appDict("en"));
const EMPTY: Qualification = { questions: [], rule: null };
const FULL: Qualification = {
  questions: [{ key: "bhk", text: "Which size?", type: "choice", options: ["2 BHK", "3 BHK"] }, { key: "budget", text: "Your budget?", type: "number", unit: "lakh" }],
  rule: { match: "all", conditions: [{ question: "bhk", op: "in", value: ["2 BHK"] }] },
};
const ok = { ok: true as const, data: { customName: null, enabled: true, status: "running", says: null } };
const saver = () => vi.fn(async () => ok as never);

describe("Questions to ask (a job's page)", () => {
  it("with none: says what they are for and offers Add a question; the rule is not offered until there is a question", () => {
    render(<JobQuestions initial={EMPTY} t={t} canChange save={saver()} />);
    expect(screen.getByText(/No questions yet/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add a question" })).toBeInTheDocument();
    expect(document.querySelector('[data-part="job-questions-rule"]')).toBeNull();
  });
  it("adds a question with its answers one on each line, turns the rule on with a condition, and Save sends the whole document", async () => {
    const save = saver();
    render(<JobQuestions initial={EMPTY} t={t} canChange save={save} />);
    fireEvent.click(screen.getByRole("button", { name: "Add a question" }));
    fireEvent.change(screen.getByLabelText("What the assistant asks"), { target: { value: "Which size of home?" } });
    fireEvent.change(screen.getByLabelText(/Answers the customer can give/), { target: { value: "2 BHK\n3 BHK" } });
    fireEvent.click(screen.getByRole("checkbox", { name: "Tell me if it is a good lead" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "2 BHK" }));
    fireEvent.click(screen.getByRole("button", { name: "Save questions" }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
    expect((save.mock.calls[0] as unknown[])[0]).toEqual({ questions: [{ key: "q1", text: "Which size of home?", type: "choice", options: ["2 BHK", "3 BHK"] }], rule: { match: "all", conditions: [{ question: "q1", op: "in", value: ["2 BHK"] }] } });
    expect(await screen.findByRole("status")).toHaveTextContent("Saved. The next calls will ask these.");
  });
  it("a problem is said in words before anything is sent (one answer is not enough), with the question's number", async () => {
    const save = saver();
    render(<JobQuestions initial={EMPTY} t={t} canChange save={save} />);
    fireEvent.click(screen.getByRole("button", { name: "Add a question" }));
    fireEvent.change(screen.getByLabelText("What the assistant asks"), { target: { value: "Which size?" } });
    fireEvent.change(screen.getByLabelText(/Answers the customer can give/), { target: { value: "only one" } });
    fireEvent.click(screen.getByRole("button", { name: "Save questions" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Give at least 2 answers.*\(Question 1\)/);
    expect(save).not.toHaveBeenCalled();
  });
  it("shows what is saved (the rule and its condition), removes a question with its conditions, and clears the document when none is left", async () => {
    const save = saver();
    render(<JobQuestions initial={FULL} t={t} canChange save={save} />);
    expect(screen.getByRole("checkbox", { name: "Tell me if it is a good lead" })).toBeChecked();
    expect(within(document.querySelector('[data-condition="0"]') as HTMLElement).getByRole("checkbox", { name: "2 BHK" })).toBeChecked();
    for (const q of ["bhk", "budget"]) fireEvent.click(within(document.querySelector(`[data-question="${q}"]`) as HTMLElement).getByRole("button", { name: "Remove" }));
    fireEvent.click(screen.getByRole("button", { name: "Save questions" }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
    expect((save.mock.calls[0] as unknown[])[0]).toBeNull();
  });
  it("a refusal of the API is shown as it is said; a member who may not change it only reads", async () => {
    const save = vi.fn(async () => ({ ok: false as const, error: "Only the Owner or an Admin can do that." }) as never);
    render(<JobQuestions initial={FULL} t={t} canChange save={save} />);
    fireEvent.click(screen.getByRole("button", { name: "Save questions" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Only the Owner or an Admin can do that.");
    cleanup();
    render(<JobQuestions initial={FULL} t={t} canChange={false} save={null} />);
    expect(screen.queryByRole("button", { name: "Save questions" })).toBeNull();
    expect(screen.getAllByLabelText("What the assistant asks")[0]).toBeDisabled();
    expect(screen.getByText("Only the Owner or an Admin can change the questions.")).toBeInTheDocument();
  });
});
