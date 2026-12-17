"""Hub credential contract shared by the admin client and the workflow script.

MUST stay stdlib-only and import nothing else from ``backend``: the workflow image
copies this file alone (no Flask, no ``backend/__init__.py``) and
``scripts/notifs_hub.py`` side-loads it by absolute path there.
"""

from pathlib import Path
from typing import NamedTuple

APP_ID: str = "urls4irl"
KEY_FILE_NAME: str = "delivery_key"
ACCESS_CLIENT_ID_FILE_NAME: str = "access_client_id"
ACCESS_CLIENT_SECRET_FILE_NAME: str = "access_client_secret"
# Cloudflare blocks urllib's default "Python-urllib/x.y" User-Agent with a 403
# (error 1010) before Access sees the request (#1058), so every call names itself.
USER_AGENT: str = f"{APP_ID}-notifs-hub/1"


class Credentials(NamedTuple):
    key: str
    access_client_id: str
    access_client_secret: str


def read_one(path: Path) -> str:
    """Read a single-line file, stripping one trailing newline ('' on any error)."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError, ValueError:
        return ""
    return text[:-1] if text.endswith("\n") else text


def read_credentials(key_dir: Path) -> Credentials | None:
    """Read the three credential files on every call; ``None`` if any is missing/empty."""
    key = read_one(key_dir / KEY_FILE_NAME)
    access_client_id = read_one(key_dir / ACCESS_CLIENT_ID_FILE_NAME)
    access_client_secret = read_one(key_dir / ACCESS_CLIENT_SECRET_FILE_NAME)
    if not (key and access_client_id and access_client_secret):
        return None
    return Credentials(
        key=key,
        access_client_id=access_client_id,
        access_client_secret=access_client_secret,
    )
