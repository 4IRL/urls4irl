from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

WebhookDestinationName = Literal["urls4irl_contact", "urls4irl_activity"]

WEBHOOK_URL_MAX_LENGTH: int = 2048


class WebhookStateQuery(BaseModel):
    destination: WebhookDestinationName = Field(
        description="Hub-held destination to read (contact or activity only)."
    )


class WebhookReplaceRequest(BaseModel):
    destination: WebhookDestinationName = Field(
        description="Hub-held destination to fill (contact or activity only)."
    )
    webhook_url: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=WEBHOOK_URL_MAX_LENGTH
        ),
    ] = Field(
        description=(
            "Discord webhook URL, trimmed. Never echoed, stored or logged by "
            "urls4irl. The host allowlist is applied by the service, not here."
        )
    )
    expected_last_changed_at: str = Field(
        description=(
            "The destination's last_changed_at as the page loaded it (stale check)."
        )
    )
    overwrite: bool = Field(
        description="Replace even when the destination changed since it was loaded."
    )


class WebhookTestRequest(BaseModel):
    destination: WebhookDestinationName = Field(
        description="Hub-held destination to send a test message to."
    )
