/**
 * The words of the "Early access requests" page in the four languages of the shop app's own words (English, Telugu, Hindi, Kannada), chosen with `?lang=` (default English). The rest of the staff console stays English on purpose (see words.ts); this one page is the owner's
 * and is read in the language the owner is most at home in. Client-safe: nothing imported. The types and languages of the people are named in their own script, in every page language.
 */
import type { EarlyLang } from "./early-access";

export type EarlyWords = {
  title: string;
  /** says the page is read-only, newest first, and that every read is written to the staff log */
  logged: string;
  /** where the phone number and e-mail are (they are never on this page) */
  contactNote: string;
  empty: string;
  total: string;
  helloPending: string;
  byType: string;
  byLanguage: string;
  colName: string;
  colType: string;
  colTown: string;
  colLanguage: string;
  colDate: string;
  colHello: string;
  helloYes: string;
  helloNo: string;
  next: string;
  first: string;
  showing: string;
  langLabel: string;
  notRoleTitle: string;
  notRole: string;
  /** the waitlist form's kinds of business, by their closed word (the page never names a business type in code: an unknown word is shown as it is) */
  types: Record<string, string>;
};

export const EARLY_WORDS: Record<EarlyLang, EarlyWords> = {
  en: {
    title: "Early access requests",
    logged: "People who asked for early access on the public site, newest first. Every time this page is read, it is written to the staff log.",
    contactNote: "Contact details are in the hello inbox.",
    empty: "No requests yet",
    total: "Requests",
    helloPending: "Hello e-mail not sent yet",
    byType: "By business type",
    byLanguage: "By language",
    colName: "Name",
    colType: "Business type",
    colTown: "Town",
    colLanguage: "Language",
    colDate: "Date",
    colHello: "Hello e-mail",
    helloYes: "Sent",
    helloNo: "Not sent",
    next: "Older →",
    first: "← Newest",
    showing: "Showing {shown} of {total}",
    langLabel: "Page language",
    notRoleTitle: "Not for your role",
    notRole: "Early access requests are read by the owner and support staff.",
    types: { textiles: "Textiles", construction: "Construction", education: "Education", other: "Other" },
  },
  te: {
    title: "ముందస్తు యాక్సెస్ అభ్యర్థనలు",
    logged: "పబ్లిక్ సైట్‌లో ముందస్తు యాక్సెస్ కోసం అడిగినవారు, కొత్తవి ముందు. ఈ పేజీని చదివిన ప్రతిసారి అది స్టాఫ్ లాగ్‌లో నమోదవుతుంది.",
    contactNote: "సంప్రదింపు వివరాలు హలో ఇన్‌బాక్స్‌లో ఉన్నాయి.",
    empty: "ఇంకా అభ్యర్థనలు లేవు",
    total: "మొత్తం అభ్యర్థనలు",
    helloPending: "హలో ఇమెయిల్ ఇంకా పంపలేదు",
    byType: "వ్యాపార రకం వారీగా",
    byLanguage: "భాష వారీగా",
    colName: "పేరు",
    colType: "వ్యాపార రకం",
    colTown: "ఊరు",
    colLanguage: "భాష",
    colDate: "తేదీ",
    colHello: "హలో ఇమెయిల్",
    helloYes: "పంపాము",
    helloNo: "ఇంకా లేదు",
    next: "పాతవి →",
    first: "← కొత్తవి",
    showing: "{total}లో {shown} చూపిస్తున్నాము",
    langLabel: "పేజీ భాష",
    notRoleTitle: "మీ పాత్రకు కాదు",
    notRole: "ముందస్తు యాక్సెస్ అభ్యర్థనలను యజమాని మరియు సపోర్ట్ సిబ్బంది మాత్రమే చూడగలరు.",
    types: { textiles: "వస్త్రాలు", construction: "నిర్మాణం", education: "విద్య", other: "ఇతర" },
  },
  hi: {
    title: "शुरुआती पहुँच के अनुरोध",
    logged: "सार्वजनिक साइट पर शुरुआती पहुँच माँगने वाले लोग, नए पहले। इस पेज को जब भी पढ़ा जाता है, वह स्टाफ लॉग में दर्ज होता है।",
    contactNote: "संपर्क विवरण हेलो इनबॉक्स में हैं।",
    empty: "अभी कोई अनुरोध नहीं",
    total: "कुल अनुरोध",
    helloPending: "हेलो ईमेल अभी नहीं भेजा गया",
    byType: "व्यवसाय के प्रकार के अनुसार",
    byLanguage: "भाषा के अनुसार",
    colName: "नाम",
    colType: "व्यवसाय का प्रकार",
    colTown: "शहर",
    colLanguage: "भाषा",
    colDate: "तारीख़",
    colHello: "हेलो ईमेल",
    helloYes: "भेजा गया",
    helloNo: "नहीं भेजा",
    next: "पुराने →",
    first: "← नए",
    showing: "{total} में से {shown} दिख रहे हैं",
    langLabel: "पेज की भाषा",
    notRoleTitle: "आपकी भूमिका के लिए नहीं",
    notRole: "शुरुआती पहुँच के अनुरोध केवल मालिक और सपोर्ट स्टाफ देखते हैं।",
    types: { textiles: "कपड़ा", construction: "निर्माण", education: "शिक्षा", other: "अन्य" },
  },
  kn: {
    title: "ಮುಂಚಿನ ಪ್ರವೇಶ ವಿನಂತಿಗಳು",
    logged: "ಸಾರ್ವಜನಿಕ ಸೈಟ್‌ನಲ್ಲಿ ಮುಂಚಿನ ಪ್ರವೇಶ ಕೇಳಿದವರು, ಹೊಸದು ಮೊದಲು. ಈ ಪುಟವನ್ನು ಓದಿದಾಗಲೆಲ್ಲ ಅದು ಸಿಬ್ಬಂದಿ ಲಾಗ್‌ನಲ್ಲಿ ದಾಖಲಾಗುತ್ತದೆ.",
    contactNote: "ಸಂಪರ್ಕ ವಿವರಗಳು ಹಲೋ ಇನ್‌ಬಾಕ್ಸ್‌ನಲ್ಲಿವೆ.",
    empty: "ಇನ್ನೂ ಯಾವುದೇ ವಿನಂತಿ ಇಲ್ಲ",
    total: "ಒಟ್ಟು ವಿನಂತಿಗಳು",
    helloPending: "ಹಲೋ ಇಮೇಲ್ ಇನ್ನೂ ಕಳುಹಿಸಿಲ್ಲ",
    byType: "ವ್ಯಾಪಾರದ ಪ್ರಕಾರದ ಪ್ರಕಾರ",
    byLanguage: "ಭಾಷೆಯ ಪ್ರಕಾರ",
    colName: "ಹೆಸರು",
    colType: "ವ್ಯಾಪಾರದ ಪ್ರಕಾರ",
    colTown: "ಊರು",
    colLanguage: "ಭಾಷೆ",
    colDate: "ದಿನಾಂಕ",
    colHello: "ಹಲೋ ಇಮೇಲ್",
    helloYes: "ಕಳುಹಿಸಲಾಗಿದೆ",
    helloNo: "ಇನ್ನೂ ಇಲ್ಲ",
    next: "ಹಳೆಯವು →",
    first: "← ಹೊಸವು",
    showing: "{total} ರಲ್ಲಿ {shown} ತೋರಿಸಲಾಗುತ್ತಿದೆ",
    langLabel: "ಪುಟದ ಭಾಷೆ",
    notRoleTitle: "ನಿಮ್ಮ ಪಾತ್ರಕ್ಕೆ ಅಲ್ಲ",
    notRole: "ಮುಂಚಿನ ಪ್ರವೇಶ ವಿನಂತಿಗಳನ್ನು ಮಾಲೀಕರು ಮತ್ತು ಸಪೋರ್ಟ್ ಸಿಬ್ಬಂದಿ ಮಾತ್ರ ನೋಡಬಹುದು.",
    types: { textiles: "ಬಟ್ಟೆ", construction: "ನಿರ್ಮಾಣ", education: "ಶಿಕ್ಷಣ", other: "ಇತರೆ" },
  },
};

/** Languages in their own script (the same in every page language: a person finds their own). `ta`, `ml` and `mr` are named for completeness: the waitlist form's own list holds six of them, the page's words four. */
export const LANGUAGE_NAME: Record<string, string> = { en: "English", te: "తెలుగు", hi: "हिन्दी", kn: "ಕನ್ನಡ", ta: "தமிழ்", ml: "മലയാളം", mr: "मराठी" };

/** `{shown}` and `{total}` filled in. */
export const showing = (words: EarlyWords, shown: number, total: number) => words.showing.replace("{shown}", String(shown)).replace("{total}", String(total));
