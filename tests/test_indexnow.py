"""IndexNow verification file and the ping_indexnow submission script."""
from __future__ import annotations

import importlib.util
import io
import json
import urllib.error
from pathlib import Path

import pytest

from app.seo import DEFAULT_INDEXNOW_KEY, PUBLIC_ROUTES, canonical_url, indexnow_key
from tests.helpers import client

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://optionscoach.ai"


def _load_ping():
    spec = importlib.util.spec_from_file_location("ping_indexnow", ROOT / "scripts" / "ping_indexnow.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


ping = _load_ping()


def _client(tmp_path, **overrides):
    settings = {"public_base_url": ORIGIN, **overrides}
    c, _ = client(tmp_path, settings_overrides=settings)
    return c


class _FakeResponse:
    def __init__(self, status: int, body: bytes = b""):
        self.status = status
        self._body = body

    def read(self) -> bytes:
        return self._body

    def getcode(self) -> int:
        return self.status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_indexnow_key_is_32_char_lowercase_hex():
    key = indexnow_key()
    assert key == DEFAULT_INDEXNOW_KEY
    assert len(key) == 32
    assert key == key.lower()
    int(key, 16)


def test_indexnow_key_file_get_and_head_return_exact_plain_key(tmp_path):
    c = _client(tmp_path)
    key = indexnow_key()
    path = f"/{key}.txt"
    get = c.get(path)
    assert get.status_code == 200
    assert get.headers["content-type"] == "text/plain; charset=utf-8"
    assert get.content == key.encode("utf-8")
    assert get.text == key
    head = c.head(path)
    assert head.status_code == 200
    assert head.headers["content-type"] == "text/plain; charset=utf-8"
    # HTTP HEAD omits the body; Content-Length still matches the exact key.
    assert head.headers["content-length"] == str(len(key))
    assert head.content in (b"", key.encode("utf-8"))
    if head.content:
        assert head.content == key.encode("utf-8")


def test_indexnow_key_file_is_excluded_from_sitemap(tmp_path):
    c = _client(tmp_path)
    sitemap = c.get("/sitemap.xml")
    assert sitemap.status_code == 200
    key = indexnow_key()
    assert f"{key}.txt" not in sitemap.text
    assert f"/{key}" not in sitemap.text
    robots = c.get("/robots.txt")
    assert robots.status_code == 200
    assert robots.text.startswith("User-agent:")


def test_indexnow_key_env_override_is_served(tmp_path, monkeypatch):
    override = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
    monkeypatch.setenv("INDEXNOW_KEY", override)
    c = _client(tmp_path)
    r = c.get(f"/{override}.txt")
    assert r.status_code == 200
    assert r.content == override.encode("utf-8")
    assert c.get(f"/{DEFAULT_INDEXNOW_KEY}.txt").status_code == 404


def test_unknown_txt_is_not_treated_as_the_indexnow_key(tmp_path):
    c = _client(tmp_path)
    r = c.get("/not-the-indexnow-key.txt")
    assert r.status_code == 404
    assert r.text != indexnow_key()


def test_build_payload_uses_host_key_location_and_url_list():
    urls = [canonical_url(ORIGIN, route) for route in PUBLIC_ROUTES]
    payload = ping.build_payload(base_url=ORIGIN + "/", key=DEFAULT_INDEXNOW_KEY, urls=urls)
    assert payload == {
        "host": "optionscoach.ai",
        "key": DEFAULT_INDEXNOW_KEY,
        "keyLocation": f"{ORIGIN}/{DEFAULT_INDEXNOW_KEY}.txt",
        "urlList": urls,
    }


def test_parse_sitemap_locs_reads_namespaced_and_plain_loc_tags():
    namespaced = """<?xml version="1.0" encoding="UTF-8"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <url><loc>https://optionscoach.ai/</loc></url>
      <url><loc>https://optionscoach.ai/finder</loc></url>
    </urlset>
    """
    plain = "<urlset><url><loc> https://optionscoach.ai/chain </loc></url></urlset>"
    assert ping.parse_sitemap_locs(namespaced) == [
        "https://optionscoach.ai/",
        "https://optionscoach.ai/finder",
    ]
    assert ping.parse_sitemap_locs(plain) == ["https://optionscoach.ai/chain"]


def test_from_routes_dry_run_prints_payload_without_posting(capsys, monkeypatch):
    def boom(*_args, **_kwargs):
        raise AssertionError("dry-run must not open a network connection")

    monkeypatch.setattr(ping.urllib.request, "urlopen", boom)
    code = ping.main(["--from-routes", "--dry-run", "--base-url", ORIGIN, "--key", DEFAULT_INDEXNOW_KEY])
    assert code == 0
    out = capsys.readouterr().out
    payload = json.loads(out[: out.rfind("}") + 1])
    assert payload["host"] == "optionscoach.ai"
    assert payload["key"] == DEFAULT_INDEXNOW_KEY
    assert payload["keyLocation"] == f"{ORIGIN}/{DEFAULT_INDEXNOW_KEY}.txt"
    assert payload["urlList"] == [canonical_url(ORIGIN, route) for route in PUBLIC_ROUTES]
    assert f"{len(PUBLIC_ROUTES)} URL(s)" in out


def test_sitemap_mode_parses_fetched_locs(monkeypatch):
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        "<url><loc>https://optionscoach.ai/</loc></url>"
        "<url><loc>https://optionscoach.ai/screener</loc></url>"
        "</urlset>"
    )

    def fake_urlopen(request, timeout=30):
        assert request.full_url == f"{ORIGIN}/sitemap.xml"
        return _FakeResponse(200, xml.encode("utf-8"))

    urls = ping.fetch_sitemap_urls(ORIGIN, urlopen=fake_urlopen)
    assert urls == ["https://optionscoach.ai/", "https://optionscoach.ai/screener"]


def test_submit_payload_accepts_2xx_and_rejects_non_2xx():
    payload = ping.build_payload(
        base_url=ORIGIN,
        key=DEFAULT_INDEXNOW_KEY,
        urls=["https://optionscoach.ai/"],
    )
    seen = {}

    def ok(request, timeout=30):
        seen["url"] = request.full_url
        seen["method"] = request.get_method()
        seen["body"] = json.loads(request.data.decode("utf-8"))
        seen["content_type"] = request.headers["Content-type"]
        return _FakeResponse(200)

    assert ping.submit_payload(payload, urlopen=ok) == 200
    assert seen["url"] == ping.INDEXNOW_ENDPOINT
    assert seen["method"] == "POST"
    assert seen["body"] == payload
    assert "application/json" in seen["content_type"]

    def accepted(request, timeout=30):
        return _FakeResponse(202)

    assert ping.submit_payload(payload, urlopen=accepted) == 202

    def forbidden(request, timeout=30):
        raise urllib.error.HTTPError(
            ping.INDEXNOW_ENDPOINT, 403, "Forbidden", hdrs=None, fp=io.BytesIO(b"")
        )

    with pytest.raises(RuntimeError, match="HTTP 403"):
        ping.submit_payload(payload, urlopen=forbidden)


def test_main_mocked_submit_success_and_error_exit(monkeypatch, capsys):
    def ok(request, timeout=30):
        if request.full_url.endswith("/sitemap.xml"):
            raise AssertionError("explicit URLs should not fetch the sitemap")
        return _FakeResponse(200)

    code = ping.main(
        ["https://optionscoach.ai/finder", "--base-url", ORIGIN, "--key", DEFAULT_INDEXNOW_KEY],
        urlopen=ok,
    )
    assert code == 0
    assert "IndexNow HTTP 200" in capsys.readouterr().out

    def fail(request, timeout=30):
        return _FakeResponse(500)

    code = ping.main(
        ["https://optionscoach.ai/finder", "--base-url", ORIGIN, "--key", DEFAULT_INDEXNOW_KEY],
        urlopen=fail,
    )
    assert code == 1
    err = capsys.readouterr().err
    assert "HTTP 500" in err
