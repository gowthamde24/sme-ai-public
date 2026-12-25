"""Connecting a new WhatsApp number registers it with Meta (21 Dec 2026). Without that call Meta delivers nothing and refuses every message, while the screen said "connected". Fake Graph and fake secret
store only, no network."""

# ruff: noqa: E501

from __future__ import annotations

import json
import logging
from typing import Any

import pytest

from app.whatsapp.register import PIN_KIND
from app.workspace_secrets import SecretStoreError
from tests.fakes import TENANT_A
from tests.test_wa_embedded_signup import (  # noqa: F401 - the connected-signup fixture
    BODY,
    PNID,
    WABA,
    w,
)
from tests.test_whatsapp_routes import T, World

NAME = f"sme-ws-{TENANT_A.id}-conn-whatsapp-pin"


def connect(world: World, **extra: Any) -> Any:
    return world.call("POST", T + "/whatsapp/connect", "a_owner", {**BODY, **extra})


def pin_of(world: World) -> str:
    raw = world.secrets.access(NAME)
    assert raw is not None
    return str(json.loads(raw)["pin"])


def test_a_new_number_is_registered_and_its_pin_is_only_in_the_secret_store(w: World, caplog: pytest.LogCaptureFixture) -> None:  # noqa: F811
    with caplog.at_level(logging.DEBUG):
        r = connect(w)
    assert r.status_code == 200 and r.json()["connected"] is True
    pin = pin_of(w)
    assert len(pin) == 6 and pin.isdigit() and w.graph.pins == {PNID: pin}
    assert PIN_KIND == "whatsapp_pin" and pin not in r.text and pin not in caplog.text and pin not in json.dumps(w.repo.account, default=str)
    assert pin not in repr(w.runtime)


def test_the_same_pin_is_used_again(w: World) -> None:  # noqa: F811
    connect(w)
    first = pin_of(w)
    assert connect(w).status_code == 200, "the fake refuses a second PIN, as Meta does"
    assert pin_of(w) == first and len(w.secrets.secrets[NAME]) == 1


def test_a_number_that_is_already_live_is_not_registered_again(w: World) -> None:  # noqa: F811
    w.graph.pins[PNID] = "somebody else's"
    w.graph.phones[PNID] |= {"status": "CONNECTED", "platform_type": "CLOUD_API"}
    assert connect(w).status_code == 200
    assert w.secrets.secrets == {}, "no PIN is made for it either"


@pytest.mark.parametrize("state", [{"status": "PENDING", "platform_type": "CLOUD_API"}, {"status": "CONNECTED", "platform_type": "NOT_APPLICABLE"}, {}])
def test_any_other_state_is_registered(w: World, state: dict[str, str]) -> None:  # noqa: F811
    w.graph.phones[PNID] |= state
    assert connect(w).status_code == 200 and PNID in w.graph.pins


@pytest.mark.parametrize("extra", [{"coexistence": True}, {"is_on_biz_app": True}])
def test_a_number_that_stays_in_the_phone_app_is_not_registered(w: World, extra: dict[str, bool]) -> None:  # noqa: F811
    assert connect(w, **extra).status_code == 200
    assert w.graph.pins == {} and w.secrets.secrets == {}


def test_meta_saying_the_number_is_in_the_phone_app_is_enough(w: World) -> None:  # noqa: F811
    """The browser may not have passed it on: registering such a number would fail, and taking it as an ordinary one would let the assistant answer over the shop."""
    w.graph.phones[PNID] |= {"is_on_biz_app": True, "platform_type": "CLOUD_API"}
    assert connect(w).status_code == 200
    assert w.graph.pins == {} and w.repo.account is not None and w.repo.account["coexistence"] is True
    w.repo.account = None
    object.__setattr__(w.runtime, "coexistence", False)
    assert connect(w).json()["error"]["code"] == "whatsapp_coexistence_off" and w.repo.account is None


def test_an_unfinished_link_with_the_phone_app_is_not_connected(w: World) -> None:  # noqa: F811
    w.repo.account = None
    w.graph.phones[PNID] |= {"is_on_biz_app": True, "platform_type": "ON_PREMISE", "status": "DISCONNECTED"}
    assert connect(w).json()["error"]["code"] == "whatsapp_no_access"
    assert w.repo.account is None and w.graph.pins == {} and WABA not in w.graph.subscribed


@pytest.mark.parametrize(
    ("status", "code", "answer", "word"),
    [
        (400, 133005, 409, "whatsapp_number_pin"),
        (400, 133006, 409, "whatsapp_no_access"),
        (400, 133008, 409, "whatsapp_number_wait"),
        (400, 133009, 409, "whatsapp_number_wait"),
        (400, 133015, 409, "whatsapp_number_wait"),
        (400, 133016, 409, "whatsapp_number_wait"),
        (400, 100, 502, "whatsapp_connect_refused"),
        (503, 133004, 502, "whatsapp_connect_refused"),
    ],
)
def test_a_number_meta_does_not_take_is_never_connected(w: World, status: int, code: int, answer: int, word: str) -> None:  # noqa: F811
    w.repo.account = None
    w.graph.register_answers.append((status, code))
    r = connect(w)
    assert r.status_code == answer and r.json()["error"]["code"] == word
    assert w.repo.account is None and WABA not in w.graph.subscribed and pin_of(w) not in r.text
    assert connect(w).status_code == 200, "trying again uses the PIN that was kept"


def test_nothing_is_asked_of_meta_when_the_pin_cannot_be_kept(w: World, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    w.repo.account = None

    def refuse(*a: object, **k: object) -> None:
        raise SecretStoreError("write_refused")

    monkeypatch.setattr(w.secrets, "put", refuse)
    assert connect(w).json()["error"]["code"] == "whatsapp_unavailable"
    monkeypatch.undo()
    monkeypatch.setattr(w.secrets, "access", refuse)   # a store that cannot be read is not "no PIN yet"
    assert connect(w).json()["error"]["code"] == "whatsapp_unavailable"
    object.__setattr__(w.runtime, "vault", None)
    assert connect(w).json()["error"]["code"] == "whatsapp_unavailable"
    assert w.graph.pins == {} and w.repo.account is None and WABA not in w.graph.subscribed
