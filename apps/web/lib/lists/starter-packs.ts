import packs from "./starter-packs.json";

/**
 * The business types (pack codes) the database has ready-made starter lists for (migrations 997869 and 997902: sell_list_starters), kept as DATA in starter-packs.json (no business type is named in code). The What you sell
 * page offers "Add my starter lists" to exactly these; a test compares the file with the migrations, so a new set of starters in the database shows up as a failing test, not as a button that does nothing.
 */
export const STARTER_PACKS: readonly string[] = packs;
export const hasStarterLists = (packId: string | null | undefined): boolean => typeof packId === "string" && STARTER_PACKS.includes(packId);
