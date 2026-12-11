import { describe, expect, it } from "vitest";

import { homeHref } from "./home-url";

describe("back to the home page", () => {
  it("goes to the website from the app's public host, and stays on the same address everywhere else", () => {
    expect(homeHref("app.stack19.com")).toBe("https://stack19.com/");
    expect(homeHref("APP.stack19.com:443")).toBe("https://stack19.com/");
    for (const host of ["stack19.com", "www.stack19.com", "staging.stack19.com", "localhost:3000", "app.stack19.com.evil.test", null, undefined]) expect(homeHref(host), String(host)).toBe("/");
  });
});
