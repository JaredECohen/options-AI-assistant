"""Submit public OptionsCoach URLs to IndexNow (Bing, Perplexity, ChatGPT search).

    python scripts/ping_indexnow.py --from-routes --dry-run
    python scripts/ping_indexnow.py --sitemap
    python scripts/ping_indexnow.py https://optionscoach.ai/finder

Reads the key from --key, INDEXNOW_KEY, or app.seo.indexnow_key(). Base URL
comes from --base-url, PUBLIC_BASE_URL, or https://optionscoach.ai.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable, Sequence
from urllib.parse import urlparse

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.seo import PUBLIC_ROUTES, canonical_url, indexnow_key, normalize_public_base_url  # noqa: E402

INDEXNOW_ENDPOINT = "https://api.indexnow.org/indexnow"
DEFAULT_BASE_URL = "https://optionscoach.ai"
USER_AGENT = "optionscoach-indexnow/1.0"

UrlOpen = Callable[..., object]


def resolve_key(explicit: str | None = None) -> str:
    if explicit and explicit.strip():
        return explicit.strip()
    return indexnow_key()


def resolve_base_url(explicit: str | None = None) -> str:
    raw = (explicit or os.getenv("PUBLIC_BASE_URL") or DEFAULT_BASE_URL).strip()
    return normalize_public_base_url(raw) if raw else DEFAULT_BASE_URL


def host_from_base_url(base_url: str) -> str:
    host = urlparse(normalize_public_base_url(base_url)).hostname
    if not host:
        raise ValueError(f"could not parse host from base URL {base_url!r}")
    return host


def urls_from_routes(base_url: str) -> list[str]:
    origin = normalize_public_base_url(base_url)
    return [canonical_url(origin, route) for route in PUBLIC_ROUTES]


def parse_sitemap_locs(xml_text: str) -> list[str]:
    root = ET.fromstring(xml_text)
    locs: list[str] = []
    for el in root.iter():
        if el.tag.rsplit("}", 1)[-1] == "loc" and el.text and el.text.strip():
            locs.append(el.text.strip())
    return locs


def fetch_sitemap_urls(base_url: str, *, urlopen: UrlOpen = urllib.request.urlopen) -> list[str]:
    sitemap_url = f"{normalize_public_base_url(base_url)}/sitemap.xml"
    request = urllib.request.Request(sitemap_url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=30) as response:  # type: ignore[union-attr]
        body = response.read()
    text = body.decode("utf-8") if isinstance(body, (bytes, bytearray)) else str(body)
    return parse_sitemap_locs(text)


def build_payload(*, base_url: str, key: str, urls: Sequence[str]) -> dict:
    origin = normalize_public_base_url(base_url)
    return {
        "host": host_from_base_url(origin),
        "key": key,
        "keyLocation": f"{origin}/{key}.txt",
        "urlList": list(urls),
    }


def submit_payload(payload: dict, *, urlopen: UrlOpen = urllib.request.urlopen) -> int:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        INDEXNOW_ENDPOINT,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urlopen(request, timeout=30) as response:  # type: ignore[union-attr]
            status = int(getattr(response, "status", None) or response.getcode())
    except urllib.error.HTTPError as exc:
        status = int(exc.code)
    if status < 200 or status > 299:
        raise RuntimeError(f"IndexNow submission failed with HTTP {status}")
    return status


def collect_urls(args: argparse.Namespace, base_url: str, *, urlopen: UrlOpen = urllib.request.urlopen) -> list[str]:
    if args.from_routes:
        return urls_from_routes(base_url)
    if args.sitemap or not args.urls:
        return fetch_sitemap_urls(base_url, urlopen=urlopen)
    return list(args.urls)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Submit public URLs to IndexNow.")
    parser.add_argument("urls", nargs="*", help="Explicit URLs to submit")
    parser.add_argument("--key", help="IndexNow key (default: INDEXNOW_KEY or app.seo)")
    parser.add_argument("--base-url", help="Public origin (default: PUBLIC_BASE_URL or https://optionscoach.ai)")
    parser.add_argument("--sitemap", action="store_true", help="Read URLs from <base>/sitemap.xml")
    parser.add_argument("--from-routes", action="store_true", help="Use PUBLIC_ROUTES from app.seo without fetching")
    parser.add_argument("--dry-run", action="store_true", help="Print the payload without POSTing")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, *, urlopen: UrlOpen = urllib.request.urlopen) -> int:
    args = parse_args(argv)
    key = resolve_key(args.key)
    base_url = resolve_base_url(args.base_url)
    urls = collect_urls(args, base_url, urlopen=urlopen)
    if not urls:
        print("no URLs to submit", file=sys.stderr)
        return 1
    payload = build_payload(base_url=base_url, key=key, urls=urls)
    print(json.dumps(payload, indent=2))
    print(f"{len(urls)} URL(s)")
    if args.dry_run:
        return 0
    try:
        status = submit_payload(payload, urlopen=urlopen)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"IndexNow HTTP {status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
