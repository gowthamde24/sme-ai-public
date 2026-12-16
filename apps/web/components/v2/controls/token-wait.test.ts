import { act, renderHook } from "@testing-library/react";
import type { FormEvent } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TOKEN_WAIT_MS, useTokenWait } from "./token-wait";

function press(form: { requestSubmit: () => void }) {
  const e = { preventDefault: vi.fn(), currentTarget: form } as unknown as FormEvent<HTMLFormElement> & { preventDefault: ReturnType<typeof vi.fn> };
  return e;
}

describe("useTokenWait: a press before the person-check token exists waits for it", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("wait() answers at once when the token is already there", async () => {
    const { result } = renderHook(() => useTokenWait(true));
    act(() => result.current.onToken("tok-1"));
    await expect(result.current.wait()).resolves.toBe("tok-1");
  });

  it("wait() takes the token that arrives a moment later", async () => {
    const { result } = renderHook(() => useTokenWait(true));
    const got = result.current.wait();
    act(() => result.current.onToken("tok-late"));
    await expect(got).resolves.toBe("tok-late");
  });

  it("wait() gives up after the limit with no token (the server then answers with its calm sentence)", async () => {
    const { result } = renderHook(() => useTokenWait(true));
    const got = result.current.wait();
    await act(async () => {
      vi.advanceTimersByTime(TOKEN_WAIT_MS);
    });
    await expect(got).resolves.toBeNull();
  });

  it("wait() stops waiting when the box reports a failure", async () => {
    const { result } = renderHook(() => useTokenWait(true));
    const got = result.current.wait();
    act(() => result.current.onToken(null));
    await expect(got).resolves.toBeNull();
  });

  it("with no box on the form nothing waits", async () => {
    const { result } = renderHook(() => useTokenWait(false));
    await expect(result.current.wait()).resolves.toBeNull();
    const e = press({ requestSubmit: vi.fn() });
    result.current.onSubmit(e);
    expect(e.preventDefault).not.toHaveBeenCalled();
  });

  it("a form posted with action: an early press is held, then sent once when the token comes", async () => {
    const { result } = renderHook(() => useTokenWait(true));
    const form = { requestSubmit: vi.fn() };
    const first = press(form);
    act(() => result.current.onSubmit(first));
    expect(first.preventDefault).toHaveBeenCalled();
    expect(result.current.holding).toBe(true);
    const second = press(form); // pressed again while waiting: still one send
    act(() => result.current.onSubmit(second));
    expect(second.preventDefault).toHaveBeenCalled();
    await act(async () => {
      result.current.onToken("tok-2");
    });
    expect(form.requestSubmit).toHaveBeenCalledTimes(1);
    expect(result.current.holding).toBe(false);
    const resent = press(form); // the submit the hook sent itself goes through
    result.current.onSubmit(resent);
    expect(resent.preventDefault).not.toHaveBeenCalled();
  });

  it("a press with the token already there is not held", () => {
    const { result } = renderHook(() => useTokenWait(true));
    act(() => result.current.onToken("tok-3"));
    const e = press({ requestSubmit: vi.fn() });
    result.current.onSubmit(e);
    expect(e.preventDefault).not.toHaveBeenCalled();
  });
});
