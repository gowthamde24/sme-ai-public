"use client";

import dynamic from "next/dynamic";

/** The inbox actions as a chunk of their own (13 Dec 2026): the request's words and history draw at once, the forms a moment later, and the page stays under its JavaScript ceiling. */
export const LazyInboxActions = dynamic(() => import("./InboxActions").then((m) => m.InboxActions), { ssr: false });
