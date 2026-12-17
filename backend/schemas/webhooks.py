from __future__ import annotations

from typing import Literal

from flask import jsonify
from pydantic import Field

from backend.api_common.responses import FlaskResponse
from backend.schemas.base import BaseSchema
from backend.utils.strings.json_strs import STD_JSON_RESPONSE as STD_JSON


class WebhookDestinationView(BaseSchema):
    """What a webhook card shows and allows. Carries no URL in any form."""

    name: str = Field(description="Hub destination name")
    label: str = Field(description="Human label for the destination")
    display_state: Literal["not_set_up", "active", "disabled", "unknown"] = Field(
        description="State chip the card shows"
    )
    pending: bool = Field(description="True while the destination has no URL")
    disabled_by: Literal["app", "system", "operator", "unknown"] | None = Field(
        default=None, description="Who disabled it, when display_state is disabled"
    )
    disabled_reason: str | None = Field(
        default=None, description="Hub-supplied disable reason, when present"
    )
    locked: bool = Field(description="True when this app cannot change the state")
    can_replace: bool = Field(description="Whether a new URL may be saved")
    can_test: bool = Field(description="Whether a test message may be sent")
    last_changed_by: Literal["app", "operator"] | None = Field(
        default=None, description="Who last changed it; null when the hub's was invalid"
    )
    last_changed_at: str | None = Field(
        default=None,
        description="Hub RFC3339 timestamp, unchanged; the stale-check token",
    )


class WebhookStateResponse(BaseSchema):
    status: Literal["Success"] = Field(
        alias=STD_JSON.STATUS, description="Response status, always Success"
    )
    destination: WebhookDestinationView = Field(description="Current destination view")
    message: str | None = Field(
        default=None,
        alias=STD_JSON.MESSAGE,
        description="Result message (present on replace)",
    )

    def to_response(self, status_code: int = 200) -> FlaskResponse:
        # The view keeps its nulls (the frontend types them); only an absent
        # message is dropped.
        payload = self.model_dump(by_alias=True)
        if payload[STD_JSON.MESSAGE] is None:
            del payload[STD_JSON.MESSAGE]
        return jsonify(payload), status_code


class WebhookConflictResponse(BaseSchema):
    """Failure body that may carry the fresh view (replace 409 / 403)."""

    status: Literal["Failure"] = Field(
        alias=STD_JSON.STATUS, description="Error status, always Failure"
    )
    message: str = Field(alias=STD_JSON.MESSAGE, description="Curated error message")
    error_code: int = Field(
        alias=STD_JSON.ERROR_CODE, description="Application-specific error code"
    )
    destination: WebhookDestinationView | None = Field(
        default=None, description="Fresh destination view, when it could be read"
    )

    def to_response(self, status_code: int) -> FlaskResponse:
        payload = self.model_dump(by_alias=True)
        if payload["destination"] is None:
            del payload["destination"]
        return jsonify(payload), status_code


class WebhookTestResponse(BaseSchema):
    status: Literal["Success"] = Field(
        alias=STD_JSON.STATUS, description="Response status, always Success"
    )
    outcome: Literal["delivered", "queued", "dead", "none"] = Field(
        description="Delivery outcome of the test message"
    )
    http_status: int | None = Field(
        default=None, description="Discord's status code for delivered/dead outcomes"
    )
    message: str = Field(alias=STD_JSON.MESSAGE, description="Curated result message")

    def to_response(self, status_code: int = 200) -> FlaskResponse:
        return jsonify(self.model_dump(by_alias=True)), status_code
