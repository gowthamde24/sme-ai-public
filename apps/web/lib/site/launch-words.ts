/**
 * The pre-launch markers in the trade pages' and the business types' own words (M3, 16 Dec 2026): "(opening soon)" and "(soon)" in the titles and the feature lines, "Being set up:" at the start of a trade page's description,
 * each in English, Telugu, Hindi and Kannada. After the LAUNCH button they are taken out (calls, inbound and outbound, and WhatsApp are live then); before it the words stay exactly as they are. Pure: no request API.
 */
const SOON = /\s?\((?:opening soon|soon|త్వరలో|जल्द|ಬೇಗ ಬರಲಿದೆ)\)/g;
const SETTING_UP = /^(?:Being set up|ఇంకా సెటప్ అవుతోంది|अभी सेटअप हो रहा है|ಇನ್ನೂ ಸೆಟಪ್ ಆಗುತ್ತಿದೆ):\s*/;

/** One text with the markers taken out (and the first letter of what follows "Being set up:" made a capital). */
export function launchedText(text: string): string {
  const rest = text.replace(SOON, "");
  const set = rest.match(SETTING_UP);
  if (!set) return rest;
  const after = rest.slice(set[0].length);
  return after.charAt(0).toUpperCase() + after.slice(1);
}

/** Does a text carry a pre-launch marker? (The tests use it to prove the after-launch words have none.) */
export const hasPrelaunchMarker = (text: string): boolean => new RegExp(SOON.source).test(text) || SETTING_UP.test(text);

/** Every string of a plain data object (a business type's landing words) with the markers taken out. */
export function launchedData<T>(data: T): T {
  return JSON.parse(JSON.stringify(data), (_k, v: unknown) => (typeof v === "string" ? launchedText(v) : v)) as T;
}
