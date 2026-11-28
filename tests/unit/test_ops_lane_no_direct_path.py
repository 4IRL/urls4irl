"""Pin that the workflow container has no direct (non-hub) path to Discord.

The ops alerts go through the notification hub (`scripts/notifs_hub.py`). These
tests scan the sources that build the workflow container for any leftover of the
old direct sender: the `restricted_curl` wrapper, the webhook env var and the
Discord URL. The `docker/` tree is not copied into the `web` image, so the
checks that read it skip there and run on the host and in CI.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from scripts import build_container_env, notify

pytestmark = pytest.mark.unit

REPO_ROOT: Path = Path(__file__).resolve().parents[2]
DOCKER_DIR: Path = REPO_ROOT / "docker"
SCRIPTS_DIR: Path = REPO_ROOT / "scripts"

FORBIDDEN_TOKENS: tuple[str, ...] = (
    "restricted_curl",
    "restricted-curl",
    "discord.com/api/webhooks",
    "notify-test",
)

SCANNED_SOURCES: tuple[Path, ...] = (
    SCRIPTS_DIR / "notify.py",
    SCRIPTS_DIR / "notifs_hub.py",
    SCRIPTS_DIR / "daily-docker.sh",
    SCRIPTS_DIR / "remote-object-storage.sh",
    DOCKER_DIR / "Dockerfile.Workflow",
)

needs_docker_dir = pytest.mark.skipif(
    not DOCKER_DIR.is_dir(),
    reason="docker/ is not copied into the web image; runs on the host and in CI",
)


@pytest.mark.parametrize(
    "source",
    SCANNED_SOURCES,
    ids=[path.name for path in SCANNED_SOURCES],
)
def test_workflow_sources_have_no_direct_sender_tokens(source: Path):
    """
    GIVEN a source file that builds or runs inside the workflow container
    WHEN its text is scanned
    THEN it names none of the direct-sender tokens.
    """
    if source.parent == DOCKER_DIR and not DOCKER_DIR.is_dir():
        pytest.skip("docker/ is not copied into the web image")

    text = source.read_text()

    leftovers = [token for token in FORBIDDEN_TOKENS if token in text]
    assert leftovers == []


@needs_docker_dir
def test_workflow_dockerfile_removes_curl_and_keeps_no_curl_shim():
    """
    GIVEN the workflow Dockerfile
    WHEN its text is read
    THEN curl is purged after the rclone install, and no curl.real rename or curl symlink exists.
    """
    text = (DOCKER_DIR / "Dockerfile.Workflow").read_text()

    assert "curl.real" not in text
    assert "ln -s" not in text
    assert "apt-get purge -y curl" in text
    assert text.index("rclone.org/install.sh") < text.index("apt-get purge -y curl")


def test_restricted_curl_script_is_deleted():
    """
    GIVEN the scripts directory
    WHEN looking for the Discord-only curl wrapper
    THEN scripts/restricted-curl.sh does not exist.
    """
    assert not (SCRIPTS_DIR / "restricted-curl.sh").exists()


@needs_docker_dir
def test_no_compose_workflow_service_lists_notification_url():
    """
    GIVEN every compose file under docker/
    WHEN reading the workflow service's secrets and environment
    THEN none of them lists NOTIFICATION_URL.
    """
    compose_files = sorted(DOCKER_DIR.glob("compose*.yaml"))
    assert compose_files
    workflow_files_seen = 0

    for compose_file in compose_files:
        services = yaml.safe_load(compose_file.read_text()).get("services", {})
        workflow = services.get("workflow")
        if workflow is None:
            continue
        workflow_files_seen += 1
        secrets = [
            entry if isinstance(entry, str) else entry.get("source", "")
            for entry in workflow.get("secrets", [])
        ]
        environment = workflow.get("environment", [])
        env_names = (
            list(environment)
            if isinstance(environment, dict)
            else [str(item).split("=", 1)[0] for item in environment]
        )
        assert "NOTIFICATION_URL" not in secrets, compose_file.name
        assert "NOTIFICATION_URL" not in env_names, compose_file.name

    assert workflow_files_seen >= 1, "no compose file defines a workflow service"


def test_notification_url_is_not_in_the_cron_env_allowlist():
    """
    GIVEN the cron environment allowlist
    WHEN checking for the webhook env var
    THEN NOTIFICATION_URL is not in ALLOW_VARS.
    """
    assert "NOTIFICATION_URL" not in build_container_env.ALLOW_VARS


@pytest.mark.parametrize("name", ["sanitize_message", "resolve_notification_env"])
def test_notify_has_no_direct_sender_helpers(name: str):
    """
    GIVEN the notify module
    WHEN looking up a helper that belonged to the direct Discord sender
    THEN it no longer exists.
    """
    assert not hasattr(notify, name)
