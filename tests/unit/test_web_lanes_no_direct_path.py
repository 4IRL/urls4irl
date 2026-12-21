"""Pin that the web has no direct (non-hub) path to Discord.

The activity and contact lanes go through the notification hub
(`scripts/notifs_hub.py`). These tests scan the web sources and compose files for
any leftover of the old direct sender, and the GitHub workflows for the webhook
secrets. The `docker/` and `.github/` trees are not copied into the `web` image, so
the checks that read them skip there and run on the host and in CI.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from backend.config import Config
from backend.extensions.notifications import notifications
from backend.utils.strings.config_strs import CONFIG_ENVS

pytestmark = pytest.mark.unit

REPO_ROOT: Path = Path(__file__).resolve().parents[2]
DOCKER_DIR: Path = REPO_ROOT / "docker"
BACKEND_DIR: Path = REPO_ROOT / "backend"
TESTS_DIR: Path = REPO_ROOT / "tests"
WORKFLOWS_DIR: Path = REPO_ROOT / ".github" / "workflows"

WEBHOOK_ENV_NAMES: tuple[str, ...] = ("NOTIFICATION_URL", "CONTACT_US_URL")

needs_docker_dir = pytest.mark.skipif(
    not DOCKER_DIR.is_dir(),
    reason="docker/ is not copied into the web image; runs on the host and in CI",
)
needs_workflows_dir = pytest.mark.skipif(
    not WORKFLOWS_DIR.is_dir(),
    reason=".github/ is not copied into the web image; runs on the host and in CI",
)


def _service_env_names(service: dict[str, Any]) -> list[str]:
    environment = service.get("environment", [])
    if isinstance(environment, dict):
        return list(environment)
    return [str(item).split("=", 1)[0] for item in environment]


def _service_env_value(service: dict[str, Any], name: str) -> str | None:
    environment = service.get("environment", [])
    if isinstance(environment, dict):
        value = environment.get(name)
        return None if value is None else str(value)
    for item in environment:
        key, _, value = str(item).partition("=")
        if key == name:
            return value
    return None


def test_notifications_module_has_no_direct_sender_tokens():
    """
    GIVEN the notifications module source
    WHEN its text is scanned
    THEN it names none of the direct-sender tokens.
    """
    text = Path(notifications.__file__).read_text()

    for token in (
        "requests",
        "discord.com/api/webhooks",
        "NOTIFICATION_URL",
        "CONTACT_US_URL",
        "TESTING NOTIFICATION",
    ):
        assert token not in text, token


def test_notifications_module_has_no_send_msg():
    """
    GIVEN the notifications module
    WHEN looking up the removed direct sender and its helpers
    THEN none of them exists.
    """
    for name in ("_send_msg", "NotificationType", "requests"):
        assert not hasattr(notifications, name), name
    sender = notifications.NotificationSender()
    for name in (
        "_modify_msg_if_not_in_production",
        "_notification_url",
        "_contact_form_url",
        "timeout",
    ):
        assert not hasattr(sender, name), name


def test_no_backend_file_reads_the_webhook_env():
    """
    GIVEN every Python file under backend/
    WHEN its text is scanned
    THEN none names NOTIFICATION_URL or CONTACT_US_URL.
    """
    offenders = [
        f"{path.relative_to(REPO_ROOT)}:{name}"
        for path in BACKEND_DIR.rglob("*.py")
        for name in WEBHOOK_ENV_NAMES
        if name in path.read_text()
    ]

    assert offenders == []


def test_config_and_config_strs_have_no_webhook_attribute():
    """
    GIVEN the Config class and the CONFIG_ENVS strings
    WHEN looking up the webhook names
    THEN neither carries them.
    """
    for name in WEBHOOK_ENV_NAMES:
        assert not hasattr(Config, name), name
        assert not hasattr(CONFIG_ENVS, name), name


@needs_docker_dir
@pytest.mark.parametrize("compose_name", ["compose.yaml", "compose.dev.yaml"])
def test_web_service_lists_neither_webhook_secret(compose_name: str):
    """
    GIVEN the prod and dev compose files
    WHEN reading the web service's secrets and the top-level secrets
    THEN neither webhook secret is listed or defined.
    """
    compose = yaml.safe_load((DOCKER_DIR / compose_name).read_text())
    web = compose["services"]["web"]
    secrets = [
        entry if isinstance(entry, str) else entry.get("source", "")
        for entry in web.get("secrets", [])
    ]

    for name in WEBHOOK_ENV_NAMES:
        assert name not in secrets, name
        assert name not in _service_env_names(web), name
        assert name not in compose.get("secrets", {}), name


@needs_workflows_dir
def test_no_workflow_references_the_webhook_secrets():
    """
    GIVEN every GitHub workflow
    WHEN its text is scanned
    THEN none names a webhook env or its repo secret, so deploys write no webhook files.
    """
    workflows = sorted(
        path for path in WORKFLOWS_DIR.iterdir() if path.suffix in (".yml", ".yaml")
    )
    assert workflows
    offenders = []
    for path in workflows:
        text = path.read_text()
        offenders.extend(
            f"{path.name}:{name}" for name in WEBHOOK_ENV_NAMES if name in text
        )

    assert offenders == []


@needs_docker_dir
def test_only_the_prod_compose_sets_production_true():
    """
    GIVEN every compose file
    WHEN reading PRODUCTION on the web and workflow services
    THEN only compose.yaml sets it to true, so no local/dev/built stack posts to the hub.
    """
    compose_files = sorted(DOCKER_DIR.glob("compose*.yaml"))
    assert compose_files
    prod_services_seen = 0

    for compose_file in compose_files:
        services = yaml.safe_load(compose_file.read_text()).get("services", {})
        for service_name in ("web", "workflow"):
            service = services.get(service_name)
            if service is None:
                continue
            value = _service_env_value(service, "PRODUCTION")
            is_true = value is not None and value.strip().lower() == "true"
            if compose_file.name == "compose.yaml":
                prod_services_seen += int(is_true)
            else:
                assert not is_true, f"{compose_file.name}:{service_name}"

    assert prod_services_seen >= 1


def test_test_fixtures_never_set_production_true_outside_a_monkeypatch():
    """
    GIVEN every conftest.py under tests/
    WHEN scanning for PRODUCTION=true
    THEN each occurrence is a monkeypatch (scoped to one test), never a bare environ write.
    """
    pattern = re.compile(r"PRODUCTION[\"']?\s*(?:,|=|:)\s*[\"']?true", re.IGNORECASE)
    offenders = [
        f"{path.relative_to(REPO_ROOT)}:{number}"
        for path in [
            *TESTS_DIR.rglob("conftest.py"),
            *(TESTS_DIR / "functional").rglob("*.py"),
        ]
        for number, line in enumerate(path.read_text().splitlines(), start=1)
        if pattern.search(line) and "monkeypatch" not in line
    ]

    assert offenders == []
