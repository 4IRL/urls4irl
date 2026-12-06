"""Leaf constants for the share target (imports nothing from ``backend``).

Kept free of imports so ``backend.metrics`` can read the closed value tuples without
an ``events.py`` <-> ``event_registry.py`` import cycle.
"""

SHARE_TARGET_SESSION_KEY: str = "share_target_pending"
SHARE_TARGET_STASH_MAX_AGE_SECONDS: int = 3600
SHARE_TARGET_RATE_LIMIT: str = "30 per minute"

# Largest accepted length of any single shared param (url, text or title).
SHARE_TARGET_MAX_PARAM_LENGTH: int = 16384

# Header the share page sends on its save call; only the exact value gates the save hook.
SHARE_TARGET_SHARE_CLIENT_HEADER: str = "X-U4I-Share-Client"
SHARE_TARGET_SHARE_CLIENT_VALUE: str = "1"

# Stash ``kind`` values.
SHARE_TARGET_KIND_LINK: str = "link"
SHARE_TARGET_KIND_NO_LINK: str = "no_link"

# Metric dimension closed sets.
SHARE_TARGET_METRIC_OUTCOME_VALUES: tuple[str, ...] = (
    "valid_url",
    "no_url",
    "invalid_url",
)
SHARE_TARGET_SAVED_REVIVED_VALUES: tuple[str, ...] = ("true", "false")
SHARE_TARGET_METRIC_AUTH_STATE_VALUES: tuple[str, ...] = (
    "signed_in",
    "signed_out",
)
