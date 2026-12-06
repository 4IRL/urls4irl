from datetime import datetime, timedelta
from typing import Tuple

from flask import Flask
from flask.testing import FlaskCliRunner
from sqlalchemy import null

from backend import db
from backend.models.urls import Urls
from backend.models.user_preferences import (
    CollapsedTagsStyle,
    MemberSort,
    TagCountStyle,
    TagMatchMode,
    TagSort,
    User_Preferences,
    UtubSort,
)
from backend.models.users import Users
from backend.models.utub_members import Member_Role, Utub_Members
from backend.models.utub_tags import Utub_Tags
from backend.models.utub_url_tags import Utub_Url_Tags
from backend.models.utub_urls import Utub_Urls
from backend.models.utubs import Utubs
from backend.utils.datetime_utils import utc_now
from backend.utils.strings.ui_testing_strs import UI_TEST_STRINGS


def get_utub_this_user_created(app: Flask, user_id: int) -> Utubs:
    with app.app_context():
        return Utubs.query.filter(Utubs.utub_creator == user_id).first()


def get_utub_this_user_did_not_create(app: Flask, user_id: int) -> Utubs:
    with app.app_context():
        return Utubs.query.filter(Utubs.utub_creator != user_id).first()


def add_user_as_plain_member_of_utub(app: Flask, user_id: int, utub_id: int) -> None:
    """Insert a single ``Utub_Members`` row making ``user_id`` a plain MEMBER of
    ``utub_id`` (never a creator/co-creator).

    Used by the addMember onboarding-nudge UI tests to exercise the non-owner
    negative case: the acting user must be a member to select the UTub, but must
    stay a plain ``MEMBER`` so the ``isCurrentUserOwner || isCoCreator`` gating
    genuinely fails. Deliberately narrower than ``create_test_utubmembers`` (which
    blanket-adds every user to every UTub) so it scopes exactly the one membership
    the test needs without polluting other UTubs.
    """
    with app.app_context():
        membership = Utub_Members()
        membership.utub_id = utub_id
        membership.user_id = user_id
        membership.member_role = Member_Role.MEMBER
        db.session.add(membership)
        db.session.commit()


def set_utub_locked_state(app: Flask, utub_id: int, is_locked: bool) -> None:
    """Set a UTub's ``is_locked`` flag and commit so the running Flask server
    renders and enforces the locked state on the next request."""
    with app.app_context():
        utub: Utubs = Utubs.query.get(utub_id)
        utub.is_locked = is_locked
        db.session.commit()


def set_utub_settings(app: Flask, utub_id: int, settings: dict | None) -> None:
    """Write ``Utubs.settings`` (the sparse per-panel settings dict, for example
    ``{"urls": {"default_url_scheme": "ftp"}}``) and commit so the running Flask
    server resolves it on the next request."""
    with app.app_context():
        utub: Utubs = Utubs.query.get(utub_id)
        utub.settings = settings
        db.session.commit()


def set_member_settings(
    app: Flask, utub_id: int, user_id: int, settings: dict | None
) -> None:
    """Write ``Utub_Members.settings`` for ``user_id`` in ``utub_id`` (the sparse
    per-member dict, for example ``{"urls": {"sort": "title_az"}}``) and commit so
    the running Flask server resolves it on the next request."""
    with app.app_context():
        membership: Utub_Members = Utub_Members.query.filter(
            Utub_Members.user_id == user_id, Utub_Members.utub_id == utub_id
        ).first()
        assert membership is not None
        membership.settings = settings
        db.session.commit()


def set_member_role_in_utub(
    app: Flask, user_id: int, utub_id: int, member_role: Member_Role
) -> None:
    """Set ``user_id``'s role in ``utub_id`` and commit, so the running Flask
    server serves the new role on the next request."""
    with app.app_context():
        membership: Utub_Members = Utub_Members.query.filter(
            Utub_Members.user_id == user_id, Utub_Members.utub_id == utub_id
        ).first()
        assert membership is not None
        membership.member_role = member_role
        db.session.commit()


def get_plain_members_excluding(
    app: Flask, utub_id: int, excluded_user_ids: list[int]
) -> list[int]:
    """User ids of ``utub_id``'s plain (non-creator) members, minus ``excluded_user_ids``."""
    with app.app_context():
        memberships: list[Utub_Members] = (
            Utub_Members.query.filter(
                Utub_Members.utub_id == utub_id,
                Utub_Members.member_role == Member_Role.MEMBER,
                Utub_Members.user_id.notin_(excluded_user_ids),
            )
            .order_by(Utub_Members.user_id)
            .all()
        )
        return [membership.user_id for membership in memberships]


def remove_user_from_utub(app: Flask, user_id: int, utub_id: int) -> None:
    """Delete ``user_id``'s ``Utub_Members`` row for ``utub_id`` and commit, so
    the running Flask server treats the user as no longer a member."""
    with app.app_context():
        membership: Utub_Members = Utub_Members.query.filter(
            Utub_Members.user_id == user_id, Utub_Members.utub_id == utub_id
        ).first()
        assert membership is not None
        db.session.delete(membership)
        db.session.commit()


def add_url_to_utub_as_other_member(
    app: Flask, utub_id: int, author_user_id: int, url_string: str, url_title: str
) -> int:
    """Insert a ``Utub_Urls`` row authored by ``author_user_id`` (another member,
    not the logged-in user) and bump the UTub's ``last_updated``. Returns the new
    ``Utub_Urls`` id."""
    with app.app_context():
        url = Urls(normalized_url=url_string, current_user_id=author_user_id)
        db.session.add(url)
        db.session.flush()

        utub_url = Utub_Urls()
        utub_url.url_title = url_title
        utub_url.url_id = url.id
        utub_url.utub_id = utub_id
        utub_url.user_id = author_user_id
        db.session.add(utub_url)

        utub: Utubs = Utubs.query.get(utub_id)
        utub.set_last_updated()
        db.session.commit()
        return utub_url.id


def get_other_utub_this_user_is_member_of(
    app: Flask, user_id: int, source_utub_id: int
) -> Utubs:
    """Return another UTub (id != ``source_utub_id``) this user is a member of —
    the natural copy destination. Ordered by id for determinism."""
    with app.app_context():
        membership: Utub_Members = (
            Utub_Members.query.filter(
                Utub_Members.user_id == user_id,
                Utub_Members.utub_id != source_utub_id,
            )
            .order_by(Utub_Members.utub_id)
            .first()
        )
        assert membership is not None
        return Utubs.query.get(membership.utub_id)


def get_n_other_utubs_this_user_is_member_of(
    app: Flask, user_id: int, source_utub_id: int, num_utubs: int
) -> list[Utubs]:
    """Return ``num_utubs`` other UTubs (id != ``source_utub_id``) this user is a
    member of — the natural multi-copy destinations. Ordered by
    ``Utub_Members.utub_id`` for determinism; asserts that many memberships
    exist."""
    with app.app_context():
        memberships: list[Utub_Members] = (
            Utub_Members.query.filter(
                Utub_Members.user_id == user_id,
                Utub_Members.utub_id != source_utub_id,
            )
            .order_by(Utub_Members.utub_id)
            .limit(num_utubs)
            .all()
        )
        assert len(memberships) == num_utubs, (
            f"Expected {num_utubs} other UTubs for user {user_id}, "
            f"found {len(memberships)}"
        )
        return [Utubs.query.get(membership.utub_id) for membership in memberships]


def get_url_in_utub(app: Flask, utub_id: int) -> Utub_Urls:
    with app.app_context():
        return Utub_Urls.query.filter(Utub_Urls.utub_id == utub_id).first()


def get_urls_in_utub(app: Flask, utub_id: int) -> list[Utub_Urls]:
    with app.app_context():
        return Utub_Urls.query.filter(Utub_Urls.utub_id == utub_id).all()


def add_mock_urls(runner: FlaskCliRunner, urls: list[str]):
    args = (
        ["addmock", "url"]
        + urls
        + [
            "--no-dupes",
        ]
    )
    runner.invoke(args=args)


def get_utub_url_id_by_url_string(app: Flask, utub_id: int, url: str) -> int:
    with app.app_context():
        raw_url: Urls = Urls.query.filter(Urls.url_string == url).first()
        url_in_utub: Utub_Urls = Utub_Urls.query.filter(
            Utub_Urls.utub_id == utub_id, Utub_Urls.url_id == raw_url.id
        ).first()
        url_in_utub_id = url_in_utub.id

    return url_in_utub_id


def update_utub_to_empty_desc(app: Flask, utub_id: int):
    with app.app_context():
        utub: Utubs = Utubs.query.get(utub_id)
        utub.utub_description = ""
        db.session.commit()


def update_utub_name_and_description(
    app: Flask, utub_id: int, name: str, description: str
):
    with app.app_context():
        utub: Utubs = Utubs.query.get(utub_id)
        utub.name = name
        utub.utub_description = description
        db.session.commit()


def create_test_searchable_utubs(app: Flask, test_user_id: int) -> dict[str, int]:
    """
    Assumes users created. Creates sample UTubs, each user owns one.
    """
    utub_names = UI_TEST_STRINGS.UTUB_SEARCH_NAMES
    utub_ids = {key: 0 for key in utub_names}
    with app.app_context():
        user: Users = Users.query.get(test_user_id)
        for utub_name in utub_names:
            new_utub = Utubs(name=utub_name, utub_description="", utub_creator=user.id)
            db.session.add(new_utub)
            db.session.commit()
            utub_ids[utub_name] = new_utub.id

            utub_member = Utub_Members(utub_id=new_utub.id, user_id=test_user_id)
            utub_member.utub_id = new_utub.id
            utub_member.user_id = test_user_id
            utub_member.member_role = Member_Role.CREATOR
            db.session.add(utub_member)
            db.session.commit()

    return utub_ids


def create_test_searchable_urls(app: Flask, user_id: int) -> dict[str, int]:
    """
    Assumes users created. Creates a UTub owned by user_id with sample URLs
    for search testing. Returns {url_title: utub_urls_id}.
    """
    url_titles = UI_TEST_STRINGS.URL_SEARCH_TITLES
    url_strings = UI_TEST_STRINGS.URL_SEARCH_STRINGS
    utub_url_ids: dict[str, int] = {}

    with app.app_context():
        new_utub = Utubs(
            name=UI_TEST_STRINGS.URL_SEARCH_UTUB_NAME,
            utub_description="",
            utub_creator=user_id,
        )
        db.session.add(new_utub)
        db.session.commit()

        utub_member = Utub_Members()
        utub_member.utub_id = new_utub.id
        utub_member.user_id = user_id
        utub_member.member_role = Member_Role.CREATOR
        db.session.add(utub_member)
        db.session.commit()

        for title, url_string in zip(url_titles, url_strings):
            url = Urls(normalized_url=url_string, current_user_id=user_id)
            db.session.add(url)
            db.session.flush()

            utub_url = Utub_Urls()
            utub_url.url_title = title
            utub_url.url_id = url.id
            utub_url.utub_id = new_utub.id
            utub_url.user_id = user_id
            db.session.add(utub_url)
            db.session.flush()

            utub_url_ids[title] = utub_url.id

        db.session.commit()

    return utub_url_ids


def create_test_searchable_urls_with_tags(
    app: Flask, user_id: int
) -> Tuple[dict[str, int], int, int]:
    """
    Creates a UTub with sample URLs and applies a tag to the first two URLs.
    Returns (url_title_to_id_map, utub_tag_id, utub_id).
    Tag "tagged" is applied to "Alpha News" and "Beta Blog" only.
    """
    url_title_to_id = create_test_searchable_urls(app, user_id)

    with app.app_context():
        utub: Utubs = Utubs.query.filter(
            Utubs.name == UI_TEST_STRINGS.URL_SEARCH_UTUB_NAME,
            Utubs.utub_creator == user_id,
        ).first()
        utub_id = utub.id

        new_tag = Utub_Tags(utub_id=utub_id, tag_string="tagged", created_by=user_id)
        db.session.add(new_tag)
        db.session.flush()
        tag_id = new_tag.id

        titles_to_tag = list(UI_TEST_STRINGS.URL_SEARCH_TITLES)[:2]
        for title in titles_to_tag:
            utub_url_id = url_title_to_id[title]
            url_tag = Utub_Url_Tags(
                utub_id=utub_id, utub_url_id=utub_url_id, utub_tag_id=tag_id
            )
            db.session.add(url_tag)

        db.session.commit()

    return url_title_to_id, tag_id, utub_id


def create_test_cross_utub_searchable_data(
    app: Flask, user_id: int
) -> list[dict[str, int]]:
    """
    Seeds the cross-UTub search scenario: two UTubs owned by ``user_id``, each
    holding one URL whose title AND url_string both contain the shared query
    term (so a match surfaces regardless of which fields are selected) plus one
    non-matching filler URL. Searching the shared term therefore yields >=2
    groups (one per UTub).

    DB operations are duplicated here (not delegated to the integration seeders)
    to avoid import-time coupling between the functional and integration test
    packages.

    Returns a list (one entry per UTub, in creation order) of:
        {"utub_id": <id>, "matching_utub_url_id": <id>}
    """
    utub_names = UI_TEST_STRINGS.CROSS_SEARCH_UTUB_NAMES
    matching_titles = UI_TEST_STRINGS.CROSS_SEARCH_MATCHING_TITLES
    matching_urls = UI_TEST_STRINGS.CROSS_SEARCH_MATCHING_URLS
    filler_titles = UI_TEST_STRINGS.CROSS_SEARCH_FILLER_TITLES
    filler_urls = UI_TEST_STRINGS.CROSS_SEARCH_FILLER_URLS

    seeded: list[dict[str, int]] = []

    with app.app_context():
        for index, utub_name in enumerate(utub_names):
            new_utub = Utubs(name=utub_name, utub_description="", utub_creator=user_id)
            db.session.add(new_utub)
            db.session.flush()

            utub_member = Utub_Members()
            utub_member.utub_id = new_utub.id
            utub_member.user_id = user_id
            utub_member.member_role = Member_Role.CREATOR
            db.session.add(utub_member)
            db.session.flush()

            matching_url = Urls(
                normalized_url=matching_urls[index], current_user_id=user_id
            )
            db.session.add(matching_url)
            db.session.flush()

            matching_utub_url = Utub_Urls()
            matching_utub_url.url_title = matching_titles[index]
            matching_utub_url.url_id = matching_url.id
            matching_utub_url.utub_id = new_utub.id
            matching_utub_url.user_id = user_id
            db.session.add(matching_utub_url)
            db.session.flush()

            filler_url = Urls(
                normalized_url=filler_urls[index], current_user_id=user_id
            )
            db.session.add(filler_url)
            db.session.flush()

            filler_utub_url = Utub_Urls()
            filler_utub_url.url_title = filler_titles[index]
            filler_utub_url.url_id = filler_url.id
            filler_utub_url.utub_id = new_utub.id
            filler_utub_url.user_id = user_id
            db.session.add(filler_utub_url)
            db.session.flush()

            seeded.append(
                {
                    "utub_id": new_utub.id,
                    "matching_utub_url_id": matching_utub_url.id,
                }
            )

        db.session.commit()

    return seeded


def get_other_member_in_utub(app: Flask, utub_id: int, current_user_id: int) -> Users:
    with app.app_context():
        other_member: Utub_Members = Utub_Members.query.filter(
            Utub_Members.user_id != current_user_id, Utub_Members.utub_id == utub_id
        ).first()
        return other_member.to_user


def get_utub_url_id_for_added_url_in_utub_as_member(
    app: Flask, utub_id: int, user_id: int
) -> int:
    with app.app_context():
        url_in_utub: Utub_Urls = Utub_Urls.query.filter(
            Utub_Urls.utub_id == utub_id, Utub_Urls.user_id == user_id
        ).first()
        return url_in_utub.id


def get_newly_added_utub_url_id_by_url_string(
    app: Flask, utub_id: int, url_string: str
) -> int:
    with app.app_context():
        url: Urls = Urls.query.filter(Urls.url_string == url_string).first()
        assert url is not None
        utub_url: Utub_Urls = Utub_Urls.query.filter(
            Utub_Urls.url_id == url.id, Utub_Urls.utub_id == utub_id
        ).first()
        assert utub_url is not None
        return utub_url.id


def get_tag_string_already_on_url_in_utub_and_delete(
    app: Flask, utub_id: int, utub_url_id: int
) -> str:
    with app.app_context():
        utub_url_tag: Utub_Url_Tags = Utub_Url_Tags.query.filter(
            Utub_Url_Tags.utub_id == utub_id, Utub_Url_Tags.utub_url_id == utub_url_id
        ).all()
        tag_string = utub_url_tag[0].utub_tag_item.tag_string
        db.session.delete(utub_url_tag[1])
        db.session.commit()
        return tag_string


def get_tag_on_url_in_utub(app: Flask, utub_id: int, utub_url_id: int) -> Utub_Url_Tags:
    with app.app_context():
        return Utub_Url_Tags.query.filter(
            Utub_Url_Tags.utub_id == utub_id, Utub_Url_Tags.utub_url_id == utub_url_id
        ).first()


def get_url_tag_id_and_tag_string_on_url_in_utub(
    app: Flask, utub_id: int, utub_url_id: int
) -> tuple[int, str]:
    """Return ``(Utub_Url_Tags.id, tag_string)`` for the first tag on a URL.

    Both values are read inside a single app context because ``tag_string``
    lives behind the lazy ``utub_tag_item`` relationship — once the row is
    detached (the context that queried it has popped) that relationship can no
    longer be loaded. Same shape as
    ``get_tag_string_already_on_url_in_utub_and_delete`` above, minus the delete.
    """
    with app.app_context():
        url_tag: Utub_Url_Tags = Utub_Url_Tags.query.filter(
            Utub_Url_Tags.utub_id == utub_id, Utub_Url_Tags.utub_url_id == utub_url_id
        ).first()
        assert url_tag is not None
        return url_tag.id, url_tag.utub_tag_item.tag_string


def get_tag_in_utub_by_tag_string(
    app: Flask, utub_id: int, tag_string: str
) -> Utub_Tags:
    with app.app_context():
        return Utub_Tags.query.filter(
            Utub_Tags.utub_id == utub_id, Utub_Tags.tag_string == tag_string
        ).first()


def add_tag_to_utub_user_created(
    app: Flask, utub_id: int, user_id: int, tag_string: str
) -> Utub_Tags:
    with app.app_context():
        new_tag: Utub_Tags = Utub_Tags(
            utub_id=utub_id, tag_string=tag_string, created_by=user_id
        )
        db.session.add(new_tag)
        db.session.commit()

        return Utub_Tags.query.filter(Utub_Tags.tag_string == tag_string).first()


def add_tag_to_single_url_in_utub(
    app: Flask, utub_id: int, user_id: int, tag_string: str
) -> Utub_Tags:
    """
    Creates a tag in the UTub and applies it to one existing URL so the tag
    appears as a filterable entry in the tag deck. Returns the created tag.
    """
    with app.app_context():
        new_tag = Utub_Tags(utub_id=utub_id, tag_string=tag_string, created_by=user_id)
        db.session.add(new_tag)
        db.session.flush()

        existing_url: Utub_Urls = Utub_Urls.query.filter(
            Utub_Urls.utub_id == utub_id
        ).first()
        url_tag = Utub_Url_Tags(
            utub_id=utub_id, utub_url_id=existing_url.id, utub_tag_id=new_tag.id
        )
        db.session.add(url_tag)
        db.session.commit()

        return Utub_Tags.query.filter(
            Utub_Tags.utub_id == utub_id, Utub_Tags.tag_string == tag_string
        ).first()


def add_tags_to_utub_url(
    app: Flask, utub_id: int, utub_url_id: int, user_id: int, tag_strings: list[str]
) -> list[int]:
    """
    Creates each tag in the UTub and applies it to the given UTub URL.

    Args:
        app (Flask): The Flask app for providing an app context
        utub_id (int): The UTub the URL and the new tags belong to
        utub_url_id (int): The Utub_Urls row to tag
        user_id (int): The user recorded as having created the tags
        tag_strings (list[str]): The tag strings to create and apply

    Returns:
        The new tags' ids, in the order given.
    """
    with app.app_context():
        tag_ids: list[int] = []
        for tag_string in tag_strings:
            new_tag = Utub_Tags(
                utub_id=utub_id, tag_string=tag_string, created_by=user_id
            )
            db.session.add(new_tag)
            db.session.flush()
            db.session.add(
                Utub_Url_Tags(
                    utub_id=utub_id, utub_url_id=utub_url_id, utub_tag_id=new_tag.id
                )
            )
            tag_ids.append(new_tag.id)
        db.session.commit()
        return tag_ids


def trash_utub_url(
    app: Flask, utub_url_id: int, deleted_by: int, trashed_tag_ids: list[int]
) -> None:
    """
    Soft-deletes (trashes) an existing UTub URL in place, mirroring what the URL
    delete service records: ``deleted_at``, ``deleted_by`` and the
    ``trashed_tag_ids`` snapshot. The URL's ``Utub_Url_Tags`` rows are untouched.

    Args:
        app (Flask): The Flask app for providing an app context
        utub_url_id (int): The Utub_Urls row to trash
        deleted_by (int): The user recorded as having trashed it
        trashed_tag_ids (list[int]): The tag ids to snapshot
    """
    with app.app_context():
        utub_url: Utub_Urls = Utub_Urls.query.get(utub_url_id)
        utub_url.deleted_at = utc_now()
        utub_url.deleted_by = deleted_by
        utub_url.trashed_tag_ids = list(trashed_tag_ids)
        db.session.commit()


def trash_utub(app: Flask, utub_id: int, deleted_by: int) -> None:
    """
    Soft-deletes (trashes) an existing UTub in place, mirroring what the UTub
    delete service records: ``deleted_at`` and ``deleted_by``. Its URLs, members
    and tags are untouched.

    Args:
        app (Flask): The Flask app for providing an app context
        utub_id (int): The Utubs row to trash
        deleted_by (int): The user recorded as having trashed it
    """
    with app.app_context():
        utub: Utubs = Utubs.query.get(utub_id)
        utub.deleted_at = utc_now()
        utub.deleted_by = deleted_by
        db.session.commit()


def add_two_tags_across_urls_in_utub(
    app: Flask, utub_id: int, first_tag_id: int, second_tag_id: int
) -> Tuple[int, int, int]:
    with app.app_context():
        utub_urls: list[Utub_Urls] = Utub_Urls.query.filter(
            Utub_Urls.utub_id == utub_id
        ).all()
        num_utub_urls = len(utub_urls)
        urls_for_first_tag = utub_urls[: len(utub_urls) - 1]
        num_urls_for_first_tag = len(urls_for_first_tag)
        urls_for_second_tag = urls_for_first_tag[: len(urls_for_first_tag) // 2]
        num_urls_for_second_tag = len(urls_for_second_tag)

        for first_tag_url in urls_for_first_tag:
            url_id = first_tag_url.id
            new_url_tag = Utub_Url_Tags(
                utub_id=utub_id, utub_url_id=url_id, utub_tag_id=first_tag_id
            )
            db.session.add(new_url_tag)

            if first_tag_url in urls_for_second_tag:
                new_url_tag = Utub_Url_Tags(
                    utub_id=utub_id, utub_url_id=url_id, utub_tag_id=second_tag_id
                )
                db.session.add(new_url_tag)
        db.session.commit()
        return num_utub_urls, num_urls_for_first_tag, num_urls_for_second_tag


def count_urls_with_tag_applied_by_tag_id(
    app: Flask,
    tag_id: int,
) -> int:
    """
    Counts the number of URLs displayed with a specific tag applied by its ID.
    """
    with app.app_context():
        return Utub_Url_Tags.query.filter(Utub_Url_Tags.utub_tag_id == tag_id).count()


def count_urls_with_tag_applied_by_tag_string(
    app: Flask,
    utub_id: int,
    tag_text: str,
) -> int:
    """
    Counts the number of URLs displayed with a specific tag applied by its string and UTub ID.
    """
    with app.app_context():
        utub_tag: Utub_Tags = Utub_Tags.query.filter(
            Utub_Tags.utub_id == utub_id,
            Utub_Tags.tag_string == tag_text,
        ).first()

        return (
            Utub_Url_Tags.query.filter(
                Utub_Url_Tags.utub_id == utub_id,
                Utub_Url_Tags.utub_tag_id == utub_tag.id,
            ).count()
            if utub_tag
            else 0
        )


def get_tag_id_by_name(app: Flask, utub_id: int, tag_string: str) -> int:
    """
    Fetches the ID of a tag by its name for a specific user.

    Args:
        app (Flask): The Flask application instance.
        user_id (int): The ID of the user.
        tag_name (str): The name of the tag to search for.

    Returns:
        int | None: The ID of the tag if found, otherwise None.
    """
    with app.app_context():
        tag = Utub_Tags.query.filter(
            Utub_Tags.tag_string == tag_string, Utub_Tags.utub_id == utub_id
        ).first()
        return tag.id


def set_utub_list_preferences(
    app: Flask,
    user_id: int,
    *,
    utub_sort: UtubSort | None = None,
    show_row_counts: bool | None = None,
    show_list_totals: bool | None = None,
    member_sort: MemberSort | None = None,
) -> None:
    """Upsert ``user_id``'s preferences row with the given UTub-list and member-sort fields (a
    ``None`` argument leaves that column at its current or default value) and
    commit so the running server resolves it on the next load."""
    with app.app_context():
        row: User_Preferences | None = User_Preferences.query.filter(
            User_Preferences.user_id == user_id
        ).first()
        if row is None:
            row = User_Preferences(user_id=user_id)
            db.session.add(row)
        if utub_sort is not None:
            row.utub_sort = utub_sort
        if show_row_counts is not None:
            row.show_row_counts = show_row_counts
        if show_list_totals is not None:
            row.show_list_totals = show_list_totals
        if member_sort is not None:
            row.member_sort = member_sort
        db.session.commit()


def set_tag_display_defaults(
    app: Flask,
    user_id: int,
    *,
    tag_sort: TagSort | None = None,
    tag_match_mode: TagMatchMode | None = None,
    tag_count_style: TagCountStyle | None = None,
    show_tags_on_collapsed: bool | None = None,
    collapsed_tags_style: CollapsedTagsStyle | None = None,
    tag_drop_opens_url: bool | None = None,
) -> None:
    """Upsert ``user_id``'s preferences row with the given tag display defaults (a
    ``None`` argument leaves that column at its current or default value) and
    commit so the running server resolves it on the next load."""
    with app.app_context():
        row: User_Preferences | None = User_Preferences.query.filter(
            User_Preferences.user_id == user_id
        ).first()
        if row is None:
            row = User_Preferences(user_id=user_id)
            db.session.add(row)
        if tag_sort is not None:
            row.tag_sort = tag_sort
        if tag_match_mode is not None:
            row.tag_match_mode = tag_match_mode
        if tag_count_style is not None:
            row.tag_count_style = tag_count_style
        if show_tags_on_collapsed is not None:
            row.show_tags_on_collapsed = show_tags_on_collapsed
        if collapsed_tags_style is not None:
            row.collapsed_tags_style = collapsed_tags_style
        if tag_drop_opens_url is not None:
            row.tag_drop_opens_url = tag_drop_opens_url
        db.session.commit()


def get_tag_display_defaults(app: Flask, user_id: int) -> User_Preferences | None:
    """``user_id``'s stored preferences row (``None`` when they have none), with
    its columns loaded so they can be read after the app context closes."""
    with app.app_context():
        row: User_Preferences | None = User_Preferences.query.filter(
            User_Preferences.user_id == user_id
        ).first()
        if row is not None:
            db.session.expunge(row)
        return row


def set_tag_overrides(
    app: Flask, utub_id: int, user_id: int, overrides: dict | None
) -> None:
    """Write the ``tags`` section of ``Utub_Members.settings`` for ``user_id`` in
    ``utub_id`` (snake_case keys, for example ``{"tag_sort": "name_az"}``),
    keeping any other panel's stored settings. ``None`` clears the section."""
    with app.app_context():
        membership: Utub_Members = Utub_Members.query.filter(
            Utub_Members.user_id == user_id, Utub_Members.utub_id == utub_id
        ).first()
        assert membership is not None
        settings = dict(membership.settings or {})
        if overrides is None:
            settings.pop("tags", None)
        else:
            settings["tags"] = overrides
        membership.settings = settings or None
        db.session.commit()


def get_member_settings_section(
    app: Flask, utub_id: int, user_id: int, section: str
) -> dict | None:
    """The stored ``Utub_Members.settings[section]`` dict (``None`` when unset)."""
    with app.app_context():
        membership: Utub_Members = Utub_Members.query.filter(
            Utub_Members.user_id == user_id, Utub_Members.utub_id == utub_id
        ).first()
        assert membership is not None
        return (membership.settings or {}).get(section)


def get_member_sort_preference(app: Flask, user_id: int) -> MemberSort:
    """``user_id``'s stored member sort (the default when they have no row)."""
    with app.app_context():
        row: User_Preferences | None = User_Preferences.query.filter(
            User_Preferences.user_id == user_id
        ).first()
        return MemberSort.NAME_AZ if row is None else row.member_sort


def add_member_with_join_date(
    app: Flask,
    utub_id: int,
    user_id: int,
    *,
    joined_at: datetime | None,
    member_role: Member_Role = Member_Role.MEMBER,
) -> None:
    """Add ``user_id`` to ``utub_id`` with an exact join date. ``None`` stores a
    dateless member (joined before dates were recorded): the ORM would apply the
    column default to a plain ``None``, so ``sqlalchemy.null()`` is inserted."""
    with app.app_context():
        membership = Utub_Members()
        membership.utub_id = utub_id
        membership.user_id = user_id
        membership.member_role = member_role
        membership.joined_at = null() if joined_at is None else joined_at
        db.session.add(membership)
        db.session.commit()


def get_utub_id_by_name(app: Flask, utub_name: str) -> int:
    """The id of the (single) UTub with this exact name."""
    with app.app_context():
        return Utubs.query.filter(Utubs.name == utub_name).one().id


def set_utub_timeline(
    app: Flask,
    utub_id: int,
    *,
    created_at: datetime,
    last_updated: datetime,
    user_id: int | None = None,
    last_opened_at: datetime | None = None,
) -> None:
    """Pin a UTub's ``created_at`` / ``last_updated`` and, when ``user_id`` and
    ``last_opened_at`` are given, that member's ``last_opened_at``, so every sort
    order is deterministic. The columns are ``DateTime(timezone=True)``, so pass
    tz-aware (UTC) datetimes. A ``None`` ``last_opened_at`` leaves the member's
    value untouched."""
    with app.app_context():
        utub: Utubs = db.session.get(Utubs, utub_id)
        utub.created_at = created_at
        utub.last_updated = last_updated
        if user_id is not None and last_opened_at is not None:
            member: Utub_Members = Utub_Members.query.filter(
                Utub_Members.utub_id == utub_id, Utub_Members.user_id == user_id
            ).one()
            member.last_opened_at = last_opened_at
        db.session.commit()


def pin_utubs_for_user(app: Flask, user_id: int, utub_ids: list[int]) -> None:
    """Pin each of ``utub_ids`` for ``user_id`` directly on the membership row
    (``pinned_at``), without UI clicks. Seeds the cap and order cases, including
    a stale-tab pin written after the page loaded."""
    with app.app_context():
        first_pinned_at = utc_now()
        for offset, utub_id in enumerate(utub_ids):
            member: Utub_Members = Utub_Members.query.filter(
                Utub_Members.utub_id == utub_id, Utub_Members.user_id == user_id
            ).one()
            # Distinct, ordered timestamps so nothing depends on a tie.
            member.pinned_at = first_pinned_at + timedelta(milliseconds=offset)
        db.session.commit()


def create_utubs_owned_by(app: Flask, user_id: int, names: list[str]) -> dict[str, int]:
    """Create one UTub per name owned by ``user_id`` (with its CREATOR membership
    row); returns ``{name: utub_id}``."""
    with app.app_context():
        utubs = [
            Utubs(name=name, utub_description="", utub_creator=user_id)
            for name in names
        ]
        db.session.add_all(utubs)
        db.session.flush()
        memberships = []
        for utub in utubs:
            membership = Utub_Members()
            membership.utub_id = utub.id
            membership.user_id = user_id
            membership.member_role = Member_Role.CREATOR
            memberships.append(membership)
        db.session.add_all(memberships)
        created = {utub.name: utub.id for utub in utubs}
        db.session.commit()
    return created


def create_many_utubs_for_share_picker(
    app: Flask, user_id: int, total: int, pinned_count: int, locked_count: int
) -> dict[str, list[int]]:
    """Create ``total`` UTubs owned by ``user_id`` (named ``ShareUtub NN``, more
    than one picker chunk when ``total`` > 20), pin the last ``pinned_count`` and
    lock the first ``locked_count``. Returns the created ids as
    ``{"all": [...], "pinned": [...], "locked": [...]}``."""
    names = [f"ShareUtub {index:02d}" for index in range(total)]
    created = create_utubs_owned_by(app, user_id, names)
    all_ids = [created[name] for name in names]
    pinned_ids = all_ids[total - pinned_count :] if pinned_count else []
    locked_ids = all_ids[:locked_count]
    pin_utubs_for_user(app, user_id, pinned_ids)
    for utub_id in locked_ids:
        set_utub_locked_state(app, utub_id, True)
    return {"all": all_ids, "pinned": pinned_ids, "locked": locked_ids}


def count_live_urls_and_members(app: Flask, utub_id: int) -> tuple[int, int]:
    """``(non-trashed URL count, member count)`` of a UTub, as a row shows them."""
    with app.app_context():
        url_count = Utub_Urls.query.filter(
            Utub_Urls.utub_id == utub_id, Utub_Urls.deleted_at.is_(None)
        ).count()
        member_count = Utub_Members.query.filter(
            Utub_Members.utub_id == utub_id
        ).count()
        return url_count, member_count


def is_user_member_of_utub(app: Flask, user_id: int, utub_id: int) -> bool:
    """True when ``user_id`` currently has a membership row in ``utub_id``."""
    with app.app_context():
        return (
            Utub_Members.query.filter(
                Utub_Members.user_id == user_id, Utub_Members.utub_id == utub_id
            ).first()
            is not None
        )


def isolate_user_from_viewer(app: Flask, user_id: int, viewer_id: int) -> None:
    """Make ``user_id`` share no UTub with ``viewer_id``, so the user is a pure
    outsider (an exact-username add, never a co-member suggestion).

    Removes ``user_id`` from every UTub they did not create, and removes
    ``viewer_id`` from the UTubs ``user_id`` created."""
    with app.app_context():
        created_by_user = [
            utub.id for utub in Utubs.query.filter(Utubs.utub_creator == user_id).all()
        ]
        Utub_Members.query.filter(
            Utub_Members.user_id == user_id,
            Utub_Members.utub_id.notin_(created_by_user),
        ).delete(synchronize_session=False)
        Utub_Members.query.filter(
            Utub_Members.user_id == viewer_id,
            Utub_Members.utub_id.in_(created_by_user),
        ).delete(synchronize_session=False)
        db.session.commit()
