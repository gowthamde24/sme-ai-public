/**
 * The developer API's address as a customer's own program must call it: the API this web app itself talks to (`NEXT_PUBLIC_API_BASE_URL`), then the developer API's prefix `/api/v1`. A sample must never name a host we do not hold: people copy it
 * with their key in it. When the setting is missing or is not a public https address (a developer's computer, a test), the samples show `api.example`, a name reserved by RFC 2606 that nobody can register.
 */
export const NO_ADDRESS = "https://api.example";

const PRIVATE = /^(localhost$|127\.|0\.|10\.|192\.168\.|169\.254\.|172\.(1[6-9]|2[0-9]|3[01])\.|\[)|\.(local|localhost|internal|test|invalid)$/i;

function publicRoot(value: string): string | null {
  try {
    const url = new URL(value);
    if (url.protocol !== "https:" || url.username || url.password || url.search || url.hash || PRIVATE.test(url.hostname)) return null;
    return `${url.origin}${url.pathname}`.replace(/\/+$/, "");
  } catch {
    return null;
  }
}

export function developerApiBase(value: string | undefined = process.env.NEXT_PUBLIC_API_BASE_URL): string {
  return `${publicRoot(value ?? "") ?? NO_ADDRESS}/api/v1`;
}
