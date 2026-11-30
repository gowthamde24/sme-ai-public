import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, it } from "vitest";

describe("the first-day help link goes to WhatsApp support", () => {
  it.each(["DayOne.tsx", "DayOneOpen.tsx"])("%s draws it as a plain link: a Link would fetch the redirect to wa.me ahead of the tap, which the security policy refuses", (file) => {
    const source = readFileSync(path.join(process.cwd(), "components/v2/app/today/v6/day-one", file), "utf8");
    expect(source).toContain('<a href={helpHref} data-part="d1-help"');
    expect(source).not.toMatch(/<Link href=\{helpHref\}/);
  });
});
