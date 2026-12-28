/** Who may change a person's name: the roles the API lets write to contacts and calls (Owner, Admin, Sales). Others see no button. */
export const mayEditName = (role: string | null | undefined): boolean => role === "owner" || role === "admin" || role === "sales";
