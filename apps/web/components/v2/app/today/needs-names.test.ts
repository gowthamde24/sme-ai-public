import { describe, expect, it } from "vitest";

import { customerName, titled } from "./NeedsYou";

const words = { "today.customer.unknown": "a customer", "today.customer.new": "New enquiry", "today.customer.caller": "a caller" };

describe("what a Needs-you card calls the customer (owner: never a placeholder)", () => {
  it("a name stays as it is", () => expect(customerName("Hegde Silks and Sarees", words)).toBe("Hegde Silks and Sarees"));
  it("an internal placeholder or an id reads 'New enquiry'", () => {
    for (const p of ["Enquiry 92e730", "WhatsApp customer 84407a", "3f2a9b1c-1111-4222-8333-444455556666"]) expect(customerName(p, words)).toBe("New enquiry");
  });
  it("nothing at all reads 'a customer'", () => {
    expect(customerName("", words)).toBe("a customer");
    expect(customerName(null, words)).toBe("a customer");
  });
  it("the database's 'A caller' is said in the reader's words, small inside a title and with a capital at its start; a real name is never changed", () => {
    expect(customerName("A caller", words)).toBe("a caller");
    expect(customerName("A caller", { ...words, "today.customer.caller": "ఒక కాలర్" })).toBe("ఒక కాలర్");
    expect(titled("Follow up with a caller")).toBe("Follow up with a caller");
    expect(titled("a caller asked to talk to a person")).toBe("A caller asked to talk to a person");
    expect(titled("a customer asked for a call")).toBe("A customer asked for a call");
    expect(titled("iPhone World asked for a call")).toBe("iPhone World asked for a call");
  });
});
