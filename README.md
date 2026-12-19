# Household Calendar for the Inky Impression

A Skylight-style family calendar for the Pimoroni Inky Impression 5.7" (600×448, 7 colours).
It pulls events from several Google calendars (one colour per person), shows them in one of
five views, and lets you switch views with the four buttons on the display.

| View  | What it shows                                                     |
| ----- | ----------------------------------------------------------------- |
| home  | Big date, mini month with event dots, and today's/upcoming agenda |
| list  | Full-screen two-column agenda                                     |
| day   | Hourly timeline, one column per person, red "now" line            |
| week  | Next 7 days (or the calendar week) in seven columns               |
| month | Month grid with event lines and "+N more"                         |

## Project layout

```
main.py              refresh loop, button handling
config.py            all settings
gcal.py              Google Calendar access, Event type, date helpers
views.py             drawing code for every view
display/
  idisplay.py        IDisplay interface (get_resolution, upload_image)
  inky_display.py    real Inky Impression
  mock_display.py    fake display for testing on a normal computer
```

## How it works

1. `main.py` creates a display (real or mock, set by `DISPLAY_TYPE`) and starts listening for
   button presses.
2. Every `POLL_MINUTES` it fetches events from every calendar in `CALENDARS`.
3. Every minute (or immediately after a button press) it renders the current view to an image
   and hashes it.
4. The panel is only redrawn if the image differs from what's on screen. A redraw takes about
   30 seconds on a 7-colour panel and frequent redraws wear e-ink, so redraws are limited to one
   per `MIN_REFRESH_SECONDS`. Button presses skip that limit.
5. If a Google fetch fails, the last good data stays on screen and it retries after a minute.

Redraws happen when an event is added, edited or removed, when an event finishes (the agenda
views hide finished events), at midnight, and when you change view.

### Buttons

The four Inky buttons switch views. By default A = home, B = day, C = week, D = month
(change this in `BUTTONS`). The display starts on `DEFAULT_VIEW` and stays on whichever view
you last chose; nothing rotates or reverts automatically.

Button presses arrive on a background thread (gpiozero's). That thread only records the new
view and wakes the main loop, which does the rendering and drawing. If you press buttons during
a redraw, the last press wins and is drawn as soon as the current redraw finishes.

## Google setup (service account)

A service account needs no login, no consent screen and its credentials don't expire, which suits
a headless Pi.

1. Go to https://console.cloud.google.com, create a project and enable the **Google Calendar API**.
2. **IAM & Admin → Service Accounts**: create one (no roles needed).
3. Open it → **Keys → Add key → Create new key → JSON**. Save the file next to `main.py` as
   `service-account.json`. Keep it private.
4. Copy the service account's email address (`name@project.iam.gserviceaccount.com`).
5. In Google Calendar (web), for **each** calendar you want shown: Settings → that calendar →
   **Share with specific people** → add the service account email with **See all event details**.
6. Put each calendar in `CALENDARS` in `config.py`, using the person's email address as the `id`.

`gcal.py` can also fall back to a normal OAuth login (`credentials.json` / `token.json`), but
Google expires OAuth tokens after 7 days unless the app is published, and publishing asks for
homepage/privacy/terms pages. The service account avoids all that.

## Configuration (`config.py`)

| Setting                           | Meaning                                                                                                                           |
| --------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `DISPLAY_TYPE`                    | `"inky"` for the real panel, `"mock"` to test on a normal computer                                                                |
| `CALENDARS`                       | List of `{"id": email, "name": label, "color": colour}`. Colours: blue, green, orange, yellow, black. Red is reserved for "today" |
| `DEFAULT_VIEW`                    | View shown at startup: `home`, `list`, `day`, `week`, `month`                                                                     |
| `BUTTONS`                         | Map of Inky button (`A`–`D`) to view. `{}` disables buttons                                                                       |
| `POLL_MINUTES`                    | How often to ask Google for changes (default 5)                                                                                   |
| `MIN_REFRESH_SECONDS`             | Minimum gap between panel redraws, button presses excepted (default 180)                                                          |
| `LIST_DAYS`                       | How many days ahead the home/list agenda looks (default 14)                                                                       |
| `USE_24H`                         | 24-hour times                                                                                                                     |
| `WEEK_MODE`                       | `"rolling"` = today + next 6 days, `"calendar"` = the calendar week                                                               |
| `WEEK_STARTS_ON`                  | `"sunday"` or `"monday"` (calendar week and month grid)                                                                           |
| `HIDE_DECLINED`                   | Hide events you've declined                                                                                                       |
| `DAY_START_HOUR` / `DAY_END_HOUR` | Hours shown in the day view; it expands if an event falls outside                                                                 |

## Testing on a normal computer

Set `DISPLAY_TYPE = "mock"` in `config.py`, then:

```
python3 -m venv venv && source venv/bin/activate
pip install pillow font-fredoka-one font-hanken-grotesk google-api-python-client google-auth-httplib2 google-auth-oauthlib
python main.py
```

`MockDisplay` writes each redraw to a PNG (the path is printed in the console), recoloured to
look like the real ink, which is darker and more muted than a screen. Type `a`, `b`, `c` or `d`
and press Enter in the terminal to act as the physical buttons.

You still need a working Google setup (see above) because the mock display uses real calendar
data.

## Running on the Raspberry Pi

1. Enable SPI and I2C: `sudo raspi-config` → Interface Options.
   Then install the GPIO backend the buttons need: `sudo apt install python3-lgpio`.
2. Copy the project to the Pi (e.g. `~/inky-calendar`), including `service-account.json`.
3. Install:
   ```
   cd ~/inky-calendar
   python3 -m venv venv --system-site-packages     # must be able to see python3-lgpio
   venv/bin/pip install -r requirements.txt
   ```
   Requirements: `pillow`, `font-fredoka-one`, `font-hanken-grotesk`, `google-api-python-client`,
   `google-auth-httplib2`, `google-auth-oauthlib`, `inky[rpi]`, `gpiozero`.
4. Set `DISPLAY_TYPE = "inky"` in `config.py`, then test with `venv/bin/python main.py`.

### Start on boot

Create `/etc/systemd/system/inky-calendar.service`:

```ini
[Unit]
Description=Inky Impression household calendar
After=network-online.target
Wants=network-online.target

[Service]
User=pi
WorkingDirectory=/home/pi/inky-calendar
ExecStart=/home/pi/inky-calendar/venv/bin/python main.py
Restart=always
RestartSec=30

[Install]
WantedBy=multi-user.target
```

Adjust `User` and the paths, then:

```
sudo systemctl daemon-reload
sudo systemctl enable --now inky-calendar
journalctl -u inky-calendar -f      # watch the logs
```

## Adding another display type

Subclass `IDisplay` in `display/`, implement `get_resolution()` and `upload_image(img)`, and
choose it in `main()`. `upload_image` receives an RGB image exactly the size of
`get_resolution()`, drawn with pure palette colours (so the Inky library doesn't need to dither).

## Troubleshooting

| Problem                                                                                           | Fix                                                                                                                          |
| ------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `No EEPROM detected`                                                                              | No Inky is connected (or SPI/I2C is off). On a normal computer use `DISPLAY_TYPE = "mock"`                                   |
| A calendar never shows up                                                                         | It isn't shared with the service account, or `id` isn't the exact email address. The log says `Could not read <id>`          |
| Nothing updates after a few days (OAuth only)                                                     | Token expired. Use a service account                                                                                         |
| `PinFactoryFallback ... No module named 'lgpio'`, then `OSError: [Errno 22]` on `/sys/class/gpio` | gpiozero has no working GPIO backend. `sudo apt install python3-lgpio`, then recreate the venv with `--system-site-packages` |
| Buttons do nothing                                                                                | `gpiozero` not installed, or `DISPLAY_TYPE` isn't `"inky"`                                                                   |
| Plain-looking fonts                                                                               | Install `font-fredoka-one` and `font-hanken-grotesk` (it falls back to DejaVu)                                               |
| Display is stale                                                                                  | Check `journalctl`; a failed fetch keeps old data and retries after a minute                                                 |
