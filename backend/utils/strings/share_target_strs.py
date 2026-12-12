"""User-facing strings for the Android share target (``/share`` -> ``/share/add``)."""

SHARE_TARGET_NO_LINK_NOTICE = "That share didn't include a link."
SHARE_TARGET_NO_LINK_SECONDARY = "If you just saved a link, it is in your UTub."
SHARE_TARGET_OPEN_APP = "Open URLS4IRL"
SHARE_TARGET_NO_UTUBS = "Create a UTub first, then you can add this link to it."
SHARE_TARGET_ALL_LOCKED = (
    "All your UTubs are locked. Unlock one, or create a new UTub, to add this link."
)
SHARE_TARGET_LOCKED_NOTICE = "That UTub is locked, so the shared link wasn't added."
SHARE_TARGET_SEARCH_PLACEHOLDER = "Search for UTubs"
SHARE_TARGET_LOGIN_WAITING = "Your shared link is waiting. Log in to add it."

# Strings the share screen TypeScript reads through ``APP_CONFIG.strings``. ``{name}``,
# ``{n}`` and ``{tag}`` are filled in by the client.
SHARE_TARGET_CLIENT_STRINGS: dict[str, str] = {
    "SHARE_TARGET_CHOOSE_UTUB": "Choose a UTub",
    "SHARE_TARGET_SAVE_TO": "Save to {name}",
    "SHARE_TARGET_SAVING": "Saving...",
    "SHARE_TARGET_ADD_DETAILS": "Add a title and tags, then save.",
    "SHARE_TARGET_LOCKED_LABEL": "Locked",
    "SHARE_TARGET_UNAVAILABLE_LABEL": "Unavailable",
    "SHARE_TARGET_MATCH_COUNT": "{n} UTubs match",
    "SHARE_TARGET_NO_MATCHES": "No UTubs match",
    "SHARE_TARGET_SAVED_HEADING": "Saved to {name}",
    "SHARE_TARGET_RESTORED_HEADING": "Restored to {name} from trash",
    "SHARE_TARGET_LOST_TAGS": "{n} of its old tags no longer exist.",
    "SHARE_TARGET_SAVED_INSTRUCTION": "Link saved. Press Done to return.",
    "SHARE_TARGET_CLOSE_HINT": (
        "If this window doesn't close, switch back to your previous app."
    ),
    "SHARE_TARGET_OPEN_IN": "Open in {name}",
    "SHARE_TARGET_RETRY": "Retry",
    "SHARE_TARGET_RETRY_NOTE": "Couldn't save. Check your connection and try again.",
    "SHARE_TARGET_RATE_LIMIT_NOTE": "Too many attempts. Wait a moment, then try again.",
    "SHARE_TARGET_DUPLICATE_NOTE": "That link is already in this UTub.",
    "SHARE_TARGET_REFRESH_FAILED": "Couldn't refresh your UTubs. Try again.",
    "SHARE_TARGET_TAGGING_NOT_ALLOWED": (
        "Tags aren't allowed in this UTub. Save again to add the link without tags."
    ),
    "SHARE_TARGET_TITLE_REQUIRED": "Add a title.",
    "SHARE_TARGET_TAG_LIMIT": "You can add up to {n} tags.",
    "SHARE_TARGET_TAG_ADDED": "Added tag {tag}",
    "SHARE_TARGET_TAG_REMOVED": "Removed tag {tag}",
    "SHARE_TARGET_TAG_DUPLICATE": "{tag} is already added",
    "SHARE_TARGET_TAG_REMOVE_LABEL": "Remove tag {tag}",
}


class SHARE_TARGET_STRS:
    NO_LINK_NOTICE = SHARE_TARGET_NO_LINK_NOTICE
    NO_LINK_SECONDARY = SHARE_TARGET_NO_LINK_SECONDARY
    OPEN_APP = SHARE_TARGET_OPEN_APP
    NO_UTUBS = SHARE_TARGET_NO_UTUBS
    ALL_LOCKED = SHARE_TARGET_ALL_LOCKED
    LOCKED_NOTICE = SHARE_TARGET_LOCKED_NOTICE
    SEARCH_PLACEHOLDER = SHARE_TARGET_SEARCH_PLACEHOLDER
    LOGIN_WAITING = SHARE_TARGET_LOGIN_WAITING
