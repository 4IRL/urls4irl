from typing import Any
from unittest.mock import MagicMock

import pytest
import redis
from redis import Redis

from backend.utils.strings.config_strs import CONFIG_ENVS as ENV
from backend.utils.strings.url_validation_strs import SHORT_URLS

pytestmark = pytest.mark.cli


def test_add_short_url_domains(runner, monkeypatch: pytest.MonkeyPatch):
    """
    GIVEN a developer wanting to populate the short URL domains in Redis
    WHEN the developer provides the following CLI command:
        `flask shorturls add`
    THEN verify that the short URL domains are added to the Redis set

    The upstream domain list fetch is mocked: the real fetch hits
    raw.githubusercontent.com, and any network failure or list change made the
    CLI add nothing, so the sismember assertions flaked.

    Args:
        runner (pytest.fixture): Provides a Flask application, and a FlaskCLIRunner
        monkeypatch (pytest.MonkeyPatch): Used to mock the upstream list fetch
    """
    VALID_SHORT_DOMAINS = (
        "a.co",
        "bit.ly",
        "tinyurl.com",
        "bl.ink",
        "youtu.be",
    )

    app, cli_runner = runner
    redis_uri = app.config.get(ENV.REDIS_URI, None)

    # Do not test unless valid Redis URI is added
    if not redis_uri or redis_uri == "memory://":
        return

    # Upstream list has 11 header lines, then one domain per line
    fake_response = MagicMock()
    fake_response.content = ("\n" * 11 + "\n".join(VALID_SHORT_DOMAINS) + "\n").encode()
    monkeypatch.setattr(
        "backend.utils.short_urls.requests.get",
        lambda *_args, **_kw: fake_response,
    )

    cli_result = cli_runner.invoke(args=["shorturls", "add"])
    assert cli_result.exit_code == 0, cli_result.output

    redis_client: Any = redis.Redis.from_url(url=redis_uri)
    assert isinstance(redis_client, Redis)

    for short_domain in VALID_SHORT_DOMAINS:
        assert redis_client.sismember(name=SHORT_URLS, value=short_domain) == 1
