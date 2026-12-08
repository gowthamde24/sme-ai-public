import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { AskSession } from "../ask/use-ask-session";
import { PhoneConversation } from "./PhoneConversation";

vi.mock("../ask/LazyAskAnswer", () => ({ LazyAskAnswer: () => <p>the answer</p> }));
const words = { "tv6.conv.back": "Back to Today", "tv6.conv.show": "Show the conversation" };
const session = (over: Partial<AskSession> = {}) => ({ runs: 0, earlier: [], phase: "idle", mode: "ask", w: (k: string) => k, ...over }) as unknown as AskSession;

describe("Today's conversation on a phone", () => {
  it("is not there until a message is sent, then opens; Back returns to Today and one press shows it again", () => {
    const { rerender } = render(<PhoneConversation session={session()} words={words} />);
    expect(screen.queryByText("the answer")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
    rerender(<PhoneConversation session={session({ runs: 1, phase: "done" })} words={words} />);
    expect(screen.getByText("the answer")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Back to Today" }));
    expect(screen.queryByText("the answer")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Show the conversation" }));
    expect(screen.getByText("the answer")).toBeInTheDocument();
  });
  it("a conversation that was already there on arrival waits behind its button, and a new message opens it", () => {
    const { rerender } = render(<PhoneConversation session={session({ runs: 2, phase: "done" })} words={words} />);
    expect(screen.queryByText("the answer")).toBeNull();
    expect(screen.getByRole("button", { name: "Show the conversation" })).toBeInTheDocument();
    rerender(<PhoneConversation session={session({ runs: 3, phase: "asking" })} words={words} />);
    expect(screen.getByText("the answer")).toBeInTheDocument();
  });
});
