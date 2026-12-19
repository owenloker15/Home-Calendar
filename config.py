from enum import Enum
from pathlib import Path

BASE = Path(__file__).resolve().parent

DISPLAY_TYPE = "inky"

# Day view: shown hours (expands automatically if an event falls outside)
DAY_START_HOUR = 8
DAY_END_HOUR = 20

# --- Google auth -------------------------------------------------------------
SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]
SERVICE_ACCOUNT_FILE = BASE / "service-account.json"  # preferred (no login, no expiry)
TOKEN_FILE = BASE / "token.json"  # OAuth fallback
CREDENTIALS_FILE = BASE / "credentials.json"  # OAuth fallback

# --- Calendars ---------------------------------------------------------------
# One entry per person/calendar. Each must be shared with the service account
# (or with the Google account you OAuth as).
#   color: blue, green, orange, yellow, black   (red is reserved for "today")
CALENDARS = [
    {"id": "owenloker15@gmail.com", "name": "Owen", "color": "orange"},
    {"id": "carolinet826@gmail.com", "name": "Caroline", "color": "green"},
]


# --- Views ---------------------------------------------------------------
class View(Enum):
    HOME = 1
    DAY = 2
    WEEK = 3
    MONTH = 4


DEFAULT_VIEW = View.HOME

# Inky Impression buttons -> view. Set to {} to disable buttons.
BUTTONS = {"A": View.HOME, "B": View.DAY, "C": View.WEEK, "D": View.MONTH}

# --- Behavior ---------------------------------------------------------------
POLL_MINUTES = 5  # how often to ask Google for changes
MIN_REFRESH_SECONDS = (
    180  # never redraw the panel more often than this (button presses excepted)
)
LIST_DAYS = 14  # how far ahead the home/list agenda looks
USE_24H = False
WEEK_MODE = "rolling"  # "rolling" = today + next 6 days, "calendar" = the calendar week
WEEK_STARTS_ON = "sunday"  # used by calendar week + month grid; or "monday"
HIDE_DECLINED = True
