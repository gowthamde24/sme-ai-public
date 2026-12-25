"""24 Dec 2026: "the owner will call you" as people say it. On an incoming call a spoken promise makes the to-do and keeps the number (app/telephony/promises.follow_up_promised); 28 of the 33 promises below were not seen.
An offer that nobody has said yes to is no promise. What a goal call may not say (promises.find) is unchanged. All sentences are invented; no native speaker has read them."""

# ruff: noqa: E501

from __future__ import annotations

import pytest

from app.telephony import promises

PROMISES = """I'll ask the owner to call you back.
I'll have the owner call you back.
I will tell the manager to call you.
Okay, I'll get someone to ring you.
We'll have them call you today.
You'll get a call from the owner.
The owner will give you a call.
I'll arrange a call back for you.
I'm asking the owner to call you.
ఓనర్ గారితో చెప్పి మీకు కాల్ చేయిస్తాను అండీ.
Owner గారితో call చేయిస్తాం అండీ.
ఓనర్ గారికి మీకు ఫోన్ చేయమని చెప్తాను.
యజమాని గారు మీకు ఫోన్ చేస్తారు.
మేనేజర్ గారు మీకు కాల్ చేస్తారు.
రేపు మీకు call వస్తుంది అండీ.
వాళ్ళు మీకు తిరిగి కాల్ చేస్తారు.
ఓనర్ గారితో మాట్లాడిస్తాను అండీ.
जी, मैं owner से कहूँगी कि आपको call करें।
जी ज़रूर, owner आपको वापस कॉल कर लेंगे।
मैं मालिक को बता देती हूँ, वो आपको कॉल करेंगे।
जी, मैं मालिक से आपको कॉल करवा देती हूँ।
मालिक आपको फ़ोन कर देंगे।
मैनेजर आपको कॉल करेंगी।
मैं उनसे आपको फोन करवाऊँगी।
मैं owner को कॉल करने के लिए कह दूँगी।
आपको मालिक का कॉल आ जाएगा।
ಮಾಲೀಕರು ನಿಮಗೆ ವಾಪಸ್ ಕಾಲ್ ಮಾಡ್ತಾರೆ ರೀ.
ಓನರ್‌ಗೆ ನಿಮಗೆ ಕಾಲ್ ಮಾಡೋಕೆ ಹೇಳ್ತೀನಿ ರೀ.
ಮ್ಯಾನೇಜರ್ ನಿಮಗೆ ಫೋನ್ ಮಾಡ್ತಾರೆ.
ಅವರು ನಿಮಗೆ call ಮಾಡುತ್ತಾರೆ.
ಓನರ್ ಹತ್ರ ಹೇಳಿ ನಿಮಗೆ ಕಾಲ್ ಮಾಡಿಸ್ತೀನಿ.
ಮಾಲೀಕರಿಗೆ ಕಾಲ್ ಮಾಡಿ ಅಂತ ಹೇಳ್ತೀನಿ.
ನಿಮಗೆ ಓನರ್ ಕಾಲ್ ಬರುತ್ತೆ ರೀ.
I'll ask the owner to call you, okay?
The owner will call you back. Which day suits you?""".split("\n")

NONE = """Shall I ask the owner to call you back?
Shall I ask them to call you?
Would you like the owner to call you back?
Do you want me to have the owner call you?
I can ask the owner to call you if you like.
The owner is not on this line. What did you want to ask?
You can call the owner in the evening.
Please call us again tomorrow.
I can't have the owner call you now.
ఓనర్ గారితో కాల్ చేయించమంటారా?
ఓనర్ గారిని మీకు call చేయమని చెప్పమంటారా?
Owner గారు ఇప్పుడు లేరు అండీ, మీ విషయం చెప్పండి.
మీరు ఎప్పుడైనా call చేయొచ్చు.
మీరు మళ్ళీ కాల్ చేయండి.
क्या मालिक आपको कॉल करें?
क्या मैं मालिक से आपको कॉल करवा दूँ?
मालिक अभी नहीं हैं, आपको क्या पूछना था?
आप शाम को कॉल कर सकते हैं।
ಓನರ್ ನಿಮಗೆ ಕಾಲ್ ಮಾಡಬೇಕಾ?
ಓನರ್‌ಗೆ ಕಾಲ್ ಮಾಡೋಕೆ ಹೇಳಲಾ?
ಓನರ್ ಈಗ ಇಲ್ಲ, ಏನು ಬೇಕಿತ್ತು?
ನೀವು ನಾಳೆ ಕಾಲ್ ಮಾಡಿ.
क्या मालिक आपको कॉल करेंगे?
Will you get a call?
ಮಾಲೀಕರು ನಿಮಗೆ ಕಾಲ್ ಮಾಡ್ತಾರೆ?""".split("\n")


@pytest.mark.parametrize("line", PROMISES)
def test_a_promise_in_everyday_words_makes_the_to_do(line: str) -> None:
    assert promises.follow_up_promised([line])


@pytest.mark.parametrize("line", NONE)
def test_an_offer_or_an_ordinary_line_makes_none(line: str) -> None:
    assert not promises.follow_up_promised([line])
