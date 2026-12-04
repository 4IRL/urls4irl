import pytest
from flask import Flask
from playwright.sync_api import Page

from tests.functional.playwright_utils import login_user_to_home_page

pytestmark = pytest.mark.home_ui

SERVICE_WORKER_PATH = "/sw.js"
READ_SERVICE_WORKER_FLAG_JS = (
    "JSON.parse(document.getElementById('app-config').textContent).serviceWorkerEnabled"
)


def _assert_no_service_worker_on_home(*, page: Page, app: Flask) -> None:
    # `service_workers="block"` on the contexts (conftest.py) is defense in
    # depth only; this test does not prove that block works. UI tests run at
    # http://web (insecure context, no navigator.serviceWorker), so the real
    # guarantee checked here is the config flag plus the absence of a request.
    requested_urls: list[str] = []
    page.on("request", lambda request: requested_urls.append(request.url))

    login_user_to_home_page(app=app, page=page, user_id=1)
    page.wait_for_load_state("load")

    assert page.evaluate(READ_SERVICE_WORKER_FLAG_JS) is False
    assert not any(url.endswith(SERVICE_WORKER_PATH) for url in requested_urls)


def test_home_never_requests_service_worker(
    page: Page, create_test_users, provide_app: Flask
):
    """
    GIVEN the desktop UI test browser
    WHEN a logged-in user loads /home
    THEN ensure serviceWorkerEnabled is false and /sw.js is never requested
    """
    _assert_no_service_worker_on_home(page=page, app=provide_app)


def test_mobile_home_never_requests_service_worker(
    page_mobile_portrait: Page, create_test_users, provide_app: Flask
):
    """
    GIVEN the mobile UI test browser
    WHEN a logged-in user loads /home
    THEN ensure serviceWorkerEnabled is false and /sw.js is never requested
    """
    _assert_no_service_worker_on_home(page=page_mobile_portrait, app=provide_app)
