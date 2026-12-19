from __future__ import annotations

import time
from typing import Callable

from flask import Flask
from playwright.sync_api import BrowserContext, Locator, Page

from backend.config import ConfigTestUI
from backend.utils.strings.ui_testing_strs import UI_TEST_STRINGS
from tests.functional.locators import AdminPortalLocators as APL
from tests.functional.metrics_ui.playwright_utils import promote_user_to_admin
from tests.functional.playwright_utils import (
    create_user_session_and_provide_session_id,
    login_user_with_cookie_from_session,
)
from tests.hub_stub import ACTIVITY, CONTACT, HubStub

ADMIN_WEBHOOKS_PATH: str = "/admin/webhooks"
ADMIN_USER_ID: int = 1
# Allowed by the service-level Discord allowlist; never contacted (the stub is the hub).
VALID_WEBHOOK_URL: str = "https://discord.com/api/webhooks/1234567890/stub-token"
DESTINATIONS: tuple[str, ...] = (CONTACT, ACTIVITY)
# Generous enough for the 2 s dead-result recheck plus a loaded host.
SLOW_TIMEOUT_MS: float = 15_000
MIN_TOUCH_TARGET_PX: int = 44


def base_url_for(*, config: ConfigTestUI, port: int) -> str:
    base = (
        UI_TEST_STRINGS.DOCKER_BASE_URL if config.DOCKER else UI_TEST_STRINGS.BASE_URL
    )
    return f"{base}{port}"


def login_admin(
    *,
    app: Flask,
    context: BrowserContext,
    port: int,
    config: ConfigTestUI,
) -> None:
    promote_user_to_admin(app=app, user_id=ADMIN_USER_ID)
    session_id = create_user_session_and_provide_session_id(
        app=app, user_id=ADMIN_USER_ID
    )
    login_user_with_cookie_from_session(
        context=context,
        session_id=session_id,
        base_url=base_url_for(config=config, port=port),
    )


def open_webhooks_page(
    *,
    app: Flask,
    page: Page,
    port: int,
    config: ConfigTestUI,
) -> None:
    """Log the seeded admin in and load /admin/webhooks (stub scenarios first)."""
    login_admin(app=app, context=page.context, port=port, config=config)
    page.goto(f"{base_url_for(config=config, port=port)}{ADMIN_WEBHOOKS_PATH}")
    page.locator(APL.WEBHOOKS_ROOT).wait_for(state="attached")


def element(page: Page, template: str, name: str) -> Locator:
    return page.locator(template.format(name=name))


def active_element_id(page: Page) -> str:
    """The focused element's id as a plain string (never the node)."""
    return page.evaluate("document.activeElement ? document.activeElement.id : ''")


def result_id(name: str) -> str:
    return APL.WEBHOOK_RESULT.format(name=name).removeprefix("#")


def stale_id(name: str) -> str:
    return APL.WEBHOOK_STALE.format(name=name).removeprefix("#")


def url_input_id(name: str) -> str:
    return APL.WEBHOOK_URL_INPUT.format(name=name).removeprefix("#")


def fill_url(page: Page, name: str, url: str = VALID_WEBHOOK_URL) -> None:
    element(page, APL.WEBHOOK_URL_INPUT, name).fill(url)


def wait_until(condition: Callable[[], bool], *, timeout_seconds: float = 10.0) -> bool:
    """Poll a plain-Python condition (e.g. a stub request count)."""
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return condition()


def wait_for_stub_requests(
    stub: HubStub, *, method: str, count: int, timeout_seconds: float = 10.0
) -> bool:
    return wait_until(
        lambda: len(stub.recorded(method)) >= count, timeout_seconds=timeout_seconds
    )


def element_height(locator: Locator) -> float:
    box = locator.bounding_box()
    assert box is not None, "element has no layout box"
    return box["height"]
