import datetime as dt
import hashlib
import logging
import sys
import threading
import time

import config
from display.idisplay import IDisplay
from display.inky_display import InkyDisplay
from display.mock_display import MockDisplay
from gcal import fetch_events, get_service
from views import render

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("inky-calendar")

BUTTON_PINS = {
    "A": 5,
    "B": 6,
    "C": 16,
    "D": 24,
}  # Inky Impression 5.7" buttons (BCM numbers)


class State:
    def __init__(self):
        self.current_view = config.DEFAULT_VIEW  # changes only when a button is pressed
        self.force = False
        self.wake = threading.Event()

    def request(self, view):
        log.info("Button -> %s view", view)
        self.current_view = view
        self.force = True
        self.wake.set()


def setup_buttons(state):
    if not config.BUTTONS:
        return []
    try:
        from gpiozero import Button
    except ImportError:
        log.warning("gpiozero not installed - buttons disabled (pip install gpiozero)")
        return []
    buttons = []
    try:
        for label, view in config.BUTTONS.items():
            b = Button(BUTTON_PINS[label], pull_up=True, bounce_time=0.1)
            b.when_pressed = lambda v=view: state.request(v)
            buttons.append(b)  # keep references alive
    except Exception:
        log.exception(
            "GPIO unavailable - buttons disabled (is python3-lgpio installed?)"
        )
        for b in buttons:
            b.close()
        return []
    return buttons


def keyboard_buttons(state):
    """Simulated A/B/C/D buttons: type a letter and press Enter."""

    def loop():
        print("Simulated buttons: type a, b, c or d then Enter")
        for line in sys.stdin:
            view = config.BUTTONS.get(line.strip().upper())
            if view:
                state.request(view)

    threading.Thread(target=loop, daemon=True).start()


def main():
    state = State()
    buttons = []
    display: IDisplay
    if config.DISPLAY_TYPE == "inky":
        display = InkyDisplay()
        buttons = setup_buttons(state)
    else:
        display = MockDisplay()
        keyboard_buttons(state)

    service = get_service()
    size = display.get_resolution()

    events, last_fetch = None, 0.0
    last_hash, last_show = None, float("-inf")
    poll = config.POLL_MINUTES * 60
    while True:
        try:
            now = dt.datetime.now().astimezone()
            mono = time.monotonic()
            if events is None or mono - last_fetch >= poll:
                try:
                    events = fetch_events(service, now)
                    last_fetch = mono
                    log.info("Fetched %d events", len(events))
                except Exception:
                    log.exception("Fetch failed; retrying in a minute")
                    last_fetch = mono - poll + 60

            if events is not None:
                forced, state.force = state.force, False
                view = state.current_view
                img = render(view, events, size, now)
                digest = hashlib.sha256(img.tobytes()).hexdigest()
                due = forced or (mono - last_show >= config.MIN_REFRESH_SECONDS)
                if digest != last_hash and due:
                    log.info("Refreshing display (%s view)", view)
                    display.upload_image(img)
                    last_hash, last_show = digest, time.monotonic()
        except Exception:
            log.exception("Update failed; will retry")

        state.wake.wait(60)
        state.wake.clear()


if __name__ == "__main__":
    main()
