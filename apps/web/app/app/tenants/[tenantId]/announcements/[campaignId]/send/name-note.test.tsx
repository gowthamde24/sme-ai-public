import { render } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const names = vi.fn();
vi.mock("../../child-names", () => ({ studentFirstNames: (...a: unknown[]) => names(...a) }));
vi.mock("@/components/v2/app/campaigns/name-check", () => ({ NameCheckDone: () => <i data-part="done" /> }));
vi.mock("@/i18n/get-lang", () => ({ getLang: async () => "en" }));

import { NameNote } from "./name-note";

const draw = async (text: string) => render(await NameNote({ accessToken: "tok", tenantId: "t", scope: { programmeId: "p" }, text }));
beforeEach(() => names.mockReset());

describe("the note about a child's name (streams in behind the page)", () => {
  it("a whole word that is a first name of the class warns, and asks for that class", async () => {
    names.mockResolvedValue({ names: ["Meena", "Ravi"], complete: true });
    const { container } = await draw("Hello, ask Meena to come early. – {{business}}");
    expect(container.querySelector("[data-part=name-warning]")).toHaveTextContent("Is this about one child?");
    expect(names).toHaveBeenCalledWith("tok", "t", { programmeId: "p" });
  });
  it("no name: nothing is drawn; a check that could not read everyone says so (never silent)", async () => {
    names.mockResolvedValue({ names: ["Meena"], complete: true });
    const quiet = await draw("Annual day on 5 January");
    expect(quiet.container.querySelector("[data-part=name-warning], [data-part=name-partial]")).toBeNull();
    expect(quiet.container.querySelector("[data-part=done]")).not.toBeNull(); // (it always tells the page it is done: Send opens)
    names.mockResolvedValue({ names: ["Meena"], complete: false });
    expect((await draw("Annual day on 5 January")).container.querySelector("[data-part=name-partial]")).toHaveTextContent("could not check every name");
    names.mockResolvedValue({ names: ["Meena"], complete: false });
    expect((await draw("Please ask Meena")).container.querySelector("[data-part=name-warning]")).not.toBeNull(); // (a found name wins over 'not complete')
  });
});
