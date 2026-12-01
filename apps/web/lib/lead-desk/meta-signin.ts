import type { MetaSignin } from "@/lib/api/meta-finish";

/** The three values Facebook sends back, passed on exactly as received (bounded, and without control characters). `state` is required. */
const MAX = 2000;
const clean = (v: unknown): string | null => (typeof v === "string" && v.length > 0 && v.length <= MAX && !/[\u0000-\u001f\u007f]/.test(v) ? v : null);

export function signinOf(read: (name: "state" | "code" | "error") => unknown): MetaSignin | null {
  const state = clean(read("state"));
  return state === null ? null : { state, code: clean(read("code")), error: clean(read("error")) };
}
