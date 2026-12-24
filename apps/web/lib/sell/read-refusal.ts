import { ApiRequestError } from "@/lib/api/client";

/** The sentence for a file the reading refused (services/ai-api/app/jobs/sell_read.py), so the owner reads the real reason. `null` = not a refusal of the reading (the caller has its own words for it). */
export type ReadRefusalWord =
  | "jobs.sell.imp.err.heic"
  | "jobs.sell.imp.err.scanned"
  | "jobs.sell.imp.err.no_read"
  | "jobs.sell.imp.err.unclear"
  | "jobs.sell.imp.err.ai_limit"
  | "jobs.sell.file.size"
  | "jobs.sell.file.down";
const BY_REASON: Readonly<Record<string, ReadRefusalWord>> = {
  heic: "jobs.sell.imp.err.heic",
  scanned_school: "jobs.sell.imp.err.scanned",
  no_reader: "jobs.sell.imp.err.no_read",
  too_big: "jobs.sell.file.size",
};
export function readRefusalWord(error: unknown): ReadRefusalWord | null {
  if (!(error instanceof ApiRequestError)) return null;
  // the day's reading limit; any other 429 is a short pause ("try again in a minute")
  if (error.status === 429 && error.code === "ai_limit") return "jobs.sell.imp.err.ai_limit";
  if (error.status === 404) return error.code === "file_gone" ? "jobs.sell.file.down" : "jobs.sell.imp.err.no_read";
  // the reasons with a sentence of their own; every other one is a blurred photo, a broken or an unknown file
  if (error.status === 422 && error.reason !== undefined && Object.hasOwn(BY_REASON, error.reason)) return BY_REASON[error.reason];
  if (error.status === 422 && error.code === "file_unreadable") return "jobs.sell.imp.err.unclear";
  return null;
}
