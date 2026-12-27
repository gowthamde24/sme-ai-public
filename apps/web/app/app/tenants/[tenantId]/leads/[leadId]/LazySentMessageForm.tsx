"use client";

import dynamic from "next/dynamic";

/** The form inside the closed fold "I sent a message by hand", as a chunk of its own: drawn on the server as before, but not part of what the lead's page loads first (the route-JS budget). */
export const SentMessageForm = dynamic(() => import("./sent-message-form").then((m) => m.SentMessageForm));
