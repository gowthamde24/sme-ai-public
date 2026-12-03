"""3 Dec 2026, the third Bhavani call: the number went to a mailbox, its ENGLISH recording was written by the recogniser in Telugu letters, the call did not see a mailbox and spoke to it (how are you? / are you there?). Fakes only."""

# ruff: noqa: E501
from __future__ import annotations

import pytest

from app.telephony import triggers

REAL = "అట్ ద టోన్, ప్లీజ్ రెకార్డ్ యువర్ మెసేజ్. వెన్ యు హావ్ ఫినిష్డ్ రికార్డింగ్ యు మే హ్యాంగ్ అప్. యువర్ కాల్ హాస్ బీన్ ఫార్వర్డెడ్ టు వాయిస్ మెయిల్. ద పర్సన్ యు ఆర్ ట్రైయింగ్ టు రీచ్ ఇస్ నాట్ అవైలబుల్."


@pytest.mark.parametrize("text", [REAL, "ప్లీజ్ రికార్డ్ యువర్ మెసేజ్", "आपका कॉल वॉइस मेल पर भेज दिया गया है", "एट द टोन प्लीज रिकॉर्ड योर मैसेज", "the person you are trying to reach is not available"])
def test_a_mailbox_recording_written_in_telugu_or_hindi_letters_is_a_mailbox(text: str) -> None:
    assert triggers.voicemail_greeting(text)


@pytest.mark.parametrize("text", ["హలో అండీ", "మాట్లాడండి మేడం", "ఎక్కడ?", "ఓకే హా", "नमस्ते, बोलिए", "message ఏమైనా ఉందా"])
def test_a_person_is_not_taken_for_a_mailbox(text: str) -> None:
    assert not triggers.voicemail_greeting(text)
