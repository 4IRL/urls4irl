from __future__ import annotations

import pytest
from flask import Flask

from backend.config import ConfigTest
from backend.utils.all_routes import (
    ADMIN_JS_ROUTES,
    JS_ROUTES,
    UTUB_ROUTES,
    generate_admin_routes_js,
    generate_routes_js,
)
from tests.utils_for_test import create_secondary_app

pytestmark = pytest.mark.unit

EXPECTED_JS_ROUTE_URLS: dict[str, str] = {
    # UTub routes
    "home": "/home",
    "createUTub": "/utubs",
    "getUTubs": "/utubs",
    "getUTub": "/utubs/-1",
    "refreshUTub": "/utubs/-1/refresh",
    "getTrash": "/utubs/trash",
    "emptyTrash": "/utubs/trash/empty",
    "deleteUTub": "/utubs/-1",
    "restoreUTub": "/utubs/-1/restore",
    "purgeUTub": "/utubs/-1/purge",
    "updateUTubName": "/utubs/-1/name",
    "updateUTubDescription": "/utubs/-1/description",
    "updateUTubSettings": "/utubs/-1/settings",
    "updateMemberSettings": "/utubs/-1/member-settings",
    "updateUTubPin": "/utubs/-1/pin",
    # URL routes
    "getURL": "/utubs/-1/urls/-2",
    "createURL": "/utubs/-1/urls",
    "deleteURL": "/utubs/-1/urls/-2",
    "updateURL": "/utubs/-1/urls/-2",
    "updateURLTitle": "/utubs/-1/urls/-2/title",
    "copyURLsToUtubs": "/utubs/urls/copy",
    "bulkDeleteURLs": "/utubs/-1/urls/delete",
    "restoreURL": "/utubs/-1/urls/-2/restore",
    "restoreURLs": "/utubs/-1/urls/restore",
    "purgeURL": "/utubs/-1/urls/-2/purge",
    "mintShortLink": "/utubs/-1/urls/-2/short-link",
    "revokeShortLink": "/utubs/-1/urls/-2/short-link",
    # UTub URL Tag routes
    "createURLTag": "/utubs/-1/urls/-2/tags",
    "createURLTagsBatch": "/utubs/-1/urls/-2/tags/batch",
    "applyTagsToURLs": "/utubs/-1/urls/tags/batch",
    "deleteURLTag": "/utubs/-1/urls/-2/tags/-3",
    # UTub Tag routes
    "createUTubTag": "/utubs/-1/tags",
    "deleteUTubTag": "/utubs/-1/tags/-2",
    # Member routes
    "createMember": "/utubs/-1/members",
    "coMemberCandidates": "/utubs/-1/co-members",
    "removeMember": "/utubs/-1/members/-4",
    "modifyMemberRole": "/utubs/-1/members/-4",
    "transferUtubOwnership": "/utubs/-1/owner",
    # Invite link manager routes
    "getInviteLink": "/utubs/-1/invite-link",
    "createInviteLink": "/utubs/-1/invite-link",
    "updateInviteLink": "/utubs/-1/invite-link",
    "replaceInviteLink": "/utubs/-1/invite-link/replace",
    "revokeInviteLink": "/utubs/-1/invite-link",
    # Splash routes
    "login": "/login",
    "register": "/register",
    "resendRegistrationEmail": "/resend-registration-email",
    "forgotPassword": "/forgot-password",
    "oauthGoogleLogin": "/oauth/google/login",
    "oauthGithubLogin": "/oauth/github/login",
    # Util routes
    "errorPage": "/invalid",
    # Logout
    "logout": "/logout",
    "updateUtubListPreferences": "/users/preferences/utubs",
    "updateMemberListPreferences": "/users/preferences/members",
    "updateTagDisplayPreferences": "/users/preferences/tags",
    # Contact
    "contactUs": "/contact",
    # Search
    "crossUtubSearch": "/search",
    # Metrics ingest
    "metricsIngest": "/api/metrics",
    # Service worker
    "serviceWorker": "/sw.js",
    # Share target
    "shareDone": "/share/done",
}

EXPECTED_ADMIN_JS_ROUTE_URLS: dict[str, str] = {
    "adminMetricsPage": "/admin/metrics",
    # Metrics query routes
    "metricsQueryTop": "/api/metrics/query/top",
    "metricsQueryTimeseries": "/api/metrics/query/timeseries",
    "metricsQuerySummary": "/api/metrics/query/summary",
    "metricsQueryGroupedTimeseries": "/api/metrics/query/grouped-timeseries",
    "metricsQueryFlow": "/api/metrics/query/flow",
    "metricsQueryGaugesTimeseries": "/api/metrics/query/gauges/timeseries",
    "metricsQueryLatency": "/api/metrics/query/latency",
    "metricsQueryLatencyTimeseries": "/api/metrics/query/latency/timeseries",
    # Custom metric flow builder
    "adminMetricFlowsList": "/admin/metrics/flows",
    "adminMetricFlowCreate": "/admin/metrics/flows",
    "adminMetricFlowUpdate": "/admin/metrics/flows/-1",
    "adminMetricFlowDelete": "/admin/metrics/flows/-1",
    "adminMetricFlowCatalog": "/admin/metrics/flows/catalog",
    "adminMetricFlowPreview": "/admin/metrics/flows/preview",
    "adminWebhookState": "/admin/webhooks/state",
    "adminWebhookReplace": "/admin/webhooks/replace",
    "adminWebhookTest": "/admin/webhooks/test",
}


@pytest.fixture(scope="module")
def full_app() -> Flask:
    # Pass the class, not an instance, so Config.__init__ env validation is skipped.
    return create_secondary_app(ConfigTest)


def test_delete_utub_key_points_at_delete_endpoint() -> None:
    """
    GIVEN the declarative JS_ROUTES table
    WHEN the deleteUTub key is looked up
    THEN it targets the DELETE_UTUB endpoint, not GET_SINGLE_UTUB
    """
    assert JS_ROUTES["deleteUTub"].endpoint == UTUB_ROUTES.DELETE_UTUB


def test_js_routes_table_keys_match_expected_order() -> None:
    """
    GIVEN the declarative JS_ROUTES table
    WHEN its keys are listed
    THEN they match the 45 frontend route keys in their established order
    """
    assert list(JS_ROUTES) == list(EXPECTED_JS_ROUTE_URLS)


def test_generate_routes_js_renders_expected_urls(full_app: Flask) -> None:
    """
    GIVEN the full app url_map
    WHEN generate_routes_js() is called inside a request context
    THEN it returns exactly the expected {key: url} dict for all 45 keys
    """
    with full_app.test_request_context():
        rendered_routes = generate_routes_js()

    assert rendered_routes == EXPECTED_JS_ROUTE_URLS


def test_generate_admin_routes_js_renders_expected_urls(full_app: Flask) -> None:
    """
    GIVEN the full app url_map
    WHEN generate_admin_routes_js() is called inside a request context
    THEN it returns the admin metrics page, the 8 metrics query URLs and the
        2 custom-flow list/create URLs
    """
    with full_app.test_request_context():
        rendered_admin_routes = generate_admin_routes_js()

    assert rendered_admin_routes == EXPECTED_ADMIN_JS_ROUTE_URLS
    assert list(ADMIN_JS_ROUTES) == list(EXPECTED_ADMIN_JS_ROUTE_URLS)
