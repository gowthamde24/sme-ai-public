"use client";

import dynamic from "next/dynamic";

/** The three-choice "What it may do on its own" as a chunk of its own (only the Owner's and Admin's assistant page draws it). */
export const AutonomyChoice = dynamic(() => import("./AutonomyChoice").then((m) => m.AutonomyChoice));
