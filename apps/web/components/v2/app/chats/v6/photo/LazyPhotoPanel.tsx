"use client";

import dynamic from "next/dynamic";

/** "Send a photo" as a chunk of its own: loaded only when the person opens it, so the Chats route does not carry it (planner, 23 Dec: no budget raise). */
export const PhotoPanel = dynamic(() => import("./PhotoPanel").then((m) => m.PhotoPanel));
