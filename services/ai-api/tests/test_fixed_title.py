"""The business fixes the title for EVERY caller (owner, 2 Dec 2026: "make andi, sir, madam also in the website so that the user can select"): the default stays "the call decides" (andi until the gender is clear, then sir for a man and madam for a
woman), andi means always andi, and sir / madam mean every caller is called that from the first line, whatever is known of the caller. The prompt, the guard, the opening, the listening sounds and the stored round trip. Fakes only."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

import pytest

from app.agents.register import address
from app.talk_training.guard import GuardedTts
from app.telephony import backchannel, persona, tone
from app.telephony.call_opening import call_opening
from app.telephony.plivo_outbound import frame_goal
from tests.fakes import TENANT_A, auth, make_client
from tests.test_outbound_frame import Spy, speak
from tests.test_voice_options import BASE, world

SIR, MADAM = "సార్", "మేడం"


def test_the_four_choices_and_what_each_lets_through() -> None:
    assert address.CALLER_ADDRESS == ("when_clear", "andi_only", "sir", "madam") and address.caller_address(None) == "when_clear" and address.caller_address("boss") == "when_clear"
    assert address.fixed_title("sir") == SIR and address.fixed_title("madam") == MADAM and address.fixed_title("when_clear") is None and address.fixed_title("andi_only") is None and address.fixed_title(None) is None
    assert address.call_titles("when_clear") == address.CALL_TITLES_TE and address.call_titles("andi_only") == ()
    assert SIR in address.call_titles("sir") and MADAM not in address.call_titles("sir") and MADAM in address.call_titles("madam") and SIR not in address.call_titles("madam")


@pytest.mark.parametrize(("choice", "title", "other"), [("sir", SIR, MADAM), ("madam", MADAM, SIR)])
def test_a_fixed_title_is_in_the_instructions_of_every_call_and_the_gendered_auto_rule_is_not(choice: str, title: str, other: str) -> None:
    rule = address.call_address_rule("te", choice) or ""
    assert f"EVERY person is addressed as {title}" in rule and f"NEVER {other}" in rule and "from your very first sentence" in rule and "ONLY when it is clear" not in rule
    inbound = persona.system_prompt(business="Stack19", assistant="Bhavani", language="te", purpose="inbound", facts=[], customer_first_name=None, training={"caller_address": choice})
    assert f"EVERY person is addressed as {title}" in inbound and "ONLY when it is clear" not in inbound
    for chosen in ("respectful", "friendly", "quick"):
        goal = persona.outbound_goal_prompt(business="Stack19", assistant="Bhavani", language="te", goal=frame_goal("Ask about silk sarees"), tone=chosen, opening="x", person_name=None, person_gender="male" if choice == "madam" else "female", caller_address=choice)
        assert f"EVERY person is addressed as {title}" in goal and "ONLY when it is clear" not in goal and "no title" not in goal.split("ADDRESSING PEOPLE")[1][:400], chosen
    casual = tone.addressing_rule("casual", "te", None, None, choice)
    assert "EVERY person" not in casual and "no title of any kind" in casual, "the casual tone has no titles at all"


def test_auto_and_andi_are_what_they_were() -> None:
    auto = address.call_address_rule("te", None) or ""
    assert "ONLY when it is clear" in auto and "EVERY person" not in auto
    assert address.call_address_rule("te", "andi_only") == address.ANDI_ONLY_RULE
    assert address.call_address_rule("en", "madam") is None, "only Telugu has these words"


def test_the_guard_takes_the_other_title_out_of_what_the_model_wrote_and_keeps_the_fixed_one() -> None:
    spy = Spy()
    guard = GuardedTts(spy, [], goal_tone="friendly", call_titles=address.call_titles("madam"))
    said = speak(guard, spy, "సరే మేడం, రావచ్చు సార్.")
    assert MADAM in said and SIR not in said
    spy2 = Spy()
    guard2 = GuardedTts(spy2, [], call_titles=address.call_titles("sir"), fixed_title=SIR)
    said2 = speak(guard2, spy2, "అవునండీ సార్, రేపు రండి మేడం.")
    assert SIR in said2 and MADAM not in said2


def test_the_opening_and_the_listening_sounds_carry_the_fixed_title_from_the_first_line() -> None:
    plain = call_opening("te", business="Stack19", assistant="Bhavani", training={}, say_ai=False)
    for choice, title in (("sir", SIR), ("madam", MADAM)):
        got = call_opening("te", business="Stack19", assistant="Bhavani", training={"caller_address": choice}, say_ai=False)
        assert got != plain and f"నమస్కారం {title}" in got and "నమస్కారం అండీ" not in got, choice
        assert any(title in w for w in backchannel.words_of("te", title=title)) and all("ండీ" in w or title in w for w in backchannel.words_of("te", title=title))
    assert "నమస్కారం అండీ" in call_opening("te", business="Stack19", assistant="Bhavani", training={"caller_address": "andi_only"}, say_ai=False)
    assert call_opening("en", business="Stack19", assistant="Bhavani", training={"caller_address": "sir"}, say_ai=False) == call_opening("en", business="Stack19", assistant="Bhavani", training={}, say_ai=False)


def test_how_i_speak_and_the_stored_document_take_all_four_values_and_the_list_reads_them_back() -> None:
    from app.talk_training.models import TalkTraining

    for value in ("when_clear", "andi_only", "sir", "madam"):
        assert TalkTraining(caller_address=value).caller_address == value
    with pytest.raises(ValueError):
        TalkTraining(caller_address="boss")  # type: ignore[arg-type]
    from app.conversation.voice_options import saved_for

    for choice, expected in (("andi_only", "andi"), ("sir", "sir"), ("madam", "madam"), (None, "auto")):
        got = saved_for({"voice_options": {"te": {"voice_id": "te-bhavani", "speed": 1.1}}, "caller_address": choice}, {"te": "te-bhavani"})
        assert got["te"][1].address == expected, choice


def test_the_sample_says_the_fixed_title_in_the_opening_and_the_lines() -> None:
    from app.conversation.voice_options import script_for

    lines = [x.text for x in script_for("te", "friendly", "madam", "నమస్కారం అండీ, నేను Stack19 నుంచి Bhavani ని.") if x.spoken]
    assert lines[0].startswith("నమస్కారం మేడం") and all(MADAM in t for t in lines[:-1]) and not any(SIR in t for t in lines)
    assert lines[-1] == "సరే అండి, thank you.", "the closing never carries a title (owner, 21 Dec 2026)"


def test_saving_a_fixed_title_through_the_picker_round_trips_and_the_error_is_gone() -> None:
    client, _repo, _log, training = world()
    options = {"address": "sir", "speed": 1.1}
    heard = client.post(f"{BASE}/voices/options-preview", json={"language": "te", "voice_id": "te-bhavani", **options}, headers=auth("a_owner")).json()["preview_id"]
    ok = client.put(f"{BASE}/voices", json={"language": "te", "voice_id": "te-bhavani", "options": options, "heard": heard}, headers=auth("a_owner"))
    assert ok.status_code == 200 and training.rows[TENANT_A.id]["doc"]["caller_address"] == "sir"
    bhavani: Any = next(v for v in ok.json()["languages"][0]["voices"] if v["id"] == "te-bhavani")
    assert bhavani["saved_options"] == {"speed": 1.1, "address": "sir"}
    c, _ = make_client()
    assert c is not None
