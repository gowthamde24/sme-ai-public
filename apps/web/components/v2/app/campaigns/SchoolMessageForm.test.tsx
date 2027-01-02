import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ProgrammeOut } from "@contracts/education";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

import { SchoolMessageForm } from "./SchoolMessageForm";

const WORDS: Record<string, string> = {
  "msg.title": "Messages to parents", "msf.title.exam": "New exam message", "msf.title.fee_due": "New fee reminder", "msf.title.info": "New information message",
  "msf.p1": "1. What do you want to tell?", "msf.p2": "2. Who gets it?", "msf.p3": "3. When does it go?",
  "msf.f.title.exam": "Which exam", "msf.f.first.exam": "First day", "msf.f.last": "Last day", "msf.f.note.exam": "Where the timetable is (if you want)", "msf.f.note.info": "Your message, in your own words", "msf.f.link": "One link", "msf.f.first.info": "Last day (if there is one)",
  "msf.f.count": "{n} of {max}", "msf.f.err": "Please check the questions marked below.", "msf.err.required": "Please fill this.", "msf.err.too_long": "Too long.", "msf.err.link_short": "No short links.",
  "msf.who.all": "The whole school", "msf.who.class": "One class", "msf.who.pick": "Class", "msf.who.section": "Section", "msf.who.section.all": "All sections", "msf.who.fee": "The parents who still owe a fee.", "msf.who.count": "{n} students here.",
  "msf.when.now": "Now", "msf.when.day": "On a day", "msf.when.day.label": "Day", "msf.when.time": "Time", "msf.when.remind": "Remind once more, 1 day before",
  "msf.goes.today": "Goes today at {time}.", "msf.goes.tomorrow": "Goes tomorrow at {time}.", "msf.goes.day": "Goes on {day} at {time}.", "msf.goes.fee": "Goes on each parent's own due day at {time}.", "msf.goes.remind": "A reminder goes on {day} at 9 am.", "msf.goes.remind.fee": "A reminder also goes the day before.",
  "msf.bubble.title": "How the parent reads it", "msf.bubble.fill": "Fill the questions to see the message.", "msf.check": "Check and send", "msf.working": "One moment…", "today.err.generic": "Something went wrong.",
};
const PROGRAMMES = [{ id: "p5", name: "Class 5", students: 31, groups: [{ id: "g5a", label: "A", students: 16 }, { id: "g5b", label: "B", students: 15 }] }, { id: "p6", name: "Class 6", students: 20, groups: [] }] as unknown as ProgrammeOut[];
const draw = (kind: "exam" | "fee_due" | "info", action = vi.fn(async () => ({ ok: true as const, campaignId: "c1", added: 31, skipped: 2 })), extra: Partial<React.ComponentProps<typeof SchoolMessageForm>> = {}) =>
  render(<SchoolMessageForm base="/app/tenants/t1" words={WORDS} kind={kind} programmes={PROGRAMMES} school="Vidya Public School" lang="en" campaignId="c1" action={action as never} {...extra} />);
// A FIXED clock: the form reads "today" in India (indiaClock), and the dates below (first day 5 January, a message "on 2 January") must stay in the future on any day the suite runs. Only Date is faked, so waitFor and timers still run.
beforeEach(() => { vi.useFakeTimers({ toFake: ["Date"] }); vi.setSystemTime(new Date("2026-12-31T06:00:00Z")); });
afterEach(() => { vi.useRealTimers(); cleanup(); push.mockClear(); });

describe("the simple message form", () => {
  it("an exam asks only its questions, in three short parts, with its own heading and a way back", () => {
    draw("exam");
    expect(screen.getByRole("heading", { level: 1, name: "New exam message" })).toBeInTheDocument();
    for (const l of ["Which exam", "First day", "Last day", "Where the timetable is (if you want)"]) expect(screen.getByLabelText(l)).toBeInTheDocument();
    for (const id of ["msf-place", "msf-teacher", "msf-link"]) expect(document.getElementById(id), id).toBeNull(); // (not the questions of an exam)
    expect(screen.getByRole("heading", { name: "2. Who gets it?" })).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/campaign|template|steps|highest amount|due date/i);
  });
  it("the message appears as the parent reads it, as soon as the questions are answered (with the school's name)", () => {
    draw("exam");
    expect(screen.getByText("Fill the questions to see the message.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Which exam"), { target: { value: "Term 2" } });
    fireEvent.change(screen.getByLabelText("First day"), { target: { value: "2027-01-05" } });
    fireEvent.change(screen.getByLabelText("Last day"), { target: { value: "2027-01-16" } });
    expect(document.querySelector("[data-part=msg-bubble]")).toHaveTextContent("Hello, Term 2 exams start on 5 January. The last exam is on 16 January. All the best! – Vidya Public School");
  });
  it("the message bubble comes before the Check and send button (on a phone it is read first)", () => {
    draw("exam");
    const bubble = document.querySelector("[data-part=bubble-card]") as HTMLElement;
    const button = screen.getByRole("button", { name: "Check and send" });
    expect(bubble.compareDocumentPosition(button) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
  it("every field has its own id, so each label opens its own field (an event's Time and the Time it goes are different)", () => {
    render(<SchoolMessageForm base="/app/tenants/t1" words={{ ...WORDS, "msf.title.event": "New event message", "msf.f.time": "Time of the event" }} kind="event" programmes={PROGRAMMES} school="S" lang="en" campaignId="c1" action={vi.fn() as never} />);
    const ids = [...document.querySelectorAll("input[id], textarea[id], select[id]")].map((e) => e.id);
    expect(new Set(ids).size).toBe(ids.length);
    expect(screen.getByLabelText("Time of the event").id).toBe("msf-time");
    expect(screen.getByLabelText("Time").id).toBe("msf-when-time");
  });
  it("who: the whole school or one class (and a section), with the number of students said live", () => {
    draw("exam");
    expect(screen.getByText("51 students here.")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("One class"));
    expect(screen.getByText("31 students here.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Section"), { target: { value: "g5a" } });
    expect(screen.getByText("16 students here.")).toBeInTheDocument();
  });
  it("a fee reminder has nothing to fill in: who is said, and only the time and the day-before tick are asked", () => {
    draw("fee_due");
    expect(document.querySelector("[data-part=who-fee]")).toHaveTextContent("The parents who still owe a fee.");
    expect(screen.queryByLabelText("Which exam")).toBeNull();
    expect(screen.queryByRole("heading", { name: "1. What do you want to tell?" })).toBeNull();
    expect(document.querySelector("[data-part=msg-bubble]")).toHaveTextContent("Please pay at the school office or by UPI");
  });
  it("the information: a counter, and a short link is refused in plain words", () => {
    draw("info");
    fireEvent.change(screen.getByLabelText("Your message, in your own words"), { target: { value: "Bring a notebook" } });
    expect(screen.getByText("16 of 300")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("One link"), { target: { value: "https://bit.ly/x" } });
    fireEvent.click(screen.getByRole("button", { name: "Check and send" }));
    expect(screen.getAllByRole("alert").map((a) => a.textContent)).toContain("No short links.");
  });
  it("Check and send: unanswered questions are said and nothing is made; answered ones go to the server once and open the confirm page", async () => {
    const action = vi.fn(async () => ({ ok: true as const, campaignId: "c1", added: 31, skipped: 2 }));
    draw("exam", action);
    fireEvent.click(screen.getByRole("button", { name: "Check and send" }));
    expect(screen.getAllByText("Please fill this.").length).toBeGreaterThan(0);
    expect(action).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("Which exam"), { target: { value: "Term 2" } });
    fireEvent.change(screen.getByLabelText("First day"), { target: { value: "2027-01-05" } });
    fireEvent.change(screen.getByLabelText("Last day"), { target: { value: "2027-01-16" } });
    fireEvent.change(screen.getByLabelText("Day"), { target: { value: "2027-01-02" } });
    fireEvent.click(screen.getByRole("button", { name: "Check and send" }));
    await waitFor(() => expect(action).toHaveBeenCalledTimes(1));
    const [id, input] = action.mock.calls[0] as unknown as [string, { kind: string; when: { mode: string; day: string }; audience: { mode: string } }];
    expect(id).toBe("c1");
    expect(input).toMatchObject({ kind: "exam", when: { mode: "day", day: "2027-01-02" }, audience: { mode: "all" } });
    await waitFor(() => expect(push).toHaveBeenCalledWith("/app/tenants/t1/announcements/c1/send"));
  });
  it("the answers are kept in this browser, so Change on the next page puts them back", async () => {
    sessionStorage.setItem("msg:old", JSON.stringify({ kind: "exam", fields: { title: "Term 1", first: "2026-09-01", last: "2026-09-10", time: "", place: "", teacher: "", note: "", link: "" }, when: { mode: "day", day: "2026-08-30", time: "10:00", remind: true }, audience: { mode: "all", programmeId: "p5", groupId: "" } }));
    draw("exam", undefined, { fromId: "old" });
    await waitFor(() => expect((screen.getByLabelText("Which exam") as HTMLInputElement).value).toBe("Term 1"));
    expect((screen.getByLabelText("Remind once more, 1 day before") as HTMLInputElement).checked).toBe(true);
  });
  it("a refusal from the server is said, and the button works again", async () => {
    const action = vi.fn(async () => ({ ok: false as const, error: "Something went wrong.", field: undefined }));
    draw("fee_due", action as never);
    fireEvent.click(screen.getByRole("button", { name: "Check and send" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Something went wrong.");
    expect(screen.getByRole("button", { name: "Check and send" })).toBeEnabled();
  });
});
