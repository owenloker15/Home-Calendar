"""Drawing code for the household calendar. Designed on a 600x448 canvas
(Inky Impression 5.7"); everything scales with the panel size."""

import datetime as dt

from PIL import Image, ImageDraw, ImageFont

import config
from gcal import day_bounds, events_on, month_grid, week_start

# ---------------------------------------------------------------------------
# Colours. Pure palette colours so the Inky library never has to dither them.
# ---------------------------------------------------------------------------
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
PALETTE = {
    "black": BLACK,
    "white": WHITE,
    "green": (0, 255, 0),
    "blue": (0, 0, 255),
    "red": (255, 0, 0),
    "yellow": (255, 255, 0),
    "orange": (255, 140, 0),
}
# Roughly what the ink really looks like on the panel (used for previews only).
INK = {
    "black": (57, 48, 57),
    "white": (255, 255, 255),
    "green": (58, 91, 70),
    "blue": (61, 59, 85),
    "red": (156, 72, 75),
    "yellow": (208, 190, 71),
    "orange": (177, 106, 73),
}
ON_COLOR = {
    "black": WHITE,
    "blue": WHITE,
    "green": WHITE,
    "red": WHITE,
    "yellow": BLACK,
    "orange": BLACK,
}
RED = PALETTE["red"]


def col(name):
    return PALETTE[name]


def on(name):
    return ON_COLOR.get(name, WHITE)


def simulate_panel(img):
    """Snap an image to the 7 ink colours and recolour them to look like the real panel."""
    names = list(PALETTE)
    pal = Image.new("P", (1, 1))
    pal.putpalette(
        sum((list(PALETTE[n]) for n in names), []) + [0] * (768 - 3 * len(names))
    )
    q = img.convert("RGB").quantize(palette=pal, dither=Image.Dither.NONE)
    q.putpalette(sum((list(INK[n]) for n in names), []) + [0] * (768 - 3 * len(names)))
    return q.convert("RGB")


# ---------------------------------------------------------------------------
# Fonts: Fredoka One (rounded, friendly) for titles, Hanken Grotesk for text.
# Falls back to DejaVu if the pip font packages aren't installed.
# ---------------------------------------------------------------------------
def _pip_fonts():
    files = {}
    try:
        from font_fredoka_one import FredokaOne

        files["title"] = FredokaOne
    except ImportError:
        pass
    try:
        from font_hanken_grotesk import (
            HankenGroteskBold,
            HankenGroteskMedium,
            HankenGroteskSemiBold,
        )

        files.update(
            bold=HankenGroteskBold, semi=HankenGroteskSemiBold, med=HankenGroteskMedium
        )
    except ImportError:
        pass
    return files


_FILES = _pip_fonts()
_DEJAVU = {
    "title": "DejaVuSans-Bold.ttf",
    "bold": "DejaVuSans-Bold.ttf",
    "semi": "DejaVuSans-Bold.ttf",
    "med": "DejaVuSans.ttf",
}
_font_cache = {}


def get_font(kind, size):
    key = (kind, size)
    if key not in _font_cache:
        font = None
        for path in (
            _FILES.get(kind),
            "/usr/share/fonts/truetype/dejavu/" + _DEJAVU[kind],
            _DEJAVU[kind],
        ):
            if not path:
                continue
            try:
                font = ImageFont.truetype(str(path), size)
                break
            except OSError:
                continue
        _font_cache[key] = font or ImageFont.load_default(size=size)
    return _font_cache[key]


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------
def fmt_time(t):
    if config.USE_24H:
        return f"{t:%H:%M}"
    h = t.hour % 12 or 12
    suffix = "a" if t.hour < 12 else "p"
    return f"{h}{suffix}" if t.minute == 0 else f"{h}:{t.minute:02d}{suffix}"


def fmt_hour(h):
    if config.USE_24H:
        return f"{h % 24:02d}"
    return f"{(h % 12) or 12}{'a' if h % 24 < 12 else 'p'}"


def day_label(day, today):
    if day == today:
        return "Today"
    if day == today + dt.timedelta(days=1):
        return "Tomorrow"
    return f"{day:%a}, {day:%b} {day.day}"


def weekday_names():
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    shift = 0 if config.WEEK_STARTS_ON.lower() == "monday" else 6
    return names[shift:] + names[:shift]


# ---------------------------------------------------------------------------
# Canvas helper
# ---------------------------------------------------------------------------
class Canvas:
    def __init__(self, size):
        self.W, self.H = size
        self.s = min(self.W / 600, self.H / 448)
        self.img = Image.new("RGB", size, WHITE)
        self.d = ImageDraw.Draw(self.img)
        self.d.fontmode = "1"  # no anti-aliasing: crisp text on a 7-colour panel

    def px(self, v):
        return max(1, round(v * self.s))

    def font(self, kind, size):
        return get_font(kind, self.px(size))

    def tw(self, text, font):
        return self.d.textlength(text, font=font)

    def text(self, xy, text, font, fill=BLACK, anchor="la"):
        self.d.text(xy, text, font=font, fill=fill, anchor=anchor)

    def line(self, p0, p1, fill=BLACK, width=1):
        self.d.line([p0, p1], fill=fill, width=width)

    def pill(self, box, fill, r=None):
        x0, y0, x1, y1 = (int(round(v)) for v in box)
        r = self.px(5) if r is None else r
        r = max(0, min(r, (y1 - y0) // 2, (x1 - x0) // 2))
        self.d.rounded_rectangle((x0, y0, x1, y1), radius=r, fill=fill)

    def dotted_h(self, x0, x1, y):
        step = self.px(6)
        x = int(x0)
        while x < x1:
            self.d.line([(x, y), (min(x + self.px(2), x1), y)], fill=BLACK)
            x += step

    def fit(self, text, font, max_w):
        if self.tw(text, font) <= max_w:
            return text
        while text and self.tw(text + "…", font) > max_w:
            text = text[:-1]
        return text.rstrip() + "…"

    def wrap(self, text, font, max_w, max_lines):
        """Word-wrap into at most max_lines lines, ellipsising whatever doesn't fit."""
        lines, cur = [], ""
        for word in text.split():
            trial = f"{cur} {word}".strip()
            if self.tw(trial, font) <= max_w:
                cur = trial
                continue
            if cur:
                lines.append(cur)
                cur = ""
            while self.tw(word, font) > max_w and len(word) > 1:  # very long word
                n = len(word)
                while n > 1 and self.tw(word[:n], font) > max_w:
                    n -= 1
                lines.append(word[:n])
                word = word[n:]
            cur = word
        if cur:
            lines.append(cur)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            last = lines[-1]
            while last and self.tw(last + "…", font) > max_w:
                last = last[:-1]
            lines[-1] = last.rstrip() + "…"
        return lines or [""]


# ---------------------------------------------------------------------------
# Shared pieces
# ---------------------------------------------------------------------------
def draw_legend(c, right, cy):
    f = c.font("semi", 12)
    h = c.px(21)
    x = right
    for cal in reversed(config.CALENDARS):
        w = int(c.tw(cal["name"], f)) + c.px(18)
        x -= w
        c.pill((x, cy - h // 2, x + w, cy + h // 2), col(cal["color"]), r=h // 2)
        c.text((x + w / 2, cy), cal["name"], f, on(cal["color"]), "mm")
        x -= c.px(6)


def header(c, title, legend=True):
    """Title on the left, who's-who pills on the right. Returns y where content starts."""
    pad = c.px(14)
    c.text((pad, c.px(26)), title, c.font("title", 26), BLACK, "lm")
    if legend:
        draw_legend(c, c.W - pad, c.px(26))
    return c.px(52)


def draw_event_row(c, x, y, w, ev, day, rh):
    """Agenda row: all-day = full-width colour pill, timed = colour time-chip + title."""
    cy = y + rh / 2
    if ev.all_day:
        f = c.font("bold", 14)
        c.pill((x, y + 2, x + w, y + rh - 2), col(ev.color), r=c.px(6))
        c.text(
            (x + c.px(9), cy), c.fit(ev.title, f, w - c.px(18)), f, on(ev.color), "lm"
        )
        return
    f_t, f_n = c.font("semi", 12), c.font("med", 14)
    chip = c.px(46)
    t = max(ev.start, day_bounds(day)[0])
    c.pill((x, y + 3, x + chip, y + rh - 3), col(ev.color), r=c.px(5))
    c.text((x + chip / 2, cy), fmt_time(t), f_t, on(ev.color), "mm")
    c.text(
        (x + chip + c.px(8), cy),
        c.fit(ev.title, f_n, w - chip - c.px(8)),
        f_n,
        BLACK,
        "lm",
    )


def agenda_groups(events, now, days):
    today = now.date()
    out = []
    for i in range(days):
        day = today + dt.timedelta(days=i)
        evs = [e for e in events_on(events, day) if e.all_day or e.end > now]
        if evs or i == 0:
            out.append((day, evs))
    return out


def draw_agenda(c, rect, groups, now, columns=1):
    x0, y0, x1, y1 = rect
    gap = c.px(22)
    cw = (x1 - x0 - gap * (columns - 1)) / columns
    f_day, f_empty, f_more = c.font("title", 16), c.font("med", 13), c.font("semi", 12)
    dh, rh = c.px(27), c.px(26)
    today = now.date()
    total = sum(len(e) for _, e in groups)
    shown, col_i, y, overflow = 0, 0, y0, False

    def bottom():
        return y1 - (c.px(16) if col_i == columns - 1 else 0)

    for day, evs in groups:
        items, i = (evs or [None]), 0
        while i < len(items):
            if y + dh + rh > bottom():
                col_i += 1
                y = y0
                if col_i >= columns:
                    overflow = True
                    break
            x = x0 + col_i * (cw + gap)
            label = day_label(day, today) + ("" if i == 0 else " (cont.)")
            c.text((x, y + dh / 2), label, f_day, RED if day == today else BLACK, "lm")
            y += dh
            while i < len(items) and y + rh <= bottom():
                if items[i] is None:
                    c.text((x, y + rh / 2), "Nothing planned", f_empty, BLACK, "lm")
                else:
                    draw_event_row(c, x, y, cw, items[i], day, rh)
                    shown += 1
                y += rh
                i += 1
        if overflow:
            break
        y += c.px(8)

    for k in range(1, columns):  # dotted column dividers
        xx = int(x0 + k * (cw + gap) - gap / 2)
        for yy in range(int(y0), int(y1), c.px(5)):
            c.d.point((xx, yy), fill=BLACK)
    if overflow and total > shown:
        c.text((x1, y1), f"+{total - shown} more", f_more, BLACK, "rb")


def draw_mini_month(c, x, y, w, events, today):
    grid = month_grid(today)
    cw, rh = w / 7, c.px(27)
    f_h, f_n = c.font("semi", 10), c.font("semi", 12)
    for i, name in enumerate(weekday_names()):
        c.text((x + cw * i + cw / 2, y), name[0], f_h, BLACK, "mt")
    y += c.px(17)
    for r, week in enumerate(grid):
        for i, day in enumerate(week):
            if day.month != today.month:
                continue
            cx, cy = x + cw * i + cw / 2, y + r * rh + c.px(9)
            fill = BLACK
            if day == today:
                rad = c.px(10)
                c.d.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=RED)
                fill = WHITE
            c.text((cx, cy), str(day.day), f_n, fill, "mm")
            colors = sorted({e.color for e in events_on(events, day)})[:3]
            for k, name in enumerate(colors):
                dx = cx + (k - (len(colors) - 1) / 2) * c.px(6)
                dy = cy + c.px(13)
                rr = c.px(2)
                c.d.ellipse((dx - rr, dy - rr, dx + rr, dy + rr), fill=col(name))
    return y + len(grid) * rh


# ---------------------------------------------------------------------------
# HOME: big date + mini month on the left, today's agenda on the right
# ---------------------------------------------------------------------------
def view_home(events, size, now):
    c = Canvas(size)
    pad, today = c.px(14), now.date()
    left_w = c.px(200)

    c.text((pad, pad + c.px(18)), f"{today:%A}", c.font("title", 21), RED, "ls")
    c.text(
        (pad - c.px(2), pad + c.px(100)),
        str(today.day),
        c.font("title", 92),
        BLACK,
        "ls",
    )
    c.text((pad, pad + c.px(124)), f"{today:%B %Y}", c.font("title", 17), BLACK, "ls")

    grid_h = c.px(17) + len(month_grid(today)) * c.px(27)
    draw_mini_month(c, pad, c.H - pad - grid_h, left_w - 2 * pad, events, today)

    c.d.line([(left_w, pad), (left_w, c.H - pad)], fill=BLACK, width=max(2, c.px(2)))
    draw_legend(c, c.W - pad, pad + c.px(11))
    rect = (left_w + pad, pad + c.px(34), c.W - pad, c.H - pad)
    draw_agenda(c, rect, agenda_groups(events, now, config.LIST_DAYS), now, columns=1)
    return c.img


# ---------------------------------------------------------------------------
# LIST: full-screen agenda, two columns
# ---------------------------------------------------------------------------
def view_list(events, size, now):
    c = Canvas(size)
    pad = c.px(14)
    top = header(c, "Coming up")
    draw_agenda(
        c,
        (pad, top, c.W - pad, c.H - pad),
        agenda_groups(events, now, config.LIST_DAYS),
        now,
        columns=2,
    )
    return c.img


# ---------------------------------------------------------------------------
# DAY: hourly timeline, one column per person
# ---------------------------------------------------------------------------
def _pack(blocks):
    """Assign side-by-side lanes to overlapping blocks (each has top/bottom)."""
    blocks.sort(key=lambda b: (b["top"], b["bottom"]))
    cluster, lanes, cluster_end = [], [], -1e9
    for b in blocks + [None]:
        if b is None or (cluster and b["top"] >= cluster_end):
            for cb in cluster:
                cb["n"] = len(lanes)
            cluster, lanes, cluster_end = [], [], -1e9
            if b is None:
                break
        for i, end in enumerate(lanes):
            if end <= b["top"]:
                lanes[i], b["lane"] = b["bottom"], i
                break
        else:
            lanes.append(b["bottom"])
            b["lane"] = len(lanes) - 1
        cluster.append(b)
        cluster_end = max(cluster_end, b["bottom"])


def _hour_float(t, day_e):
    return 24.0 if t >= day_e else t.hour + t.minute / 60


def view_day(events, size, now):
    c = Canvas(size)
    pad, today = c.px(14), now.date()
    header(c, f"{today:%A, %b} {today.day}", legend=False)
    cals = config.CALENDARS
    n = len(cals)
    gutter = c.px(34)
    gx0 = pad + gutter
    cw = (c.W - pad - gx0) / n
    day_s, day_e = day_bounds(today)
    todays = events_on(events, today)

    # person headers
    y = c.px(52)
    f_h = c.font("semi", 12)
    hh = c.px(21)
    for i, cal in enumerate(cals):
        x0 = gx0 + cw * i
        c.pill(
            (x0 + c.px(3), y, x0 + cw - c.px(3), y + hh), col(cal["color"]), r=hh // 2
        )
        c.text((x0 + cw / 2, y + hh / 2), cal["name"], f_h, on(cal["color"]), "mm")
    y += hh + c.px(6)

    # all-day strip
    row = c.px(20)
    f_ad = c.font("bold", 12)
    per_cal = {
        cal["name"]: [e for e in todays if e.all_day and e.cal == cal["name"]]
        for cal in cals
    }
    most = max((len(v) for v in per_cal.values()), default=0)
    for i, cal in enumerate(cals):
        for k, ev in enumerate(per_cal[cal["name"]]):
            x0, yy = gx0 + cw * i, y + k * (row + c.px(2))
            c.pill(
                (x0 + c.px(3), yy, x0 + cw - c.px(3), yy + row),
                col(ev.color),
                r=c.px(5),
            )
            c.text(
                (x0 + c.px(8), yy + row / 2),
                c.fit(ev.title, f_ad, cw - c.px(16)),
                f_ad,
                on(ev.color),
                "lm",
            )
    if most:
        y += most * (row + c.px(2)) + c.px(4)

    # hour range
    timed = [e for e in todays if not e.all_day]
    sh, eh = config.DAY_START_HOUR, config.DAY_END_HOUR
    for e in timed:
        s, en = max(e.start, day_s), min(e.end, day_e)
        sh = min(sh, int(_hour_float(s, day_e)))
        eh = max(eh, int(-(-_hour_float(en, day_e) // 1)))
    sh, eh = max(0, sh), min(24, eh)
    bottom = c.H - pad
    pph = (bottom - y) / (eh - sh)

    f_hr = c.font("semi", 10)
    for h in range(sh, eh + 1):
        yy = int(y + (h - sh) * pph)
        c.dotted_h(gx0, c.W - pad, yy)
        c.text((gx0 - c.px(5), yy), fmt_hour(h), f_hr, BLACK, "rm")
    for i in range(n + 1):
        xx = int(gx0 + cw * i)
        c.line((xx, y), (xx, bottom), BLACK, 1)

    # event blocks
    f_t, f_n = c.font("semi", 11), c.font("bold", 12)
    lh = c.px(14)
    for i, cal in enumerate(cals):
        blocks = []
        for e in (e for e in timed if e.cal == cal["name"]):
            s, en = max(e.start, day_s), min(e.end, day_e)
            top = y + (_hour_float(s, day_e) - sh) * pph
            bot = y + (_hour_float(en, day_e) - sh) * pph
            blocks.append({"ev": e, "top": top, "bottom": max(bot, top + c.px(20))})
        _pack(blocks)
        for b in blocks:
            e = b["ev"]
            lane_w = (cw - c.px(6)) / b["n"]
            x0 = gx0 + c.px(3) + cw * i + lane_w * b["lane"]
            x1 = x0 + lane_w - c.px(2)
            c.pill((x0, b["top"], x1, b["bottom"] - c.px(1)), col(e.color), r=c.px(5))
            h = b["bottom"] - b["top"]
            tx, tw_ = x0 + c.px(5), x1 - x0 - c.px(8)
            lines_avail = int((h - c.px(4)) // lh)
            ty = b["top"] + c.px(3)
            if lines_avail >= 3:
                c.text(
                    (tx, ty),
                    c.fit(f"{fmt_time(e.start)}–{fmt_time(e.end)}", f_t, tw_),
                    f_t,
                    on(e.color),
                )
                ty += lh
                lines_avail -= 1
            if lines_avail >= 1:
                for ln in c.wrap(e.title, f_n, tw_, lines_avail):
                    c.text((tx, ty), ln, f_n, on(e.color))
                    ty += lh

    # "now" marker
    if day_s <= now < day_e and sh <= now.hour + now.minute / 60 <= eh:
        yy = int(y + (now.hour + now.minute / 60 - sh) * pph)
        c.line((gx0 - c.px(4), yy), (c.W - pad, yy), RED, max(2, c.px(2)))
        r = c.px(4)
        c.d.ellipse((gx0 - c.px(4) - r, yy - r, gx0 - c.px(4) + r, yy + r), fill=RED)
    return c.img


# ---------------------------------------------------------------------------
# WEEK: seven columns
# ---------------------------------------------------------------------------
def _draw_week_column(c, x, y0, w, bottom, evs, day):
    f_t, f_n, f_b = c.font("semi", 11), c.font("med", 12), c.font("bold", 12)
    lh, gap = c.px(13), c.px(3)
    day_s = day_bounds(day)[0]
    text_w = w - c.px(8) - c.px(7)
    pill_w = w - c.px(8) - c.px(10)

    def layout(style):
        items = []
        for ev in evs:
            if ev.all_day:
                lines = c.wrap(ev.title, f_b, pill_w, 1 if style == "tiny" else 2)
                items.append((ev, None, lines, lh * len(lines) + c.px(6)))
                continue
            t = fmt_time(max(ev.start, day_s))
            if style == "full":
                lines = c.wrap(ev.title, f_n, text_w, 2)
                items.append((ev, t, lines, lh * (len(lines) + 1) + c.px(5)))
            else:
                lines = c.wrap(
                    f"{t} {ev.title}", f_n, text_w, 2 if style == "compact" else 1
                )
                items.append((ev, None, lines, lh * len(lines) + c.px(5)))
        return items

    avail = bottom - y0
    for style in ("full", "compact", "tiny"):
        items = layout(style)
        if sum(h + gap for *_, h in items) <= avail:
            break

    y, shown = y0, 0
    for k, (ev, t, lines, h) in enumerate(items):
        if y + h > bottom - (lh if k < len(items) - 1 else 0):
            break
        if ev.all_day:
            c.pill(
                (x + c.px(3), y, x + w - c.px(3), y + h - c.px(2)),
                col(ev.color),
                r=c.px(5),
            )
            for j, ln in enumerate(lines):
                c.text((x + c.px(8), y + c.px(3) + lh * j), ln, f_b, on(ev.color))
        else:
            c.pill((x + c.px(4), y, x + c.px(7), y + h - c.px(3)), col(ev.color), r=1)
            tx, ty = x + c.px(11), y + c.px(1)
            if t:
                c.text((tx, ty), t, f_t, BLACK)
                ty += lh
            for ln in lines:
                c.text((tx, ty), ln, f_n, BLACK)
                ty += lh
        y += h + gap
        shown += 1
    if shown < len(items):
        c.text((x + w / 2, bottom), f"+{len(items) - shown} more", f_t, BLACK, "mb")


def view_week(events, size, now):
    c = Canvas(size)
    pad, today = c.px(14), now.date()
    start = today if config.WEEK_MODE == "rolling" else week_start(today)
    days = [start + dt.timedelta(days=i) for i in range(7)]
    a, b = days[0], days[-1]
    title = (
        f"{a:%b} {a.day} – {b.day}"
        if a.month == b.month
        else f"{a:%b} {a.day} – {b:%b} {b.day}"
    )
    top = header(c, title)
    cw = (c.W - 2 * pad) / 7
    body_top, bottom = top + c.px(46), c.H - pad
    f_dow, f_num = c.font("semi", 11), c.font("title", 18)

    for i, day in enumerate(days):
        cx = pad + cw * i + cw / 2
        c.text(
            (cx, top + c.px(3)),
            f"{day:%a}".upper(),
            f_dow,
            RED if day == today else BLACK,
            "mt",
        )
        ncy, fill = top + c.px(30), BLACK
        if day == today:
            r = c.px(13)
            c.d.ellipse((cx - r, ncy - r, cx + r, ncy + r), fill=RED)
            fill = WHITE
        c.text((cx, ncy), str(day.day), f_num, fill, "mm")

    c.line((pad, body_top), (c.W - pad, body_top), BLACK, max(2, c.px(2)))
    for i in range(1, 7):
        xx = int(pad + cw * i)
        c.line((xx, body_top), (xx, bottom), BLACK, 1)
    for i, day in enumerate(days):
        _draw_week_column(
            c, pad + cw * i, body_top + c.px(5), cw, bottom, events_on(events, day), day
        )
    return c.img


# ---------------------------------------------------------------------------
# MONTH
# ---------------------------------------------------------------------------
def view_month(events, size, now):
    c = Canvas(size)
    pad, today = c.px(14), now.date()
    grid = month_grid(today)
    top = header(c, f"{today:%B %Y}")
    cw = (c.W - 2 * pad) / 7
    f_dow, f_num = c.font("semi", 11), c.font("title", 13)
    f_ev, f_evb = c.font("med", 11), c.font("bold", 11)

    for i, name in enumerate(weekday_names()):
        c.text((pad + cw * i + cw / 2, top - c.px(2)), name.upper(), f_dow, BLACK, "mt")
    gy0 = top + c.px(15)
    rh = (c.H - pad - gy0) / len(grid)
    num_h, line_h = c.px(22), c.px(13)

    for r in range(len(grid) + 1):
        yy = int(gy0 + r * rh)
        c.line((pad, yy), (c.W - pad, yy), BLACK, 1)
    for i in range(8):
        xx = int(pad + cw * i)
        c.line((xx, gy0), (xx, int(gy0 + rh * len(grid))), BLACK, 1)

    for r, week in enumerate(grid):
        for i, day in enumerate(week):
            x, y = pad + cw * i, gy0 + r * rh
            in_month = day.month == today.month
            if not in_month:  # dotted texture = "not this month"
                for yy in range(int(y) + c.px(3), int(y + rh) - 1, c.px(4)):
                    for xx in range(int(x) + c.px(3), int(x + cw) - 1, c.px(4)):
                        c.d.point((xx, yy), fill=BLACK)
            ncx, ncy = x + c.px(13), y + c.px(11)
            if day == today:
                rad = c.px(8)
                c.d.ellipse((ncx - rad, ncy - rad, ncx + rad, ncy + rad), fill=RED)
                c.text((ncx, ncy), str(day.day), f_num, WHITE, "mm")
            else:
                if not in_month:
                    rad = c.px(8)
                    c.d.ellipse(
                        (ncx - rad, ncy - rad, ncx + rad, ncy + rad), fill=WHITE
                    )
                c.text((ncx, ncy), str(day.day), f_num, BLACK, "mm")
            if not in_month:
                continue
            evs = events_on(events, day)
            slots = max(1, int((rh - num_h - c.px(2)) // line_h))
            shown = evs if len(evs) <= slots else evs[: slots - 1]
            ly = y + num_h + c.px(1)
            for ev in shown:
                if ev.all_day:
                    c.pill(
                        (x + c.px(3), ly, x + cw - c.px(3), ly + line_h - c.px(2)),
                        col(ev.color),
                        r=c.px(3),
                    )
                    c.text(
                        (x + c.px(6), ly + (line_h - c.px(2)) / 2),
                        c.fit(ev.title, f_evb, cw - c.px(12)),
                        f_evb,
                        on(ev.color),
                        "lm",
                    )
                else:
                    c.pill(
                        (x + c.px(3), ly, x + c.px(5), ly + line_h - c.px(2)),
                        col(ev.color),
                        r=0,
                    )
                    c.text(
                        (x + c.px(8), ly + (line_h - c.px(2)) / 2),
                        c.fit(ev.title, f_ev, cw - c.px(13)),
                        f_ev,
                        BLACK,
                        "lm",
                    )
                ly += line_h
            if len(evs) > len(shown):
                c.text(
                    (x + c.px(6), ly + (line_h - c.px(2)) / 2),
                    f"+{len(evs) - len(shown)} more",
                    f_evb,
                    BLACK,
                    "lm",
                )
    return c.img


# VIEWS = {"home": view_home, "list": view_list, "day": view_day, "week": view_week, "month": view_month}
VIEWS = {
    config.View.HOME: view_home,
    config.View.DAY: view_day,
    config.View.WEEK: view_week,
    config.View.MONTH: view_month,
}


def render(view, events, size, now):
    return VIEWS[view](events, size, now)
