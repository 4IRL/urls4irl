"""``is_share_add_next`` accepts only the exact ``/share/add`` path and fails closed."""

import pytest
from flask import Flask

from backend.share_target.next_target import is_share_add_next, share_add_path

pytestmark = pytest.mark.unit

SHARE_ADD_PATH = "/share/add"


def test_share_add_path_is_bare_route(app: Flask) -> None:
    """
    GIVEN the app
    WHEN the share-add path is rebuilt from the route
    THEN it is exactly /share/add
    """
    with app.test_request_context():
        assert share_add_path() == SHARE_ADD_PATH


def test_exact_share_add_is_accepted(app: Flask) -> None:
    """
    GIVEN the exact /share/add path
    WHEN it is checked as a next target
    THEN it is accepted
    """
    with app.test_request_context():
        assert is_share_add_next(SHARE_ADD_PATH) is True


@pytest.mark.parametrize(
    "value",
    [
        None,
        ["/share/add"],
        ("/share/add",),
        b"/share/add",
        "",
        "/share/add/",
        "/share/add?x=1",
        "/share/add#frag",
        "/share",
        "/SHARE/add",
        "//share/add",
        "https://evil.example/share/add",
    ],
)
def test_non_exact_values_are_rejected(app: Flask, value: object) -> None:
    """
    GIVEN a value that is not exactly the /share/add path
    WHEN it is checked as a next target
    THEN it is rejected
    """
    with app.test_request_context():
        assert is_share_add_next(value) is False
