import json
import os
import secrets
from typing import Mapping, NotRequired, TypedDict
from urllib.parse import urljoin

from authlib.integrations.flask_client import OAuth
from flask import (
    Flask,
    Request,
    Response,
    abort,
    current_app,
    g,
    request,
    session,
    url_for,
)
from flask.sessions import NullSession, SessionMixin
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager, user_logged_in
from flask_migrate import Migrate
from flask_session import Session
from flask_wtf.csrf import CSRFError, CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

# isort: off
# This project-import block is ordered to avoid a circular import, not alphabetically.
from backend import app_logger
from backend.db import db

# Must follow `backend.db`: error_handler imports backend.utils.constants, which
# imports the models, and they need `backend.db` bound to the SQLAlchemy instance.
from backend.api_common.error_handler import (
    handle_403_response_from_csrf,
    handle_404_response,
    handle_429_response_default_ratelimit,
)
from backend.config import Config, ConfigProd
from backend.extensions.email_sender.email_sender import EmailSender
from backend.extensions.metrics.middleware import init_metrics_middleware
from backend.extensions.metrics.writer import (
    MetricsWriter,
    validate_latency_cap_overrides,
)
from backend.extensions.notifications.notifications import NotificationSender
from backend.extensions.request_timing import init_app as init_request_timing
from backend.extensions.url_validation.url_validator import UrlValidator
from backend.cli.endpoints import register_endpoints_cli
from backend.cli.metrics import register_metrics_cli
from backend.cli.mock_options import register_mocks_db_cli
from backend.cli.openapi import register_openapi_cli
from backend.cli.short_urls import register_short_urls_cli
from backend.cli.utils import register_utils_cli
from backend.models.users import User_Role, Users
from backend.utils.all_routes import SYSTEM_ROUTES
from backend.utils.oauth_config import (
    should_register_github_oauth,
    should_register_google_oauth,
)
from backend.utils.session_utils import restamp_current_session
from backend.utils.strings.config_strs import CONFIG_ENVS
# isort: on


class ViteManifestEntry(TypedDict):
    file: str
    css: NotRequired[list[str]]
    imports: NotRequired[list[str]]


def _read_manifest(manifest_path: str) -> dict[str, ViteManifestEntry]:
    """Return parsed Vite manifest JSON, or {} on failure."""
    try:
        with open(manifest_path, "r") as manifest_file:
            return json.load(manifest_file)
    except FileNotFoundError, json.JSONDecodeError:
        return {}


def collect_css_from_manifest(
    manifest: dict[str, ViteManifestEntry], entrypoint: str
) -> list[str]:
    """Walk manifest from entrypoint, collecting all CSS paths (incl. shared chunks)."""
    css_files: list[str] = []
    visited: set[str] = set()

    def collect(key: str) -> None:
        if key in visited or key not in manifest:
            return
        visited.add(key)
        for imported in manifest[key].get("imports", []):
            collect(imported)
        css_files.extend(manifest[key].get("css", []))

    collect(entrypoint)
    return css_files


sess = Session()

migrate = Migrate(db=db, render_as_batch=True)

csrf = CSRFProtect()

login_manager = LoginManager()

email_sender = EmailSender()

url_validator = UrlValidator()

notification_sender = NotificationSender()

metrics_writer = MetricsWriter()

oauth = OAuth()

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["20/second", "100/minute"],
    application_limits=["20000/hour", "5000/15minutes"],
)

# The test-only blueprint `backend/testing/fake_oauth_provider.py` registers
# at these exact paths, gated behind UI_TESTING, so Selenium can round-trip a
# real OAuth exchange without reaching Google. Kept as named constants rather
# than inline literals since they are a contract this module shares with that
# blueprint.
FAKE_GOOGLE_OAUTH_AUTHORIZE_URL = "/fake-oauth/authorize"
FAKE_GOOGLE_OAUTH_ACCESS_TOKEN_URL = "/fake-oauth/token"
FAKE_GOOGLE_OAUTH_USERINFO_URL = "/fake-oauth/userinfo"

# GitHub equivalents of the fake-provider contract above. The GitHub client is
# registered with `api_base_url` pointing at the *prefix* below so the
# service's relative `get("user")` / `get("user/emails")` calls resolve to the
# fake `/fake-oauth/github/user[...]` endpoints in UI testing, exactly as they
# resolve against `https://api.github.com/` in production.
FAKE_GITHUB_OAUTH_AUTHORIZE_URL = "/fake-oauth/github/authorize"
FAKE_GITHUB_OAUTH_ACCESS_TOKEN_URL = "/fake-oauth/github/token"
FAKE_GITHUB_OAUTH_API_BASE_PATH = "/fake-oauth/github/"
FAKE_GITHUB_OAUTH_USER_URL = "/fake-oauth/github/user"
FAKE_GITHUB_OAUTH_USER_EMAILS_URL = "/fake-oauth/github/user/emails"

GITHUB_OAUTH_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_OAUTH_ACCESS_TOKEN_URL = "https://github.com/login/oauth/access_token"
# Trailing slash is load-bearing: Authlib resolves the service's relative
# resource paths ("user", "user/emails") against this via urljoin.
GITHUB_OAUTH_API_BASE_URL = "https://api.github.com/"
GITHUB_OAUTH_SCOPE = "read:user user:email"


def create_app(
    config_class: type[Config] = Config, show_test_logs: bool = False
) -> Flask | None:
    testing = config_class.TESTING
    production = config_class.PRODUCTION
    if testing and production:
        print("ERROR: Cannot be both production and testing environment")
        return

    app = Flask(__name__)
    app.config.from_object(ConfigProd if production else config_class)
    app.config[CONFIG_ENVS.TESTING_OR_PROD] = testing or production

    # Handle None objects to prevent Flask-SQLAlchemy 3 from crashing
    if app.config.get("SQLALCHEMY_ENGINE_OPTIONS") is None:
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {}

    # Must stay FIRST: stamps the monotonic request clock before any other
    # before_request hook (notably the rate limiter, which can abort with a 429)
    # can short-circuit the request. app_logger and the metrics hook both read it.
    init_request_timing(app)

    app_logger.init_app(app, show_test_logs)

    sess.init_app(app)
    make_health_paths_session_free(app)
    db.init_app(app)

    csrf.init_app(app)
    metrics_writer.init_app(app)
    login_manager.init_app(app)
    oauth.init_app(app)

    if should_register_google_oauth(
        app.config.get("GOOGLE_OAUTH_CLIENT_ID"),
        app.config.get("GOOGLE_OAUTH_CLIENT_SECRET"),
    ):
        if app.config.get("UI_TESTING", False):
            # Selenium test server only, against the test-only fake OAuth provider
            # blueprint. Explicit endpoints bypass OIDC discovery, and the reduced
            # scope (no `openid`) makes Authlib take the plain-OAuth2 path instead
            # of id_token/JWT parsing, sidestepping JWT signing/JWKS verification
            # entirely.
            #
            # `access_token_url` must be made absolute: Authlib's token-exchange
            # call (`fetch_access_token` -> `client.fetch_token`) hands the URL
            # straight to `requests`, which never resolves a relative path -
            # unlike the generic resource-fetch path (`userinfo()`) that
            # respects `api_base_url` via `urljoin`. `OAUTH_SELF_BASE_URL` is
            # only set by `tests/functional/conftest.py::worker_config`, once
            # the Selenium worker's serving port is known.
            self_base_url = app.config.get("OAUTH_SELF_BASE_URL")
            access_token_url = (
                urljoin(self_base_url, FAKE_GOOGLE_OAUTH_ACCESS_TOKEN_URL)
                if self_base_url
                else FAKE_GOOGLE_OAUTH_ACCESS_TOKEN_URL
            )
            oauth.register(
                name="google",
                authorize_url=FAKE_GOOGLE_OAUTH_AUTHORIZE_URL,
                access_token_url=access_token_url,
                userinfo_endpoint=FAKE_GOOGLE_OAUTH_USERINFO_URL,
                api_base_url=self_base_url,
                client_id=app.config["GOOGLE_OAUTH_CLIENT_ID"],
                client_secret=app.config["GOOGLE_OAUTH_CLIENT_SECRET"],
                client_kwargs={"scope": "email profile"},
            )
        else:
            oauth.register(
                name="google",
                server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
                client_id=app.config["GOOGLE_OAUTH_CLIENT_ID"],
                client_secret=app.config["GOOGLE_OAUTH_CLIENT_SECRET"],
                client_kwargs={"scope": "openid email profile"},
            )

    if should_register_github_oauth(
        app.config.get("GITHUB_OAUTH_CLIENT_ID"),
        app.config.get("GITHUB_OAUTH_CLIENT_SECRET"),
    ):
        if app.config.get("UI_TESTING", False):
            # Selenium test server only, mirroring the fake-Google branch above:
            # explicit endpoints against the in-process fake provider, with the
            # token URL absolutized (Authlib's token exchange hands the URL raw
            # to `requests`) and `api_base_url` pointed at the fake GitHub
            # prefix so the service's relative `get("user")`/`get("user/emails")`
            # calls resolve to the fake endpoints. GitHub has no OIDC layer, so
            # unlike Google there is no scope-reduction trick needed — the
            # plain-OAuth2 path is the production path too.
            self_base_url = app.config.get("OAUTH_SELF_BASE_URL")
            github_access_token_url = (
                urljoin(self_base_url, FAKE_GITHUB_OAUTH_ACCESS_TOKEN_URL)
                if self_base_url
                else FAKE_GITHUB_OAUTH_ACCESS_TOKEN_URL
            )
            github_api_base_url = (
                urljoin(self_base_url, FAKE_GITHUB_OAUTH_API_BASE_PATH)
                if self_base_url
                else FAKE_GITHUB_OAUTH_API_BASE_PATH
            )
            oauth.register(
                name="github",
                authorize_url=FAKE_GITHUB_OAUTH_AUTHORIZE_URL,
                access_token_url=github_access_token_url,
                api_base_url=github_api_base_url,
                client_id=app.config["GITHUB_OAUTH_CLIENT_ID"],
                client_secret=app.config["GITHUB_OAUTH_CLIENT_SECRET"],
                client_kwargs={"scope": GITHUB_OAUTH_SCOPE},
            )
        else:
            # GitHub is plain OAuth2 (no OIDC discovery document, no id_token):
            # explicit authorize/token URLs, resources fetched relative to
            # `api_base_url` (`GET user`, `GET user/emails`) by the service.
            oauth.register(
                name="github",
                authorize_url=GITHUB_OAUTH_AUTHORIZE_URL,
                access_token_url=GITHUB_OAUTH_ACCESS_TOKEN_URL,
                api_base_url=GITHUB_OAUTH_API_BASE_URL,
                client_id=app.config["GITHUB_OAUTH_CLIENT_ID"],
                client_secret=app.config["GITHUB_OAUTH_CLIENT_SECRET"],
                client_kwargs={"scope": GITHUB_OAUTH_SCOPE},
            )

    # Configure limiter with app-specific settings
    storage_options: Mapping = {"socket_connect_timeout": 30}
    limiter._storage_uri = app.config[CONFIG_ENVS.REDIS_URI]
    limiter._storage_options = storage_options
    limiter.enabled = not testing
    limiter.init_app(app)

    if production or app.config.get(CONFIG_ENVS.DEV_SERVER, False):
        apply_proxy_fix(app)

    if testing:
        test_url_val = UrlValidator()
        test_notif_send = NotificationSender()
        test_email_sender = EmailSender()
        test_url_val.init_app(app)
        test_notif_send.init_app(app)
        test_email_sender.init_app(app)
        app_test_setup(app)
    else:
        url_validator.init_app(app)
        notification_sender.init_app(app)
        email_sender.init_app(app)

    if production:
        email_sender.in_production()

    # Standing exception to the global-import rule (CLAUDE.md): all blueprint
    # imports are kept inside `create_app()` to avoid module-scope circular
    # imports — every blueprint module ultimately imports from `backend.*`,
    # which transitively imports this module. Mirrors the existing pattern.
    from backend.admin import (  # noqa: F401 — registers admin ops + metric flow routes
        action_routes,
        metric_flow_routes,
        webhook_routes,
    )
    from backend.admin.routes import admin as admin_blueprint
    from backend.api_v1.routes import api_v1
    from backend.contact.routes import contact
    from backend.invite_links.routes import invite_links
    from backend.members.routes import members
    from backend.metrics.routes import metrics
    from backend.search.routes import search
    from backend.share_target.routes import share_target
    from backend.short_links.routes import short_links
    from backend.splash.routes import splash
    from backend.system.routes import system
    from backend.tags.url_tag_routes import utub_url_tags
    from backend.tags.utub_tag_routes import utub_tags
    from backend.urls.routes import urls
    from backend.users.routes import users
    from backend.utubs.routes import utubs

    @app.context_processor
    def asset_processor():
        return {CONFIG_ENVS.ASSET_VERSION: app.config[CONFIG_ENVS.ASSET_VERSION]}

    app.jinja_env.globals["User_Role"] = User_Role

    app.register_blueprint(admin_blueprint)
    # Bearer-token mobile surface: native clients carry no CSRF token, so the
    # whole blueprint is exempt (established non-browser pattern — see the
    # metrics ingest route and the Google OAuth callback).
    app.register_blueprint(api_v1)
    csrf.exempt(api_v1)
    app.register_blueprint(contact)
    app.register_blueprint(invite_links)
    app.register_blueprint(members)
    app.register_blueprint(metrics)
    app.register_blueprint(search)
    app.register_blueprint(share_target)
    app.register_blueprint(short_links)
    app.register_blueprint(splash)
    app.register_blueprint(system)
    app.register_blueprint(urls)
    app.register_blueprint(users)
    app.register_blueprint(utubs)
    app.register_blueprint(utub_url_tags)
    app.register_blueprint(utub_tags)

    if not (testing or production):
        from backend.debug.routes import debug as debug_routes

        app.register_blueprint(debug_routes)

    if app.config.get("UI_TESTING", False):
        from backend.testing.fake_oauth_provider import fake_oauth

        app.register_blueprint(fake_oauth)

    # All blueprints are registered above, so the url_map is fully populated;
    # validate cap-override keys here (not in init_app, where url_map is empty).
    validate_latency_cap_overrides(app)

    register_endpoints_cli(app)
    register_metrics_cli(app)
    register_mocks_db_cli(app)
    register_openapi_cli(app)
    register_short_urls_cli(app)
    register_utils_cli(app)

    app.register_error_handler(404, handle_404_response)
    app.register_error_handler(CSRFError, handle_403_response_from_csrf)
    app.register_error_handler(429, handle_429_response_default_ratelimit)

    if not testing:
        # Import models to initialize migration scripts
        from backend import models  # noqa: F401

        assert models
        migrate.init_app(app)

    @user_logged_in.connect_via(app)
    def stamp_session_issued_at(sender_app: Flask, user: Users) -> None:
        # Stamped on EVERY login (password, OAuth, registration, email
        # validation) so the user_loader can reject sessions issued before
        # Users.sessionsInvalidatedAt — the admin web-session kill switch.
        # Delegates to the shared helper so the session-issued-at write has a
        # single source of truth across the login signal and change-password.
        restamp_current_session()

    add_security_headers(app)
    init_metrics_middleware(app)
    init_vite_app(app)
    return app


def apply_proxy_fix(app: Flask) -> None:
    """Trust the forwarded headers of the Cloudflare -> cloudflared -> nginx chain.

    Each count must equal the number of values the header actually carries, or
    werkzeug ignores the header entirely (see ARCHITECTURE.md "Edge -> origin topology"):
    - X-Forwarded-For has 2 values (Cloudflare's client IP, then nginx's appended
      cloudflared address), so `x_for=2` resolves the client IP.
    - X-Forwarded-Proto has 1 value (Cloudflare's `https`, passed through by nginx;
      Cloudflare overwrites any client-supplied value), so `x_proto=1`. With 2,
      every `url_for(_external=True)` URL came out `http://` (#715). If nginx ever
      appends `$scheme` to this header, raise it to 2.
    - Nothing sends X-Forwarded-Host or X-Forwarded-Prefix; nginx passes `Host`.
    """
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=2, x_proto=1)


# Probe endpoints stay off the session: a session-Redis outage must not 500 them.
_SESSION_FREE_ENDPOINTS: frozenset[str] = frozenset(
    {SYSTEM_ROUTES.HEALTH, SYSTEM_ROUTES.HEALTH_DEEP, SYSTEM_ROUTES.SERVICE_WORKER}
)
_HEALTH_CSP = "default-src 'none'; frame-ancestors 'none'"
_HEALTH_HEADERS: tuple[str, str] = (_HEALTH_CSP, CONFIG_ENVS.NO_STORE_VALUE)
# (CSP, Cache-Control) per session-free endpoint. Unmapped endpoints fall back to
# the health values (fail closed).
_SESSION_FREE_HEADERS: dict[str, tuple[str, str]] = {
    SYSTEM_ROUTES.HEALTH: _HEALTH_HEADERS,
    SYSTEM_ROUTES.HEALTH_DEEP: _HEALTH_HEADERS,
    SYSTEM_ROUTES.SERVICE_WORKER: (
        CONFIG_ENVS.SERVICE_WORKER_CSP,
        CONFIG_ENVS.NO_CACHE_VALUE,
    ),
}


def session_free_headers(endpoint: str | None) -> tuple[str, str]:
    """Return (Content-Security-Policy, Cache-Control) for a session-free endpoint."""
    if endpoint is None:
        return _HEALTH_HEADERS
    return _SESSION_FREE_HEADERS.get(endpoint, _HEALTH_HEADERS)


def _is_session_free_request() -> bool:
    # A null session also covers a session-free path that failed routing (e.g. a
    # 405 on POST /sw.js), where request.endpoint is None.
    return request.endpoint in _SESSION_FREE_ENDPOINTS or isinstance(
        session._get_current_object(),
        NullSession,  # type: ignore[attr-defined]
    )


def make_health_paths_session_free(app: Flask) -> None:
    """
    Flask opens the session before routing, so the store is read (and a Redis
    outage 500s) even for a probe that never uses it. Swap the installed
    interface's class for a subclass that hands the exact probe paths a null
    session (never saved); every other path uses the real session.
    """
    base_interface = type(app.session_interface)

    # Built on the first request: routes are not registered yet when this runs.
    session_free_paths: set[str] = set()

    class SessionFreeHealthInterface(base_interface):  # type: ignore[valid-type, misc]
        def open_session(self, app: Flask, request: Request) -> SessionMixin | None:
            if not session_free_paths:
                session_free_paths.update(
                    app.url_map.bind("").build(endpoint)
                    for endpoint in _SESSION_FREE_ENDPOINTS
                )
            if request.path in session_free_paths:
                return self.make_null_session(app)
            return super().open_session(app, request)

    app.session_interface.__class__ = SessionFreeHealthInterface


def _set_static_security_headers(response: Response) -> None:
    response.headers[CONFIG_ENVS.X_CONTENT_TYPE_OPTIONS] = "nosniff"
    response.headers[CONFIG_ENVS.X_FRAME_OPTIONS] = "DENY"
    # setdefault: a route may set its own policy (the share page sends no-referrer)
    response.headers.setdefault(
        CONFIG_ENVS.REFERRER_POLICY, CONFIG_ENVS.DEFAULT_REFERRER_POLICY_VALUE
    )
    response.headers[CONFIG_ENVS.CROSS_ORIGIN_RESOURCE_POLICY] = (
        CONFIG_ENVS.SAME_ORIGIN_VALUE
    )


def add_security_headers(app: Flask):
    @app.context_processor
    def nonce_processor():
        if "nonce" not in session:
            session["nonce"] = secrets.token_urlsafe(16)
        g.nonce = session["nonce"]
        return {"nonce": g.nonce}

    # Keep the before_request for the CSP headers
    @app.before_request
    def set_nonce():
        if _is_session_free_request():
            return
        if "nonce" not in session:
            session["nonce"] = secrets.token_urlsafe(16)
        g.nonce = session["nonce"]

    @app.after_request
    def _add_security_headers(response: Response):
        if _is_session_free_request():
            csp, cache_control = session_free_headers(request.endpoint)
            response.headers[CONFIG_ENVS.CONTENT_SECURITY_POLICY] = csp
            # An intermediary caching a probe result would mask an outage.
            response.headers[CONFIG_ENVS.CACHE_CONTROL] = cache_control
            _set_static_security_headers(response)
            return response

        if "nonce" not in session:
            session["nonce"] = secrets.token_urlsafe(16)
        g.nonce = session["nonce"]

        valid_script_cdns = [
            "https://code.jquery.com",
            "https://cdn.jsdelivr.net",
            "https://static.cloudflareinsights.com",
        ]

        valid_connect_sources = ["'self'", "https://cloudflareinsights.com"]

        valid_style_cdns = (
            "https://code.jquery.com",
            "https://cdn.jsdelivr.net",
            "https://maxcdn.bootstrapcdn.com",
            "https://fonts.googleapis.com",
            "https://stackpath.bootstrapcdn.com",
        )

        valid_font_cdns = (
            "https://fonts.gstatic.com",
            "https://maxcdn.bootstrapcdn.com",
        )

        # Check for Vite dev server and add to CSP before constructing CSP strings
        use_vite_dev = current_app.config.get("VITE_DEV_SERVER", False)
        if use_vite_dev:
            vite_url = current_app.config.get("VITE_URL", "http://localhost:5173")
            # Parse URL to construct WebSocket URL
            from urllib.parse import urlparse

            parsed = urlparse(vite_url)
            vite_origin = f"{parsed.scheme}://{parsed.netloc}"
            # Use wss:// for HTTPS, ws:// for HTTP
            ws_scheme = "wss" if parsed.scheme == "https" else "ws"
            vite_ws = f"{ws_scheme}://{parsed.netloc}"
            valid_script_cdns.append(vite_origin)
            valid_connect_sources.extend([vite_origin, vite_ws])
            # Vite dev server injects CSS as <style> elements via HMR
            valid_style_cdns = valid_style_cdns + (vite_origin,)
            valid_font_cdns = valid_font_cdns + (vite_origin,)

        # Construct CSP strings after Vite URL is added
        valid_scripts = (
            "script-src 'self' "
            + f"'nonce-{g.nonce}' "
            + f"{' '.join(valid_script_cdns)}; "
        )
        valid_styles = (
            "style-src 'self' "
            + f"'nonce-{g.nonce}' "
            + f"{' '.join(valid_style_cdns)}; "
        )
        valid_style_elems = "style-src-attr 'unsafe-inline'; "
        if use_vite_dev:
            # style-src has a nonce which causes browsers to ignore 'unsafe-inline'.
            # style-src-elem overrides style-src for <style> elements AND <link> stylesheets,
            # so it must include all allowed origins plus 'unsafe-inline' for Vite's
            # dynamically injected <style> tags in dev mode.
            valid_style_elems += (
                "style-src-elem 'self' 'unsafe-inline' "
                + f"{' '.join(valid_style_cdns)}; "
            )
        valid_fonts = "font-src 'self' " + f"{' '.join(valid_font_cdns)}; "
        valid_imgs = "img-src 'self' data:;"
        valid_connects = f"connect-src {' '.join(valid_connect_sources)}; "

        response.headers[CONFIG_ENVS.CONTENT_SECURITY_POLICY] = (
            "default-src 'none'; "
            + valid_connects
            + "manifest-src 'self'; "
            + "worker-src 'self'; "
            + valid_scripts
            + valid_styles
            + valid_style_elems
            + valid_fonts
            + valid_imgs
            + "form-action 'self'; "
            + "base-uri 'none'; "
            + "frame-ancestors 'none'; "
        )

        _set_static_security_headers(response)
        return response


def app_test_setup(app: Flask):
    @app.before_request
    def force_rate_limit():
        if app.config.get("TESTING") and request.headers.get(
            "X-Force-Rate-Limit", None
        ):
            app_logger.error_log(log="RATE LIMITED")
            abort(429)

        if app.config.get("TESTING") and request.args.get("force_rate_limit", None):
            abort(429)


def init_vite_app(app: Flask):
    manifest_path = os.path.join(app.static_folder, "dist", ".vite", "manifest.json")

    @app.context_processor
    def vite_assets():
        def vite_asset(entrypoint: str) -> str:
            # 1. Vite Dev Server Mode: Point directly to the Vite dev server
            if app.config.get("VITE_DEV_SERVER", False):
                vite_url = app.config.get("VITE_URL", "https://localhost:5173")
                return f"{vite_url}/{entrypoint}"

            # 2. Production/Dev Server: Read from the manifest.json
            manifest = _read_manifest(manifest_path)
            try:
                file_path = manifest[entrypoint]["file"]
                return url_for("static", filename=f"dist/{file_path}")
            except KeyError:
                return ""

        def vite_asset_static(entrypoint: str) -> str:
            """
            Always use manifest-based assets, never Vite dev server.
            Use for error pages that must work in all contexts (e.g., Selenium tests).
            """
            manifest = _read_manifest(manifest_path)
            try:
                file_path = manifest[entrypoint]["file"]
                return url_for("static", filename=f"dist/{file_path}")
            except KeyError:
                return ""

        def vite_css_assets(entrypoint: str) -> list[str]:
            """Return CSS URLs for an entry point (production only; dev server injects via JS)."""
            if app.config.get("VITE_DEV_SERVER", False):
                return []  # Vite HMR injects CSS via JS in dev mode
            manifest = _read_manifest(manifest_path)
            css_paths = collect_css_from_manifest(manifest, entrypoint)
            return [
                url_for("static", filename=f"dist/{css_path}") for css_path in css_paths
            ]

        return dict(
            vite_asset=vite_asset,
            vite_asset_static=vite_asset_static,
            vite_css_assets=vite_css_assets,
        )
