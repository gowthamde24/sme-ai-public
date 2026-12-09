"""Across two scripts a name must also START with the same sound: the consonants alone make Kiran and Karan one person (app/tasks/names.py)."""

# ruff: noqa: E501

from __future__ import annotations

import pytest

from app.tasks import names

DIFFERENT = [("కిరణ్", "Karan Singh"), ("करण", "Kiran Kumar"), ("ಕಿರಣ್", "Karan"), ("Kiran", "కరణ్"), ("సునీల్", "Sonal"), ("मीना", "Mona"), ("అనిల్", "Neela"), ("రీమా", "Rama"), ("पूजा", "Pija")]
SAME = [("కిరణ్", "Kiran Kumar"), ("కరణ్", "Karan Singh"), ("యశ్వంత్ రెడ్డి", "Yashwanth Reddy"), ("సీమ", "Seema"), ("పూజ", "Pooja"), ("दीपक", "Deepak"), ("వెంకట్", "Venkat"), ("మోహన్", "Mohan"), ("కృష్ణ", "Krishna"), ("ఐశ్వర్య", "Aishwarya"),
        ("गौतम", "Gautam"), ("సాయి", "Sai Teja"), ("అనిత", "Anita Devi"), ("ಲಕ್ಷ್ಮಿ", "Lakshmi"), ("इमरान", "Imran"), ("Reddyకి", "Reddy"), ("రవి", "Ravi"), ("भवानी", "Bhavani"), ("ಸುರೇಶ್", "Suresh")]


@pytest.mark.parametrize("asked,contact", DIFFERENT)
def test_a_different_first_sound_is_not_taken_as_the_same_name(asked: str, contact: str) -> None:
    assert not names.written_alike(asked, contact)
    assert names.the_one(asked, [contact]) is None
    assert not names.all_given(contact.split()[0], f"{asked} కి call")


@pytest.mark.parametrize("asked,contact", SAME)
def test_the_same_name_in_another_script_is_still_the_same(asked: str, contact: str) -> None:
    assert names.written_alike(asked, contact), (asked, contact)
    assert names.the_one(asked, [contact]) == 0


def test_two_people_who_sound_alike_leave_only_the_one_that_starts_the_same() -> None:
    assert names.the_one("కిరణ్", ["Karan", "Kiran"]) == 1
    assert names.the_one("కరణ్", ["Karan", "Kiran"]) == 0
    assert names.the_one("కిరణ్", ["Karan Singh", "Kiran Kumar"]) is None, "two who share the consonants: ask"
