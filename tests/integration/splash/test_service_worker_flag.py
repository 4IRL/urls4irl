import json
import re

import pytest
from flask import Flask, url_for
from flask.testing import FlaskClient

from backend.utils.all_routes import ROUTES

pytestmark = pytest.mark.splash

APP_CONFIG_SCRIPT_PATTERN = re.compile(
    r'<script id="app-config" type="application/json">(?P<config>.*?)</script>',
    re.DOTALL,
)
SERVICE_WORKER_URL = "/sw.js"


def _rendered_app_config(*, html: str) -> dict:
    config_match = APP_CONFIG_SCRIPT_PATTERN.search(html)
    assert config_match is not None
    return json.loads(config_match.group("config"))


def _assert_service_worker_config(*, html: str, enabled: bool) -> None:
    app_config = _rendered_app_config(html=html)
    assert app_config["serviceWorkerEnabled"] is enabled
    assert app_config["routes"]["serviceWorker"] == SERVICE_WORKER_URL


def _splash_path(*, app: Flask) -> str:
    with app.test_request_context():
        return url_for(ROUTES.SPLASH.SPLASH_PAGE)


def test_splash_app_config_service_worker_disabled_under_test_config(
    app: Flask, client: FlaskClient
):
    """
    GIVEN the test config
    WHEN an anonymous client loads the splash page
    THEN ensure #app-config has serviceWorkerEnabled false
    """
    response = client.get(_splash_path(app=app))

    assert response.status_code == 200
    _assert_service_worker_config(html=response.get_data(as_text=True), enabled=False)


def test_splash_app_config_service_worker_enabled_when_flag_on(
    app: Flask, client: FlaskClient, monkeypatch: pytest.MonkeyPatch
):
    """
    GIVEN SERVICE_WORKER_ENABLED is turned on
    WHEN an anonymous client loads the splash page
    THEN ensure #app-config has serviceWorkerEnabled true
    """
    monkeypatch.setitem(app.config, "SERVICE_WORKER_ENABLED", True)

    response = client.get(_splash_path(app=app))

    assert response.status_code == 200
    _assert_service_worker_config(html=response.get_data(as_text=True), enabled=True)


def test_home_app_config_service_worker_disabled_under_test_config(
    login_first_user_with_register,
):
    """
    GIVEN the test config and a logged-in user
    WHEN the user loads /home
    THEN ensure #app-config has serviceWorkerEnabled false
    """
    client, _, _, _ = login_first_user_with_register

    response = client.get(url_for(ROUTES.UTUBS.HOME))

    assert response.status_code == 200
    _assert_service_worker_config(html=response.get_data(as_text=True), enabled=False)


def test_home_app_config_service_worker_enabled_when_flag_on(
    login_first_user_with_register, monkeypatch: pytest.MonkeyPatch
):
    """
    GIVEN SERVICE_WORKER_ENABLED is turned on and a logged-in user
    WHEN the user loads /home
    THEN ensure #app-config has serviceWorkerEnabled true
    """
    client, _, _, app = login_first_user_with_register
    monkeypatch.setitem(app.config, "SERVICE_WORKER_ENABLED", True)

    response = client.get(url_for(ROUTES.UTUBS.HOME))

    assert response.status_code == 200
    _assert_service_worker_config(html=response.get_data(as_text=True), enabled=True)
