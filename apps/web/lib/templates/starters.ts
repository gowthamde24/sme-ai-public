import { bodyProblem } from "./new-template";
import type { NewTemplateCategory } from "./new-template";

/**
 * Four ready-made messages any business can use (9 Dec 2026, owner's audit: "there are no ready-made ones"; made neutral and given Hindi and Kannada 10 Dec): a festival offer, something new, a visit reminder and a payment
 * reminder, each written in Telugu, English, Hindi and Kannada. Telugu and English are saved as DRAFTS with the same action as "New template"; nothing goes to WhatsApp until the owner sends them for approval. `{{1}}` is the customer's name.
 * The wording names no kind of business (no "shop", no "stock"): a pack's own words may replace these later. The messages are data, not screen words: the screen's words (the names, the buttons) are in the four languages in the dictionary.
 */
export const STARTER_LANGUAGES = ["te", "en", "hi", "kn"] as const;
/** The languages "Add" saves as drafts: English and Telugu only (the owner's rule for marketing messages, 10 Dec 2026). The Hindi and Kannada text stays in the starter, for later. */
export const SAVED_LANGUAGES = ["te", "en"] as const;
export type Starter = { id: string; category: NewTemplateCategory; en: string; te: string; hi: string; kn: string };
export const STARTERS: readonly Starter[] = [
  {
    id: "festival_offer",
    category: "marketing",
    en: "Hello {{1}}, we wish you a happy festival! We have special offers this week. Visit us, or reply to this message to know more.",
    te: "నమస్కారం {{1}} గారు, మీకు పండుగ శుభాకాంక్షలు! ఈ వారం మా దగ్గర ప్రత్యేక ఆఫర్లు ఉన్నాయి. మా దగ్గరకు రండి, లేదా వివరాల కోసం ఈ మెసేజ్‌కి రిప్లై ఇవ్వండి.",
    hi: "नमस्ते {{1}} जी, आपको त्योहार की शुभकामनाएँ! इस हफ़्ते हमारे यहाँ ख़ास ऑफ़र हैं। हमारे पास आइए, या ज़्यादा जानने के लिए इस मैसेज का रिप्लाई कीजिए।",
    kn: "ನಮಸ್ಕಾರ {{1}} ಅವರೇ, ನಿಮಗೆ ಹಬ್ಬದ ಶುಭಾಶಯಗಳು! ಈ ವಾರ ನಮ್ಮ ಬಳಿ ವಿಶೇಷ ಆಫರ್‌ಗಳಿವೆ. ನಮ್ಮ ಬಳಿ ಬನ್ನಿ, ಅಥವಾ ವಿವರಗಳಿಗಾಗಿ ಈ ಮೆಸೇಜ್‌ಗೆ ರಿಪ್ಲೈ ಮಾಡಿ.",
  },
  {
    id: "new_stock",
    category: "marketing",
    en: "Hello {{1}}, we have something new for you. Reply to this message and we will send you the details.",
    te: "నమస్కారం {{1}} గారు, మా దగ్గర మీ కోసం కొత్తవి వచ్చాయి. ఈ మెసేజ్‌కి రిప్లై ఇవ్వండి, వివరాలు పంపుతాం.",
    hi: "नमस्ते {{1}} जी, हमारे यहाँ आपके लिए कुछ नया आया है। इस मैसेज का रिप्लाई कीजिए, हम आपको पूरी जानकारी भेज देंगे।",
    kn: "ನಮಸ್ಕಾರ {{1}} ಅವರೇ, ನಿಮಗಾಗಿ ನಮ್ಮ ಬಳಿ ಹೊಸದು ಬಂದಿದೆ. ಈ ಮೆಸೇಜ್‌ಗೆ ರಿಪ್ಲೈ ಮಾಡಿ, ವಿವರಗಳನ್ನು ಕಳುಹಿಸುತ್ತೇವೆ.",
  },
  {
    id: "visit_reminder",
    category: "utility",
    en: "Hello {{1}}, this is a reminder about your visit to us. Reply to this message if you want to change the time.",
    te: "నమస్కారం {{1}} గారు, మా దగ్గరకు మీరు రావడం గురించి ఒక రిమైండర్. టైమ్ మార్చాలంటే ఈ మెసేజ్‌కి రిప్లై ఇవ్వండి.",
    hi: "नमस्ते {{1}} जी, यह हमारे पास आपकी विज़िट का एक रिमाइंडर है। समय बदलना हो तो इस मैसेज का रिप्लाई कीजिए।",
    kn: "ನಮಸ್ಕಾರ {{1}} ಅವರೇ, ನಮ್ಮ ಬಳಿ ನಿಮ್ಮ ಭೇಟಿಯ ಬಗ್ಗೆ ಒಂದು ರಿಮೈಂಡರ್. ಸಮಯ ಬದಲಿಸಬೇಕಾದರೆ ಈ ಮೆಸೇಜ್‌ಗೆ ರಿಪ್ಲೈ ಮಾಡಿ.",
  },
  {
    id: "payment_reminder",
    category: "utility",
    en: "Hello {{1}}, a small reminder that a payment is pending with us. Reply to this message if you have already paid, or if you need help.",
    te: "నమస్కారం {{1}} గారు, మా దగ్గర ఒక చెల్లింపు పెండింగ్‌లో ఉందని చిన్న రిమైండర్. ఇప్పటికే చెల్లించి ఉంటే, లేదా సహాయం కావాలంటే ఈ మెసేజ్‌కి రిప్లై ఇవ్వండి.",
    hi: "नमस्ते {{1}} जी, एक छोटा रिमाइंडर कि हमारे यहाँ एक पेमेंट बाकी है। अगर आप पहले ही दे चुके हैं, या मदद चाहिए, तो इस मैसेज का रिप्लाई कीजिए।",
    kn: "ನಮಸ್ಕಾರ {{1}} ಅವರೇ, ನಮ್ಮ ಬಳಿ ಒಂದು ಪಾವತಿ ಬಾಕಿ ಇದೆ ಎಂಬ ಸಣ್ಣ ರಿಮೈಂಡರ್. ಈಗಾಗಲೇ ಪಾವತಿಸಿದ್ದರೆ, ಅಥವಾ ಸಹಾಯ ಬೇಕಾದರೆ ಈ ಮೆಸೇಜ್‌ಗೆ ರಿಪ್ಲೈ ಮಾಡಿ.",
  },
];
export const starterName = (id: string): string => `starter_${id}`;
/** A starter is "added" once a template of its name exists in any of the languages. */
export const isAdded = (s: Starter, taken: readonly { name: string }[]): boolean => taken.some((t) => t.name === starterName(s.id) || t.name.startsWith(`${starterName(s.id)}_v`));
/** Every message passes the form's own checks (kept true by a test). */
export const startersAreValid = (): boolean => STARTERS.every((s) => STARTER_LANGUAGES.every((l) => bodyProblem(s[l]) === null));
