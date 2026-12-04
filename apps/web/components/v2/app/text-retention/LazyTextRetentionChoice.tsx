"use client";

import dynamic from "next/dynamic";

/** "How long call text is kept" as a chunk of its own (only the Owner's and Admin's page for it draws it). */
export const TextRetentionChoice = dynamic(() => import("./TextRetentionChoice").then((m) => m.TextRetentionChoice));
