/**
 * The greyed examples in empty boxes (owner, 22 Dec 2026: "every empty box shows an example for my kind of business"): the CLIENT-SAFE half. No example text lives here, so a client component that imports this file
 * pulls nothing of `examples.json` into the browser; the server page resolves the ONE string a box needs (lib/examples/examples.ts) and passes it down as a prop.
 * An example is only ever an HTML placeholder (or the small line under a long box): never a value, never a default, never saved, never read by the assistant.
 */

/** Every field the examples file may carry (the planner's names). The setup wizard and later screens use the ones no normal page places yet. */
export const EXAMPLE_FIELDS = [
  "shop_name",
  "town",
  "address",
  "map_link",
  "hours",
  "item_name",
  "price_from",
  "price_to",
  "notes_what_we_sell",
  "never_promise",
  "who_calls_back",
  "faq_question",
  "faq_answer",
  "ask_customer",
  "greeting",
  "try_question_1",
  "try_question_2",
  "try_question_3",
] as const;
export type ExampleField = (typeof EXAMPLE_FIELDS)[number];

/** The fields that have a box on the normal pages today (Settings > Business, What you sell, My assistant). */
export const PLACED_FIELDS = ["shop_name", "town", "address", "item_name", "price_from", "price_to", "notes_what_we_sell", "never_promise", "faq_question", "faq_answer", "ask_customer", "greeting"] as const satisfies readonly ExampleField[];

/** The resolved examples a component gets: field -> the full text with its "Example:" word. A field that is absent has no example (no placeholder). */
export type Examples = Partial<Record<ExampleField, string>>;

/** The placeholder colour of an example: the muted token (#5f6672 on white, about 5.9:1; #9a9aa2 on the dark surface), at full opacity (Firefox fades placeholders by default). No new colour. */
export const EXAMPLE_PH = "placeholder:text-muted placeholder:opacity-100";
