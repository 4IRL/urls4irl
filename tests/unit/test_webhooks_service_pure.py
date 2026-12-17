"""Pure unit tests for the webhooks screen: state derivation, URL allowlist, schemas."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ValidationError

from backend.admin.webhooks_service import (
    _test_message,
    check_webhook_url,
    derive_webhook_view,
)
from backend.schemas.requests.webhooks import (
    WebhookReplaceRequest,
    WebhookStateQuery,
    WebhookTestRequest,
)
from backend.utils.strings.admin_portal_strs import ADMIN_ACTION_STRINGS

pytestmark = pytest.mark.unit

CHANGED_AT = "2026-12-16T10:00:00Z"
MASKED = "https://discord.com/****"


def _hub_view(**overrides: Any) -> dict[str, Any]:
    view: dict[str, Any] = {
        "name": "urls4irl_contact",
        "state": "active",
        "pending": False,
        "enabled": True,
        "disabled_by": None,
        "disabled_reason": None,
        "last_changed_by": "app",
        "last_changed_at": CHANGED_AT,
        "secrets": {"webhook_url": MASKED},
    }
    view.update(overrides)
    return view


def _flags(view: Any) -> tuple[bool, bool, bool]:
    return view.locked, view.can_replace, view.can_test


def test_active_row():
    view = derive_webhook_view(_hub_view())

    assert view.display_state == "active"
    assert view.label == "Contact form"
    assert view.disabled_by is None
    assert _flags(view) == (False, True, True)
    assert view.last_changed_by == "app"
    assert view.last_changed_at == CHANGED_AT


def test_not_set_up_row():
    view = derive_webhook_view(
        _hub_view(state="pending", pending=True, enabled=False, secrets=None)
    )

    assert view.display_state == "not_set_up"
    assert view.pending is True
    assert _flags(view) == (False, True, False)


@pytest.mark.parametrize("disabled_by", ["app", "system"])
@pytest.mark.parametrize("pending", [False, True])
def test_disabled_by_app_or_system_is_replaceable(disabled_by: str, pending: bool):
    view = derive_webhook_view(
        _hub_view(state="disabled", disabled_by=disabled_by, pending=pending)
    )

    assert view.display_state == "disabled"
    assert view.disabled_by == disabled_by
    assert view.pending is pending
    assert _flags(view) == (False, True, False)


@pytest.mark.parametrize("disabled_by", ["operator", None, "weird"])
@pytest.mark.parametrize("pending", [False, True])
def test_disabled_by_operator_or_unrecognised_is_locked(
    disabled_by: str | None, pending: bool
):
    view = derive_webhook_view(
        _hub_view(state="disabled", disabled_by=disabled_by, pending=pending)
    )

    assert view.display_state == "disabled"
    assert view.disabled_by == (disabled_by if disabled_by == "operator" else "unknown")
    assert _flags(view) == (True, False, False)


def test_disabled_reason_non_string_becomes_none():
    view = derive_webhook_view(
        _hub_view(state="disabled", disabled_by="app", disabled_reason=5)
    )

    assert view.disabled_reason is None


def test_unrecognised_state_is_unknown():
    view = derive_webhook_view(_hub_view(state="mystery"))

    assert view.display_state == "unknown"
    assert _flags(view) == (True, False, False)
    assert view.last_changed_by == "app"
    assert view.last_changed_at == CHANGED_AT


_BAD_REQUIRED_FIELDS: list[dict[str, Any]] = [
    {"last_changed_by": "system"},
    {"last_changed_by": None},
    {"last_changed_by": "missing"},
    {"last_changed_at": None},
    {"last_changed_at": ""},
    {"last_changed_at": "missing"},
    {"pending": "missing"},
    {"pending": "yes"},
    {"state": "missing"},
    {"state": None},
]


def _apply(overrides: dict[str, Any]) -> dict[str, Any]:
    view = _hub_view()
    for key, value in overrides.items():
        if value == "missing":
            del view[key]
        else:
            view[key] = value
    return view


_FAIL_CLOSED_CASES: list[dict[str, Any]] = _BAD_REQUIRED_FIELDS + [
    {"state": "disabled", "disabled_by": "app", **bad}
    for bad in _BAD_REQUIRED_FIELDS
    if "state" not in bad
]


@pytest.mark.parametrize("overrides", _FAIL_CLOSED_CASES)
def test_missing_or_invalid_required_field_fails_closed(overrides: dict[str, Any]):
    """Each case is unknown, even when the state is a replaceable disabled one."""
    view = derive_webhook_view(_apply(overrides))

    assert view.display_state == "unknown"
    assert _flags(view) == (True, False, False)
    assert view.disabled_by is None


def test_invalid_hub_values_are_not_echoed_but_valid_ones_are_kept():
    view = derive_webhook_view(_hub_view(last_changed_by="system"))

    assert view.last_changed_by is None
    assert view.last_changed_at == CHANGED_AT

    view = derive_webhook_view(_hub_view(last_changed_at=""))

    assert view.last_changed_by == "app"
    assert view.last_changed_at is None


def test_view_never_carries_a_url():
    dumped = derive_webhook_view(_hub_view()).model_dump_json()

    assert MASKED not in dumped
    assert "secrets" not in dumped
    assert "webhook_url" not in dumped


@pytest.mark.parametrize(
    "url",
    [
        "https://discord.com/api/webhooks/1/abc",
        "https://discordapp.com/api/webhooks/1/abc",
        "https://ptb.discord.com/api/webhooks/1/abc",
        "https://canary.discord.com/api/webhooks/1/abc",
        "HTTPS://DISCORD.COM/api/webhooks/1/abc",
        "https://discord.com:443/api/webhooks/1/abc",
    ],
)
def test_allowlist_accepts(url: str):
    assert check_webhook_url(url) is True


@pytest.mark.parametrize(
    "url",
    [
        "https://discord.com.evil.example/x",
        "https://evildiscord.com/x",
        "https://discord.com@evil.example/x",
        "https://user:pass@discord.com/x",
        "https://user@discord.com/x",
        "http://discord.com/api/webhooks/1/abc",
        "ftp://discord.com/x",
        "discord.com/api/webhooks/1/abc",
        "https://discord.com:8443/x",
        "https://discord.com:notaport/x",
        "https:///api/webhooks/1/abc",
        "https://example.com/api/webhooks/1/abc",
        "https://sub.discord.com/x",
        "https://discord.com/x y",
        "https://discord.com/x\n",
        "",
    ],
)
def test_allowlist_rejects(url: str):
    assert check_webhook_url(url) is False


def test_replace_request_trims_whitespace():
    request = WebhookReplaceRequest.model_validate(
        {
            "destination": "urls4irl_contact",
            "webhook_url": "  https://discord.com/api/webhooks/1/abc \n",
            "expected_last_changed_at": CHANGED_AT,
            "overwrite": False,
        }
    )

    assert request.webhook_url == "https://discord.com/api/webhooks/1/abc"


@pytest.mark.parametrize("bad_url", ["", "   ", "x" * 2049])
def test_replace_request_rejects_empty_and_overlong_url(bad_url: str):
    with pytest.raises(ValidationError):
        WebhookReplaceRequest.model_validate(
            {
                "destination": "urls4irl_contact",
                "webhook_url": bad_url,
                "expected_last_changed_at": CHANGED_AT,
                "overwrite": False,
            }
        )


def test_replace_request_accepts_max_length_url():
    request = WebhookReplaceRequest.model_validate(
        {
            "destination": "urls4irl_activity",
            "webhook_url": "x" * 2048,
            "expected_last_changed_at": CHANGED_AT,
            "overwrite": True,
        }
    )

    assert len(request.webhook_url) == 2048


@pytest.mark.parametrize("name", ["urls4irl_ops", "other", "", None])
def test_destination_is_limited_to_the_two_names(name: str | None):
    with pytest.raises(ValidationError):
        WebhookTestRequest.model_validate({"destination": name})
    with pytest.raises(ValidationError):
        WebhookStateQuery.model_validate({"destination": name})


def test_delivered_test_without_status_does_not_format_none():
    message = _test_message("delivered", None)
    assert message == ADMIN_ACTION_STRINGS.WEBHOOK_TEST_DELIVERED_NO_STATUS
    assert "None" not in message


def test_delivered_test_with_status_includes_it():
    assert "204" in _test_message("delivered", 204)


def test_replace_request_requires_all_fields():
    with pytest.raises(ValidationError):
        WebhookReplaceRequest.model_validate(
            {"destination": "urls4irl_contact", "webhook_url": "https://discord.com/x"}
        )
