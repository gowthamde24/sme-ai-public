/** Digits of the four scripts as 0-9; every character keeps its place. */
export const asciiDigits = (s: string): string => s.replace(/[౦-౯०-९೦-೯]/g, (c) => String((c.charCodeAt(0) & 0xf) - 6));
