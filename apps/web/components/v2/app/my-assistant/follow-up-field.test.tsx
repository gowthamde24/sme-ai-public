// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PracticeOutcome } from "@/components/v2/app/practice/PracticeOutcome";
import { appDict } from "@/i18n/app";
import { parseServerMessage } from "@/lib/browser-voice/protocol";

import { makeT } from "../words";
import { FollowUpWithField } from "./FollowUpWithField";

afterEach(cleanup);
const words = appDict("en") as Record<string, string>;
const t = makeT(words);

describe("'Who should the assistant say it will check with?'", () => {
  it("saves Owner and Team at once; a name only with its button, and not an empty one", () => {
    const change = vi.fn();
    render(<FollowUpWithField t={t} value={{ value: "owner", name: null, saved: false }} canEdit saving={false} onChange={change} />);
    expect(screen.getByRole("radio", { name: "The owner" })).toBeChecked();
    fireEvent.click(screen.getByRole("radio", { name: "The team" }));
    expect(change).toHaveBeenLastCalledWith({ value: "team" });
    change.mockClear();
    fireEvent.click(screen.getByRole("radio", { name: "A name" }));
    expect(change).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Save the name" }));
    expect(screen.getByRole("alert")).toHaveTextContent("up to 40 characters");
    fireEvent.change(screen.getByLabelText("Name to say (up to 40 characters)"), { target: { value: " Lakshmi madam " } });
    fireEvent.click(screen.getByRole("button", { name: "Save the name" }));
    expect(change).toHaveBeenCalledWith({ value: "name", name: "Lakshmi madam" });
  });
  it("is greyed for someone who is not the Owner", () => {
    render(<FollowUpWithField t={t} value={{ value: "name", name: "Sita", saved: true }} canEdit={false} saving={false} onChange={vi.fn()} />);
    for (const r of screen.getAllByRole("radio")) expect(r).toBeDisabled();
    expect(screen.getByLabelText("Name to say (up to 40 characters)")).toHaveValue("Sita");
    expect(screen.getByRole("button", { name: "Save the name" })).toBeDisabled();
  });
});

describe("a practice call says what to-do a real call would make", () => {
  const say = (m: Record<string, unknown>) => parseServerMessage(JSON.stringify({ type: "practice_outcome", ...m }));
  it("reads the follow-up alone or with not-being-called, and ignores half of one", () => {
    expect(say({ follow_up: "question", with: "team" })).toEqual({ type: "practice_outcome", followUp: { why: "question", who: "team" } });
    expect(say({ do_not_call: "yes", follow_up: "asked_to_be_called", with: "Ravi" })).toEqual({ type: "practice_outcome", doNotCall: "yes", followUp: { why: "asked_to_be_called", who: "Ravi" } });
    for (const bad of [{ follow_up: "question" }, { with: "owner" }, { follow_up: "sales", with: "owner" }, { follow_up: "question", with: "x".repeat(41) }]) expect(say(bad)).toBeNull();
  });
  it("names the owner or the team in words, and a typed name as it is (even one with a $ in it)", () => {
    const show = (who: string) => {
      cleanup();
      render(<PracticeOutcome outcome={null} followUp={{ why: "asked_to_be_called", who }} words={(k) => words[k]} prefix="tv6.talk.outcome" />);
      return screen.getByRole("status").textContent;
    };
    expect(show("owner")).toBe("In a real call, you would get a to-do to call this person back. It names: the owner.");
    expect(show("team")).toContain("It names: the team.");
    expect(show("Anand $& Co")).toContain("It names: Anand $& Co.");
  });
});
