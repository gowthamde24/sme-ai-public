import { redirect } from "next/navigation";
import type { ReactElement } from "react";

import { acceptDoorAction } from "@/app/app/tenants/[tenantId]/door-actions";
import { wordsFor } from "@/i18n/app-words";
import type { Lang } from "@/i18n/lang";
import { ApiAuthError } from "@/lib/api/client";
import { fetchDoor } from "@/lib/api/real-data-door";
import { doorAnswer, type DoorState } from "@/lib/door/door";

import { RealDataDoor } from "./RealDataDoor";

/**
 * The real-data door's box for a page (Leads, Add leads, Add one person), awaited by the page (`{await doorBox(...)}`): reads the door (a failure shows nothing, never a claim either way; the database enforces the door
 * regardless) and the page's `?door=` answer. `back` is the page's path after /app/tenants/{t} (a closed list in the action).
 */
export async function doorBox({ token, tenantId, role, lang, back, answer }: { token: string; tenantId: string; role: string; lang: Lang; back: "" | "/import" | "/add-lead" | "/review" | "/visit-list" | "/customers/new"; answer: unknown }): Promise<ReactElement> {
  let door: DoorState | null = null;
  try {
    door = await fetchDoor(token, tenantId);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
  }
  return <RealDataDoor door={door} role={role} words={wordsFor(lang, ["door."])} action={acceptDoorAction.bind(null, tenantId, back)} answer={doorAnswer(Array.isArray(answer) ? answer[0] : answer)} />;
}
