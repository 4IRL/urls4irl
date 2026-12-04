import json
from html.parser import HTMLParser
from pathlib import Path

import pytest
from flask import Flask
from flask.testing import FlaskClient
from redis import Redis

from backend import session_free_headers
from backend.metrics.events import EventName
from backend.utils.all_routes import SYSTEM_ROUTES
from backend.utils.strings.config_strs import CONFIG_ENVS
from backend.utils.strings.metrics_strs import METRICS_REDIS

pytestmark = pytest.mark.cli

SW_URL = "/sw.js"
SW_CONFIG_PREFIX = "const SW_CONFIG = "
EXPECTED_CSP = "default-src 'none'; connect-src 'self'; frame-ancestors 'none'"
HEALTH_CSP = "default-src 'none'; frame-ancestors 'none'"


def _parse_sw_config(body: str) -> dict:
    first_line = body.split("\n", 1)[0]
    assert first_line.startswith(SW_CONFIG_PREFIX)
    assert first_line.endswith(";")
    return json.loads(first_line[len(SW_CONFIG_PREFIX) : -1])


class _OfflinePageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags: list[str] = []
        self.link_hrefs: list[str] = []
        self.img_srcs: list[str] = []
        self.html_lang: str | None = None
        self.has_viewport = False

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        self.tags.append(tag)
        if tag == "link":
            self.link_hrefs.append(attr_map["href"])
        elif tag == "img":
            self.img_srcs.append(attr_map["src"])
        elif tag == "html":
            self.html_lang = attr_map.get("lang")
        elif tag == "meta" and attr_map.get("name") == "viewport":
            self.has_viewport = True


def test_service_worker_headers(client: FlaskClient):
    """
    GIVEN the /sw.js route
    WHEN it is requested
    THEN it returns 200 JS with no-cache, the exact CSP, no cookie and no nonce
    """
    response = client.get(SW_URL)

    assert response.status_code == 200
    assert response.headers["Content-Type"] == "text/javascript; charset=utf-8"
    assert response.headers["Cache-Control"] == "no-cache"
    assert response.headers["Content-Security-Policy"] == EXPECTED_CSP
    assert "Set-Cookie" not in response.headers
    assert "'nonce-" not in response.headers["Content-Security-Policy"]
    assert "'nonce-" not in response.get_data(as_text=True)


def test_service_worker_body_config(app: Flask, client: FlaskClient):
    """
    GIVEN the rendered worker
    WHEN its first line is parsed
    THEN cacheName ends with ASSET_VERSION and every precache URL serves 200
    """
    body = client.get(SW_URL).get_data(as_text=True)
    config = _parse_sw_config(body)

    assert config["cacheName"].endswith(app.config[CONFIG_ENVS.ASSET_VERSION])
    assert config["cacheName"].startswith("u4i-offline-")
    assert config["offlineUrl"] in config["precacheUrls"]
    for url in config["precacheUrls"]:
        assert client.get(url).status_code == 200


def test_service_worker_post_not_allowed(client: FlaskClient):
    """
    GIVEN the /sw.js route
    WHEN a POST is made
    THEN 405 is returned
    """
    assert client.post(SW_URL).status_code == 405


def test_offline_page_static_contract(app: Flask, client: FlaskClient):
    """
    GIVEN the static offline page and the rendered precache list
    WHEN the page is parsed from disk
    THEN its asset URLs equal precache entries and its a11y/no-script props hold
    """
    precache = _parse_sw_config(client.get(SW_URL).get_data(as_text=True))[
        "precacheUrls"
    ]
    static_root = Path(app.static_folder)
    parser = _OfflinePageParser()
    parser.feed((static_root / "offline" / "offline.html").read_text())

    assert parser.link_hrefs
    assert parser.img_srcs
    for url in parser.link_hrefs + parser.img_srcs:
        assert url in precache
    assert parser.html_lang == "en"
    assert parser.tags.count("h1") == 1
    assert parser.has_viewport
    assert "script" not in parser.tags
    assert "style" not in parser.tags
    assert ":focus-visible" in (static_root / "offline" / "offline.css").read_text()


def test_service_worker_not_counted_as_api_hit(
    metrics_enabled_app: Flask,
    client: FlaskClient,
    provide_metrics_redis: Redis,
):
    """
    GIVEN metrics are enabled
    WHEN /sw.js is requested
    THEN no api_hit counter key is recorded
    """
    assert client.get(SW_URL).status_code == 200
    pattern = f"{METRICS_REDIS.COUNTER_KEY_PREFIX}*:{EventName.API_HIT.value}:*"
    assert list(provide_metrics_redis.scan_iter(match=pattern)) == []


def test_session_free_headers_map():
    """
    GIVEN the session-free header map
    WHEN endpoints are looked up
    THEN unmapped ones get health headers and /sw.js gets its own
    """
    assert session_free_headers("system.unmapped_probe") == (HEALTH_CSP, "no-store")
    assert session_free_headers(None) == (HEALTH_CSP, "no-store")
    assert session_free_headers(SYSTEM_ROUTES.HEALTH) == (HEALTH_CSP, "no-store")
    assert session_free_headers(SYSTEM_ROUTES.HEALTH_DEEP) == (HEALTH_CSP, "no-store")
    assert session_free_headers(SYSTEM_ROUTES.SERVICE_WORKER) == (
        EXPECTED_CSP,
        "no-cache",
    )
