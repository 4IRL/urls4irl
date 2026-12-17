from os import environ, path
from time import time
from urllib.parse import quote, urlparse, urlunparse

from cachelib import FileSystemCache
from dotenv import load_dotenv
from redis import Redis

from backend.utils.constants import CONFIG_CONSTANTS
from backend.utils.db_uri_builder import build_db_uri
from backend.utils.strings.config_strs import CONFIG_ENVS as ENV

# Must store .env file in base folder of project
basedir = path.abspath(path.dirname(__file__))
load_dotenv(path.join(path.dirname(basedir), ".env"))

FALSE_LIKE_ENV_VALUES = frozenset({"false", "0", "no", "off"})


def env_flag_default_true(name: str) -> bool:
    """Read a boolean env flag that is on unless explicitly set to a false-like value.

    Unset, empty or unrecognized (garbage) values keep the flag on; only
    false/0/no/off (case-insensitive, surrounding whitespace ignored) disable it.
    """
    return environ.get(name, "true").strip().lower() not in FALSE_LIKE_ENV_VALUES


IS_DOCKER = environ.get(ENV.DOCKER, default="false").lower() == "true"
IS_PRODUCTION = environ.get(ENV.PRODUCTION, default="false").lower() == "true"
IS_DEV_SERVER = environ.get(ENV.DEV_SERVER, default="false").lower() == "true"
NOTIFICATION_URL = environ.get(ENV.NOTIFICATION_URL, default="")
CONTACT_US_URL = environ.get(ENV.CONTACT_US_URL, default="")

POSTGRES_USER = environ.get(ENV.POSTGRES_USER)
POSTGRES_PASSWORD = environ.get(ENV.POSTGRES_PASSWORD)
POSTGRES_DB = environ.get(ENV.POSTGRES_DB)
POSTGRES_TEST_DB = environ.get(ENV.POSTGRES_TEST_DB, default=None)
# Role the test suites connect as. Unset (CI) falls back to POSTGRES_USER, the
# superuser; locally compose sets it to the restricted test role. The test role
# always authenticates with POSTGRES_PASSWORD — only the role name is configurable.
POSTGRES_TEST_USER = environ.get(ENV.POSTGRES_TEST_USER) or POSTGRES_USER

ASSET_VERSION = environ.get(ENV.ASSET_VERSION, default=str(int(time())))
VITE_DEV_SERVER = environ.get(ENV.VITE_DEV_SERVER, default="false").lower() == "true"
VITE_URL = environ.get(ENV.VITE_URL, default="https://localhost:5173")
VITE_INTERNAL_HOST = environ.get(ENV.VITE_INTERNAL_HOST, default="")
ENABLE_SSL = environ.get(ENV.ENABLE_SSL, default="false").lower() == "true"

# When true, `EmailSender._send_or_fail` short-circuits to a mock 200 success
# WITHOUT calling the real Mailjet HTTP API. Defaults off so production always
# performs a genuine send; forced on in `ConfigTestUI` so the functional-test /
# CI app never depends on a non-deterministic external Mailjet call.
MOCK_EMAIL_SEND = environ.get(ENV.MOCK_EMAIL_SEND, default="false").lower() == "true"

# Anonymous metrics flags. Phase 1 of the anonymous-metrics initiative reserves
# the env names and surfaces them on Flask config; nothing writes metrics yet.
METRICS_ENABLED = environ.get(ENV.METRICS_ENABLED, default="false").lower() == "true"
# Must be a valid integer; a non-numeric value raises ValueError at import time (fail-fast behavior).
METRICS_FLUSH_INTERVAL_SECONDS = int(
    environ.get(ENV.METRICS_FLUSH_INTERVAL_SECONDS, default="60")
)
# Must be a valid integer; a non-numeric value raises ValueError at import time (fail-fast behavior).
METRICS_BUCKET_SECONDS = int(environ.get(ENV.METRICS_BUCKET_SECONDS, default="3600"))
# Must be a valid integer; a non-numeric value raises ValueError at import time (fail-fast behavior).
METRICS_BATCH_NONCE_TTL_SECONDS = int(
    environ.get(ENV.METRICS_BATCH_NONCE_TTL_SECONDS, default="120")
)

# OAuth provider credentials (Google + GitHub). All four keys are soft-optional:
# they default to None so unconfigured environments (local without OAuth apps, CI,
# any env that has not registered provider clients) still boot. No ValueError guard
# is added in Config.__init__ for these — a missing key simply leaves the provider
# unconfigured. OAuth is wired in later phases.
#
# Callback URLs are built in code via url_for(<callback endpoint>, _external=True) —
# the same convention the password-reset and email-validation flows already use —
# which resolves the public scheme + host through the ProxyFix middleware configured
# in create_app(). Each resulting URL must be registered in the provider's console.
GOOGLE_OAUTH_CLIENT_ID = environ.get(ENV.GOOGLE_OAUTH_CLIENT_ID, default=None)
GOOGLE_OAUTH_CLIENT_SECRET = environ.get(ENV.GOOGLE_OAUTH_CLIENT_SECRET, default=None)
GITHUB_OAUTH_CLIENT_ID = environ.get(ENV.GITHUB_OAUTH_CLIENT_ID, default=None)
GITHUB_OAUTH_CLIENT_SECRET = environ.get(ENV.GITHUB_OAUTH_CLIENT_SECRET, default=None)

# Mobile /api/v1 bearer-token lifetimes (design: 15-minute access JWTs, 30-day
# DB-backed refresh tokens). Must be valid integers; a non-numeric value raises
# ValueError at import time (fail-fast behavior).
API_ACCESS_TOKEN_LIFETIME_SECONDS = int(
    environ.get(ENV.API_ACCESS_TOKEN_LIFETIME_SECONDS, default="900")
)
API_REFRESH_TOKEN_LIFETIME_SECONDS = int(
    environ.get(ENV.API_REFRESH_TOKEN_LIFETIME_SECONDS, default="2592000")
)

DEV_DB_URI = build_db_uri(
    username=POSTGRES_USER,
    password=POSTGRES_PASSWORD,
    database=POSTGRES_DB,
    database_host="db" if IS_DOCKER else "localhost",
)

PROD_DB_URI = (
    build_db_uri(
        username=POSTGRES_USER,
        password=POSTGRES_PASSWORD,
        database=POSTGRES_DB,
        database_host="db",
    )
    if IS_PRODUCTION
    else DEV_DB_URI
)


TEST_DB_HOST = "db" if IS_DOCKER else "localhost"

TEST_DB_URI = build_db_uri(
    username=POSTGRES_TEST_USER,
    password=POSTGRES_PASSWORD,
    database=POSTGRES_TEST_DB,
    database_host=TEST_DB_HOST,
)


TEST_REDIS_URI = environ.get(ENV.TEST_REDIS_URI, default="memory://")
TEST_METRICS_REDIS_URI = environ.get(ENV.TEST_METRICS_REDIS_URI, default="memory://")
TEST_PLAYWRIGHT_URI = environ.get(ENV.PLAYWRIGHT_WS_URL, default=None)

# Dummy OAuth credentials shared by ConfigTestUI (below) and
# tests/conftest.py, so `should_register_google_oauth` /
# `should_register_github_oauth` register the fake in-process provider
# (backend/testing/fake_oauth_provider.py) for tests.
# Never valid against the real Google/GitHub endpoints.
TEST_GOOGLE_OAUTH_CLIENT_ID = "test-google-client-id"
TEST_GOOGLE_OAUTH_CLIENT_SECRET = "test-google-client-secret"
TEST_GITHUB_OAUTH_CLIENT_ID = "test-github-client-id"
TEST_GITHUB_OAUTH_CLIENT_SECRET = "test-github-client-secret"

LOG_DIR = environ.get(ENV.LOG_DIR, default="logs")

if IS_PRODUCTION:
    redis_password = environ.get("REDIS_PASSWORD", "")
    encoded_password = quote(redis_password)
    REDIS_URI = "redis://:" + encoded_password + "@redis:6379/0"
    # Metrics counter/batch keys live on a dedicated `redis-metrics` container,
    # distinct from the shared Redis used for sessions and rate-limiting. Built
    # from the same REDIS_PASSWORD secret as REDIS_URI.
    METRICS_REDIS_URI = "redis://:" + encoded_password + "@redis-metrics:6379/0"
else:
    REDIS_URI = environ.get(ENV.REDIS_URI, default="memory://")
    METRICS_REDIS_URI = environ.get(ENV.METRICS_REDIS_URI, default=None)


class Config:
    """Set Flask config variables."""

    PRODUCTION = environ.get("PRODUCTION", default="false").lower() == "true"
    USE_LOCAL_JS_BUNDLES = (
        environ.get("USE_LOCAL_BUNDLES", default="false").lower() == "true"
    )
    FLASK_RUN_PORT = environ.get("FLASK_RUN_PORT", default="5000")
    FLASK_RUN_HOST = environ.get("FLASK_RUN_HOST", default=None)
    FLASK_DEBUG = environ.get("FLASK_DEBUG")
    SECRET_KEY = environ.get(ENV.SECRET_KEY)
    # Optional shared secret for GET /health/deep; unset means the endpoint
    # rejects every request (fail closed). Never raises at startup.
    HEALTH_CHECK_TOKEN = environ.get(ENV.HEALTH_CHECK_TOKEN, default=None)
    SESSION_PERMANENT = True
    PERMANENT_SESSION_LIFETIME = CONFIG_CONSTANTS.SESSION_LIFETIME
    if REDIS_URI == "memory://" or REDIS_URI is None:
        SESSION_TYPE = "cachelib"
        SESSION_CACHELIB = FileSystemCache(
            threshold=10, cache_dir=f"{path.dirname(__file__)}/sessions"
        )
    else:
        SESSION_TYPE = "redis"
        SESSION_REDIS = Redis.from_url(REDIS_URI)
    SESSION_SERIALIZATION_FORMAT = "json"
    SESSION_COOKIE_SAMESITE = "lax"
    # Browsers scope cookies by host, not port, so local spokes sharing 127.0.0.1 need distinct names.
    # An empty value falls back too: a nameless cookie would silently break sessions.
    SESSION_COOKIE_NAME = environ.get(ENV.U4I_SESSION_COOKIE_NAME) or "session"
    # Secure flag required on any HTTPS-served origin (prod behind TLS-terminating proxy,
    # staging/dev-server, or local HTTPS via ENABLE_SSL). Disabled only for plaintext-HTTP
    # local dev, where browsers otherwise silently drop the session cookie.
    SESSION_COOKIE_SECURE = IS_PRODUCTION or IS_DEV_SERVER or ENABLE_SSL
    WTF_CSRF_TIME_LIMIT = CONFIG_CONSTANTS.SESSION_LIFETIME  # Same as session lifetime to avoid CSRF token expiring in middle of user's session
    BASE_EMAIL = environ.get(ENV.BASE_EMAIL)
    MAILJET_API_KEY = environ.get(ENV.MAILJET_API_KEY)
    MAILJET_SECRET_KEY = environ.get(ENV.MAILJET_SECRET_KEY)
    TESTING = False
    # Registers the offline-fallback service worker. On in real environments
    # unless SERVICE_WORKER_ENABLED is explicitly set to a false-like value (kill
    # switch, no deploy needed); off in every test config (overridden below).
    SERVICE_WORKER_ENABLED = env_flag_default_true(ENV.SERVICE_WORKER_ENABLED)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # No SQLALCHEMY_ENGINE_OPTIONS pool settings here: scripts/capacity.py
    # CONN_PER_WORKER assumes SQLAlchemy's default pool; update it if added.
    SQLALCHEMY_DATABASE_URI = DEV_DB_URI
    SQLALCHEMY_BINDS = {
        "dev": DEV_DB_URI if DEV_DB_URI else "sqlite://",
        "test": TEST_DB_URI if TEST_DB_URI else "sqlite://",
    }
    REDIS_URI = REDIS_URI
    DOCKER = IS_DOCKER
    ASSET_VERSION = ASSET_VERSION
    DEV_SERVER = IS_DEV_SERVER
    NOTIFICATION_URL = NOTIFICATION_URL
    LOG_DIR = LOG_DIR
    CONTACT_US_URL = CONTACT_US_URL
    # DEPRECATED: Use VITE_DEV_SERVER instead. Will be removed in future release.
    LOCAL = not IS_DEV_SERVER and not PRODUCTION
    VITE_DEV_SERVER = VITE_DEV_SERVER
    VITE_URL = VITE_URL
    VITE_INTERNAL_HOST = VITE_INTERNAL_HOST
    ENABLE_SSL = ENABLE_SSL
    MOCK_EMAIL_SEND = MOCK_EMAIL_SEND
    METRICS_ENABLED = METRICS_ENABLED
    METRICS_FLUSH_INTERVAL_SECONDS = METRICS_FLUSH_INTERVAL_SECONDS
    METRICS_BUCKET_SECONDS = METRICS_BUCKET_SECONDS
    METRICS_REDIS_URI = METRICS_REDIS_URI
    METRICS_BATCH_NONCE_TTL_SECONDS = METRICS_BATCH_NONCE_TTL_SECONDS
    GOOGLE_OAUTH_CLIENT_ID = GOOGLE_OAUTH_CLIENT_ID
    GOOGLE_OAUTH_CLIENT_SECRET = GOOGLE_OAUTH_CLIENT_SECRET
    GITHUB_OAUTH_CLIENT_ID = GITHUB_OAUTH_CLIENT_ID
    GITHUB_OAUTH_CLIENT_SECRET = GITHUB_OAUTH_CLIENT_SECRET
    API_ACCESS_TOKEN_LIFETIME_SECONDS = API_ACCESS_TOKEN_LIFETIME_SECONDS
    API_REFRESH_TOKEN_LIFETIME_SECONDS = API_REFRESH_TOKEN_LIFETIME_SECONDS
    # Set only by `tests/functional/conftest.py::worker_config`, before any
    # fixture calls `create_app()` — Authlib's `OAuth` registry caches a
    # "google" client the first time it's registered, and `build_app`,
    # `provide_app`, and `parallelize_app` each independently call
    # `create_app(worker_config)`, so this must be set on the shared config
    # object before any of those fixtures run to avoid a race on which one
    # "wins" the registration. Authlib's token-exchange call
    # (`fetch_access_token` -> `client.fetch_token`) makes a raw `requests`
    # call that never resolves a relative URL against `api_base_url` (unlike
    # the generic resource-fetch path `userinfo()` does) — so the fake OAuth
    # provider's endpoints must be made absolute against this base for the
    # in-process browser<->server round trip to succeed.
    OAUTH_SELF_BASE_URL: str | None = None
    # 4irl-notifs hub (admin webhooks screen). Unset means the screen reports the
    # hub as unavailable. A non-https base URL is refused unless the test-only
    # NOTIFS_ALLOW_HTTP_BASE_URL flag is set (fail closed).
    NOTIFS_BASE_URL: str | None = environ.get("NOTIFS_BASE_URL") or None
    NOTIFS_KEY_DIR: str | None = environ.get("NOTIFS_KEY_DIR") or None
    NOTIFS_ALLOW_HTTP_BASE_URL: bool = False
    # Test-only timeout seam: when not None, replaces every hub call's timeout.
    NOTIFS_CLIENT_TIMEOUT_OVERRIDE_SECONDS: float | None = None

    def __init__(self) -> None:
        if not self.SECRET_KEY:
            raise ValueError("SECRET_KEY not found in environment variables")

        if not any(
            (
                environ.get(ENV.POSTGRES_USER, default=None),
                environ.get(ENV.POSTGRES_DB, default=None),
                environ.get(ENV.POSTGRES_PASSWORD, default=None),
            )
        ):
            raise ValueError(
                "One of POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSSWORD not properly set as environment variables"
            )

        if environ.get(ENV.MAILJET_API_KEY, default=None) is None:
            raise ValueError("MAILJET_API_KEY environment variable is missing.")

        if environ.get(ENV.MAILJET_SECRET_KEY, default=None) is None:
            raise ValueError("MAILJET_SECRET_KEY environment variable is missing.")


class ConfigProd(Config):
    SQLALCHEMY_BINDS = {
        "prod": PROD_DB_URI,
    }
    SQLALCHEMY_DATABASE_URI = PROD_DB_URI
    SESSION_TYPE = "redis"
    SESSION_REDIS = (
        Redis.from_url(
            REDIS_URI if (REDIS_URI is not None and REDIS_URI != "memory://") else ""
        )
        if (REDIS_URI is not None and REDIS_URI != "memory://")
        else ""
    )


class ConfigTest(Config):
    TESTING = True
    SERVICE_WORKER_ENABLED = False
    SQLALCHEMY_BINDS = {"test": TEST_DB_URI}
    SQLALCHEMY_DATABASE_URI = TEST_DB_URI
    UI_TESTING = False
    # Defense in depth: ensure the metrics CLI/sync helpers are no-ops in tests
    # unless a test explicitly opts in (overrides the flag and calls sync).
    METRICS_ENABLED = False
    # Tests point the hub client at an in-process http stub.
    NOTIFS_ALLOW_HTTP_BASE_URL = True

    SESSION_TYPE = (
        "redis"
        if (TEST_REDIS_URI is not None and TEST_REDIS_URI != "memory://")
        else "cachelib"
    )

    SESSION_REDIS = (
        Redis.from_url(TEST_REDIS_URI)
        if (TEST_REDIS_URI is not None and TEST_REDIS_URI != "memory://")
        else ""
    )
    if isinstance(TEST_PLAYWRIGHT_URI, str):
        TEST_PLAYWRIGHT_URI = TEST_PLAYWRIGHT_URI

    def __init__(self) -> None:
        super().__init__()
        if environ.get(ENV.POSTGRES_TEST_DB, default=None) is None:
            raise ValueError("Missing POSTGRES_TEST_DB database name for test")


class ConfigTestUI(ConfigTest):
    UI_TESTING = True
    SERVICE_WORKER_ENABLED = False
    SESSION_COOKIE_SECURE = False
    # The functional-test app is a live Flask server (started by
    # `tests/functional/ui_test_setup.run_app`) whose email routes execute the
    # real `EmailSender` send path — unlike integration tests, which mock the
    # `send_*` methods. Force the send to short-circuit to a deterministic mock
    # 200 so change-email / reset-password / validate-email UI flows never depend
    # on a live Mailjet call (non-deterministic in CI: missing/invalid creds,
    # egress limits, or rate-limiting under xdist load).
    MOCK_EMAIL_SEND = True
    # See TEST_*_OAUTH_CLIENT_ID/TEST_*_OAUTH_CLIENT_SECRET above.
    GOOGLE_OAUTH_CLIENT_ID = TEST_GOOGLE_OAUTH_CLIENT_ID
    GOOGLE_OAUTH_CLIENT_SECRET = TEST_GOOGLE_OAUTH_CLIENT_SECRET
    GITHUB_OAUTH_CLIENT_ID = TEST_GITHUB_OAUTH_CLIENT_ID
    GITHUB_OAUTH_CLIENT_SECRET = TEST_GITHUB_OAUTH_CLIENT_SECRET

    def __init__(self) -> None:
        super().__init__()
        # Override VITE_URL for Docker-based UI tests: hub Chromium reaches this
        # spoke's Vite via its `vite-<slug>` alias on the container port (5173);
        # the host port in VITE_URL is never valid in-network.
        if IS_DOCKER and VITE_INTERNAL_HOST:
            parsed = urlparse(VITE_URL)
            self.VITE_URL = urlunparse(
                parsed._replace(netloc=f"{VITE_INTERNAL_HOST}:5173")
            )
