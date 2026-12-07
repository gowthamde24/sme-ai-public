"use client";

import dynamic from "next/dynamic";

import type { Calendar } from "@/lib/api/commerce-notify";

import type { CommerceActions } from "../connectors-commerce/actions";
import type { Words } from "../words";

const CalendarCard = dynamic(() => import("../connectors-commerce/CalendarCard").then((m) => m.CalendarCard));

/** Calendly's or Cal.com's own card inside the side panel of "Connect your tools": always open there (the card's open/close is for the old list), and a chunk of its own, loaded only when its panel is. */
export function CalendarPanelCard({ calendar, words, actions }: { calendar: Calendar; words: Words; actions: CommerceActions }) {
  return <CalendarCard calendar={calendar} words={words} actions={actions} readOnly={false} open onToggle={() => {}} />;
}
