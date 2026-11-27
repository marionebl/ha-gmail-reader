"""Constants for the Gmail Reader integration."""

DOMAIN = "gmail_reader"

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"

CONF_QUERY = "query"
CONF_POLL_MINUTES = "poll_minutes"

DEFAULT_QUERY = (
    "newer_than:2d (versand OR versendet OR shipped OR zugestellt OR delivered "
    'OR "out for delivery" OR "wird geliefert" OR sendungsverfolgung OR tracking '
    'OR paket OR parcel OR "delivery attempted" OR "will arrive")'
)
DEFAULT_POLL_MINUTES = 10
MIN_POLL_MINUTES = 5

EVENT_MESSAGE = "gmail_reader_message"

MAX_SEEN_IDS = 500
MAX_LIST_RESULTS = 50
MAX_BODY_CHARS = 4000
STORAGE_VERSION = 1

ATTR_ENTRY_ID = "entry_id"
ATTR_MESSAGE_ID = "message_id"
