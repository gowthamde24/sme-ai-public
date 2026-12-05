import { ApiContractError, apiRequest } from "./client";
import { isCanonicalUuid } from "./crm";
import { rec } from "./shape";

/**
 * "Connect with Zoho" and "Connect with Salesforce" (C1's docs/contracts/crm-push.md, built against a fake provider): ONE button on the card. `POST connectors/crm/{type}/connect/start` (Owner or Admin, the API asks for the
 * second factor itself) answers the provider's sign-in address, the page sends the browser there, the provider sends it back to the Connectors page `?crm=<type>&result=<word>&ticket=<id>` and the ticket is saved with the existing
 * `PUT connectors/crm/{type}` (`{credentials: {ticket}}`, lib/api/crm-push.ts). SERVER ONLY. An address the browser is sent to is only followed when it is that provider's own https address: anything else is a contract error, never a link.
 */
export const OAUTH_CRMS = ["zoho_crm", "salesforce", "hubspot", "pipedrive"] as const;
export type OauthCrm = (typeof OAUTH_CRMS)[number];
/** The one choice each tool may carry to the start (the API's `oauth.variants`): HubSpot "eu" (a European HubSpot), Salesforce "sandbox" (a test org) or "my_domain" (the org's own address, sent with `host`). Anything else is never sent. */
export const OAUTH_VARIANTS: Record<OauthCrm, readonly string[]> = { zoho_crm: [], salesforce: ["sandbox", "my_domain"], hubspot: ["eu"], pipedrive: [] };
export const crmOf = (v: unknown): OauthCrm | null => ((OAUTH_CRMS as readonly unknown[]).includes(v) ? (v as OauthCrm) : null);

/** The hosts of each provider's own sign-in page (Zoho has one per data centre; Salesforce a real and a test login). */
const ZOHO_HOST = /^accounts\.zoho\.(com|eu|in|com\.au|jp|ca|sa|uk|cn|com\.cn)$/;
const SALESFORCE_HOSTS = ["login.salesforce.com", "test.salesforce.com"];
/** The org's own address for the "my address is different" choice: <name>.my.salesforce.com, also <name>.develop.my.salesforce.com and <name>.sandbox.my.salesforce.com. */
const SALESFORCE_MY_DOMAIN = /^[a-z0-9][a-z0-9-]*(\.(develop|sandbox))?\.my\.salesforce\.com$/;
/** HubSpot signs in on app.hubspot.com, or on its regional host (app-eu1.hubspot.com for Europe); Pipedrive on oauth.pipedrive.com. */
const HUBSPOT_HOST = /^app(-[a-z0-9]{2,8})?\.hubspot\.com$/;
const PIPEDRIVE_HOST = "oauth.pipedrive.com";
/**
 * Only the provider's own sign-in page is ever followed: https, no user name or port in front of the host, the host exactly one of the provider's, the path exactly its sign-in path. What comes after the `?` is the provider's own
 * business (it carries our state, the scopes and the way back): it is not looked at, because where the browser goes is decided by the host and the path, and a strict list of letters in the query turned a good answer away (5 Dec 2026).
 */
export function crmAuthorizeUrl(connector: OauthCrm, v: unknown): string | null {
  if (typeof v !== "string" || v.length > 4000 || /\s/.test(v)) return null;
  let u: URL;
  try {
    u = new URL(v);
  } catch {
    return null;
  }
  if (u.protocol !== "https:" || u.username !== "" || u.password !== "" || u.port !== "") return null;
  const ok =
    connector === "zoho_crm"
      ? ZOHO_HOST.test(u.hostname) && u.pathname === "/oauth/v2/auth"
      : connector === "salesforce"
        ? (SALESFORCE_HOSTS.includes(u.hostname) || SALESFORCE_MY_DOMAIN.test(u.hostname)) && u.pathname === "/services/oauth2/authorize"
        : connector === "hubspot"
          ? HUBSPOT_HOST.test(u.hostname) && u.pathname === "/oauth/authorize"
          : u.hostname === PIPEDRIVE_HOST && u.pathname === "/oauth/authorize";
  return ok ? v : null;
}

const TICKET = /^[A-Za-z0-9._~-]{6,128}$/;
/** The one-time key in the return address: only its shape is checked here; the API checks that it is ours, for this person, and not used before. */
export const isTicket = (v: unknown): v is string => typeof v === "string" && TICKET.test(v);

export type OauthStart = { url: string; expiresAt: string };
/**
 * `variant` is the one choice a tool may carry (OAUTH_VARIANTS: HubSpot "eu", Salesforce "sandbox" or "my_domain"); empty, absent or one the tool does not have is the plain sign-in and sends no body. "my_domain" (Salesforce, the org's own
 * address) is sent WITH `host` (what the shop pasted, as it is: the API reads the org's address out of it and refuses anything that is not a *.my.salesforce.com address); a host is never sent with any other choice or tool.
 */
export async function startCrmConnect(token: string, tenantId: string, connector: OauthCrm, variant?: string, host?: string): Promise<OauthStart> {
  if (!isCanonicalUuid(tenantId)) throw new ApiContractError("tenant id");
  const choice = variant !== undefined && OAUTH_VARIANTS[connector].includes(variant) ? variant : undefined;
  const body = choice === "my_domain" && connector === "salesforce" && typeof host === "string" && host.trim() !== "" ? JSON.stringify({ variant: "my_domain", host: host.trim().slice(0, 300) }) : choice !== undefined && choice !== "my_domain" ? JSON.stringify({ variant: choice }) : undefined;
  const x = rec(await apiRequest(`/v1/tenants/${tenantId}/connectors/crm/${connector}/connect/start`, token, { method: "POST", ...(body ? { body } : {}) }), "connect start");
  const url = crmAuthorizeUrl(connector, x.authorize_url);
  if (!url) throw new ApiContractError(typeof x.authorize_url === "string" ? "authorize_url_not_the_providers" : "authorize_url_missing");
  // `expires_at` is only for information: its format is not worth refusing a good answer for
  return { url, expiresAt: typeof x.expires_at === "string" ? x.expires_at.slice(0, 40) : "" };
}
