from __future__ import annotations

from typing import Generator

import pytest
from flask import Flask

from tests.functional.ui_test_setup import RUNNING_APPS
from tests.hub_stub import HubEnv, HubStub


@pytest.fixture
def running_app(provide_port: int, parallelize_app) -> Flask:
    """The Flask app the browser actually talks to (not ``provide_app``)."""
    return RUNNING_APPS[provide_port]


@pytest.fixture
def hub_env(
    running_app: Flask, notifs_hub_env: HubEnv
) -> Generator[HubEnv, None, None]:
    """The shared hub stub fixture, with the *served* app pointed at it."""
    previous = notifs_hub_env.apply(running_app)
    yield notifs_hub_env
    notifs_hub_env.restore(running_app, previous)


@pytest.fixture
def stub(hub_env: HubEnv) -> HubStub:
    return hub_env.stub
