from urllib.parse import urlencode

from flask import Flask

from backend.models.utub_members import Utub_Members

SHARED_URL = "https://example.com/shared-page"
SHARED_URL_VISIBLE = "example.com/shared-page"
SHARED_TITLE = "Shared Page Title"


def user_utub_ids(*, app: Flask, user_id: int) -> list[int]:
    """UTub ids this user is a member of, ascending."""
    with app.app_context():
        return [
            member.utub_id
            for member in Utub_Members.query.filter(Utub_Members.user_id == user_id)
            .order_by(Utub_Members.utub_id)
            .all()
        ]


def share_path(
    *, url: str | None = SHARED_URL, title: str | None = SHARED_TITLE
) -> str:
    params: dict[str, str] = {}
    if url is not None:
        params["url"] = url
    if title is not None:
        params["title"] = title
    return f"/share?{urlencode(params)}"
