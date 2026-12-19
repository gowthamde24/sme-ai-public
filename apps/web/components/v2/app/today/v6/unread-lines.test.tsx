import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("./use-live-call", () => ({ useLiveCall: () => null }));

import { appDict } from "@/i18n/app";

import { buildDay } from "./day-data";
import { ResultsCard } from "./Lower";
import WorkingOn from "./WorkingOn";
import YourDay from "./YourDay";

const words = Object.fromEntries(Object.entries(appDict("en") as Record<string, string>).filter(([k]) => k.startsWith("tv6.")));
const t = (k: string) => words[k] ?? k;
const NOW = Date.parse("2026-12-19T05:30:00Z"); // 11:00 in India
afterEach(() => cleanup());

describe("Today never says 'nothing' when it could not read (19 Dec 2026)", () => {
  it("Your day: calls not known say so; known and empty say 'No calls yet today'", () => {
    const unknown = buildDay({ now: NOW, calls: null, visits: [], sent: null, planned: null });
    expect(unknown.callsKnown).toBe(false);
    render(<YourDay view={unknown} words={words} tenantId="t" mockLive={null} />);
    expect(screen.getByText("Today's calls could not be shown just now.")).toBeInTheDocument();
    expect(screen.queryByText(/No calls yet today/)).toBeNull();
    cleanup();
    render(<YourDay view={buildDay({ now: NOW, calls: [], visits: [], sent: null, planned: null })} words={words} tenantId="t" mockLive={null} />);
    expect(screen.getByText("No calls yet today. They show here as they come.")).toBeInTheDocument();
  });
  it("Running now: tasks that could not be read are not 'Nothing is running'", () => {
    render(<WorkingOn working={undefined} words={words} />);
    expect(screen.getByText("Could not be shown just now.")).toBeInTheDocument();
    expect(screen.queryByText(/Nothing is running/)).toBeNull();
    cleanup();
    render(<WorkingOn working={null} words={words} />);
    expect(screen.getByText(/Nothing is running/)).toBeInTheDocument();
  });
  it("This week's results: unread is not 'Nothing yet this week'", () => {
    render(<ResultsCard stages={[]} costs={[]} unread t={t} />);
    expect(screen.getByText("Could not be shown just now.")).toBeInTheDocument();
    cleanup();
    render(<ResultsCard stages={[]} costs={[]} t={t} />);
    expect(screen.getByText("Nothing yet this week.")).toBeInTheDocument();
  });
});
