import json
import re
from pathlib import Path

import pytest
from flask import Flask

pytestmark = pytest.mark.cli

MANIFEST_URL = "/static/favicon/site.webmanifest"
MANIFEST_LINK_RE = re.compile(rb'<link[^>]*rel="manifest"')
EXPECTED_META_TAGS = (
    b'<meta name="mobile-web-app-capable" content="yes">',
    b'<meta name="apple-mobile-web-app-capable" content="yes">',
    b'<meta name="apple-mobile-web-app-title" content="URLS4IRL">',
    b'<meta name="apple-mobile-web-app-status-bar-style" content="black">',
)
EXPECTED_MANIFEST = {
    "id": "/home",
    "name": "URLS4IRL",
    "short_name": "URLS4IRL",
    "start_url": "/home",
    "scope": "/",
    "display": "standalone",
    "theme_color": "#212529",
    "background_color": "#262b2b",
    "icons": [
        {
            "src": "/static/favicon/android-chrome-192x192.png",
            "sizes": "192x192",
            "type": "image/png",
            "purpose": "any",
        },
        {
            "src": "/static/favicon/android-chrome-512x512.png",
            "sizes": "512x512",
            "type": "image/png",
            "purpose": "any",
        },
    ],
    "share_target": {
        "action": "/share",
        "method": "GET",
        "enctype": "application/x-www-form-urlencoded",
        "params": {"title": "title", "text": "text", "url": "url"},
    },
}


def _static_root(app: Flask) -> Path:
    return Path(app.static_folder)


def test_manifest_matches_contract(app: Flask):
    manifest_path = _static_root(app) / "favicon" / "site.webmanifest"
    assert json.loads(manifest_path.read_text()) == EXPECTED_MANIFEST


def test_manifest_icons_exist(app: Flask):
    manifest = json.loads(
        (_static_root(app) / "favicon" / "site.webmanifest").read_text()
    )
    for icon in manifest["icons"]:
        relative = icon["src"].removeprefix("/static/")
        assert (_static_root(app) / relative).is_file()


def test_second_manifest_removed(app: Flask):
    assert not (_static_root(app) / "styles" / "manifest.webmanifest").exists()


def test_manifest_content_type(client):
    response = client.get(MANIFEST_URL)
    assert response.status_code == 200
    assert response.mimetype == "application/manifest+json"


def test_splash_has_one_manifest_link_and_meta_tags(client):
    body = client.get("/").get_data()
    assert len(MANIFEST_LINK_RE.findall(body)) == 1
    for tag in EXPECTED_META_TAGS:
        assert tag in body


def test_home_has_one_manifest_link_meta_tags_and_worker_src(
    login_first_user_with_register,
):
    logged_in_client, _, _, _ = login_first_user_with_register
    response = logged_in_client.get("/home")
    body = response.get_data()
    assert len(MANIFEST_LINK_RE.findall(body)) == 1
    for tag in EXPECTED_META_TAGS:
        assert tag in body
    assert "worker-src 'self'" in response.headers["Content-Security-Policy"]
