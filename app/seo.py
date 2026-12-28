"""Public indexing: robots.txt, sitemap.xml, IndexNow, and per-route HTML metadata.

Canonical URLs always use PUBLIC_BASE_URL (no trailing slash) so the same
build works for options.marketmosaic.ai or optionscoach.ai. API, health, and
unknown paths are not treated as public pages and never inherit the homepage
canonical.
"""
from __future__ import annotations

import html
import os
import re
from dataclasses import dataclass
from pathlib import Path

from app.config import Settings

DEFAULT_PUBLIC_BASE_URL = "http://localhost:8000"

# Public IndexNow ownership token (not a secret). Served at /<key>.txt.
# INDEXNOW_KEY overrides this default so Render needs no new env var.
DEFAULT_INDEXNOW_KEY = "6f8b2baa6a4303980d3b526a0adc2a38"

_TITLE = re.compile(r"<title>.*?</title>", re.IGNORECASE | re.DOTALL)
_DESCRIPTION = re.compile(
    r'<meta\s+name=["\']description["\']\s+content=["\'][^"\']*["\']\s*/?>',
    re.IGNORECASE,
)
_CANONICAL = re.compile(
    r'<link\s+rel=["\']canonical["\']\s+href=["\'][^"\']*["\']\s*/?>',
    re.IGNORECASE,
)
_ROBOTS_META = re.compile(
    r'<meta\s+name=["\']robots["\']\s+content=["\'][^"\']*["\']\s*/?>',
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PublicRoute:
    path: str
    title: str
    description: str


# HTML the SPA can open without an API token. Auth, when enabled, is a
# client-side Clerk gate; Google still needs a unique canonical per URL.
PUBLIC_ROUTES: tuple[PublicRoute, ...] = (
    PublicRoute(
        "/",
        "Options Coach · MarketMosaic",
        "Options Coach: options strategies explained, priced from live chains, and backtested. Education only; not investment advice.",
    ),
    PublicRoute(
        "/finder",
        "Find an options strategy · Options Coach",
        "Describe a market view and get defined-risk options strategy candidates with payoff, breakevens, and fit notes. Education only; not investment advice.",
    ),
    PublicRoute(
        "/chain",
        "Options chains · Options Coach",
        "Browse listed options chains with quotes, implied volatility, and liquidity. Education only; not investment advice.",
    ),
    PublicRoute(
        "/builder",
        "Builder and payoff · Options Coach",
        "Build a multi-leg options position and see expiration payoff, max loss, and breakevens. Education only; not investment advice.",
    ),
    PublicRoute(
        "/compare",
        "Compare implied volatility · Options Coach",
        "Compare 30-day at-the-money implied volatility across tickers. Education only; not investment advice.",
    ),
    PublicRoute(
        "/analytics",
        "Volatility analytics · Options Coach",
        "Review implied volatility, historical volatility, IV rank, skew, and term structure. Education only; not investment advice.",
    ),
    PublicRoute(
        "/screener",
        "Options screener · Options Coach",
        "Screen option contracts by IV rank, IV versus HV, skew, and liquidity. Education only; not investment advice.",
    ),
    PublicRoute(
        "/backtests",
        "Options backtests · Options Coach",
        "Backtest options strategies on historical end-of-day data. Education only; not investment advice.",
    ),
)

PUBLIC_ROUTE_BY_PATH = {route.path: route for route in PUBLIC_ROUTES}

# Paths crawlers should not treat as documents. Prefix matches cover nested APIs.
ROBOTS_DISALLOW = ("/api/", "/health", "/ready", "/docs", "/openapi.json", "/redoc")

_FALLBACK_HTML = """<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Options Coach · MarketMosaic</title>
    <meta name="description" content="Options Coach: options strategies explained, priced from live chains, and backtested. Education only; not investment advice." />
  </head>
  <body>
    <div id="root"></div>
    <noscript>{noscript}</noscript>
    <p>Frontend not built. Run <code>npm ci && npm run build</code> in <code>frontend/</code>.</p>
  </body>
</html>
"""


def normalize_public_base_url(raw: str | None) -> str:
    """Return an origin with no trailing slash. Empty input uses the local default."""
    value = (raw or "").strip().rstrip("/")
    return value or DEFAULT_PUBLIC_BASE_URL


def canonical_origin(settings: Settings) -> str:
    if settings.public_base_url:
        return normalize_public_base_url(settings.public_base_url)
    if settings.allowed_origins:
        return normalize_public_base_url(settings.allowed_origins[0])
    return DEFAULT_PUBLIC_BASE_URL


def normalize_request_path(path: str) -> str:
    if not path:
        return "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/") or "/"
    if path in {"/index.html", "/coach"}:
        return "/"
    return path


def public_route_for(path: str) -> PublicRoute | None:
    return PUBLIC_ROUTE_BY_PATH.get(normalize_request_path(path))


def canonical_url(origin: str, route: PublicRoute) -> str:
    origin = normalize_public_base_url(origin)
    if route.path == "/":
        return origin + "/"
    return origin + route.path


def robots_txt(origin: str) -> str:
    origin = normalize_public_base_url(origin)
    lines = ["User-agent: *", "Allow: /"]
    lines.extend(f"Disallow: {path}" for path in ROBOTS_DISALLOW)
    lines.append(f"Sitemap: {origin}/sitemap.xml")
    return "\n".join(lines) + "\n"


def indexnow_key() -> str:
    """Return the IndexNow key from INDEXNOW_KEY, or the committed default."""
    override = os.getenv("INDEXNOW_KEY", "").strip()
    return override or DEFAULT_INDEXNOW_KEY


def sitemap_xml(origin: str) -> str:
    origin = normalize_public_base_url(origin)
    urls = "\n".join(
        f"  <url>\n    <loc>{html.escape(canonical_url(origin, route), quote=True)}</loc>\n  </url>"
        for route in PUBLIC_ROUTES
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}\n"
        "</urlset>\n"
    )


def load_index_html(frontend_dist: Path) -> str:
    index = frontend_dist / "index.html"
    if index.is_file():
        return index.read_text(encoding="utf-8")
    return _FALLBACK_HTML


def inject_route_metadata(document: str, *, origin: str, route: PublicRoute) -> str:
    """Put title, description, and a self-referencing canonical in the initial HTML."""
    title = html.escape(route.title, quote=False)
    description = html.escape(route.description, quote=True)
    canonical = html.escape(canonical_url(origin, route), quote=True)
    title_tag = f"<title>{title}</title>"
    description_tag = f'<meta name="description" content="{description}" />'
    canonical_tag = f'<link rel="canonical" href="{canonical}" />'
    robots_tag = '<meta name="robots" content="index,follow" />'

    if _TITLE.search(document):
        document = _TITLE.sub(lambda _m: title_tag, document, count=1)
    else:
        document = document.replace("</head>", f"    {title_tag}\n  </head>", 1)

    if _DESCRIPTION.search(document):
        document = _DESCRIPTION.sub(lambda _m: description_tag, document, count=1)
    else:
        document = document.replace("</head>", f"    {description_tag}\n  </head>", 1)

    if _CANONICAL.search(document):
        document = _CANONICAL.sub(lambda _m: canonical_tag, document, count=1)
    else:
        document = document.replace("</head>", f"    {canonical_tag}\n  </head>", 1)

    if _ROBOTS_META.search(document):
        document = _ROBOTS_META.sub(lambda _m: robots_tag, document, count=1)
    else:
        document = document.replace("</head>", f"    {robots_tag}\n  </head>", 1)

    noscript = html.escape(route.description, quote=False)
    if "{noscript}" in document:
        document = document.replace("{noscript}", noscript)
    elif "<noscript>" not in document.lower():
        document = document.replace(
            '<div id="root"></div>',
            f'<div id="root"></div>\n    <noscript>{noscript}</noscript>',
            1,
        )
    return document
