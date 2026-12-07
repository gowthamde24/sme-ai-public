/**
 * The closed words of the CRM contract that the SCREENS need as values. A module of its own on purpose: a client component that imports one value from lib/api/crm-push pulls that whole API module (its parser helpers and lists) into the page's first load.
 */
export const ERROR_WORDS = ["auth", "rejected", "not_found", "rate_limited", "server", "bad_answer", "timeout", "refused", "tls", "redirect", "blocked", "dns", "too_large", "no_secret", "config"] as const;
export type ErrorWord = (typeof ERROR_WORDS)[number];
export const PULL_EVERY = [1, 5, 15, 60] as const;
export type PullEvery = (typeof PULL_EVERY)[number];
