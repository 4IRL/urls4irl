import logging
import threading
import uuid

from flask import Flask

from backend.app_logger import error_log, sanitize_log_value
from backend.utils.strings.config_strs import CONFIG_ENVS
from scripts import notifs_hub

ACTIVITY_KEY_PREFIX = "activity:"
CONTACT_KEY_PREFIX = "contact:"
UNDELIVERED_KEY_PREFIX = "contact-undelivered:"
CONTACT_WAIT_SECONDS = 10
CONTACT_TIMEOUT_SECONDS = 15.0
UNDELIVERED_ALERT_TIMEOUT_SECONDS = 5.0
DELIVERED_STATE = "delivered"


def contact_delivered(result: notifs_hub.SendResult) -> bool:
    """Fail closed: True only for an accepted 202 whose deliveries are all delivered."""
    return (
        result.outcome == "ok"
        and len(result.delivery_states) > 0
        and all(state == DELIVERED_STATE for state in result.delivery_states)
    )


def send_activity(msg: str, idempotency_key: str) -> notifs_hub.SendResult:
    """Send one activity message through the hub; never raises, no direct fallback."""
    try:
        return notifs_hub.send_message(
            msg, idempotency_key=idempotency_key, kind="activity", channel="activity"
        )
    except Exception as send_error:  # noqa: BLE001 - a background ping must not raise
        logging.warning(
            sanitize_log_value(f"Activity send failed | {type(send_error).__name__}")
        )
        return notifs_hub.SendResult(False, "error")


def _build_contact_text(
    subject: str, content: str, contact_id: int, username: str | None
) -> str:
    head_and_tail = ("=-=" * 15) + "\n"
    msg = (
        f"{head_and_tail}"
        + f"**SUBJECT**\n{subject}\n\n**CONTENT**\n{content}\n"
        + f"\n----------\n*Contact ID*: {contact_id}\n"
    )
    msg += f"*Username*: {username}\n" if username is not None else "*Anonymous User*\n"
    msg += f"{head_and_tail}"
    return msg


def _alert_undelivered(contact_id: int, result: notifs_hub.SendResult) -> None:
    """One ops-lane alert for an unconfirmed contact entry; result only logged."""
    states = ",".join(result.delivery_states) or "none"
    error_log(
        f"contact_undelivered entry_id={contact_id} outcome={result.outcome} "
        f"delivery_states={states}"
    )
    notifs_hub.send_message(
        f"Contact entry {contact_id} not confirmed delivered "
        f"(outcome={result.outcome} states={states})",
        idempotency_key=f"{UNDELIVERED_KEY_PREFIX}{contact_id}",
        kind="contact_undelivered",
        channel="ops",
        timeout_seconds=UNDELIVERED_ALERT_TIMEOUT_SECONDS,
        ledger=False,
    )


class NotificationSender:
    def init_app(self, app: Flask) -> None:
        app.extensions[CONFIG_ENVS.NOTIFICATION_MODULE] = self

    def send_notification(
        self,
        msg: str = "",
    ) -> None:
        """Fire-and-forget activity message to the notification hub.

        One key per call, generated here on the request thread. Outside production
        the client logs a skip line synchronously and no thread starts.
        """
        idempotency_key = f"{ACTIVITY_KEY_PREFIX}{uuid.uuid4().hex}"

        if not notifs_hub.hub_enabled():
            send_activity(msg, idempotency_key)
            return

        thread = threading.Thread(
            target=send_activity, args=(msg, idempotency_key), daemon=True
        )
        thread.start()

    def send_contact_form_details(
        self, subject: str, content: str, contact_id: int, username: str | None
    ) -> bool:
        """Send a contact entry through the hub; True only when confirmed delivered."""
        try:
            result = notifs_hub.send_message(
                _build_contact_text(subject, content, contact_id, username),
                idempotency_key=f"{CONTACT_KEY_PREFIX}{contact_id}",
                kind="contact_form",
                channel="contact",
                wait_seconds=CONTACT_WAIT_SECONDS,
                timeout_seconds=CONTACT_TIMEOUT_SECONDS,
            )
            delivered = contact_delivered(result)
            if not delivered and notifs_hub.hub_enabled():
                _alert_undelivered(contact_id, result)
            return delivered
        except Exception as send_error:  # noqa: BLE001 - the contact flow must not raise
            logging.warning(
                sanitize_log_value(f"Contact send failed | {type(send_error).__name__}")
            )
            return False
