import { describe, expect, it } from "vitest";

import { nameProblem, nameToEdit, tidyName } from "./edit-name";
import { mayEditName } from "./may-edit";

describe("a name typed by the shop", () => {
  it.each(["Sunitha Reddy", "సునీత రెడ్డి", "सुनीता", "ಸುನೀತಾ", "K. S. D'Souza", "Ravi 2", "లక్ష్మ\u200cణ్"])("%s is fine as it is, in any script", (name) => {
    expect(tidyName(name)).toBe(name);
    expect(nameProblem(name)).toBeNull();
  });
  it("spaces and line breaks become one space, invisible marks go", () => expect(tidyName("  Sunitha \n\t Reddy\u202e\ufeff ")).toBe("Sunitha Reddy"));
  it.each([["", "empty"], ["9".repeat(5), "letters"], ["...", "letters"], ["a".repeat(81), "long"]])("%s is refused: %s", (name, why) => expect(nameProblem(name)).toBe(why));
  it("80 letters are allowed", () => expect(nameProblem("a".repeat(80))).toBeNull());
  it.each(["Caller ending 998", "Customer ending 998", "WhatsApp 4407", "New enquiry", "Enquiry 8a297f", ""])("words we made up (%s) are not put in the box", (shown) => expect(nameToEdit(shown)).toBe(""));
  it("a real name is", () => expect(nameToEdit("Suneeta")).toBe("Suneeta"));
  it("Owner, Admin and Sales; nobody else", () => expect(["owner", "admin", "sales", "viewer", null].map(mayEditName)).toEqual([true, true, true, false, false]));
});
