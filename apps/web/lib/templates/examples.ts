import type { NewTemplateCategory, NewTemplateLanguage } from "./new-template";

/**
 * The four ready examples of the "New template" form (29 Dec 2026): a tap fills the box, the person changes what they like. For any business: no kind of business and no item is named. {{1}} the customer's first name, {{2}} the business name,
 * {{3}} the day and time of the customer's next visit; nothing else can be filled in, so the closed day is plain text to change. `name` starts with my_: the names without it (visit_reminder, ...) are our own messages, which the
 * system looks up by name. The messages are data in the MESSAGE's language, not screen words. Telugu, Hindi and Kannada are drafts until a person has read them.
 */
export type ExampleId = "offer" | "thanks" | "visit" | "closed";
export type Example = { id: ExampleId; name: string; category: NewTemplateCategory } & Record<NewTemplateLanguage, string>;
export const EXAMPLES: readonly Example[] = [
  {
    id: "offer",
    name: "my_offer",
    category: "marketing",
    en: "Hello {{1}}, we have something new at {{2}} this week, and a special offer too. Reply to this message and we will send you the details.",
    te: "నమస్తే {{1}} గారు, {{2}} లో ఈ వారం కొత్తవి వచ్చాయి, స్పెషల్ ఆఫర్ కూడా ఉంది. వివరాల కోసం ఈ మెసేజ్‌కి రిప్లై ఇవ్వండి.",
    hi: "नमस्ते {{1}} जी, {{2}} में इस हफ़्ते कुछ नया आया है, और स्पेशल ऑफ़र भी है। जानकारी के लिए इस मैसेज का रिप्लाई कीजिए।",
    kn: "ನಮಸ್ಕಾರ {{1}} ಅವರೇ, {{2}} ನಲ್ಲಿ ಈ ವಾರ ಹೊಸದು ಬಂದಿದೆ, ಸ್ಪೆಷಲ್ ಆಫರ್ ಕೂಡ ಇದೆ. ವಿವರಗಳಿಗಾಗಿ ಈ ಮೆಸೇಜ್‌ಗೆ ರಿಪ್ಲೈ ಮಾಡಿ.",
  },
  {
    id: "thanks",
    name: "my_thank_you",
    category: "utility",
    en: "Hello {{1}}, thank you for choosing {{2}}. If you need anything, reply to this message.",
    te: "నమస్తే {{1}} గారు, {{2}} ని ఎంచుకున్నందుకు థాంక్యూ. ఏమైనా కావాలంటే ఈ మెసేజ్‌కి రిప్లై ఇవ్వండి.",
    hi: "नमस्ते {{1}} जी, {{2}} को चुनने के लिए धन्यवाद। कुछ भी चाहिए तो इस मैसेज का रिप्लाई कीजिए।",
    kn: "ನಮಸ್ಕಾರ {{1}} ಅವರೇ, {{2}} ಆಯ್ಕೆ ಮಾಡಿದ್ದಕ್ಕೆ ಥ್ಯಾಂಕ್ಸ್. ಏನಾದರೂ ಬೇಕಾದರೆ ಈ ಮೆಸೇಜ್‌ಗೆ ರಿಪ್ಲೈ ಮಾಡಿ.",
  },
  {
    id: "visit",
    name: "my_visit_reminder",
    category: "utility",
    en: "Hello {{1}}, this is a reminder of your visit to {{2}} on {{3}}. Reply to this message if you want to change the time.",
    te: "నమస్తే {{1}} గారు, {{2}} లో మీ విజిట్ టైమ్: {{3}}. టైమ్ మార్చాలంటే ఈ మెసేజ్‌కి రిప్లై ఇవ్వండి.",
    hi: "नमस्ते {{1}} जी, {{2}} में आपकी विज़िट का टाइम: {{3}}। टाइम बदलना हो तो इस मैसेज का रिप्लाई कीजिए।",
    kn: "ನಮಸ್ಕಾರ {{1}} ಅವರೇ, {{2}} ನಲ್ಲಿ ನಿಮ್ಮ ವಿಸಿಟ್ ಟೈಮ್: {{3}}. ಟೈಮ್ ಬದಲಿಸಬೇಕಾದರೆ ಈ ಮೆಸೇಜ್‌ಗೆ ರಿಪ್ಲೈ ಮಾಡಿ.",
  },
  {
    id: "closed",
    name: "my_closed_day",
    category: "utility",
    en: "Hello {{1}}, {{2}} will be closed this Sunday. We are open again from Monday. If you need anything, reply to this message.",
    te: "నమస్తే {{1}} గారు, ఈ ఆదివారం {{2}} కి సెలవు. సోమవారం నుంచి మళ్ళీ ఓపెన్ ఉంటుంది. ఏమైనా కావాలంటే ఈ మెసేజ్‌కి రిప్లై ఇవ్వండి.",
    hi: "नमस्ते {{1}} जी, इस रविवार {{2}} बंद रहेगा। सोमवार से फिर खुला रहेगा। कुछ भी चाहिए तो इस मैसेज का रिप्लाई कीजिए।",
    kn: "ನಮಸ್ಕಾರ {{1}} ಅವರೇ, ಈ ಭಾನುವಾರ {{2}} ಗೆ ರಜೆ ಇದೆ. ಸೋಮವಾರದಿಂದ ಮತ್ತೆ ಓಪನ್ ಇರುತ್ತದೆ. ಏನಾದರೂ ಬೇಕಾದರೆ ಈ ಮೆಸೇಜ್‌ಗೆ ರಿಪ್ಲೈ ಮಾಡಿ.",
  },
];
