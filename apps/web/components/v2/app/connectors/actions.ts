import type { Connection, Deliveries, Fail, TestResult } from "@/lib/api/crm-push";

type Ok<T> = ({ ok: true } & T) | Fail;
/** What the Connectors page can do (server actions bound to the tenant by the page). `readOnly` (the review sample) draws the screen with every button off. */
export type ConnectorActions = {
  connect: (type: string, input: { credentials: Record<string, string>; settings: Record<string, string>; mapping?: Record<string, string>; events?: string[] }) => Promise<Ok<{ connection: Connection }>>;
  change: (type: string, input: { mapping?: Record<string, string>; events?: string[]; active?: boolean }) => Promise<Ok<{ connection: Connection }>>;
  disconnect: (type: string) => Promise<Ok<unknown>>;
  test: (type: string) => Promise<Ok<{ result: TestResult }>>;
  log: (type: string, before: string | null) => Promise<Ok<{ log: Deliveries }>>;
  retry: (type: string) => Promise<Ok<{ requeued: number }>>;
  /** "Also bring new leads from <tool>": the lead pull switch (`backDays` 0..30 only when switching on) */
  pull: (type: string, on: boolean, backDays?: number, everyMin?: number) => Promise<Ok<{ connection: Connection }>>;
  /** "Which leads to send" to this tool (the second factor): every lead, only from chosen places (1 to 8), or only people who had agreed */
  send: (type: string, which: string, sources?: string[]) => Promise<Ok<{ connection: Connection }>>;
  /** "Read now": the next minute's tick reads this connection (no second factor) */
  readNow: (type: string) => Promise<Ok<{ connection: Connection }>>;
  /** "Connect with Zoho / Salesforce": the provider's sign-in address to send the browser to (a variant is the one choice a tool may carry: HubSpot `eu`, Salesforce `sandbox`) */
  start: (type: string, variant?: string, host?: string) => Promise<Ok<{ url: string }>>;
  /** the page came back with a one-time ticket: save the connection */
  finish: (type: string, ticket: string) => Promise<Ok<{ connection: Connection }>>;
};
export type { Ok };
