"""Yes/no questions as callers say them, without a question mark (the independent review of 26 Dec 2026): a yes in front of the answer to any of them must not go the first time."""

# ruff: noqa: E501

QUESTIONS = {
    "te": """డెలివరీ చేస్తారా
రేపు వస్తారా అండి
హోమ్ డెలివరీ ఉంటుందా
పార్కింగ్ ఉంది కదా
మీ దగ్గర సిల్క్ చీరలు దొరుకుతాయా
ఆదివారం తెరిచి ఉంటుందా
అపాయింట్మెంట్ దొరుకుతుందా
డాక్టర్ గారు ఉన్నారా
ఇది లక్ష్మి సారీసేనా
ఇది లక్ష్మి శారీస్ ఆండీ
మీరు AI నా
మీరు ఏఐ ఆ
నువ్వు రోబోవా
మీరు మనిషేనా
మీరు కంప్యూటరా
మిషన్ మాట్లాడుతోందా
రికార్డింగా ఇది
వింటున్నారా
లైన్ లో ఉన్నారా
హలో ఉన్నారా
వినపడుతోందా
వినబడుతుందా
నా మాట వినిపిస్తోందా
ఇప్పుడు రావొచ్చా
రేపు రాగలనా
కార్డ్ తీసుకుంటారా
క్రెడిట్ కార్డ్ యాక్సెప్ట్ చేస్తారా
EMI ఉందా
EMI available ఆ
COD available aa
delivery chestara
open unda
meeru robot aa
meeru AI na
delivery cheyyagalara
ఫ్రీ నా
ఫ్రీయా
పట్టు చీరా
ఇది కాటనా
కాటన్ ఆ
న్యూ స్టాకా
రెండు వేలేనా
రెండు వేలా
ఐదు గంటలకా
రేపేనా
రేపా
ఇవాళా
నిజమా
నిజంగానా
పెట్టుకోవచ్చా
మార్చుకోవచ్చా
రిటర్న్ చేయొచ్చా
రిటర్న్ చేసుకోవచ్చా
బుక్ చేయగలరా
బుక్ చేశారా
బుక్ అయిందా
బుక్ అయ్యిందా
డబ్బులు వచ్చాయా
ఆర్డర్ పంపించారా
ఆర్డర్ వచ్చేసిందా
తీసుకోవాలా
రావాలా
advance కట్టాలా
వాట్సాప్ లో పంపిస్తారా
ఫోటో పంపగలరా
ఇంకా ఉందా
ఏమైనా డిస్కౌంట్ ఉందా
ఎప్పుడైనా రావచ్చా
ఏదైనా ఆఫర్ ఉందా
ఎవరైనా ఉన్నారా
ఎవరైనా మాట్లాడతారా
ఎంతైనా పర్వాలేదా
షాప్ ఓపెన్ ఆ
షాప్ ఓపెన్
షాప్ ఓపెనా
షాప్ ఓపెన్ లో ఉందా
పని చేస్తుందా
పనిచేస్తోందా
కుదురుతుందా
కుదరదా
లేదా
ఉండదా
రాదా
తెలుసా
మీకు తెలుసా
తెలుగు వచ్చా
తెలుగు మాట్లాడతారా
మీరు లక్ష్మి గారేనా
మీరు లక్ష్మి గారా
ఇది షాపా
ఇది షాప్ నంబరా
ఉంటాడా
చేస్తాడా
వస్తుందా ఎప్పుడు
రేపు పది గంటలకి వస్తే ఉంటారా
మీ దగ్గర ఎలాంటి చీరలైనా ఉన్నాయా
చీర ఎంత ఉంది రెండు వేలేనా
ఏ రోజైనా ఓపెన్ ఉంటుందా
ఎంత లేట్ అయినా ఓపెన్ ఉంటుందా
ఏసీ ఉందా
ఏసీ రూమ్ ఉందా
ఏటీఎం ఉందా
ఎలక్ట్రీషియన్ ఉన్నారా
ఓకేనా
ఓకే నా
సరేనా
సరిపోతుందా
అంతేనా
అదేనా
కన్ఫర్మా
కన్ఫర్మ్ ఆ
కన్ఫర్మ్ కదండి
మీరు ఇక్కడ పని చేస్తున్నారా
మాట్లాడొచ్చా
మనిషితో మాట్లాడొచ్చా
ఓనర్ తో మాట్లాడగలనా
ఉన్నాడా
ఉందాండి
ఉందా సార్
ఉందా అమ్మా
ఉందా మేడం
ఉందా చెప్పండి
ఉందో లేదో చెప్పండి
ఉందేమో చూడండి""".split("\n"),
    "hi": """दुकान खुली है
दुकान खुली है क्या
क्या दुकान खुली है
दुकान आज खुली रहेगी
आज दुकान खुली है ना
होम डिलीवरी करते हैं
होम डिलीवरी होती है
होम डिलीवरी मिलेगी
डिलीवरी हो जाएगी
आप डिलीवरी करते हो
मैं कल आ सकता हूँ
मैं कल आ सकती हूं
क्या मैं कल आ सकता हूँ
कल आ सकते हैं
कल आ जाऊँ
कल आऊं क्या
पार्किंग है
पार्किंग है क्या
आप रोबोट हैं
आप रोबोट हो
आप AI हो
क्या आप AI हैं
आप एआई हैं क्या
तुम मशीन हो
आप इंसान हैं
क्या आप इंसान हैं
सुन रहे हो
सुन रहे हैं आप
आप सुन रही हैं
आवाज आ रही है
मेरी आवाज़ आ रही है
आवाज आ रही है मेरी
हेलो आवाज आ रही है
आप हैं
हैलो आप हैं क्या
लाइन पर हैं
हेलो कोई है
कोई है
कार्ड चलेगा
कार्ड लेते हैं
UPI चलेगा
UPI चलता है क्या
डिस्काउंट मिलेगा
कुछ डिस्काउंट मिलेगा क्या
डॉक्टर साहब हैं
डॉक्टर साहब बैठे हैं
डॉक्टर आज आएंगे
अपॉइंटमेंट मिल जाएगी
अपॉइंटमेंट मिल सकता है क्या
क्या है आपके पास सिल्क साड़ी
क्या सिल्क साड़ी है
सिल्क साड़ी है आपके पास
सिल्क की साड़ी मिल जाएगी
क्या समय पर डिलीवरी होगी
क्या रेट कम हो सकता है
क्या price कम होगा
क्या नाम बदल सकते हैं
क्या time change हो सकता है
तो क्या मैं आ जाऊं
मतलब क्या मैं आ सकता हूं
भाई क्या दुकान खुली है
और क्या EMI है
अच्छा और क्या आप डिलीवरी करते हैं
संडे को क्या दुकान खुली रहती है
संडे को खुला रहता है
संडे को खुला है
किसी से बात हो सकती है
किसी इंसान से बात हो सकती है
ये लक्ष्मी साड़ीज है
यह लक्ष्मी साड़ीज है ना
लक्ष्मी साड़ीज बोल रहे हैं
लक्ष्मी साड़ीज से बोल रहे हो
सही है
ठीक है ना
पक्का
पक्का ना
मेरा ऑर्डर आ गया
मेरा ऑर्डर आ गया क्या
मेरा ऑर्डर निकल गया है क्या
मेरी बुकिंग हो गई
मेरी बुकिंग हो गई है
मेरा पेमेंट मिल गया
मेरी बुकिंग कन्फर्म है
मेरी बुकिंग कन्फर्म है ना
हमारी बुकिंग हो गई क्या
एडवांस देना पड़ेगा
एडवांस देना होगा
साथ में बच्चे ला सकते हैं
रिटर्न हो जाएगा
रिटर्न कर सकते हैं
दो हजार का है
सिर्फ दो हजार
फ्री है
फ्री है क्या
delivery hai kya
delivery hoti hai
aap robot ho
aap robot ho kya
kya aap robot ho
dukan khuli hai
meri awaaz aa rahi hai
हिंदी आती है
हिंदी में बात कर सकते हैं
क्या हुआ मेरा ऑर्डर कन्फर्म हुआ
क्या आप बता सकते हैं कि दुकान खुली है""".split("\n"),
    "kn": """ಅಂಗಡಿ ಓಪನ್ ಇದೆಯಾ
ಅಂಗಡಿ ತೆರೆದಿದೆಯಾ
ಅಂಗಡಿ ಓಪನ್ ಇದ್ಯಾ
ಅಂಗಡಿ ಓಪನಾ
ಹೋಮ್ ಡೆಲಿವರಿ ಮಾಡ್ತೀರಾ
ಹೋಮ್ ಡೆಲಿವರಿ ಮಾಡುತ್ತೀರಾ
ಹೋಮ್ ಡೆಲಿವರಿ ಇರುತ್ತಾ
ಸಿಗುತ್ತಾ
ಸಿಗತ್ತಾ
ಬರಬಹುದಾ
ಬರ್ಬೋದಾ
ನಾಳೆ ಬರಬೋದಾ
ನಾಳೆ ಬರ್ಲಾ
ನಾಳೆ ಬರಲಾ
ನೀವು AI ನಾ
ನೀವು ಎಐ ಆ
ನೀವು ರೋಬೋಟಾ
ನೀವು ರೋಬೋಟ್ ಆ
ನೀವು ಮನುಷ್ಯರಾ
ಇದು ಮಷೀನಾ
ಕೇಳಿಸ್ತಾ ಇದೆಯಾ
ಕೇಳಿಸ್ತಿದೆಯಾ
ಕೇಳಿಸ್ತಿದ್ಯಾ
ಕೇಳ್ತಿದೀರಾ
ಕೇಳಿಸುತ್ತಾ
ಇದ್ದೀರಾ
ಹಲೋ ಇದ್ದೀರಾ
ಯಾರಾದರೂ ಇದ್ದೀರಾ
ಯಾರಾದ್ರೂ ಇದ್ದಾರಾ
ಪಾರ್ಕಿಂಗ್ ಉಂಟಾ
ಪಾರ್ಕಿಂಗ್ ಇದೆ ಅಲ್ವಾ
ಪಾರ್ಕಿಂಗ್ ಇದೆ ಅಲ್ಲವಾ
ಪಾರ್ಕಿಂಗ್ ಇದೆ ತಾನೆ
ಪಾರ್ಕಿಂಗ್ ಇದೆಯೇ
ಡಿಸ್ಕೌಂಟ್ ಕೊಡ್ತೀರಾ
ಕಾರ್ಡ್ ತಗೋತೀರಾ
ಕಾರ್ಡ್ ನಡೆಯುತ್ತಾ
ಯುಪಿಐ ಆಗುತ್ತಾ
ಆಗುತ್ತಾ
ಆಗತ್ತಾ
ಆಯ್ತಾ
ಬುಕ್ ಆಯ್ತಾ
ಬುಕ್ ಆಗಿದೆಯಾ
ಡಾಕ್ಟರ್ ಇದ್ದಾರಾ
ಡಾಕ್ಟರ್ ಇದಾರಾ
ಡಾಕ್ಟರ್ ಸಿಗ್ತಾರಾ
ಇದು ಲಕ್ಷ್ಮಿ ಸ್ಯಾರೀಸಾ
ಇದು ಲಕ್ಷ್ಮಿ ಸ್ಯಾರೀಸ್ ಅಲ್ವಾ
ಭಾನುವಾರ ಓಪನ್ ಇರುತ್ತಾ
ಯಾವಾಗ ಬೇಕಾದರೂ ಬರಬಹುದಾ
ಯಾವ ದಿನ ಬೇಕಾದ್ರೂ ಬರಬಹುದಾ
ಏನಾದರೂ ಆಫರ್ ಇದೆಯಾ
ನಿಜಾನಾ
ನಿಜವಾ
ಹೌದಾ
ಸರೀನಾ
ಓಕೆನಾ
ಓಕೆ ನಾ
ಫ್ರೀನಾ
ಫ್ರೀ ಆ
ಎರಡು ಸಾವಿರಾನಾ
ಎರಡು ಸಾವಿರವಾ
ಇಷ್ಟೇನಾ
ಅಷ್ಟೇನಾ
ರಿಟರ್ನ್ ಮಾಡಬಹುದಾ
ರಿಟರ್ನ್ ಮಾಡ್ಬೋದಾ
ಕನ್ನಡ ಬರುತ್ತಾ
ಕನ್ನಡ ಮಾತಾಡ್ತೀರಾ
ಗೊತ್ತಾ
ಮಾತಾಡಬಹುದಾ
ಅಡ್ವಾನ್ಸ್ ಕೊಡಬೇಕಾ
ಇದೆಯಾ ಸರ್
ಇದೆಯಾ ಮೇಡಂ
ಇದೆಯಾ ಹೇಳಿ
ಇದೆಯಾ ರೀ
delivery ideya
delivery madtira
neevu robot aa""".split("\n"),
    "en": """are you a real person
are you AI
you're a robot
you are a robot right
am I talking to a robot
am I speaking to a machine
am I audible
is it a machine
this is a robot
so this is AI
robot or human
hello anyone there
you there
still there
hello still on the line
hello can you hear me
can you hear me now
am i speaking to lakshmi sarees
is this lakshmi sarees
this is lakshmi sarees right
lakshmi sarees
hi is parking available
parking available
is there parking
there is parking right
there's parking isn't it
shop is open today
shop open today
open on sunday
sunday open
sunday you are open no
you are open on sunday no
you people deliver
you will deliver no
delivery is there
delivery is there ah
home delivery possible
home delivery is possible
is not there parking
is good quality
is ok if i come tomorrow
is it ok if i come tomorrow
is fine to come tomorrow
are ok to come
would tomorrow work
will five o'clock be okay
can my son come
can children come
does it come with blouse
must i pay advance
should my wife come
need to pay advance
do i need to pay advance
so i need to pay advance
so i can come tomorrow
i can come tomorrow
i can come tomorrow right
then i can come at five
and can he come
actually is the doctor there
um is the doctor in
uh can i come
listen can i come
see do you have silk
one minute do you have silk
doctor is there today
doctor available today
has my order shipped
my order is shipped
my order got shipped
is my booking confirmed
my booking is confirmed
my booking confirmed
my booking is confirmed right
booking confirmed
so it's two thousand
it's two thousand correct
it's free
free
free delivery
really
seriously
is that so
sure
do you know how much
do you have what i need
how about sunday
is it possible to know who is there
is there someone who speaks hindi
is there a place where i can park
do you have someone who can fix it
can you tell me when you open
can i come when i want
are you open when i come at nine
will you be there when i come
have the sarees arrived
have sarees come
didn't you say sunday
wasn't it five hundred
don't you deliver
couldn't i come sunday
aren't there any rooms
i was wondering if you deliver
let me know if you deliver
any rooms
rooms available
you speak hindi
speak hindi
card accepted
cards okay
upi works
nobody has told me if you are open""".split("\n"),
}
