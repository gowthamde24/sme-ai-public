import { PUBLIC_APP_ORIGIN } from "./login-url";

/**
 * Where "Back to the home page" leads. On the app's own public host (app.stack19.com) it is the website, stack19.com: "/" there is an older copy of the home page (site check, 11 Dec 2026). Everywhere else, the same address's "/".
 */
export function homeHref(host: string | null | undefined): string {
  return host && host.toLowerCase().replace(/:\d+$/, "") === new URL(PUBLIC_APP_ORIGIN).host ? "https://stack19.com/" : "/";
}
