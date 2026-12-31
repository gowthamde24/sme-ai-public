import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { MessagesHub } from "./MessagesHub";
import { messageTiles } from "./messages-model";

const WORDS: Record<string, string> = {
  "msg.sub": "Choose what.", "msg.steps": "1 What", "msg.what": "What do you want to tell?", "msg.mine": "Your messages", "msg.mine.none": "Nothing yet.", "msg.mine.na": "Could not be read.", "msg.real.off": "Not on for real businesses.",
  "msg.kind.exam": "Exam dates", "msg.kind.exam.h": "When the exams are.", "msg.kind.ptm": "Parent meeting", "msg.kind.ptm.h": "Date and place.", "msg.kind.marks": "Marks", "msg.kind.marks.h": "From your file.",
  "camp.kind.exam": "Exam", "camp.status.draft": "Draft", "camp.status.done": "Done", "vi.lang.code": "en", "msg.parents": "{n} parents",
};
const tiles = messageTiles("/app/tenants/t1", ["programmes"], { marks: true }).filter((t) => ["exam", "ptm", "marks"].includes(t.kind));
const camp = (id: string, kind: string, status: string, name: string) => ({ id, name, kind, status, recipients: 31, created_at: "2026-12-29T10:00:00Z" }) as never;

import { CampaignHub } from "./CampaignHub";

describe("a message to parents keeps the way under Messages to parents", () => {
  const detail = { id: "c1", name: "Term 2 exam dates", kind: "exam", status: "draft", recipients: 31, total_amount_paise: 0 } as never;
  const W = { "camp.back": "All campaigns", "msg.back": "All messages", "camp.tabs": "Tabs", "camp.status.draft": "Draft", "camp.kind.exam": "Exam", "camp.people": "{n} people" };
  it("its way back is All messages and its four tabs stay under the announcements address", () => {
    render(<CampaignHub base="/app/tenants/t1" words={W} campaign={detail} tab="overview" section="announcements">x</CampaignHub>);
    expect(screen.getByRole("link", { name: "All messages" })).toHaveAttribute("href", "/app/tenants/t1/announcements");
    for (const a of document.querySelectorAll("nav a")) expect(a.getAttribute("href")).toMatch(/^\/app\/tenants\/t1\/announcements\/c1/);
  });
  it("without a section it is a campaign as before", () => {
    render(<CampaignHub base="/app/tenants/t1" words={W} campaign={detail} tab="overview">x</CampaignHub>);
    expect(screen.getByRole("link", { name: "All campaigns" })).toHaveAttribute("href", "/app/tenants/t1/campaigns");
  });
});

describe("Messages to parents", () => {
  it("shows a tile per kind, each a real link, and the steps", () => {
    render(<MessagesHub title="Messages to parents" base="/app/tenants/t1" words={WORDS} tiles={tiles} campaigns={[]} canMake realOff={false} />);
    expect(screen.getByRole("heading", { level: 1, name: "Messages to parents" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Exam dates/ })).toHaveAttribute("href", "/app/tenants/t1/announcements/new?kind=exam");
    expect(screen.getByRole("link", { name: /Marks/ })).toHaveAttribute("href", "/app/tenants/t1/marks");
    expect(screen.getByText("1 What")).toBeInTheDocument();
    expect(screen.getByText("Nothing yet.")).toBeInTheDocument();
  });
  it("lists the messages made so far with their state, newest first as given, and a day written like the rest of the app", () => {
    render(<MessagesHub title="T" base="/app/tenants/t1" words={WORDS} tiles={tiles} campaigns={[camp("c1", "exam", "draft", "Term 2 exams"), camp("c2", "offer", "done", "A sale")]} canMake realOff={false} />);
    const row = screen.getByRole("link", { name: /Term 2 exams/ });
    expect(row).toHaveAttribute("href", "/app/tenants/t1/announcements/c1"); // (a message opens under Messages to parents, not under Campaigns)
    expect(within(row).getByText("Draft")).toBeInTheDocument();
    expect(row).toHaveTextContent("29 Dec 2026");
    expect(row).toHaveTextContent("31 parents"); // (how many parents, beside the kind and the day)
    expect(screen.queryByText("A sale")).toBeNull(); // an offer is not a message to parents
  });
  it("a viewer sees the kinds but cannot open them; a list that could not be read says so; a real business sees the note", () => {
    render(<MessagesHub title="T" base="/app/tenants/t1" words={WORDS} tiles={tiles} campaigns={null} canMake={false} realOff />);
    expect(screen.queryByRole("link", { name: /Exam dates/ })).toBeNull();
    expect(screen.getByText("Exam dates")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Could not be read.");
    expect(screen.getByRole("note")).toHaveTextContent("Not on for real businesses.");
  });
});
