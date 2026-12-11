"""Leaf constants for the share target (imports nothing from ``backend``).

Kept free of imports so ``backend.metrics`` can read the closed value tuples without
an ``events.py`` <-> ``event_registry.py`` import cycle.
"""

from typing import Final, Literal, get_args

SHARE_TARGET_SESSION_KEY: str = "share_target_pending"
SHARE_TARGET_STASH_MAX_AGE_SECONDS: int = 3600
SHARE_TARGET_RATE_LIMIT: str = "30 per minute"

# Largest accepted length of any single shared param (url, text or title).
SHARE_TARGET_MAX_PARAM_LENGTH: int = 16384

# Header the share page sends on its save call; only the exact value gates the save hook.
SHARE_TARGET_SHARE_CLIENT_HEADER: str = "X-U4I-Share-Client"
SHARE_TARGET_SHARE_CLIENT_VALUE: str = "1"

# Stash ``kind`` values.
ShareKind = Literal["link", "no_link"]
SHARE_TARGET_KIND_LINK: Final = "link"
SHARE_TARGET_KIND_NO_LINK: Final = "no_link"

# Extraction outcomes (also the metric ``outcome`` dimension).
ShareOutcome = Literal["valid_url", "no_url", "invalid_url"]
SHARE_TARGET_OUTCOME_VALID_URL: Final = "valid_url"
SHARE_TARGET_OUTCOME_NO_URL: Final = "no_url"
SHARE_TARGET_OUTCOME_INVALID_URL: Final = "invalid_url"

# Metric ``auth_state`` dimension.
ShareAuthState = Literal["signed_in", "signed_out"]
SHARE_TARGET_AUTH_STATE_SIGNED_IN: Final = "signed_in"
SHARE_TARGET_AUTH_STATE_SIGNED_OUT: Final = "signed_out"

# Metric dimension closed sets, derived from the Literal aliases above.
SHARE_TARGET_METRIC_OUTCOME_VALUES: tuple[str, ...] = get_args(ShareOutcome)
SHARE_TARGET_SAVED_REVIVED_VALUES: tuple[str, ...] = ("true", "false")
SHARE_TARGET_METRIC_AUTH_STATE_VALUES: tuple[str, ...] = get_args(ShareAuthState)
