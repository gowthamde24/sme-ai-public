/**
 * The tabs of the Calls page (IA step 2; C1's docs/contracts/insights.md section 1). The buckets OVERLAP: an unanswered general incoming call is incoming, missed and other, so the counts are never added up. `test` is a sandbox or simulated call; `other` has no sales or campaign
 * purpose. Plain data (no imports), so the address parser, the API reader and the tab row can all use it.
 */
export const CALL_BUCKETS = ["all", "incoming", "outgoing", "missed", "test", "other"] as const;
export type CallBucket = (typeof CALL_BUCKETS)[number];
