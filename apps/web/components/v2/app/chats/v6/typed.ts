"use client";

import * as React from "react";

/**
 * What a person typed in a chat and did not send, kept while the tab is open: the chat is drawn anew when a waiting reply appears, and the person may leave to connect WhatsApp and come back; the words are still in the box.
 * In memory only, per chat: nothing is stored on the device or sent anywhere.
 */
const typed = new Map<string, string>();
export const forgetTyped = (): void => typed.clear();
export function useTyped(leadId: string): readonly [string, (v: string) => void] {
  const [text, setText] = React.useState(() => typed.get(leadId) ?? "");
  const set = React.useCallback(
    (v: string) => {
      if (v === "") typed.delete(leadId);
      else typed.set(leadId, v);
      setText(v);
    },
    [leadId],
  );
  return [text, set];
}
