// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { appDict } from "@/i18n/app";
import type { JobSetting } from "@/lib/jobs/detail";
import { mockJobDetail } from "@/lib/jobs/detail-mock";
import { MOCK_JOBS } from "@/lib/jobs/mock";

import { JobPage } from "./JobPage";
import type { JobPageActions } from "./types";

vi.mock("./LazyJobLists", async () => ({
  JobPower: (await import("./JobPower")).JobPower,
  ...(await import("./JobLists")),
  FailureCard: (await import("./JobFailure")).FailureCard,
  JobRenameForm: (await import("./JobRenameForm")).JobRenameForm,
  NameLine: (await import("./NameLine")).NameLine,
  TryCard: (await import("./JobTry")).TryCard,
  WhoTalks: (await import("./WhoTalks")).WhoTalks,
}));

afterEach(cleanup);
const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("jobs."))); // only what the job page passes
const rows: JobSetting[] = [
  { key: "follow_up_with", type: "choice", value: "business", options: ["business", "owner", "team", "name"], more: true },
  { key: "follow_up_name", type: "text", value: "", options: [], more: true, maxLength: 40 },
];
const detail = () => {
  const d = mockJobDetail(MOCK_JOBS.find((j) => j.kind === "speed_to_lead")!.id)!;
  return { ...d, settings: [...d.settings, ...rows] };
};
const patched = { ok: true as const, data: { customName: null, enabled: true, status: "running" as const, says: null } };
const view = (over: Partial<JobPageActions> = {}) => {
  const actions = { setSetting: vi.fn(async () => patched), setFollowUpName: vi.fn(async () => patched), ...over } as unknown as JobPageActions;
  render(<JobPage detail={detail()} words={words} base="/app/tenants/t" lang="en" ago={{ unit: "min", n: 9 }} actions={actions} />);
  return actions;
};
const list = () => screen.getByRole("combobox", { name: "Who should it say it will check with?", hidden: true });
const choose = (v: string) => fireEvent.change(list(), { target: { value: v } });
const box = () => screen.queryByRole("textbox", { name: "Name to say", hidden: true });
const save = () => screen.getByRole("button", { name: "Save the name", hidden: true });

describe("who follows up, per employee (C1's follow-up contract)", () => {
  it("is a list with plain words and no raw key; another choice is saved at once", async () => {
    const a = view();
    for (const o of ["Same as the business setting", "The owner", "The team", "A name"]) expect(screen.getByRole("option", { name: o, hidden: true })).toBeInTheDocument();
    expect(box()).toBeNull();
    expect(document.body.textContent).not.toMatch(/\b(jobs|vc|sp)\.[a-z_]+\.[a-z_.]+/);
    choose("team");
    await waitFor(() => expect(a.setSetting).toHaveBeenCalledWith("follow_up_with", "team"));
  });
  it("'A name' only opens the box; Save sends the trimmed name (never the choice alone), and an empty one is said to be wrong", async () => {
    const a = view();
    choose("name");
    await waitFor(() => expect(box()).not.toBeNull());
    expect(a.setSetting).not.toHaveBeenCalled();
    fireEvent.click(save());
    expect(screen.getByText(/up to 40 characters/)).toBeInTheDocument();
    fireEvent.change(box()!, { target: { value: "Sita 2" } });
    fireEvent.click(save());
    expect(screen.getByText(/Numbers are not accepted/)).toBeInTheDocument();
    expect(a.setFollowUpName).not.toHaveBeenCalled();
    fireEvent.change(box()!, { target: { value: " Lakshmi madam " } });
    fireEvent.click(save());
    await waitFor(() => expect(a.setFollowUpName).toHaveBeenCalledWith("Lakshmi madam"));
    expect(a.setSetting).not.toHaveBeenCalled();
  });
  it("after another choice the old name is gone (the API clears it), so the box opens empty and can be saved again", async () => {
    const a = view();
    choose("name");
    await waitFor(() => expect(box()).not.toBeNull());
    fireEvent.change(box()!, { target: { value: "Sita" } });
    fireEvent.click(save());
    await waitFor(() => expect(save()).toBeDisabled());
    choose("team");
    await waitFor(() => expect(a.setSetting).toHaveBeenCalledWith("follow_up_with", "team"));
    choose("name");
    await waitFor(() => expect(box()).toHaveValue(""));
    expect(save()).toBeEnabled();
  });
  it("keeps what was typed when the save is refused", async () => {
    view({ setFollowUpName: vi.fn(async () => ({ ok: false as const, kind: "invalid" as const, error: "That name was not accepted.", fields: ["follow_up_name"] })) });
    choose("name");
    await waitFor(() => expect(box()).not.toBeNull());
    fireEvent.change(box()!, { target: { value: "Sita madam" } });
    fireEvent.click(save());
    expect(await screen.findByText("That name was not accepted.")).toBeInTheDocument();
    expect(box()).toHaveValue("Sita madam");
    expect(save()).toBeEnabled();
  });
});
