"""Unit tests pinning the Makefile's Compose profile wiring via `make -n` dry runs.

A dry run prints each recipe line without executing it, so these tests need no
Docker, mise or running stack: they assert on the compose commands `up`,
`up-built`, `down`, `build` and `restart` would run, and on the parse-time
validation of `p=` / `c=`. The profile map itself is pinned by
`test_compose_profiles.py`.

The Makefile is not copied into the `web` image and the image has no `make`, so
these tests skip inside the container and run host-side (and in CI's unit job).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.unit.worktree_test_utils import (
    TempPrimary,
    add_linked_worktree,
    build_temp_primary,
)

REPO_ROOT: Path = Path(__file__).resolve().parents[2]
MAKEFILE: Path = REPO_ROOT / "Makefile"
MAKE_BINARY: str | None = shutil.which("make")
GIT_BINARY: str | None = shutil.which("git")
MISE_BINARY: str | None = shutil.which("mise")

pytestmark = [
    pytest.mark.unit,
    pytest.mark.skipif(
        MAKE_BINARY is None or not MAKEFILE.is_file(),
        reason="needs `make` and the repo Makefile (absent inside the web container)",
    ),
]

# Inherited make state (e.g. pytest launched from a make recipe) must not leak an outer p/c/d/f/m/n/args (make
# exports command-line variables to recipes, so `make test-host-static f=…` would otherwise reach every dry run),
# or an outer worktree identity / port choice, into the dry run.
INHERITED_MAKE_VARIABLES: frozenset[str] = frozenset(
    {
        "MAKEFLAGS",
        "MFLAGS",
        "MAKELEVEL",
        "MAKEOVERRIDES",
        "p",
        "c",
        "d",
        "e",
        "run",
        "f",
        "m",
        "n",
        "args",
        "U4I_SLUG",
        "U4I_PRIMARY",
        "U4I_WEB_PORT",
        "U4I_VITE_PORT",
        "U4I_TOKEN_DIR",
        "U4I_MEMORY_WAIT",
        "U4I_SETTLE_SECONDS",
        "base",
        "name",
        "b",
        "from",
        "AFFECTED_INT",
        "AFFECTED_UI",
        "AFFECTED_HOST_STATIC",
        "AFFECTED_MARKERS",
    }
)
SLUGGED_NAME_PATTERN: re.Pattern[str] = re.compile(r"\b(?:web|vite|u4i)-[a-z0-9-]*")
ALL_PROFILES_FLAG: str = "--profile '*'"


def _dry_run(
    *make_args: str, extra_env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    assert MAKE_BINARY is not None
    clean_env = {
        name: value
        for name, value in os.environ.items()
        if name not in INHERITED_MAKE_VARIABLES
    }
    return subprocess.run(
        [MAKE_BINARY, "--no-print-directory", "-n", *make_args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env={**clean_env, **(extra_env or {})},
        check=False,
    )


def _successful_dry_run(*make_args: str) -> str:
    result = _dry_run(*make_args)
    assert result.returncode == 0, result.stderr
    return result.stdout


def _single_line_containing(output: str, marker: str) -> str:
    matching_lines = [line for line in output.splitlines() if marker in line]
    assert len(matching_lines) == 1, (
        f"expected one line containing {marker!r}, got: {matching_lines}"
    )
    return matching_lines[0]


def _compose_up_line(output: str) -> str:
    return _single_line_containing(output, " up --build ")


def _profile_narrow_config_line(output: str) -> str:
    return _single_line_containing(output, " config --services")


def test_up_with_ui_profile_passes_it_to_compose() -> None:
    up_line = _compose_up_line(_successful_dry_run("up", "p=ui"))
    assert "--profile ui " in up_line


def test_up_without_profile_starts_only_the_core() -> None:
    output = _successful_dry_run("up")
    assert "--profile" not in _compose_up_line(output)
    assert "--profile" not in _profile_narrow_config_line(output)


@pytest.mark.parametrize(
    ("make_args", "expected_profile"),
    [
        pytest.param(("up-built",), "ui", id="defaults-to-ui"),
        pytest.param(("up-built", "p=full"), "full", id="explicit-full"),
    ],
)
def test_up_built_narrows_and_starts_the_same_profile(
    make_args: tuple[str, ...], expected_profile: str
) -> None:
    output = _successful_dry_run(*make_args)
    expected_flag = f"--profile {expected_profile} "
    assert expected_flag in _profile_narrow_config_line(output)
    up_line = _compose_up_line(output)
    assert "-f docker/compose.built.yaml" in up_line
    assert expected_flag in up_line


@pytest.mark.parametrize(
    ("profile_value", "expected_message"),
    [
        pytest.param("bogus", "p must be one of", id="unknown-profile"),
        pytest.param("ui full", "p takes one profile", id="two-profiles"),
    ],
)
def test_up_rejects_invalid_profile(profile_value: str, expected_message: str) -> None:
    result = _dry_run("up", f"p={profile_value}")
    assert result.returncode != 0
    assert expected_message in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize(
    ("make_target", "variable_name", "expected_message"),
    [
        pytest.param("up", "p", "p must not contain '$'", id="p"),
        pytest.param("restart", "c", "c must not contain '$'", id="c"),
        pytest.param("endpoint-info", "e", "e must not contain '$'", id="e"),
        pytest.param("test-artifacts", "run", "run must not contain '$'", id="run"),
        pytest.param(
            "affected-markers", "base", "base must not contain '$'", id="base"
        ),
        pytest.param(
            "test-affected",
            "AFFECTED_INT",
            "AFFECTED_INT must not contain '$'",
            id="affected-int",
        ),
        pytest.param(
            "test-affected",
            "AFFECTED_UI",
            "AFFECTED_UI must not contain '$'",
            id="affected-ui",
        ),
        pytest.param(
            "up", "U4I_WEB_PORT", "U4I_WEB_PORT must not contain '$'", id="web-port"
        ),
        pytest.param(
            "up", "U4I_VITE_PORT", "U4I_VITE_PORT must not contain '$'", id="vite-port"
        ),
        pytest.param(
            "test-file",
            "U4I_TOKEN_DIR",
            "U4I_TOKEN_DIR must not contain '$'",
            id="token-dir",
        ),
        pytest.param(
            "test-file",
            "U4I_MEMORY_WAIT",
            "U4I_MEMORY_WAIT must not contain '$'",
            id="memory-wait",
        ),
        pytest.param(
            "test-file",
            "U4I_SETTLE_SECONDS",
            "U4I_SETTLE_SECONDS must not contain '$'",
            id="settle-seconds",
        ),
    ],
)
@pytest.mark.parametrize(
    "function_syntax",
    [
        pytest.param("$({call})", id="parens"),
        pytest.param("${{{call}}}", id="braces"),
    ],
)
def test_dollar_bearing_variable_is_rejected_before_expansion(
    tmp_path: Path,
    make_target: str,
    variable_name: str,
    expected_message: str,
    function_syntax: str,
) -> None:
    probe_file = tmp_path / "probe"
    payload = function_syntax.format(call=f"shell touch {probe_file}")
    result = _dry_run(make_target, f"{variable_name}=ui{payload}")
    assert result.returncode != 0
    assert expected_message in result.stderr
    assert not probe_file.exists(), "the embedded $(shell …) ran before the guard"


def test_restart_requires_a_service() -> None:
    result = _dry_run("restart")
    assert result.returncode != 0
    assert "c=<service> is required" in result.stderr


def test_restart_reaches_every_profile() -> None:
    restart_line = _single_line_containing(
        _successful_dry_run("restart", "c=vite"), " restart "
    )
    assert f"{ALL_PROFILES_FLAG} restart vite" in restart_line


@pytest.mark.parametrize("hub_service", ["db", "playwright"])
def test_restart_rejects_hub_services(hub_service: str) -> None:
    result = _dry_run("restart", f"c={hub_service}")
    assert result.returncode != 0
    assert f"make hub-restart c={hub_service}" in result.stderr


def test_hub_restart_targets_the_hub_project() -> None:
    restart_line = _single_line_containing(
        _successful_dry_run("hub-restart", "c=playwright"), " restart "
    )
    assert f"-p u4i-hub-{os.getuid()} " in restart_line
    assert restart_line.endswith("compose.hub.yaml restart playwright")


@pytest.mark.parametrize(
    ("make_args", "expected_message"),
    [
        pytest.param(("hub-restart",), "c=<service> is required", id="missing"),
        pytest.param(("hub-restart", "c=web"), "c must be one of", id="spoke-service"),
    ],
)
def test_hub_restart_rejects_non_hub_services(
    make_args: tuple[str, ...], expected_message: str
) -> None:
    result = _dry_run(*make_args)
    assert result.returncode != 0
    assert expected_message in result.stderr


def test_logs_requires_a_service() -> None:
    result = _dry_run("logs")
    assert result.returncode != 0
    assert "c=<service> is required" in result.stderr


def test_logs_targets_the_spoke_project() -> None:
    logs_line = _single_line_containing(
        _successful_dry_run("logs", "c=cloudflared", "U4I_SLUG=wt-a"), " logs "
    )
    assert "-p u4i-wt-a " in logs_line
    assert "compose.hub.yaml" not in logs_line
    assert logs_line.endswith(f"{ALL_PROFILES_FLAG} logs cloudflared")


@pytest.mark.parametrize("hub_service", ["db", "playwright"])
def test_logs_rejects_hub_services(hub_service: str) -> None:
    result = _dry_run("logs", f"c={hub_service}")
    assert result.returncode != 0
    assert "is a hub service" in result.stderr


@pytest.mark.parametrize("make_target", ["down", "build"])
def test_lifecycle_targets_reach_every_profile(make_target: str) -> None:
    lifecycle_line = _single_line_containing(
        _successful_dry_run(make_target), f" {make_target}"
    )
    assert lifecycle_line.endswith(f"{ALL_PROFILES_FLAG} {make_target}")


def test_stack_info_sanitizes_slug_for_project_and_aliases() -> None:
    output = _successful_dry_run("stack-info", "U4I_SLUG=Feature.X_y")
    for expected_name in ("u4i-feature-x-y", "web-feature-x-y", "vite-feature-x-y"):
        assert expected_name in output


def test_stack_info_strips_trailing_dashes_from_aliases() -> None:
    output = _successful_dry_run("stack-info", "U4I_SLUG=wt-a.")
    assert "web-wt-a" in output
    assert "vite-wt-a" in output
    slugged_names = SLUGGED_NAME_PATTERN.findall(output)
    assert slugged_names, output
    assert not [name for name in slugged_names if name.endswith("-")], slugged_names


def test_stack_info_names_the_per_user_hub() -> None:
    output = _successful_dry_run("stack-info")
    assert f"u4i-hub-{os.getuid()}" in output
    assert f"u4i-shared-{os.getuid()}" in output


def test_stack_info_truncates_slug_without_a_trailing_dash() -> None:
    # 39 kept chars + "-.-x": the 40-char cut lands on a dash, which must then be stripped.
    output = _successful_dry_run("stack-info", f"U4I_SLUG={'a' * 39}-.-x")
    assert re.search(rf"web-{'a' * 39}(?![a-z0-9-])", output), output


def test_slug_with_a_quote_is_sanitized() -> None:
    output = _successful_dry_run("stack-info", "U4I_SLUG=a'b")
    assert "u4i-a-b" in output


def test_slug_that_sanitizes_to_empty_is_rejected() -> None:
    result = _dry_run("stack-info", "U4I_SLUG=...")
    assert result.returncode != 0
    assert "U4I_SLUG" in result.stderr


def test_worktree_init_is_a_noop_in_the_primary_clone() -> None:
    output = _successful_dry_run("worktree-init", "U4I_PRIMARY=1")
    assert "worktree-init: primary clone, nothing to link" in output
    assert not [line for line in output.splitlines() if "ln " in line]


def test_worktree_init_links_env_and_secrets_from_the_primary() -> None:
    output = _successful_dry_run("worktree-init", "U4I_PRIMARY=")
    link_lines = [line for line in output.splitlines() if "ln -s" in line]
    assert any(".env" in line for line in link_lines), output
    assert any("secrets" in line for line in link_lines), output


@pytest.mark.parametrize("linked_path", [".env", "secrets"])
def test_worktree_init_reports_each_link_it_creates(linked_path: str) -> None:
    output = _successful_dry_run("worktree-init", "U4I_PRIMARY=")
    link_line = _single_line_containing(output, f'/{linked_path}" {linked_path}')
    link_message = re.search(
        rf'echo "worktree-init: linked {re.escape(linked_path)} -> (\S+)"', link_line
    )
    assert link_message is not None, link_line
    assert link_message.group(1).endswith(f"/{linked_path}"), link_line
    assert f'ln -s "{link_message.group(1)}" {linked_path} && echo' in link_line


def test_worktree_init_fails_on_missing_env_but_skips_missing_secrets() -> None:
    output = _successful_dry_run("worktree-init", "U4I_PRIMARY=")
    link_lines = [line for line in output.splitlines() if "ln -s" in line]
    assert len(link_lines) == 2, link_lines
    env_line, secrets_line = link_lines
    assert "/.env" in env_line and "exit 1" in env_line, env_line
    assert "/secrets" in secrets_line and "exit 1" not in secrets_line, secrets_line
    for link_line in link_lines:
        assert "leaving it" in link_line, link_line
        assert "broken symlink" in link_line, link_line


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
@pytest.mark.parametrize("linked_path", [".env", "secrets"])
def test_worktree_init_links_are_gitignored(linked_path: str) -> None:
    # --no-index treats a nonexistent path as a plain file: exactly how git sees the symlink worktree-init creates.
    assert GIT_BINARY is not None
    result = subprocess.run(
        [GIT_BINARY, "check-ignore", "-q", "--no-index", linked_path],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"{linked_path} is not gitignored: {result.stderr}"


def _ports_resolve_line(output: str) -> str:
    return _single_line_containing(output, "spoke_ports.py resolve")


def test_up_resolves_ports_before_starting() -> None:
    output = _successful_dry_run("up", "U4I_SLUG=wt-a")
    lines = output.splitlines()
    resolve_line = _ports_resolve_line(output)
    assert "--project u4i-wt-a " in resolve_line
    assert lines.index(resolve_line) < lines.index(_compose_up_line(output))


def test_explicit_port_is_forwarded() -> None:
    resolve_line = _ports_resolve_line(_successful_dry_run("up", "U4I_WEB_PORT=9001"))
    assert "--web-port '9001' " in resolve_line
    assert "--vite-port" not in resolve_line


def test_ui_up_resolves_ports_before_starting_vite() -> None:
    # test-functional reaches _ui-up with no $(MAKE) recursion, so a dry run stays side-effect free.
    output = _successful_dry_run("test-functional")
    lines = output.splitlines()
    resolve_index = lines.index(_ports_resolve_line(output))
    ui_up_line = _single_line_containing(output, "--profile ui up -d --wait web vite")
    assert resolve_index < lines.index(ui_up_line)


def test_ui_up_starts_hub_playwright_first() -> None:
    output = _successful_dry_run("test-functional")
    lines = output.splitlines()
    playwright_up_line = _hub_playwright_up_line(output)
    ui_up_line = _single_line_containing(output, "--profile ui up -d --wait web vite")
    assert lines.index(playwright_up_line) < lines.index(ui_up_line)
    assert "playwright" not in ui_up_line


@pytest.mark.parametrize("make_target", ["up-built", "start-built", "tunnel"])
def test_other_stack_starts_resolve_ports(make_target: str) -> None:
    output = _successful_dry_run(make_target)
    lines = output.splitlines()
    resolve_index = lines.index(_ports_resolve_line(output))
    first_compose_index = next(
        index for index, line in enumerate(lines) if "docker compose" in line
    )
    assert resolve_index < first_compose_index


def test_stack_info_shows_the_resolved_ports() -> None:
    assert "spoke_ports.py show" in _successful_dry_run("stack-info")


def test_setup_runs_worktree_init_first() -> None:
    # Static text check, never `make -n setup`: its `$(MAKE)` recipe lines run for real even under -n.
    setup_lines = [
        line for line in MAKEFILE.read_text().splitlines() if line.startswith("setup:")
    ]
    assert len(setup_lines) == 1, setup_lines
    prerequisites = setup_lines[0].split(":", 1)[1].split("##", 1)[0].split()
    assert prerequisites and prerequisites[0] == "worktree-init", prerequisites


HUB_FILE_MARKER: str = "compose.hub.yaml"


def _hub_lines(output: str) -> list[str]:
    return [line for line in output.splitlines() if HUB_FILE_MARKER in line]


def _hub_db_up_line(output: str) -> str:
    return _single_line_containing(output, " up -d --wait --no-recreate db")


def _hub_playwright_up_line(output: str) -> str:
    return _single_line_containing(output, " up -d --wait --no-recreate playwright")


def _primary_root() -> str:
    assert GIT_BINARY is not None
    common_dir = subprocess.run(
        [GIT_BINARY, "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return str(Path(common_dir).parent)


def test_spoke_compose_passes_the_project_name() -> None:
    up_line = _compose_up_line(_successful_dry_run("up", "U4I_SLUG=wt-a"))
    assert "-p u4i-wt-a " in up_line
    assert HUB_FILE_MARKER not in up_line


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_up_ensures_the_hub_first() -> None:
    output = _successful_dry_run("up")
    lines = output.splitlines()
    hub_db_line = _hub_db_up_line(output)
    assert f"-f {_primary_root()}/docker/{HUB_FILE_MARKER}" in hub_db_line
    assert "--build" not in hub_db_line
    # --no-deps: `run` must never recreate a diverged db that `--no-recreate db` just left alone.
    cluster_init_line = _single_line_containing(
        output, " run --rm --no-deps cluster-init"
    )
    up_index = lines.index(_compose_up_line(output))
    assert lines.index(hub_db_line) < lines.index(cluster_init_line) < up_index
    assert not [line for line in _hub_lines(output) if "--build" in line]


def test_up_with_a_profile_starts_hub_playwright() -> None:
    output = _successful_dry_run("up", "p=ui")
    lines = output.splitlines()
    playwright_up_line = _hub_playwright_up_line(output)
    assert HUB_FILE_MARKER in playwright_up_line
    assert lines.index(playwright_up_line) < lines.index(_compose_up_line(output))


def test_bare_up_leaves_hub_playwright_alone() -> None:
    output = _successful_dry_run("up")
    assert not [line for line in _hub_lines(output) if "playwright" in line]


def test_built_stack_starts_hub_playwright() -> None:
    # Attached up-built streams logs until Ctrl-C and never reaches a trailing line, so playwright starts first.
    output = _successful_dry_run("up-built")
    lines = output.splitlines()
    first_spoke_compose_index = next(
        index
        for index, line in enumerate(lines)
        if "docker compose" in line and HUB_FILE_MARKER not in line
    )
    assert lines.index(_hub_playwright_up_line(output)) < first_spoke_compose_index


def _assert_hub_playwright_starts_after_web_is_healthy(output: str) -> None:
    # The idle clock starts at container start, so a long rebuild must not eat it before pytest connects.
    lines = output.splitlines()
    web_wait_line = _single_line_containing(output, " up --wait web")
    assert lines.index(_hub_playwright_up_line(output)) > lines.index(web_wait_line)
    assert lines.index(_hub_db_up_line(output)) < lines.index(_compose_up_line(output))


def test_up_built_d1_starts_hub_playwright_last() -> None:
    _assert_hub_playwright_starts_after_web_is_healthy(
        _successful_dry_run("up-built", "d=1")
    )


def test_start_built_starts_hub_playwright_last() -> None:
    _assert_hub_playwright_starts_after_web_is_healthy(
        _successful_dry_run("start-built")
    )


def _pytest_exec_line(output: str) -> str:
    return _single_line_containing(output, "python -m pytest")


@pytest.mark.parametrize("make_target", ["test-marker", "test-marker-parallel"])
@pytest.mark.parametrize(
    "marker",
    [
        "splash_ui",
        "splash_ui or home_ui",
        "(splash_ui or home_ui) and not slow",
        "admin_webhooks_ui",
    ],
)
def test_ui_marker_starts_hub_playwright(make_target: str, marker: str) -> None:
    output = _successful_dry_run(make_target, f"m={marker}")
    lines = output.splitlines()
    assert lines.index(_hub_playwright_up_line(output)) < lines.index(
        _pytest_exec_line(output)
    )


@pytest.mark.parametrize(
    "make_target", ["test-integration", "test-integration-parallel"]
)
def test_integration_suites_exclude_the_admin_webhooks_ui_marker(
    make_target: str,
) -> None:
    output = _successful_dry_run(make_target)
    assert "not admin_webhooks_ui" in _pytest_exec_line(output)


@pytest.mark.parametrize(
    "make_target",
    [
        "test-functional",
        "test-functional-built",
        "test-ui-parallel",
        "test-ui-parallel-built",
    ],
)
def test_ui_suites_include_the_admin_webhooks_ui_marker(make_target: str) -> None:
    output = _successful_dry_run(make_target)
    pytest_line = _pytest_exec_line(output)
    assert "or admin_webhooks_ui" in pytest_line
    assert "not admin_webhooks_ui" not in pytest_line


@pytest.mark.parametrize("make_target", ["test-marker", "test-marker-parallel"])
@pytest.mark.parametrize("marker", ["unit", "tags"])
def test_integration_marker_leaves_hub_playwright_alone(
    make_target: str, marker: str
) -> None:
    output = _successful_dry_run(make_target, f"m={marker}")
    assert not [line for line in _hub_lines(output) if "playwright" in line]


@pytest.mark.parametrize("make_target", ["test-file", "test-file-parallel"])
@pytest.mark.parametrize(
    "path_args",
    [
        pytest.param(("f=tests/functional/splash_ui/test_x.py",), id="functional-file"),
        pytest.param(("f=tests",), id="whole-tree"),
        pytest.param(("f=./tests",), id="dot-slash-whole-tree"),
        pytest.param((), id="no-path"),
    ],
)
def test_functional_file_starts_hub_playwright(
    make_target: str, path_args: tuple[str, ...]
) -> None:
    ui_output = _successful_dry_run(make_target, *path_args)
    ui_lines = ui_output.splitlines()
    assert ui_lines.index(_hub_playwright_up_line(ui_output)) < ui_lines.index(
        _pytest_exec_line(ui_output)
    )


@pytest.mark.parametrize("make_target", ["test-file", "test-file-parallel"])
def test_unit_file_leaves_hub_playwright_alone(make_target: str) -> None:
    unit_output = _successful_dry_run(make_target, "f=tests/unit/test_capacity.py")
    assert not [line for line in _hub_lines(unit_output) if "playwright" in line]


def test_playwright_rebuild_builds_then_force_recreates() -> None:
    output = _successful_dry_run("playwright-rebuild")
    lines = output.splitlines()
    hub_lines = _hub_lines(output)
    build_line = next(line for line in hub_lines if line.endswith(" build playwright"))
    recreate_line = _single_line_containing(
        output, " up -d --wait --force-recreate playwright"
    )
    assert HUB_FILE_MARKER in recreate_line
    assert lines.index(build_line) < lines.index(recreate_line)
    assert not [line for line in hub_lines if "--build" in line]
    assert not [
        line
        for line in lines
        if "docker compose" in line and HUB_FILE_MARKER not in line
    ]


def test_playwright_lifecycle_builds_the_image_before_running_the_harness() -> None:
    output = _successful_dry_run("test-playwright-lifecycle")
    lines = output.splitlines()
    build_line = _single_line_containing(
        output, "docker build -f docker/Dockerfile.Playwright"
    )
    harness_line = _single_line_containing(
        output, "docker/playwright-lifecycle-test.sh"
    )
    assert lines.index(build_line) < lines.index(harness_line)
    tag_match = re.search(r" -t (\S+)", build_line)
    assert tag_match is not None, build_line
    assert harness_line.split()[-1] == tag_match.group(1)


def test_playwright_rebuild_refuses_while_clients_are_connected() -> None:
    output = _successful_dry_run("playwright-rebuild")
    lines = output.splitlines()
    # The guard is a backslash-continued recipe line, so make -n prints each of its steps on its own line.
    count_line = _single_line_containing(
        output, "docker/playwright-entrypoint.sh --count -"
    )
    refusal_line = _single_line_containing(output, "UI client(s) connected")
    assert '[ "$active" -gt 0 ]' in refusal_line
    build_line = next(line for line in lines if line.endswith(" build playwright"))
    assert lines.index(count_line) < lines.index(refusal_line) < lines.index(build_line)


def test_playwright_rebuild_guard_fails_closed() -> None:
    # Only an absent or stopped container skips the count. A live one must yield readable tables and a numeric
    # count, else the rebuild is refused: an exec failure must never read as 0 clients and force-recreate.
    output = _successful_dry_run("playwright-rebuild")
    lines = output.splitlines()
    state_line = _single_line_containing(output, "--format '{{.State}}'")
    assert (
        f"docker ps -a --filter label=com.docker.compose.project=u4i-hub-{os.getuid()} "
        "--filter label=com.docker.compose.service=playwright"
    ) in state_line
    assert state_line.endswith("|| \\")
    state_refusal_line = _single_line_containing(
        output, "could not query the hub playwright container state"
    )
    stopped_line = _single_line_containing(output, "''|created|exited|dead) exit 0")
    tables_line = _single_line_containing(output, "exec -T playwright sh -c")
    assert "cat /proc/net/tcp &&" in tables_line
    assert '&& [ -n "$tables" ] ||' in tables_line
    # Captured first, never piped straight into the counter (sh has no pipefail).
    assert "--count" not in tables_line
    unreadable_line = _single_line_containing(
        output, "connection tables could not be read"
    )
    count_line = _single_line_containing(
        output, "docker/playwright-entrypoint.sh --count -"
    )
    numeric_line = _single_line_containing(output, "could not count UI clients")
    assert "''|*[!0-9]*)" in numeric_line
    refusal_line = _single_line_containing(output, "UI client(s) connected")
    build_line = next(line for line in lines if line.endswith(" build playwright"))
    ordered_lines = [
        state_line,
        state_refusal_line,
        stopped_line,
        tables_line,
        unreadable_line,
        count_line,
        numeric_line,
        refusal_line,
        build_line,
    ]
    ordered_indices = [lines.index(line) for line in ordered_lines]
    assert ordered_indices == sorted(ordered_indices), ordered_indices
    assert not [line for line in lines if "${active:-0}" in line]


# One ESTABLISHED (01) row on the server port 0BB8 from a non-loopback peer: a connected UI client.
CLIENT_TCP_ROW: str = "0: 0100000A:0BB8 0200000A:1234 01"


@pytest.mark.parametrize(
    ("container_state_cmd", "hub_compose_stub", "extra_args", "refusal"),
    [
        pytest.param(
            "printf running", "false", (), "could not be read", id="exec-fails"
        ),
        pytest.param(
            "printf running", "true", (), "could not be read", id="empty-tables"
        ),
        pytest.param(
            "printf running",
            f"printf '{CLIENT_TCP_ROW}\\n'",
            (),
            "1 UI client(s) connected",
            id="client-connected",
        ),
        pytest.param(
            "printf running",
            "echo",
            ("PRIMARY_ROOT=/nonexistent",),
            "could not count UI clients",
            id="counter-missing",
        ),
        pytest.param("false", "echo", (), "could not query", id="state-query-fails"),
        pytest.param("printf running", "echo", (), None, id="running-no-clients"),
        pytest.param("printf exited", "false", (), None, id="exited-skips-count"),
        pytest.param("true", "false", (), None, id="absent-skips-count"),
    ],
)
def test_playwright_rebuild_guard_behaviour(
    container_state_cmd: str,
    hub_compose_stub: str,
    extra_args: tuple[str, ...],
    refusal: str | None,
) -> None:
    # Runs the real guard with its prerequisites skipped (-o) and every docker call stubbed, so no container is
    # touched: HUB_PLAYWRIGHT_PS reports the state, HUB_COMPOSE stands in for exec/build/up. A proceeding guard
    # reaches the stubbed ` build playwright` line (which fails under the `false` stub, after the guard passed).
    assert MAKE_BINARY is not None
    clean_env = {
        name: value
        for name, value in os.environ.items()
        if name not in INHERITED_MAKE_VARIABLES
    }
    result = subprocess.run(
        [
            MAKE_BINARY,
            "--no-print-directory",
            "-o",
            "hub-up",
            "-o",
            "_require-hub-files",
            "playwright-rebuild",
            f"HUB_PLAYWRIGHT_PS={container_state_cmd}",
            f"HUB_COMPOSE={hub_compose_stub}",
            *extra_args,
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=clean_env,
        check=False,
    )
    reached_build = f"{hub_compose_stub} build playwright" in result.stdout
    if refusal is None:
        assert reached_build, result.stdout + result.stderr
    else:
        assert result.returncode != 0
        assert "playwright-rebuild: " in result.stderr
        assert refusal in result.stderr, result.stderr
        assert not reached_build, result.stdout


UI_WORKER_CAP: str = "s/^U4I_N_UI=//p"
INTEGRATION_WORKER_CAP: str = "s/^U4I_N_INT=//p"


@pytest.mark.parametrize(
    "make_target", ["test-marker-parallel", "test-marker-parallel-built"]
)
@pytest.mark.parametrize(
    "marker", ["splash_ui", "splash_ui or home_ui", "(splash_ui) and not slow"]
)
def test_ui_marker_parallel_uses_the_ui_worker_cap(
    make_target: str, marker: str
) -> None:
    pytest_line = _pytest_exec_line(_successful_dry_run(make_target, f"m={marker}"))
    assert UI_WORKER_CAP in pytest_line
    assert INTEGRATION_WORKER_CAP not in pytest_line


@pytest.mark.parametrize(
    "make_target", ["test-marker-parallel", "test-marker-parallel-built"]
)
@pytest.mark.parametrize("marker", ["unit", "tags"])
def test_integration_marker_parallel_uses_the_integration_worker_cap(
    make_target: str, marker: str
) -> None:
    pytest_line = _pytest_exec_line(_successful_dry_run(make_target, f"m={marker}"))
    assert INTEGRATION_WORKER_CAP in pytest_line
    assert UI_WORKER_CAP not in pytest_line


@pytest.mark.parametrize(
    "make_target", ["test-marker-parallel", "test-marker-parallel-built"]
)
def test_explicit_n_overrides_the_marker_worker_cap(make_target: str) -> None:
    pytest_line = _pytest_exec_line(
        _successful_dry_run(make_target, "m=splash_ui", "n=3")
    )
    assert " --min-tokens 3 --tokens 3 " in pytest_line
    assert " -n @TOKENS@ " in pytest_line
    assert UI_WORKER_CAP not in pytest_line


@pytest.mark.parametrize(
    "make_target", ["test-file-parallel", "test-file-parallel-built"]
)
@pytest.mark.parametrize(
    "path_args",
    [
        pytest.param(("f=tests/functional/splash_ui/test_x.py",), id="functional-file"),
        pytest.param(("f=tests/functional",), id="functional-dir"),
        pytest.param(("f=tests",), id="whole-tree"),
        pytest.param(("f=./tests",), id="dot-slash-whole-tree"),
        pytest.param(("f=./tests/",), id="dot-slash-whole-tree-trailing-slash"),
        pytest.param(("f=.",), id="repo-root"),
        pytest.param((), id="no-path"),
    ],
)
def test_ui_file_parallel_uses_the_ui_worker_cap(
    make_target: str, path_args: tuple[str, ...]
) -> None:
    pytest_line = _pytest_exec_line(_successful_dry_run(make_target, *path_args))
    assert UI_WORKER_CAP in pytest_line
    assert INTEGRATION_WORKER_CAP not in pytest_line


@pytest.mark.parametrize(
    "make_target", ["test-file-parallel", "test-file-parallel-built"]
)
@pytest.mark.parametrize(
    "path", ["tests/unit/test_capacity.py", "tests/integration", "tests/unit"]
)
def test_integration_file_parallel_uses_the_integration_worker_cap(
    make_target: str, path: str
) -> None:
    pytest_line = _pytest_exec_line(_successful_dry_run(make_target, f"f={path}"))
    assert INTEGRATION_WORKER_CAP in pytest_line
    assert UI_WORKER_CAP not in pytest_line


@pytest.mark.parametrize(
    "make_target", ["test-file-parallel", "test-file-parallel-built"]
)
def test_explicit_n_overrides_the_file_worker_cap(make_target: str) -> None:
    pytest_line = _pytest_exec_line(
        _successful_dry_run(make_target, "f=tests/functional/splash_ui", "n=3")
    )
    assert " --min-tokens 3 --tokens 3 " in pytest_line
    assert " -n @TOKENS@ " in pytest_line
    assert UI_WORKER_CAP not in pytest_line


def test_stack_info_reports_hub_playwright() -> None:
    output = _successful_dry_run("stack-info")
    assert (
        f"docker ps -a --filter label=com.docker.compose.project=u4i-hub-{os.getuid()} "
        "--filter label=com.docker.compose.service=playwright"
    ) in output
    assert "hub playwright:" in output


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_host_static_reinstalls_when_pins_are_newer_than_the_stamp() -> None:
    # A pin bump must reach an existing venv: reinstall when either pins file is newer than the stamp.
    install_line = _single_line_containing(
        _successful_dry_run("test-host-static"), '/venv/bin/pip" install'
    )
    stamp = f"{_primary_root()}/venv/.u4i-host-static.stamp"
    assert f'[ ! -f "{stamp}" ]' in install_line
    for requirements_file in ("requirements-test.txt", "requirements-prod.txt"):
        assert (
            f'[ "{_primary_root()}/requirements/{requirements_file}" -nt "{stamp}" ]'
        ) in install_line
    assert f'-r /dev/stdin && touch "{stamp}"' in install_line
    assert "import pytest" not in install_line


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_host_static_reinstall_skips_the_source_built_psycopg2_pin() -> None:
    # psycopg2 builds from source (needs pg_config); psycopg2-binary must still install.
    install_line = _single_line_containing(
        _successful_dry_run("test-host-static"), '/venv/bin/pip" install'
    )
    filter_match = re.search(r"grep -hvE '([^']+)'", install_line)
    assert filter_match is not None
    assert install_line.index(filter_match.group(0)) < install_line.index(
        '/venv/bin/pip" install'
    )
    excluded_pattern = re.compile(filter_match.group(1))
    assert excluded_pattern.search("psycopg2==2.9.10")
    assert excluded_pattern.search("-r requirements-prod.txt")
    assert not excluded_pattern.search("psycopg2-binary==2.9.10")


def test_tunnel_needs_no_hub_playwright() -> None:
    output = _successful_dry_run("tunnel")
    _hub_db_up_line(output)
    assert not [line for line in _hub_lines(output) if "playwright" in line]
    assert _single_line_containing(output, " rm -sf ").endswith("rm -sf workflow")


@pytest.mark.parametrize(
    "make_target", ["vite-build", "vite-build-built", "generate-types"]
)
def test_vite_container_targets_ensure_the_capacity_file_first(
    make_target: str,
) -> None:
    # Without docker/.capacity.generated.env compose falls back to uid 1001 for the vite container and image.
    lines = _successful_dry_run(make_target).splitlines()
    ensure_index = next(
        (index for index, line in enumerate(lines) if "capacity.py" in line), None
    )
    assert ensure_index is not None, lines
    first_vite_index = next(
        index for index, line in enumerate(lines) if " vite " in line
    )
    assert ensure_index < first_vite_index


@pytest.mark.parametrize("make_target", ["up", "up-built", "start-built", "tunnel"])
def test_stack_start_targets_run_worktree_init_first(make_target: str) -> None:
    # make -n is safe here: none of these targets or their prerequisites recurse via $(MAKE).
    lines = _successful_dry_run(make_target, "U4I_PRIMARY=1").splitlines()
    init_index = next(
        (
            index
            for index, line in enumerate(lines)
            if "worktree-init: primary clone, nothing to link" in line
        ),
        None,
    )
    assert init_index is not None, lines
    first_compose_index = next(
        index for index, line in enumerate(lines) if "docker compose" in line
    )
    assert init_index < first_compose_index


@pytest.mark.parametrize(
    "make_target", ["up", "up-built", "start-built", "tunnel", "_ui-up"]
)
def test_stack_start_targets_precreate_the_test_artifacts_dir(
    make_target: str,
) -> None:
    """Docker would create a missing bind source as root; make pre-creates it host-owned before any compose up."""
    lines = _successful_dry_run(make_target).splitlines()
    mkdir_index = next(
        (
            index
            for index, line in enumerate(lines)
            if line.strip() == "mkdir -p tmp/test-artifacts"
        ),
        None,
    )
    assert mkdir_index is not None, lines
    first_compose_index = next(
        index for index, line in enumerate(lines) if "docker compose" in line
    )
    assert mkdir_index < first_compose_index


@pytest.mark.parametrize(
    "make_target", ["up", "up-built", "start-built", "tunnel", "_ui-up"]
)
def test_stack_start_targets_precreate_the_vendor_dir(
    make_target: str,
) -> None:
    """Docker would create the read-only vendor mount source as root and nothing would be fetched; make pre-creates it first."""
    lines = _successful_dry_run(make_target).splitlines()
    mkdir_index = next(
        (
            index
            for index, line in enumerate(lines)
            if line.strip() == "mkdir -p frontend/public/vendor"
        ),
        None,
    )
    assert mkdir_index is not None, lines
    first_compose_index = next(
        index for index, line in enumerate(lines) if "docker compose" in line
    )
    assert mkdir_index < first_compose_index


def test_down_leaves_the_hub_alone() -> None:
    assert _hub_lines(_successful_dry_run("down")) == []


def test_hub_down_is_its_own_target() -> None:
    lines = _successful_dry_run("hub-down").splitlines()
    hub_down_line = _single_line_containing(
        "\n".join(lines), f"{ALL_PROFILES_FLAG} down"
    )
    assert HUB_FILE_MARKER in hub_down_line
    assert f"-p u4i-hub-{os.getuid()} " in hub_down_line
    attachment_check_index = next(
        index
        for index, line in enumerate(lines)
        if f"docker ps -a --filter network=u4i-shared-{os.getuid()} " in line
        and "spokes still attached" in line
    )
    assert attachment_check_index < lines.index(hub_down_line)
    network_rm_line = _single_line_containing(
        "\n".join(lines), f"docker network rm u4i-shared-{os.getuid()}"
    )
    assert lines.index(hub_down_line) < lines.index(network_rm_line)


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_hub_compose_uses_the_primary_clones_files() -> None:
    primary_root = _primary_root()
    hub_db_line = _hub_db_up_line(_successful_dry_run("hub-up"))
    assert f"--project-directory {primary_root} " in hub_db_line
    assert f"--env-file {primary_root}/.env " in hub_db_line
    assert f"-p u4i-hub-{os.getuid()} " in hub_db_line


def test_hub_up_creates_the_shared_network_first() -> None:
    lines = _successful_dry_run("hub-up").splitlines()
    network_line = _single_line_containing(
        "\n".join(lines), f"docker network create u4i-shared-{os.getuid()}"
    )
    assert lines.index(network_line) < lines.index(_hub_db_up_line("\n".join(lines)))


@pytest.mark.parametrize(
    "make_target",
    ["metrics-rows", "metrics-clear-rows", "gauge-rows", "gauge-clear-rows"],
)
def test_metrics_rows_queries_the_hub_db(make_target: str) -> None:
    exec_line = _single_line_containing(
        _successful_dry_run(make_target, "U4I_SLUG=wt-a"), " exec db "
    )
    assert HUB_FILE_MARKER in exec_line
    assert '-d "u4i_dev_wt_a"' in exec_line


def test_stack_info_lists_attached_spokes() -> None:
    output = _successful_dry_run("stack-info")
    assert f"docker network inspect u4i-shared-{os.getuid()}" in output
    assert "hub: not running" in output
    assert f"docker ps -a --filter network=u4i-shared-{os.getuid()} " in output
    assert (
        f"--filter label=com.docker.compose.project=u4i-hub-{os.getuid()} "
        "--filter label=com.docker.compose.service=db --filter status=running"
    ) in output


def test_attached_spokes_exclude_the_hub_by_project_label() -> None:
    hub_down_check_line = _single_line_containing(
        _successful_dry_run("hub-down"), "spokes still attached"
    )
    assert '{{.Label "com.docker.compose.project"}} {{.Names}}' in hub_down_check_line
    assert f"-v hub='u4i-hub-{os.getuid()}'" in hub_down_check_line
    assert "$1 != hub" in hub_down_check_line


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_hub_up_ensures_the_primary_capacity_file_before_the_hub_db() -> None:
    # A prerequisite, so HUB_COMPOSE's wildcard (expanded with hub-up's recipe) sees a file made on this run.
    output = _successful_dry_run("hub-up")
    lines = output.splitlines()
    ensure_line = _single_line_containing(
        output,
        f"capacity.py ensure --output {_primary_root()}/docker/.capacity.generated.env",
    )
    assert lines.index(ensure_line) < lines.index(_hub_db_up_line(output))


@pytest.mark.parametrize(
    "make_args",
    [
        pytest.param(("start-built",), id="start-built"),
        pytest.param(("tunnel",), id="tunnel"),
        pytest.param(("up-built", "d=1"), id="up-built-detached"),
        pytest.param(("up-built", "p=full", "d=1"), id="up-built-full-detached"),
    ],
)
def test_built_stack_waits_for_the_vite_build_before_web(
    make_args: tuple[str, ...],
) -> None:
    # `up --wait` fails once the unreferenced one-shot vite exits, so the build starts detached, the vite
    # barrier blocks on it, and only then does a waiting `up` target web.
    make_target = make_args[0]
    output = _successful_dry_run(*make_args)
    lines = output.splitlines()
    build_up_line = _compose_up_line(output)
    assert " --wait" not in build_up_line
    # The barrier is one make variable, so its backslash-continued shell prints as one line.
    barrier_line = _single_line_containing(output, "docker wait ")
    assert f"{make_target}: the vite asset build exited" in barrier_line
    assert '[ "$vite_exit" != 0 ]' in barrier_line
    assert barrier_line.endswith("exit 1; fi")
    web_wait_line = _single_line_containing(output, " up --wait web")
    assert (
        lines.index(build_up_line)
        < lines.index(barrier_line)
        < lines.index(web_wait_line)
    )


def test_attached_up_built_streams_without_a_barrier() -> None:
    # Without d=1 the `up` stays attached until Ctrl-C (which stops the stack), so there is no later point to wait at.
    output = _successful_dry_run("up-built")
    assert " -d" not in _compose_up_line(output)
    assert "docker wait " not in output
    assert " up --wait web" not in output


def test_hub_named_spoke_slug_is_rejected() -> None:
    result = _dry_run("stack-info", f"U4I_SLUG=hub-{os.getuid()}")
    assert result.returncode != 0
    assert "U4I_SLUG" in result.stderr


def test_hub_targets_require_the_primary_hub_file() -> None:
    result = _dry_run("hub-up", "PRIMARY_ROOT=/nonexistent-u4i-root")
    assert result.returncode != 0
    assert (
        "the primary clone (/nonexistent-u4i-root) must be a git checkout carrying "
        "docker/compose.hub.yaml"
    ) in result.stderr


@pytest.mark.parametrize(
    ("make_target", "service_value"),
    [
        pytest.param("restart", "web;id", id="shell-metachar"),
        pytest.param("logs", "web id", id="two-words"),
    ],
)
def test_service_name_must_be_one_compose_service(
    make_target: str, service_value: str
) -> None:
    result = _dry_run(make_target, f"c={service_value}")
    assert result.returncode != 0
    assert "c must be one compose service name ([a-z0-9_-])" in result.stderr


def test_restart_accepts_a_dashed_service_name() -> None:
    restart_line = _single_line_containing(
        _successful_dry_run("restart", "c=redis-metrics"), " restart "
    )
    assert restart_line.endswith("restart redis-metrics")


TOKEN_BUDGET_RUN: str = "mise exec python -- python scripts/token_budget.py run "
TOKEN_LOCK_DIR_FLAG: str = f" --lock-dir '/tmp/u4i-test-tokens-{os.getuid()}' "
HUB_PROJECT_FLAG: str = f" --hub-project u4i-hub-{os.getuid()} "
TOKENS_PLACEHOLDER: str = "@TOKENS@"
SEQUENTIAL_BUDGETED_TARGETS: list[tuple[str, ...]] = [
    ("test-integration",),
    ("test-functional",),
    ("test-functional-built",),
    ("test-marker", "m=unit"),
    ("test-marker-built", "m=unit"),
    ("test-last-failed",),
    ("test-file", "f=tests/unit"),
]
PARALLEL_BUDGETED_TARGETS: list[tuple[tuple[str, ...], str]] = [
    (("test-integration-parallel",), INTEGRATION_WORKER_CAP),
    (("test-ui-parallel",), UI_WORKER_CAP),
    (("test-ui-parallel-built",), UI_WORKER_CAP),
    (("test-marker-parallel", "m=unit"), INTEGRATION_WORKER_CAP),
    (("test-marker-parallel-built", "m=unit"), INTEGRATION_WORKER_CAP),
    (("test-file-parallel", "f=tests/unit"), INTEGRATION_WORKER_CAP),
    (("test-file-parallel-built", "f=tests/unit"), INTEGRATION_WORKER_CAP),
]
ALL_BUDGETED_TARGETS: list[tuple[str, ...]] = SEQUENTIAL_BUDGETED_TARGETS + [
    make_args for make_args, _ in PARALLEL_BUDGETED_TARGETS
]


def _budgeted_ids(make_args: tuple[str, ...]) -> str:
    return make_args[0]


def _flag_value(line: str, flag: str, terminator: str) -> str:
    # The text between `<flag> ` and the next ` <terminator>`: a worker-count expression may contain spaces.
    flag_match = re.search(rf" {re.escape(flag)} (.+?) {re.escape(terminator)}", line)
    assert flag_match is not None, f"no {flag!r} … {terminator!r} in {line!r}"
    return flag_match.group(1)


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
@pytest.mark.parametrize("make_args", ALL_BUDGETED_TARGETS, ids=_budgeted_ids)
def test_pytest_targets_run_through_the_token_budget(
    make_args: tuple[str, ...],
) -> None:
    pytest_line = _pytest_exec_line(_successful_dry_run(*make_args))
    assert pytest_line.startswith(TOKEN_BUDGET_RUN), pytest_line
    assert f" --label {make_args[0]} " in pytest_line
    assert (
        f" --capacity-file {_primary_root()}/docker/.capacity.generated.env "
    ) in pytest_line
    assert TOKEN_LOCK_DIR_FLAG in pytest_line
    assert HUB_PROJECT_FLAG in pytest_line
    assert " --memory-wait 600 " in pytest_line
    assert " --settle-seconds 20 " in pytest_line
    # Tokens wrap only the pytest exec, never a prerequisite such as start-built's rebuild.
    budget_separator = f" --label {make_args[0]} -- "
    assert budget_separator in pytest_line
    assert pytest_line.index(budget_separator) < pytest_line.index("python -m pytest")
    # Every new runner flag sits before `--tokens <N> --label <target> --`, so that adjacency (and
    # _flag_value(line, "--tokens", "--label")) keeps holding.
    budget_part = pytest_line.split(budget_separator, 1)[0]
    tokens_index = budget_part.index(" --tokens ")
    for flag in (
        " --hub-project ",
        " --memory-wait ",
        " --settle-seconds ",
        " --min-tokens ",
    ):
        assert budget_part.index(flag) < tokens_index, flag


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
@pytest.mark.parametrize(
    ("make_args", "memory_wait", "settle_seconds"),
    [
        pytest.param(("test-file", "f=tests/unit"), "5", "0", id="sequential"),
        pytest.param(("test-marker-parallel", "m=unit"), "45", "7", id="parallel"),
    ],
)
def test_budgeted_targets_pass_memory_wait_and_settle_overrides(
    make_args: tuple[str, ...], memory_wait: str, settle_seconds: str
) -> None:
    pytest_line = _pytest_exec_line(
        _successful_dry_run(
            *make_args,
            f"U4I_MEMORY_WAIT={memory_wait}",
            f"U4I_SETTLE_SECONDS={settle_seconds}",
        )
    )
    assert f" --memory-wait {memory_wait} " in pytest_line
    assert f" --settle-seconds {settle_seconds} " in pytest_line


@pytest.mark.parametrize("variable_name", ["U4I_MEMORY_WAIT", "U4I_SETTLE_SECONDS"])
@pytest.mark.parametrize(
    "bad_value",
    [
        pytest.param("", id="empty"),
        pytest.param("abc", id="letters"),
        pytest.param("1 2", id="two-words"),
        pytest.param("1;touch", id="semicolon"),
        pytest.param("1`id`", id="backticks"),
        pytest.param("-5", id="negative"),
    ],
)
def test_memory_wait_and_settle_must_be_one_number(
    variable_name: str, bad_value: str
) -> None:
    # Both are spliced bare into the budgeted shell line, so anything but digits/dots is refused at parse time.
    result = _dry_run("test-file", "f=tests/unit", f"{variable_name}={bad_value}")
    assert result.returncode != 0
    assert (
        f"{variable_name} must be a non-negative number of seconds (got '{bad_value}')"
    ) in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize(
    "make_args",
    [
        pytest.param(("test-file", "f=tests/unit/@TOKENS@"), id="path"),
        pytest.param(("test-file", "f=tests/unit", "args=-k @TOKENS@"), id="args"),
        pytest.param(("test-marker", "m=@TOKENS@"), id="marker"),
    ],
)
def test_user_text_must_not_carry_the_tokens_placeholder(
    make_args: tuple[str, ...],
) -> None:
    result = _dry_run(*make_args)
    assert result.returncode != 0
    assert "f, args and m must not contain @TOKENS@" in result.stderr
    assert result.stdout == ""


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
@pytest.mark.parametrize("make_args", SEQUENTIAL_BUDGETED_TARGETS, ids=_budgeted_ids)
def test_sequential_targets_hold_one_token(make_args: tuple[str, ...]) -> None:
    pytest_line = _pytest_exec_line(_successful_dry_run(*make_args))
    assert " --min-tokens 1 --tokens 1 " in pytest_line
    assert " -n " not in pytest_line
    assert TOKENS_PLACEHOLDER not in pytest_line


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
@pytest.mark.parametrize(
    ("make_args", "worker_cap"),
    PARALLEL_BUDGETED_TARGETS,
    ids=[make_args[0] for make_args, _ in PARALLEL_BUDGETED_TARGETS],
)
def test_parallel_targets_hold_as_many_tokens_as_workers(
    make_args: tuple[str, ...], worker_cap: str
) -> None:
    # No n=: an elastic run. --tokens carries the derived cap, --min-tokens 1 lets the runner shrink it to
    # what fits live memory, and pytest's -n receives the granted count through the placeholder.
    pytest_line = _pytest_exec_line(_successful_dry_run(*make_args))
    budget_part, pytest_part = pytest_line.split("python -m pytest", 1)
    token_expression = _flag_value(budget_part, "--tokens", "--label")
    worker_expression = _flag_value(pytest_part, "-n", "--dist=loadscope")
    assert worker_cap in token_expression
    assert " --min-tokens 1 --tokens " in budget_part
    assert worker_expression == TOKENS_PLACEHOLDER
    assert TOKENS_PLACEHOLDER not in budget_part


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
@pytest.mark.parametrize(
    "make_args",
    [make_args for make_args, _ in PARALLEL_BUDGETED_TARGETS],
    ids=[make_args[0] for make_args, _ in PARALLEL_BUDGETED_TARGETS],
)
def test_explicit_n_sets_both_tokens_and_workers(make_args: tuple[str, ...]) -> None:
    # An explicit n= is exact: min == max, so the runner waits for memory instead of shrinking.
    pytest_line = _pytest_exec_line(_successful_dry_run(*make_args, "n=3"))
    assert " --min-tokens 3 --tokens 3 " in pytest_line
    assert " -n @TOKENS@ " in pytest_line


@pytest.mark.parametrize(
    "make_args",
    [
        ("reset-test-dbs",),
        ("audit",),
        ("generate-endpoints",),
        ("audit-endpoints",),
        ("endpoint-info", "e=utubs.get_single_utub"),
        ("test-artifacts",),
        ("clear-db",),
        ("addmock",),
        ("invite-token", "s=live_unlimited"),
        ("test-js",),
        ("test-host-static",),
        ("affected-markers",),
    ],
    ids=_budgeted_ids,
)
def test_recovery_and_host_targets_never_queue(make_args: tuple[str, ...]) -> None:
    assert "token_budget.py" not in _successful_dry_run(*make_args)


def test_generate_endpoints_writes_into_the_mounted_docs_dir() -> None:
    # web mounts only ./docs/endpoints (not the repo root), so both outputs must land there.
    output = _successful_dry_run("generate-endpoints")
    assert (
        "endpoints generate --output /code/u4i/docs/endpoints/endpoint-registry.json"
        in output
    )
    assert "--markdown-output /code/u4i/docs/endpoints/ENDPOINT_REGISTRY.md" in output


def test_audit_endpoints_runs_the_strict_audit() -> None:
    # --strict is what makes the target exit non-zero on drift.
    assert "endpoints audit --strict" in _successful_dry_run("audit-endpoints")


@pytest.mark.parametrize(
    ("route_value", "expected_argument"),
    [
        pytest.param("utubs.get_single_utub", "'utubs.get_single_utub'", id="endpoint"),
        pytest.param(
            "DELETE /utubs/<int:utub_id>",
            "'DELETE /utubs/<int:utub_id>'",
            id="method-rule",
        ),
        pytest.param("it's", "'it'\\''s'", id="single-quote"),
        pytest.param("-h", "'-h'", id="dash-leading"),
    ],
)
def test_endpoint_info_runs_the_host_script(
    route_value: str, expected_argument: str
) -> None:
    # Host-native (no stack): the route reaches the stdlib script as one single-quoted shell word,
    # after `--` so a dash-leading route is never parsed as an option.
    output = _successful_dry_run("endpoint-info", f"e={route_value}")
    assert f"scripts/endpoint_info.py -- {expected_argument}" in output


def test_endpoint_info_requires_a_route() -> None:
    result = _dry_run("endpoint-info")
    assert result.returncode != 0
    assert "e=<route> is required" in result.stderr


def test_invite_token_requires_a_label() -> None:
    result = _dry_run("invite-token")
    assert result.returncode != 0
    assert "s=<label> is required" in result.stderr


@pytest.mark.parametrize("bad_label", ["a'b", 'a"b', "a`b", "a\\b", "a$$b"])
def test_invite_token_refuses_labels_outside_the_allowlist(bad_label: str) -> None:
    result = _dry_run("invite-token", f"s={bad_label}")
    assert result.returncode != 0
    assert "s must be one of:" in result.stderr


def test_test_artifacts_reads_the_latest_run_by_default() -> None:
    # Host-native (no stack): with no run=, the reader follows latest.json under the checkout's tmp/test-artifacts.
    output = _successful_dry_run("test-artifacts")
    report_line = _single_line_containing(output, "scripts/failure_artifacts_report.py")
    assert report_line.rstrip().endswith("--root tmp/test-artifacts")
    assert "--run" not in report_line


@pytest.mark.parametrize(
    ("run_value", "expected_argument"),
    [
        pytest.param("a1b2c3d4", "--run='a1b2c3d4'", id="run-id"),
        pytest.param("it's", "--run='it'\\''s'", id="single-quote"),
        pytest.param("-h", "--run='-h'", id="dash-leading"),
    ],
)
def test_test_artifacts_passes_run_as_one_quoted_word(
    run_value: str, expected_argument: str
) -> None:
    # `--run=` (not `--run <word>`) so a dash-leading value is never parsed as an option.
    output = _successful_dry_run("test-artifacts", f"run={run_value}")
    assert (
        f"scripts/failure_artifacts_report.py --root tmp/test-artifacts {expected_argument}"
        in output
    )


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
@pytest.mark.parametrize(
    ("path_value", "args_value"),
    [
        pytest.param("tests/unit", "-n 4", id="short-spaced"),
        pytest.param("tests/unit", "-n4", id="short-joined"),
        pytest.param("tests/unit", "-nauto", id="short-auto"),
        pytest.param("tests/unit", "--numprocesses 2", id="long-spaced"),
        pytest.param("tests/unit", "--numprocesses=2", id="long-equals"),
        pytest.param("tests/unit", "-v -n 2", id="after-another-flag"),
        pytest.param("tests/unit -n 8", "", id="in-path"),
    ],
)
@pytest.mark.parametrize(
    "make_target", ["test-file", "test-file-parallel", "test-file-parallel-built"]
)
def test_file_targets_reject_worker_count_in_args(
    make_target: str, path_value: str, args_value: str
) -> None:
    extra_args = [f"args={args_value}"] if args_value else []
    result = _dry_run(make_target, f"f={path_value}", *extra_args)
    assert result.returncode != 0
    assert (
        "args and f must not set -n/--numprocesses (it bypasses the token budget); "
        "use make test-file-parallel f=… n=<N>"
    ) in result.stderr
    assert result.stdout == ""


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
@pytest.mark.parametrize(
    "make_target", ["test-file", "test-file-parallel", "test-file-parallel-built"]
)
def test_file_targets_pass_other_args_through(make_target: str) -> None:
    pytest_line = _pytest_exec_line(
        _successful_dry_run(make_target, "f=tests/unit", "args=-k budget --no-header")
    )
    assert pytest_line.endswith('-k budget --no-header"')


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_worker_count_guard_is_scoped_to_the_file_targets() -> None:
    # args is only spliced into the test-file* recipes, so other goals never see the guard.
    _successful_dry_run("test-marker", "m=unit", "args=-n 4")


@pytest.mark.parametrize(
    "make_target",
    [
        "test-integration-parallel",
        "test-ui-parallel",
        "test-ui-parallel-built",
        "test-marker-parallel",
        "test-marker-parallel-built",
        "test-file-parallel",
        "test-file-parallel-built",
        "test-backup-pipeline",
        "test-db-provision",
        "test-playwright-lifecycle",
        "test-affected",
    ],
)
def test_budgeted_targets_document_the_token_budget(make_target: str) -> None:
    # Static text check: `make help` surfaces the queueing, so every budgeted -parallel target and harness says so.
    makefile_lines = MAKEFILE.read_text().splitlines()
    target_lines = [
        line for line in makefile_lines if line.startswith(f"{make_target}:")
    ]
    assert len(target_lines) == 1, target_lines
    assert "## " in target_lines[0], target_lines[0]
    description = target_lines[0].split("## ", 1)[1]
    assert "queues on the host token budget" in description
    if make_target.endswith(("-parallel", "-parallel-built")):
        assert "shrinks to fit live memory unless n= is given" in description
    phony_lines = [line for line in makefile_lines if line.startswith(".PHONY:")]
    assert len(phony_lines) == 1, phony_lines
    assert "_admit-spoke" in phony_lines[0].split()


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
@pytest.mark.parametrize(
    "make_target",
    ["up", "up-built", "start-built", "tunnel", "test-functional", "test-ui-parallel"],
)
def test_spoke_starts_are_admitted_before_any_container_starts(
    make_target: str,
) -> None:
    output = _successful_dry_run(make_target, "U4I_SLUG=wt-a")
    lines = output.splitlines()
    admission_line = _single_line_containing(output, "capacity.py admit ")
    assert (
        f" --output {_primary_root()}/docker/.capacity.generated.env "
    ) in admission_line
    assert " --project u4i-wt-a " in admission_line
    assert f" --hub-project u4i-hub-{os.getuid()} " in admission_line
    assert admission_line.endswith(f" --network u4i-shared-{os.getuid()}")
    admission_index = lines.index(admission_line)
    assert admission_index > lines.index(_ports_resolve_line(output))
    assert admission_index < lines.index(_hub_db_up_line(output))
    first_spoke_up_index = next(
        index
        for index, line in enumerate(lines)
        if "docker compose" in line and HUB_FILE_MARKER not in line and " up " in line
    )
    assert admission_index < first_spoke_up_index


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
@pytest.mark.parametrize(
    ("make_target", "harness_marker", "build_count"),
    [
        pytest.param(
            "test-backup-pipeline",
            "docker/backup-pipeline-test.sh ",
            2,
            id="backup-pipeline",
        ),
        pytest.param(
            "test-db-provision", "docker/db-provision-test.sh", 0, id="db-provision"
        ),
        pytest.param(
            "test-playwright-lifecycle",
            "docker/playwright-lifecycle-test.sh ",
            1,
            id="playwright-lifecycle",
        ),
    ],
)
def test_docker_harnesses_hold_one_token_around_the_run_only(
    make_target: str, harness_marker: str, build_count: int
) -> None:
    output = _successful_dry_run(make_target)
    lines = output.splitlines()
    harness_line = next(
        line
        for line in lines
        if harness_marker in line and "chmod" not in line and "docker build" not in line
    )
    assert harness_line.startswith(TOKEN_BUDGET_RUN), harness_line
    assert f" --min-tokens 1 --tokens 1 --label {make_target} -- " in harness_line
    assert TOKENS_PLACEHOLDER not in harness_line
    assert TOKEN_LOCK_DIR_FLAG in harness_line
    assert HUB_PROJECT_FLAG in harness_line
    build_lines = [line for line in lines if line.startswith("docker build ")]
    assert len(build_lines) == build_count, build_lines
    assert not [line for line in build_lines if "token_budget.py" in line]
    # _hub-capacity ensures the primary capacity file the token runner reads.
    ensure_line = _single_line_containing(
        output,
        f"capacity.py ensure --output {_primary_root()}/docker/.capacity.generated.env",
    )
    assert lines.index(ensure_line) < lines.index(harness_line)


def test_capacity_shows_live_memory_through_the_hub() -> None:
    # `show` reads the VM's memory through the hub db on macOS/Colima, so it needs the per-user hub project.
    output = _successful_dry_run("capacity")
    lines = output.splitlines()
    generate_line = _single_line_containing(output, "capacity.py generate ")
    show_line = _single_line_containing(output, "capacity.py show ")
    assert " --output docker/.capacity.generated.env" in show_line
    assert show_line.endswith(HUB_PROJECT_FLAG.rstrip())
    assert lines.index(generate_line) < lines.index(show_line)


# test-affected / test-agent: the selection is injected on the command line, so these dry runs never depend on the
# real branch diff (a command-line AFFECTED_* wins over the parse-time scripts/affected_markers.py call).
AFFECTED_INTEGRATION_EXPRESSION: str = "members or mobile_api"
AFFECTED_UI_EXPRESSION: str = "members_ui"
HOST_STATIC_PYTEST_FRAGMENT: str = '/venv/bin/python" -m pytest '
CONTAINER_PYTEST_FRAGMENT: str = "python -m pytest tests/ -m "


def _affected_selection(
    *, integration: str, ui: str, host_static: str
) -> tuple[str, str, str]:
    return (
        f"AFFECTED_INT={integration}",
        f"AFFECTED_UI={ui}",
        f"AFFECTED_HOST_STATIC={host_static}",
    )


def _container_pytest_lines(output: str) -> list[str]:
    return [line for line in output.splitlines() if CONTAINER_PYTEST_FRAGMENT in line]


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_affected_runs_integration_then_ui_as_two_budgeted_lines() -> None:
    output = _successful_dry_run(
        "test-affected",
        *_affected_selection(
            integration=AFFECTED_INTEGRATION_EXPRESSION,
            ui=AFFECTED_UI_EXPRESSION,
            host_static="0",
        ),
    )
    pytest_lines = _container_pytest_lines(output)
    assert len(pytest_lines) == 2, pytest_lines
    integration_line, ui_line = pytest_lines
    for pytest_line, expression, worker_cap in (
        (integration_line, AFFECTED_INTEGRATION_EXPRESSION, INTEGRATION_WORKER_CAP),
        (ui_line, AFFECTED_UI_EXPRESSION, UI_WORKER_CAP),
    ):
        assert pytest_line.startswith(TOKEN_BUDGET_RUN), pytest_line
        assert " --label test-affected -- " in pytest_line
        budget_part, pytest_part = pytest_line.split("python -m pytest", 1)
        assert worker_cap in _flag_value(budget_part, "--tokens", "--label")
        assert f" -m '{expression}' -n @TOKENS@ --dist=loadscope -v\"" in pytest_part
    assert HOST_STATIC_PYTEST_FRAGMENT not in output


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_affected_integration_only_skips_the_ui_stack() -> None:
    output = _successful_dry_run(
        "test-affected",
        *_affected_selection(
            integration=AFFECTED_INTEGRATION_EXPRESSION, ui="", host_static="0"
        ),
    )
    assert len(_container_pytest_lines(output)) == 1
    assert "playwright" not in output
    assert " vite" not in output


def test_affected_with_nothing_selected_runs_nothing() -> None:
    output = _successful_dry_run(
        "test-affected", *_affected_selection(integration="", ui="", host_static="0")
    )
    assert "python -m pytest" not in output
    assert "docker" not in output
    assert "No affected markers — nothing to run" in output


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_affected_host_static_only_runs_the_host_tests_without_docker() -> None:
    output = _successful_dry_run(
        "test-affected", *_affected_selection(integration="", ui="", host_static="1")
    )
    host_line = _single_line_containing(output, HOST_STATIC_PYTEST_FRAGMENT)
    assert "token_budget.py" not in host_line
    assert "tests/unit/test_makefile_profiles.py" in host_line
    # _host-static-run carries its own _require-mise, so it runs when reached via test-affected too.
    assert "command -v mise" in output
    assert "docker" not in output
    assert not _container_pytest_lines(output)
    assert "No affected markers" not in output


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_affected_runs_host_static_then_integration_then_ui() -> None:
    output = _successful_dry_run(
        "test-affected",
        *_affected_selection(
            integration=AFFECTED_INTEGRATION_EXPRESSION,
            ui=AFFECTED_UI_EXPRESSION,
            host_static="1",
        ),
    )
    lines = output.splitlines()
    host_line = _single_line_containing(output, HOST_STATIC_PYTEST_FRAGMENT)
    integration_line, ui_line = _container_pytest_lines(output)
    assert lines.index(host_line) < lines.index(integration_line) < lines.index(ui_line)
    assert "token_budget.py" not in host_line
    assert "token_budget.py" in integration_line
    assert "token_budget.py" in ui_line


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_agent_runs_typecheck_and_vitest_before_the_affected_markers() -> None:
    output = _successful_dry_run(
        "test-agent",
        *_affected_selection(integration="members", ui="", host_static="0"),
    )
    lines = output.splitlines()
    typecheck_lines = [line for line in lines if "tsc --noEmit" in line]
    assert len(typecheck_lines) == 3, typecheck_lines
    vitest_line = _single_line_containing(output, "vitest run")
    (pytest_line,) = _container_pytest_lines(output)
    first_pytest_index = lines.index(pytest_line)
    assert all(lines.index(line) < first_pytest_index for line in typecheck_lines)
    assert lines.index(vitest_line) < first_pytest_index


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_agent_host_static_only_needs_no_docker() -> None:
    output = _successful_dry_run(
        "test-agent", *_affected_selection(integration="", ui="", host_static="1")
    )
    assert "vitest run" in output
    assert HOST_STATIC_PYTEST_FRAGMENT in output
    assert "docker" not in output


@pytest.mark.parametrize(
    ("base_args", "expected_base"),
    [
        pytest.param((), "'origin/main'", id="default"),
        pytest.param(("base=HEAD~2",), "'HEAD~2'", id="override"),
    ],
)
def test_affected_markers_runs_the_host_report(
    base_args: tuple[str, ...], expected_base: str
) -> None:
    output = _successful_dry_run("affected-markers", *base_args)
    assert f"scripts/affected_markers.py report --base {expected_base}" in output
    assert "token_budget.py" not in output


@pytest.mark.parametrize("make_target", ["affected-markers", "test-affected"])
def test_base_with_a_single_quote_is_rejected(make_target: str) -> None:
    # base is spliced into a single-quoted shell word (--base '$(base)'), so a ' would break out of it.
    result = _dry_run(make_target, "base=main' ; touch pwned '")
    assert result.returncode != 0
    assert "base must not contain a single quote" in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize("make_target", ["test-affected", "test-agent"])
@pytest.mark.parametrize("variable_name", ["AFFECTED_INT", "AFFECTED_UI"])
def test_affected_override_with_a_single_quote_is_rejected(
    make_target: str, variable_name: str
) -> None:
    # A command-line override is spliced into -m '$(AFFECTED_…)', so a ' would break out of the quoted word.
    result = _dry_run(make_target, f"{variable_name}=members' ; touch pwned '")
    assert result.returncode != 0
    assert f"{variable_name} must not contain a single quote" in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize("variable_name", ["AFFECTED_INT", "AFFECTED_UI"])
@pytest.mark.parametrize(
    "payload",
    [
        pytest.param('members" ; touch pwned ; echo "', id="double-quote"),
        pytest.param("members`touch pwned`", id="backtick"),
        pytest.param("members\\", id="backslash"),
    ],
)
def test_affected_override_cannot_break_out_of_the_exec_string(
    variable_name: str, payload: str
) -> None:
    # The quoted -m word sits inside the double-quoted $(EXEC_WEB) "…" string, which the host shell parses first.
    result = _dry_run("test-affected", f"{variable_name}={payload}")
    assert result.returncode != 0
    assert (
        f"{variable_name} must not contain a double quote, backtick or backslash"
        in result.stderr
    )
    assert result.stdout == ""


@pytest.mark.parametrize("make_target", ["test-affected", "test-agent"])
@pytest.mark.parametrize(
    "scope_args",
    [
        pytest.param(("f=tests/unit",), id="f"),
        pytest.param(("args=-x",), id="args"),
        pytest.param(("f=tests/unit", "args=-x"), id="both"),
    ],
)
def test_affected_targets_refuse_f_and_args(
    make_target: str, scope_args: tuple[str, ...]
) -> None:
    result = _dry_run(
        make_target,
        *scope_args,
        *_affected_selection(integration="unit", ui="", host_static="0"),
    )
    assert result.returncode != 0
    assert "f=/args= are not supported by test-affected/test-agent" in result.stderr
    assert result.stdout == ""


@pytest.mark.skipif(
    GIT_BINARY is None or MISE_BINARY is None, reason="needs git and mise"
)
def test_affected_selection_failure_aborts_the_dry_run() -> None:
    # No AFFECTED_* overrides: the real script runs at parse time, fails on the unresolvable base, and the
    # AFFECTED_MARKERS_FAILED=<exit> stdout sentinel stops make before any recipe line instead of running an
    # empty selection.
    result = _dry_run("test-affected", "base=refs/does-not-exist")
    assert result.returncode != 0
    assert "affected_markers.py failed (exit " in result.stderr
    assert "python -m pytest" not in result.stdout


@pytest.mark.parametrize(
    "make_args",
    [
        pytest.param(("help",), id="help"),
        pytest.param(("up",), id="up"),
        pytest.param(("affected-markers",), id="affected-markers"),
    ],
)
def test_other_goals_never_run_the_selection_at_parse_time(
    tmp_path: Path, make_args: tuple[str, ...]
) -> None:
    probe_file = tmp_path / "probe"
    probe_command = f"AFFECTED_MARKERS=sh -c 'touch {probe_file}' affected-probe"
    _successful_dry_run(*make_args, probe_command)
    assert not probe_file.exists(), "a non-affected goal shelled out to the selector"


def test_affected_goal_runs_the_selection_at_parse_time(tmp_path: Path) -> None:
    # Positive control for the probe above: the goal guard does match test-affected.
    probe_file = tmp_path / "probe"
    probe_command = f"AFFECTED_MARKERS=sh -c 'touch {probe_file}' affected-probe"
    output = _successful_dry_run("test-affected", probe_command)
    assert probe_file.exists()
    assert "No affected markers — nothing to run" in output


def test_affected_env_selection_does_not_skip_the_script(tmp_path: Path) -> None:
    # Only a command-line AFFECTED_* skips the selector; a stale exported one must not.
    probe_file = tmp_path / "probe"
    probe_command = f"AFFECTED_MARKERS=sh -c 'touch {probe_file}' affected-probe"
    result = _dry_run(
        "test-affected", probe_command, extra_env={"AFFECTED_INT": "members"}
    )
    assert result.returncode == 0, result.stderr
    assert probe_file.exists(), "an environment AFFECTED_INT skipped the selector"
    assert "-m 'members'" not in result.stdout


def test_affected_selection_must_not_contain_the_tokens_placeholder() -> None:
    result = _dry_run(
        "test-affected",
        *_affected_selection(integration="@TOKENS@", ui="", host_static="0"),
    )
    assert result.returncode != 0
    assert "AFFECTED_INT and AFFECTED_UI must not contain @TOKENS@" in result.stderr
    assert result.stdout == ""


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_host_static_still_runs_its_host_pytest_line() -> None:
    output = _successful_dry_run("test-host-static")
    assert "command -v mise" in output
    host_line = _single_line_containing(output, HOST_STATIC_PYTEST_FRAGMENT)
    for notifs_test in (
        "tests/unit/test_notifs_key_write.py",
        "tests/unit/test_prod_deploy_key_dir.py",
        "tests/unit/test_prod_deploy_log_dump.py",
        "tests/unit/test_notifs_exchange_workflow.py",
        "tests/unit/test_notifs_resolve_release_sha.py",
    ):
        assert notifs_test in host_line


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_host_static_never_writes_bytecode_into_the_bind_mounted_tree() -> None:
    # tests/ and backend/ are bind-mounted into `web` (same CPython minor), which would reuse
    # host-written __pycache__ files whose code objects carry host paths.
    output = _successful_dry_run("test-host-static")
    host_line = _single_line_containing(output, HOST_STATIC_PYTEST_FRAGMENT)
    assert host_line.startswith("PYTHONDONTWRITEBYTECODE=1 ")


VENV_CHECK_SCRIPT: str = "scripts/host_venv_check.sh"
MISE_PYTHON_COMMAND: str = "mise exec python -- python"


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_host_static_checks_the_venv_version_before_creating_the_venv() -> None:
    # The version check must run first (it may delete venv/), then the venv-create line.
    lines = _successful_dry_run("test-host-static").splitlines()
    check_index, check_line = next(
        (index, line) for index, line in enumerate(lines) if VENV_CHECK_SCRIPT in line
    )
    create_index = next(
        index for index, line in enumerate(lines) if "-m venv venv" in line
    )
    assert check_index < create_index
    assert f'"{_primary_root()}" {MISE_PYTHON_COMMAND}' in check_line
    assert HOST_STATIC_PYTEST_FRAGMENT not in check_line


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_host_static_reinstalls_the_pre_commit_hook_after_a_rebuild() -> None:
    # A rebuilt venv has no pre-commit, so an installed hook would point at a missing binary.
    lines = _successful_dry_run("test-host-static").splitlines()
    reinstall_index, reinstall_line = next(
        (index, line)
        for index, line in enumerate(lines)
        if "venv/bin/pre-commit install" in line
    )
    pin_index = next(
        index for index, line in enumerate(lines) if '/venv/bin/pip" install' in line
    )
    pytest_index = next(
        index for index, line in enumerate(lines) if HOST_STATIC_PYTEST_FRAGMENT in line
    )
    assert pin_index < reinstall_index < pytest_index
    assert "git rev-parse --git-path hooks/pre-commit" in reinstall_line
    assert "grep -E '^pre-commit=='" in reinstall_line
    assert "requirements-dev.txt" in reinstall_line
    assert HOST_STATIC_PYTEST_FRAGMENT not in reinstall_line


def test_makefile_and_script_agree_on_the_rebuilt_exit_code() -> None:
    # The Makefile treats this rc as "venv rebuilt, carry on"; drift from the script's literal aborts it.
    makefile_match = re.search(
        r"^HOST_VENV_REBUILT_RC\s*:=\s*(\d+)\s*$",
        MAKEFILE.read_text(),
        re.MULTILINE,
    )
    script_match = re.search(
        r"^REBUILT_EXIT=(\d+)\s*$",
        (REPO_ROOT / VENV_CHECK_SCRIPT).read_text(),
        re.MULTILINE,
    )
    assert makefile_match is not None and script_match is not None
    assert makefile_match.group(1) == script_match.group(1)


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_hooks_checks_the_venv_version_with_the_main_checkout_root() -> None:
    output = _successful_dry_run("hooks")
    check_line = _single_line_containing(output, VENV_CHECK_SCRIPT)
    assert f'"$main" {MISE_PYTHON_COMMAND}' in check_line
    assert output.index(VENV_CHECK_SCRIPT) < output.index("-m venv venv")


def test_agent_documents_the_token_budget() -> None:
    # test-agent has no budgeted line of its own, so it is pinned here rather than in
    # test_budgeted_targets_document_the_token_budget.
    target_lines = [
        line
        for line in MAKEFILE.read_text().splitlines()
        if line.startswith("test-agent:")
    ]
    assert len(target_lines) == 1, target_lines
    assert "queues on the host token budget" in target_lines[0].split("## ", 1)[1]


@pytest.mark.parametrize("make_target", ["worktree-new", "worktree-rm"])
def test_worktree_targets_are_documented_and_phony(make_target: str) -> None:
    # Structure only (see test_budgeted_targets_document_the_token_budget): one `target:` line, a `## ` description
    # for `make help`, and a single .PHONY line naming it.
    makefile_lines = MAKEFILE.read_text().splitlines()
    target_lines = [
        line for line in makefile_lines if line.startswith(f"{make_target}:")
    ]
    assert len(target_lines) == 1, target_lines
    assert "## " in target_lines[0], target_lines[0]
    phony_lines = [line for line in makefile_lines if line.startswith(".PHONY:")]
    assert len(phony_lines) == 1, phony_lines
    assert make_target in phony_lines[0].split()


@pytest.mark.parametrize("make_target", ["test-workflow-image", "purge-invite-links"])
def test_invite_link_purge_targets_are_documented_and_phony(make_target: str) -> None:
    # Structure only: one `target:` line, a `## ` description for `make help`, and a single .PHONY line naming it.
    makefile_lines = MAKEFILE.read_text().splitlines()
    target_lines = [
        line for line in makefile_lines if line.startswith(f"{make_target}:")
    ]
    assert len(target_lines) == 1, target_lines
    assert "## " in target_lines[0], target_lines[0]
    phony_lines = [line for line in makefile_lines if line.startswith(".PHONY:")]
    assert len(phony_lines) == 1, phony_lines
    assert make_target in phony_lines[0].split()


def test_workflow_image_check_builds_the_image_exactly_once() -> None:
    output = _successful_dry_run("test-workflow-image")
    build_lines = [
        line for line in output.splitlines() if line.startswith("docker build ")
    ]
    assert len(build_lines) == 1, build_lines
    assert "docker/Dockerfile.Workflow" in build_lines[0]
    assert "token_budget.py" not in output


def test_worktree_new_single_quotes_and_escapes_its_arguments() -> None:
    # A ' is accepted and escaped as '\'' (not refused), so it cannot break out of the single-quoted shell word.
    output = _successful_dry_run("worktree-new", "name=a'b", "b=x y", "from=o'k")
    line = _single_line_containing(output, "scripts/worktree.sh new")
    assert line.split("scripts/worktree.sh new ", 1)[1].strip() == (
        "'a'\\''b' 'x y' 'o'\\''k'"
    )


def test_worktree_new_passes_empty_branch_and_from_when_omitted() -> None:
    # `base ?= origin/main` plays no part: an omitted from= must stay distinguishable from an explicit one.
    output = _successful_dry_run("worktree-new", "name=ok")
    line = _single_line_containing(output, "scripts/worktree.sh new")
    assert line.split("scripts/worktree.sh new ", 1)[1].strip() == "'ok' '' ''"


@pytest.mark.parametrize("variable_name", ["name", "b", "from"])
def test_worktree_new_rejects_a_dollar_before_expansion(
    tmp_path: Path, variable_name: str
) -> None:
    probe_file = tmp_path / "probe"
    arguments = {"name": "ok", "b": "ok", "from": "ok"}
    arguments[variable_name] = f"a$(shell touch {probe_file})"
    result = _dry_run(
        "worktree-new", *(f"{key}={value}" for key, value in arguments.items())
    )
    assert result.returncode != 0
    assert f"{variable_name} must not contain '$'" in result.stderr
    assert "No rule to make target" not in result.stderr
    assert not probe_file.exists(), "the embedded $(shell …) ran before the guard"


def test_worktree_rm_recipe_order_and_derived_names() -> None:
    # -n prints (never runs) every recipe line, shell guards included, so the order is observable anywhere.
    output = _successful_dry_run(
        "worktree-rm", "U4I_PRIMARY=", "U4I_SLUG=infra-worktree-adoption"
    )
    probe_at = output.index("docker ps -a -q")
    guards = output[:probe_at]
    # primary, CURDIR outside <primary>/.claude/worktrees/, CURDIR named like the primary, U4I_SLUG != CURDIR name
    guard_messages = (
        "refusing to run in the primary clone",
        "this directory is not under <primary>/.claude/worktrees/",
        "is named like the primary clone",
        "differs from this directory name",
    )
    positions = [guards.index(message) for message in guard_messages]
    assert positions == sorted(positions), guards
    for probe in ("docker volume ls -q", "docker image ls -q"):
        assert probe in output
    label = "label=com.docker.compose.project=u4i-infra-worktree-adoption"
    assert output.count(label) >= 3
    down_at = output.index("down -v --rmi local --remove-orphans")
    assert f"{ALL_PROFILES_FLAG} down -v --rmi local --remove-orphans" in output
    hub_probe_at = output.index("com.docker.compose.service=db")
    drop_at = output.index("DROP DATABASE IF EXISTS")
    remove_at = output.index("worktree remove")
    assert probe_at < down_at < hub_probe_at <= drop_at < remove_at
    assert "u4i_dev_infra_worktree_adoption" in output[drop_at:remove_at]
    assert "worktree remove --force" not in output
    assert ".worktree.env" not in output


def test_worktree_rm_refuses_the_primary_before_anything_else() -> None:
    # A real run (never -n, never U4I_PRIMARY= in this checkout): the guard is the first recipe line, so nothing
    # else can run, even when the suite itself runs inside a linked worktree.
    assert MAKE_BINARY is not None
    clean_env = {
        name: value
        for name, value in os.environ.items()
        if name not in INHERITED_MAKE_VARIABLES
    }
    result = subprocess.run(
        [MAKE_BINARY, "--no-print-directory", "worktree-rm", "U4I_PRIMARY=1"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=clean_env,
        check=False,
    )
    assert result.returncode != 0
    assert "worktree-rm" in result.stderr
    assert "primary" in result.stderr.lower()
    assert "No rule to make target" not in result.stderr


def _rm_primary(tmp_path: Path) -> TempPrimary:
    return build_temp_primary(tmp_path, name="fakeprimary", with_makefile=True)


def _run_worktree_rm(
    primary: TempPrimary,
    cwd: Path,
    *make_args: str,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    assert MAKE_BINARY is not None
    return subprocess.run(
        [
            MAKE_BINARY,
            "--no-print-directory",
            "worktree-rm",
            "U4I_PRIMARY=",
            *make_args,
        ],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=primary.env(INHERITED_MAKE_VARIABLES, extra_env, primary_root=False),
        check=False,
    )


def _worktree_is_gone(primary: TempPrimary, path: Path) -> bool:
    return str(path) not in primary.worktree_list()


def _docker_lines_starting(primary: TempPrimary, prefix: str) -> list[str]:
    return [line for line in primary.docker_lines() if line.startswith(prefix)]


def _compose_down_lines(primary: TempPrimary) -> list[str]:
    return [
        line
        for line in primary.docker_lines()
        if line.startswith("compose ") and " down " in f"{line} "
    ]


def _drop_lines(primary: TempPrimary) -> list[str]:
    return [line for line in primary.docker_lines() if "DROP DATABASE" in line]


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_worktree_rm_refuses_a_directory_outside_the_worktrees_dir(
    tmp_path: Path,
) -> None:
    primary = _rm_primary(tmp_path)
    before = primary.worktree_list()

    result = _run_worktree_rm(primary, primary.root)

    assert result.returncode != 0
    assert "worktree-rm" in result.stderr
    assert ".claude/worktrees" in result.stderr
    assert primary.docker_lines() == []
    assert primary.worktree_list() == before


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_worktree_rm_refuses_a_directory_named_like_the_primary(
    tmp_path: Path,
) -> None:
    # `worktree-new` refuses this name, git does not: the derived project/DB would be the primary's own.
    primary = _rm_primary(tmp_path)
    hand_made = add_linked_worktree(primary, "fakeprimary")
    before = primary.worktree_list()

    result = _run_worktree_rm(primary, hand_made)

    assert result.returncode != 0
    assert "worktree-rm" in result.stderr
    assert "fakeprimary" in result.stderr
    assert primary.docker_lines() == []
    assert primary.worktree_list() == before


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_worktree_rm_refuses_a_slug_that_differs_from_the_directory(
    tmp_path: Path,
) -> None:
    primary = _rm_primary(tmp_path)
    path = add_linked_worktree(primary, "wt1")
    before = primary.worktree_list()

    result = _run_worktree_rm(primary, path, "U4I_SLUG=fakeprimary")

    assert result.returncode != 0
    assert "fakeprimary" in result.stderr
    assert "wt1" in result.stderr
    assert primary.docker_lines() == []
    assert primary.worktree_list() == before


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_worktree_rm_passes_the_slug_guard_without_an_override(tmp_path: Path) -> None:
    # Control for the refusal above: the guard must not over-refuse a matching slug.
    primary = _rm_primary(tmp_path)
    path = add_linked_worktree(primary, "wt1")

    result = _run_worktree_rm(primary, path)

    assert result.returncode == 0, result.stdout + result.stderr
    assert _docker_lines_starting(primary, "ps -a -q"), "the compose probes ran"
    assert _worktree_is_gone(primary, path)


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_worktree_rm_drops_the_dev_db_after_probing_the_hub(tmp_path: Path) -> None:
    primary = _rm_primary(tmp_path)
    path = add_linked_worktree(primary, "wt-one")

    result = _run_worktree_rm(primary, path, extra_env={"STUB_HUB_ID": "abc123def456"})

    assert result.returncode == 0, result.stdout + result.stderr
    lines = primary.docker_lines()
    probe_at = next(index for index, line in enumerate(lines) if "service=db" in line)
    drop_at = next(index for index, line in enumerate(lines) if "DROP DATABASE" in line)
    assert probe_at < drop_at
    assert "u4i_dev_wt_one" in lines[drop_at]
    assert lines[drop_at].startswith("exec abc123def456 sh -c")
    assert _worktree_is_gone(primary, path)
    assert primary.git("branch", "--list", "branch-wt-one").stdout.strip(), (
        "the branch is kept"
    )


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_worktree_rm_aborts_before_the_remove_when_psql_fails(tmp_path: Path) -> None:
    primary = _rm_primary(tmp_path)
    path = add_linked_worktree(primary, "wt-one")

    result = _run_worktree_rm(
        primary,
        path,
        extra_env={"STUB_HUB_ID": "abc123def456", "STUB_EXEC_RC": "1"},
    )

    assert result.returncode != 0
    assert "No rule to make target" not in result.stderr
    assert len(_drop_lines(primary)) == 1, "the drop was attempted, and failed"
    assert path.is_dir()
    assert not _worktree_is_gone(primary, path)


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_worktree_rm_warns_and_still_removes_when_the_hub_is_down(
    tmp_path: Path,
) -> None:
    primary = _rm_primary(tmp_path)
    path = add_linked_worktree(primary, "wt-one")

    result = _run_worktree_rm(primary, path)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "u4i_dev_wt_one" in result.stdout + result.stderr
    assert _drop_lines(primary) == []
    assert _worktree_is_gone(primary, path)


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_worktree_rm_skips_down_when_the_project_has_no_compose_resources(
    tmp_path: Path,
) -> None:
    primary = _rm_primary(tmp_path)
    path = add_linked_worktree(primary, "wt-one")

    result = _run_worktree_rm(primary, path, extra_env={"STUB_HUB_ID": "abc123def456"})

    assert result.returncode == 0, result.stdout + result.stderr
    assert "no compose resources" in (result.stdout + result.stderr).lower()
    assert _compose_down_lines(primary) == []
    assert len(_drop_lines(primary)) == 1
    assert _worktree_is_gone(primary, path)


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
@pytest.mark.parametrize(
    "resource_env",
    [
        pytest.param("STUB_PS_ALL_OUT", id="containers"),
        pytest.param("STUB_VOLUME_OUT", id="volumes"),
        pytest.param("STUB_IMAGE_OUT", id="images"),
    ],
)
def test_worktree_rm_runs_down_for_any_single_resource_kind(
    tmp_path: Path, resource_env: str
) -> None:
    # An image left by `make build` / `vite-build` / a failed `up` still counts as compose resources, as does
    # any other single kind (a stopped container, a volume).
    primary = _rm_primary(tmp_path)
    path = add_linked_worktree(primary, "wt-one")

    result = _run_worktree_rm(primary, path, extra_env={resource_env: "sha256abc"})

    assert result.returncode == 0, result.stdout + result.stderr
    down_lines = _compose_down_lines(primary)
    assert len(down_lines) == 1
    assert "down -v --rmi local --remove-orphans" in down_lines[0]
    assert "no compose resources" not in (result.stdout + result.stderr).lower()


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_worktree_rm_aborts_when_compose_down_fails(tmp_path: Path) -> None:
    primary = _rm_primary(tmp_path)
    path = add_linked_worktree(primary, "wt-one")

    result = _run_worktree_rm(
        primary,
        path,
        extra_env={
            "STUB_IMAGE_OUT": "sha256abc",
            "STUB_COMPOSE_DOWN_RC": "1",
            "STUB_HUB_ID": "abc123def456",
        },
    )

    assert result.returncode != 0
    assert "No rule to make target" not in result.stderr
    assert len(_compose_down_lines(primary)) == 1, "the down was attempted, and failed"
    assert _drop_lines(primary) == []
    assert path.is_dir()
    assert not _worktree_is_gone(primary, path)


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
def test_worktree_rm_probes_are_scoped_to_the_compose_project(tmp_path: Path) -> None:
    primary = _rm_primary(tmp_path)
    path = add_linked_worktree(primary, "wt-one")

    result = _run_worktree_rm(primary, path)

    assert result.returncode == 0, result.stdout + result.stderr
    label = "--filter label=com.docker.compose.project=u4i-wt-one"
    for prefix in ("ps -a -q", "volume ls -q", "image ls -q"):
        probes = _docker_lines_starting(primary, prefix)
        assert len(probes) == 1, (prefix, primary.docker_lines())
        assert label in probes[0]


@pytest.mark.skipif(GIT_BINARY is None, reason="needs `git`")
@pytest.mark.parametrize(
    "failing_probe_env",
    [
        pytest.param("STUB_PS_ALL_RC", id="containers"),
        pytest.param("STUB_VOLUME_RC", id="volumes"),
        pytest.param("STUB_IMAGE_RC", id="images"),
    ],
)
def test_worktree_rm_aborts_when_a_resource_probe_fails(
    tmp_path: Path, failing_probe_env: str
) -> None:
    primary = _rm_primary(tmp_path)
    path = add_linked_worktree(primary, "wt-one")

    result = _run_worktree_rm(
        primary,
        path,
        extra_env={failing_probe_env: "1", "STUB_HUB_ID": "abc123def456"},
    )

    assert result.returncode != 0
    assert "No rule to make target" not in result.stderr
    assert _docker_lines_starting(primary, "ps -a -q"), "the probes ran"
    assert _compose_down_lines(primary) == []
    assert _drop_lines(primary) == []
    assert not _worktree_is_gone(primary, path)
