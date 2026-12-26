import { fmtMinutes } from "./clock";

/* Its own module: a page near its size limit that only needs `fmtMinutes` does not load these. */
/** "19:00" as the API writes an hour, said the way the shop says it: "7 pm" ("24:00" is midnight: "12 am"). Anything else is given back as it is. */
export const clockWord = (hhmm: string): string => (/^\d{1,2}:\d{2}$/.test(hhmm) ? fmtMinutes(Number(hhmm.split(":")[0]) * 60 + Number(hhmm.split(":")[1])) : hhmm);
/** A moment's time of day in India: "7:05 pm" (India is 5 h 30 min ahead of UTC all year). */
export const timeInIndia = (at: string | number): string => fmtMinutes(Math.floor((typeof at === "number" ? at : Date.parse(at)) / 60_000) + 330);
