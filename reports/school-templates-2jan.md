# Ready-made school templates (DRAFT until the owner has read them, 2 Jan 2027)

Six kinds × en / te / hi / kn = 24 WhatsApp templates. Every school sends them to Meta **on its own WhatsApp account** ("Send to WhatsApp for approval"). We ask Meta for the category **utility**.

How to read them:
- `{{1}}`, `{{2}}` ... are the blanks. Under each text: which of our fields fills each blank. The numbers follow the order in the sentence, so the same number can mean a different field in another language.
- The fields: `school` (the institution's name), `class` (class or section, e.g. "Class 5 A"), `date`, `time`, `place`, `amount` (rupees, digits only), `due_date`, `text` (the school's own words, at most 300 characters, never written by AI).
- Dates are filled in the parent's language (e.g. Telugu: "12 జనవరి", English: "12 January"); times as "10:30 AM" in every language.
- `class` for a message to the whole school: en "all classes", te "అన్ని classes", hi "सभी classes", kn "ಎಲ್ಲಾ classes" (so "Exams for all classes", "అన్ని classes కి exams").
- Every text ends with how to stop (STOP works in every language; that is also why the stop-words round has to be finished before real sending).
- Meta's rules we follow: no text starts or ends with a blank, no two blanks next to each other, the fixed words are longer than the blanks.

## 1. fee_due (fee reminder)
- **en**: Hello from {{1}}. This is a reminder that the fee of Rs {{2}} is due on {{3}}. If you have already paid, please ignore this message. Reply STOP to stop these messages.
  blanks: 1 school, 2 amount, 3 due_date
- **te**: నమస్తే, {{1}} నుండి మెసేజ్. మీ పిల్లల fee Rs {{2}}, {{3}} లోపు కట్టాలి. ఇప్పటికే కట్టి ఉంటే, ఈ మెసేజ్ పట్టించుకోకండి. ఈ మెసేజ్ లు వద్దు అంటే STOP అని reply చేయండి.
  blanks: 1 school, 2 amount, 3 due_date
- **hi**: नमस्ते, {{1}} की ओर से मैसेज। आपके बच्चे की fee Rs {{2}}, {{3}} तक जमा करनी है। अगर आपने पहले ही जमा कर दी है, तो इस मैसेज को छोड़ दीजिए। ये मैसेज नहीं चाहिए तो STOP लिखकर reply करें।
  blanks: 1 school, 2 amount, 3 due_date
- **kn**: ನಮಸ್ಕಾರ, {{1}} ಇಂದ ಮೆಸೇಜ್. ನಿಮ್ಮ ಮಗುವಿನ fee Rs {{2}}, {{3}} ಒಳಗೆ ಕಟ್ಟಬೇಕು. ಈಗಾಗಲೇ ಕಟ್ಟಿದ್ದರೆ, ಈ ಮೆಸೇಜ್ ಬಿಟ್ಟುಬಿಡಿ. ಈ ಮೆಸೇಜ್ ಬೇಡ ಅಂದರೆ STOP ಅಂತ reply ಮಾಡಿ.
  blanks: 1 school, 2 amount, 3 due_date

## 2. exam (exam dates)
- **en**: Hello from {{1}}. Exams for {{2}} start on {{3}}. Details: {{4}}. Reply STOP to stop these messages.
  blanks: 1 school, 2 class, 3 date, 4 text
- **te**: నమస్తే, {{1}} నుండి మెసేజ్. {{2}} కి exams {{3}} నుండి మొదలవుతాయి. వివరాలు: {{4}}. ఈ మెసేజ్ లు వద్దు అంటే STOP అని reply చేయండి.
  blanks: 1 school, 2 class, 3 date, 4 text
- **hi**: नमस्ते, {{1}} की ओर से मैसेज। {{2}} के exams {{3}} से शुरू होंगे। जानकारी: {{4}}। ये मैसेज नहीं चाहिए तो STOP लिखकर reply करें।
  blanks: 1 school, 2 class, 3 date, 4 text
- **kn**: ನಮಸ್ಕಾರ, {{1}} ಇಂದ ಮೆಸೇಜ್. {{2}} ಗೆ exams {{3}} ಇಂದ ಶುರು ಆಗುತ್ತವೆ. ವಿವರ: {{4}}. ಈ ಮೆಸೇಜ್ ಬೇಡ ಅಂದರೆ STOP ಅಂತ reply ಮಾಡಿ.
  blanks: 1 school, 2 class, 3 date, 4 text

## 3. event
- **en**: Hello from {{1}}. {{2}} is on {{3}} at {{4}}. Place: {{5}}. Please do come. Reply STOP to stop these messages.
  blanks: 1 school, 2 text (the event's name), 3 date, 4 time, 5 place
- **te**: నమస్తే, {{1}} నుండి మెసేజ్. {{2}} న {{3}} కి {{4}} లో {{5}} ఉంది. మీరు తప్పకుండా రండి. ఈ మెసేజ్ లు వద్దు అంటే STOP అని reply చేయండి.
  blanks: 1 school, 2 date, 3 time, 4 place, 5 text (the event's name)
- **hi**: नमस्ते, {{1}} की ओर से मैसेज। तारीख: {{2}}, समय: {{3}}, जगह: {{4}}। {{5}} में आप ज़रूर आइए। ये मैसेज नहीं चाहिए तो STOP लिखकर reply करें।
  blanks: 1 school, 2 date, 3 time, 4 place, 5 text (the event's name)
- **kn**: ನಮಸ್ಕಾರ, {{1}} ಇಂದ ಮೆಸೇಜ್. {{2}} ರಂದು {{3}} ಕ್ಕೆ {{4}} ಅಲ್ಲಿ {{5}} ಇದೆ. ದಯವಿಟ್ಟು ಬನ್ನಿ. ಈ ಮೆಸೇಜ್ ಬೇಡ ಅಂದರೆ STOP ಅಂತ reply ಮಾಡಿ.
  blanks: 1 school, 2 date, 3 time, 4 place, 5 text (the event's name)

## 4. holiday
- **en**: Hello from {{1}}. {{2}} is a holiday. Details: {{3}}. Reply STOP to stop these messages.
  blanks: 1 school, 2 date, 3 text
- **te**: నమస్తే, {{1}} నుండి మెసేజ్. {{2}} న సెలవు. వివరాలు: {{3}}. ఈ మెసేజ్ లు వద్దు అంటే STOP అని reply చేయండి.
  blanks: 1 school, 2 date, 3 text
- **hi**: नमस्ते, {{1}} की ओर से मैसेज। {{2}} को छुट्टी है। जानकारी: {{3}}। ये मैसेज नहीं चाहिए तो STOP लिखकर reply करें।
  blanks: 1 school, 2 date, 3 text
- **kn**: ನಮಸ್ಕಾರ, {{1}} ಇಂದ ಮೆಸೇಜ್. {{2}} ರಂದು ರಜೆ ಇದೆ. ವಿವರ: {{3}}. ಈ ಮೆಸೇಜ್ ಬೇಡ ಅಂದರೆ STOP ಅಂತ reply ಮಾಡಿ.
  blanks: 1 school, 2 date, 3 text

## 5. ptm (parents' meeting)
- **en**: Hello from {{1}}. There is a parents' meeting for {{2}} on {{3}} at {{4}}. Place: {{5}}. Please do come. Reply STOP to stop these messages.
  blanks: 1 school, 2 class, 3 date, 4 time, 5 place
- **te**: నమస్తే, {{1}} నుండి మెసేజ్. {{2}} పిల్లల parents meeting {{3}} న {{4}} కి ఉంది. ఎక్కడ: {{5}}. మీరు తప్పకుండా రండి. ఈ మెసేజ్ లు వద్దు అంటే STOP అని reply చేయండి.
  blanks: 1 school, 2 class, 3 date, 4 time, 5 place
- **hi**: नमस्ते, {{1}} की ओर से मैसेज। {{2}} के बच्चों की parents meeting है। तारीख: {{3}}, समय: {{4}}, जगह: {{5}}। आप ज़रूर आइए। ये मैसेज नहीं चाहिए तो STOP लिखकर reply करें।
  blanks: 1 school, 2 class, 3 date, 4 time, 5 place
- **kn**: ನಮಸ್ಕಾರ, {{1}} ಇಂದ ಮೆಸೇಜ್. {{2}} ಮಕ್ಕಳ parents meeting {{3}} ರಂದು {{4}} ಕ್ಕೆ ಇದೆ. ಎಲ್ಲಿ: {{5}}. ದಯವಿಟ್ಟು ಬನ್ನಿ. ಈ ಮೆಸೇಜ್ ಬೇಡ ಅಂದರೆ STOP ಅಂತ reply ಮಾಡಿ.
  blanks: 1 school, 2 class, 3 date, 4 time, 5 place

## 6. info (short information or homework, the school's own words)
- **en**: Hello from {{1}}. A message for {{2}}: {{3}}. Reply STOP to stop these messages.
  blanks: 1 school, 2 class, 3 text
- **te**: నమస్తే, {{1}} నుండి {{2}} కోసం మెసేజ్: {{3}}. ఈ మెసేజ్ లు వద్దు అంటే STOP అని reply చేయండి.
  blanks: 1 school, 2 class, 3 text
- **hi**: नमस्ते, {{1}} की ओर से {{2}} के लिए मैसेज: {{3}}। ये मैसेज नहीं चाहिए तो STOP लिखकर reply करें।
  blanks: 1 school, 2 class, 3 text
- **kn**: ನಮಸ್ಕಾರ, {{1}} ಇಂದ {{2}} ಗಾಗಿ ಮೆಸೇಜ್: {{3}}. ಈ ಮೆಸೇಜ್ ಬೇಡ ಅಂದರೆ STOP ಅಂತ reply ಮಾಡಿ.
  blanks: 1 school, 2 class, 3 text

## Open points for the owner
1. `info` is mostly the school's own words. Meta may call such a template **marketing** rather than utility. If it does, that language shows "WhatsApp made this a marketing message" and the school can change the wording; we never send it as utility.
2. `fee_due` does not name the child (none of our fields is the child's name). Say if it should ("the fee of {child} ...").
3. Meta's price per message is charged to the school by Meta; we show no amount.
