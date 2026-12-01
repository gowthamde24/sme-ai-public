// @vitest-environment jsdom
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { SAMPLE_CONTACTS_JSON, parseContacts } from "@/lib/staff/contacts";
import { makeSource } from "@/lib/staff/source";
import { NAV } from "@/lib/staff/words";

import { ContactList } from "./Contacts";

afterEach(cleanup);

describe("staff: contact requests", () => {
  it("reads the API's rows (call_ok absent = not ticked) and refuses another shape", () => {
    const rows = parseContacts(SAMPLE_CONTACTS_JSON);
    expect(rows.map((r) => [r.reference, r.callOk])).toEqual([["TQ-SAMPLE01", true], ["TQ-SAMPLE02", false]]);
    const bare = { reference: "TQ-1", name: "A", created_at: "2026-12-01T00:00:00Z" };
    expect(parseContacts({ items: [bare] })[0]).toMatchObject({ phone: null, email: null, callOk: false });
    expect(() => parseContacts({ items: "no" })).toThrow();
  });
  it("says every read is logged; a phone number is text (nothing dials), an e-mail opens mail, and 'may call' is only the person's own tick", () => {
    render(<ContactList rows={parseContacts(SAMPLE_CONTACTS_JSON)} />);
    expect(screen.getByText(/written to the staff log/)).toBeInTheDocument();
    const [first, second] = screen.getAllByRole("listitem");
    expect(first).toHaveTextContent("Ticked: may be called about this enquiry.");
    expect(within(first).queryAllByRole("link")).toHaveLength(0);
    expect(within(second).getByRole("link")).toHaveAttribute("href", "mailto:visitor@example.test");
    expect(second).not.toHaveTextContent(/may be called/);
  });
  it("is in the console's menu, and the sample refuses finance as the API does", async () => {
    expect(NAV.find((n) => n.key === "contacts")).toMatchObject({ href: "/staff/contacts" });
    const support = await makeSource("mock", "t", "support").contacts();
    expect(support.ok).toBe(true);
    const finance = await makeSource("mock", "t", "finance").contacts();
    expect(finance.ok).toBe(false);
  });
});
