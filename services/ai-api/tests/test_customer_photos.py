"""The photos customers send on WhatsApp (29 Dec 2026, docs/contracts/customer-photos.md): what the webhook notes, how the worker fetches, checks and stores a picture, and what the chat answers. The database
rules are pgTAP 524. Every number, id and picture is made up."""

# ruff: noqa: E501

from __future__ import annotations

import io
import sys
import time
import uuid
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from PIL import Image, ImageChops

from app.catalogue import images
from app.catalogue.errors import PhotoRejectedError
from app.catalogue.photo_child import PhotoNotNowError, process_in_child
from app.config import Settings
from app.tenancy.repository import TokenRejected, UpstreamError
from app.whatsapp import payloads, routes, webhook
from app.whatsapp.customer_photos import (
    BUCKET,
    CustomerPhotos,
    MediaSource,
    NotNowError,
    build_customer_photos,
    checked_url,
    paths,
    photo_storage,
)
from app.whatsapp.ingest import WhatsAppIngest
from tests.catalogue_fakes import FakeStorage
from tests.fakes import TENANT_A, auth, make_client
from tests.test_whatsapp_routes import LEAD, World
from tests.test_whatsapp_units import PNI, RING, Session
from tests.whatsapp_fakes import FakeWhatsAppRepo

MEDIA = "1234567890123456"
WS, PHOTO, FILE = str(TENANT_A.id), "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
STORED = {"outcome": "stored", "tenant_id": WS, "enquiry_id": PHOTO, "lead_id": LEAD}
ADDRESS = "https://lookaside.fbsbx.com/whatsapp_business/attachments/?mid=1&hash=x"


def picture(kind: str = "JPEG", size: tuple[int, int] = (1600, 1200), exif: bool = False) -> bytes:
    out = io.BytesIO()
    extra: dict[str, Any] = {}
    if exif:
        data = Image.Exif()
        data[0x010F] = "SecretCamera"
        data.get_ifd(0x8825)[2] = (17.0, 23.0, 1.0)   # a place
        extra["exif"] = data
    Image.new("RGB", size, (180, 30, 60)).save(out, kind, **extra)
    return out.getvalue()


# ------------------------------------------------------------------------------------------------------------------------ the webhook
def _photo(media_id: Any = MEDIA, kind: str = "image", text: str | None = None) -> dict[str, Any]:
    payload = payloads.inbound(PNI, "919876543210", "wamid.1", text=text, kind=kind)
    payload["entry"][0]["changes"][0]["value"]["messages"][0][kind] = {"id": media_id, "mime_type": "text/html"}
    return payload


def _handle(payload: dict[str, Any], *, on: bool = True, fails: bool = False, outcome: dict[str, Any] | None = None) -> tuple[Any, FakeWhatsAppRepo]:
    repo = FakeWhatsAppRepo()
    repo.photo_fails = fails
    repo.inbound_outcomes = [dict(outcome or STORED)]
    return WhatsAppIngest(repo, Session(), RING, customer_photos=on).handle(webhook.parse(payload)), repo


def test_a_photo_is_noted_after_the_message_is_stored() -> None:
    result, repo = _handle(_photo())
    assert result.stored == 1 and [c[0] for c in repo.calls] == ["ingest_inbound", "customer_photo"]
    assert repo.calls[1][1] == {"p_tenant_id": WS, "p_enquiry_id": PHOTO, "p_media_id": MEDIA} and set(repo.tokens) == {"channel-token"}


def test_the_photo_of_a_person_without_a_number_is_noted_too() -> None:
    payload = _photo()
    message = payload["entry"][0]["changes"][0]["value"]["messages"][0]
    del message["from"]
    message["from_user_id"] = "IN.12345678901234"
    _, repo = _handle(payload)
    assert [c[0] for c in repo.calls] == ["ingest_inbound_user", "customer_photo"]


def test_switched_off_nothing_is_noted() -> None:
    _, repo = _handle(_photo(), on=False)
    assert [c[0] for c in repo.calls] == ["ingest_inbound"]


@pytest.mark.parametrize("kind", ["audio", "video", "document", "sticker"])
def test_only_photos_are_noted(kind: str) -> None:
    _, repo = _handle(_photo(kind=kind))
    assert [c[0] for c in repo.calls] == ["ingest_inbound"]


@pytest.mark.parametrize("media_id", [None, 5, "", "../me", "123/../../me", "１２３４５６", "https://example.test/x.jpg", "1" * 41])
def test_an_id_that_is_not_a_number_is_no_photo(media_id: Any) -> None:
    result, repo = _handle(_photo(media_id))
    assert result.stored == 1 and [c[0] for c in repo.calls] == ["ingest_inbound"]


def test_a_photo_that_cannot_be_noted_never_loses_the_message() -> None:
    result, _ = _handle(_photo(), fails=True)
    assert result.stored == 1


@pytest.mark.parametrize("outcome", ["duplicate", "ignored_number", "unknown_account"])
def test_a_message_that_was_not_stored_now_has_no_photo_to_note(outcome: str) -> None:
    _, repo = _handle(_photo(), outcome={"outcome": outcome})
    assert [c[0] for c in repo.calls] == ["ingest_inbound"]


# ------------------------------------------------------------------------------------------------------------------------ the worker
class Rpc:
    def __init__(self, photos: int = 1, *, stored: bool = True, removals: list[dict[str, Any]] | None = None) -> None:
        self.photos, self.stored, self.due = photos, stored, removals or []
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.raises: dict[str, Exception] = {}

    def call(self, token: str, function: str, args: dict[str, Any]) -> Any:
        assert token == "worker-token"
        self.calls.append((function, args))
        if function in self.raises:
            raise self.raises[function]
        if function == "scheduler_customer_photos_claim":
            self.photos -= 1
            return [{"photo_id": PHOTO, "workspace_id": WS, "media_id": MEDIA, "token_ref": "shop_a", "phone_number_id": PNI, "file_id": FILE}] if self.photos >= 0 else []
        if function == "scheduler_customer_photo_removals":
            return self.due
        return self.stored if function == "scheduler_customer_photo_stored" else None

    def names(self) -> list[str]:
        return [c[0].removeprefix("scheduler_customer_photo_") for c in self.calls if "claim" not in c[0] and "removals" not in c[0]]


class Meta:
    def __init__(self, data: bytes = b"", *, address: str = ADDRESS, first: int = 200, second: httpx.Response | None = None) -> None:
        self.data, self.address, self.first, self.second = data, address, first, second
        self.seen: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(request)
        assert request.headers["Authorization"] == "Bearer shop-token"
        if request.url.host == "graph.example.test":
            return httpx.Response(self.first, json={"url": self.address, "mime_type": "text/html", "file_size": 3})
        return self.second or httpx.Response(200, content=self.data, headers={"Content-Type": "text/html"})


def worker(rpc: Rpc, meta: Meta, storage: FakeStorage | None = None, tokens: dict[str, str] | None = None) -> tuple[CustomerPhotos, FakeStorage]:
    store = storage or FakeStorage()
    # the client would follow a redirect: the code must not let it
    source = MediaSource("https://graph.example.test", "v25.0", client=httpx.Client(transport=httpx.MockTransport(meta), follow_redirects=True))
    return CustomerPhotos(rpc, store, source, {"shop_a": "shop-token"} if tokens is None else tokens), store   # type: ignore[arg-type]


@pytest.mark.parametrize("kind", ["JPEG", "PNG", "WEBP"])
def test_a_photo_is_fetched_cleaned_and_stored_in_two_sizes(kind: str) -> None:
    meta, rpc = Meta(picture(kind, exif=True)), Rpc()
    photos, store = worker(rpc, meta)
    photos.run("worker-token")
    assert [r.url.path for r in meta.seen] == [f"/v25.0/{MEDIA}", "/whatsapp_business/attachments/"] and meta.seen[0].url.params["phone_number_id"] == PNI
    large, small = paths(WS, FILE)
    assert set(store.objects) == {(BUCKET, large), (BUCKET, small)} and {c[3][1] for c in store.calls} == {"image/jpeg"}
    for path, side in ((large, 1280), (small, 320)):
        data = store.objects[(BUCKET, path)]
        with Image.open(io.BytesIO(data)) as image:
            assert image.format == "JPEG" and max(image.size) == side and not image.getexif()
        assert b"SecretCamera" not in data
    assert rpc.names() == ["stored"] and rpc.calls[-2][1] == {"p_photo_id": PHOTO, "p_file_id": FILE, "p_width": 1280, "p_height": 960}


@pytest.mark.parametrize(("data", "word"), [(b"<html><script>alert(1)</script>", "unreadable"), (b"%PDF-1.7 x", "unreadable"), (b"", "unreadable"), (b"\xff\xd8" + b"0" * images.MAX_UPLOAD_BYTES, "too_large")])
def test_what_is_no_photo_is_never_stored_and_not_tried_again(data: bytes, word: str, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    rpc = Rpc()
    photos, store = worker(rpc, Meta(data))
    photos.run("worker-token")
    assert store.objects == {} and rpc.names() == ["failed"] and rpc.calls[-2][1]["p_final"] is True
    assert f"refused_{word}=1" in caplog.text


def test_a_gif_is_refused_by_its_bytes() -> None:
    rpc = Rpc()
    photos, store = worker(rpc, Meta(picture("GIF")))
    photos.run("worker-token")
    assert store.objects == {} and rpc.calls[-2][1]["p_final"] is True


@pytest.mark.parametrize("address", [
    "http://lookaside.fbsbx.com/x", "https://169.254.169.254/latest/meta-data", "https://localhost/x", "https://lookaside.fbsbx.com.example.test/x", "https://example.test/?lookaside.fbsbx.com",
    "https://lookaside.fbsbx.com@example.test/x", "https://user@lookaside.fbsbx.com/x", "https://lookaside.fbsbx.com:8443/x", "file:///etc/passwd", "", "https://"])   # fmt: skip
def test_an_address_that_is_not_metas_media_host_is_not_opened(address: str) -> None:
    with pytest.raises(NotNowError):
        checked_url(address)
    meta, rpc = Meta(picture(), address=address), Rpc()
    photos, store = worker(rpc, meta)
    photos.run("worker-token")
    assert len(meta.seen) == 1 and store.objects == {} and rpc.names() == ["failed"] and rpc.calls[-2][1]["p_final"] is False


def test_a_redirect_is_not_followed() -> None:
    meta, rpc = Meta(second=httpx.Response(302, headers={"Location": "https://example.test/steal"})), Rpc()
    photos, store = worker(rpc, meta)
    photos.run("worker-token")
    assert [r.url.host for r in meta.seen] == ["graph.example.test", "lookaside.fbsbx.com"] and store.objects == {} and rpc.names() == ["failed"]


@pytest.mark.parametrize("meta", [Meta(first=404), Meta(first=401), Meta(first=500), Meta(second=httpx.Response(404))])
def test_when_meta_does_not_hand_it_out_it_is_tried_later(meta: Meta) -> None:
    rpc = Rpc()
    photos, store = worker(rpc, meta)
    photos.run("worker-token")
    assert store.objects == {} and rpc.names() == ["failed"] and rpc.calls[-2][1]["p_final"] is False


def test_without_the_shops_token_meta_is_not_asked() -> None:
    meta, rpc = Meta(picture()), Rpc()
    photos, _ = worker(rpc, meta, tokens={})
    photos.run("worker-token")
    assert meta.seen == [] and rpc.names() == ["failed"]


def test_a_photo_of_a_person_erased_meanwhile_goes_out_again() -> None:
    rpc = Rpc(stored=False)
    photos, _ = worker(rpc, Meta(picture()))
    photos.run("worker-token")
    assert rpc.names() == ["stored", "failed"], "failed puts the two files down for removal now"


def test_one_photo_that_meta_does_not_give_does_not_stop_the_next_and_a_pass_has_an_end() -> None:
    rpc = Rpc(photos=50)
    photos, _ = worker(rpc, Meta(first=404))
    photos.run("worker-token")
    assert rpc.names() == ["failed"] * 10 and all(c[1]["p_uploading"] is False for c in rpc.calls if c[0].endswith("photo_failed"))


@pytest.mark.parametrize("good", [0, 1])
def test_an_upload_that_fails_keeps_its_hour_and_ends_the_pass(good: int, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")

    class Down(FakeStorage):
        def upload(self, *a: Any) -> None:
            if len(self.calls) == good:   # the large one, or the small one after it
                raise UpstreamError("storage unreachable")
            super().upload(*a)

    rpc = Rpc(photos=50)
    photos, _ = worker(rpc, Meta(picture(size=(40, 40))), Down())
    photos.run("worker-token")
    assert rpc.names() == ["failed"] and rpc.calls[-1][1] == {"p_photo_id": PHOTO, "p_file_id": FILE, "p_final": False, "p_uploading": True}
    assert "storage_failed=1" in caplog.text


def test_the_pass_stops_when_its_time_is_over() -> None:
    clock = iter([0.0, 0.0, 5.0, 16.0])
    rpc = Rpc(photos=50)
    photos, _ = worker(rpc, Meta(picture(size=(40, 40))))
    photos._monotonic = lambda: next(clock)
    photos.run("worker-token")
    assert rpc.names() == ["stored", "stored"]


def test_files_are_removed_first_and_only_reported_when_they_are_gone() -> None:
    storage, (large, small) = FakeStorage(), paths(WS, FILE)
    storage.objects = {(BUCKET, large): b"x", (BUCKET, small): b"x"}
    rpc = Rpc(photos=0, removals=[{"file_id": FILE, "workspace_id": WS}])
    photos, _ = worker(rpc, Meta(), storage)
    photos.run("worker-token")
    assert storage.objects == {} and rpc.calls[1] == ("scheduler_customer_photo_removed", {"p_file_id": FILE, "p_done": True})

    class Refuses(FakeStorage):
        def remove_checked(self, *a: Any) -> bool:
            return False

    rpc = Rpc(photos=0, removals=[{"file_id": FILE, "workspace_id": WS}])
    worker(rpc, Meta(), Refuses())[0].run("worker-token")
    assert rpc.calls[1][1]["p_done"] is False


def _due(count: int) -> list[dict[str, Any]]:
    return [{"file_id": str(uuid.UUID(int=n)), "workspace_id": WS} for n in range(1, count + 1)]


@pytest.mark.parametrize("raises", [False, True])
def test_the_pass_ends_at_the_first_failure_of_storage(raises: bool) -> None:
    class Refuses(FakeStorage):
        def remove_checked(self, *a: Any) -> bool:
            self.calls.append(("remove", "", "", None))
            if len(self.calls) == 3:
                if raises:
                    raise UpstreamError("storage unreachable")
                return False
            return True

    rpc, meta, storage = Rpc(photos=5, removals=_due(50)), Meta(picture()), Refuses()
    worker(rpc, meta, storage)[0].run("worker-token")
    assert len(storage.calls) == 3 and [c[1]["p_done"] for c in rpc.calls[1:]] == [True, True, False]
    assert meta.seen == [], "no photo is claimed while storage is down"


def test_removing_has_a_time_limit() -> None:
    clock = iter([0.0, 4.0, 8.0, 12.0])
    storage = FakeStorage()
    rpc = Rpc(photos=0, removals=_due(50))
    photos, _ = worker(rpc, Meta(), storage)
    photos._source, photos._monotonic = None, lambda: next(clock)
    photos.run("worker-token")
    assert rpc.names() == ["removed"] * 3


def test_a_browser_keeps_a_photo_no_longer_than_its_link() -> None:
    seen: list[httpx.Request] = []
    storage = photo_storage("http://storage.example.test", "anon")
    assert storage._client.timeout.read == 8.0
    storage._client = httpx.Client(transport=httpx.MockTransport(lambda r: seen.append(r) or httpx.Response(200)))   # type: ignore[func-returns-value]
    storage.upload("t", BUCKET, paths(WS, FILE)[0], b"x", "image/jpeg")
    assert seen[0].headers["Cache-Control"] == "max-age=600"


def test_switched_off_the_worker_still_removes_and_fetches_nothing() -> None:
    rpc = Rpc(removals=[{"file_id": FILE, "workspace_id": WS}])
    settings = Settings(_env_file=None, api_env="development")   # type: ignore[call-arg]
    assert settings.customer_photos is False
    build_customer_photos(settings, "http://rest.example.test", "anon", FakeStorage(), rpc=rpc).run("worker-token")
    assert [c[0] for c in rpc.calls] == ["scheduler_customer_photo_removals", "scheduler_customer_photo_removed"]


def test_a_refused_sign_in_ends_the_pass_and_another_failure_of_the_removals_does_not() -> None:
    rpc = Rpc()
    rpc.raises["scheduler_customer_photo_removals"] = TokenRejected("401")
    with pytest.raises(TokenRejected):
        worker(rpc, Meta(picture()))[0].run("worker-token")
    rpc.raises["scheduler_customer_photo_removals"] = RuntimeError("down")
    worker(rpc, Meta(picture()))[0].run("worker-token")
    assert rpc.names() == ["stored"]


def test_the_log_holds_no_id_token_address_or_number(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("DEBUG", logger="app")
    worker(Rpc(), Meta(picture()))[0].run("worker-token")
    worker(Rpc(), Meta(picture(), address="https://example.test/secret-path?mid=9"))[0].run("worker-token")
    assert "customer photos: stored=1" in caplog.text
    for secret in (MEDIA, WS, PHOTO, FILE, PNI, "shop-token", "secret-path", "mid=", "shop_a"):
        assert secret not in caplog.text


# ------------------------------------------------------------------------------------------------------------------------ the decoder
def _with_scans(extra: int, size: tuple[int, int] = (4096, 4096)) -> bytes:
    """A progressive JPEG whose last scan is repeated, empty, `extra` times: small, and each one costs the decoder a pass over the whole picture."""
    out = io.BytesIO()
    Image.new("RGB", size, (90, 90, 90)).save(out, "JPEG", progressive=True)
    data = out.getvalue()
    at = data.rfind(b"\xff\xda")
    scan = data[at : at + 2 + int.from_bytes(data[at + 2 : at + 4])] + b"\x00" * 4
    return data[:-2] + scan * extra + data[-2:]


@pytest.mark.parametrize("read", [images.process_small, process_in_child, lambda d: images.process(d, "image/jpeg")])
def test_a_jpeg_with_thousands_of_scans_is_refused_at_once(read: Any) -> None:
    data = _with_scans(2000)
    started = time.monotonic()
    with pytest.raises(PhotoRejectedError) as refused:
        read(data)
    assert refused.value.code == "unreadable" and time.monotonic() - started < 1.0


def test_the_scans_are_counted_where_the_decoder_finds_them() -> None:
    plain = _with_scans(0, (64, 64))
    assert images._scans(plain, 0) == 1
    many = b"\xff\xda" * 60
    notes = b"\xff\xe1" + (len(many) + 2).to_bytes(2) + many
    images.check_file(plain[:2] + notes + plain[2:])   # inside the camera's notes
    images.check_file(plain + many)   # after the end: a phone's short film
    for hidden in (_with_scans(60, (64, 64)), _with_scans(60, (64, 64)).replace(b"\xff\xda", b"\xff\xff\xda"), _with_scans(60, (64, 64)).replace(b"\xff\xda", b"\xff\x02\xff\xff\xff\xda")):
        with pytest.raises(PhotoRejectedError):
            images.check_file(hidden)


@pytest.mark.parametrize("progressive", [False, True])
def test_a_phones_photo_is_made_as_the_catalogue_makes_it(progressive: bool) -> None:
    for size, orientation in (((4000, 3000), 6), ((3000, 4000), 1), ((900, 600), 3), ((1280, 720), 8)):
        exif = Image.Exif()
        exif[0x0112] = orientation
        source = Image.linear_gradient("L").resize(size)
        out = io.BytesIO()
        Image.merge("RGB", (source, source.transpose(Image.Transpose.ROTATE_90).resize(size), source)).save(out, "JPEG", exif=exif, progressive=progressive, comment=b"private note")
        small, usual = images.process_small(out.getvalue()), images.process(out.getvalue(), None)
        assert (small.width, small.height) == (usual.width, usual.height)
        for a, b in ((small.photo, usual.photo), (small.thumb, usual.thumb)):
            with Image.open(io.BytesIO(a)) as one, Image.open(io.BytesIO(b)) as other:
                assert one.size == other.size and max(high for _, high in ImageChops.difference(one, other).getextrema()) < 24
            assert b"private note" not in a and b"Exif" not in a


def test_transparency_becomes_white_and_a_grey_photo_is_taken() -> None:
    out = io.BytesIO()
    Image.new("RGBA", (200, 100), (255, 0, 0, 0)).save(out, "PNG")
    with Image.open(io.BytesIO(images.process_small(out.getvalue()).photo)) as image:
        assert min(image.getpixel((50, 50))) > 240   # type: ignore[type-var, arg-type]
    grey = io.BytesIO()
    Image.new("L", (200, 100), 90).save(grey, "JPEG")
    assert images.process_small(grey.getvalue()).width == 200


def test_what_would_cost_too_much_memory_is_refused() -> None:
    cmyk = io.BytesIO()
    Image.new("CMYK", (64, 64)).save(cmyk, "JPEG")
    for data, code in ((picture("JPEG", (65000, 250)), "too_big_pixels"), (picture("JPEG", (250, 4097)), "too_big_pixels"), (picture("PNG", (3000, 3000)), "too_big_pixels"), (cmyk.getvalue(), "unsupported_type")):
        with pytest.raises(PhotoRejectedError) as refused:
            images.process_small(data)
        assert refused.value.code == code
    assert images.process(picture("PNG", (3000, 3000)), None).width == 1280 and images.process(cmyk.getvalue(), None).width == 64, "the catalogue's own limits are the old ones"


def test_the_child_answers_like_the_function_and_gets_no_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    data = picture(exif=True)
    assert process_in_child(data) == images.process_small(data)
    for bad in (b"", b"<html>", picture("GIF")):
        with pytest.raises(PhotoRejectedError):
            process_in_child(bad)
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "shop-token")
    said = [sys.executable, "-c", "import os, json; print(json.dumps({'code': ','.join(sorted(k for k in os.environ if 'TOKEN' in k)) or 'none'}))"]
    with pytest.raises(PhotoRejectedError) as told:   # it saw no token
        process_in_child(data, command=said)
    assert told.value.code == "none"


def _child(code: str) -> list[str]:
    return [sys.executable, "-c", "import app.catalogue.photo_child as c\n" + code]


def test_a_picture_that_keeps_the_decoder_busy_ends_with_the_child() -> None:
    started = time.monotonic()
    with pytest.raises(PhotoRejectedError):   # the kernel's limit on its work
        process_in_child(b"x", command=_child("c.CPU_SECONDS = 1\nc._limits()\nwhile True: pass"), wall_seconds=30)
    with pytest.raises(PhotoNotNowError, match="slow_picture"):   # and ours on the clock
        process_in_child(b"x", command=_child("import time; time.sleep(60)"), wall_seconds=0.5)
    assert time.monotonic() - started < 20


@pytest.mark.skipif(sys.platform != "linux", reason="macOS does not keep an address-space limit")
def test_the_child_cannot_take_more_memory_than_its_limit() -> None:
    code = "c._limits()\ntry:\n    bytearray(500 * 1024 * 1024)\n    print('{\"code\": \"took_it\"}')\nexcept MemoryError:\n    print('{\"code\": \"refused\"}')"
    with pytest.raises(PhotoRejectedError) as told:
        process_in_child(b"x", command=_child(code))
    assert told.value.code == "refused"
    assert process_in_child(picture(size=(4096, 4096))).width == 1280, "and the largest photo we take fits under it"


# ------------------------------------------------------------------------------------------------------------------------ the chat
def _chat(monkeypatch: pytest.MonkeyPatch, *, on: bool = True) -> tuple[World, FakeStorage, Any]:
    monkeypatch.setattr(routes, "get_settings", lambda: SimpleNamespace(auto_reply_enabled=False, customer_photos=on))
    world, storage = World(), FakeStorage()
    ids = [str(uuid.UUID(int=n)) for n in range(1, 5)]
    world.repo.thread_items = [{"direction": "in", "id": i, "at": "2026-12-29T10:00:00+00:00", "text": "[image]", "channel": "whatsapp"} for i in ids] + [
        {"direction": "out", "id": str(uuid.UUID(int=9)), "at": "2026-12-29T09:00:00+00:00", "text": "Hello", "status": "sent", "photos": 0, "channel": "whatsapp"}]   # fmt: skip
    large, small = paths(WS, FILE)
    world.repo.photo_rows = [{"message_id": ids[0], "state": "stored", "width": 1280, "height": 960, "bucket": BUCKET, "path": large, "thumb_path": small}] + [
        {"message_id": i, "state": s, "width": None, "height": None} for i, s in zip(ids[1:], ("waiting", "expired"), strict=False)]   # fmt: skip
    client, _ = make_client(whatsapp=world.runtime, catalogue_storage=storage)
    return world, storage, client


def test_the_chat_shows_the_photo_with_short_lived_links_made_with_the_callers_own_token(monkeypatch: pytest.MonkeyPatch) -> None:
    world, storage, client = _chat(monkeypatch)
    for user in ("a_owner", "a_admin", "a_sales"):
        items = client.get(f"/v1/tenants/{WS}/conversations/{LEAD}", headers=auth(user)).json()["items"]
        photo = items[0]["customer_photo"]
        assert set(photo) == {"state", "thumb_url", "url", "width", "height"} and photo["state"] == "stored" and (photo["width"], photo["height"]) == (1280, 960)
        assert f"/object/sign/{BUCKET}/{WS}/{FILE}_t.jpg?token=" in photo["thumb_url"] and f"{FILE}.jpg?token=" in photo["url"]
        assert [i.get("customer_photo", {}).get("state") for i in items] == ["stored", "waiting", "expired", None, None]
        assert items[1]["customer_photo"]["url"] is None and "customer_photo" not in items[3]
        assert storage.calls[-1][1] == world.repo.tokens[-1], "read and signed with the same caller's token"
    assert set(storage.expires) == {600} and len(world.repo.calls[-1][1]) == 4, "only the customer's messages are asked for"
    before = len(world.repo.calls)
    assert client.get(f"/v1/tenants/{WS}/conversations/{LEAD}", headers=auth("a_viewer")).status_code == 403
    assert len(world.repo.calls) == before


def test_switched_off_the_chat_is_as_before(monkeypatch: pytest.MonkeyPatch) -> None:
    world, storage, client = _chat(monkeypatch, on=False)
    items = client.get(f"/v1/tenants/{WS}/conversations/{LEAD}", headers=auth("a_owner")).json()["items"]
    assert not any("customer_photo" in i for i in items) and storage.calls == [] and [c[0] for c in world.repo.calls] == ["conversation_thread"]


def test_photos_that_cannot_be_read_or_signed_never_break_the_chat(monkeypatch: pytest.MonkeyPatch) -> None:
    world, storage, client = _chat(monkeypatch)
    storage.fail_sign = True
    answer = client.get(f"/v1/tenants/{WS}/conversations/{LEAD}", headers=auth("a_owner"))
    assert answer.status_code == 200 and answer.json()["items"][0]["customer_photo"]["state"] == "gone"
    for item in world.repo.thread_items:
        item.pop("customer_photo", None)
    world.repo.photo_fails = True
    answer = client.get(f"/v1/tenants/{WS}/conversations/{LEAD}", headers=auth("a_owner"))
    assert answer.status_code == 200 and not any("customer_photo" in i for i in answer.json()["items"])
