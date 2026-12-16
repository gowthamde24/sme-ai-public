import * as React from "react";

/** Turns the assistant on for the workspace: the server action of the tenant, bound. `null` = this person may not (the line says whom to ask). Its own tiny file, so the layout does not carry the line's code. */
export type TurnOn = () => Promise<{ ok: true; live: boolean } | { ok: false }>;
export const AskTurnOnContext = React.createContext<TurnOn | null>(null);
/** Why the assistant is off (C1's `why_off`, 14 Dec 2026): the line then says the truth and offers "Turn on" only when turning it on can work. */
export type AskWhyOff = "platform_off" | "not_open_for_workspace" | "workspace_off" | "helper_off" | null;
export const AskWhyOffContext = React.createContext<AskWhyOff>(null);
