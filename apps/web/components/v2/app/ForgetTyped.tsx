"use client";

import * as React from "react";

import { forgetTyped } from "@/lib/chats/typed-store";

/**
 * Drawn once by app/app/layout.tsx. Every sign-out and every lost session leaves /app for the sign-in page, which takes this away: what was typed in the chats is forgotten then, and also when the signed-in person changes under an open page
 * (signed out and in again in another tab). Going from page to page inside /app keeps it.
 */
export function ForgetTyped({ userId }: { userId: string }) {
  React.useEffect(() => forgetTyped, [userId]);
  return null;
}
