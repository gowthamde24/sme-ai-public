import { describe, expect, it } from "vitest";

import { talkMode } from "./talk-mode";

const BASE = "https://api.stack19.com";
const KEY = "1x00000000000000000000AA";

describe("talkMode", () => {
  it("is off unless the switch is `1` or `mock`, with everything else in place", () => {
    for (const value of [undefined, "", "off", "0", "true", "on", "yes"]) {
      for (const mode of ["app", "website"] as const) expect(talkMode(value ?? "", mode, BASE, KEY), `${value}/${mode}`).toBe("off");
    }
  });
  it("`mock` keeps nothing, so it needs neither an address nor a check box", () => {
    expect(talkMode("mock", "app", null, null)).toBe("mock");
    expect(talkMode("mock", "website", null, null)).toBe("mock");
  });
  it("`1` needs the check box's site key everywhere, and in website mode the production API's address too", () => {
    expect(talkMode("1", "app", null, KEY)).toBe("on");
    expect(talkMode("1", "app", null, null)).toBe("off");
    expect(talkMode("1", "website", BASE, KEY)).toBe("on");
    expect(talkMode("1", "website", null, KEY)).toBe("off");
    expect(talkMode("1", "website", BASE, null)).toBe("off");
  });
});
