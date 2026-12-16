import { describe, expect, it } from "vitest";

import { NAV } from "./nav";
import { activeNav } from "./nav-active";

describe("which menu item is lit (13 Dec 2026: the owner could not see which page was open)", () => {
  it("every menu address lights its own item; nested pages keep their area; Support numbers is not Support", () => {
    for (const item of NAV) if ("href" in item) expect(activeNav(item.href), item.href).toBe(item.key);
    expect(activeNav("/staff/businesses/00000000-0000-4000-8000-000000000001?access=x")).toBe("businesses");
    expect(activeNav("/staff/support/abc")).toBe("support");
    expect(activeNav("/staff/support-numbers?period=7d")).toBe("support-numbers");
    expect(activeNav("/staff/outbound?done=paused")).toBe("outbound");
    expect(activeNav("/staff/invoices/whatever")).toBe("money");
    expect(activeNav("/staff/signups-old")).toBe("overview");
    expect(activeNav("/staff")).toBe("overview");
  });
});
