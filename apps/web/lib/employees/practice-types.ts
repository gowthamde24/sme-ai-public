export type PracticeEmployee = { id: string; name: string; isDefault: boolean };

/** Who answers when nobody has chosen: the main assistant. */
/** The id to SEND: nothing for the main assistant (leaving it out means exactly that, and an API from before the field still accepts the call). */
export const sentEmployee = (list: readonly PracticeEmployee[], chosen: string | null): string | null => (list.find((e) => e.id === chosen)?.isDefault === false ? chosen : null);

export const firstEmployee = (list: readonly PracticeEmployee[]): string | null => (list.find((e) => e.isDefault) ?? list[0])?.id ?? null;
