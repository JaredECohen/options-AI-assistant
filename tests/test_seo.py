"""robots.txt, sitemap.xml, and per-route canonical HTML for public pages."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from app.seo import (
    _FALLBACK_HTML,
    PUBLIC_ROUTE_BY_PATH,
    PUBLIC_ROUTES,
    canonical_url,
    inject_route_metadata,
    normalize_public_base_url,
)
from tests.helpers import client

ORIGIN = "https://options.marketmosaic.ai"
NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}


def _client(tmp_path, **overrides):
    settings = {"public_base_url": ORIGIN, **overrides}
    c, _ = client(tmp_path, settings_overrides=settings)
    return c


def test_normalize_public_base_url_strips_slash_and_defaults():
    assert normalize_public_base_url("https://optionscoach.ai/") == "https://optionscoach.ai"
    assert normalize_public_base_url("  https://options.marketmosaic.ai  ") == "https://options.marketmosaic.ai"
    assert normalize_public_base_url("") == "http://localhost:8000"
    assert normalize_public_base_url(None) == "http://localhost:8000"


def test_robots_txt_uses_public_base_url_and_hides_private_paths(tmp_path):
    c = _client(tmp_path, public_base_url=ORIGIN + "/")
    r = c.get("/robots.txt")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/plain")
    body = r.text
    assert "User-agent: *" in body
    assert "Allow: /" in body
    assert "Disallow: /api/" in body
    assert "Disallow: /health" in body
    assert "Disallow: /ready" in body
    assert f"Sitemap: {ORIGIN}/sitemap.xml" in body
    assert ORIGIN + "//" not in body


def test_sitemap_lists_only_public_routes_on_the_configured_origin(tmp_path):
    c = _client(tmp_path, public_base_url="https://optionscoach.ai/")
    r = c.get("/sitemap.xml")
    assert r.status_code == 200
    assert "xml" in r.headers["content-type"]
    root = ET.fromstring(r.text)
    locs = [el.text for el in root.findall("sm:url/sm:loc", NS)]
    expected = [canonical_url("https://optionscoach.ai", route) for route in PUBLIC_ROUTES]
    assert locs == expected
    assert locs == [
        "https://optionscoach.ai/",
        "https://optionscoach.ai/finder",
        "https://optionscoach.ai/chain",
        "https://optionscoach.ai/builder",
        "https://optionscoach.ai/compare",
        "https://optionscoach.ai/analytics",
        "https://optionscoach.ai/screener",
        "https://optionscoach.ai/backtests",
    ]
    joined = " ".join(locs)
    assert "/api/" not in joined
    assert "/health" not in joined
    assert "/ready" not in joined
    assert "https://optionscoach.ai//" not in joined


@pytest.mark.parametrize("route", PUBLIC_ROUTES, ids=[route.path for route in PUBLIC_ROUTES])
def test_public_route_html_has_self_canonical_title_and_description(tmp_path, route):
    c = _client(tmp_path)
    r = c.get(route.path)
    assert r.status_code == 200, r.text
    assert "text/html" in r.headers["content-type"]
    html = r.text
    canonical = canonical_url(ORIGIN, route)
    assert f'<link rel="canonical" href="{canonical}" />' in html
    assert f"<title>{route.title}</title>" in html
    assert f'<meta name="description" content="{route.description}" />' in html
    assert '<meta name="robots" content="index,follow" />' in html
    # A non-home route must not claim the homepage URL.
    if route.path != "/":
        assert f'<link rel="canonical" href="{ORIGIN}/" />' not in html


def test_index_html_alias_canonicalizes_to_home(tmp_path):
    c = _client(tmp_path)
    r = c.get("/index.html")
    assert r.status_code == 200
    assert f'<link rel="canonical" href="{ORIGIN}/" />' in r.text
    coach = c.get("/coach")
    assert coach.status_code == 200
    assert f'<link rel="canonical" href="{ORIGIN}/" />' in coach.text


def test_unknown_path_does_not_inherit_homepage_canonical(tmp_path):
    c = _client(tmp_path)
    r = c.get("/this-is-not-a-page")
    assert r.status_code == 404
    assert 'rel="canonical"' not in r.text
    assert f"{ORIGIN}/" not in r.text


def test_api_and_health_are_not_html_documents(tmp_path):
    c = _client(tmp_path)
    health = c.get("/health")
    assert health.status_code == 200
    assert "text/html" not in health.headers["content-type"]
    api = c.get("/api/public/config")
    assert api.status_code == 200
    assert "text/html" not in api.headers["content-type"]
    assert 'rel="canonical"' not in api.text


def test_unset_public_base_url_falls_back_to_allowed_origin(tmp_path):
    c, _ = client(tmp_path, settings_overrides={"public_base_url": "", "allowed_origins": ("https://options.test.example",)})
    robots = c.get("/robots.txt")
    assert "Sitemap: https://options.test.example/sitemap.xml" in robots.text
    home = c.get("/")
    assert '<link rel="canonical" href="https://options.test.example/" />' in home.text


@pytest.mark.parametrize("template_name,document", [
    ("frontend/index.html", Path("frontend/index.html").read_text(encoding="utf-8")),
    ("fallback", _FALLBACK_HTML),
])
def test_inject_route_metadata_rewrites_real_and_fallback_templates(template_name, document):
    route = PUBLIC_ROUTE_BY_PATH["/screener"]
    html = inject_route_metadata(document, origin=ORIGIN, route=route)
    assert f"<title>{route.title}</title>" in html, template_name
    assert f'<meta name="description" content="{route.description}" />' in html
    assert f'<link rel="canonical" href="{ORIGIN}/screener" />' in html
    assert '<meta name="robots" content="index,follow" />' in html
    if template_name == "frontend/index.html":
        assert 'src="/src/main.jsx"' in html
        assert "fonts.googleapis.com" in html


def test_canonical_switches_with_public_base_url(tmp_path):
    mosaic = _client(tmp_path, public_base_url="https://options.marketmosaic.ai")
    coach = _client(tmp_path, public_base_url="https://optionscoach.ai")
    assert '<link rel="canonical" href="https://options.marketmosaic.ai/chain" />' in mosaic.get("/chain").text
    assert '<link rel="canonical" href="https://optionscoach.ai/chain" />' in coach.get("/chain").text
    assert "https://optionscoach.ai/sitemap.xml" in coach.get("/robots.txt").text
