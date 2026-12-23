import { describe, expect, it } from "vitest";

import { dropEmptyItem } from "./empty-item";

describe("a sample message whose {item} was empty", () => {
  it("drops the 'about <item>' part in English and Telugu (app audit 22 Dec, item 3)", () => {
    expect(dropEmptyItem("Hi Ravi! You asked about  at Lakshmi Silks a few days ago. Are you still looking?")).toBe("Hi Ravi! You asked at Lakshmi Silks a few days ago. Are you still looking?");
    expect(dropEmptyItem("Hi Ravi, you enquired about .")).toBe("Hi Ravi, you enquired.");
    expect(dropEmptyItem("Would you like to book a visit at Lakshmi Silks for ? Tell us a day")).toBe("Would you like to book a visit at Lakshmi Silks? Tell us a day");
    expect(dropEmptyItem("హాయ్ రవి! కొన్ని రోజుల క్రితం లక్ష్మి సిల్క్స్ లో  గురించి అడిగారు.")).toBe("హాయ్ రవి! కొన్ని రోజుల క్రితం లక్ష్మి సిల్క్స్ లో అడిగారు.");
  });
  it("leaves a sentence with an item as it is", () => {
    const s = "Hi Ravi! You asked about silk sarees at Lakshmi Silks a few days ago.";
    expect(dropEmptyItem(s)).toBe(s);
  });
});
