"""Google Calendar access and date helpers."""

import datetime as dt
import logging
import sys
from dataclasses import dataclass

import config

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Event:
    title: str
    start: dt.datetime  # timezone-aware, local time
    end: dt.datetime  # exclusive. All-day events run midnight -> midnight.
    all_day: bool
    cal: str  # calendar display name
    color: str


# ---------------------------------------------------------------------------
# Date helpers
# ---------------------------------------------------------------------------
def day_bounds(day: dt.date):
    """Local midnight at the start and end of `day` (DST-safe)."""
    start = dt.datetime.combine(day, dt.time.min).astimezone()
    end = dt.datetime.combine(day + dt.timedelta(days=1), dt.time.min).astimezone()
    return start, end


def week_start(day: dt.date) -> dt.date:
    first = 0 if config.WEEK_STARTS_ON.lower() == "monday" else 6  # Mon=0 ... Sun=6
    return day - dt.timedelta(days=(day.weekday() - first) % 7)


def month_grid(day: dt.date):
    """Weeks (lists of 7 dates) covering the month that contains `day`."""
    first = day.replace(day=1)
    last = (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(
        days=1
    )
    weeks, d = [], week_start(first)
    while d <= last:
        weeks.append([d + dt.timedelta(days=i) for i in range(7)])
        d += dt.timedelta(days=7)
    return weeks


def events_on(events, day: dt.date):
    """Events overlapping `day`: all-day first, then by start time."""
    s, e = day_bounds(day)
    out = [ev for ev in events if ev.start < e and ev.end > s]
    out.sort(key=lambda ev: (not ev.all_day, ev.start, ev.cal, ev.title))
    return out


# ---------------------------------------------------------------------------
# Google API
# ---------------------------------------------------------------------------
def get_service(interactive=False):
    from googleapiclient.discovery import build

    if config.SERVICE_ACCOUNT_FILE.exists():
        from google.oauth2 import service_account

        creds = service_account.Credentials.from_service_account_file(
            str(config.SERVICE_ACCOUNT_FILE), scopes=config.SCOPES
        )
        return build("calendar", "v3", credentials=creds, cache_discovery=False)

    log.warning("No service-account.json found - falling back to OAuth")
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds = None
    if config.TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(
            str(config.TOKEN_FILE), config.SCOPES
        )
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        elif interactive:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(config.CREDENTIALS_FILE), config.SCOPES
            )
            creds = flow.run_local_server(port=0)
        else:
            sys.exit(
                "Not authorised. Add service-account.json, or run with --auth on a machine with a browser."
            )
        config.TOKEN_FILE.write_text(creds.to_json())
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def _parse_dt(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone()


def _parse_event(item, cal):
    if item.get("status") == "cancelled":
        return None
    if config.HIDE_DECLINED:
        for a in item.get("attendees", []):
            if a.get("self") and a.get("responseStatus") == "declined":
                return None
    title = item.get("summary") or "(no title)"
    s, e = item["start"], item["end"]
    if "date" in s:
        start = dt.datetime.combine(
            dt.date.fromisoformat(s["date"]), dt.time.min
        ).astimezone()
        end = dt.datetime.combine(
            dt.date.fromisoformat(e["date"]), dt.time.min
        ).astimezone()
        all_day = True
    else:
        start, end = _parse_dt(s["dateTime"]), _parse_dt(e["dateTime"])
        all_day = False
        if end <= start:  # reminders etc: give them a sliver of length
            end = start + dt.timedelta(minutes=1)
    return Event(title, start, end, all_day, cal["name"], cal["color"])


_cache: dict[str, list[Event]] = {}


def fetch_events(service, now):
    """Everything needed by every view: from the first day of this month's grid
    to whichever is later: the end of the grid or LIST_DAYS from now."""
    today = now.date()
    grid = month_grid(today)
    first_day = min(grid[0][0], week_start(today))
    last_day = max(grid[-1][-1], today + dt.timedelta(days=config.LIST_DAYS))
    time_min = day_bounds(first_day)[0].isoformat()
    time_max = day_bounds(last_day + dt.timedelta(days=1))[0].isoformat()

    events = []
    for cal in config.CALENDARS:
        try:
            found, token = [], None
            while True:
                resp = (
                    service.events()
                    .list(
                        calendarId=cal["id"],
                        timeMin=time_min,
                        timeMax=time_max,
                        singleEvents=True,
                        orderBy="startTime",
                        maxResults=250,
                        pageToken=token,
                    )
                    .execute()
                )
                for item in resp.get("items", []):
                    ev = _parse_event(item, cal)
                    if ev:
                        found.append(ev)
                token = resp.get("nextPageToken")
                if not token:
                    break
            _cache[cal["id"]] = found
        except Exception as exc:  # one bad calendar shouldn't blank the display
            log.error("Could not read %s (%s); using last good data", cal["id"], exc)
        events.extend(_cache.get(cal["id"], []))
    return events
