"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiAuthError, ApiRequestError } from "@/lib/api/client";
import { isCanonicalUuid } from "@/lib/api/crm";
import { acceptDoor } from "@/lib/api/real-data-door";
import { requireUser } from "@/lib/auth/session";
import { DOOR_VERSION, answerOfRefusal, type DoorAnswer } from "@/lib/door/door";

const BACK = new Set(["", "/import", "/add-lead", "/review", "/visit-list", "/customers/new"]);

/**
 * "Add my real customers" (the real-data door, owner 14 Dec 2026): the Owner's four ticks with the version of the words this build shows. Plain form, no script: the business comes from the address (bound), the page it
 * came from from a closed list; then that page says what happened (`?door=`).
 */
export async function acceptDoorAction(tenantId: string, back: string, formData: FormData): Promise<void> {
  if (!isCanonicalUuid(tenantId)) redirect("/app");
  const page = `/app/tenants/${tenantId}${BACK.has(back) ? back : ""}`;
  const go = (answer: DoorAnswer) => redirect(`${page}?door=${answer}#door`);
  const ticks = [1, 2, 3, 4].map((n) => formData.get(`s${n}`) === "yes");
  if (!ticks.every(Boolean)) go("need_all");
  const user = await requireUser();
  try {
    await acceptDoor(user.accessToken, tenantId, DOOR_VERSION, ticks);
  } catch (error) {
    if (error instanceof ApiAuthError) redirect("/login");
    go(error instanceof ApiRequestError ? answerOfRefusal(error.status, error.code) : "failed");
  }
  revalidatePath(`/app/tenants/${tenantId}`, "layout");
  go("done");
}
