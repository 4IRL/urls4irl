import logging
import os
import time
import warnings
from pathlib import Path
from typing import Any, Awaitable, Callable, Generator, Optional, Tuple, Union

import pytest
import redis
from flask import Flask
from flask.testing import FlaskClient, FlaskCliRunner
from flask_login import FlaskLoginClient
from flask_session.redis import RedisSessionInterface
from redis import Redis
from sqlalchemy import create_engine, event, text
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import scoped_session, sessionmaker

from backend import create_app, db
from backend.admin import webhooks_badge_cache as admin_badge_cache
from backend.config import (
    POSTGRES_PASSWORD,
    POSTGRES_TEST_DB,
    POSTGRES_TEST_USER,
    TEST_DB_HOST,
    TEST_GITHUB_OAUTH_CLIENT_ID,
    TEST_GITHUB_OAUTH_CLIENT_SECRET,
    TEST_GOOGLE_OAUTH_CLIENT_ID,
    TEST_GOOGLE_OAUTH_CLIENT_SECRET,
    TEST_METRICS_REDIS_URI,
    TEST_REDIS_URI,
    ConfigTest,
)
from backend.models.urls import Urls
from backend.models.users import User_Role, Users
from backend.models.utub_members import Member_Role, Utub_Members
from backend.models.utub_tags import Utub_Tags
from backend.models.utub_url_tags import Utub_Url_Tags
from backend.models.utub_urls import Utub_Urls
from backend.models.utubs import Utubs
from backend.utils.db_uri_builder import build_db_uri
from backend.utils.strings import model_strs
from backend.utils.strings.config_strs import CONFIG_ENVS
from backend.utils.strings.url_validation_strs import URL_VALIDATION
from scripts import ci_ui_legs, testrun_resources
from tests.hub_stub import HubEnv
from tests.models_for_test import (
    all_empty_utubs,
    all_tags,
    maximum_tags,
    valid_empty_utub_1,
    valid_url_strings,
    valid_user_1,
    valid_user_2,
    valid_user_3,
)
from tests.utils_for_test import (
    HideListSeed,
    clear_database,
    get_csrf_token,
    seed_hide_list_utub,
)

# Per-run Redis isolation: every worker of every pytest invocation LEASES its
# session and metrics Redis DB indices (scripts/testrun_resources.py) instead of
# deriving them from the xdist worker number, which is unique only inside one
# invocation. A lease is a self-expiring `SET NX EX` owner key under
# `u4i:test_lease:*` on the persistent shared-redis DB 0, so concurrent runs on
# one host never share an index, and a SIGKILLed run's leases lapse on their
# own. The pool is every index the instance's live `CONFIG GET databases`
# reports, minus the reserved ones (DB 0, which holds live dev state, and the
# session pool's configured base DB). Locally, `make capacity` sizes
# `redis-metrics --databases` so the metrics pool fits the largest worker count.

# Make the shared metrics-UI fixtures (metrics_redis_client,
# metrics_enabled_for_ui, metrics_registry_synced, clear_metrics_state(_mobile),
# pg_conn_for_metrics(_mobile)) available to every UI test that requests
# them. Declared at the top-level `tests/` conftest because pytest disallows
# `pytest_plugins` in non-root conftests (it would scope the plugin to the
# entire test suite rather than just the subtree, which pytest treats as a
# misuse). The fixtures themselves only resolve their session-scoped
# dependencies (`worker_metrics_redis_uri`, `parallelize_app`, etc.) when a
# test actually requests one of them, so integration tests are unaffected.
#
# `tests.functional.failure_artifacts` (UI failure artifacts) is registered
# here rather than re-exported from `tests/functional/conftest.py` so its
# session hooks (`pytest_configure` run-id pinning, `pytest_sessionstart`
# pruning, `pytest_sessionfinish` index writing) also run on the xdist
# CONTROLLER, which only collects on workers and so never imports the nested
# conftest. Its hooks are inert outside UI runs (nothing is written unless a
# page fixture captured a failure). `pytester` is registered here too, because
# `pytest_plugins` is root-only; it backs the failure-artifacts plugin tests.
pytest_plugins = [
    "tests.functional.metrics_helpers.conftest_fragment",
    "tests.functional.failure_artifacts",
    "pytester",
]

# Per-module worker seconds that balance the CI UI shards (see scripts/ci_ui_legs.py).
CI_MODULE_WEIGHTS_PATH = Path(__file__).parent / "functional" / "ci_module_weights.json"


class AjaxFlaskClient(FlaskClient):
    """FlaskClient subclass that injects X-Requested-With: XMLHttpRequest on every request."""

    def open(self, *args: Any, **kwargs: Any) -> Any:
        headers = kwargs.get("headers", {})
        if headers is None:
            headers = {}
        if isinstance(headers, dict):
            headers = dict(headers)
        if URL_VALIDATION.X_REQUESTED_WITH not in headers:
            headers[URL_VALIDATION.X_REQUESTED_WITH] = URL_VALIDATION.XMLHTTPREQUEST
        kwargs["headers"] = headers
        return super().open(*args, **kwargs)


class AjaxFlaskLoginClient(FlaskLoginClient):
    """FlaskLoginClient that also injects X-Requested-With: XMLHttpRequest."""

    def open(self, *args: Any, **kwargs: Any) -> Any:
        headers = kwargs.get("headers", {})
        if headers is None:
            headers = {}
        if isinstance(headers, dict):
            headers = dict(headers)
        if URL_VALIDATION.X_REQUESTED_WITH not in headers:
            headers[URL_VALIDATION.X_REQUESTED_WITH] = URL_VALIDATION.XMLHTTPREQUEST
        kwargs["headers"] = headers
        return super().open(*args, **kwargs)


def pytest_collection_modifyitems(
    session: pytest.Session, config: pytest.Config, items: list[pytest.Item]
) -> None:
    # CI selects a single marker per job via GITHUB_TEST_MARKER. Local runs
    # (Makefile targets pass `-m <marker>` directly to pytest) leave this
    # unset, so no filtering happens here.
    target_marker = os.getenv("GITHUB_TEST_MARKER")

    if target_marker and ci_ui_legs.is_ui_leg_marker(target_marker):
        # UI legs: one owning leg per test, modules packed into shards.
        shard_value = os.getenv("GITHUB_TEST_SHARD", ci_ui_legs.DEFAULT_SHARD)
        shard_index, shard_count = ci_ui_legs.parse_shard(shard_value)
        weights = ci_ui_legs.load_weights(CI_MODULE_WEIGHTS_PATH)

        def _module(item: pytest.Item) -> str:
            return item.nodeid.split("::")[0]

        def _names(item: pytest.Item) -> set[str]:
            return {marker.name for marker in item.iter_markers()}

        owned_modules = {
            _module(item)
            for item in items
            if ci_ui_legs.owner_marker(_names(item)) == target_marker
        }
        shard_module_set = ci_ui_legs.shard_modules(
            owned_modules, weights, shard_count
        )[shard_index]

        selected_items = []
        deselected_items = []
        for item in items:
            if ci_ui_legs.selects(
                _names(item),
                _module(item),
                target_marker,
                shard_index,
                shard_module_set,
            ):
                selected_items.append(item)
            else:
                deselected_items.append(item)

        print(
            f"Running marker: {target_marker} shard {shard_index}/{shard_count} "
            f"(selected {len(selected_items)}, deselected {len(deselected_items)})"
        )
        config.hook.pytest_deselected(items=deselected_items)
        items[:] = selected_items
    elif target_marker:
        deselected_items = []
        selected_items = []

        for item in items:
            if item.get_closest_marker(target_marker) is None:
                deselected_items.append(item)
            else:
                selected_items.append(item)

        print(f"Running marker: {target_marker}")
        config.hook.pytest_deselected(items=deselected_items)
        items[:] = selected_items


def pytest_addoption(parser):
    """
    Option 1:
    Adds CLI option for headless operation.
    Default runs tests headless; option to observe UI interactions when debugging by assigning False.

    Option 2:
    Adds CLI option for display of pytest debug strings.
    Default keeps all strings hidden from CLI.

    Option 3:
    Adds CLI option for display of Flask logs.
    Default keeps all strings hidden from CLI.
    """

    # Option 1: Headless
    parser.addoption(
        "--show_browser",
        default=False,
        action="store_true",
        help="Show browser when included",
    )

    # Option 2: Show Pytest debug strings
    parser.addoption(
        "--DS",
        default=False,
        action="store_true",
        help="Show debug strings when included",
    )

    # Option 3: Show Flask logs
    parser.addoption(
        "--FL", default=False, action="store_true", help="Show Flask logs when included"
    )


warnings.filterwarnings(
    "ignore", category=DeprecationWarning
)  # , message="'flask.Markup' is deprecated and will be removed in Flask 2.4. Import 'markupsafe.Markup' instead.")


REDIS_DEFAULT_MAX_DATABASES = 16
MEMORY_REDIS_URI = "memory://"


def _is_real_redis_uri(redis_uri: Optional[str]) -> bool:
    return bool(redis_uri) and redis_uri != MEMORY_REDIS_URI


def _redis_database_count(redis_base_uri: str) -> int:
    """Return the live `CONFIG GET databases` of the instance at `redis_base_uri`."""
    probe = Redis.from_url(f"{redis_base_uri}/0")
    try:
        return int(
            probe.config_get("databases").get("databases", REDIS_DEFAULT_MAX_DATABASES)
        )
    finally:
        probe.close()


def _leased_redis_uri(
    lease_client: Redis,
    pool: str,
    redis_base_uri: str,
    reserved: frozenset[int],
    owner: str,
) -> Generator[str, None, None]:
    """Lease a DB index on `redis_base_uri` for `owner`, yield its URI, then release it.

    The leased DB is flushed on acquire, because a crashed previous holder may
    have left keys behind.
    """
    candidates = testrun_resources.lease_pool(
        _redis_database_count(redis_base_uri), reserved
    )
    index = testrun_resources.acquire_lease(lease_client, pool, candidates, owner)
    try:
        leased_uri = f"{redis_base_uri}/{index}"
        flush_client = Redis.from_url(leased_uri)
        try:
            flush_client.flushdb()
        finally:
            flush_client.close()
        yield leased_uri
    finally:
        testrun_resources.release_lease(lease_client, pool, index, owner)


@pytest.fixture(scope="session")
def ignore_deprecation_warning():
    warnings.filterwarnings("ignore", category=DeprecationWarning)
    yield
    warnings.resetwarnings()


@pytest.fixture(scope="session")
def worker_db_uri(worker_id: str, testrun_uid: str) -> Generator[str, None, None]:
    """Provides a per-run, per-worker database URI, creating and dropping its DB.

    The name is `{POSTGRES_TEST_DB}_{uid8}_{worker}`, keyed on xdist's
    `testrun_uid`, so two concurrent pytest invocations never share a database
    (`master` is treated like any other worker).
    """
    assert POSTGRES_TEST_DB, "POSTGRES_TEST_DB must be set for tests"
    worker_db_name = testrun_resources.test_db_name(
        POSTGRES_TEST_DB, testrun_uid, worker_id
    )

    admin_uri = build_db_uri(
        username=POSTGRES_TEST_USER,
        password=POSTGRES_PASSWORD,
        database="postgres",
        database_host=TEST_DB_HOST,
    )
    worker_uri = build_db_uri(
        username=POSTGRES_TEST_USER,
        password=POSTGRES_PASSWORD,
        database=worker_db_name,
        database_host=TEST_DB_HOST,
    )

    def _drop_worker_db(conn) -> None:
        # Client backends only: an autovacuum worker on the DB has no role, which
        # Postgres treats as superuser, so the non-superuser test role gets
        # InsufficientPrivilege terminating it. DROP DATABASE cancels autovacuum itself.
        conn.execute(
            text(
                f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                f"WHERE datname = '{worker_db_name}' AND pid <> pg_backend_pid() "
                f"AND backend_type = 'client backend'"
            )
        )
        conn.execute(text(f'DROP DATABASE IF EXISTS "{worker_db_name}"'))

    engine = create_engine(admin_uri, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        _drop_worker_db(conn)
        conn.execute(text(f'CREATE DATABASE "{worker_db_name}"'))
        # The creation epoch is the `make reset-test-dbs` reaper's age signal.
        conn.execute(
            text(
                f'COMMENT ON DATABASE "{worker_db_name}" '
                f"IS 'u4i-test created_epoch={int(time.time())}'"
            )
        )
    engine.dispose()

    yield worker_uri

    engine = create_engine(admin_uri, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        _drop_worker_db(conn)
    engine.dispose()


@pytest.fixture(scope="session")
def lease_redis_client() -> Generator[Optional[Redis], None, None]:
    """Client on the persistent shared-redis DB 0, where every pool's leases live.

    Yields None when the shared Redis is the in-memory stub (nothing to lease).
    """
    if not _is_real_redis_uri(TEST_REDIS_URI):
        yield None
        return
    redis_base_uri, _ = testrun_resources.split_redis_uri(
        TEST_REDIS_URI, "TEST_REDIS_URI"
    )
    client = Redis.from_url(f"{redis_base_uri}/0")
    try:
        yield client
    finally:
        client.close()


@pytest.fixture(scope="session")
def worker_redis_uri(
    worker_id: str, testrun_uid: str, lease_redis_client: Optional[Redis]
) -> Generator[str, None, None]:
    """Yields this worker's leased session/enforcement DB URI on the shared Redis.

    The lease never hands out DB 0 (live dev state) or `TEST_REDIS_URI`'s own
    base DB, and is released on teardown.
    """
    if not _is_real_redis_uri(TEST_REDIS_URI) or lease_redis_client is None:
        yield TEST_REDIS_URI
        return
    redis_base_uri, base_db = testrun_resources.split_redis_uri(
        TEST_REDIS_URI, "TEST_REDIS_URI"
    )
    yield from _leased_redis_uri(
        lease_redis_client,
        testrun_resources.SESSION_POOL,
        redis_base_uri,
        frozenset({0, base_db}),
        testrun_resources.lease_owner(testrun_uid, worker_id),
    )


@pytest.fixture(scope="session")
def worker_metrics_redis_uri(
    worker_id: str, testrun_uid: str, lease_redis_client: Optional[Redis]
) -> Generator[str, None, None]:
    """Yields this worker's leased DB URI on the dedicated redis-metrics container.

    The index is leased from every DB the container reports minus
    `METRICS_RESERVED_INDICES` (DB 0 is the runtime `METRICS_REDIS_URI`), so a
    sequential `master` run and a parallel `gw0` run never share a metrics DB.
    The lease key itself lives on the shared Redis (`lease_redis_client`),
    because redis-metrics is `allkeys-lru` with no persistence. The container's
    database count is the derived `REDIS_METRICS_DATABASES` from `make capacity`.
    A real TEST_METRICS_REDIS_URI therefore requires a real TEST_REDIS_URI,
    because that is where the lease lives.
    """
    if not _is_real_redis_uri(TEST_METRICS_REDIS_URI):
        yield TEST_METRICS_REDIS_URI
        return
    if lease_redis_client is None:
        raise RuntimeError(
            "TEST_METRICS_REDIS_URI is a real Redis but TEST_REDIS_URI is not, so "
            "there is no shared Redis to hold the metrics DB lease. Point "
            "TEST_REDIS_URI at the shared Redis instance."
        )
    redis_base_uri, _ = testrun_resources.split_redis_uri(
        TEST_METRICS_REDIS_URI, "TEST_METRICS_REDIS_URI"
    )
    session_redis_base_uri, _ = testrun_resources.split_redis_uri(
        TEST_REDIS_URI, "TEST_REDIS_URI"
    )
    if redis_base_uri == session_redis_base_uri:
        # Two lease pools on one instance could hand out the same index, and
        # each holder would then FLUSHDB the other's data.
        raise ValueError(
            f"TEST_METRICS_REDIS_URI and TEST_REDIS_URI both point at "
            f"{redis_base_uri}; the metrics DBs must live on a separate Redis "
            "instance (e.g. redis://redis-metrics:6379/0)."
        )
    yield from _leased_redis_uri(
        lease_redis_client,
        testrun_resources.METRICS_POOL,
        redis_base_uri,
        testrun_resources.METRICS_RESERVED_INDICES,
        testrun_resources.lease_owner(testrun_uid, worker_id),
    )


@pytest.fixture(scope="session")
def build_app(
    ignore_deprecation_warning,
    worker_db_uri: str,
    worker_redis_uri: str,
    worker_metrics_redis_uri: str,
) -> Generator[Tuple[Flask, ConfigTest], None, None]:
    config = ConfigTest()
    config.GOOGLE_OAUTH_CLIENT_ID = TEST_GOOGLE_OAUTH_CLIENT_ID
    config.GOOGLE_OAUTH_CLIENT_SECRET = TEST_GOOGLE_OAUTH_CLIENT_SECRET
    config.GITHUB_OAUTH_CLIENT_ID = TEST_GITHUB_OAUTH_CLIENT_ID
    config.GITHUB_OAUTH_CLIENT_SECRET = TEST_GITHUB_OAUTH_CLIENT_SECRET
    config.SQLALCHEMY_DATABASE_URI = worker_db_uri
    config.SQLALCHEMY_BINDS = {"test": worker_db_uri}
    if _is_real_redis_uri(worker_metrics_redis_uri):
        config.METRICS_REDIS_URI = worker_metrics_redis_uri
    if _is_real_redis_uri(worker_redis_uri):
        config.SESSION_TYPE = "redis"
        config.SESSION_REDIS = Redis.from_url(worker_redis_uri)
        # Isolate the shared ENFORCEMENT Redis per xdist worker too — not just
        # the session store. `REDIS_URI` backs the fail-open per-user counters
        # (`username-change:{id}`, `reauth-fail:{id}` — account_service and
        # reauth_throttle). Every worker's first user is id=1, so leaving
        # REDIS_URI on the shared base DB let concurrent workers stomp each
        # other's `reauth-fail:1` counter (a lockout test's counter cleared or
        # inflated by another worker → spurious 200/429). Pointing it at the
        # worker DB (same namespace-isolated DB as SESSION_REDIS) removes the
        # cross-worker collision.
        config.REDIS_URI = worker_redis_uri

    app_for_test = create_app(config)  # type: ignore
    if app_for_test is None:
        return

    # Prevent logs from cluttering test output, while still being captured in caplog
    original_log_handlers = app_for_test.logger.handlers.copy()
    for handler in original_log_handlers:
        is_stream_or_file_handler = isinstance(
            handler, logging.StreamHandler
        ) or isinstance(handler, logging.FileHandler)
        if is_stream_or_file_handler and not isinstance(handler, logging.NullHandler):
            app_for_test.logger.removeHandler(handler)

    app_for_test.logger.propagate = True

    with app_for_test.app_context():
        db.init_app(app_for_test)
        db.create_all()

    yield app_for_test, config

    with app_for_test.app_context():
        db.drop_all()


@pytest.fixture
def db_transaction(build_app: Tuple[Flask, ConfigTest]) -> Generator[Flask, None, None]:
    """
    Wraps each test in an outer transaction + SAVEPOINT.

    session.commit() inside routes/services commits to the SAVEPOINT only.
    The after_transaction_end listener restarts the SAVEPOINT after each commit
    so subsequent commits within the same test also stay within the transaction.
    The outer transaction is rolled back after the test — no DDL needed.

    Note: The double-commit pattern in backend/tags/services/create_url_tag.py
    (_get_or_create_utub_tag commits the Utub_Tags row, then add_tag_to_url_if_valid
    commits the association) is safe here because both commits land in the SAVEPOINT
    and are rolled back together. Tests assert only on response JSON and row counts.
    """
    app, testing_config = build_app
    with app.app_context():
        connection = db.engine.connect()
        trans = connection.begin()

        session = scoped_session(sessionmaker(bind=connection))
        old_session = db.session
        db.session = session

        # Flask-SQLAlchemy registers a teardown_appcontext handler that calls
        # db.session.remove() on every app context pop, including nested ones
        # created by `with app.app_context():` in fixtures and tests. Replacing
        # remove() with a no-op prevents the session from being destroyed (and
        # all loaded objects detached) between inner context blocks within the
        # same test. The real removal happens explicitly below in teardown.
        original_remove = session.remove
        session.remove = lambda: None  # type: ignore[method-assign]

        session.begin_nested()

        @event.listens_for(session, "after_transaction_end")
        def restart_savepoint(sess: object, transaction: object) -> None:
            if transaction.nested and not transaction._parent.nested:
                # expire_on_commit=True only fires on outermost commits, not on
                # SAVEPOINT releases. We must manually expire all objects so the
                # session re-fetches fresh state from the DB on next access.
                # Additionally, objects deleted within the SAVEPOINT are not
                # automatically expunged from the identity map (unlike full
                # commits). Expunge them explicitly so lazy loads do not return
                # stale cached references to deleted rows.
                for instance in list(sess.identity_map.values()):
                    if sa_inspect(instance).was_deleted:
                        sess.expunge(instance)
                sess.expire_all()
                sess.begin_nested()

        yield app

        session.remove = original_remove
        session.remove()
        db.session = old_session
        trans.rollback()
        connection.close()

        # Reset all PostgreSQL sequences so each test starts with IDs from 1,
        # matching the behavior of the old clear_database() approach which
        # dropped and recreated all tables (which resets sequences).
        with db.engine.begin() as reset_conn:
            sequences = reset_conn.execute(
                text(
                    "SELECT sequence_name FROM information_schema.sequences"
                    " WHERE sequence_schema = 'public'"
                )
            ).fetchall()
            for (seq_name,) in sequences:
                reset_conn.execute(text(f'ALTER SEQUENCE "{seq_name}" RESTART WITH 1'))


@pytest.fixture
def app(db_transaction: Flask, caplog) -> Generator[Flask, None, None]:
    caplog.set_level("INFO", logger=CONFIG_ENVS.U4I_LOGGER)
    yield db_transaction
    if isinstance(db_transaction.session_interface, RedisSessionInterface):
        db_transaction.session_interface.client.flushdb()


@pytest.fixture(autouse=True)
def reset_webhooks_badge_cache() -> Generator[None, None, None]:
    """Clear the per-process nav badge cache before and after every test.

    Autouse and separate from the hub stub fixtures so tests that never use the
    stub are covered too, and a cached count cannot leak in either direction.
    """
    admin_badge_cache.invalidate()
    yield
    admin_badge_cache.invalidate()


@pytest.fixture
def notifs_hub_env(tmp_path: Path) -> Generator[HubEnv, None, None]:
    """A running hub stub plus a temp key dir (not yet wired to any app)."""
    hub_env = HubEnv(tmp_path)
    yield hub_env
    hub_env.stop()


@pytest.fixture
def notifs_hub(app: Flask, notifs_hub_env: HubEnv) -> Generator[HubEnv, None, None]:
    """``notifs_hub_env`` with ``app`` pointed at it (config restored after).

    Functional tests whose app comes from another fixture call
    ``notifs_hub_env.apply(<that app>)`` themselves.
    """
    previous = notifs_hub_env.apply(app)
    yield notifs_hub_env
    notifs_hub_env.restore(app, previous)


@pytest.fixture
def runner(
    build_app: Tuple[Flask, ConfigTest],
) -> Generator[Tuple[Flask, FlaskCliRunner], None, None]:
    app, testing_config = build_app
    yield app, app.test_cli_runner()
    clear_database(testing_config)
    if isinstance(app.session_interface, RedisSessionInterface):
        app.session_interface.client.flushdb()


@pytest.fixture
def provide_redis(app: Flask) -> Generator[Redis | None, None, None]:
    redis_uri = app.config.get(CONFIG_ENVS.REDIS_URI, None)
    if not redis_uri or redis_uri == "memory://":
        return

    redis_client: Any = redis.Redis.from_url(url=redis_uri)
    assert isinstance(redis_client, Redis)

    before_keys = redis_client.keys()
    yield redis_client
    after_keys: Union[Awaitable, Any] = redis_client.keys()
    assert isinstance(after_keys, list)

    keys_to_delete = []
    for new_key in after_keys:
        if new_key not in before_keys:
            keys_to_delete.append(new_key)

    for key_to_del in keys_to_delete:
        redis_client.delete(key_to_del)


@pytest.fixture
def provide_metrics_redis(
    build_app: Tuple[Flask, ConfigTest],
) -> Generator[Redis | None, None, None]:
    """Per-worker Redis client pointed at the metrics DB index used by `MetricsWriter`.

    Function-scoped so each test starts with a flushed metrics DB. Depends on the
    session-scoped `build_app` (allowed: narrow scope may request wider scope) so
    it shares a single Flask app with other fixtures and avoids nested SAVEPOINT
    conflicts seen in CLI flush tests that also use `runner`.
    """
    flask_app, _ = build_app
    metrics_uri = flask_app.config.get(CONFIG_ENVS.METRICS_REDIS_URI, None)
    if not metrics_uri or metrics_uri == "memory://":
        return

    redis_client: Any = redis.Redis.from_url(url=metrics_uri)
    assert isinstance(redis_client, Redis)

    redis_client.flushdb()
    yield redis_client
    redis_client.flushdb()
    redis_client.close()


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    app.test_client_class = AjaxFlaskClient
    return app.test_client()


@pytest.fixture
def load_register_page(
    client: FlaskClient,
) -> Generator[Tuple[FlaskClient, str], None, None]:
    """
    Given a Flask client, performs a GET of the register page using "/register"

    Args:
        client (FlaskClient): A Flask client

    Yields:
        (FlaskClient): A Flask client that has just performed a GET on "/register"
        (str): The CSRF token found on the "/register" page
    """
    with client:
        splash_response = client.get("/")
        csrf_token_string = get_csrf_token(splash_response.get_data(), meta_tag=True)
        yield client, csrf_token_string


@pytest.fixture
def load_login_page(
    client: FlaskClient,
) -> Generator[Tuple[FlaskClient, str], None, None]:
    """
    Given a Flask client, performs a GET of the login page using "/login"

    Args:
        client (FlaskClient): A Flask client

    Yields:
        (FlaskClient): A Flask client that has just performed a GET on "/login"
        (str): The CSRF token found on the "/login" page
    """
    with client:
        splash_response = client.get("/")
        csrf_token_string = get_csrf_token(splash_response.get_data(), meta_tag=True)
        yield client, csrf_token_string


@pytest.fixture
def register_first_user(
    app: Flask,
) -> Generator[Tuple[dict[str, str | None], Users], None, None]:
    """
    Registers a User model with.
    See 'models_for_test.py' for model information.
    The newly registered User's will have ID == 1

    Args:
        app (Flask): The Flask client for providing an app context

    Yields:
        (dict): The information used to generate the new User model
        (User): The newly generated User model
    """
    # Add a new user for testing
    with app.app_context():
        new_user = Users(
            username=valid_user_1[model_strs.USERNAME],
            email=valid_user_1[model_strs.EMAIL].lower(),
            plaintext_password=valid_user_1[model_strs.PASSWORD],
        )

        new_user.email_validated = True

        db.session.add(new_user)
        db.session.commit()

    yield valid_user_1, new_user


@pytest.fixture
def register_multiple_users(
    app: Flask,
) -> Generator[Tuple[dict[str, str | None]], None, None]:
    """
    Registers three User models with unique usernames, emails, passwords, and ID's.
    See 'models_for_test.py' for model information.
    The registered User's will have ID's 1, 2, and 3

    Args:
        app (Flask): The Flask client for providing an app context

    Yields:
        (tuple): Contains models of all valid registered users
    """
    # Add multiple users for testing
    all_users = (
        valid_user_1,
        valid_user_2,
        valid_user_3,
    )
    with app.app_context():
        for user in all_users:
            new_user = Users(
                username=user[model_strs.USERNAME],
                email=user[model_strs.EMAIL].lower(),
                plaintext_password=user[model_strs.PASSWORD],
            )

            new_user.email_validated = True

            db.session.add(new_user)
            db.session.commit()

        # yield app
    yield all_users


@pytest.fixture
def seed_hide_list(app: Flask) -> Callable[[bool | None], HideListSeed]:
    """Factory seeding the shared hide-list UTub (owner, co-owner, two plain members,
    a former member, one URL each) with ``hide_member_list`` stored as passed."""

    def _seed(hide_member_list: bool | None) -> HideListSeed:
        return seed_hide_list_utub(app, hide_member_list)

    return _seed


@pytest.fixture
def hide_list_client(app: Flask) -> Callable[[int], FlaskClient]:
    """Factory returning a flask_login test client logged in as the given user id."""

    def _client(user_id: int) -> FlaskClient:
        app.test_client_class = AjaxFlaskLoginClient
        with app.app_context():
            user: Users = Users.query.get(user_id)
        return app.test_client(user=user)

    return _client


@pytest.fixture
def login_first_user_with_register(
    app: Flask, register_first_user
) -> Generator[Tuple[FlaskClient, str, Users, Flask], None, None]:
    """
    After registering a User with ID == 1,logs them in and routes them to "/home"
    https://flask-login.readthedocs.io/en/latest/#automated-testing

    Args:
        app (Flask): The Flask client providing an app context
        register_first_user (pytest fixture): Registers the user with ID == 1

    Yields:
        (FlaskLoginClient): Flask client that logs in a user using flask_login
        (str): The CSRF token string
        (Users): The User model of currently logged in user
        (Flask): The Flask client for providing an app context
    """

    app.test_client_class = AjaxFlaskLoginClient
    with app.app_context():
        user_to_login: Users = Users.query.get(1)

    with app.test_client(user=user_to_login) as logged_in_client:
        logged_in_response = logged_in_client.get("/home")
        csrf_token_string = get_csrf_token(logged_in_response.get_data(), meta_tag=True)
        yield logged_in_client, csrf_token_string, user_to_login, app


@pytest.fixture
def login_admin_user_with_register(
    app: Flask, register_first_user
) -> Generator[Tuple[FlaskClient, str, Users, Flask], None, None]:
    """
    After registering the user with ID == 1, promotes them to User_Role.ADMIN
    and logs them in via flask_login. Used by the metrics-query and other
    admin-gated endpoint tests.

    Args:
        app (Flask): The Flask client providing an app context
        register_first_user (pytest fixture): Registers the user with ID == 1

    Yields:
        (FlaskLoginClient): Flask client that logs in the admin user
        (str): The CSRF token string
        (Users): The User model of the currently logged-in admin user
        (Flask): The Flask client for providing an app context
    """

    app.test_client_class = AjaxFlaskLoginClient
    with app.app_context():
        admin_user: Users = Users.query.get(1)
        admin_user.role = User_Role.ADMIN
        db.session.commit()

    with app.test_client(user=admin_user) as logged_in_client:
        logged_in_response = logged_in_client.get("/home")
        csrf_token_string = get_csrf_token(logged_in_response.get_data(), meta_tag=True)
        yield logged_in_client, csrf_token_string, admin_user, app


@pytest.fixture
def login_first_user_without_register(
    app: Flask,
) -> Generator[Tuple[FlaskClient, str, Users, Flask], None, None]:
    """
    Given a user with ID == 1, logs them in, routes them to "/home",
    https://flask-login.readthedocs.io/en/latest/#automated-testing

    Args:
        app (Flask): The Flask client providing an app context

    Yields:
        (FlaskLoginClient): Flask client that logs in a user using flask_login
        (str): The CSRF token string
        (Users): The User model of currently logged in user
        (Flask): The Flask client for providing an app context
    """

    app.test_client_class = AjaxFlaskLoginClient
    with app.app_context():
        user_to_login: Users = Users.query.get(1)

    with app.test_client(user=user_to_login) as logged_in_client:
        logged_in_response = logged_in_client.get("/home")
        csrf_token_string = get_csrf_token(logged_in_response.get_data(), meta_tag=True)
        yield logged_in_client, csrf_token_string, user_to_login, app


@pytest.fixture
def login_second_user_without_register(
    app: Flask,
) -> Generator[Tuple[FlaskClient, str, Users, Flask], None, None]:
    """
    Given a user with ID == 2, logs them in, routes them to "/home",
    https://flask-login.readthedocs.io/en/latest/#automated-testing

    Args:
        app (Flask): The Flask client providing an app context

    Yields:
        (FlaskLoginClient): Flask client that logs in a user using flask_login
        (str): The CSRF token string
        (Users): The User model of currently logged in user
        (Flask): The Flask client for providing an app context
    """
    app.test_client_class = AjaxFlaskLoginClient
    with app.app_context():
        user_to_login = Users.query.get(2)

    with app.test_client(user=user_to_login) as logged_in_client:
        logged_in_response = logged_in_client.get("/home")
        csrf_token_string = get_csrf_token(logged_in_response.get_data(), meta_tag=True)
        yield logged_in_client, csrf_token_string, user_to_login, app


@pytest.fixture
def login_third_user_without_register(
    app: Flask,
) -> Generator[Tuple[FlaskClient, str, Users, Flask], None, None]:
    """
    Given a user with ID == 3, logs them in and routes them to "/home",
    https://flask-login.readthedocs.io/en/latest/#automated-testing

    Args:
        app (Flask): The Flask client providing an app context

    Yields:
        (FlaskLoginClient): Flask client that logs in a user using flask_login
        (str): The CSRF token string
        (Users): The User model of currently logged in user
        (Flask): The Flask client for providing an app context
    """
    app.test_client_class = AjaxFlaskLoginClient
    with app.app_context():
        user_to_login = Users.query.get(3)

    with app.test_client(user=user_to_login) as logged_in_client:
        logged_in_response = logged_in_client.get("/home")
        csrf_token_string = get_csrf_token(logged_in_response.get_data(), meta_tag=True)
        yield logged_in_client, csrf_token_string, user_to_login, app


@pytest.fixture
def add_single_utub_as_user_without_logging_in(
    app: Flask, register_first_user: Tuple[Tuple[dict[str, str | None]], Users]
):
    """
    Sets up a single UTub in the database, created by the user with ID == 1
    No members are added to this UTub besides the creator

    Args:
        app (Flask): The Flask client providing an app context
        register_first_user (pytest fixture): Registers the user with ID == 1
    """
    _, first_user_object = register_first_user
    with app.app_context():
        new_utub = Utubs(
            name=valid_empty_utub_1[model_strs.NAME],
            utub_creator=1,
            utub_description=valid_empty_utub_1[model_strs.UTUB_DESCRIPTION],
        )
        creator_to_utub = Utub_Members(member_role=Member_Role.CREATOR)
        creator_to_utub.to_user = first_user_object
        new_utub.members.append(creator_to_utub)
        db.session.add(new_utub)
        db.session.commit()


@pytest.fixture
def add_all_utubs_as_user_without_logging_in(
    app: Flask, register_first_user: Tuple[Tuple[dict[str, str | None]], Users]
):
    """
    Sets up three UTubs in the database, created by the user with ID == 1
    No members are added to this UTub besides the creator

    Args:
        app (Flask): The Flask client providing an app context
        register_first_user (pytest fixture): Registers the user with ID == 1
    """
    with app.app_context():
        user: Users = Users.query.first()
        for utub_data in all_empty_utubs:
            new_utub = Utubs(
                name=utub_data[model_strs.NAME],
                utub_creator=user.id,
                utub_description=utub_data[model_strs.UTUB_DESCRIPTION],
            )

            creator_to_utub = Utub_Members(member_role=Member_Role.CREATOR)
            creator_to_utub.to_user = user
            new_utub.members.append(creator_to_utub)
            db.session.commit()


@pytest.fixture
def add_single_user_to_utub_without_logging_in(app: Flask, register_multiple_users):
    """
    Sets up a single UTub in the database, created by user with ID == 1, and adds
        the user with ID == 2 to the UTub as a member

    Args:
        app (Flask): The Flask client providing an app context
        register_multiple_users (pytest fixture): Registers the users with ID == 1, 2, 3
    """
    with app.app_context():
        creator = Users.query.get(1)
        new_utub = Utubs(
            name=valid_empty_utub_1[model_strs.NAME],
            utub_creator=creator.id,
            utub_description=valid_empty_utub_1[model_strs.UTUB_DESCRIPTION],
        )
        creator_to_utub = Utub_Members()
        creator_to_utub.to_user = creator
        creator_to_utub.member_role = Member_Role.CREATOR
        new_utub.members.append(creator_to_utub)

        # Grab and add second user
        user_to_utub = Users.query.get(2)
        new_user_for_utub = Utub_Members()
        new_user_for_utub.to_user = user_to_utub
        new_utub.members.append(new_user_for_utub)

        db.session.add(new_utub)
        db.session.commit()


@pytest.fixture
def add_co_creator_to_utub_without_logging_in(app: Flask, register_multiple_users):
    """
    Sets up a single UTub in the database, created by user with ID == 1, and adds
        the user with ID == 2 to the UTub as a CO_CREATOR (co-owner)

    Args:
        app (Flask): The Flask client providing an app context
        register_multiple_users (pytest fixture): Registers the users with ID == 1, 2, 3
    """
    with app.app_context():
        creator = Users.query.get(1)
        new_utub = Utubs(
            name=valid_empty_utub_1[model_strs.NAME],
            utub_creator=creator.id,
            utub_description=valid_empty_utub_1[model_strs.UTUB_DESCRIPTION],
        )
        creator_to_utub = Utub_Members()
        creator_to_utub.to_user = creator
        creator_to_utub.member_role = Member_Role.CREATOR
        new_utub.members.append(creator_to_utub)

        # Grab and add second user as a co-creator (co-owner)
        user_to_utub = Users.query.get(2)
        new_user_for_utub = Utub_Members()
        new_user_for_utub.to_user = user_to_utub
        new_user_for_utub.member_role = Member_Role.CO_CREATOR
        new_utub.members.append(new_user_for_utub)

        db.session.add(new_utub)
        db.session.commit()


@pytest.fixture
def add_multiple_users_to_utub_without_logging_in(app: Flask, register_multiple_users):
    """
    Sets up a single UTub in the database, created by user with ID == 1, and adds
        the other two members to the UTub

    Args:
        app (Flask): The Flask client providing an app context
        register_multiple_users (pytest fixture): Registers the users with ID == 1, 2, 3
    """
    with app.app_context():
        creator = Users.query.get(1)
        new_utub = Utubs(
            name=valid_empty_utub_1[model_strs.NAME],
            utub_creator=creator.id,
            utub_description=valid_empty_utub_1[model_strs.UTUB_DESCRIPTION],
        )
        creator_to_utub = Utub_Members()
        creator_to_utub.to_user = creator
        creator_to_utub.member_role = Member_Role.CREATOR
        new_utub.members.append(creator_to_utub)

        # Other users that aren't creators have ID's of 2 and 3 from fixture
        for user_id in (
            2,
            3,
        ):
            user_to_utub = Users.query.get(user_id)
            new_user_for_utub = Utub_Members()
            new_user_for_utub.to_user = user_to_utub
            new_utub.members.append(new_user_for_utub)

        db.session.add(new_utub)
        db.session.commit()


@pytest.fixture
def every_user_makes_a_unique_utub(app: Flask, register_multiple_users):
    """
    After registering multiple users with ID's 1, 2, 3, has each user make their own unique UTub
    Each UTub has IDs == 1, 2, 3, corresponding with the creator ID

    Args:
        app (Flask): The Flask client providing an app context
        register_multiple_users (pytest fixture): Registers the users with ID == 1, 2, 3
    """
    with app.app_context():
        # Get all other users who aren't logged in
        other_users = Users.query.order_by(Users.id).all()
        for utub_data, other_user in zip(all_empty_utubs, other_users):
            new_utub = Utubs(
                name=utub_data[model_strs.NAME],
                utub_creator=other_user.id,
                utub_description=utub_data[model_strs.UTUB_DESCRIPTION],
            )

            creator_to_utub = Utub_Members()
            creator_to_utub.member_role = Member_Role.CREATOR
            creator_to_utub.to_user = other_user
            new_utub.members.append(creator_to_utub)
            db.session.commit()


@pytest.fixture
def every_user_in_every_utub(app: Flask, every_user_makes_a_unique_utub):
    """
    After registering multiple users with ID's 1, 2, 3, and ensuring each User has their own UTub,
    then adds all other Users as members to each User's UTubs.
    Each of the three User's has ID == 1, 2, 3

    Args:
        app (Flask): The Flask client providing an app context
        every_user_makes_a_unique_utub (pytest fixture): Has each User make their own UTub
    """
    with app.app_context():
        # Ensure each UTub has only one member
        current_utubs: list[Utubs] = Utubs.query.order_by(Utubs.id).all()
        current_users = Users.query.order_by(Users.id).all()

        for utub in current_utubs:
            current_utub_members = [user.to_user for user in utub.members]

            for user in current_users:
                if user not in current_utub_members:
                    # Found a missing User who should be in a UTub
                    new_utub_user_association = Utub_Members()
                    new_utub_user_association.to_user = user
                    utub.members.append(new_utub_user_association)

        db.session.commit()


@pytest.fixture
def add_urls_to_database(app: Flask, every_user_makes_a_unique_utub):
    """
    After registering multiple users with ID's 1, 2, 3, and ensuring each User has their own UTub,
    now creates three unique URLs.
    Each of the three URL's has ID == 1, 2, 3.
    See 'models_for_test.py' for URL definition.
    Each User added one of each URL. The ID of the User corresponds with the ID of the URL.

    Args:
        app (Flask): The Flask client providing an app context
        every_user_makes_a_unique_utub (pytest fixture): Has each User make their own UTub
    """
    with app.app_context():
        for idx, url in enumerate(valid_url_strings):
            new_url = Urls(
                normalized_url=url,
                current_user_id=idx + 1,
            )
            db.session.add(new_url)
        db.session.commit()


@pytest.fixture
def add_tags_to_utubs(app: Flask, every_user_makes_a_unique_utub):
    with app.app_context():
        all_utubs: list[Utubs] = Utubs.query.order_by(Utubs.id).all()
        for utub in all_utubs:
            for idx, tag in enumerate(all_tags):
                new_tag = Utub_Tags(
                    utub_id=utub.id,
                    tag_string=tag[model_strs.TAG_STRING],
                    created_by=idx + 1,
                )
                db.session.add(new_tag)
        db.session.commit()


@pytest.fixture
def add_max_tags_to_utubs(app: Flask, every_user_makes_a_unique_utub):
    with app.app_context():
        all_utubs: list[Utubs] = Utubs.query.order_by(Utubs.id).all()
        for utub in all_utubs:
            for tag in maximum_tags:
                new_tag = Utub_Tags(
                    utub_id=utub.id,
                    tag_string=tag[model_strs.TAG_STRING],
                    created_by=utub.utub_creator,
                )
                db.session.add(new_tag)
        db.session.commit()


@pytest.fixture
def add_one_url_to_each_utub_no_tags(app: Flask, add_urls_to_database):
    """
    Add a single valid URL to each UTub already generated.
    The ID of the UTub, User, and related URL are all the same.

    Utub with ID of 1, created by User ID of 1, with URL ID of 1

    Args:
        app (Flask): The Flask client providing an app context
        add_urls_to_database (pytest fixture): Adds all the test URLs to the database
    """
    with app.app_context():
        all_urls: list[Urls] = Urls.query.order_by(Urls.id).all()
        all_utubs: list[Utubs] = Utubs.query.order_by(Utubs.id).all()
        all_users: list[Users] = Users.query.order_by(Users.id).all()

        for user, url, utub in zip(all_users, all_urls, all_utubs):
            new_utub_url_user_association = Utub_Urls()

            new_utub_url_user_association.standalone_url = url
            new_utub_url_user_association.url_id = url.id

            new_utub_url_user_association.utub = utub
            new_utub_url_user_association.utub_id = utub.id

            new_utub_url_user_association.user_id = user.id

            new_utub_url_user_association.url_title = f"This is {url.url_string}"

            db.session.add(new_utub_url_user_association)

        db.session.commit()


@pytest.fixture
def add_two_users_and_all_urls_to_each_utub_no_tags(
    app: Flask, add_one_url_to_each_utub_no_tags
):
    """
    After each user has made their own UTub, with one URL added by that user to each UTub,
    now add one other user as members to each UTub, and add all other URLs to the UTub

    Utub with ID of 1, created by User ID of 1, with URL ID of 1, now has member 2 and URL with ID of 2 included

    Args:
        app (Flask): The Flask client providing an app context
        add_one_url_to_each_utub_no_tags (pytest fixture): Has each User make their own UTub, and has
            that user add a URL to their UTub
    """
    with app.app_context():
        current_utubs: list[Utubs] = Utubs.query.order_by(Utubs.id).all()

        # Add a single missing users to this UTub
        for utub in current_utubs:
            current_utub_member = [user.to_user for user in utub.members].pop()
            current_utub_member_id = current_utub_member.id
            next_member_id = (current_utub_member_id + 1) % 4
            next_member_id = 1 if next_member_id == 0 else next_member_id
            new_user: Users = Users.query.get(next_member_id)
            new_utub_user_association = Utub_Members()
            new_utub_user_association.to_user = new_user
            utub.members.append(new_utub_user_association)
            db.session.add(new_utub_user_association)

            new_utub_url_user_association = Utub_Urls()
            new_url: Urls = Urls.query.get(next_member_id)

            new_utub_url_user_association.standalone_url = new_url
            new_utub_url_user_association.url_id = new_url.id

            new_utub_url_user_association.utub = utub
            new_utub_url_user_association.utub_id = utub.id

            new_utub_url_user_association.user_id = next_member_id

            new_utub_url_user_association.url_title = f"This is {new_url.url_string}"

            db.session.add(new_utub_url_user_association)

        db.session.commit()


@pytest.fixture
def add_two_users_and_all_urls_to_each_utub_with_one_tag(
    app: Flask, add_two_users_and_all_urls_to_each_utub_no_tags, add_tags_to_utubs
):
    """
    After each user has made their own UTub, with one URL added by that user to each UTub,
    with one other member and URL in each UTub, now add one tag to each URL in each UTub

    Utub with ID of 1, created by User ID of 1, with URL ID of 1, now has member 2 and URL with ID of 2 included
    And each tag is now associated with each URL in each UTUb

    Args:
        app (Flask): The Flask client providing an app context
        add_two_users_and_all_urls_to_each_utub_no_tags (pytest fixture): Has each User make their own UTub, and has
            that user add a URL to their UTub, and has one additional user added to each UTub, with that user adding
            the URL with a matching ID to their user id, to this UTub
        add_tags_to_all_utubs (pytest.fixture): Adds all tags to the database for easy adding to URLs
    """
    with app.app_context():
        one_tag: Utub_Tags = Utub_Tags.query.first()
        all_utubs: list[Utubs] = Utubs.query.order_by(Utubs.id).all()

        for utub in all_utubs:
            urls_in_utub: list[Utub_Urls] = [utub_url for utub_url in utub.utub_urls]

            for url_in_utub in urls_in_utub:
                url_id = url_in_utub.id

                new_tag_url_utub_association = Utub_Url_Tags()
                new_tag_url_utub_association.utub_containing_this_url_tag = utub
                new_tag_url_utub_association.tagged_url = url_in_utub
                new_tag_url_utub_association.utub_tag_item = one_tag
                new_tag_url_utub_association.utub_id = utub.id
                new_tag_url_utub_association.utub_url_id = url_id
                new_tag_url_utub_association.utub_tag_id = one_tag.id
                utub.utub_url_tags.append(new_tag_url_utub_association)

        db.session.commit()


@pytest.fixture
def add_two_users_and_all_urls_to_each_utub_with_tags(
    app: Flask, add_two_users_and_all_urls_to_each_utub_no_tags, add_tags_to_utubs
):
    """
    After each user has made their own UTub, with one URL added by that user to each UTub,
    with one other member and URL in each UTub, now add all tags to each URL in each UTub

    Utub with ID of 1, created by User ID of 1, with URL ID of 1, now has member 2 and URL with ID of 2 included
    And each tag is now associated with each URL in each UTUb

    Args:
        app (Flask): The Flask client providing an app context
        add_two_users_and_all_urls_to_each_utub_no_tags (pytest fixture): Has each User make their own UTub, and has
            that user add a URL to their UTub, and has one additional user added to each UTub, with that user adding
            the URL with a matching ID to their user id, to this UTub
        add_tags_to_all_utubs (pytest.fixture): Adds all tags to the database for easy adding to URLs
    """
    with app.app_context():
        all_tags: list[Utub_Tags] = Utub_Tags.query.order_by(Utub_Tags.id).all()
        all_utubs: list[Utubs] = Utubs.query.order_by(Utubs.id).all()

        for utub in all_utubs:
            urls_in_utub: list[Utub_Urls] = [utub_url for utub_url in utub.utub_urls]

            for url_in_utub in urls_in_utub:
                url_id = url_in_utub.id

                for tag in all_tags:
                    new_tag_url_utub_association = Utub_Url_Tags()
                    new_tag_url_utub_association.utub_containing_this_url_tag = utub
                    new_tag_url_utub_association.tagged_url = url_in_utub
                    new_tag_url_utub_association.utub_tag_item = tag
                    new_tag_url_utub_association.utub_id = utub.id
                    new_tag_url_utub_association.utub_url_id = url_id
                    new_tag_url_utub_association.utub_tag_id = tag.id
                    utub.utub_url_tags.append(new_tag_url_utub_association)

        db.session.commit()


@pytest.fixture
def add_one_url_and_all_users_to_each_utub_no_tags(
    app: Flask, add_one_url_to_each_utub_no_tags
):
    """
    After each user has made their own UTub, with one URL added by that user to each UTub,
    now add all other users as members to each UTub.

    Utub with ID of 1, created by User ID of 1, with URL ID of 1, now has members 2 and 3 included

    Args:
        app (Flask): The Flask client providing an app context
        add_one_url_to_each_utub_no_tags (pytest fixture): Has each User make their own UTub, and has
            that user add a URL to their UTub
    """
    with app.app_context():
        current_utubs: list[Utubs] = Utubs.query.order_by(Utubs.id).all()
        current_users: list[Users] = Users.query.order_by(Users.id).all()

        # Add all missing users to this UTub
        for utub in current_utubs:
            current_utub_members = [user.to_user for user in utub.members]

            for user in current_users:
                if user not in current_utub_members:
                    # Found a missing User who should be in a UTub
                    new_utub_user_association = Utub_Members()
                    new_utub_user_association.to_user = user
                    utub.members.append(new_utub_user_association)

        db.session.commit()


@pytest.fixture
def add_all_urls_and_users_to_each_utub_no_tags(
    app: Flask, add_one_url_and_all_users_to_each_utub_no_tags
):
    """
    Adds two other URLs to a UTub that contains all 3 test members, but does not have any tags associated with these URLs

    Utub with ID of 1, created by User ID of 1, with URL ID of 1, now has members 2 and 3 included, as well
    as URLs with ID of 2 and 3

    Args:
        app (Flask): The Flask client providing an app context
        add_one_url_and_all_users_to_each_utub_no_tags (pytest fixture): Adds all users to all UTubs, each UTub containing
            a single URL added by the creator
    """
    with app.app_context():
        all_utubs: list[Utubs] = Utubs.query.order_by(Utubs.id).all()
        all_urls: list[Urls] = Urls.query.order_by(Urls.id).all()

        for utub, url in zip(all_utubs, all_urls):
            for other_url in all_urls:
                if other_url != url:
                    new_url_in_utub = Utub_Urls()
                    new_url_in_utub.standalone_url = other_url
                    new_url_in_utub.user_id = other_url.id
                    new_url_in_utub.utub_id = utub.id
                    new_url_in_utub.url_title = f"This is {other_url.url_string}"
                    db.session.add(new_url_in_utub)
                    db.session.commit()


@pytest.fixture
def add_all_urls_and_users_to_each_utub_with_one_tag(
    app: Flask, add_tags_to_utubs, add_all_urls_and_users_to_each_utub_no_tags
):
    """
    Adds a tag to each of the three URLs in each of the three UTubs that contain 3 members

    Utub with ID of 1, created by User ID of 1, with URL ID of 1, now has members 2 and 3 included, as well
    as URLs with ID of 2 and 3. Tag associated with each URL has same ID as the associated URL

    Args:
        app (Flask): The Flask client providing an app context
        add_tags_to_all_utubs (pytest.fixture): Adds all tags to the database for querying
        add_all_urls_and_users_to_each_utub_no_tags (pytest fixture): Adds all remaining URLs to each UTUb
    """
    with app.app_context():
        all_utubs: list[Utubs] = Utubs.query.order_by(Utubs.id).all()

        for utub in all_utubs:
            for url in utub.utub_urls:
                url_id = url.id
                tag_with_url_id: Utub_Tags = Utub_Tags.query.filter(
                    Utub_Tags.utub_id == utub.id
                ).first()
                new_url_tag = Utub_Url_Tags()
                new_url_tag.utub_url_id = url_id
                new_url_tag.utub_id = utub.id
                new_url_tag.utub_tag_id = tag_with_url_id.id

                db.session.add(new_url_tag)

        db.session.commit()


@pytest.fixture
def add_all_urls_and_users_to_each_utub_with_all_tags(
    app: Flask, add_all_urls_and_users_to_each_utub_with_one_tag
):
    """
    Adds all other tags to each URL in each UTub

    Utub with ID of 1, created by User ID of 1, with URL ID of 1, now has members 2 and 3 included, as well
    as URLs with ID of 2 and 3. All tags, with IDs of 1, 2, 3, are now associated with each URL in each UTub

    Args:
        app (Flask): The Flask client providing an app context
        add_all_urls_and_users_to_each_utub_with_one_tag (pytest fixture): Adds a tag of the same ID as each URL to each URL
            in each UTub
    """
    with app.app_context():
        all_utubs: list[Utubs] = Utubs.query.order_by(Utubs.id).all()
        all_tags: list[Utub_Tags] = Utub_Tags.query.order_by(Utub_Tags.id).all()

        for utub in all_utubs:
            for single_url_in_utub in utub.utub_urls:
                for tag in all_tags:
                    if tag.utub_id == utub.id:
                        # Check if tag exists on URL already
                        if (
                            Utub_Url_Tags.query.filter(
                                Utub_Url_Tags.utub_id == utub.id,
                                Utub_Url_Tags.utub_url_id == single_url_in_utub.id,
                                Utub_Url_Tags.utub_tag_id == tag.id,
                            ).count()
                            == 1
                        ):
                            continue

                        new_url_tag = Utub_Url_Tags()
                        new_url_tag.utub_id = utub.id
                        new_url_tag.utub_url_id = single_url_in_utub.id
                        new_url_tag.utub_tag_id = tag.id

                        db.session.add(new_url_tag)

        db.session.commit()


@pytest.fixture
def app_with_server_name(app: Flask) -> Generator[Flask, None, None]:
    app.config["SERVER_NAME"] = "localhost:5000"
    yield app
