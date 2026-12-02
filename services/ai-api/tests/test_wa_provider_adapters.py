"""Interakt and AiSensy adapters (docs/contracts/wa-provider-connectors.md): requests in the documented shape, closed error words, no secret in a repr, the Interakt signature and event parser. No network: a fake transport answers."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

import httpx
import pytest

from app.outbound_http import GuardedHttp
from app.wa_providers import aisensy, interakt
from app.wa_providers.errors import ProviderError
from app.webhooks_out import ssrf

PUBLIC = lambda host, port: ["93.184.216.34"]  # noqa: E731 - a public address (example.com's); nothing is sent: a fake transport answers


def http(handler: Any) -> GuardedHttp:
    return GuardedHttp(resolver=PUBLIC, transport=httpx.MockTransport(handler))


class Seen:
    def __init__(self, status: int = 200, body: Any = None, headers: dict[str, str] | None = None) -> None:
        self.status, self.body, self.headers, self.requests = status, body, headers or {}, []  # type: ignore[var-annotated]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status, json=self.body if self.body is not None else {}, headers=self.headers)


def test_interakt_sends_a_template_in_the_documented_shape_and_returns_its_message_id() -> None:
    seen = Seen(200, {"result": True, "message": "Message created successfully", "id": "6c2d7175"})
    client = interakt.InteraktClient("KEY123", http(seen))
    assert client.send_template("+919848012345", "visit_confirm", "en", ["Ravi", "Tue 10 am"], "msg-1") == "6c2d7175"
    req = seen.requests[0]
    assert req.url.path == "/v1/public/message/" and req.headers["authorization"] == "Basic KEY123" and req.headers["host"] == "api.interakt.ai"
    body = json.loads(req.content)
    assert body == {"fullPhoneNumber": "919848012345", "callbackData": "msg-1", "type": "Template", "template": {"name": "visit_confirm", "languageCode": "en", "bodyValues": ["Ravi", "Tue 10 am"]}}
    assert "KEY123" not in repr(client)


@pytest.mark.parametrize("status,word", [(401, "credentials_rejected"), (403, "credentials_rejected"), (429, "rate_limited"), (400, "invalid_request"), (404, "invalid_request"), (500, "unavailable")])
def test_interakt_errors_are_closed_words(status: int, word: str) -> None:
    client = interakt.InteraktClient("KEY", http(Seen(status, {}, {"retry-after": "7"} if status == 429 else None)))
    with pytest.raises(ProviderError) as exc:
        client.send_template("+919848012345", "t", "en", [], "m")
    assert exc.value.code == word and (exc.value.retry_after_s == 7) == (status == 429)


def test_interakt_refuses_odd_input_before_any_request_and_a_result_false_is_not_a_send() -> None:
    seen = Seen(200, {"result": False, "message": "no"})
    client = interakt.InteraktClient("KEY", http(seen))
    for args in (("9848012345", "t", "en", [], "m"), ("+919848012345", "Bad Name", "en", [], "m"), ("+919848012345", "t", "english", [], "m"), ("+919848012345", "t", "en", ["x"] * 11, "m"), ("+919848012345", "t", "en", [], "m" * 201)):
        with pytest.raises(ProviderError) as exc:
            client.send_template(*args)
        assert exc.value.code == "invalid_request"
    assert not seen.requests
    with pytest.raises(ProviderError):
        client.send_template("+919848012345", "t", "en", [], "m")
    with pytest.raises(ProviderError):
        interakt.InteraktClient("bad key with spaces")


def test_interakt_never_calls_a_host_that_is_not_theirs() -> None:
    seen = Seen(200, {"result": True, "id": "x"})
    c = http(seen)
    assert c.request("POST", "https://evil.example/x", allowed_host=lambda h: h == interakt.HOST).error == "host" and not seen.requests


def sign(raw: bytes, secret: str = "examplekey") -> dict[str, str]:  # noqa: S107 - the example secret of Interakt's own documentation
    return {"interakt-signature": "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()}


def test_the_interakt_signature_is_the_documented_one() -> None:
    raw = b'{"foo":1,"bar":2}'
    assert sign(raw)["interakt-signature"] == "sha256=b84783d10ede5bd6ed771e8b16fbe5a7093340159d6e49ec4248350b6ec2c7b4", "the example in Interakt's own documentation"
    interakt.verify_signature(sign(raw), raw, "examplekey")
    for headers, body, secret in ((sign(raw), raw + b" ", "examplekey"), (sign(raw, "other"), raw, "examplekey"), ({}, raw, "examplekey"), ({"interakt-signature": "sha256="}, raw, "examplekey"), (sign(raw), raw, "")):
        with pytest.raises(interakt.SignatureRejected):
            interakt.verify_signature(headers, body, secret)


def test_interakt_events_are_read_into_one_small_shape() -> None:
    incoming = json.dumps({"version": "1.0", "type": "message_received", "data": {"customer": {"id": "c", "channel_phone_number": "917003705584", "traits": {"whatsapp_opted_in": False}}, "message": {"id": "m1", "message_content_type": "Text", "message": "Thank you"}}}).encode()
    e = interakt.parse_event(incoming)
    assert e == interakt.Event("incoming", "m1", "917003705584", "Thank you", None, None, False)
    status = json.dumps({"type": "message_api_failed", "data": {"customer": {"channel_phone_number": "919831"}, "message": {"id": "m2", "channel_error_code": "1013", "meta_data": {"source_data": {"callback_data": "msg-1"}}}}}).encode()
    f = interakt.parse_event(status)
    assert f is not None and (f.kind, f.message_id, f.callback_data, f.failure_code, f.phone) == ("failed", "m2", "msg-1", "1013", None), "a number that is too short is not taken"
    for ok, kind in (("message_api_sent", "sent"), ("message_api_delivered", "delivered"), ("message_api_read", "read"), ("message_api_clicked", "clicked")):
        got = interakt.parse_event(json.dumps({"type": ok, "data": {"message": {"id": "m"}}}).encode())
        assert got is not None and got.kind == kind
    assert interakt.parse_event(json.dumps({"type": "message_template_status_update", "data": {"message_template_id": 12345678}}).encode()) == interakt.Event("template_status", "12345678")
    for odd in (b"not json", b"[1]", json.dumps({"type": "account_alerts"}).encode(), json.dumps({"type": "message_received", "data": {"message": {}}}).encode(), json.dumps({"type": "message_received", "data": "x"}).encode()):
        assert interakt.parse_event(odd) is None


def test_aisensy_sends_through_a_live_api_campaign_and_returns_nothing() -> None:
    seen = Seen(200, {"success": True})
    client = aisensy.AiSensyClient("AKEY", http(seen))
    assert client.send_campaign("+919848012345", "visit_confirm", "Ravi", ["Tue 10 am"]) is None  # type: ignore[func-returns-value]
    req = seen.requests[0]
    body = json.loads(req.content)
    assert req.url.path == "/campaign/t1/api/v2" and req.headers["host"] == "backend.aisensy.com"
    assert body["apiKey"] == "AKEY" and body["campaignName"] == "visit_confirm" and body["destination"] == "+919848012345" and body["userName"] == "Ravi" and body["templateParams"] == ["Tue 10 am"]
    assert "AKEY" not in repr(client)


@pytest.mark.parametrize("status,word", [(401, "credentials_rejected"), (429, "rate_limited"), (400, "template_not_ready"), (404, "template_not_ready"), (503, "unavailable")])
def test_aisensy_errors_are_closed_words(status: int, word: str) -> None:
    with pytest.raises(ProviderError) as exc:
        aisensy.AiSensyClient("K", http(Seen(status, {}))).send_campaign("+919848012345", "c", "Ravi", [])
    assert exc.value.code == word


def test_aisensy_refuses_odd_input_before_any_request() -> None:
    seen = Seen()
    client = aisensy.AiSensyClient("K", http(seen))
    for args in (("9848012345", "c", "Ravi", []), ("+919848012345", "bad/name", "Ravi", []), ("+919848012345", "c", "  ", []), ("+919848012345", "c", "Ravi", ["x"] * 11)):
        with pytest.raises(ProviderError) as exc:
            client.send_campaign(*args)
        assert exc.value.code == "invalid_request"
    assert not seen.requests


def test_the_private_address_guard_still_applies_to_the_providers() -> None:
    c = GuardedHttp(resolver=lambda h, p: ["10.0.0.5"], transport=httpx.MockTransport(Seen()))
    with pytest.raises(ProviderError) as exc:
        interakt.InteraktClient("K", c).send_template("+919848012345", "t", "en", [], "m")
    assert exc.value.code == "unavailable"
    assert ssrf  # imported for the resolver type
