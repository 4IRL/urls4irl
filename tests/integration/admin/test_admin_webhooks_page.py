"""Integration tests for the admin Webhooks page and its nav badge, against the hub stub.

GET /admin/webhooks, plus the "Webhooks" nav link and count badge that every
admin page renders.
"""

from __future__ import annotations

import re
from typing import Any, Tuple
from urllib.parse import quote, urlsplit

import pytest
from flask import Flask, url_for
from flask.testing import FlaskClient

from backend.admin import webhook_routes, webhooks_badge_cache, webhooks_service
from backend.admin.webhooks_service import derive_webhook_view
from backend.models.audit_log import AuditLog
from backend.models.users import Users
from backend.utils.all_routes import ADMIN_ROUTES
from backend.utils.strings.admin_portal_strs import (
    ADMIN_AUDIT_ACTIONS,
    ADMIN_PORTAL_STRINGS,
)
from tests.hub_stub import ACTIVITY, CONTACT, MASKED_WEBHOOK_URL, OPS, HubEnv

pytestmark = pytest.mark.admin

PAGE_URL = "/admin/webhooks"
OTHER_ADMIN_URL = "/admin/system-operations"
REPLACE_URL = "/admin/webhooks/replace"
STATE_URL = "/admin/webhooks/state"
SECRET_URL = "https://discord.com/api/webhooks/123/very-secret-token"
BADGE_ID = 'id="AdminNavWebhooksBadge"'
STRINGS = ADMIN_PORTAL_STRINGS

AdminClient = Tuple[FlaskClient, str, Users, Flask]


@pytest.fixture
def admin(login_admin_user_with_register: AdminClient, notifs_hub: HubEnv):
    """(client, csrf, admin user, app, hub) with the app pointed at the stub."""
    client, csrf, user, app = login_admin_user_with_register
    return client, csrf, user, app, notifs_hub


def _list_calls(hub: HubEnv) -> int:
    return len(hub.stub.recorded("GET"))


def _html(response: Any) -> str:
    assert response.status_code == 200
    return response.get_data(as_text=True)


def _card(html: str, destination: str) -> str:
    match = re.search(
        rf'<section id="AdminWebhookCard-{destination}".*?</section>', html, re.DOTALL
    )
    assert match is not None, f"no card for {destination}"
    return match.group(0)


def _tag(card: str, element_id: str) -> str:
    match = re.search(rf'<(?:button|input)[^>]*id="{element_id}"[^>]*>', card)
    assert match is not None, f"no element {element_id}"
    return match.group(0)


def _is_disabled(tag: str) -> bool:
    return re.search(r"\sdisabled(\s|>|=)", tag) is not None


def _badge_text(html: str) -> str | None:
    match = re.search(rf"<span {BADGE_ID}.*?</span></span>", html, re.DOTALL)
    return match.group(0) if match else None


def _replace(client: FlaskClient, csrf: str, destination: str = CONTACT) -> Any:
    expected = client.get(STATE_URL, query_string={"destination": destination})
    return client.post(
        REPLACE_URL,
        json={
            "destination": destination,
            "webhook_url": SECRET_URL,
            "expected_last_changed_at": expected.get_json()["destination"][
                "last_changed_at"
            ],
            "overwrite": False,
        },
        headers={"X-CSRFToken": csrf},
    )


# ---------------------------------------------------------------------------
# Auth gating
# ---------------------------------------------------------------------------


def test_anonymous_redirects_to_login(client: FlaskClient):
    response = client.get(PAGE_URL)

    assert response.status_code == 302
    assert urlsplit(response.location).path != PAGE_URL
    assert quote(PAGE_URL, safe="") in response.location or (
        f"next={PAGE_URL}" in response.location
    )


def test_non_admin_is_403_with_no_hub_call(
    login_first_user_with_register: AdminClient, notifs_hub: HubEnv
):
    client, _, _, _ = login_first_user_with_register

    response = client.get(PAGE_URL)

    assert response.status_code == 403
    assert notifs_hub.stub.recorded() == []


def test_page_route_is_registered(app: Flask):
    with app.test_request_context():
        assert url_for(ADMIN_ROUTES.WEBHOOKS_PAGE) == PAGE_URL


# ---------------------------------------------------------------------------
# Card rendering per state
# ---------------------------------------------------------------------------


def test_not_set_up_card(admin):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "not_set_up")

    card = _card(_html(client.get(PAGE_URL)), CONTACT)

    assert 'data-pending="true"' in card
    assert 'data-destination="urls4irl_contact"' in card
    assert "status-pending" in card
    assert STRINGS.WEBHOOK_STATE_NOT_SET_UP in card
    assert STRINGS.WEBHOOK_UNDELIVERED_NOTE in card
    assert "admin-webhook-has-url" not in card
    assert ">Save</button>" in card
    assert STRINGS.WEBHOOK_TEST_HINT in card
    assert not _is_disabled(_tag(card, f"AdminWebhookSave-{CONTACT}"))
    assert _is_disabled(_tag(card, f"AdminWebhookTest-{CONTACT}"))
    assert not _is_disabled(_tag(card, f"AdminWebhookUrl-{CONTACT}"))
    assert "admin-locked-badge" not in card


def test_active_card(admin):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(ACTIVITY, "active")

    card = _card(_html(client.get(PAGE_URL)), ACTIVITY)

    assert 'data-pending="false"' in card
    assert "status-up" in card
    assert "admin-webhook-has-url" in card
    assert "admin-webhook-note" not in card
    assert STRINGS.WEBHOOK_HAS_URL_LABEL in card
    assert ">Replace</button>" in card
    assert STRINGS.WEBHOOK_TEST_HINT not in card
    assert not _is_disabled(_tag(card, f"AdminWebhookSave-{ACTIVITY}"))
    assert not _is_disabled(_tag(card, f"AdminWebhookTest-{ACTIVITY}"))
    assert re.search(r"Last changed by app at \d{4}-\d\d-\d\d \d\d:\d\d:\d\d UTC", card)
    assert MASKED_WEBHOOK_URL not in card


@pytest.mark.parametrize("scenario", ["app_disabled", "system_disabled"])
def test_unlocked_disabled_card(admin, scenario: str):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, scenario)

    card = _card(_html(client.get(PAGE_URL)), CONTACT)

    assert "status-down" in card
    assert STRINGS.WEBHOOK_STATE_DISABLED in card
    assert STRINGS.WEBHOOK_DISABLED_NOTE in card
    assert "disabled for test" in card
    assert ">Replace and enable</button>" in card
    assert STRINGS.WEBHOOK_TEST_HINT in card
    assert not _is_disabled(_tag(card, f"AdminWebhookSave-{CONTACT}"))
    assert _is_disabled(_tag(card, f"AdminWebhookTest-{CONTACT}"))
    assert "admin-locked-badge" not in card


def test_operator_disabled_card_is_locked_with_visible_explanation(admin):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "operator_disabled")

    card = _card(_html(client.get(PAGE_URL)), CONTACT)

    assert "admin-locked-badge" in card
    assert card.count(STRINGS.WEBHOOK_LOCKED_NOTE) == 1
    assert card.count(STRINGS.WEBHOOK_LOCKED_HINT) == 1
    for control in ("Save", "Test", "Url"):
        assert _is_disabled(_tag(card, f"AdminWebhook{control}-{CONTACT}"))


@pytest.mark.parametrize(
    "disabled_by, expected_label, locked",
    [
        ("app", "Save and enable", False),
        ("system", "Save and enable", False),
        ("operator", "Replace", True),
        ("mystery", "Replace", True),
    ],
)
def test_disabled_pending_card_follows_disabled_by(
    admin, disabled_by: str, expected_label: str, locked: bool
):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "disabled_pending", disabled_by=disabled_by)

    card = _card(_html(client.get(PAGE_URL)), CONTACT)

    assert f">{expected_label}</button>" in card
    assert ("admin-locked-badge" in card) is locked
    assert _is_disabled(_tag(card, f"AdminWebhookSave-{CONTACT}")) is locked
    if not locked:
        assert STRINGS.WEBHOOK_UNDELIVERED_NOTE in card
        assert STRINGS.WEBHOOK_DISABLED_PENDING_NOTE in card


def test_card_form_never_exposes_the_url_field(admin):
    client, _, _, _, _ = admin

    html = _html(client.get(PAGE_URL))

    for destination in (CONTACT, ACTIVITY):
        card = _card(html, destination)
        url_input = _tag(card, f"AdminWebhookUrl-{destination}")
        assert 'type="url"' in url_input
        assert "name=" not in url_input
        assert 'autocomplete="off"' in url_input
        form = re.search(r"<form[^>]*>", card)
        assert form is not None
        assert "novalidate" in form.group(0)
        assert "method=" not in form.group(0)
        assert "action=" not in form.group(0)
        assert 'type="password"' not in card


def test_page_never_contains_a_submitted_or_masked_url(admin):
    client, csrf, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "not_set_up")

    assert _replace(client, csrf).status_code == 200
    html = _html(client.get(PAGE_URL))

    assert "very-secret-token" not in html
    assert SECRET_URL not in html
    assert MASKED_WEBHOOK_URL not in html
    assert "****" not in html


def test_ops_destination_is_never_shown(admin):
    client, _, _, _, _ = admin

    html = _html(client.get(PAGE_URL))

    assert OPS not in html
    assert "AdminWebhookCard-" + OPS not in html


def test_result_and_stale_regions_present_from_page_load(admin):
    client, _, _, _, _ = admin

    card = _card(_html(client.get(PAGE_URL)), CONTACT)

    assert re.search(
        r'<p id="AdminWebhookResult-urls4irl_contact"[^>]*role="status"'
        r'[^>]*aria-live="polite"[^>]*tabindex="-1"[^>]*></p>',
        card,
    )
    assert re.search(r'id="AdminWebhookStale-urls4irl_contact"[^>]* hidden', card)
    assert "admin-action-btn--touch" in _tag(card, f"AdminWebhookSave-{CONTACT}")


# ---------------------------------------------------------------------------
# Unknown cards
# ---------------------------------------------------------------------------


def _assert_unknown_card(card: str, destination: str) -> None:
    assert 'data-pending="unknown"' in card
    assert "status-neutral" in card
    assert STRINGS.WEBHOOK_STATE_UNKNOWN in card
    assert STRINGS.WEBHOOK_UNKNOWN_HINT.replace("'", "&#39;") in card
    assert "admin-locked-badge" not in card
    for control in ("Save", "Test", "Url"):
        assert _is_disabled(_tag(card, f"AdminWebhook{control}-{destination}"))
    try_again = _tag(card, f"AdminWebhookTryAgain-{destination}")
    assert not _is_disabled(try_again)
    assert " hidden" not in try_again


def test_hub_down_renders_banner_and_unknown_cards(admin):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(OPS, "hub_down")

    html = _html(client.get(PAGE_URL))

    assert 'role="alert"' in html
    assert STRINGS.WEBHOOK_HUB_BANNER in html
    assert STRINGS.WEBHOOK_TRY_AGAIN_LABEL in html
    for destination in (CONTACT, ACTIVITY):
        card = _card(html, destination)
        _assert_unknown_card(card, destination)
        assert 'data-last-changed-at=""' in card
        assert "Last changed by" not in card
        # Scoped to the card: the bridged labels also sit in #app-config JSON.
        assert STRINGS.WEBHOOK_STATE_ACTIVE not in card
        assert STRINGS.WEBHOOK_STATE_NOT_SET_UP not in card


def test_non_ok_list_statuses_render_banner(admin):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(OPS, "list_400")

    html = _html(client.get(PAGE_URL))

    assert STRINGS.WEBHOOK_HUB_BANNER in html
    _assert_unknown_card(_card(html, CONTACT), CONTACT)


@pytest.mark.parametrize("status", [401, 403, 404])
def test_auth_and_missing_list_statuses_render_banner(
    admin, monkeypatch: pytest.MonkeyPatch, status: int
):
    client, _, _, _, hub = admin
    monkeypatch.setattr(hub.stub, "handle_list", lambda: (status, {"error": "no"}))

    html = _html(client.get(PAGE_URL))

    assert STRINGS.WEBHOOK_HUB_BANNER in html
    for destination in (CONTACT, ACTIVITY):
        _assert_unknown_card(_card(html, destination), destination)
    assert BADGE_ID not in html


@pytest.mark.parametrize("body", [{}, {"destinations": "nope"}, {"destinations": None}])
def test_ok_list_without_a_destinations_list_renders_banner(
    admin, monkeypatch: pytest.MonkeyPatch, body: dict[str, Any]
):
    client, _, _, _, hub = admin
    monkeypatch.setattr(hub.stub, "handle_list", lambda: (200, body))

    html = _html(client.get(PAGE_URL))

    assert STRINGS.WEBHOOK_HUB_BANNER in html
    for destination in (CONTACT, ACTIVITY):
        _assert_unknown_card(_card(html, destination), destination)
    assert BADGE_ID not in html


def test_unexpected_exception_while_loading_renders_banner(
    admin, monkeypatch: pytest.MonkeyPatch
):
    client, _, _, _, _ = admin

    def explode() -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(webhook_routes, "load_destination_views", explode)

    html = _html(client.get(PAGE_URL))

    assert STRINGS.WEBHOOK_HUB_BANNER in html
    for destination in (CONTACT, ACTIVITY):
        _assert_unknown_card(_card(html, destination), destination)
    assert BADGE_ID not in html


def test_missing_destination_renders_banner_and_unknown_card(
    admin, monkeypatch: pytest.MonkeyPatch
):
    client, _, _, _, hub = admin
    real_list = hub.stub.handle_list

    def only_contact():
        status, body = real_list()
        body["destinations"] = [
            entry for entry in body["destinations"] if entry["name"] == CONTACT
        ]
        return status, body

    monkeypatch.setattr(hub.stub, "handle_list", only_contact)

    html = _html(client.get(PAGE_URL))

    assert STRINGS.WEBHOOK_HUB_BANNER in html
    _assert_unknown_card(_card(html, ACTIVITY), ACTIVITY)
    assert BADGE_ID not in html


def test_unknown_state_card_keeps_valid_last_changed(admin):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "unknown_state")

    html = _html(client.get(PAGE_URL))
    card = _card(html, CONTACT)

    _assert_unknown_card(card, CONTACT)
    assert "Last changed by app at" in card
    assert 'data-last-changed-at="20' in card
    assert STRINGS.WEBHOOK_HUB_BANNER not in html
    assert STRINGS.WEBHOOK_STATE_ACTIVE in _card(html, ACTIVITY)


def test_bad_last_changed_by_card_has_no_last_changed_line(admin):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "active", bad_last_changed_by=True)

    card = _card(_html(client.get(PAGE_URL)), CONTACT)

    _assert_unknown_card(card, CONTACT)
    assert "Last changed by" not in card
    assert 'data-last-changed-at=""' in card


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------


def test_page_view_writes_one_audit_row_without_any_url(admin):
    client, _, user, app, _ = admin

    _html(client.get(PAGE_URL))

    with app.app_context():
        rows = AuditLog.query.filter_by(action=ADMIN_AUDIT_ACTIONS.WEBHOOKS_VIEW).all()
        assert len(rows) == 1
        assert rows[0].actor_id == user.id
        assert rows[0].log_metadata == {"destination": "all", "outcome": "ok"}


def test_page_view_audit_outcome_when_hub_is_down(admin):
    client, _, _, app, hub = admin
    hub.stub.set_scenario(OPS, "hub_down")

    _html(client.get(PAGE_URL))

    with app.app_context():
        row = AuditLog.query.filter_by(action=ADMIN_AUDIT_ACTIONS.WEBHOOKS_VIEW).one()
        assert row.log_metadata == {
            "destination": "all",
            "outcome": "WEBHOOK_HUB_UNAVAILABLE",
        }


# ---------------------------------------------------------------------------
# Nav link and badge
# ---------------------------------------------------------------------------


def test_nav_link_directly_follows_system_operations(admin):
    client, _, _, _, _ = admin

    html = _html(client.get(OTHER_ADMIN_URL))

    system_ops = html.index('id="AdminNavSystemOps"')
    webhooks = html.index('id="AdminNavWebhooks"')
    users = html.index('id="AdminNavUsers"')
    assert system_ops < webhooks < users
    system_ops_end = html.index("</li>", system_ops) + len("</li>")
    webhooks_item_start = html.rindex("<li", 0, webhooks)
    assert html[system_ops_end:webhooks_item_start].strip() == ""
    assert html.count('id="AdminNavWebhooks"') == 1
    assert 'href="/admin/webhooks"' in html


def test_nav_link_is_active_on_the_webhooks_page(admin):
    client, _, _, _, _ = admin

    html = _html(client.get(PAGE_URL))

    assert re.search(r'id="AdminNavWebhooks" class="admin-nav-link active"', html)


def test_badge_shows_count_with_hidden_text(admin):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "not_set_up")

    badge = _badge_text(_html(client.get(OTHER_ADMIN_URL)))

    assert badge is not None
    assert '<span aria-hidden="true">1</span>' in badge
    assert '<span class="visually-hidden">(1 not set up)</span>' in badge


def test_badge_counts_both_pending_destinations(admin):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "not_set_up")
    hub.stub.set_scenario(ACTIVITY, "not_set_up")

    badge = _badge_text(_html(client.get(PAGE_URL)))

    assert badge is not None
    assert '<span aria-hidden="true">2</span>' in badge


def test_badge_absent_with_zero_pending(admin):
    client, _, _, _, _ = admin

    assert BADGE_ID not in _html(client.get(OTHER_ADMIN_URL))
    assert BADGE_ID not in _html(client.get(PAGE_URL))


def test_badge_absent_with_hub_down_and_other_pages_still_render(admin):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(OPS, "hub_down")

    html = _html(client.get(OTHER_ADMIN_URL))

    assert BADGE_ID not in html
    assert 'id="AdminNavWebhooks"' in html


def test_badge_absent_with_unconfigured_hub(admin):
    client, _, _, app, hub = admin
    app.config["NOTIFS_BASE_URL"] = None

    html = _html(client.get(OTHER_ADMIN_URL))

    assert BADGE_ID not in html
    assert hub.stub.recorded() == []


def test_unknown_view_gives_no_badge_even_with_a_pending_card(admin):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "unknown_state")
    hub.stub.set_scenario(ACTIVITY, "not_set_up")

    assert BADGE_ID not in _html(client.get(PAGE_URL))

    webhooks_badge_cache.invalidate()
    # The nav processor's own lookup reaches the same answer.
    assert BADGE_ID not in _html(client.get(OTHER_ADMIN_URL))


# ---------------------------------------------------------------------------
# Hub call counts and the badge cache
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("scenario", [None, "not_set_up", "hub_down"])
def test_page_load_makes_exactly_one_hub_list_call(admin, scenario: str | None):
    client, _, _, _, hub = admin
    if scenario == "hub_down":
        hub.stub.set_scenario(OPS, scenario)
    elif scenario is not None:
        hub.stub.set_scenario(CONTACT, scenario)

    _html(client.get(PAGE_URL))

    assert _list_calls(hub) == 1


def test_page_fetch_writes_the_success_cache(admin):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "not_set_up")

    _html(client.get(PAGE_URL))
    badge = _badge_text(_html(client.get(OTHER_ADMIN_URL)))

    assert badge is not None
    assert '<span aria-hidden="true">1</span>' in badge
    assert _list_calls(hub) == 1


def test_page_fetch_writes_the_unknown_cache_for_fifteen_seconds(
    admin, monkeypatch: pytest.MonkeyPatch
):
    client, _, _, _, hub = admin
    clock = [1000.0]
    monkeypatch.setattr(webhooks_badge_cache, "_now", lambda: clock[0])
    hub.stub.set_scenario(OPS, "hub_down")

    _html(client.get(PAGE_URL))
    assert _list_calls(hub) == 1

    hub.stub.set_scenario(OPS, "active")
    hub.stub.set_scenario(CONTACT, "not_set_up")
    clock[0] += 14
    assert BADGE_ID not in _html(client.get(OTHER_ADMIN_URL))
    assert _list_calls(hub) == 1

    clock[0] += 2
    assert BADGE_ID in _html(client.get(OTHER_ADMIN_URL))
    assert _list_calls(hub) == 2


def test_failed_nav_lookup_is_cached_unknown_for_fifteen_seconds(
    admin, monkeypatch: pytest.MonkeyPatch
):
    client, _, _, _, hub = admin
    clock = [1000.0]
    monkeypatch.setattr(webhooks_badge_cache, "_now", lambda: clock[0])
    hub.stub.set_scenario(OPS, "hub_down")

    _html(client.get(OTHER_ADMIN_URL))
    _html(client.get(OTHER_ADMIN_URL))
    assert _list_calls(hub) == 1

    hub.stub.set_scenario(OPS, "active")
    hub.stub.set_scenario(CONTACT, "not_set_up")
    clock[0] += 16
    assert BADGE_ID in _html(client.get(OTHER_ADMIN_URL))
    assert _list_calls(hub) == 2


def test_raising_nav_lookup_gives_no_badge_and_is_cached_unknown(
    admin, monkeypatch: pytest.MonkeyPatch
):
    client, _, _, _, _ = admin
    clock = [1000.0]
    monkeypatch.setattr(webhooks_badge_cache, "_now", lambda: clock[0])

    def explode(**_kwargs: Any) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(webhooks_service, "load_destination_views", explode)

    assert BADGE_ID not in _html(client.get(OTHER_ADMIN_URL))
    cached = webhooks_badge_cache.get_count()
    assert cached is not None and cached.count is None

    clock[0] += 16
    assert webhooks_badge_cache.get_count() is None


def test_page_count_wins_over_a_differing_cache_entry(admin):
    client, _, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "not_set_up")
    webhooks_badge_cache.store(5)

    html = _html(client.get(PAGE_URL))

    badge = _badge_text(html)
    assert badge is not None
    assert '<span aria-hidden="true">1</span>' in badge
    cached = webhooks_badge_cache.get_count()
    assert cached is not None and cached.count == 1


def test_success_is_cached_for_sixty_seconds(admin, monkeypatch: pytest.MonkeyPatch):
    client, _, _, _, hub = admin
    clock = [1000.0]
    monkeypatch.setattr(webhooks_badge_cache, "_now", lambda: clock[0])
    hub.stub.set_scenario(CONTACT, "not_set_up")

    assert BADGE_ID in _html(client.get(OTHER_ADMIN_URL))
    hub.stub.set_scenario(CONTACT, "active")
    clock[0] += 59
    assert BADGE_ID in _html(client.get(OTHER_ADMIN_URL))
    assert _list_calls(hub) == 1

    clock[0] += 2
    assert BADGE_ID not in _html(client.get(OTHER_ADMIN_URL))
    assert _list_calls(hub) == 2


def test_successful_replace_invalidates_the_badge_cache(admin):
    client, csrf, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "not_set_up")

    assert BADGE_ID in _html(client.get(OTHER_ADMIN_URL))
    assert _replace(client, csrf).status_code == 200

    assert BADGE_ID not in _html(client.get(OTHER_ADMIN_URL))


def test_failed_replace_keeps_the_badge_cache(admin):
    client, csrf, _, _, hub = admin
    hub.stub.set_scenario(CONTACT, "not_set_up")

    assert BADGE_ID in _html(client.get(OTHER_ADMIN_URL))
    hub.stub.set_scenario(CONTACT, "patch_5xx")
    assert _replace(client, csrf).status_code == 503

    assert BADGE_ID in _html(client.get(OTHER_ADMIN_URL))


# ---------------------------------------------------------------------------
# Badge-cache module
# ---------------------------------------------------------------------------


def test_count_not_set_up_rules():
    def view(**overrides: Any):
        hub_view = {
            "name": CONTACT,
            "state": "active",
            "pending": False,
            "last_changed_by": "app",
            "last_changed_at": "2026-12-16T00:00:00Z",
            **overrides,
        }
        return derive_webhook_view(hub_view)

    pending = view(state="pending", pending=True)
    active = view()
    unknown = view(state=None)

    assert webhooks_badge_cache.count_not_set_up([pending, active]) == 1
    assert webhooks_badge_cache.count_not_set_up([active, active]) == 0
    assert webhooks_badge_cache.count_not_set_up([pending, None]) is None
    assert webhooks_badge_cache.count_not_set_up([pending, unknown]) is None
    assert webhooks_badge_cache.count_not_set_up([]) is None


def test_cache_distinguishes_a_miss_from_a_cached_unknown():
    assert webhooks_badge_cache.get_count() is None

    webhooks_badge_cache.store(None)
    cached = webhooks_badge_cache.get_count()
    assert cached is not None
    assert cached.count is None

    webhooks_badge_cache.invalidate()
    assert webhooks_badge_cache.get_count() is None
