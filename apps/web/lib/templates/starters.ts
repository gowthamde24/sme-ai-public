import { bodyProblem } from "./new-template";
import type { NewTemplateCategory } from "./new-template";

/**
 * Four ready-made messages a shop of any kind can use (9 Dec 2026, owner's audit: "there are no ready-made ones"): a festival offer, new stock, a visit reminder and a payment reminder, each in Telugu and English. They are
 * saved as DRAFTS with the same action as "New template"; nothing goes to WhatsApp until the owner sends them for approval. `{{1}}` is the customer's name. The wording names no kind of business: a pack's own words may
 * replace these later. The messages are data, not screen words: the screen's words (the names, the buttons) are in the four languages in the dictionary.
 */
export type Starter = { id: string; category: NewTemplateCategory; en: string; te: string };
export const STARTERS: readonly Starter[] = [
  {
    id: "festival_offer",
    category: "marketing",
    en: "Hello {{1}}, we wish you a happy festival! We have special offers this week. Visit our shop, or reply to this message to know more.",
    te: "నమస్కారం {{1}} గారు, మీకు పండుగ శుభాకాంక్షలు! ఈ వారం మా దగ్గర ప్రత్యేక ఆఫర్లు ఉన్నాయి. మా షాప్‌కి రండి, లేదా వివరాల కోసం ఈ మెసేజ్‌కి రిప్లై ఇవ్వండి.",
  },
  {
    id: "new_stock",
    category: "marketing",
    en: "Hello {{1}}, new things have just arrived at our shop. Reply to this message and we will send you the details.",
    te: "నమస్కారం {{1}} గారు, మా షాప్‌కి కొత్త సరుకు ఇప్పుడే వచ్చింది. ఈ మెసేజ్‌కి రిప్లై ఇవ్వండి, వివరాలు పంపుతాం.",
  },
  {
    id: "visit_reminder",
    category: "utility",
    en: "Hello {{1}}, this is a reminder about your visit to our shop. Reply to this message if you want to change the time.",
    te: "నమస్కారం {{1}} గారు, మా షాప్‌కి మీరు రావడం గురించి ఒక గుర్తుచేత. టైమ్ మార్చాలంటే ఈ మెసేజ్‌కి రిప్లై ఇవ్వండి.",
  },
  {
    id: "payment_reminder",
    category: "utility",
    en: "Hello {{1}}, a small reminder that a payment is pending with us. Reply to this message if you have already paid, or if you need help.",
    te: "నమస్కారం {{1}} గారు, మా దగ్గర ఒక చెల్లింపు పెండింగ్‌లో ఉందని చిన్న గుర్తుచేత. ఇప్పటికే చెల్లించి ఉంటే, లేదా సహాయం కావాలంటే ఈ మెసేజ్‌కి రిప్లై ఇవ్వండి.",
  },
];
export const starterName = (id: string): string => `starter_${id}`;
/** A starter is "added" once a template of its name exists in either language. */
export const isAdded = (s: Starter, taken: readonly { name: string }[]): boolean => taken.some((t) => t.name === starterName(s.id) || t.name.startsWith(`${starterName(s.id)}_v`));
/** Every message passes the form's own checks (kept true by a test). */
export const startersAreValid = (): boolean => STARTERS.every((s) => bodyProblem(s.en) === null && bodyProblem(s.te) === null);
