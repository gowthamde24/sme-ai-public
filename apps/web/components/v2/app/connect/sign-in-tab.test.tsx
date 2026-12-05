import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { announce, CHANNEL, isSignInTab, MAX_WAIT_MS, openSignInTab, useSignInTab, waitForAck, type StartResult } from "./sign-in-tab";

/** A stand-in for BroadcastChannel in which every instance hears every other instance of the same name. */
class FakeChannel {
  static all: FakeChannel[] = [];
  onmessage: ((e: MessageEvent) => void) | null = null;
  constructor(readonly name: string) {
    FakeChannel.all.push(this);
  }
  postMessage(data: unknown) {
    for (const c of FakeChannel.all) if (c !== this && c.name === this.name) c.onmessage?.({ data } as MessageEvent);
  }
  close() {
    FakeChannel.all = FakeChannel.all.filter((c) => c !== this);
  }
}
const fakeTab = () => {
  const tab = { closed: false, opener: {} as unknown, document: { title: "", body: { textContent: "" } }, location: { href: "" }, close: vi.fn(() => void (tab.closed = true)) };
  return tab;
};
type Tab = ReturnType<typeof fakeTab>;
const URL_OK = "https://accounts.zoho.com/oauth/v2/auth?x=1";

function Harness({ start, onChange, connected = false }: { start: () => Promise<StartResult>; onChange: () => void; connected?: boolean }) {
  const s = useSignInTab({ tool: "zoho_crm", onChange, connected });
  return (
    <div>
      <button onClick={() => void s.begin(start)}>go</button>
      <button onClick={s.cancel}>cancel</button>
      <span data-testid="phase">{s.phase.kind === "failed" ? `failed:${s.phase.word}` : s.phase.kind}</span>
      <span data-testid="gone">{String(s.tabGone)}</span>
    </div>
  );
}
const phase = () => screen.getByTestId("phase").textContent;
let tab: Tab;
let opened: ReturnType<typeof vi.fn>;
let assign: ReturnType<typeof vi.fn>;

beforeEach(() => {
  vi.useFakeTimers();
  FakeChannel.all = [];
  tab = fakeTab();
  opened = vi.fn(() => tab);
  assign = vi.fn();
  vi.stubGlobal("BroadcastChannel", FakeChannel);
  vi.spyOn(window, "open").mockImplementation(opened as never);
  vi.stubGlobal("location", { ...window.location, assign });
  window.sessionStorage.clear();
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("the sign-in opens in a NEW TAB, opened inside the click", () => {
  it("opens a blank tab BEFORE the sign-in address has been asked for, clears its link back to us, and gives it the address when it arrives; this tab waits", async () => {
    let answer!: (r: StartResult) => void;
    const start = vi.fn(() => new Promise<StartResult>((resolve) => (answer = resolve)));
    render(<Harness start={start} onChange={() => {}} />);
    await act(async () => screen.getByText("go").click());
    expect(opened).toHaveBeenCalledWith("", "_blank"); // inside the click: nothing was awaited yet
    expect(start).toHaveBeenCalledTimes(1);
    expect(tab.opener).toBeNull(); // the provider's page cannot reach back into Stack19
    expect(tab.location.href).toBe("");
    await act(async () => answer({ ok: true, url: URL_OK }));
    expect(tab.location.href).toBe(URL_OK);
    expect(assign).not.toHaveBeenCalled();
    expect(phase()).toBe("waiting");
  });
  it("the sign-in flag is in the new tab (a copy made when it opens) and gone from this tab right after", () => {
    let atOpen: string | null = null;
    opened.mockImplementation(() => {
      atOpen = window.sessionStorage.getItem("connect.signin.tab");
      return tab;
    });
    openSignInTab();
    expect(atOpen).toBe("1");
    expect(window.sessionStorage.getItem("connect.signin.tab")).toBeNull();
    expect(isSignInTab()).toBe(false);
    window.sessionStorage.setItem("connect.signin.tab", "1");
    expect(isSignInTab()).toBe(true);
  });
  it("a tab the browser refused is the old way: this tab goes to the provider, and nothing waits", async () => {
    opened.mockReturnValue(null);
    render(<Harness start={async () => ({ ok: true, url: URL_OK })} onChange={() => {}} />);
    await act(async () => screen.getByText("go").click());
    expect(assign).toHaveBeenCalledWith(URL_OK);
    expect(phase()).toBe("idle");
    expect(window.sessionStorage.getItem("connect.signin.tab")).toBeNull();
  });
  it("a start that is refused (the second step, too many tries) closes the blank tab and hands the refusal back", async () => {
    let result: StartResult | null = null;
    function Probe() {
      const s = useSignInTab({ tool: "zoho_crm", onChange: () => {} });
      return <button onClick={() => void s.begin(async () => ({ ok: false, error: "mfa" })).then((r) => (result = r))}>go</button>;
    }
    render(<Probe />);
    await act(async () => screen.getByText("go").click());
    expect(tab.close).toHaveBeenCalled();
    expect(result).toEqual({ ok: false, error: "mfa" });
    expect(assign).not.toHaveBeenCalled();
  });
});

describe("the waiting tab", () => {
  const waiting = async (onChange = vi.fn()) => {
    render(<Harness start={async () => ({ ok: true, url: URL_OK })} onChange={onChange} />);
    await act(async () => screen.getByText("go").click());
    expect(phase()).toBe("waiting");
    return onChange;
  };
  it("turns Connected the moment the other tab says so (a same-site message with only the tool and the word), and refreshes its data", async () => {
    const onChange = await waiting();
    const other = new FakeChannel(CHANNEL);
    await act(async () => other.postMessage({ type: "connected", tool: "zoho_crm" }));
    expect(phase()).toBe("connected");
    expect(onChange).toHaveBeenCalled();
  });
  it("a failure word from the other tab is kept as a closed word; a message about another tool, or a made-up one, changes nothing", async () => {
    await waiting();
    const other = new FakeChannel(CHANNEL);
    await act(async () => other.postMessage({ type: "connected", tool: "salesforce" }));
    await act(async () => other.postMessage({ type: "hack", tool: "zoho_crm" }));
    await act(async () => other.postMessage(null));
    expect(phase()).toBe("waiting");
    await act(async () => other.postMessage({ type: "failed", tool: "zoho_crm", word: "denied" }));
    expect(phase()).toBe("failed:denied");
    cleanup();
    await waiting();
    await act(async () => new FakeChannel(CHANNEL).postMessage({ type: "failed", tool: "zoho_crm", word: "<b>x</b>" }));
    expect(phase()).toBe("failed:error");
  });
  it("refreshes every 5 seconds as a fallback, and stops waiting after 10 minutes (closing the tab it opened)", async () => {
    const onChange = await waiting();
    await act(async () => void vi.advanceTimersByTime(5000));
    expect(onChange).toHaveBeenCalledTimes(1);
    await act(async () => void vi.advanceTimersByTime(5000));
    expect(onChange).toHaveBeenCalledTimes(2);
    await act(async () => void vi.advanceTimersByTime(MAX_WAIT_MS));
    expect(phase()).toBe("timeout");
    expect(tab.close).toHaveBeenCalled();
  });
  it("a window handle that reads CLOSED is only a hint (a provider that cuts the link between tabs makes it read closed while the person is still signing in): it keeps waiting and keeps asking the page's own data", async () => {
    const onChange = await waiting();
    tab.closed = true;
    await act(async () => void vi.advanceTimersByTime(1000));
    expect(screen.getByTestId("gone").textContent).toBe("true");
    expect(phase()).toBe("waiting"); // NOT "closed": the waiting goes on
    await act(async () => void vi.advanceTimersByTime(5000));
    expect(onChange).toHaveBeenCalled();
    expect(phase()).toBe("waiting");
    const other = new FakeChannel(CHANNEL);
    await act(async () => other.postMessage({ type: "connected", tool: "zoho_crm" })); // and the result still arrives
    expect(phase()).toBe("connected");
    expect(screen.getByTestId("gone").textContent).toBe("false");
  });
  it("the card turning connected (a refresh, a reload, a connection the other tab saved) ends the waiting even when no message ever came", async () => {
    const { rerender } = render(<Harness start={async () => ({ ok: true, url: URL_OK })} onChange={() => {}} />);
    await act(async () => screen.getByText("go").click());
    expect(phase()).toBe("waiting");
    rerender(<Harness start={async () => ({ ok: true, url: URL_OK })} onChange={() => {}} connected />);
    expect(phase()).toBe("connected");
    await act(async () => void vi.advanceTimersByTime(MAX_WAIT_MS)); // nothing times out any more
    expect(phase()).toBe("connected");
  });
  it("answers 'I am here' to a result from the other tab, so that tab may say it can be closed", async () => {
    await waiting();
    const heard: unknown[] = [];
    const other = new FakeChannel(CHANNEL);
    other.onmessage = (e) => heard.push(e.data);
    await act(async () => other.postMessage({ type: "connected", tool: "zoho_crm" }));
    expect(heard).toEqual([{ type: "ack", tool: "zoho_crm" }]);
  });
  it("Cancel closes the other tab and goes back to the button", async () => {
    await waiting();
    await act(async () => screen.getByText("cancel").click());
    expect(tab.close).toHaveBeenCalled();
    expect(phase()).toBe("idle");
  });
});

describe("announce: the other side of the message", () => {
  it("posts only the tool and one closed word on the same-site channel, never anything else", () => {
    vi.stubGlobal("BroadcastChannel", FakeChannel);
    const got: unknown[] = [];
    const listener = new FakeChannel(CHANNEL);
    listener.onmessage = (e) => got.push(e.data);
    announce({ type: "connected", tool: "hubspot" });
    announce({ type: "failed", tool: "pipedrive", word: "denied" });
    expect(got).toEqual([{ type: "connected", tool: "hubspot" }, { type: "failed", tool: "pipedrive", word: "denied" }]);
  });
  it("does nothing, and does not fail, in a browser without the channel", () => {
    vi.stubGlobal("BroadcastChannel", undefined);
    expect(() => announce({ type: "connected", tool: "hubspot" })).not.toThrow();
  });
});

describe("waitForAck: is another tab waiting for this result?", () => {
  it("is true when the waiting tab answers within the time, and only for that tool", async () => {
    vi.stubGlobal("BroadcastChannel", FakeChannel);
    const asked = waitForAck("hubspot", 1500);
    const waiter = new FakeChannel(CHANNEL);
    waiter.postMessage({ type: "ack", tool: "zoho_crm" }); // another tool: not for us
    waiter.postMessage({ type: "ack", tool: "hubspot" });
    await expect(asked).resolves.toBe(true);
  });
  it("is false when nobody answers (an ordinary visit, or the browser that refused the new tab), and in a browser without the channel", async () => {
    vi.stubGlobal("BroadcastChannel", FakeChannel);
    const asked = waitForAck("hubspot", 1500);
    await act(async () => void vi.advanceTimersByTime(1600));
    await expect(asked).resolves.toBe(false);
    vi.stubGlobal("BroadcastChannel", undefined);
    await expect(waitForAck("hubspot")).resolves.toBe(false);
  });
});
