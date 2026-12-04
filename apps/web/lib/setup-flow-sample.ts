import type { FlowResults, SetupFlow } from "@/lib/api/setup-flow";

/** SETUP_FLOW_SCREENS=mock (review pictures and tests only): a made-up flow in the contract's shapes. Nothing is sent to the API and nothing can be changed. */
const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;
export const SAMPLE_FLOW: SetupFlow = {
  id: id(1),
  state: "reviewing",
  sentence: "Call the customers who asked about silk sarees last month and invite them to the festival sale",
  channel: "either",
  needs: null,
  people: {
    count: 12,
    ready: 9,
    notReady: { no_agreement: 2, do_not_call: 1 },
    preview: [
      { personId: id(11), name: "Sample Person A", phoneHint: "••••3210", ready: true, blocked: null },
      { personId: id(12), name: "Sample Person B", phoneHint: "••••4411", ready: true, blocked: null },
      { personId: id(13), name: "Sample Person C", phoneHint: "••••9087", ready: false, blocked: "no_agreement" },
      { personId: id(14), name: "Sample Person D", phoneHint: "••••1122", ready: false, blocked: "do_not_call" },
    ],
  },
  questions: ["Would you like to come to our festival sale on Saturday?", "Which time suits you, morning or evening?"],
  photos: [{ photoId: id(21), itemName: "Sample maroon saree", thumbUrl: null }],
  createdAt: "2026-12-01T05:10:00Z",
  approvedAt: null,
  run: null,
};
export const SAMPLE_RESULTS: FlowResults = {
  totals: { people: 12, ready: 9, called: 7, answered: 5, yes: 3, no: 1, maybe: 1, noAnswer: 2, messaged: 2, notReady: 3 },
  people: [
    { personId: id(11), name: "Sample Person A", phoneHint: "••••3210", state: "called", reply: "yes", note: "Will come on Saturday morning.", blocked: null },
    { personId: id(12), name: "Sample Person B", phoneHint: "••••4411", state: "no_answer", reply: null, note: null, blocked: null },
    { personId: id(14), name: "Sample Person D", phoneHint: "••••1122", state: "skipped", reply: null, note: null, blocked: "do_not_call" },
  ],
};
