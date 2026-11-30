export type PracticeEmployee = { id: string; name: string; isDefault: boolean };

/** Who answers when nobody has chosen: the main assistant. */
export const firstEmployee = (list: readonly PracticeEmployee[]): string | null => (list.find((e) => e.isDefault) ?? list[0])?.id ?? null;
