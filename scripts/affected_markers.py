"""Map a branch diff to the pytest markers it affects.

Feeds `make affected-markers` (print the selection and why),
`make test-affected` (run the selected integration markers, then the UI
markers) and `make test-agent` (typecheck + vitest + test-affected).

The changed files are the diff against the `git merge-base <base> HEAD`
(committed, staged and unstaged), plus untracked files. Each file resolves in
this order:
1. `NO_IMPACT_GLOBS` (minus `NO_IMPACT_EXEMPT`) -> no markers.
2. `HOST_STATIC_GLOBS` -> sets `host_static`, then keeps resolving.
3. `BROAD_GLOBS` -> everything.
4. A test file (`tests/**/test_*.py`) -> the markers it applies (its
   `pytestmark` assignments and `@pytest.mark.X` decorators, parsed with
   `ast`, so marker names inside strings or comments are ignored; a file that
   does not parse falls back to every `pytest.mark.X` in its text). A deleted
   or unmarked one falls through to its `PATH_MARKERS` dir row.
5. Registry rows whose handler, services, schemas or templates name the file
   -> each row's `BLUEPRINT_MARKERS` (+ `ENDPOINT_MARKER_OVERRIDES`).
6. The first matching `PATH_MARKERS` row, unioned with step 5.
7. Unmatched -> everything. Selection never silently picks nothing.

Globs use `fnmatch`, so `*` also matches `/`. Stdlib only: it runs on the
host under bare mise python.

Extending the tables: the table-consistency tests in
`tests/unit/test_affected_markers.py` read the committed `pytest.ini` and
endpoint registry, and fail until the tables below are updated. Update the
table, not the test.
- New marker (declared in `pytest.ini`): add it to at least one row, a
  `BLUEPRINT_MARKERS` entry or a `PATH_MARKERS` row, so it is reachable.
- New blueprint (appears in the regenerated registry): add a
  `BLUEPRINT_MARKERS` entry, plus a `PATH_MARKERS` row for its
  `backend/<dir>/*` whose markers cover the blueprint's markers.
  `ENDPOINT_MARKER_OVERRIDES` is only for a single endpoint whose tests carry
  markers beyond its blueprint's.
- New test directory under `tests/integration/` or `tests/functional/`: add a
  `PATH_MARKERS` row mapping it to its marker, so a changed helper there
  (or a deleted test file) still selects it.
- New host-only file: add it to `HOST_STATIC_GLOBS` and give it an explicit
  `PATH_MARKERS` row (`()` if it has no pytest markers).
Put a more specific `PATH_MARKERS` glob before a broader one: the first match
wins.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import json
import re
import subprocess
import sys
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT: Path = Path(__file__).resolve().parents[1]
REGISTRY_FILE: str = "docs/endpoints/endpoint-registry.json"
DEFAULT_REGISTRY: Path = REPO_ROOT / REGISTRY_FILE
PYTEST_INI: Path = REPO_ROOT / "pytest.ini"
# Registry-bearing route modules: a change here needs make generate-endpoints.
ROUTE_FILE_GLOBS: tuple[str, ...] = ("backend/*/routes.py", "backend/*/*_routes.py")
EMPTY_MARKERS: str = "—"

UI_SUFFIX: str = "_ui"
NO_IMPACT_REASON: str = "no test impact"
UNMAPPED_REASON: str = "unmapped path — safe default"
REASON_ENDPOINT_LIMIT: int = 3
# Any `<name>.mark.X` or bare `mark.X`, so aliased imports still over-select.
_MARK_PATTERN: re.Pattern[str] = re.compile(r"(?:\b\w+\.)?mark\.(\w+)")
PYTESTMARK_NAME: str = "pytestmark"
MARK_NAMESPACE: str = "mark"
_MARKERS_HEADER_PATTERN: re.Pattern[str] = re.compile(r"^markers\s*=")
_MARKER_NAME_PATTERN: re.Pattern[str] = re.compile(r"\w+")
_SKIPPED_SCHEMA_MODULES: frozenset[str] = frozenset({"backend.schemas.errors"})

MarkerRow = tuple[str, tuple[str, ...]]


class SelectionError(RuntimeError):
    """The changed-file set cannot be computed (e.g. an unresolvable base)."""


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------


def _union(*groups: tuple[str, ...]) -> tuple[str, ...]:
    """Concatenate marker groups, dropping repeats and keeping first-seen order."""
    return tuple(dict.fromkeys(marker for group in groups for marker in group))


_SPLASH: tuple[str, ...] = ("splash", "splash_ui", "mobile_ui")
_UTUBS: tuple[str, ...] = ("utubs", "utubs_ui", "home_ui", "mobile_ui", "trash")
# The trash tests depend on member-removal state and tag-deletion semantics, so
# members/tags changes also select ``trash``.
_MEMBERS: tuple[str, ...] = ("members", "members_ui", "trash")
_URLS: tuple[str, ...] = (
    "urls",
    "urls_ui",
    "create_urls_ui",
    "update_urls_ui",
    "mobile_ui",
    "trash",
)
_TAGS: tuple[str, ...] = ("tags", "tags_ui", "mobile_ui", "trash")
_SEARCH: tuple[str, ...] = ("urls", "search_ui")
_USERS: tuple[str, ...] = ("account_and_support", "settings_ui")
_CONTACT: tuple[str, ...] = ("account_and_support",)
_ADMIN: tuple[str, ...] = ("admin", "admin_ui", "admin_webhooks_ui")
_METRICS: tuple[str, ...] = ("cli", "metrics_ui")
_SYSTEM: tuple[str, ...] = ("cli",)
_API_V1: tuple[str, ...] = ("mobile_api",)
_SHORT_LINKS: tuple[str, ...] = ("short_links",)
# The share-target route's integration tests live in tests/integration/utuburls/
# (marker `urls`); the pure payload extractor is covered by `unit`.
_SHARE_TARGET: tuple[str, ...] = ("urls", "unit")
# The standalone share page's UI tests live in tests/functional/urls_ui/.
_SHARE_PAGE_UI: tuple[str, ...] = _union(_SHARE_TARGET, ("urls_ui", "mobile_ui"))
_INVITE_LINKS: tuple[str, ...] = ("invite_links",)
_INVITE_LINKS_UI: tuple[str, ...] = ("invite_links_ui",)
_INVITE_PAGE: tuple[str, ...] = _union(_INVITE_LINKS, _INVITE_LINKS_UI)

BLUEPRINT_MARKERS: dict[str, tuple[str, ...]] = {
    "splash": _SPLASH,
    "utubs": _UTUBS,
    "members": _MEMBERS,
    "urls": _URLS,
    "utub_tags": _TAGS,
    "utub_url_tags": _TAGS,
    "search": _SEARCH,
    "users": _USERS,
    "contact": _CONTACT,
    "admin": _ADMIN,
    "metrics": _METRICS,
    "system": _SYSTEM,
    "api_v1": _API_V1,
    "short_links": _SHORT_LINKS,
    "invite_links": _INVITE_LINKS,
    "share_target": _SHARE_TARGET,
}

# Added on top of the row's blueprint markers. The admin metrics page's own
# integration tests (tests/integration/system/) are marked `cli`.
ENDPOINT_MARKER_OVERRIDES: dict[str, tuple[str, ...]] = {
    "admin.admin_metrics": ("metrics_ui", "cli"),
    # The share-link routes live on the `urls` blueprint but are tested by `short_links`.
    "urls.mint_short_link": ("short_links",),
    "urls.revoke_short_link": ("short_links",),
}

NO_IMPACT_GLOBS: tuple[str, ...] = (
    "*.md",
    ".github/*",
    ".claude/*",
    "LICENSE",
    ".gitignore",
    ".dockerignore",
    ".git-blame-ignore-revs",
    ".env.example",
    ".gitmodules",
    ".pre-commit-config.yaml",
    "nginx/*",
    "docs/runbooks/*",
    "migrations/README",
    "frontend/.prettierignore",
    "frontend/eslint.config.js",
    "frontend/eslint-rules/*",
    # vitest files run under make test-js, not pytest.
    "frontend/*__tests__/*",
)

# Match a NO_IMPACT glob but are read by tests, so they resolve normally.
NO_IMPACT_EXEMPT: tuple[str, ...] = (
    "docs/endpoints/ENDPOINT_REGISTRY.md",
    ".env.example",
    # Host-static inputs under the `.github/*` no-impact glob.
    ".github/workflows/prod-deploy.yml",
    ".github/workflows/notifs-exchange.yml",
    # Read by test_python_version_pins.py (python-version / python3.N literals).
    ".github/workflows/*",
    ".github/actions/*",
)

# Everything: shared fixtures, app factory, models, shared strings/schemas,
# layout templates, dependency pins and frontend build config.
BROAD_GLOBS: tuple[str, ...] = (
    "tests/__init__.py",
    "tests/conftest.py",
    "tests/integration/conftest.py",
    "tests/functional/conftest.py",
    "tests/utils_for_test.py",
    "tests/models_for_test.py",
    "tests/integration/utils.py",
    "tests/functional/playwright_utils.py",
    "tests/functional/playwright_assert_utils.py",
    "tests/functional/playwright_login_utils.py",
    "tests/functional/db_utils.py",
    "tests/functional/locators.py",
    "tests/functional/ui_test_setup.py",
    # Imported by tests/functional/conftest.py, so as broad as that conftest.
    "tests/functional/third_party_stubs.py",
    "tests/functional/metrics_helpers/*",
    "tests/integration/system/metrics_helpers.py",
    # Imported by tests/functional/conftest.py, so as broad as that conftest.
    "tests/functional/urls_ui/playwright_utils.py",
    # Imported by tests/functional/conftest.py AND registered as a root pytest
    # plugin (tests/conftest.py pytest_plugins) — still as broad as that
    # conftest, if not broader.
    "tests/functional/failure_artifacts.py",
    "backend/__init__.py",
    "backend/config.py",
    "backend/db.py",
    "backend/app_logger.py",
    "run.py",
    "backend/models/*",
    "backend/api_common/*",
    "backend/utubs/guards.py",
    "backend/schemas/__init__.py",
    "backend/schemas/requests/__init__.py",
    "backend/schemas/base.py",
    "backend/schemas/errors.py",
    "backend/schemas/requests/_sanitize.py",
    "backend/utils/__init__.py",
    "backend/utils/all_routes.py",
    "backend/utils/oauth_config.py",
    "backend/utils/mailjet_utils.py",
    "backend/utils/constants.py",
    "backend/utils/session_utils.py",
    "backend/utils/db_table_names.py",
    "backend/utils/datetime_utils.py",
    "backend/utils/db_uri_builder.py",
    "backend/utils/short_urls.py",
    "backend/utils/strings/__init__.py",
    "backend/utils/strings/ui_testing_strs.py",
    "backend/utils/strings/model_strs.py",
    "backend/utils/strings/json_strs.py",
    "backend/utils/strings/form_strs.py",
    "backend/utils/strings/html_identifiers.py",
    "backend/utils/strings/config_strs.py",
    "backend/utils/strings/url_validation_strs.py",
    "backend/extensions/extension_utils.py",
    "backend/extensions/metrics/*",
    "backend/templates/pages/layout.html",
    "backend/templates/_config.html",
    "backend/templates/components/head/*",
    "backend/templates/components/nav/*",
    # Included by layout.html.
    "backend/templates/components/cookieBanner.html",
    "backend/templates/components/footer.html",
    "scripts/testrun_resources.py",
    "requirements/*",
    "pyproject.toml",
    "pytest.ini",
    ".mise.toml",
    "migrations/env.py",
    "migrations/alembic.ini",
    "frontend/package.json",
    "frontend/pnpm-lock.yaml",
    "frontend/pnpm-workspace.yaml",
    "frontend/vite.config.ts",
    "frontend/vitest.config.ts",
    "frontend/postcss.config.js",
    "frontend/setup-vendor.sh",
    "frontend/test-setup.ts",
    "frontend/tsconfig*.json",
    "frontend/lib/*",
    "frontend/store/*",
    "frontend/types/*",
    "frontend/styles/base.css",
    "frontend/styles/tokens.css",
)

# Checked by `make test-host-static` (host-only tests that skip inside web).
HOST_STATIC_GLOBS: tuple[str, ...] = (
    "Makefile",
    "docker/*",
    "scripts/token_budget.py",
    "scripts/capacity.py",
    "scripts/spoke_ports.py",
    "scripts/audit_pins.py",
    "scripts/worktree.sh",
    "tests/unit/test_worktree_script.py",
    "tests/unit/test_env_example.py",
    ".env.example",
    "tests/unit/test_makefile_profiles.py",
    "tests/unit/test_compose_hub.py",
    "tests/unit/test_compose_prod_key_mount.py",
    "scripts/notifs_hub.py",
    "scripts/notifs-key-write.sh",
    ".github/workflows/prod-deploy.yml",
    "tests/unit/test_notifs_key_write.py",
    "tests/unit/test_prod_deploy_key_dir.py",
    "tests/unit/test_prod_deploy_log_dump.py",
    ".github/workflows/notifs-exchange.yml",
    ".notifs/manifest.json",
    "scripts/notifs-resolve-release-sha.sh",
    "tests/unit/fixtures/notifs_exchange/*",
    "tests/unit/test_notifs_exchange_workflow.py",
    "tests/unit/test_notifs_resolve_release_sha.py",
    "tests/unit/test_compose_profiles.py",
    "tests/unit/test_audit_pins.py",
    "tests/unit/test_playwright_entrypoint.py",
    "scripts/host_venv_check.sh",
    "tests/unit/test_host_venv_check.py",
    "tests/unit/test_python_version_pins.py",
    "tests/unit/test_types_staleness_parity.py",
    "tests/unit/test_ops_lane_makefile.py",
    ".github/workflows/*",
    ".github/actions/*",
    # Imported by test_audit_pins.py (a host-static test).
    "tests/unit/stdlib_only_utils.py",
    # Imported by test_worktree_script.py and test_makefile_profiles.py (host-static tests).
    "tests/unit/worktree_test_utils.py",
)

# UI test directories -> the markers their files carry. Five host mobile-only
# files marked just `mobile_ui`; urls_ui hosts create_/update_urls_ui files.
_ADMIN_UI_DIR: tuple[str, ...] = ("admin_ui",)
_ADMIN_WEBHOOKS_UI_DIR: tuple[str, ...] = ("admin_webhooks_ui",)
_HOME_UI_DIR: tuple[str, ...] = ("home_ui", "mobile_ui")
_MEMBERS_UI_DIR: tuple[str, ...] = ("members_ui",)
_METRICS_UI_DIR: tuple[str, ...] = ("metrics_ui",)
_SEARCH_UI_DIR: tuple[str, ...] = ("search_ui",)
_SETTINGS_UI_DIR: tuple[str, ...] = ("settings_ui",)
_SPLASH_UI_DIR: tuple[str, ...] = ("splash_ui", "mobile_ui")
_TAGS_UI_DIR: tuple[str, ...] = ("tags_ui", "mobile_ui")
_URLS_UI_DIR: tuple[str, ...] = (
    "urls_ui",
    "create_urls_ui",
    "update_urls_ui",
    "mobile_ui",
)
_UTUBS_UI_DIR: tuple[str, ...] = ("utubs_ui", "mobile_ui")
_TRASH_UI_DIR: tuple[str, ...] = ("trash_ui", "home_ui", "mobile_ui")
_HOME_DECKS_UI: tuple[str, ...] = _union(
    _HOME_UI_DIR,
    _UTUBS_UI_DIR,
    _URLS_UI_DIR,
    _TAGS_UI_DIR,
    _MEMBERS_UI_DIR,
    _TRASH_UI_DIR,
)

# Ordered, first match wins: more specific globs come first.
PATH_MARKERS: tuple[MarkerRow, ...] = (
    # Host-static only: HOST_STATIC_GLOBS already set host_static.
    ("Makefile", ()),
    ("docker/*", ()),
    (".env.example", ()),
    # Ahead of scripts/*.sh (unit, admin): the worktree script is exercised only by host-static tests.
    ("scripts/worktree.sh", ()),
    ("scripts/host_venv_check.sh", ()),
    ("scripts/notifs-key-write.sh", ()),
    ("scripts/notifs-resolve-release-sha.sh", ()),
    (".github/workflows/prod-deploy.yml", ()),
    (".github/workflows/notifs-exchange.yml", ()),
    # Ahead of the workflows glob: the CI parity and gate tests (unit) read test.yml.
    (".github/workflows/test.yml", ("unit",)),
    (".github/workflows/*", ()),
    (".github/actions/*", ()),
    (".notifs/manifest.json", ()),
    # Ahead of tests/unit/*: fixtures are read only by the host-static exchange test.
    ("tests/unit/fixtures/notifs_exchange/*", ()),
    # Ahead of the tests/functional dir rows: the CI shard weights are read only by unit tests.
    ("tests/functional/ci_module_weights.json", ("unit",)),
    ("docs/endpoints/endpoint-registry.json", ("unit", "cli")),
    ("docs/endpoints/ENDPOINT_REGISTRY.md", ("unit", "cli")),
    # --- tests -----------------------------------------------------------
    ("tests/unit/*", ("unit",)),
    ("tests/integration/account_and_settings/*", ("account_and_support",)),
    ("tests/integration/admin/*", ("admin",)),
    ("tests/integration/cli/*", ("cli",)),
    ("tests/integration/mobile_api/*", ("mobile_api",)),
    ("tests/integration/search/*", ("urls",)),
    ("tests/integration/splash/*", ("splash",)),
    ("tests/integration/system/*", ("cli",)),
    ("tests/integration/short_links/*", ("short_links",)),
    ("tests/integration/invite_links/*", _INVITE_LINKS),
    ("tests/integration/trash/*", ("trash",)),
    ("tests/integration/utubmembers/*", ("members",)),
    ("tests/integration/utubs/*", ("utubs",)),
    ("tests/integration/utubtags/*", ("tags",)),
    ("tests/integration/utuburls/*", ("urls",)),
    # Per-dir UI helpers imported by other UI dirs: the importers' markers.
    (
        "tests/functional/members_ui/playwright_utils.py",
        _union(_MEMBERS_UI_DIR, _HOME_UI_DIR, _TAGS_UI_DIR, _UTUBS_UI_DIR),
    ),
    (
        "tests/functional/metrics_ui/playwright_utils.py",
        _union(_METRICS_UI_DIR, _ADMIN_UI_DIR, _ADMIN_WEBHOOKS_UI_DIR),
    ),
    (
        "tests/functional/search_ui/playwright_utils.py",
        _union(_SEARCH_UI_DIR, _HOME_UI_DIR),
    ),
    (
        "tests/functional/tags_ui/*_utils.py",
        _union(_TAGS_UI_DIR, _HOME_UI_DIR, _URLS_UI_DIR, _UTUBS_UI_DIR),
    ),
    (
        "tests/functional/urls_ui/playwright_login_utils.py",
        _union(_URLS_UI_DIR, _TAGS_UI_DIR),
    ),
    (
        "tests/functional/utubs_ui/playwright_utils.py",
        _union(_UTUBS_UI_DIR, _HOME_UI_DIR, _TAGS_UI_DIR, _URLS_UI_DIR),
    ),
    ("tests/functional/admin_ui/*", _ADMIN_UI_DIR),
    ("tests/functional/admin_webhooks_ui/*", _ADMIN_WEBHOOKS_UI_DIR),
    ("tests/functional/home_ui/*", _HOME_UI_DIR),
    ("tests/functional/members_ui/*", _MEMBERS_UI_DIR),
    ("tests/functional/metrics_ui/*", _METRICS_UI_DIR),
    ("tests/functional/search_ui/*", _SEARCH_UI_DIR),
    ("tests/functional/settings_ui/*", _SETTINGS_UI_DIR),
    ("tests/functional/splash_ui/*", _SPLASH_UI_DIR),
    ("tests/functional/tags_ui/*", _TAGS_UI_DIR),
    ("tests/functional/trash_ui/*", _TRASH_UI_DIR),
    ("tests/functional/invite_links_ui/*", _INVITE_LINKS_UI),
    ("tests/functional/urls_ui/*", _URLS_UI_DIR),
    ("tests/functional/utubs_ui/*", _UTUBS_UI_DIR),
    # --- backend extensions ------------------------------------------------
    ("backend/extensions/url_validation/*", ("urls", "unit")),
    ("backend/extensions/email_sender/*", ("splash", "account_and_support")),
    ("backend/extensions/audit/*", ("admin",)),
    (
        "backend/extensions/notifications/*",
        ("unit", "cli", "urls", "splash", "account_and_support"),
    ),
    ("backend/extensions/request_timing.py", ("unit", "cli")),
    # --- per-domain strings (filename prefix) -------------------------------
    ("backend/utils/strings/admin_metrics_strs.py", _union(("unit",), _METRICS)),
    ("backend/utils/strings/metrics_strs.py", _union(("unit",), _METRICS)),
    ("backend/utils/strings/admin_portal_strs.py", _union(("unit",), _ADMIN)),
    ("backend/utils/strings/api_auth_strs.py", _union(("unit",), _API_V1)),
    ("backend/utils/strings/email_validation_strs.py", _union(("unit",), _SPLASH)),
    ("backend/utils/strings/reset_password_strs.py", _union(("unit",), _SPLASH)),
    ("backend/utils/strings/splash_*_strs.py", _union(("unit",), _SPLASH)),
    ("backend/utils/strings/oauth_strs.py", _union(("unit",), _SPLASH, _USERS)),
    (
        "backend/utils/strings/onboarding_strs.py",
        _union(("unit",), _UTUBS_UI_DIR, _MEMBERS_UI_DIR, _TAGS_UI_DIR),
    ),
    ("backend/utils/strings/invite_link_strs.py", _union(("unit",), _INVITE_LINKS)),
    ("backend/utils/strings/openapi_strs.py", ("unit", "cli")),
    ("backend/utils/strings/search_strs.py", _union(("unit",), _SEARCH)),
    ("backend/utils/strings/tag_strs.py", _union(("unit",), _TAGS)),
    ("backend/utils/strings/url_strs.py", _union(("unit",), _URLS)),
    ("backend/utils/strings/user_settings_strs.py", _union(("unit",), _USERS)),
    ("backend/utils/strings/user_strs.py", _union(("unit",), _USERS)),
    ("backend/utils/strings/trash_strs.py", _union(("unit",), _UTUBS)),
    ("backend/utils/strings/utub_strs.py", _union(("unit",), _UTUBS)),
    # --- per-domain schemas (response + request modules) --------------------
    ("backend/schemas/admin_actions.py", ("unit", "admin")),
    ("backend/schemas/requests/admin_actions.py", ("unit", "admin")),
    ("backend/schemas/api_v1.py", ("unit", "mobile_api")),
    ("backend/schemas/requests/api_auth.py", ("unit", "mobile_api")),
    ("backend/schemas/contact.py", ("unit", "account_and_support")),
    ("backend/schemas/requests/contact.py", ("unit", "account_and_support")),
    ("backend/schemas/exports.py", ("unit", "account_and_support")),
    ("backend/schemas/invite_links.py", _union(("unit",), _INVITE_LINKS)),
    ("backend/schemas/requests/invite_links.py", _union(("unit",), _INVITE_LINKS)),
    ("backend/schemas/metrics.py", ("unit", "cli")),
    ("backend/schemas/requests/metrics.py", ("unit", "cli")),
    ("backend/schemas/search.py", ("unit", "urls")),
    ("backend/schemas/requests/search.py", ("unit", "urls")),
    ("backend/schemas/system.py", ("unit", "cli")),
    ("backend/schemas/tags.py", ("unit", "tags")),
    ("backend/schemas/requests/tags.py", ("unit", "tags")),
    ("backend/schemas/urls.py", ("unit", "urls")),
    ("backend/schemas/requests/urls.py", ("unit", "urls")),
    ("backend/schemas/users.py", ("unit", "account_and_support")),
    ("backend/schemas/requests/users.py", ("unit", "account_and_support")),
    ("backend/schemas/trash.py", ("unit", "trash")),
    ("backend/schemas/utubs.py", ("unit", "utubs")),
    ("backend/schemas/utub_settings.py", ("unit", "utubs")),
    ("backend/schemas/requests/utubs.py", ("unit", "utubs")),
    ("backend/schemas/requests/members.py", ("unit", "members")),
    ("backend/schemas/requests/splash.py", ("unit", "splash")),
    # --- templates (includes are not in the registry: dir convention) -------
    ("backend/templates/components/home/UTubDeck/*", _UTUBS_UI_DIR),
    ("backend/templates/components/home/URLDeck/*", _URLS_UI_DIR),
    ("backend/templates/components/home/TagsDeck/*", _TAGS_UI_DIR),
    ("backend/templates/components/home/MemberDeck/*", _MEMBERS_UI_DIR),
    ("backend/templates/components/home/SearchMode/*", _SEARCH_UI_DIR),
    ("backend/templates/components/splash/*", _SPLASH_UI_DIR),
    ("backend/templates/components/admin/*", _ADMIN),
    ("backend/templates/admin_portal/*", _ADMIN),
    ("backend/templates/error_pages/*", ("splash_ui",)),
    ("backend/templates/email_templates/*", ("splash", "account_and_support")),
    ("backend/templates/modals/splashModals.html", _SPLASH_UI_DIR),
    ("backend/templates/modals/transferOwnerModal.html", ("members_ui", "utubs_ui")),
    ("backend/templates/modals/homeModalBase.html", _HOME_DECKS_UI),
    ("backend/templates/pages/home.html", _union(_HOME_DECKS_UI, _SEARCH_UI_DIR)),
    ("backend/templates/pages/splash.html", _SPLASH_UI_DIR),
    ("backend/templates/pages/settings.html", _SETTINGS_UI_DIR),
    ("backend/templates/pages/admin_metrics.html", _METRICS_UI_DIR),
    ("backend/templates/pages/contact_us.html", _CONTACT),
    ("backend/templates/pages/privacy_policy.html", ("splash_ui",)),
    ("backend/templates/pages/terms_and_conditions.html", ("splash_ui",)),
    ("backend/templates/pages/short_link.html", _SHORT_LINKS),
    ("backend/templates/pages/invite.html", _INVITE_PAGE),
    ("backend/templates/pages/share.html", _SHARE_PAGE_UI),
    # --- backend domains (same markers as their blueprint) ------------------
    ("backend/testing/*", _union(_SPLASH, _USERS)),
    # Imported by splash (OAuth linking), users and members services.
    ("backend/utils/reauth_throttle.py", _union(_SPLASH, _USERS, _MEMBERS)),
    ("backend/splash/*", _SPLASH),
    ("backend/utubs/*", _UTUBS),
    ("backend/members/*", _MEMBERS),
    ("backend/urls/*", _URLS),
    ("backend/short_links/*", ("short_links", "unit")),
    ("backend/invite_links/*", ("invite_links", "unit")),
    ("backend/share_target/*", _SHARE_TARGET),
    # backend/tags/ serves the utub_tags and utub_url_tags blueprints.
    ("backend/tags/*", _TAGS),
    ("backend/search/*", _SEARCH),
    ("backend/users/*", _USERS),
    ("backend/contact/*", _CONTACT),
    ("backend/admin/*", _ADMIN),
    ("backend/metrics/*", _union(_METRICS, ("unit",))),
    ("backend/system/*", _SYSTEM),
    ("backend/api_v1/*", _API_V1),
    ("backend/cli/*", ("cli", "unit")),
    ("backend/endpoint_registry/*", ("unit", "cli")),
    ("migrations/versions/*", ("cli",)),
    ("migrations/script.py.mako", ("cli",)),
    # --- frontend (vitest files run under make test-js, not pytest) ---------
    ("frontend/vite-env.d.ts", ()),
    ("frontend/admin/metrics-*", _METRICS_UI_DIR),
    ("frontend/admin/render-*", _METRICS_UI_DIR),
    ("frontend/admin/*-card.ts", _METRICS_UI_DIR),
    ("frontend/admin-metrics.ts", _METRICS_UI_DIR),
    ("frontend/admin/*", _union(_ADMIN_UI_DIR, _ADMIN_WEBHOOKS_UI_DIR)),
    ("frontend/admin.ts", _union(_ADMIN_UI_DIR, _ADMIN_WEBHOOKS_UI_DIR)),
    ("frontend/home/urls/tags/*", _union(_TAGS_UI_DIR, _URLS_UI_DIR)),
    ("frontend/home/urls/*", _URLS_UI_DIR),
    ("frontend/home/tags/*", _TAGS_UI_DIR),
    ("frontend/home/members/*", _MEMBERS_UI_DIR),
    ("frontend/home/utubs/*", _UTUBS_UI_DIR),
    ("frontend/home/search/*", _SEARCH_UI_DIR),
    ("frontend/home/trash/*", _union(_TRASH_UI_DIR, ("utubs_ui",))),
    (
        "frontend/home/onboarding/*",
        _union(_UTUBS_UI_DIR, _MEMBERS_UI_DIR, _TAGS_UI_DIR),
    ),
    ("frontend/home/*", _HOME_UI_DIR),
    ("frontend/main.ts", _HOME_UI_DIR),
    ("frontend/splash/*", _SPLASH_UI_DIR),
    ("frontend/splash.ts", _SPLASH_UI_DIR),
    ("frontend/error.ts", ("splash_ui",)),
    ("frontend/settings/*", _SETTINGS_UI_DIR),
    ("frontend/settings.ts", _SETTINGS_UI_DIR),
    ("frontend/contact.ts", _CONTACT),
    ("frontend/navbar.ts", ("splash_ui", "home_ui")),
    ("frontend/short-link.ts", _SHORT_LINKS),
    ("frontend/styles/short-link.css", _SHORT_LINKS),
    ("frontend/share/*", _SHARE_PAGE_UI),
    ("frontend/share.ts", _SHARE_PAGE_UI),
    ("frontend/styles/share.css", _SHARE_PAGE_UI),
    ("frontend/invite.ts", _INVITE_PAGE),
    ("frontend/styles/invite.css", _INVITE_PAGE),
    (
        "frontend/logic/*",
        _union(_URLS_UI_DIR, _TAGS_UI_DIR, _MEMBERS_UI_DIR, _UTUBS_UI_DIR),
    ),
    ("frontend/styles/home/*", _HOME_DECKS_UI),
    (
        "frontend/styles/admin/*",
        _union(_ADMIN_UI_DIR, _ADMIN_WEBHOOKS_UI_DIR, _METRICS_UI_DIR),
    ),
    ("frontend/styles/settings/*", _SETTINGS_UI_DIR),
    ("frontend/styles/splash.css", _SPLASH_UI_DIR),
    ("frontend/styles/privacy-terms.css", ("splash_ui",)),
    # The contact page has no UI marker; its integration tests don't load CSS.
    ("frontend/styles/contact.css", ()),
    # --- scripts ------------------------------------------------------------
    ("scripts/flush_metrics.py", ("cli",)),
    ("scripts/sample_gauges.py", ("cli",)),
    ("scripts/purge_audit_log.py", ("admin",)),
    ("scripts/run_backup_if_requested.py", ("admin",)),
    ("scripts/trash_retention.py", ("unit", "trash")),
    ("scripts/purge_trash.py", ("unit", "trash")),
    ("scripts/purge_short_links.py", ("unit", "short_links")),
    ("scripts/purge_invite_links.py", ("unit", "invite_links")),
    ("scripts/notifs_hub.py", ("unit", "urls", "splash", "account_and_support")),
    ("backend/utils/notifs_hub_credentials.py", ("unit", "admin")),
    ("scripts/notifs_ops_tally.py", ("unit",)),
    ("scripts/*.py", ("unit",)),
    ("scripts/*.sh", ("unit", "admin")),
)


# ---------------------------------------------------------------------------
# Resolution
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Selection:
    """The markers a set of changed files affects, and why, per file."""

    markers: frozenset[str]
    everything: bool
    host_static: bool
    reasons: tuple[tuple[str, str, tuple[str, ...]], ...]

    def _pick(self, declared: Collection[str], *, is_ui: bool) -> list[str]:
        pool = declared if self.everything else self.markers
        return sorted(marker for marker in pool if marker.endswith(UI_SUFFIX) == is_ui)

    def integration_markers(self, declared: Collection[str]) -> list[str]:
        """Sorted non-UI markers; every declared non-UI marker when `everything`."""
        return self._pick(declared, is_ui=False)

    def ui_markers(self, declared: Collection[str]) -> list[str]:
        """Sorted `*_ui` markers; every declared UI marker when `everything`."""
        return self._pick(declared, is_ui=True)


@dataclass(frozen=True)
class _RegistryLink:
    kind: str
    endpoint: str
    blueprint: str


def _first_match(path: str, globs: Iterable[str]) -> str | None:
    return next((glob for glob in globs if fnmatch.fnmatchcase(path, glob)), None)


def _path_row(path: str) -> MarkerRow | None:
    return next(
        (row for row in PATH_MARKERS if fnmatch.fnmatchcase(path, row[0])), None
    )


def _module_file(dotted_module: str) -> str:
    return dotted_module.replace(".", "/") + ".py"


def _schema_modules(schemas: dict[str, Any] | None) -> set[str]:
    """Dotted schema modules a row references (`errors` is broad, so skipped)."""
    if schemas is None:
        return set()
    dotted_classes = [schemas.get(part) for part in ("request", "query", "response")]
    dotted_classes.extend((schemas.get("status_codes") or {}).values())
    modules = {
        dotted_class.rsplit(".", 1)[0]
        for dotted_class in dotted_classes
        if isinstance(dotted_class, str) and dotted_class
    }
    return modules - _SKIPPED_SCHEMA_MODULES


def _registry_index(registry: dict[str, Any]) -> dict[str, list[_RegistryLink]]:
    """Repo-relative file -> the registry rows that name it, and how."""
    index: dict[str, list[_RegistryLink]] = {}

    def link(file_path: str, kind: str, row: dict[str, Any]) -> None:
        index.setdefault(file_path, []).append(
            _RegistryLink(
                kind=kind, endpoint=row["endpoint"], blueprint=row["blueprint"]
            )
        )

    for row in registry["endpoints"]:
        link(row["handler"].split(":")[0], "handler", row)
        for service in row.get("services") or []:
            link(_module_file(service.split(":")[0]), "service", row)
        for schema_module in sorted(_schema_modules(row["schemas"])):
            link(_module_file(schema_module), "schema", row)
        for template in row.get("templates") or []:
            link(f"backend/templates/{template}", "template", row)
    return index


def _registry_reason(links: list[_RegistryLink]) -> str:
    parts: list[str] = []
    for kind in ("handler", "service", "schema", "template"):
        endpoints = list(
            dict.fromkeys(link.endpoint for link in links if link.kind == kind)
        )
        if not endpoints:
            continue
        shown = ", ".join(endpoints[:REASON_ENDPOINT_LIMIT])
        hidden = len(endpoints) - REASON_ENDPOINT_LIMIT
        parts.append(
            f"registry {kind} {shown}" + (f" (+{hidden} more)" if hidden > 0 else "")
        )
    return "; ".join(parts)


def _is_test_file(path: str) -> bool:
    return path.startswith("tests/") and fnmatch.fnmatchcase(
        path.rsplit("/", 1)[-1], "test_*.py"
    )


def _is_mark_namespace(node: ast.expr) -> bool:
    """`<name>.mark` (`pytest.mark`, or an alias such as `pt.mark`) or a bare
    `mark` (`from pytest import mark`)."""
    if isinstance(node, ast.Attribute):
        return node.attr == MARK_NAMESPACE and isinstance(node.value, ast.Name)
    return isinstance(node, ast.Name) and node.id == MARK_NAMESPACE


def _mark_names(expression: ast.AST) -> set[str]:
    """Every `X` in a `pytest.mark.X` reference anywhere inside `expression`."""
    return {
        node.attr
        for node in ast.walk(expression)
        if isinstance(node, ast.Attribute) and _is_mark_namespace(node.value)
    }


def _applied_marks(text: str) -> set[str]:
    """The marker names a test module applies: `pytestmark` assignments (module
    or class level) and `@pytest.mark.X` decorators, including any
    `pytest.param(..., marks=...)` inside one. Marker names in strings or
    comments are ignored. Text the parser rejects (a syntax error, or too
    deeply nested: MemoryError / RecursionError) falls back to a whole-text
    scan for any `mark.X` (covering `pt.mark.X` and `from pytest import
    mark`), which over-selects rather than under-selects."""
    try:
        tree = ast.parse(text)
    except SyntaxError, MemoryError, RecursionError:
        return set(_MARK_PATTERN.findall(text))
    marks: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            targets: list[ast.expr] = node.targets
            value: ast.expr | None = node.value
        elif isinstance(node, ast.AnnAssign):
            targets, value = [node.target], node.value
        elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            for decorator in node.decorator_list:
                marks.update(_mark_names(decorator))
            continue
        else:
            continue
        if value is not None and any(
            isinstance(target, ast.Name) and target.id == PYTESTMARK_NAME
            for target in targets
        ):
            marks.update(_mark_names(value))
    return marks


@dataclass(frozen=True)
class _FileResult:
    markers: tuple[str, ...]
    reason: str
    everything: bool = False


def _resolve_file(
    path: str,
    *,
    index: dict[str, list[_RegistryLink]],
    declared_markers: Collection[str],
    read_text: Callable[[str], str | None],
    prefix: str,
) -> _FileResult:
    """Steps 3-7 for one file; `prefix` carries a step-2 host-static note."""
    broad_glob = _first_match(path, BROAD_GLOBS)
    if broad_glob is not None:
        return _FileResult((), f"{prefix}broad: {broad_glob}", everything=True)

    if _is_test_file(path):
        text = read_text(path)
        if text is not None:
            parsed = sorted(_applied_marks(text).intersection(declared_markers))
            if parsed:
                return _FileResult(tuple(parsed), f"{prefix}pytestmark in test file")
        prefix += "deleted test file; " if text is None else "unmarked test file; "

    links = index.get(path, [])
    registry_markers: list[str] = []
    for registry_link in links:
        blueprint_markers = BLUEPRINT_MARKERS.get(registry_link.blueprint)
        if blueprint_markers is None:
            return _FileResult(
                (),
                f"{prefix}unknown blueprint {registry_link.blueprint} — safe default",
                everything=True,
            )
        registry_markers.extend(blueprint_markers)
        registry_markers.extend(
            ENDPOINT_MARKER_OVERRIDES.get(registry_link.endpoint, ())
        )

    reason_parts: list[str] = []
    if links:
        reason_parts.append(_registry_reason(links))
    row = _path_row(path)
    if row is not None:
        reason_parts.append(f"path {row[0]}")
    if not reason_parts:
        return _FileResult((), f"{prefix}{UNMAPPED_REASON}", everything=True)
    path_markers = row[1] if row is not None else ()
    return _FileResult(
        _union(tuple(registry_markers), path_markers),
        prefix + "; ".join(reason_parts),
    )


def resolve_markers(
    changed_files: list[str],
    registry: dict[str, Any],
    declared_markers: set[str],
    read_text: Callable[[str], str | None],
) -> Selection:
    """Map repo-relative changed files to the markers they affect."""
    index = _registry_index(registry)
    markers: set[str] = set()
    everything = False
    host_static = False
    reasons: list[tuple[str, str, tuple[str, ...]]] = []

    for path in changed_files:
        if (
            _first_match(path, NO_IMPACT_EXEMPT) is None
            and _first_match(path, NO_IMPACT_GLOBS) is not None
        ):
            reasons.append((path, NO_IMPACT_REASON, ()))
            continue
        prefix = ""
        if _first_match(path, HOST_STATIC_GLOBS) is not None:
            host_static = True
            prefix = "host-static; "
        result = _resolve_file(
            path,
            index=index,
            declared_markers=declared_markers,
            read_text=read_text,
            prefix=prefix,
        )
        everything = everything or result.everything
        markers.update(result.markers)
        reasons.append((path, result.reason, tuple(sorted(result.markers))))

    undeclared = markers - set(declared_markers)
    if undeclared:
        raise ValueError(
            f"markers not declared in pytest.ini: {', '.join(sorted(undeclared))}"
        )
    return Selection(
        markers=frozenset(markers),
        everything=everything,
        host_static=host_static,
        reasons=tuple(reasons),
    )


def read_declared_markers(pytest_ini: Path) -> set[str]:
    """Marker names from the indented lines of pytest.ini's `markers =` block.

    Raises ValueError when no marker is declared: an empty set would make an
    everything selection expand to nothing.
    """
    declared: set[str] = set()
    in_markers_block = False
    for line in pytest_ini.read_text(encoding="utf-8").splitlines():
        if not in_markers_block:
            in_markers_block = _MARKERS_HEADER_PATTERN.match(line) is not None
            continue
        stripped = line.strip()
        if not stripped:
            continue
        if not line.startswith(("\t", " ")):
            break
        if stripped.startswith("#"):
            continue
        name = stripped.split(":", 1)[0].split("(", 1)[0].strip()
        if _MARKER_NAME_PATTERN.fullmatch(name) is None:
            raise ValueError(f"invalid marker name in {pytest_ini}: {name!r}")
        declared.add(name)
    if not declared:
        raise ValueError(f"no markers declared in {pytest_ini}")
    return declared


# ---------------------------------------------------------------------------
# Diff
# ---------------------------------------------------------------------------


def _git(
    run: Callable[..., subprocess.CompletedProcess[str]], *git_args: str
) -> subprocess.CompletedProcess[str]:
    try:
        return run(
            ["git", *git_args],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as os_error:
        raise SelectionError(f"cannot run git: {os_error}") from os_error
    except UnicodeDecodeError as decode_error:
        raise SelectionError(
            f"git output is not UTF-8 (a non-UTF-8 file name?): {decode_error}"
        ) from decode_error


def _nul_separated_paths(completed: subprocess.CompletedProcess[str]) -> set[str]:
    """Paths from `-z` output: NUL-separated, never quoted, never stripped."""
    return {path for path in completed.stdout.split("\0") if path}


def collect_changed_files(
    base: str,
    run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> list[str]:
    """Sorted files changed since `git merge-base <base> HEAD`, plus untracked ones.

    `--no-renames` lists a rename as delete + add, so the old path still selects.
    """
    if base.startswith("-"):
        raise SelectionError(f"base must not start with '-': {base}")
    merge_base = _git(run, "merge-base", base, "HEAD")
    if merge_base.returncode != 0:
        raise SelectionError(
            f"cannot resolve merge-base with {base} — run git fetch origin"
        )
    merge_base_sha = merge_base.stdout.strip()

    diff = _git(run, "diff", "--name-only", "--no-renames", "-z", merge_base_sha)
    if diff.returncode != 0:
        raise SelectionError(
            f"git diff against {merge_base_sha} failed: {diff.stderr.strip()}"
        )
    untracked = _git(run, "ls-files", "--others", "--exclude-standard", "-z")
    if untracked.returncode != 0:
        raise SelectionError(f"git ls-files failed: {untracked.stderr.strip()}")
    return sorted(_nul_separated_paths(diff) | _nul_separated_paths(untracked))


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------


def format_expression(markers: Iterable[str]) -> str:
    """A pytest `-m` expression: sorted markers joined with " or " ("" if none)."""
    return " or ".join(sorted(markers))


def _footer_line(label: str, markers: list[str], *, everything: bool) -> str:
    expression = format_expression(markers) or "none"
    if everything:
        return f"{label}: everything — {expression}"
    return f"{label}: {expression}"


def format_report(selection: Selection, declared: Collection[str]) -> str:
    """One `<path>  →  <markers> (<reason>)` line per file, then the footer."""
    lines = [
        f"{path}  →  {', '.join(markers) or EMPTY_MARKERS} ({reason})"
        for path, reason, markers in selection.reasons
    ] or ["No changed files."]
    lines.extend(
        [
            "",
            _footer_line(
                "Integration",
                selection.integration_markers(declared),
                everything=selection.everything,
            ),
            _footer_line(
                "UI", selection.ui_markers(declared), everything=selection.everything
            ),
            f"Host-static: {'yes' if selection.host_static else 'no'}",
        ]
    )
    return "\n".join(lines)


def registry_staleness_warning(changed_files: Collection[str]) -> str | None:
    """A warning when a route file changed but the registry JSON did not."""
    if REGISTRY_FILE in changed_files:
        return None
    if all(_first_match(path, ROUTE_FILE_GLOBS) is None for path in changed_files):
        return None
    return (
        "WARNING: route file changed but endpoint registry not regenerated"
        " — run make generate-endpoints"
    )


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def _read_repo_file(rel: str) -> str | None:
    """A repo-relative file's text, or None when it does not exist (deleted).

    A path that resolves outside the repo root (`../` escapes, symlinks out)
    is treated as absent, so `--files` can never read beyond the checkout.
    """
    repo_file = (REPO_ROOT / rel).resolve()
    if not repo_file.is_relative_to(REPO_ROOT.resolve()):
        return None
    if not repo_file.is_file():
        return None
    return repo_file.read_text(encoding="utf-8", errors="replace")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="affected_markers.py",
        description="Map the branch diff to the pytest markers it affects.",
    )
    subcommands = parser.add_subparsers(dest="command", required=True)
    expr_parser = subcommands.add_parser(
        "expr", help="print one kind's markers as a pytest -m expression"
    )
    expr_parser.add_argument("--kind", choices=("integration", "ui"), required=True)
    host_static_parser = subcommands.add_parser(
        "host-static", help="print 1 if a host-static file changed, else 0"
    )
    report_parser = subcommands.add_parser(
        "report", help="print each changed file's markers and why"
    )
    for subparser in (expr_parser, host_static_parser, report_parser):
        subparser.add_argument(
            "--base", default="origin/main", help="diff base ref (default: origin/main)"
        )
        subparser.add_argument(
            "--files",
            nargs="*",
            default=None,
            help="use these repo-relative files instead of the git diff",
        )
        subparser.add_argument(
            "--registry",
            type=Path,
            default=DEFAULT_REGISTRY,
            help="registry JSON (default: docs/endpoints/endpoint-registry.json)",
        )
        subparser.add_argument(
            "--pytest-ini",
            type=Path,
            default=PYTEST_INI,
            help="pytest.ini declaring the markers (default: pytest.ini)",
        )
    return parser


def _load_registry(registry_path: Path) -> dict[str, Any]:
    try:
        return json.loads(registry_path.read_text(encoding="utf-8"))
    except FileNotFoundError as missing:
        raise SelectionError(
            f"endpoint registry not found: {registry_path} — run make generate-endpoints"
        ) from missing
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as read_error:
        raise SelectionError(
            f"endpoint registry unreadable: {registry_path} — {read_error}"
        ) from read_error


def main(
    argv: list[str] | None = None,
    run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> int:
    args = _build_parser().parse_args(argv)
    try:
        registry = _load_registry(args.registry)
        declared = read_declared_markers(args.pytest_ini)
        changed_files = (
            collect_changed_files(args.base, run=run)
            if args.files is None
            else sorted(set(args.files))
        )
        try:
            _registry_index(registry)
        except (KeyError, TypeError, AttributeError) as shape_error:
            raise SelectionError(
                f"endpoint registry unreadable: {args.registry} — {shape_error!r}"
            ) from shape_error
        selection = resolve_markers(changed_files, registry, declared, _read_repo_file)
    except (SelectionError, ValueError, OSError, UnicodeDecodeError) as failure:
        print(failure, file=sys.stderr)
        return 1

    if args.command == "expr":
        kind_markers = (
            selection.ui_markers(declared)
            if args.kind == "ui"
            else selection.integration_markers(declared)
        )
        print(format_expression(kind_markers))
    elif args.command == "host-static":
        print(1 if selection.host_static else 0)
    else:
        print(format_report(selection, declared))
        warning = registry_staleness_warning(changed_files)
        if warning is not None:
            print(warning, file=sys.stderr)
    return 0


__all__ = [
    "BLUEPRINT_MARKERS",
    "BROAD_GLOBS",
    "DEFAULT_REGISTRY",
    "ENDPOINT_MARKER_OVERRIDES",
    "HOST_STATIC_GLOBS",
    "NO_IMPACT_EXEMPT",
    "NO_IMPACT_GLOBS",
    "PATH_MARKERS",
    "PYTEST_INI",
    "REPO_ROOT",
    "UI_SUFFIX",
    "Selection",
    "SelectionError",
    "collect_changed_files",
    "format_expression",
    "format_report",
    "main",
    "read_declared_markers",
    "registry_staleness_warning",
    "resolve_markers",
]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
