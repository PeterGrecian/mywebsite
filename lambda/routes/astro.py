"""Astro hub page: lists the project's astronomy cameras."""

import base64
import html
import json
import math
import os
import re


# Ordered as the hub renders them: the cameras still taking data, then the
# cross-camera collections, then the retired ones under their own heading.
# Transients sits between the live cameras and the historical ones because it
# is fed by the live cameras and is the page's most-visited destination after
# them (Peter, 2026-08-28).
HUB_TOP = [
    {
        "path": "/astro/big-picture",
        "title": "The Big Picture",
        "desc": "Whole nights on one map of the sky: every clear frame of a night, placed round Polaris. All four cameras together, then the newest night from the Ecliptic Camera.",
        "status": "live",
    },
]


# Non-camera destinations under /astro: collections that cut ACROSS the
# cameras rather than belonging to one of them.
COLLECTIONS = [
    {
        "path": "/astro/notes",
        "title": "Field Notes",
        "desc": "The logbook: what an instrument showed on a given night and what we concluded from it, tagged by instrument and linked to the pages of the instruments themselves.",
        "status": "live",
    },
    {
        "path": "/astro/transients",
        "title": "Transients",
        "desc": "Curated one-off captures: meteors and fireballs, lightning, aircraft, satellites, odd frames caught mid-inspection, and daylight test shots.",
        "status": "live",
    },
    {
        "path": "/astro/hardware",
        "title": "Hardware and Software for the Overly Curious",
        "desc": "What the cameras run on: three Raspberry Pis, two networks, some laptops, a phone and a 6 TB disk, and the software I use to focus, point and process.",
        "status": "live",
    },
]


# Retired instruments. Their pages stay up: the data is still there and still
# linked from the nights, but they are no longer taking frames.
HISTORICAL = [
    {
        "path": "/astro/canon",
        "title": "EOS Camera",
        "dates": "3 to 16 Aug 2026",
        "desc": "Canon EOS 2000D DSLR: 30 s ISO-1600 fixed-focus subs, fixed mount. Nightly short-trail star-field stacks with hot/cold pixel masking.",
        "status": "live",
    },
    {
        "path": "/starcam",
        "title": "Star Camera",
        "dates": "20 May to 4 June 2026",
        "desc": "Zenith-pointing OV5647: nightly stacks, plate-solved frames, derotation experiments.",
        "status": "live",
    },
]


# Where a camera's pages live. The eclipticam Pi carries two cameras (and
# carried the v1), and each has pages of its own, nights included (Peter
# 2027-01-01). "eclipticam" alone, in old notes and in the manifest's name,
# has always meant the wide one.
_CAMERA_PATHS = {"eclipticam": "eclipticam/v3w", "eclipticam-v3w": "eclipticam/v3w",
                 "eclipticam-hq16": "eclipticam/hq16", "eclipticam-v1": "eclipticam/v1",
                 "xoverpi": "firstscope"}


def camera_path(camera):
    """'eclipticam-hq16' -> 'eclipticam/hq16', for /astro/<path>/night/..."""
    return _CAMERA_PATHS.get(camera, camera)


def _card(cam):
    badge = "" if cam["status"] == "live" else '<span class="badge">coming soon</span>'
    dates = f'  <div class="cam-dates">{cam["dates"]}</div>\n' if cam.get("dates") else ""
    return f'''<a class="cam-card" href="{cam["path"]}">
  <div class="cam-title">{cam["title"]}{badge}</div>
{dates}  <p class="cam-desc">{cam["desc"]}</p>
</a>
'''


# /astro/big-picture (was /astro/latest): the newest fan per camera (Peter, 2026-11-23).
# Astro Camera, HQ 16 mm and FirstScope cards removed: none had a fan (Peter, 2026-12-31).
# (S3 prefix, title, night-page URL pattern, one-line blurb)
LATEST_FAN_CAMERAS = [
    ("eclipticam-v3w", "Ecliptic Camera, wide", "/astro/eclipticam/v3w/night/{n}",
     "Camera Module 3 Wide, looking south along the ecliptic."),
]


def _latest_id(title):
    """Anchor on /astro/big-picture for a camera's card."""
    return re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')


def latest_links_html():
    """The hub's one line of links, separated by bullets (Peter 12-28, 12-31)."""
    links = ['<a href="/astro/big-picture">The 4 Cameras</a>',
             '<a href="/astro/notes">Field Notes</a>',
             '<a href="/astro/transients">Transients</a>',
             '<a href="/astro/project">The Project Explained</a>',
             '<a href="/astro/brightness-history">Brightness History</a>']
    return ('<p class="latest-line">' + ' &middot; '.join(links) + '</p>')


def _fmt_night(n):
    from datetime import date, timedelta
    d = date.fromisoformat(n)
    e = d + timedelta(days=1)
    return (f"{d.day}&ndash;{e.day} {e:%b %Y}" if d.month == e.month
            else f"{d.day} {d:%b} &ndash; {e.day} {e:%b %Y}")


def render_astro_latest(*, theme_css_js, fans, together=None):
    """fans: [(title, blurb, night or None, page_url, web_url, full_url)];
    together: (web_url, full_url, caption) or None."""
    def fig(web, full, alt):
        return (f'<a href="{full}"><img src="{web}" alt="{html.escape(alt)}" '
                f'loading="lazy"></a>')
    parts = []
    if together:
        web, full, cap = together
        parts.append(f'''<section class="card" id="all"><h2>Fisheye composite of the 4 cameras</h2>
{fig(web, full, "every camera's fan on one map of the sky")}
<p class="cap">{cap}</p></section>''')
    else:
        parts.append('''<section class="card" id="all"><h2>Fisheye composite of the 4 cameras</h2>
<p class="cap">Coming: every camera's fan placed on one map of the sky.</p></section>''')
    for title, blurb, night, page, web, full in fans:
        if night:
            body = (fig(web, full, f"{title}: the whole night on the sky")
                    + f'<p class="cap">{blurb} Night of <a href="{page}">{_fmt_night(night)}</a>. '
                    'Tap the picture for the full size.</p>')
        else:
            body = f'<p class="cap">{blurb} No fan yet.</p>'
        parts.append(f'<section class="card" id="{_latest_id(title)}"><h2>{title}</h2>{body}</section>')
    cards = "\n".join(parts)
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>The Big Picture</title>
  {theme_css_js}
  <style>
    body {{ font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }}
    .container {{ max-width: 1000px; margin: 0 auto; }}
    h1 {{ text-align: center; font-size: 1.6rem; margin: 1.5rem 0 0.3rem; }}
    .subtitle {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 1.2rem; line-height: 1.5; }}
    .card {{ background: var(--card-bg); border-radius: 12px; padding: 1rem; margin-bottom: 1rem; }}
    .card h2 {{ font-size: 1.05rem; color: var(--text); margin: 0 0 0.6rem; }}
    .card img {{ width: 100%; height: auto; display: block; border-radius: 8px; }}
    .cap {{ font-size: 0.85rem; color: var(--text-secondary); line-height: 1.5; margin: 0.6rem 0 0; }}
    .cap a, .back a {{ color: var(--accent); text-decoration: none; }}
    .back {{ text-align: center; font-size: 0.85rem; margin: 1.5rem 0; }}
    .section {{ font-size: 1.3rem; font-weight: 600; color: var(--text-secondary); margin: 1.6rem 0 0.6rem; }}
{_SCALE_CSS}
  </style>
</head>
<body>
  <div class="container">
{_camera_scale_table()}
    <h1>The Big Picture</h1>
    <div class="subtitle">Whole nights on one map of the sky: all four cameras together, then the newest night from the Ecliptic Camera. Every clear frame of a night is stacked onto the map. As the sky turns, a camera's view sweeps round Polaris, so the frame's edges draw arcs, and the middle, seen all night, is the deepest.</div>
{cards}
    <div class="back"><a href="/astro">&larr; Astro</a></div>
  </div>
</body>
</html>'''


# Sitrep: the cameras the pipeline runs nightly, in hub order. Keys are
# sitrep.json camera ids (astro-pipeline's astro-sitrep, s3 state/pipeline/).
SITREP_CAMS = {
    "astrocam": ("Astro Camera", "/astro/astrocam"),
    "xoverpi": ("FirstScope", "/astro/firstscope"),
    "eclipticam-v3w": ("Ecliptic Camera, wide", "/astro/eclipticam/v3w"),
    "eclipticam-hq16": ("Ecliptic Camera, narrow", "/astro/eclipticam/hq16"),
}
# Where each camera's per-night darkness (index.json "stops") lives.
SITREP_INDEX = {
    "astrocam": "astrocam/index.json",
    "xoverpi": "xoverpi/index.json",
    "eclipticam-v3w": "eclipticam/index.json",
    "eclipticam-hq16": "eclipticam-hq16/index.json",
}
_JOB_WORDS = {
    "publish-night-cam": "processing night",
    "nightly-cam": "processing night",
    "derot-after-ship": "derotating and stacking",
    "ship-night": "shipping frames to the archive",
    "eclipticam-ship-night": "shipping frames to the archive",
}
SITREP_NIGHTS = 20


def _london(iso):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return dt.astimezone(ZoneInfo("Europe/London"))


def _sr_day(night):
    """'2026-12-10' -> 'Thu 10 Dec'."""
    from datetime import date
    d = date.fromisoformat(night)
    return f"{d:%a} {d.day} {d:%b}"


def _hours(seconds):
    h = seconds / 3600
    return f"{h:.0f} h" if h >= 1 else f"{seconds / 60:.0f} min"


def _eta_text(r, now_utc, stale=False):
    """'ready about 11:02' for an unfinished run, or '' if the reporter gives
    no estimate. A rough one (3 to 32 min out, 12-31), hence 'about'. A past
    ETA is normal, as sitrep.json is up to 15 min old; a stale file's is not
    worth repeating."""
    if stale:
        return ""
    try:
        if r.get("eta_utc"):
            t = _london(r["eta_utc"])
            return "any minute" if t <= now_utc else f"ready about {t:%H:%M}"
    except (TypeError, ValueError, AttributeError):
        return ""
    return "taking longer than usual" if r.get("eta_note") else ""


def _queued_lines(queued, now_utc, stale=False):
    """What happens next, in order: one dawn line for all the cameras, the
    copy from eclipticam, then what waits for that copy (Peter 2027-01-01)."""
    e = html.escape
    name = lambda j: SITREP_CAMS.get(j.get("camera"), (j.get("camera") or "",))[0]
    dawn, dawn_nights = {}, set()
    for j in queued:
        if j.get("job") == "dawn-publish" and j.get("due_utc"):
            dawn.setdefault(f'{_london(j["due_utc"]):%H:%M}', []).append(j)
            dawn_nights.add(j.get("night"))
    out = []
    for at, jobs in sorted(dawn.items()):
        etas = [(name(j), _eta_text(j, now_utc, stale)) for j in jobs]
        # "ready" is said once, by the first camera.
        bits = [f"{n} {t if i == 0 else t.replace('ready ', '', 1)}"
                for i, (n, t) in enumerate((n, t) for n, t in etas if t)]
        out.append(f"Dawn {at}, capture completed, processing started."
                   + (f' {"; ".join(bits)}.' if bits else ""))
    for j in queued:
        if j.get("job") == "ship-night" and j.get("due_utc"):
            # Tonight's copy needs no date; an older night still waiting does.
            old = [n for n in j.get("nights") or [] if n and n not in dawn_nights]
            try:
                days = ", ".join(_sr_day(n) for n in old)
            except (TypeError, ValueError):
                days = ""
            out.append(f'about {_london(j["due_utc"]):%H:%M}, {j.get("host", "")}\'s frames '
                       f'{"from " + days + " " if days else ""}copied to muppet'
                       f'{": " + j["note"] if j.get("note") else ""}.')
    for j in queued:
        if j.get("job") == "after-ship-publish":
            eta = _eta_text(j, now_utc, stale)
            out.append(f'then {name(j)} processed on muppet{", " + eta if eta else ""}.')
    return [f"<li><b>Queued:</b> {e(t)}</li>" for t in out]


def sitrep_nights(now_utc, n=SITREP_NIGHTS):
    """The last n night labels, oldest first. A night is named by its
    evening; the newest is the last one that has fully ended (8 h slack so
    a night still being processed in the morning counts as 'last night')."""
    from datetime import timedelta
    last = (now_utc - timedelta(hours=8)).date() - timedelta(days=1)
    return [(last - timedelta(days=i)).isoformat() for i in range(n - 1, -1, -1)]


def moon_phases(start, end):
    """New and full moons between two UTC datetimes: [(datetime, 'new'|'full')].
    Meeus, Astronomical Algorithms ch. 49, main periodic terms: good to a
    few minutes, far finer than a chart of nights needs (no ephem in Lambda)."""
    from datetime import datetime, timezone, timedelta
    rad = math.radians
    out = []
    k0 = math.floor((start.year + (start.timetuple().tm_yday - 1) / 365.25 - 2000) * 12.3685) - 1
    for i in range(0, 8):
        for half, kind in ((0.0, "new"), (0.5, "full")):
            k = k0 + i + half
            T = k / 1236.85
            jde = (2451550.09766 + 29.530588861 * k + 0.00015437 * T * T
                   - 0.00000015 * T ** 3)
            E = 1 - 0.002516 * T - 0.0000074 * T * T
            M = rad(2.5534 + 29.10535670 * k)
            Mp = rad(201.5643 + 385.81693528 * k)
            F = rad(160.7108 + 390.67050284 * k)
            Om = rad(124.7746 - 1.56375588 * k)
            c = (-0.40720 if kind == "new" else -0.40614) * math.sin(Mp) \
                + (0.17241 if kind == "new" else 0.17302) * E * math.sin(M) \
                + (0.01608 if kind == "new" else 0.01614) * math.sin(2 * Mp) \
                + (0.01039 if kind == "new" else 0.01043) * math.sin(2 * F) \
                + (0.00739 if kind == "new" else 0.00734) * E * math.sin(Mp - M) \
                - (0.00514 if kind == "new" else 0.00515) * E * math.sin(Mp + M) \
                + (0.00208 if kind == "new" else 0.00209) * E * E * math.sin(2 * M) \
                - 0.00111 * math.sin(Mp - 2 * F) - 0.00057 * math.sin(Mp + 2 * F) \
                + 0.00056 * E * math.sin(2 * Mp + M) - 0.00042 * math.sin(3 * Mp) \
                + 0.00042 * E * math.sin(M + 2 * F) + 0.00038 * E * math.sin(M - 2 * F) \
                - 0.00024 * E * math.sin(2 * Mp - M) - 0.00017 * math.sin(Om)
            t = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(days=jde + c - 2440587.5)
            if start <= t < end:
                out.append((t, kind))
    return sorted(out)


SITREP_CHART_WEEKS = 12
# Sitrep only: every camera matched to the Astro Camera on clear moonless
# nights (Peter 12-13: the lines should coincide at new moon, and the
# ecliptic cameras rise at full moon). Fitted 12-13 on index dark_stops,
# astrocam >= 17.5 mag and within 9 days of new moon. Offsets are added to
# each camera's own SKY_MAG; FirstScope has none, so it gets a matched zero.
# v3w +0.25 (IQR 0.14-0.32, 14 nights), hq16 +1.53 (1.38-1.66, 6 nights:
# its provisional cal looks ~1.5 mag bright), xoverpi 18.1 at 2.81 bits
# (IQR +-0.12 mag, 8 nights). Night pages keep the cameras' own SKY_MAG.
SITREP_MATCH = {"eclipticam-v3w": 0.25, "eclipticam-hq16": 0.74}  # hq16: 1.53 less the 0.79 its new star-based cal moved
# The offset was fitted with the camera low over the city. From 12-29 the mount
# points it higher, and with the offset it read ~1 mag darker than the other
# cameras; on its own star-based SKY_MAG it is within ~0.4 (12-30..01-01).
SITREP_MATCH_UNTIL = {"eclipticam-hq16": "2026-12-28"}  # last night it applies
SITREP_MATCHED_ZERO = {}  # xoverpi now has SKY_MAG (same 18.1 at 2.81)


def _sitrep_match(camera, night):
    until = SITREP_MATCH_UNTIL.get(camera)
    return 0.0 if until and (night or "") > until else SITREP_MATCH.get(camera, 0.0)


def sitrep_mag(camera, night, stops):
    """mag/arcsec^2 on the Astro Camera's scale, or None."""
    if not isinstance(stops, (int, float)):
        return None
    if camera in SITREP_MATCHED_ZERO:
        m0, s0 = SITREP_MATCHED_ZERO[camera]
        return m0 - MAG_PER_STOP * (stops - s0)
    m = sky_mag(camera, night, stops)
    return None if m is None else m + _sitrep_match(camera, night)
# Sitrep long charts only (Peter 12-14): nights on the same sensor before its
# first SKY_MAG entry, put on the scale by carrying a calibration backwards,
# and drawn hollow as estimates. astrocam: imx708 from 07-29, no glass until
# 08-20, so the no-glass 4.27 (astro-science's inference, camera.json). v3w:
# imx708 from 06-25, its 10-07 cal carried back across the pointing epochs.
# Before these dates the sensor was different (imx219, OV5647 v1): not drawn.
SITREP_BACKFILL = {"astrocam": ("2026-07-29", 18.1, 4.27),
                   "eclipticam-v3w": ("2026-06-25", 17.8, 3.12)}


def sitrep_mag_est(camera, night, stops):
    """sitrep_mag, else a backfilled estimate: (mag, estimated) or (None, False)."""
    m = sitrep_mag(camera, night, stops)
    if m is not None or not isinstance(stops, (int, float)):
        return m, False
    bf = SITREP_BACKFILL.get(camera)
    if not bf or night < bf[0]:
        return None, False
    return bf[1] - MAG_PER_STOP * (stops - bf[2]) + _sitrep_match(camera, night), True
# matplotlib's default cycle, as on the usual night and week charts.
SITREP_COLOURS = {"astrocam": "#1f77b4", "xoverpi": "#ff7f0e",
                  "eclipticam-v3w": "#2ca02c", "eclipticam-hq16": "#9467bd"}


def _cams_chart(last_night, cams, stops_by_cam, median_by_cam=None, weeks_back=0):
    """SVG in the style of the 'How dark the sky was overnight' chart (white,
    framed, light grid): the darkest stretch of each night, one line per
    camera, over SITREP_CHART_WEEKS weeks starting on a Monday, with the
    Mondays ruled and full and new moons marked.

    mag/arcsec^2 (Gaia G) on the right, 14 at the top to 18.6 at the bottom,
    so lower is darker as on the usual charts; the Astro Camera's bits on
    the left. Each camera's own stops go to mag through its SKY_MAG
    calibration, so every line is on the same sky scale. A camera with no
    calibration (FirstScope) is not drawn.

    weeks_back shifts the window that many whole windows earlier: 1 is the
    SITREP_CHART_WEEKS weeks before the current chart (Peter 12-14). A night
    before a camera's first SKY_MAG entry has no mag, so it is not drawn."""
    from datetime import date, datetime, timedelta, timezone
    last = date.fromisoformat(last_night)
    start = last - timedelta(days=last.weekday() + 7 * (SITREP_CHART_WEEKS - 1))
    start -= timedelta(days=7 * SITREP_CHART_WEEKS * weeks_back)
    win_last = start + timedelta(days=7 * SITREP_CHART_WEEKS - 1)
    ref = _sky_cal("astrocam", min(last, win_last).isoformat())
    if not ref:
        return ""
    ndays = 7 * SITREP_CHART_WEEKS
    days = [start + timedelta(days=i) for i in range(ndays)]
    W, H = 520, 360
    L, R, T, B = 44, 470, 30, 300
    MTOP, MBOT = 14.0, 18.6
    x_of = lambda i: L + (i + 0.5) / ndays * (R - L)
    y_of = lambda m: T + (m - MTOP) / (MBOT - MTOP) * (B - T)
    ink, grey, font = "#000", "#555", 'font-family="DejaVu Sans, Arial, sans-serif"'
    g = [f'<rect x="0" y="0" width="{W}" height="{H}" fill="#fff"/>']
    # Moonlit fortnight: a week either side of each full moon, light grey,
    # under everything else. A night is centred on the midnight after its
    # evening date, hence t0 is the day after the window opens.
    t0 = datetime(start.year, start.month, start.day, tzinfo=timezone.utc) + timedelta(days=1)
    phases = moon_phases(t0 - timedelta(days=8), t0 + timedelta(days=ndays + 8))
    xf = lambda t: L + ((t - t0).total_seconds() / 86400 + 0.5) / ndays * (R - L)
    for t, kind in phases:
        if kind == "full":
            a = max(L, xf(t - timedelta(days=7)))
            b = min(R, xf(t + timedelta(days=7)))
            if b > a:
                g.append(f'<rect x="{a:.1f}" y="{T}" width="{b - a:.1f}" height="{B - T}" '
                         f'fill="#000" fill-opacity="0.07"><title>moonlit: a week either '
                         f'side of the full moon</title></rect>')
    # Grid: mag every 0.5 (labels every 1.0), right axis.
    m = MTOP
    while m <= MBOT + 1e-9:
        y = y_of(m)
        g.append(f'<line x1="{L}" x2="{R}" y1="{y:.1f}" y2="{y:.1f}" stroke="#000" '
                 f'stroke-opacity="0.12" stroke-dasharray="1,2" stroke-width="0.7"/>')
        g.append(f'<line x1="{R}" x2="{R + 3}" y1="{y:.1f}" y2="{y:.1f}" stroke="{ink}" stroke-width="0.7"/>'
                 f'<text x="{R + 5}" y="{y + 3.5:.1f}" font-size="9.5" fill="{ink}" {font}>{m:.1f}</text>')
        m += 0.5
    # Left axis: the Astro Camera's bits for the same sky, every 2 bits.
    s_of = lambda mag: ref[2] + (ref[1] - mag) / MAG_PER_STOP
    m_of = lambda st: ref[1] - MAG_PER_STOP * (st - ref[2])
    bt = math.ceil(s_of(MBOT))
    while m_of(bt) >= MTOP - 1e-9:
        y = y_of(m_of(bt))
        g.append(f'<line x1="{L - 3}" x2="{L}" y1="{y:.1f}" y2="{y:.1f}" stroke="{ink}" stroke-width="0.7"/>'
                 f'<text x="{L - 5}" y="{y + 3.5:.1f}" text-anchor="end" font-size="9.5" fill="{ink}" {font}>{bt}</text>')
        bt += 1
    # Mondays ruled and labelled; a small tick per night.
    for i, d in enumerate(days):
        xl = L + i / ndays * (R - L)
        if d.weekday() == 0:
            g.append(f'<line x1="{xl:.1f}" x2="{xl:.1f}" y1="{T}" y2="{B}" stroke="#000" '
                     f'stroke-opacity="0.35" stroke-width="0.8"/>'
                     f'<text x="{xl:.1f}" y="{B + 14}" text-anchor="middle" font-size="9.5" '
                     f'fill="{ink}" {font}>{d.day} {d:%b}</text>')
        g.append(f'<line x1="{x_of(i):.1f}" x2="{x_of(i):.1f}" y1="{B}" y2="{B + 2.5}" '
                 f'stroke="{ink}" stroke-width="0.5"/>')
    # Moons: a night is centred on the midnight after its evening date.
    for t, kind in phases:
        x = xf(t)
        if not L <= x <= R:
            continue
        dash = "4,3" if kind == "full" else "1.5,2.5"
        g.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{T}" y2="{B}" stroke="#B8860B" '
                 f'stroke-width="1.1" stroke-dasharray="{dash}"><title>{kind} moon '
                 f'{_london(t.isoformat()):%a %d %b %H:%M}</title></line>'
                 f'<text x="{x:.1f}" y="{T - 4}" text-anchor="middle" font-size="9" fill="#B8860B" {font}>'
                 f'{"full" if kind == "full" else "new"}</text>')
    # One line per calibrated camera; gaps where a night is missing.
    drawn, any_est = [], False
    for c in cams:
        col = SITREP_COLOURS.get(c, "#333")
        name = SITREP_CAMS[c][0]
        st = stops_by_cam.get(c, {})
        med = (median_by_cam or {}).get(c, {})
        use_med = any((median_by_cam or {}).values())
        pts = []
        for i, d in enumerate(days):
            key = d.isoformat()
            v = med.get(key) if use_med else st.get(key)
            mag, est = sitrep_mag_est(c, key, v) if v is not None else (None, False)
            pts.append(None if mag is None else (x_of(i), y_of(min(max(mag, MTOP), MBOT)), d, v, mag, est))
        if not any(pts):
            continue
        drawn.append((name, col))
        seg = []
        for p in pts + [None]:
            if p is None:
                pass  # markers only (Peter 12-13): no joining lines
                seg = []
            else:
                seg.append(p)
        # One marker per night, no lines (Peter 12-13).
        for j, p in enumerate(pts):
            if p:
                x, y, d, v, mag, est = p
                dk, _ = sitrep_mag_est(c, d.isoformat(), st.get(d.isoformat()))
                tip = (f"{name}, {_sr_day(d.isoformat())}: "
                       + (f"typical {mag:.2f}, darkest {dk:.2f} mag/arcsec²" if use_med and dk
                          else f"{mag:.2f} mag/arcsec² ({v:.2f} bits on its own scale)")
                       + (" (estimated: before this camera was calibrated)" if est else ""))
                paint = (f'fill="#fff" stroke="{col}" stroke-width="1.1" r="2.3"' if est
                         else f'fill="{col}" r="2.6"')
                any_est = any_est or est
                g.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" {paint}>'
                         f'<title>{html.escape(tip)}</title></circle>')
    # Frame, titles, axis labels, legend.
    title = (f"How dark the sky was, the last {SITREP_CHART_WEEKS} weeks" if not weeks_back
             else f"How dark the sky was, {start.day} {start:%b} to {win_last.day} {win_last:%b}")
    g.append(f'<rect x="{L}" y="{T}" width="{R - L}" height="{B - T}" fill="none" stroke="{ink}" stroke-width="0.9"/>')
    g.append(f'<text x="{(L + R) / 2}" y="13" text-anchor="middle" font-size="11.5" fill="{ink}" {font}>'
             f'{html.escape(title)}</text>')
    g.append(f'<text transform="translate(12,{(T + B) / 2}) rotate(-90)" text-anchor="middle" '
             f'font-size="9.5" fill="{ink}" {font}>sky brightness, bits (Astro Camera)</text>')
    g.append(f'<text transform="translate({W - 6},{(T + B) / 2}) rotate(90)" text-anchor="middle" '
             f'font-size="9.5" fill="{ink}" {font}>mag/arcsec² (Gaia G, approx.)</text>')
    g.append(f'<text x="{(L + R) / 2}" y="{B + 30}" text-anchor="middle" font-size="9.5" fill="{ink}" {font}>'
             f'night (the evening it began)</text>')
    if drawn:
        lw = 150
        lh = 8 + 14 * (len(drawn) + any_est)
        lx, ly = L + 8, T + 8
        g.append(f'<rect x="{lx}" y="{ly}" width="{lw}" height="{lh}" fill="#fff" fill-opacity="0.85" '
                 f'stroke="#ccc" stroke-width="0.8" rx="3"/>')
        for j, (name, col) in enumerate(drawn):
            yy = ly + 12 + 14 * j
            g.append(f'<circle cx="{lx + 15}" cy="{yy - 3}" r="3" fill="{col}"/>'
                     f'<text x="{lx + 30}" y="{yy}" font-size="9.5" fill="{ink}" {font}>{html.escape(name)}</text>')
        if any_est:
            yy = ly + 12 + 14 * len(drawn)
            g.append(f'<circle cx="{lx + 15}" cy="{yy - 3}" r="2.6" fill="#fff" stroke="{grey}" stroke-width="1.1"/>'
                     f'<text x="{lx + 30}" y="{yy}" font-size="9.5" fill="{ink}" {font}>estimated (uncalibrated)</text>')
    return (f'<svg class="sr-svg" viewBox="0 0 {W} {H}" role="img" aria-label="{html.escape(title)}, '
            f'one marker per night per camera">{"".join(g)}</svg>')


def render_sitrep(sitrep, stops_by_cam, now_utc, median_by_cam=None):
    """The /astro sitrep: what ran, what is running, last night per camera.
    Everything comes from sitrep.json (astro-pipeline) and the cameras'
    index.json stops; nothing here is typed in, so it cannot go stale
    without saying so."""
    if not sitrep:
        return ('<h2 class="section">Sitrep</h2><p class="sr-warn">'
                'The pipeline status is not available just now.</p>')
    from datetime import datetime, timezone
    e = html.escape
    nights = sitrep_nights(now_utc)
    gen = sitrep.get("generated_utc")
    out = ['<h2 class="section">Sitrep</h2>']
    head = []
    stale = False
    if gen:
        age = (now_utc - datetime.fromisoformat(gen.replace("Z", "+00:00"))).total_seconds()
        head.append(f'Pipeline status at {_london(gen):%H:%M}')
        stale = age > 3600
        if stale:
            out.append(f'<p class="sr-warn">The pipeline status is {_hours(age)} old: '
                       'its reporter may have stopped.</p>')
    for h in sitrep.get("hosts", []):
        # One missed probe is a blip (eclipticam's wifi drops a run or two an
        # hour, 12-17..19): warn only after two in a row. unreachable_runs is
        # the reporter's consecutive count; without it, warn as before.
        if not h.get("reachable", True) and h.get("unreachable_runs", 2) >= 2:
            out.append(f'<p class="sr-warn">{e(h["host"])} cannot be reached, so its '
                       'rows below may be out of date.</p>')
        # A full Pi SSD stops capture (eclipticam, 12-30): say so from 90%.
        ssd = h.get("ssd") or {}
        if isinstance(ssd.get("pct"), (int, float)) and ssd["pct"] >= 90:
            stops = ssd["pct"] >= 100 or ssd.get("free_gb") == 0
            out.append(f'<p class="sr-warn">{e(h["host"])} disk {ssd["pct"]:.0f}% full '
                       f'({ssd.get("free_gb", "?")} GB free)'
                       f'{", capture stops" if stops else ""}.</p>')
    # Running now, and the next dawn runs.
    act = []
    # A ship shows as parent + subshell (12-30): one line per job and host.
    seen = {}
    for j in sitrep.get("running", []):
        k = (j.get("job"), j.get("host"), j.get("camera"), j.get("night"))
        if k not in seen or j.get("elapsed_s", 0) > seen[k].get("elapsed_s", 0):
            seen[k] = j
    for j in seen.values():
        cam = SITREP_CAMS.get(j.get("camera"), (j.get("camera") or j.get("host", ""),))[0]
        what = _JOB_WORDS.get(j.get("job"), j.get("job", "a job"))
        if j.get("night") and what == "processing night":
            # A malformed night (12-21: a backfill loop reported '$n;') drops
            # the day from this line; it must not take the whole sitrep down.
            try:
                what += f" {_sr_day(j['night'])}"
            except (TypeError, ValueError):
                pass
        eta = _eta_text(j, now_utc, stale)
        act.append(f'<li><b>Running:</b> {e(cam)}, {e(what)} '
                   f'({_hours(j.get("elapsed_s", 0))} so far{", " + eta if eta else ""})</li>')
    act += _queued_lines(sitrep.get("queued", []), now_utc, stale)
    if head:
        out.append(f'<p class="sr-head">{" &middot; ".join(head)}</p>')
    if act:
        out.append(f'<ul class="sr-act">{"".join(act)}</ul>')
    # One line per nightly camera, then one chart of all of them.
    cams, rows_html = [], []
    last = nights[-1]
    for c in sitrep.get("cameras", []):
        cid = c.get("camera")
        if not c.get("expected_nightly") or cid not in SITREP_CAMS:
            continue
        cams.append(cid)
        title, link = SITREP_CAMS[cid]
        rows = {r["night"]: r for r in c.get("nights", []) if r.get("night")}
        stops = stops_by_cam.get(cid, {})
        r = rows.get(last) or {"status": "missing"}
        st = r.get("status", "missing")
        # Brightness is published before the images (astro-pipeline 12-21),
        # so a night still processing can already have its number: show it.
        early = st in ("queued", "running") and stops.get(last) is not None
        eta = _eta_text(r, now_utc, stale) if st in ("queued", "running") else ""
        if st == "ok" or early:
            bits = [r["sky"]] if st == "ok" and r.get("sky") not in (None, "unknown") else []
            if stops.get(last) is not None:
                bits.append(f"{stops[last]:.2f} bits")
                ms = sitrep_mag(cid, last, stops[last])
                if ms:
                    bits.append(f"{ms:.1f} mag/arcsec\u00b2")
            if early:
                bits.append("images still processing")
                if eta:
                    bits.append(eta)
            elif r.get("ended_utc"):
                try:
                    bits.append(f"done {_london(r['ended_utc']):%H:%M}")
                except (TypeError, ValueError, AttributeError):
                    pass
            line, cls = e(", ".join(bits) or "done"), ""
        elif st in ("queued", "running"):
            line = "still processing" if st == "running" else "waiting to be processed"
            line, cls = e(line + (", " + eta if eta else "")), ""
        else:
            line, cls = e(st + (": " + r["reason"] if r.get("reason") else "")), " sr-bad"
        ok = [d for d in nights if (rows.get(d) or {}).get("status") == "ok"
              or stops.get(d) is not None]
        badge = ('<span class="sr-late">late</span>'
                 if (not ok) or ok[-1] < nights[-2] else "")
        sw = SITREP_COLOURS.get(cid, "var(--text)")
        rows_html.append(f'<a class="sr-row" href="{link}"><span class="sw" style="background:{sw}"></span>'
                         f'<span class="sr-name">{e(title)}{badge}</span>'
                         f'<span class="sr-last{cls}">{line}</span></a>')
    out.append(f'<p class="sr-head" style="margin-top:0.6rem">Last night ({_sr_day(last)}):</p>')
    out.append(f'<div class="sr-rows">{"".join(rows_html)}</div>')
    return "".join(out)


def brightness_history_charts(sitrep, stops_by_cam, now_utc, median_by_cam=None):
    """The two long charts (the last SITREP_CHART_WEEKS weeks, and the same
    span before it), with their caption: the Brightness History page. They
    were under the /astro sitrep until 2026-12-28 (Peter: a separate page with
    a link). The cameras are the sitrep's nightly ones, as on the hub."""
    if not sitrep:
        return ""
    last = sitrep_nights(now_utc)[-1]
    cams = [c.get("camera") for c in sitrep.get("cameras", [])
            if c.get("expected_nightly") and c.get("camera") in SITREP_CAMS]
    parts = []
    chart = _cams_chart(last, cams, stops_by_cam, median_by_cam or {})
    # The 12 weeks before that, below it (Peter 12-14, via astro-pipeline).
    chart2 = _cams_chart(last, cams, stops_by_cam, median_by_cam or {}, weeks_back=1)
    if chart2:
        chart += f'<div style="margin-top:0.6rem">{chart2}</div>'
    if chart:
        parts.append(f'<div class="sr-chart">{chart}'
                   f'<div class="sr-cap">How dark the sky typically was each night (the median over the hours when '
                   f'the Sun is more than 12\u00b0 down; hover for the darkest 10 minutes), one line per camera, '
                   f'lower is darker, Mondays ruled and dated. The cameras are matched to the '
                   f'Astro Camera on clear moonless nights, so they should coincide near new '
                   f'moon; the Ecliptic cameras look along the Moon\'s path and rise above it '
                   f'when the Moon is up. Dashed gold lines mark full moons, dotted ones new '
                   f'moons; the week either side of each full moon is shaded grey. Hollow markers are '
                   f'estimates from before a camera was calibrated: the same sensor, with its first '
                   f'calibration carried back.</div></div>')
    return "".join(parts)


def render_brightness_history(*, theme_css_js, charts_html=""):
    """/astro/brightness-history: the long darkness charts, on a page of their own."""
    if not charts_html:
        charts_html = '<p class="sr-warn">The brightness history is not available just now.</p>'
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Brightness History</title>
  {theme_css_js}
  <style>
    body {{ font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }}
    .container {{ max-width: 800px; margin: 0 auto; }}
    h1 {{ text-align: center; font-size: 1.6rem; margin: 1.5rem 0 1rem; }}
    .sr-warn {{ color: var(--warning); font-size: 0.85rem; }}
    .sr-chart {{ margin-bottom: 1.5rem; }}
    .sr-svg {{ display: block; width: 100%; height: auto; border-radius: 12px; }}
    .sr-cap {{ color: var(--text-secondary); font-size: 0.85rem; line-height: 1.4; margin-top: 0.3rem; }}
    .footer {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin: 2rem 0 1rem; }}
    .footer a {{ color: var(--accent); text-decoration: none; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Brightness History</h1>
    {charts_html}
    <div class="footer"><a href="/astro">&larr; Astro</a> &middot; <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''


# Pointing, field of view and pixel scale of the four cameras, for the hub
# (Peter 2026-12-29). Pointing is alt-az of the frame centre: astrocam from
# astro-science's 12-12 solve (RA 180.05 Dec 79.95 at 02:30:01 UTC), the
# others from their position_registry entries. Values are the solved ones from ~/astro/<camera>/camera.json
# (FirstScope from its own page's 2026-10-30 solve), per native photosite;
# deliverables mostly use 2x2-binned frames, which doubles the scale. The
# v3 Wide is gnomonic, so its scale falls from 105" at the centre to about
# 44" at the edge: one number would be wrong almost everywhere.
_SCALE_CSS = """    .scale-wrap { overflow-x: auto; background: var(--card-bg); border-radius: 12px; padding: 0.3rem 0.8rem; }
    .scale { width: 100%; border-collapse: collapse; font-size: 0.85rem; }
    .scale th { text-align: left; font-weight: 600; color: var(--text-secondary); padding: 0.5rem 0.4rem; border-bottom: 1px solid var(--divider); }
    .scale td { padding: 0.5rem 0.4rem; border-bottom: 1px solid var(--divider); vertical-align: top; }
    .scale tr:last-child td { border-bottom: none; }
    .scale a { color: var(--accent); text-decoration: none; font-weight: 600; }
    .scale-cap { color: var(--text-secondary); font-size: 0.85rem; line-height: 1.4; margin: 0.4rem 0 0.8rem; }"""
# One source for the hub's camera cards and The Big Picture's table, in pairs
# by the way they face (Peter 2027-01-01). No sensor codes, at his request.
# (path, name, what it does, sensor and optics, centre points, field, arcsec/pixel)
CAMERA_PAIRS = [
    ("Facing north", [
        ("/astro/astrocam", "Astro Camera",
         "Nightly star-trail and pole-derotated stacks with hot/cold pixel masking.",
         "Pi Camera Module 3", "NNE, 55&deg; up, near the pole",
         "75&deg; &times; 42&deg;", "59&Prime;"),
        ("/astro/firstscope", "FirstScope",
         "Celestron tabletop telescope at prime focus: no tracking, frames de-rotated and stacked afterwards.",
         "Pi HQ, 76 mm f/4 Newtonian, 300 mm", "N, 52&deg; up, on the pole",
         "1.24&deg; &times; 0.93&deg;", "1.1&Prime;"),
    ]),
    ("Facing south", [
        ("/astro/eclipticam/v3w", "Ecliptic Camera, wide",
         "Wide-field monitoring along the ecliptic.",
         "Pi Camera Module 3 Wide", "SSW, 31&deg; up",
         "99&deg; &times; 67&deg;", "105&Prime; at centre, ~44&Prime; at edge"),
        ("/astro/eclipticam/hq16", "Ecliptic Camera, narrow",
         "Narrow-field deep views along the ecliptic.",
         "Pi HQ, 16 mm lens", "SSW, 20&deg; up",
         "22.4&deg; &times; 16.9&deg;", "19.9&Prime;"),
    ]),
]
_SCALE_CAP = """<div class="scale-cap">Per sensor pixel, from plate solves. Most images on this site are binned 2&times;2, which doubles these figures. For scale: the Moon is about 1800&Prime; (30&prime;) across; Jupiter&rsquo;s four big moons swing out to about 140&Prime; (Io) to 620&Prime; (Callisto) from the planet; Mars&rsquo;s moons stay within about 30&Prime; (Phobos) and 80&Prime; (Deimos) of Mars, at best; Polaris A and B are 18&Prime; apart. All four cameras are fixed: the sky turns through the frame.</div>"""


def _camera_cards():
    """The hub's four camera cards, two facing north and two facing south."""
    out = []
    for facing, cams in CAMERA_PAIRS:
        anchor = "" if out else ' id="cameras"'
        out.append(f'<h2 class="section"{anchor}>{facing}</h2>\n<div class="cam-pair">')
        for path, name, desc, optics, points, field, scale in cams:
            specs = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in (
                ("Camera", optics), ("Points", points), ("Field", field), ("Per pixel", scale)))
            out.append(f'''<a class="cam-card" href="{path}">
  <div class="cam-title">{name}</div>
  <p class="cam-desc">{desc}</p>
  <dl class="cam-spec">{specs}</dl>
</a>''')
        out.append("</div>")
    return "\n".join(out) + "\n" + _SCALE_CAP


def _camera_scale_table():
    rows = []
    for facing, cams in CAMERA_PAIRS:
        rows.append(f'<tr><th colspan="5">{facing}</th></tr>')
        rows += [f'<tr><td><a href="{path}">{name}</a></td><td>{optics}</td><td>{points}</td>'
                 f'<td>{field}</td><td>{scale}</td></tr>'
                 for path, name, _desc, optics, points, field, scale in cams]
    return ('<h2 class="section">The cameras at a glance</h2>\n'
            '<div class="scale-wrap"><table class="scale">\n<thead><tr><th>Camera</th>'
            '<th>Sensor and optics</th><th>Centre points</th><th>Field of view</th>'
            '<th>Arcsec per pixel</th></tr></thead>\n<tbody>\n' + "\n".join(rows)
            + '\n</tbody></table></div>\n' + _SCALE_CAP)


# /astro/hardware (Peter 2027-01-01). Facts from the fleet registry, the hosts
# themselves and the capture notes on that date; no addresses, on purpose.
_HW_PIS = [
    ("astrocam", "Raspberry Pi 4, 1 GB", '<a href="/astro/astrocam">Astro Camera</a>',
     "Ethernet"),
    ("xoverpi", "Raspberry Pi 3", '<a href="/astro/firstscope">FirstScope</a>',
     "Wi-Fi"),
    ("eclipticam", "Raspberry Pi 5, 1 GB",
     '<a href="/astro/eclipticam/v3w">Ecliptic Camera, wide</a> and '
     '<a href="/astro/eclipticam/hq16">narrow</a>',
     "Ethernet to a mesh Wi-Fi point, with its own Wi-Fi as a fallback"),
]


def render_astro_hardware(*, theme_css_js):
    """/astro/hardware: the machines behind the four cameras."""
    pis = "".join(f"<tr><td>{n}</td><td>{m}</td><td>{c}</td><td>{net}</td></tr>"
                  for n, m, c, net in _HW_PIS)
    cams = "".join(f'<tr><td><a href="{path}">{name}</a></td><td>{optics}</td><td>{points}</td></tr>'
                   for _f, group in CAMERA_PAIRS
                   for path, name, _d, optics, points, _fov, _s in group)
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Hardware and Software for the Overly Curious</title>
  {theme_css_js}
  <style>
    body {{ font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }}
    .container {{ max-width: 800px; margin: 0 auto; }}
    h1 {{ text-align: center; font-size: 1.6rem; margin: 1.5rem 0 0.3rem; }}
    .subtitle {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 1.2rem; }}
    .section {{ font-size: 1.3rem; font-weight: 600; color: var(--text-secondary); margin: 1.6rem 0 0.6rem; }}
    p {{ font-size: 0.85rem; line-height: 1.5; margin: 0 0 0.8rem; }}
{_SCALE_CSS}
    .footer {{ text-align: center; font-size: 0.85rem; margin: 2rem 0 1rem; }}
    .footer a {{ color: var(--accent); text-decoration: none; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Hardware and Software for the Overly Curious</h1>
    <div class="subtitle">Four cameras, three Raspberry Pis, two networks, some laptops, a phone and a big disk.</div>

    <h2 class="section">The four cameras</h2>
    <div class="scale-wrap"><table class="scale">
    <thead><tr><th>Camera</th><th>Sensor and optics</th><th>Points</th></tr></thead>
    <tbody>{cams}</tbody></table></div>

    <h2 class="section">Three Raspberry Pis</h2>
    <p>Each Pi takes the pictures and passes them on. One of them runs two cameras, which is why there are four cameras and only three Pis.</p>
    <div class="scale-wrap"><table class="scale">
    <thead><tr><th>Pi</th><th>Model</th><th>Cameras</th><th>Network</th></tr></thead>
    <tbody>{pis}</tbody></table></div>
    <p style="margin-top: 0.8rem;">eclipticam also has a small SSD, so it can keep its nights until they are copied across each morning, and a stepper motor that tilts the narrow camera up and down.</p>

    <h2 class="section">Two networks</h2>
    <p>Ethernet where a cable reaches, Wi-Fi where it does not.</p>

    <h2 class="section">Laptops</h2>
    <p>muppet, a ThinkPad X13, stores the frames and does most of the processing: stacking, de-rotating and making the films. puppy, an Asus, keeps the logs and archives.</p>

    <h2 class="section">The 6 TB disk</h2>
    <p>A USB disk plugged into muppet holds the frames from all four cameras. It is the most expensive thing I have bought for this.</p>

    <h2 class="section">A Pixel 6a</h2>
    <p>An old phone strapped to the side of the FirstScope. It began as an experiment in using its cameras and a pair of lasers to tell which way the telescope points. That was ultimately succeeded by using the phone&rsquo;s gyros and a program which beeps while I move the telescope by hand.</p>
    <p>The pitch of the beep says how far to turn the telescope and its tempo how far to tilt it: the lower and slower, the closer to the pole. The stars in each new picture give the true position, and the gyros fill in between pictures. Aiming by ear on 3 November 2026 put the pole 0.17&deg; from the centre of the view.</p>

    <h2 class="section">Focusing software</h2>
    <p>I focus by hand, with no motor. A web page on my laptop shows a live picture from the camera and a number for how sharp it is. I turn the focus and watch the stars shrink and the number rise. The FirstScope and the narrow Ecliptic Camera were both focused this way.</p>

    <h2 class="section">The pipeline: from shutter to website</h2>
    <p>The three Pis take pictures from dusk to dawn, each exposure lasting from seconds to a minute. Two Pis&rsquo; frames are on muppet by dawn. The third, eclipticam, keeps its two cameras&rsquo; frames on its own disk and copies them over at about nine in the morning.</p>
    <p>Processing starts as the night ends. First, every frame&rsquo;s brightness is measured, which gives the brightness chart within about a quarter of an hour. Bright, cloud-lit frames are left out of the stacked pictures, and eclipticam leaves its cloudiest half-hours behind altogether.</p>
    <p>Next come the pictures. Stacking keeps the brightest value each pixel saw all night, which draws star trails. Sliding a ten-minute stack through the night makes a film. On clear enough nights, the software matches the stars it sees to a star catalogue, works out exactly where the camera was pointing, then turns each frame back against the Earth&rsquo;s rotation so the stars stay as points.</p>
    <p>Muppet does most of this, and eclipticam makes one camera&rsquo;s pictures itself. In winter everything is usually on the website by late morning. A situation report, the <a href="/astro" style="color: var(--accent);">sitrep</a>, is refreshed every 15 minutes and says what is done, running or queued.</p>
    <p>The pipeline is my own, mostly Python. It stands on free software: NumPy, SciPy, Astropy, OpenCV, Pillow and Matplotlib for the sums and pictures, PyEphem for the Sun, and FFmpeg for the films.</p>

    <div class="footer"><a href="/astro">&larr; Astro</a> &middot; <a href="/astro/project">The Project Explained</a> &middot; <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''


def render_astro_hub(*, theme_css_js, dark_chart_url=None, sitrep_html=""):
    cards = "".join(_card(c) for c in HUB_TOP) + _camera_cards()
    # Last night's darkness is the news: it leads the page, above the sitrep
    # (Peter 11-24, 12-21: the graph he looks at every morning).
    dark_html = ""
    if dark_chart_url:
        dark_html = (f'<a class="dark-chart" href="/astro/astrocam">'
                     f'<img src="{dark_chart_url}" alt="How dark the sky was '
                     f'overnight: the last week of nights from the Astro Camera"></a>'
                     f'<div class="dark-cap">From the Astro Camera, the last week of nights. '
                     f'Lower is darker. <a href="/astro/astrocam/nights">Earlier weeks</a></div>')
    collections = "".join(_card(c) for c in COLLECTIONS)
    historical = ('<h2 class="section">Historical</h2>'
                  + "".join(_card(c) for c in HISTORICAL))
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Astro</title>
  {theme_css_js}
  <style>
    body {{ font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }}
    .container {{ max-width: 800px; margin: 0 auto; }}
    h1 {{ text-align: center; font-size: 1.6rem; margin: 1.5rem 0 0.3rem; }}
    .subtitle {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 0.8rem; }}
    .intro {{ color: var(--text-secondary); font-size: 0.85rem; line-height: 1.5; margin: 0 0 1.5rem; }}
    .dark-chart img {{ display: block; width: 100%; height: auto; background: #fff; border-radius: 12px; }}
    .dark-cap {{ color: var(--text-secondary); font-size: 0.85rem; text-align: center; margin: 0.4rem 0 1.5rem; }}
    .dark-cap a {{ color: var(--accent); text-decoration: none; }}
    .cam-card {{ display: block; background: var(--card-bg); padding: 1rem; margin-bottom: 0.75rem; text-decoration: none; color: inherit; }}
    .cam-card:hover {{ opacity: 0.85; }}
    .cam-title {{ font-size: 1.05rem; font-weight: 600; color: var(--accent); }}
    .cam-desc {{ font-size: 0.85rem; color: var(--text-secondary); margin: 0.4rem 0 0; line-height: 1.5; }}
    .section {{ font-size: 1.3rem; font-weight: 600; color: var(--text-secondary); margin: 1.6rem 0 0.6rem; }}
    .badge {{ display: inline-block; margin-left: 0.5rem; padding: 0.1rem 0.5rem; font-size: 0.85rem; font-weight: 400; color: var(--text-secondary); background: var(--divider, #2C2C2E); border-radius: 6px; vertical-align: middle; }}
    .footer {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin: 2rem 0 1rem; }}
    .sr-head {{ color: var(--text-secondary); font-size: 0.85rem; margin: 0 0 0.4rem; }}
    .sr-warn {{ color: var(--warning); font-size: 0.85rem; margin: 0 0 0.6rem; }}
    .sr-act {{ list-style: none; padding: 0; margin: 0 0 0.8rem; font-size: 0.85rem; line-height: 1.5; }}
    .sr-rows {{ background: var(--card-bg); border-radius: 12px; padding: 0.3rem 0.8rem; margin-bottom: 1.5rem; }}
    .sr-row {{ display: flex; align-items: center; gap: 0.5rem; padding: 0.4rem 0; text-decoration: none; color: inherit; font-size: 0.85rem; border-bottom: 1px solid var(--divider); }}
    .sr-row:last-child {{ border-bottom: none; }}
    .sr-row .sw {{ flex: none; width: 0.7rem; height: 0.7rem; border-radius: 50%; }}
    .sr-name {{ font-weight: 600; color: var(--accent); }}
    .sr-row .sr-last {{ margin: 0 0 0 auto; text-align: right; color: var(--text-secondary); }}
    .sr-row .sr-bad {{ color: var(--error); }}
    .sr-chart {{ margin-bottom: 1.5rem; }}
    .sr-svg {{ display: block; width: 100%; height: auto; border-radius: 12px; }}
    .sr-cap {{ color: var(--text-secondary); font-size: 0.85rem; line-height: 1.4; margin-top: 0.3rem; }}
    .sr-late {{ margin-left: 0.5rem; padding: 0.05rem 0.45rem; font-size: 0.85rem; font-weight: 600; color: #000; background: var(--warning); border-radius: 6px; vertical-align: middle; }}
    .spark {{ display: block; width: 100%; height: auto; }}
    .footer a {{ color: var(--accent); text-decoration: none; }}
{_SCALE_CSS}
    .cam-pair {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 0.75rem; margin-bottom: 0.75rem; }}
    .cam-pair .cam-card {{ margin-bottom: 0; }}
    .cam-spec {{ display: grid; grid-template-columns: auto 1fr; gap: 0.2rem 0.8rem; margin: 0.7rem 0 0; font-size: 0.85rem; line-height: 1.4; }}
    .cam-spec dt {{ color: var(--text-secondary); }}
    .cam-spec dd {{ margin: 0; }}
    .cam-dates {{ color: var(--text-secondary); font-size: 0.85rem; margin: 0.1rem 0 0.2rem; }}
    .latest-line {{ font-size: 0.85rem; color: var(--text-secondary); margin: 0.2rem 0 0.9rem; line-height: 1.6; }}
    .latest-line a {{ color: var(--accent); text-decoration: none; white-space: nowrap; }}
    :root[data-theme="light"] .subtitle, :root[data-theme="light"] .intro, :root[data-theme="light"] .cam-desc {{ color: var(--text); }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Astro</h1>
    <div class="subtitle">Long exposure, wide angle, automated astronomy.</div>
    {latest_links_html()}
    <p class="intro">Whilst Surbiton is hardly a dystopian concrete jungle, it does have a darkness score of about 18 mag/arcsec&sup2; as I measured it, so patience is very much required to see the astonishing beauty of the night sky. I should have a bumper sticker saying &ldquo;urban astronomers do it all night every night.&rdquo;</p>
{dark_html}
{sitrep_html}
{cards}
{collections}
{historical}
    <div class="footer">
      <a href="/astro/storage">Storage status</a> &middot;
      <a href="/contents">Home</a>
    </div>
  </div>
</body>
</html>'''


def render_astro_project(*, theme_css_js, startrails_url=None, deep_url=None,
                         detail_url=None, ba_urls=None):
    """/astro/project: the project explained, an article (also on Medium).

    Source text: writing/2026-11-21-medium-first.md. Images are presigned
    from ASTRO_BUCKET site/project-*.jpg by the caller; a missing one is
    left out rather than drawn broken.
    """
    def fig(url, alt, cap):
        if not url:
            return ""
        return (f'<figure><img src="{url}" alt="{alt}" loading="lazy">'
                f'<figcaption>{cap}</figcaption></figure>')

    trails = fig(startrails_url, "Star trails circling the pole over a London suburb",
                 "One clear night over a London suburb, 7-8 October 2026: "
                 "662 one-minute frames from a &pound;25 camera, combined into one picture. "
                 "As the Earth rotates, the stars trace concentric circular arcs, with Polaris near the pole. The dotted lines are aircraft. The field of view is about 75 by 42 degrees.")
    deep = fig(deep_url, "The same night derotated and stacked: many point-like stars",
               "The whole night with the sky's rotation removed: all 533 dark frames aligned and "
               "stacked. The northern Milky Way crosses the frame.")
    detail = fig(detail_url, "Close-up of the Milky Way band with dark dust lanes",
                 "Detail of the Milky Way band from the whole night's stack, enlarged two times.")

    ba_urls = ba_urls or {}
    steps = [("1", "1 minute"), ("3", "3 minutes"), ("10", "10 minutes"),
             ("30", "30 minutes"), ("night", "the whole night")]

    def grid(kind):
        cells = []
        for key, label in steps:
            url = ba_urls.get(f"{kind}-{key}")
            if url:
                cells.append(f'<a href="{url}"><img src="{url}" '
                             f'alt="{kind} view after {label}" loading="lazy"></a>')
        return f'<div class="ba-grid">{"".join(cells)}</div>' if cells else ""

    ba_close = grid("close")
    fan = {k: ba_urls.get(f"fan-{k}") for k in ("f1", "p25", "p50", "p75", "night")}
    strip_cells = "".join(
        f'<a href="{fan[k]}"><img src="{fan[k]}" alt="Stack after {lab} of the night" loading="lazy"></a>'
        for k, lab in (("p25", "a quarter"), ("p50", "half"), ("p75", "three quarters")) if fan[k])
    fan_figs = "\n    ".join(x for x in (
        fig(fan["f1"], "A single one-minute frame",
            "The first frame is a 60-second exposure, and it is very grainy: the gain is "
            "turned right up. Even a single minute's exposure "
            "shows far more stars than you can see with the naked eye."),
        (f'<div class="ba-grid fan3">{strip_cells}</div>'
         '<p class="cap">The patch of sky seen sweeps round Polaris, the graininess decreases '
         "and the structure of the Milky Way becomes clearer.</p>") if strip_cells else "",
        fig(fan["night"], "The whole night stacked",
            "The whole night: 533 frames, almost nine hours of exposure."),
    ) if x)
    ba_section = ""
    if ba_close:
        ba_section = (
            "<h2>From one minute to a whole night</h2>\n"
            "    <p>The same patch of sky after 1, 3, 10 and 30 minutes, and after the whole "
            "night. Every panel is processed and stretched identically, so only the number of "
            "frames changes. As frames add up, the speckle of noise fades and fainter stars "
            "appear. Beyond about ten minutes the speckle stops shrinking as fast as you would "
            "expect, because what remains is not noise: it is the combined glow of countless "
            "stars too faint to pick out singly, which more frames reveal rather than remove.</p>\n"
            f"    {ba_close}\n"
            '    <p class="cap">The Milky Way close-up at each step. The short dashes are stars '
            "moving during each 60-second exposure: the camera is fixed.</p>\n")
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>The project explained</title>
  {theme_css_js}
  <style>
    body {{ font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }}
    .container {{ max-width: 760px; margin: 0 auto; }}
    h1 {{ font-size: 1.6rem; margin: 1.5rem 0 0.4rem; line-height: 1.25; }}
    .subtitle {{ color: var(--text-secondary); font-size: 0.85rem; font-style: italic; margin-bottom: 1.2rem; }}
    h2 {{ font-size: 1.15rem; margin: 1.8rem 0 0.5rem; }}
    p, li {{ line-height: 1.6; font-size: 0.85rem; }}
    ul {{ padding-left: 1.2rem; }}
    figure {{ margin: 1.2rem 0; }}
    figure img {{ width: 100%; height: auto; display: block; border-radius: 12px; }}
    figcaption {{ color: var(--text-secondary); font-size: 0.85rem; margin-top: 0.4rem; line-height: 1.4; }}
    .ba-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 6px; margin: 1rem 0 0.3rem; }}
    .ba-grid.fan3 {{ grid-template-columns: repeat(3, 1fr); }}
    .ba-grid img {{ width: 100%; height: auto; display: block; border-radius: 8px; }}
    .cap {{ color: var(--text-secondary); font-size: 0.85rem; line-height: 1.4; margin: 0 0 1.2rem; }}
    a {{ color: var(--accent); text-decoration: none; }}
    .nav {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin: 2rem 0 1rem; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Too much light pollution for amateur astronomy where you live? Think again!</h1>
    <div class="subtitle">You can do it cheaply, without standing around outside</div>
    {trails}
    <p>Astrophotography advice starts with &ldquo;find a dark site&rdquo;. I live in leafy
    suburban south-west London; however, Heathrow and the M25/M4 motorways cause significant
    light pollution, and local street and house lights add to the constant sky glow. I also want to DIY as much as I can, and to spend money only where necessary. So back in the spring of 2026 I
    set out to see what I can see: if I cannot have a dark sky, I can have a long one. The
    cameras run every night on their own while I sleep.</p>

    <h2>A live project with daily updates</h2>
    <p>Over on my website, <a href="/astro">www.petergrecian.co.uk/astro</a>, there are automatic updates each morning of the previous night&#39;s results. It took two weeks to see my first star. The series of images below shows how far things have come since: the northern Milky Way, the view out towards the edge of our galaxy, away from its centre. It was made by rotating each image taken that night to undo the rotation of the Earth and adding them all up. The part of the sky the camera is looking at effectively moves through the sky as the night progresses, making a fan shape. It shows the dense band of our galaxy&#39;s disc, crossed by dark lanes of dust, some of it made by earlier generations of stars, where new ones may yet form.</p>
    {fan_figs}
    {detail}
    {ba_section}

    <h2>Results so far</h2>
    <ul>
      <li><b>18.1 mag/arcsec&sup2;</b>: the brightness of the sky here, measured by comparing what I see with published catalogues.</li>
      <li><b>662 one-minute frames</b> in a single night, captured, stacked and published completely unattended. That is my record so far, and it will grow as the nights get longer.</li>
      <li><b>Stars down to magnitude 9.7</b> in one night&#39;s stack, far below what the eye can see from the garden.</li>
      <li><b>8 cameras</b> experimented with so far, from a &pound;25 Pi camera to a Canon DSLR and a tabletop telescope.</li>
    </ul>
    <h2>DIY or Buy?</h2>
    <p>There are excellent automated telescopes costing less than &pound;500. Dwarflab make great instruments for astrophotography, and Sky-Watcher make telescopes for immediate viewing: a GoTo telescope. Celestron and Meade pioneered this technology for the hobbyist in the &rsquo;90s.</p>
    <p>My DIY approach has been led by my desire to use all my own software. I am a programmer after all. That has given me a topic to exercise my exploration of current programming techniques.</p>
    <p>Initially I used just the things I had to hand: a few old Raspberry Pis and a v1 camera. The most expensive thing I have bought is a big disk for storing the data, but it&rsquo;s the kind of thing I needed anyway. The next step is mechanicals, which I want to learn how to do.</p>
    <p>A city sky is not a dead end. It just asks for patience and software. Every night&#39;s results go up each morning at <a href="/astro">www.petergrecian.co.uk/astro</a>.</p>

    <div class="nav"><a href="/astro">&larr; Astro</a> &middot; <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''


def render_astro_stub(*, theme_css_js, title, image_url=None, caption=None, subnav_html=None):
    image_html = ""
    if image_url:
        cap = f'<div class="caption">{caption}</div>' if caption else ""
        image_html = f'<a href="{image_url}"><img class="sample" src="{image_url}" alt="{title} sample"></a>{cap}'

    subnav_part = f"{subnav_html}\n    " if subnav_html else ""
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  {theme_css_js}
  <style>
    body {{ font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }}
    .container {{ max-width: 900px; margin: 2rem auto; text-align: center; }}
    h1 {{ font-size: 1.6rem; margin-bottom: 0.25rem; }}
    .subtitle {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 1.5rem; }}
    .subnav {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 0.5rem; margin: 0 auto 1.5rem; max-width: 760px; }}
    .subnav-link {{ display: inline-block; padding: 0.4rem 0.85rem; font-size: 0.85rem; font-weight: 500; color: var(--text); background: var(--card-bg, #161616); border: 1px solid var(--divider, #2C2C2E); border-radius: 999px; text-decoration: none; transition: border-color 0.15s ease, color 0.15s ease; }}
    .subnav-link:hover {{ border-color: var(--accent, #007AFF); color: var(--accent, #007AFF); }}
    .subnav-link.active {{ background: var(--accent, #007AFF); border-color: var(--accent, #007AFF); color: #fff; }}
    .tag {{ color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 1.5rem; }}
    .sample {{ width: 100%; height: auto; background: #000; display: block; }}
    .caption {{ color: var(--text-secondary); font-size: 0.85rem; margin-top: 0.5rem; }}
    .nav {{ margin-top: 2rem; font-size: 0.85rem; }}
    .nav a {{ color: var(--accent); text-decoration: none; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>{title}</h1>
    <div class="tag">coming soon: sample frame</div>
    {subnav_part}{image_html}
    <div class="nav"><a href="/astro">&larr; Astro</a> &middot; <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''


# ---------------------------------------------------------------------------
# Live per-camera night pages (unify-cameras deliverables).
# Reads astro-berrylands-eu-west-1/<camera>/nights/<night>/: summary.json
# (schema 2 from astro/present/summary.py), brightness.png, max.jpg,
# derot.jpg; eclipticam files carry a v1_/v3w_ stem.


def _stat(label, value):
    return (f'<div class="stat"><div class="stat-v">{value}</div>'
            f'<div class="stat-l">{label}</div></div>')


def _hhmm(iso):
    """HH:MM from an ISO timestamp string, or '?'."""
    try:
        return iso.split("T")[1][:5]
    except (AttributeError, IndexError):
        return "?"


def _london_hhmm(iso):
    """HH:MM Europe/London from an ISO UTC timestamp, or '?'."""
    import datetime as _dt
    from zoneinfo import ZoneInfo
    try:
        t = _dt.datetime.fromisoformat(iso)
        return t.astimezone(ZoneInfo("Europe/London")).strftime("%H:%M")
    except (TypeError, ValueError):
        return "?"


# The night page as a story (Peter 2026-10-10: "make the page tell a
# story", and box each deliverable with a title so a caption cannot be read
# as belonging to the neighbouring video). The best result leads ("so it
# does not get missed", 2026-10-08); then the night in the order it was
# processed: how dark it was, what the camera saw, glow removed, sky held
# still, the whole night in one frame.
# (key, poster, title, caption). Order within each group is page order.
_HERO = (
    ("sweep-derot-deep.mp4", "poster-derot-deep.jpg", "The deep sky",
     "Every 10 minutes of the night, registered on the stars and averaged "
     "with aircraft clipped out: the faintest stars and the Milky Way's dark "
     "lanes. The steps below show how it was made."),
    ("sweep-detrans-deep.mp4", "poster-detrans-deep.jpg", "The deep sky",
     "Each 10 minute window's frames registered on the drifting stars and "
     "averaged, then the static scene's background removed: the faintest "
     "stars on a clean dark sky."),
)
_STEPS = (
    ("sweep-colour.mp4", "poster-colour.jpg", "What the camera saw",
     "The raw night: a 10 minute stack sliding on 1 minute per video frame. "
     "Dusk, cloud, aircraft and dawn all show here, five seconds for the "
     "whole night."),
    ("sweep-mono.mp4", "poster-mono.jpg", "What the camera saw, in grey",
     "The same windows in greyscale (the science view)."),
    ("sweep-glow.mp4", "poster-glow.jpg", "Sky glow removed",
     "The night's smooth glow from streetlights is fitted and subtracted "
     "from every frame, and the trees and roof are masked. Star trails "
     "wheel round the pole and the Milky Way survives."),
    ("sweep-detrans.mp4", "poster-detrans.jpg", "Stars held still",
     "Each 10 minute window undistorted and shifted with the sky's drift, "
     "so the 60 s streaks stack into one sharp, bright streak."),
    ("sweep-derot.mp4", "poster-derot.jpg", "Sky held still",
     "Each frame mapped onto the sky through a fitted model of the lens and "
     "turned back about the pole, so stars stay points. This shows the "
     "brightest of each window's frames once aircraft are clipped out; the "
     "average of the same frames is the deep sky above."),
)


# One-off notes on a night, added to the lede: (camera, night) -> sentence.
NIGHT_NOTES = {
    ("astrocam", "2026-10-09"):
        "A deliberate focus-test night: the lens stepped 1.10 to 1.40 and back "
        "all night to find the sharpest setting. Star sharpness barely changed "
        "across that range (about 1%); the lens is set to 1.25 from 10-10.",
    ("eclipticam-hq16", "2026-12-29"):
        "The first night of vertical steering: from 17:09 the camera was tilted "
        "by its new stepper mount, and from 17:12 it stayed all night at 35&deg; "
        "up, azimuth 202&deg;, as solved from the stars. It captured only from "
        "17:15 to 22:12 (a work light, then a full disk), and the sky was clear "
        "only from 22:00. This night's frames are for checking focus.",
}

# Sky surface brightness from darkest-sky stops (black 64, 60 s equivalent):
# astro-science's Gaia G calibration of 2026-09-21, 4.15 stops = 18.1
# mag/arcsec^2, one stop = 0.753 mag. Valid from the glass-window epoch
# (POSINDEX 3, 2026-08-20) at gain 1. camera -> (first night, mag, at stops).
# Zero points from astro-science (Gaia G, mail of 2026-10-31), newest last:
# (from_night, mag, at_stops, provisional). The astro repo's camera.json sky_mag
# holds the same values for the chart axes. hqfs has none until darks exist.
_ECLIPTICAM_V3W_MAG = [("2026-10-07", 17.8, 3.12, False)]
SKY_MAG = {
    # Glass window fitted 08-20, removed 10-17: 0.12 stops of throughput.
    "astrocam": [("2026-08-20", 18.1, 4.15, False),
                 ("2026-10-17", 18.1, 4.27, True)],
    "eclipticam": _ECLIPTICAM_V3W_MAG,
    "eclipticam-v3w": _ECLIPTICAM_V3W_MAG,
    # Star-based, astro-science 2026-12-13 (1511 Hipparcos stars, 12-11);
    # optics-only, so from 10-14. Replaces 17.8 @ 5.49, which was on the wrong basis.
    # 12-29..01-01: lens stopped down, 3.8x less light; star-based over four clear
    # hours (astro-hq16 2027-01-02), the 12-29 start inferred. From 01-02 the ring
    # is taken as reopened: provisional until the first clear night's stars.
    "eclipticam-hq16": [("2026-10-14", 15.56, 9.51, False),
                        ("2026-12-29", 17.80, 4.75, False),
                        ("2027-01-02", 15.56, 9.51, True)],
    "canon": [("2026-08-10", 18.1, 8.80, True)],
    # Provisional, matched to astrocam on clear moonless nights, not star-based
    # (astro xoverpi/camera.json sky_mag_notes, 2026-12-13).
    "xoverpi": [("2026-10-30", 18.1, 2.81, True)],
    "firstscope": [("2026-10-30", 18.1, 2.81, True)],
}
MAG_PER_STOP = 0.753


def _sky_cal(camera, night):
    found = None
    for cal in SKY_MAG.get(camera) or ():
        if (night or "") >= cal[0]:
            found = cal
    return found


def sky_mag(camera, night, stops):
    """mag/arcsec^2 (Gaia G, about visual) or None when uncalibrated."""
    cal = _sky_cal(camera, night)
    if not cal or not isinstance(stops, (int, float)):
        return None
    return cal[1] - MAG_PER_STOP * (stops - cal[2])


def _mag_value(camera, night, mag, places=1):
    """A provisional zero point reads as approximate wherever it is shown."""
    cal = _sky_cal(camera, night)
    return f'{"&asymp;" if cal and cal[3] else ""}{mag:.{places}f}'


def sky_text(camera, night, stops):
    """A night's darkness as the site always states it: mag/arcsec^2 where the
    camera has a zero point, and bits (one bit = one stop = twice the light)."""
    if not isinstance(stops, (int, float)):
        return f"{stops}" if stops is not None else ""
    m = sky_mag(camera, night, stops)
    bits = f"{stops:.1f} bits"
    if m is None:
        return bits
    return f"{_mag_value(camera, night, m)} mag/arcsec&sup2; &middot; {bits}"


# Darkest-sky stops (above black, as shown) below which a night reads clear.
CLEAR_BELOW_STOPS = {"astrocam": 6.0}


# The night still's full-screen zoomable view: real full screen, because filling
# the page alone gives up too much of a phone to Chrome's bars (Peter, 2026-11-01).
# Pinch and double tap zoom; the only control is Close, so nothing covers the picture.
# Swipe sideways for the next or previous night: in the viewer, unzoomed, it swaps the
# picture and stays full screen, and Close lands on the page of the night being shown;
# on the page it opens that night's page. A night with no still is skipped. The last
# in the set is every night on one sky: it has no page of its own, so it opens in the
# viewer and Close returns to the page you started on.
# With a mouse (hover and a fine pointer) there are also buttons, on the page and in
# the viewer: earlier, later, and all nights (Peter, 2026-11-02). A phone gets none.
_STILL_VIEWER = r"""
<style>
.stillbar { display:flex; margin:10px 0 4px; }
.stillbar button, .stillview button { background:#2C2C2E; color:#E0E0E0; border:0; border-radius:8px; min-height:40px; min-width:44px; padding:0 12px; font-size:15px; }
.stillbar .stillfull { margin-left:auto; background:#007AFF; color:#fff; }
.stillview { position:fixed; inset:0; z-index:1000; overflow:hidden; touch-action:none; display:none; }
.stillview.open { display:block; }
.stillview img { position:absolute; left:0; top:0; max-width:none; width:auto; height:auto; transform-origin:0 0; user-select:none; -webkit-user-drag:none; }
.stillview button { position:absolute; top:calc(8px + env(safe-area-inset-top)); right:8px; background:rgba(0,0,0,.6); }
.stillview .stillday { position:absolute; top:calc(16px + env(safe-area-inset-top)); left:12px; color:#E0E0E0; font-size:15px; background:rgba(0,0,0,.6); border-radius:8px; padding:4px 10px; opacity:0; transition:opacity .4s; pointer-events:none; }
.stillview .stillday.on { opacity:1; }
.stillimg { touch-action:pan-y pinch-zoom; }
.stillbar .stillnav, .stillview .stillnav { display:none; }
.stillbar .stillnav { margin-right:6px; }
.stillview .stillnav { background:rgba(0,0,0,.6); }
.stillview .stillprev, .stillview .stillnext { top:50%; transform:translateY(-50%); font-size:24px; min-height:64px; }
.stillview .stillprev { left:8px; right:auto; }
.stillview .stillnext { right:8px; }
.stillview .stillall { right:auto; left:50%; transform:translateX(-50%); }   /* top, level with Close: the bottom is the still's scale bar and caption */
@media (hover: hover) and (pointer: fine) {
  .stillbar .stillnav, .stillview .stillnav { display:inline-block; }
}
</style>
<script>
(function () {
  var img = document.querySelector('.stillimg'), bar = document.querySelector('.stillbar');
  if (!img || !bar) return;
  var view = document.createElement('div');
  view.className = 'stillview';
  view.style.background = img.dataset.surround || '#000';
  view.innerHTML = '<img alt=""><div class="stillday"></div><button class="stillclose">Close</button>'
    + '<button class="stillnav stillprev" title="earlier night (left arrow)">&lsaquo;</button>'
    + '<button class="stillnav stillnext" title="later night (right arrow)">&rsaquo;</button>'
    + '<button class="stillnav stillall">All nights</button>';
  document.body.appendChild(view);
  var big = view.querySelector('img'), f = 1, z = 1, tx = 0, ty = 0;
  big.src = img.src; big.draggable = false;
  big.onload = fit;
  var nights = JSON.parse(img.dataset.nights || '[]'), base = img.dataset.base || '';
  var home = img.dataset.night, cur = home, dayEl = view.querySelector('.stillday'), dayT = 0;
  function at() { for (var i = 0; i < nights.length; i++) if (nights[i].n === cur) return i; return -1; }
  function say(text) {
    dayEl.textContent = text; dayEl.classList.add('on');
    clearTimeout(dayT); dayT = setTimeout(function () { dayEl.classList.remove('on'); }, 2000);
  }
  function neat(n) {
    var i = at();
    if (i >= 0 && nights[i].label) return nights[i].label;
    return new Date(n + 'T12:00:00Z').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Europe/London' });
  }
  function preload() {   // the neighbours, so a swipe is instant
    var i = at();
    [i - 1, i + 1].forEach(function (j) { if (nights[j]) new Image().src = nights[j].u; });
  }
  function step(dir) {   // +1 later, -1 earlier; skips a night whose still does not load
    var i = at() + dir;
    (function attempt() {
      if (!nights[i]) { say(dir > 0 ? 'No later night' : 'No earlier night'); return; }
      var t = new Image();
      t.onload = function () {
        cur = nights[i].n; big.src = nights[i].u;
        view.style.background = nights[i].s || '#404040';
        say(neat(cur)); preload();
      };
      t.onerror = function () { i += dir; attempt(); };
      t.src = nights[i].u;
    })();
  }
  // Swipe on the page's own picture: that night's page, which opens with the still.
  var sx = null, sy = 0;
  img.addEventListener('touchstart', function (e) {
    sx = e.touches.length === 1 ? e.touches[0].clientX : null; sy = e.touches[0].clientY;
  }, { passive: true });
  img.addEventListener('touchend', function (e) {
    if (sx === null) return;
    var dx = e.changedTouches[0].clientX - sx, dy = e.changedTouches[0].clientY - sy; sx = null;
    if (Math.abs(dx) < 60 || Math.abs(dx) < 1.5 * Math.abs(dy)) return;
    pageStep(dx < 0 ? 1 : -1);
  });
  function show(j) {   // in the viewer, nights[j], which has loaded
    cur = nights[j].n; big.src = nights[j].u;
    view.style.background = nights[j].s || '#404040'; say(neat(cur));
  }
  function pageStep(dir) {   // from the page: that night's page, or the viewer for one without
    var i = at();
    (function attempt(j) {   // same skip as the viewer: only go to a night that has a still
      if (!nights[j]) return;
      var t = new Image();
      t.onload = function () {
        if (!nights[j].label) { location.href = base + nights[j].n; return; }
        open(); show(j);
      };
      t.onerror = function () { attempt(j + dir); };
      t.src = nights[j].u;
    })(i + dir);
  }
  function allIndex() { for (var i = 0; i < nights.length; i++) if (nights[i].label) return i; return -1; }
  function showAll() {
    var j = allIndex();
    if (j < 0) { say('No all-nights picture yet'); return; }
    if (!view.classList.contains('open')) open();
    show(j); preload();
  }
  function render() {
    var W = view.clientWidth, H = view.clientHeight, s = f * z;
    var w = big.naturalWidth * s, h = big.naturalHeight * s;
    tx = w <= W ? (W - w) / 2 : Math.min(0, Math.max(W - w, tx));
    ty = h <= H ? (H - h) / 2 : Math.min(0, Math.max(H - h, ty));
    big.style.transform = 'translate(' + tx + 'px,' + ty + 'px) scale(' + s + ')';
  }
  function fit() {
    f = Math.min(view.clientWidth / (big.naturalWidth || 1), view.clientHeight / (big.naturalHeight || 1));
    z = 1; render();
  }
  function zoomAt(nz, cx, cy) {   // cx, cy stays put on screen; stops at 4 screen px per image px
    nz = Math.max(1, Math.min(4 / f, nz));
    tx = cx - (cx - tx) * nz / z; ty = cy - (cy - ty) * nz / z; z = nz; render();
  }
  function open() {
    view.classList.add('open'); document.body.style.overflow = 'hidden';
    history.pushState({ still: 1 }, '');
    if (view.requestFullscreen) view.requestFullscreen().catch(function () {});
    if (big.complete) fit();
    preload();
  }
  function shut() {
    view.classList.remove('open'); document.body.style.overflow = '';
    if (document.fullscreenElement) document.exitFullscreen().catch(function () {});
    var shown = nights[at()];
    if (cur !== home && shown && !shown.label) location.href = base + cur;   // the page should match the picture
  }
  img.closest('a').addEventListener('click', function (e) { e.preventDefault(); open(); });
  bar.querySelector('.stillfull').addEventListener('click', open);
  var later = allIndex() >= 0;
  bar.insertAdjacentHTML('afterbegin',
    '<button class="stillnav" data-d="-1" title="the earlier night\'s page">&lsaquo; Earlier</button>'
    + '<button class="stillnav" data-d="1" title="the later night\'s page">Later &rsaquo;</button>'
    + (later ? '<button class="stillnav" data-d="all">All nights</button>' : ''));
  bar.querySelectorAll('.stillnav').forEach(function (b) {
    b.addEventListener('click', function () { b.dataset.d === 'all' ? showAll() : pageStep(+b.dataset.d); });
  });
  view.querySelector('.stillclose').addEventListener('click', function () { history.back(); });
  view.querySelector('.stillprev').addEventListener('click', function () { step(-1); });
  view.querySelector('.stillnext').addEventListener('click', function () { step(1); });
  var allBtn = view.querySelector('.stillall');
  if (later) allBtn.addEventListener('click', showAll); else allBtn.remove();
  window.addEventListener('popstate', function () { if (view.classList.contains('open')) shut(); });
  window.addEventListener('resize', function () { if (view.classList.contains('open')) fit(); });
  document.addEventListener('keydown', function (e) {
    if (!view.classList.contains('open')) return;
    if (e.key === 'Escape' && !document.fullscreenElement) history.back();
    if (e.key === 'ArrowRight') step(1);
    if (e.key === 'ArrowLeft') step(-1);
  });
  document.addEventListener('fullscreenchange', function () {   // back gesture or Esc leaves full screen: close too
    if (view.classList.contains('open')) { if (document.fullscreenElement) fit(); else history.back(); }
  });
  view.addEventListener('wheel', function (e) { e.preventDefault(); zoomAt(z * Math.exp(-e.deltaY * 0.0015), e.clientX, e.clientY); }, { passive: false });
  // On the whole view, not the image, so fingers landing on the surround count too.
  var pts = {}, last = null, pinch = null, tapT = 0, moved = false, start = null, two = false;
  view.addEventListener('pointerdown', function (e) {
    if (e.target.closest('button')) return;
    view.setPointerCapture(e.pointerId); pts[e.pointerId] = [e.clientX, e.clientY]; moved = false;
    var ids = Object.keys(pts);
    if (ids.length === 1) { start = [e.clientX, e.clientY]; two = false; } else two = true;
    if (ids.length === 2) {
      var a = pts[ids[0]], b = pts[ids[1]];
      pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), z: z }; last = null; moved = true;
    } else last = pts[e.pointerId];
  });
  view.addEventListener('pointermove', function (e) {
    if (!(e.pointerId in pts)) return;
    pts[e.pointerId] = [e.clientX, e.clientY];
    var ids = Object.keys(pts);
    if (pinch && ids.length === 2) {
      var a = pts[ids[0]], b = pts[ids[1]];
      zoomAt(pinch.z * Math.hypot(a[0] - b[0], a[1] - b[1]) / pinch.d, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
    } else if (last) {
      var p = pts[e.pointerId];
      if (Math.hypot(p[0] - last[0], p[1] - last[1]) > 3) moved = true;
      if (moved) { tx += p[0] - last[0]; ty += p[1] - last[1]; last = p; render(); }
    }
  });
  function up(e) {
    if (!(e.pointerId in pts)) return;
    delete pts[e.pointerId];
    if (Object.keys(pts).length < 2) pinch = null;
    last = null;
    // Unzoomed, a one finger sideways swipe changes night; zoomed, the same drag pans.
    if (e.type === 'pointerup' && start && !two && z === 1 && Object.keys(pts).length === 0) {
      var dx = e.clientX - start[0], dy = e.clientY - start[1];
      if (Math.abs(dx) >= 60 && Math.abs(dx) >= 1.5 * Math.abs(dy)) step(dx < 0 ? 1 : -1);
    }
    if (e.type === 'pointerup' && !moved) {   // double tap: zoom in there, or back to fit
      var now = Date.now();
      if (now - tapT < 350) { if (z > 1) fit(); else zoomAt(4, e.clientX, e.clientY); tapT = 0; } else tapT = now;
    }
  }
  view.addEventListener('pointerup', up);
  view.addEventListener('pointercancel', up);
})();
</script>
"""


def _story_card(n, title, inner, cap, prov=""):
    num = f'<span class="cn">{n}</span>' if n else ""
    return (f'<section class="card"><h3>{num}{title}</h3>{inner}'
            f'<div class="caption">{prov}{cap}</div></section>')


def _video(url, poster, full):
    """Sweep player: .vz (zoom/pan, half speed; script in the page) + bar.
    data-full lets the first zoom swap in the full-res file."""
    data_full = f' data-full="{full}"' if full else ""
    return (f'<div class="vz"><video controls loop preload="metadata" '
            f'playsinline poster="{poster}"{data_full}>'
            f'<source src="{url}" type="video/mp4">'
            f'Your browser cannot play this clip.</video></div>'
            f'<div class="vzbar"><button data-a="out" title="zoom out">&minus;</button>'
            f'<span class="vzl">1&times;</span>'
            f'<button data-a="in" title="zoom in">+</button>'
            f'<button data-a="reset" title="reset zoom">fit</button>'
            f'<button data-a="play" title="play / pause">&#9199;</button>'
            f'<span class="vzs"><button data-r="0.25">&frac14;&times;</button>'
            f'<button data-r="0.5" class="on">&frac12;&times;</button>'
            f'<button data-r="1">1&times;</button></span></div>')


def _still_nights_attrs(sec, surround, still):
    """Attributes the still's viewer swipes with: this night's neighbours, oldest first."""
    around = sec.get("still_nights") or []
    night = sec.get("stamp_night") or ""
    items = [{"n": n, "u": u} for n, u in around]
    composite = sec.get("still_composite")
    if composite:
        items.append({"n": "all", "u": composite, "label": "All nights"})
    for item in items:
        if item["n"] == night:   # the page's own, which may not be the dark render
            item.update(u=still, s=surround)
    return (f'data-night="{night}" data-base="{sec.get("still_base", "")}" '
            f'data-nights="{html.escape(json.dumps(items), quote=True)}" ')


def _section(sec):
    """One subcam section: the night's story as titled cards."""
    s = sec.get("summary") or {}
    urls = sec.get("urls") or {}
    label = sec.get("label")
    anchor = f' id="{sec["anchor"]}"' if sec.get("anchor") else ""
    heading = f'<h2{anchor}>{label}</h2>' if label else ""
    prov = provenance(sec.get("stamp_camera"), sec.get("stamp_night"),
                      night=True)
    # Each sweep has its own poster (its mid frame); older nights fall back
    # to the shared thumb.jpg, then max.jpg.
    shared_poster = urls.get("thumb.jpg") or urls.get("max.jpg", "")

    def video_card(n, key, poster_key, title, cap):
        # Serve only the -web encode (1280 wide, faststart, capped at a few
        # MB). The full-res is NOT linked or swapped in on zoom any more
        # (2026-12-03): crawlers (Meta's above all) followed the full-res
        # links and pulled 150-650 MB files, ~25 GB/day of S3 egress.
        # Older nights without a web encode still play the full-res until
        # the backfill gives them one.
        web_url = urls.get(key.replace(".mp4", "-web.mp4"))
        url = web_url or urls.get(key)
        if not url:
            return None
        return _story_card(n, title, _video(url, urls.get(poster_key) or shared_poster,
                                      None), cap, prov)

    # --- the numbers, told as a sentence plus a stats strip
    anchor = s.get("anchor") if isinstance(s.get("anchor"), dict) else {}
    stops = s.get("stops")
    if stops is None:
        stops = anchor.get("stops")
    exptime = anchor.get("exptime")
    ref_exp = anchor.get("stops_ref_exptime")
    lede = []
    if s.get("n_frames"):
        e = f" of {exptime:.3g} s" if isinstance(exptime, (int, float)) else ""
        lede.append(f'{s["n_frames"]} frames{e}, '
                    f'{_london_hhmm(s.get("first_frame_utc"))} to '
                    f'{_london_hhmm(s.get("last_frame_utc"))} (London time).')
    if isinstance(stops, (int, float)):
        # Judged here from the number shown, not the pipeline's verdict: its
        # sky_clear_max_stops is 8, which called overcast 10-08 (7.07)
        # "clear". Peter 2026-10-10: clear is below 6. Cameras without a
        # threshold get no verdict.
        lim = CLEAR_BELOW_STOPS.get(sec.get("camera") or s.get("camera"))
        v = ("" if lim is None else
             ", so clear" if stops < lim else ", so cloudy")
        m = sky_mag(s.get("camera"), s.get("night"), stops)
        said = (f'{_mag_value(s.get("camera"), s.get("night"), m)} '
                f'mag/arcsec&sup2; ({stops:.2f} bits)' if m is not None
                else f'{stops:.2f} bits')
        lede.append(f'Darkest sky {said}{v}.')
    if (s.get("verdict") or "").lower() == "twilight-only":
        cut = (s.get("anchor") or {}).get("sun_cut_deg", -18)
        lede.append(f'All of it in twilight (sun above {cut:g}&deg;), '
                    f'so nothing was stacked.')
    note = NIGHT_NOTES.get((s.get("camera"), s.get("night")))
    if note:
        lede.append(note)
    stats = []
    if s.get("n_frames") is not None:
        stacked = s.get("n_stacked")
        v = (f'{stacked} / {s["n_frames"]}' if stacked is not None
             else f'{s["n_frames"]}')
        stats.append(_stat("frames in star trails / captured", v))
    # The route re-bases stops into s["stops"] (black level), so it wins
    # over the anchor's raw pipeline value.
    if stops is not None:
        sv = f'{stops:.2f}' if isinstance(stops, (int, float)) else f'{stops}'
        ref = (f' ({ref_exp:g} s equiv.)' if isinstance(ref_exp, (int, float))
               and isinstance(exptime, (int, float))
               and abs(ref_exp - exptime) > 0.5 else "")
        m = sky_mag(s.get("camera"), s.get("night"), stops)
        if m is not None:
            stats.append(_stat("darkest sky, mag/arcsec&sup2; (Gaia G)",
                               _mag_value(s.get("camera"), s.get("night"), m, 2)))
        stats.append(_stat(f"darkest sky, bits{ref}", sv))
    derot = s.get("derot")
    if derot:
        w = derot.get("window_utc") or [None, None]
        stats.append(_stat("derot window (UTC)",
                           f'{_hhmm(w[0])}&ndash;{_hhmm(w[1])}'))
        p = derot.get("pole_xy") or [0, 0]
        stats.append(_stat("pole (px)", f'({p[0]:.0f}, {p[1]:.0f})'))
    badpix = s.get("badpix")
    if badpix:
        # A count, not a percentage: the sensor corrects its own defects, so
        # this is ~1 in 2 million and the percentage always read 0.000%.
        nb = int(badpix.get("n_hot", 0)) + int(badpix.get("n_cold", 0))
        stats.append(_stat("bad pixels", f'{nb}'))
    env = s.get("env")
    if env:
        bt_min = env.get("box_temp_min")
        bt_max = env.get("box_temp_max")
        if bt_min is not None and bt_max is not None:
            stats.append(_stat("enclosure temp", f'{bt_min:.1f}&ndash;{bt_max:.1f} &deg;C'))
        rh_min = env.get("box_rh_min")
        rh_max = env.get("box_rh_max")
        if rh_min is not None and rh_max is not None:
            stats.append(_stat("relative humidity", f'{rh_min:.0f}&ndash;{rh_max:.0f}%'))
    stats_html = f'<div class="stats">{"".join(stats)}</div>' if stats else ""

    cards = []
    n = 0
    # Dark grey outside the arch, the arch untouched (Peter, 2026-11-01); nights
    # without that render stay on black.
    dark = urls.get("night-still-annotated-dark.jpg")
    still = dark or urls.get("night-still-annotated.jpg") or urls.get("night-still.jpg")
    if still:
        surround = "#404040" if dark else "#000"
        cards.append(_story_card(
            None, "The night held still",
            f'<a href="{still}"><img class="stillimg" data-surround="{surround}" src="{still}" '
            f'{_still_nights_attrs(sec, surround, still)}'
            f'alt="the night\'s frames turned about the pole and stacked"></a>'
            '<div class="stillbar"><button class="stillfull">Full screen</button></div>'
            + _STILL_VIEWER,
            "The night's frames, each turned about the celestial pole so the "
            "stars stay put, then stacked. The arch is the sky the field swept "
            "out as the Earth turned: evening bottom left, dawn bottom right. "
            "The times show where the centre of the field was at each hour, "
            "London time. The pole and Polaris are placed from a plate solve "
            "of the stars. Swipe the picture sideways (or, with a mouse, use the "
            "buttons or arrow keys) for the next or previous night; the last in "
            "the set is every night on one sky.", prov))
    for key, poster_key, title, cap in _HERO:
        c = video_card(None, key, poster_key, title, cap)
        if c:
            cards.append(c)
            break

    bright = urls.get("brightness.png")
    if bright or stats_html or lede:
        n += 1
        img = (f'<a href="{bright}"><img src="{bright}" '
               f'alt="per-frame sky brightness"></a>' if bright else "")
        cards.append(_story_card(
            n, "How dark the night was",
            (f'<p class="lede">{" ".join(lede)}</p>' if lede else "")
            + stats_html + img,
            "Sky brightness of every frame (log&#8322;: one stop is twice "
            "the light). Dusk and dawn are the slopes at each end; cloud "
            "shows as a bump. The star-trail stack uses only frames within "
            "30% of the darkest 10 minutes, so twilight and cloud are left "
            "out of it. Left out is not thrown away: those frames still go "
            "into the videos.", prov))
    counts = urls.get("star-counts.png")
    if counts:
        n += 1
        cards.append(_story_card(
            n, "How faint it reached",
            f'<a href="{counts}"><img src="{counts}" alt="stars in the '
            f'covered sky, and those detected, by magnitude"></a>',
            "Every catalogued star in the sky the field covered (grey) against "
            "those detected in the night's stack (blue), by Gaia G magnitude. "
            "As focus improves, and on good nights, the blue bars creep to the "
            "right.", prov))
    for key, title, alt, cap in (
            ("sky-labelled.jpg", "What is in the deep sky",
             "the deep sky with the Milky Way's plane and bright stars marked",
             "One frame of the deep sky above, the one with the most of the "
             "Milky Way in view, with the plane of the galaxy drawn in orange "
             "(the thin lines are 10&deg; either side) and the bright stars named. "
             "Both are placed by the night's own fit of the lens to the stars."),
            ("hq16-in-v3w.jpg", "Where HQ16 points",
             "the wide view with the HQ16's narrow field outlined in yellow",
             "The v3 Wide's view near midnight, with the narrow field of the HQ "
             "camera and 16 mm lens outlined in yellow, from a plate solve of "
             "its own stars. The outline bends because the wide lens curves "
             "the edges of its view."),
            ("star-colours.png", "The colours of the stars",
             "our colour of each star against Gaia's",
             "Each star's colour as measured here, against the colour Gaia "
             "measured for the same star."),
            ("star-crops.jpg", "The brightest stars, close up",
             "the night's brightest stars, blue to red",
             "The night's brightest stars at the camera's own scale, from "
             "blue to red.")):
        url = urls.get(key)
        if url:
            n += 1
            cards.append(_story_card(
                n, title, f'<a href="{url}"><img src="{url}" alt="{alt}"></a>',
                cap, prov))
    fan = urls.get("fan-labelled.jpg")
    if fan:
        # astro-pipeline's whole-night sky canvas (astro-science #1107)
        n += 1
        web = urls.get("fan-labelled-web.jpg") or fan
        cards.append(_story_card(
            n, "The whole night on the sky",
            f'<a href="{fan}"><img src="{web}" alt="every frame of the night '
            f'placed on one map of the sky round Polaris"></a>',
            "Every frame of the night stacked onto one map of the sky. As "
            "the sky turns, the camera's view sweeps round Polaris, so the "
            "frame's edges draw arcs. The middle, seen all night, is the "
            "deepest. Tap for the full size.", prov))
    for key, poster_key, title, cap in _STEPS:
        c = video_card(n + 1, key, poster_key, title, cap)
        if c:
            n += 1
            cards.append(c)
    for key, title, cap in (
            ("derot.jpg", "Pole-derotated stack",
             "The darkest window's frames turned about the pole and stacked."),
            ("max.jpg", "The whole night in one frame",
             "The brightest value each pixel reached all night: every star "
             "draws its trail across the night.")):
        url = urls.get(key)
        if url:
            n += 1
            cards.append(_story_card(n, title,
                               f'<a href="{url}"><img src="{url}" alt="{title}"></a>',
                               cap, prov))
    return f'{heading}{"".join(cards)}'


def _short_date(d):
    """'17 Aug': %-d is glibc-only, so build the day number by hand."""
    return f'{d.day} {d.strftime("%b")}'


# Nights Peter picked out as dark and clear (2026-11-24, by eye; 11-25 swapped
# in 10-05, 11-14 and dropped 07-29, 10-25 after a check against sky-quality hours). The pipeline's
# verdict calls nearly every night "clear", so this is a hand list for now;
# /astro/<camera>/dark shows them. Add a night here to list it.
DARK_NIGHTS = {
    "astrocam": [
        "2026-06-21", "2026-06-24", "2026-06-28",
        "2026-07-14", "2026-07-19", "2026-07-21", "2026-07-26",
        "2026-08-05", "2026-08-06", "2026-08-07", "2026-08-09", "2026-08-11",
        "2026-08-12", "2026-08-13",
        "2026-09-17", "2026-09-20", "2026-09-21", "2026-09-24",
        "2026-10-05", "2026-10-07", "2026-10-13", "2026-10-17", "2026-10-21", "2026-10-27",
        "2026-11-12", "2026-11-13", "2026-11-14",
    ],
}


def astro_calendar_window(nights, *, week=None, month=None, show_all=False,
                          dark=None):
    """Pick which nights the calendar shows, plus its week/month nav lists.

    The calendar used to render every published night at once, which meant a
    presigned thumbnail per night and a page that got slower every night.
    It now shows one window at a time, the last 7 days by default, and
    links to the rest.

    nights: all published nights as 'YYYY-MM-DD' (any order).
    week:   'YYYY-MM-DD' start of a 7-day block (from the nav links).
    month:  'YYYY-MM'.
    show_all: render the full history (the /all escape hatch).
    dark:     a list of nights (DARK_NIGHTS) to show instead, newest first.

    Returns (selected, label, weeks, months):
      selected: nights to render, newest first
      label:    human description of the current window
      weeks:    [{'start', 'label', 'count', 'current'}] 7-day blocks
                anchored on the newest night, newest first
      months:   [{'key', 'label', 'count', 'current'}] months with nights
    """
    import datetime as _dt

    def _d(s):
        return _dt.date.fromisoformat(s)

    nights = sorted({n for n in nights if n}, reverse=True)
    if not nights:
        return [], '', [], []

    newest, oldest = _d(nights[0]), _d(nights[-1])

    # Weeks tile backwards from the newest night, so the default window is
    # always week block 0 and the blocks line up with the links.
    weeks = []
    for k in range((newest - oldest).days // 7 + 1):
        end = newest - _dt.timedelta(days=7 * k)
        start = end - _dt.timedelta(days=6)
        weeks.append({'start': start.isoformat(),
                      'label': f'{_short_date(start)}–{_short_date(end)}',
                      'count': sum(1 for n in nights
                                   if start <= _d(n) <= end)})

    months = [{'key': k, 'label': _d(f'{k}-01').strftime('%B %Y'),
               'count': sum(1 for n in nights if n.startswith(f'{k}-'))}
              for k in sorted({n[:7] for n in nights}, reverse=True)]

    current_week = current_month = None
    if dark is not None:
        dark = set(dark)
        selected, label = [n for n in nights if n in dark], 'dark nights'
    elif show_all:
        selected, label = list(nights), 'all nights'
    elif month:
        selected = [n for n in nights if n.startswith(f'{month}-')]
        label = _d(f'{month}-01').strftime('%B %Y')
        current_month = month
    else:
        # Both the explicit week links and the default window are 7-day
        # blocks; the default is simply the one ending on the newest night.
        end = _d(week) + _dt.timedelta(days=6) if week else newest
        start = end - _dt.timedelta(days=6)
        selected = [n for n in nights if start <= _d(n) <= end]
        label = ('last 7 days' if not week
                 else f'{_short_date(start)}–{_short_date(end)}')
        current_week = start.isoformat()

    for w in weeks:
        w['current'] = (w['start'] == current_week)
    for m in months:
        m['current'] = (m['key'] == current_month)
    return selected, label, weeks, months


def _render_calendar_bar(camera, window_label, weeks, months):
    """One compact line: which window you're looking at, and a way out.

    The full week/month lists used to sit here as two rows of chips, which
    grew unboundedly and pushed the actual thumbnails below the fold. They
    now live on /astro/<cam>/nights; this is just the link to it.
    """
    if not window_label and not weeks:
        return ''
    more = ''
    # Only worth an index if there's history beyond the window on screen.
    if len(weeks) > 1 or len(months) > 1:
        more = (f'<a class="more-link" href="/astro/{camera_path(camera)}/nights">'
                f'browse all nights &rarr;</a>')
    return (f'<div class="calendar-bar">'
            f'<span class="window-label">{window_label}</span>{more}</div>')


def render_astro_nights_index(*, theme_css_js, title, camera, weeks, months,
                              total_nights=0, n_dark=0):
    """Index of every published week and month for one camera.

    Deliberately thumbnail-free: it's a set of links, so it costs one S3
    read and no presigning at all, and stays the same size whether the
    camera has run for a month or a decade.
    """
    weeks, months = list(weeks), list(months)

    def _rows(items, href_of):
        if not items:
            return '<p class="empty">nothing published yet</p>'
        return ''.join(
            f'<a class="idx-row" href="{href_of(it)}">'
            f'<span class="idx-label">{it["label"]}</span>'
            f'<span class="idx-count">{it["count"]} '
            f'night{"" if it["count"] == 1 else "s"}</span></a>'
            for it in items)

    weeks_html = _rows(weeks, lambda w: f'/astro/{camera_path(camera)}/week/{w["start"]}')
    months_html = _rows(months, lambda m: f'/astro/{camera_path(camera)}/month/{m["key"]}')
    span = ''
    if weeks:
        span = (f'{total_nights} night{"" if total_nights == 1 else "s"} '
                f'across {len(months)} month'
                f'{"" if len(months) == 1 else "s"}')

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}: all nights</title>
  {theme_css_js}
  <style>
    body {{ font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }}
    .container {{ max-width: 700px; margin: 0 auto; }}
    h1 {{ text-align: center; font-size: 1.6rem; margin: 1rem 0 0.2rem; }}
    .subtitle {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 1.5rem; }}
    h2 {{ font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--text-secondary); margin: 1.6rem 0 0.5rem; font-weight: 500; }}
    .idx-row {{ display: flex; justify-content: space-between; align-items: center; padding: 0.65rem 0.9rem; background: var(--card-bg); border-radius: 12px; margin-bottom: 0.35rem; text-decoration: none; color: inherit; }}
    .idx-row:hover {{ opacity: 0.85; }}
    .idx-label {{ color: var(--accent); }}
    .idx-count {{ color: var(--text-secondary); font-size: 0.85rem; }}
    .empty {{ color: var(--text-secondary); font-size: 0.85rem; }}
    .jump {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 0.5rem; margin: -0.6rem 0 1rem; }}
    .jump a {{ padding: 0.4rem 0.85rem; font-size: 0.85rem; color: var(--accent); background: var(--card-bg); border: 1px solid var(--divider, #2C2C2E); border-radius: 999px; text-decoration: none; }}
    .jump a:hover {{ border-color: var(--accent); }}
    .all-link {{ display: block; text-align: center; padding: 0.7rem; margin-top: 1.2rem; background: var(--card-bg); border-radius: 12px; color: var(--accent); text-decoration: none; }}
    .footer {{ text-align: center; font-size: 0.85rem; margin: 2rem 0 1rem; }}
    .footer a {{ color: var(--accent); text-decoration: none; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>{title}</h1>
    <div class="subtitle">{span}</div>
    <nav class="jump">
      <a href="/astro/{camera_path(camera)}/all">all nights</a>
      <a href="#months">months</a>
      <a href="#weeks">weeks</a>
      {f'<a href="/astro/{camera_path(camera)}/dark">dark nights ({n_dark})</a>' if n_dark else ''}
    </nav>
    <h2 id="weeks">weeks</h2>
    {weeks_html}
    <h2 id="months">months</h2>
    {months_html}
    <a class="all-link" href="/astro/{camera_path(camera)}/all">every night on one page</a>
    <div class="footer"><a href="/astro/{camera_path(camera)}">&larr; last 7 days</a>
      &middot; <a href="/astro">Astro</a> &middot; <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''


# Per-camera subtitle for the calendar page. The renderer is shared by every
# camera, so the text is a parameter rather than a literal: eclipticam says
# what it actually is (Peter, 2026-09-19), the rest keep the original line
# until someone asks for them too.
CAMERA_SUBTITLES = {
    "eclipticam": "all night exposures and stacks",
    "astrocam": "night-by-night colour sweeps and stacks with a camera "
                "facing north and towards the pole and zenith",
}
CAMERA_SUBTITLES["eclipticam-hq16"] = CAMERA_SUBTITLES["eclipticam"]
CAMERA_SUBTITLES["firstscope"] = ("Night by night through the 76 mm Newtonian at "
                                  "prime focus")
DEFAULT_CAMERA_SUBTITLE = "night-by-night colour sweeps and stacks"

# Caption under the multi-night brightness plot; the default is used for
# cameras without their own.
BRIGHTNESS_CAPTIONS = {
    "astrocam": "brightness curves for a week.  "
                "Clouds are bright in the suburbs and overcast is about 8, "
                "deep darkness about 4.  4 stops or bits is 16x more photons.  The pedestal is 6 bits and must be greater "
                "than the electrical noise of the sensor.",
}
DEFAULT_BRIGHTNESS_CAPTION = "brightness of the sky"

# The rig itself, shown under the subtitle. Keys are in ASTRO_BUCKET and
# presigned by the caller (Peter's photos, 2026-09-24, EXIF stripped).
CAMERA_PHOTOS = {
    "astrocam": {"key": "site/astrocam-rig.jpg",
                 "alt": "The Astro Camera: a clear plastic box taped shut, "
                        "on a wooden arm outside the window above the garden",
                 "caption": "Pi 4 and v3 camera in a sandwich box from an "
                            "upstairs window.  The white triangle is a lens "
                            "cover driven by the Pi with an SG90 servo (not visible, "
                            "far outside of box).  The "
                            "lens is covered with a phone protector glass."},
    "eclipticam": {"key": "site/eclipticam-rig-20261014.jpg",
                   "alt": "The Ecliptic Camera: a Pi in a cardboard box on "
                          "the windowsill, two ribbon cables running to "
                          "cameras at the glass",
                   "caption": "Two cameras are mounted: the v3 Wide (IMX708) "
                              "taped at the glass above, and on the lower mount an HQ camera with a "
                              "16 mm C-mount lens, which has replaced the v1 and is "
                              "being commissioned."},
}


# Extra stills on a camera's page, below the rig photo, each in its own
# titled card. Keys are in the astro bucket.
CAMERA_VIEWS = {
    "eclipticam": [
        {"key": "site/eclipticam-v3w-hq16.jpg",
         "title": "The two cameras",
         "alt": "The v3 Wide view of the southern sky with the HQ16's much "
                "narrower field outlined in yellow, and the HQ16 frame beside it",
         "caption": "Left: the v3 Wide sees about 100&deg; of sky. The yellow "
                    "outline is where the HQ camera with its 16 mm lens points: "
                    "22 &times; 17&deg; around Aquarius and Capricornus, low in "
                    "the south. Right: the HQ16's own frame, taken at the same "
                    "moment. Both are single 60 s exposures from 13 Oct 2026, "
                    "22:30 London time; the outline comes from star-matching "
                    "both frames, and looks tilted because the wide lens bends "
                    "the edges of its view."},
    ],
}


NO_STACK_REASON = {
    "twilight-only": "twilight only",
    "cloudy": "cloudy",
}


def _no_thumb_text(s):
    """What a night card without a preview says: the capture window and why
    nothing was stacked, so a short capture reads as a gap and not as the
    pipeline failing."""
    n_frames = s.get("n_frames")
    if not n_frames:
        return "no preview"
    fu = s.get("frames_utc") or []
    span = ""
    if len(fu) == 2 and all(fu):
        span = f"capture {_london_hhmm(fu[0])}-{_london_hhmm(fu[1])}<br>"
    why = NO_STACK_REASON.get((s.get("verdict") or "").lower())
    return (f"{span}{n_frames} frames, not stacked"
            + (f" ({why})" if why else ""))


def render_eclipticam_subnav(active_slug):
    """Links between the two ecliptic cameras, their history and the hardware.
    No page for the Pi itself: visitors go to cameras, not hosts (Peter
    2027-01-01)."""
    tabs = [
        ("v3w", "/astro/eclipticam/v3w", "Wide camera"),
        ("hq16", "/astro/eclipticam/hq16", "Narrow camera"),
        ("history", "/astro/eclipticam/history", "History of the cameras"),
        ("hardware", "/astro/hardware", "Hardware and software"),
    ]
    items = []
    for slug, url, label in tabs:
        active_cls = " active" if slug == active_slug else ""
        items.append(f'<a href="{url}" class="subnav-link{active_cls}">{label}</a>')
    return f'<nav class="subnav">{"".join(items)}</nav>'


def _night_tier(summary):
    """How big a night's calendar tile is, from how much of it was dark
    (Peter 2026-12-13, idea 569): 30-min chunks darker than 16.5 mag/arcsec^2,
    the same verdict astro-storage culls raw frames by. 0 dark: tiny; 1-2:
    small; 3 or more but under half the night: medium; at least half: full.
    No figures (older index, uncalibrated camera): full, as before."""
    dc, n = summary.get("dark_chunks"), summary.get("chunks")
    if not isinstance(dc, int) or not isinstance(n, int) or n <= 0:
        return "full"
    if dc == 0:
        return "tiny"
    if dc <= 2:
        return "small"
    return "full" if dc * 2 >= n else "medium"


def render_astro_camera_calendar(*, theme_css_js, title, camera,
                                 nights_with_meta,
                                 combined_brightness_url=None,
                                 moon_net_url=None,
                                 sun_net_url=None,
                                 window_label='', weeks=(), months=(),
                                 subtitle=None, photo_url=None,
                                 view_urls=None, subnav_html=None):
    """Calendar of nights for a camera, newest first.

    nights_with_meta: list of {"night": "YYYY-MM-DD", "thumb_url": ...|None,
                               "summary": dict|None}
    combined_brightness_url: presigned URL of the multi-night overlay
        plot (or None: section is hidden if absent).
    moon_net_url: presigned URL of the accumulated moon-net image
        (or None: section is hidden if absent).
    sun_net_url: presigned URL of the accumulated sun-net image
        (or None: section is hidden if absent).
    Each card links to /astro/<camera>/night/<night>.
    Mirrors /starcam's per-night index in spirit but smaller scope.
    """
    if subtitle is None:
        subtitle = CAMERA_SUBTITLES.get(camera, DEFAULT_CAMERA_SUBTITLE)

    if camera in ("eclipticam", "eclipticam-hq16") and subnav_html is None:
        subnav_html = render_eclipticam_subnav(
            "hq16" if camera == "eclipticam-hq16" else "v3w")
    else:
        subnav_html = subnav_html or ""

    photo = CAMERA_PHOTOS.get(camera)
    photo_html = ''
    if photo and photo_url:
        cap = (f'<figcaption>{photo["caption"]}</figcaption>'
               if photo.get("caption") else '')
        photo_html = (f'<figure class="rig"><img src="{photo_url}" '
                      f'alt="{_esc(photo["alt"])}">{cap}</figure>')

    views_html = "".join(
        f'<section class="card view"><h3>{v["title"]}</h3>'
        f'<a href="{url}"><img src="{url}" alt="{_esc(v["alt"])}"></a>'
        f'<div class="caption">{v["caption"]}</div></section>'
        for v, url in zip(CAMERA_VIEWS.get(camera, []), view_urls or [])
        if url)

    # Accumulated across nights the page does not list, so camera only: a
    # guessed span would be wrong.
    cam_prov = provenance(camera)
    combined_html = ""
    if combined_brightness_url:
        combined_html = (
            f'<a href="{combined_brightness_url}">'
            f'<img class="combined" src="{combined_brightness_url}" '
            f'alt="per-night brightness curves overlaid"></a>'
            f'<div class="caption">{cam_prov}'
            f'{BRIGHTNESS_CAPTIONS.get(camera, DEFAULT_BRIGHTNESS_CAPTION)}'
            f'</div>')

    moon_net_html = ""
    if moon_net_url:
        moon_net_html = (
            f'<a href="{moon_net_url}">'
            f'<img class="moon-net" src="{moon_net_url}" '
            f'alt="accumulated moon tracks across the fixed field"></a>'
            f'<div class="caption">{cam_prov}moon net; each clear night the '
            f'moon traces a different known-position track across the fixed '
            f'sensor; the threads accumulate into a self-scanning '
            f'astrometric net</div>')

    sun_net_html = ""
    if sun_net_url:
        sun_net_html = (
            f'<a href="{sun_net_url}">'
            f'<img class="sun-net" src="{sun_net_url}" '
            f'alt="accumulated sun tracks across the fixed field"></a>'
            f'<div class="caption">{cam_prov}sun net: daytime solar tracks '
            f'(ND-filtered) across the same fixed sensor; a wide-baseline '
            f'companion to the moon net for pinning pointing &amp; '
            f'distortion</div>')

    bar_html = _render_calendar_bar(camera, window_label, list(weeks),
                                    list(months))
    # FirstScope's cards show the arch-shaped still whole, not cropped.
    thumb_css = (".night-thumb { aspect-ratio: 3 / 2; } "
                 ".night-thumb img { object-fit: contain; }"
                 if camera == "firstscope" else "")

    if not nights_with_meta:
        cards_html = ('<p class="empty">No nights in this window.</p>'
                      if weeks or months
                      else '<p class="empty">No nights published yet.</p>')
    else:
        cards = []
        for n in nights_with_meta:
            night = n["night"]
            thumb = n.get("thumb_url") or ""
            s = n.get("summary") or {}
            n_stacked = s.get("n_stacked")
            n_frames = s.get("n_frames")
            stops = s.get("stops")
            stats_parts = []
            if n_stacked is not None and n_frames is not None:
                stats_parts.append(f'{n_stacked}/{n_frames}')
            if stops is not None:
                stats_parts.append(sky_text(camera, night, stops))
            stats = " &middot; ".join(stats_parts)
            if thumb:
                poster = f'<img src="{thumb}" alt="{night}" loading="lazy">'
            else:
                poster = f'<div class="no-thumb">{_no_thumb_text(s)}</div>'
            tier = _night_tier(s)
            if tier in ("tiny", "small"):
                dc = s.get("dark_chunks") or 0
                stats = ("cloudy" if dc == 0 else
                         f"{dc * 30} min dark") + (f" &middot; {stats}" if tier == "small" and stats else "")
            cards.append(
                f'<a class="night-card tier-{tier}" href="/astro/{camera_path(camera)}/night/{night}">'
                f'<div class="night-thumb">{poster}</div>'
                f'<div class="night-meta"><span class="night-date">{night}</span>'
                f'<span class="night-stats">{stats}</span></div></a>')
        tiered = any(_night_tier(n.get("summary") or {}) != "full" for n in nights_with_meta)
        cards_html = (f'<div class="night-grid{" tiered" if tiered else ""}">'
                      f'{"".join(cards)}</div>')

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  {theme_css_js}
  <style>
    body {{ font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }}
    .container {{ max-width: 1100px; margin: 0 auto; }}
    h1 {{ text-align: center; font-size: 1.6rem; margin: 1rem 0 0.2rem; }}
    .subtitle {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 1.5rem; }}
    .subnav {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 0.5rem; margin: 0 auto 1.5rem; max-width: 760px; }}
    .subnav-link {{ display: inline-block; padding: 0.4rem 0.85rem; font-size: 0.85rem; font-weight: 500; color: var(--text); background: var(--card-bg, #161616); border: 1px solid var(--divider, #2C2C2E); border-radius: 999px; text-decoration: none; transition: border-color 0.15s ease, color 0.15s ease; }}
    .subnav-link:hover {{ border-color: var(--accent, #007AFF); color: var(--accent, #007AFF); }}
    .subnav-link.active {{ background: var(--accent, #007AFF); border-color: var(--accent, #007AFF); color: #fff; }}
    .night-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 0.75rem; }}
    .night-card {{ display: block; background: var(--card-bg); overflow: hidden; text-decoration: none; color: inherit; }}
    .night-grid.tiered {{ display: flex; flex-wrap: wrap; align-items: flex-start; }}
    .night-grid.tiered .night-card {{ flex: 1 1 280px; max-width: 360px; }}
    .night-grid.tiered .night-card.tier-medium {{ flex: 1 1 200px; max-width: 260px; }}
    .night-grid.tiered .night-card.tier-small {{ flex: 0 1 150px; }}
    .night-grid.tiered .night-card.tier-tiny {{ flex: 0 1 110px; }}
    .night-card.tier-small .night-meta, .night-card.tier-tiny .night-meta {{ font-size: 0.85rem; flex-wrap: wrap; }}
    .night-card.tier-tiny .night-thumb {{ opacity: 0.6; }}
    .night-card:hover {{ opacity: 0.85; }}
    .night-thumb {{ aspect-ratio: 2304 / 1064; background: #000; overflow: hidden; }}
    .night-thumb img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    .no-thumb {{ color: var(--text-secondary); font-size: 0.85rem; padding: 2rem; text-align: center; }}
    .night-meta {{ display: flex; justify-content: space-between; align-items: baseline; padding: 0.45rem 0.65rem; }}
    .night-date {{ font-weight: 600; font-size: 0.85rem; }}
    .night-stats {{ color: var(--text-secondary); font-size: 0.85rem; }}
    .rig {{ max-width: 480px; margin: 0 auto 1.5rem; }}
    .rig img {{ display: block; width: 100%; height: auto; border-radius: 12px; }}
    .card.view {{ background: var(--card-bg); border-radius: 12px; padding: 0.9rem; margin: 0 0 1.5rem; }}
    .card.view h3 {{ font-size: 1.05rem; font-weight: 600; margin: 0 0 0.7rem; }}
    .card.view img {{ display: block; width: 100%; height: auto; border-radius: 8px; }}
    .card.view .caption {{ color: var(--text-secondary); font-size: 0.85rem; line-height: 1.5; margin-top: 0.5rem; }}
    .rig figcaption {{ color: var(--text-secondary); font-size: 0.85rem; line-height: 1.5; margin-top: 0.5rem; }}
    .combined {{ width: 100%; height: auto; background: #fff; display: block; margin-bottom: 0.3rem; }}
    .moon-net, .sun-net {{ width: 100%; height: auto; background: #000; display: block; margin-bottom: 0.3rem; }}
    .caption {{ color: var(--text-secondary); font-size: 0.85rem; margin: 0 0 1.5rem; text-align: center; }}
    {PROV_CSS}
    .caption .prov {{ margin-bottom: 0.25rem; }}
    .empty {{ text-align: center; color: var(--text-secondary); }}
    .calendar-bar {{ display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; margin: 0.8rem 0 0.6rem; font-size: 0.85rem; }}
    .window-label {{ color: var(--text-secondary); }}
    .more-link {{ color: var(--accent); text-decoration: none; white-space: nowrap; }}
    .more-link:hover {{ opacity: 0.8; }}
    {thumb_css}
    .footer {{ text-align: center; font-size: 0.85rem; margin: 2rem 0 1rem; }}
    .footer a {{ color: var(--accent); text-decoration: none; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>{title}</h1>
    <div class="subtitle">{subtitle}</div>
    {subnav_html}
    {photo_html}
    {views_html}
    {combined_html}
    {moon_net_html}
    {sun_net_html}
    {bar_html}
    {cards_html}
    <div class="footer"><a href="/astro">&larr; Astro</a> &middot; <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''


def _eclipticam_night_cards(nights_with_meta, windowed=False,
                            camera="eclipticam-v3w"):
    """Night cards for one ecliptic camera; each links to its own night page."""
    if not nights_with_meta:
        cards_html = ('<p class="empty">No nights in this window.</p>'
                      if windowed
                      else '<p class="empty">No nights published yet.</p>')
    else:
        cards = []
        for n in nights_with_meta:
            night = n["night"]
            thumb = n.get("thumb_url") or ""
            s = n.get("summary") or {}
            n_stacked = s.get("n_stacked")
            n_frames = s.get("n_frames")
            stops = s.get("stops")
            stats_parts = []
            if n_stacked is not None and n_frames is not None:
                stats_parts.append(f'{n_stacked}/{n_frames}')
            if stops is not None:
                stats_parts.append(sky_text(camera, night, stops))
            stats = " &middot; ".join(stats_parts)
            if thumb:
                poster = f'<img src="{thumb}" alt="{night}" loading="lazy">'
            else:
                poster = f'<div class="no-thumb">{_no_thumb_text(s)}</div>'
            cards.append(
                f'<a class="night-card" href="/astro/{camera_path(camera)}/night/{night}">'
                f'<div class="night-thumb">{poster}</div>'
                f'<div class="night-meta"><span class="night-date">{night}</span>'
                f'<span class="night-stats">{stats}</span></div></a>')
        cards_html = f'<div class="night-grid">{"".join(cards)}</div>'
    return cards_html


def render_eclipticam_v3w_page(*, theme_css_js, title,
                               nights_with_meta=None,
                               comparison_url=None,
                               combined_brightness_url=None,
                               window_label='', weeks=(), months=()):
    """Dedicated page for the v3w wide view on the ecliptic camera."""
    subnav_html = render_eclipticam_subnav("v3w")
    subtitle = "Pi Camera Module 3 Wide (IMX708) &middot; 100&deg; field of view along the ecliptic"

    comparison_html = ""
    if comparison_url:
        comparison_html = f'''<section class="card view">
      <h3>Wide Field and Embedded Narrow Field</h3>
      <a href="{comparison_url}"><img src="{comparison_url}" alt="v3 Wide and HQ16 simultaneous exposures"></a>
      <div class="caption">Left: the v3 Wide field of view spans about 100&deg; of sky. The yellow outline marks where the narrow HQ16 camera points (22 &times; 17&deg; around Aquarius and Capricornus). Right: the HQ16 exposure taken at the exact same moment (13 Oct 2026, 22:30 London time).</div>
    </section>'''

    combined_html = ""
    if combined_brightness_url:
        combined_html = f'''<section class="card">
      <h3>Sky Brightness History</h3>
      <a href="{combined_brightness_url}"><img class="combined" src="{combined_brightness_url}" alt="per-night brightness curves overlaid"></a>
      <div class="caption">Multi-night overlay of sky brightness curves for the v3 Wide camera.</div>
    </section>'''

    bar_html = _render_calendar_bar("eclipticam", window_label, list(weeks), list(months))

    cards_html = _eclipticam_night_cards(nights_with_meta, bool(weeks or months))

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  {theme_css_js}
  <style>
    body {{ font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }}
    .container {{ max-width: 1100px; margin: 0 auto; }}
    h1 {{ text-align: center; font-size: 1.6rem; margin: 1rem 0 0.2rem; }}
    .subtitle {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 1.5rem; }}
    .subnav {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 0.5rem; margin: 0 auto 1.5rem; max-width: 760px; }}
    .subnav-link {{ display: inline-block; padding: 0.4rem 0.85rem; font-size: 0.85rem; font-weight: 500; color: var(--text); background: var(--card-bg, #161616); border: 1px solid var(--divider, #2C2C2E); border-radius: 999px; text-decoration: none; transition: border-color 0.15s ease, color 0.15s ease; }}
    .subnav-link:hover {{ border-color: var(--accent, #007AFF); color: var(--accent, #007AFF); }}
    .subnav-link.active {{ background: var(--accent, #007AFF); border-color: var(--accent, #007AFF); color: #fff; }}
    .card {{ background: var(--card-bg, #161616); border-radius: 12px; padding: 1.25rem; margin: 0 0 1.5rem; }}
    .card h2, .card h3 {{ font-size: 1.1rem; font-weight: 600; margin: 0 0 0.8rem; }}
    .card p {{ color: var(--text-secondary); font-size: 0.85rem; line-height: 1.55; margin: 0 0 0.8rem; }}
    .card p:last-child {{ margin-bottom: 0; }}
    .specs-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 0.75rem; margin-top: 0.8rem; }}
    .spec-item {{ display: flex; flex-direction: column; background: rgba(255, 255, 255, 0.03); padding: 0.65rem 0.85rem; border-radius: 8px; border: 1px solid var(--divider, #2C2C2E); }}
    .spec-label {{ font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--text-secondary, #8E8E93); margin-bottom: 0.25rem; }}
    .spec-value {{ font-size: 0.85rem; font-weight: 500; color: var(--text, #E0E0E0); }}
    .card.view img {{ display: block; width: 100%; height: auto; border-radius: 8px; }}
    .card.view .caption {{ color: var(--text-secondary); font-size: 0.85rem; line-height: 1.5; margin-top: 0.6rem; }}
    .combined {{ width: 100%; height: auto; background: #fff; display: block; margin-bottom: 0.3rem; border-radius: 8px; }}
    .night-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 0.75rem; }}
    .night-card {{ display: block; background: var(--card-bg); overflow: hidden; text-decoration: none; color: inherit; }}
    .night-card:hover {{ opacity: 0.85; }}
    .night-thumb {{ aspect-ratio: 2304 / 1064; background: #000; overflow: hidden; }}
    .night-thumb img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    .no-thumb {{ color: var(--text-secondary); font-size: 0.85rem; padding: 2rem; text-align: center; }}
    .night-meta {{ display: flex; justify-content: space-between; align-items: baseline; padding: 0.45rem 0.65rem; }}
    .night-date {{ font-weight: 600; font-size: 0.85rem; }}
    .night-stats {{ color: var(--text-secondary); font-size: 0.85rem; }}
    .empty {{ text-align: center; color: var(--text-secondary); padding: 2rem; }}
    .calendar-bar {{ display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; margin: 1.5rem 0 0.8rem; font-size: 0.85rem; }}
    .window-label {{ color: var(--text-secondary); }}
    .more-link {{ color: var(--accent); text-decoration: none; white-space: nowrap; }}
    .more-link:hover {{ opacity: 0.8; }}
    .footer {{ text-align: center; font-size: 0.85rem; margin: 2rem 0 1rem; }}
    .footer a {{ color: var(--accent); text-decoration: none; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>{title}</h1>
    <div class="subtitle">{subtitle}</div>
    {subnav_html}

    <section class="card">
      <h2>Camera and Optical Specifications</h2>
      <p>The v3 Wide camera provides continuous wide-angle surveillance of the southern sky along the celestial equator and ecliptic plane, monitoring planetary tracks, meteors, and seasonal constellations.</p>
      <div class="specs-grid">
        <div class="spec-item"><span class="spec-label">Sensor</span><span class="spec-value">Sony IMX708 (Camera Module 3 Wide)</span></div>
        <div class="spec-item"><span class="spec-label">Resolution</span><span class="spec-value">4608 &times; 2592 native (binned 2304 &times; 1296), 10-bit RGGB</span></div>
        <div class="spec-item"><span class="spec-label">Optics</span><span class="spec-value">Fixed focus at 3.30 dioptres (infinity), 120&deg; diagonal (99.3&deg; horizontal FOV)</span></div>
        <div class="spec-item"><span class="spec-label">Plate Scale</span><span class="spec-value">105.4 arcsec/photosite at centre (about 1.8 arcmin), ~1 arcmin near edges</span></div>
        <div class="spec-item"><span class="spec-label">Exposure</span><span class="spec-value">60 s continuous streaming subs, electronic black level 64 ADU</span></div>
        <div class="spec-item"><span class="spec-label">Target Field</span><span class="spec-value">South-facing window looking across the ecliptic path</span></div>
      </div>
    </section>

    {comparison_html}
    {combined_html}

    <h2 style="font-size: 1.2rem; margin: 1.8rem 0 0.5rem;">Nightly Archives</h2>
    {bar_html}
    {cards_html}

    <div class="footer"><a href="/astro">&larr; Astro</a> &middot; <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''


def render_eclipticam_hq16_page(*, theme_css_js, title, first_light_url=None,
                                nights_with_meta=None,
                                window_label='', weeks=(), months=()):
    """Dedicated page for the HQ16 narrow view on the ecliptic camera."""
    subnav_html = render_eclipticam_subnav("hq16")
    subtitle = "Raspberry Pi HQ Camera (IMX477) + 16 mm lens &middot; 22&deg; &times; 17&deg; narrow view"

    first_light_html = ""
    if first_light_url:
        first_light_html = f'''<section class="card view">
      <h3>First Light Comparison (13 October 2026)</h3>
      <a href="{first_light_url}"><img src="{first_light_url}" alt="HQ16 and v3w simultaneous exposures"></a>
      <div class="caption">Single 60 s exposures from 13 Oct 2026, 22:30 London time. Left: the v3 Wide view showing the 100&deg; field with the HQ16 field outlined in yellow. Right: the HQ16 frame, resolving the 22.4&deg; &times; 16.9&deg; region with 19.9 arcsec/photosite resolution.</div>
    </section>'''

    cards_html = _eclipticam_night_cards(nights_with_meta, bool(weeks or months),
                                         camera="eclipticam-hq16")
    bar_html = _render_calendar_bar("eclipticam-hq16", window_label, list(weeks), list(months))

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  {theme_css_js}
  <style>
    body {{ font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }}
    .container {{ max-width: 1000px; margin: 0 auto; }}
    h1 {{ text-align: center; font-size: 1.6rem; margin: 1rem 0 0.2rem; }}
    .subtitle {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 1.5rem; }}
    .subnav {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 0.5rem; margin: 0 auto 1.5rem; max-width: 760px; }}
    .subnav-link {{ display: inline-block; padding: 0.4rem 0.85rem; font-size: 0.85rem; font-weight: 500; color: var(--text); background: var(--card-bg, #161616); border: 1px solid var(--divider, #2C2C2E); border-radius: 999px; text-decoration: none; transition: border-color 0.15s ease, color 0.15s ease; }}
    .subnav-link:hover {{ border-color: var(--accent, #007AFF); color: var(--accent, #007AFF); }}
    .subnav-link.active {{ background: var(--accent, #007AFF); border-color: var(--accent, #007AFF); color: #fff; }}
    .card {{ background: var(--card-bg, #161616); border-radius: 12px; padding: 1.25rem; margin: 0 0 1.5rem; }}
    .card h2, .card h3 {{ font-size: 1.1rem; font-weight: 600; margin: 0 0 0.8rem; display: flex; align-items: center; }}
    .card p {{ color: var(--text-secondary); font-size: 0.85rem; line-height: 1.55; margin: 0 0 0.8rem; }}
    .card p:last-child {{ margin-bottom: 0; }}
    .badge {{ display: inline-block; margin-left: 0.6rem; padding: 0.15rem 0.55rem; font-size: 0.85rem; font-weight: 600; text-transform: uppercase; background: var(--accent, #007AFF); color: #fff; border-radius: 6px; }}
    .specs-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 0.75rem; margin-top: 0.8rem; }}
    .spec-item {{ display: flex; flex-direction: column; background: rgba(255, 255, 255, 0.03); padding: 0.65rem 0.85rem; border-radius: 8px; border: 1px solid var(--divider, #2C2C2E); }}
    .spec-label {{ font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--text-secondary, #8E8E93); margin-bottom: 0.25rem; }}
    .spec-value {{ font-size: 0.85rem; font-weight: 500; color: var(--text, #E0E0E0); }}
    .card.view img {{ display: block; width: 100%; height: auto; border-radius: 8px; }}
    .card.view .caption {{ color: var(--text-secondary); font-size: 0.85rem; line-height: 1.5; margin-top: 0.6rem; }}
    .night-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 0.75rem; }}
    .night-card {{ display: block; background: var(--card-bg); border-radius: 8px; overflow: hidden; text-decoration: none; color: inherit; }}
    .night-card:hover {{ opacity: 0.85; }}
    .night-thumb {{ aspect-ratio: 4 / 3; background: #000; overflow: hidden; }}
    .night-thumb img {{ width: 100%; height: 100%; object-fit: cover; display: block; }}
    .no-thumb {{ color: var(--text-secondary); font-size: 0.85rem; padding: 2rem; text-align: center; }}
    .night-meta {{ display: flex; justify-content: space-between; align-items: baseline; padding: 0.45rem 0.65rem; }}
    .night-date {{ font-weight: 600; font-size: 0.85rem; }}
    .night-stats {{ color: var(--text-secondary); font-size: 0.85rem; }}
    .empty {{ color: var(--text-secondary); }}
    .footer {{ text-align: center; font-size: 0.85rem; margin: 2rem 0 1rem; }}
    .footer a {{ color: var(--accent); text-decoration: none; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>{title}</h1>
    <div class="subtitle">{subtitle}</div>
    {subnav_html}

    <section class="card">
      <h2>Commissioning Status <span class="badge">Commissioning</span></h2>
      <p>The HQ16 camera was mounted on 13 October 2026, replacing the retired v1 camera on the windowsill rig. Fitted with a manual 16 mm C-mount lens, it looks directly into the southern sky around Aquarius and Capricornus, providing a narrow high-resolution view embedded within the wider ecliptic field.</p>
      <p>Night capture streams 60 s FITS frames directly to local SSD storage on the Pi. Frames are then shipped across the network to bigstore on muppet where nightly calibration, star alignment, and stacking take place. Nights are published from 13 October 2026, while focus and the lens mount are still being commissioned.</p>
    </section>

    <section class="card">
      <h2>Nights</h2>
      {bar_html}
      {cards_html}
    </section>

    {first_light_html}

    <section class="card">
      <h2>Solved Optical and Sensor Specifications</h2>
      <div class="specs-grid">
        <div class="spec-item"><span class="spec-label">Sensor</span><span class="spec-value">Sony IMX477 (12.3 MP, 1.55 &micro;m photosite pitch, 4056 &times; 3040 resolution), 12-bit RGGB Bayer</span></div>
        <div class="spec-item"><span class="spec-label">Optics</span><span class="spec-value">16 mm C-mount lens, manual focus, fixed aperture</span></div>
        <div class="spec-item"><span class="spec-label">Solved Plate Scale</span><span class="spec-value">19.9 arcsec per photosite (39.8 arcsec per 2&times;2 binned pixel)</span></div>
        <div class="spec-item"><span class="spec-label">Field of View</span><span class="spec-value">22.41&deg; horizontal &times; 16.85&deg; vertical (centre RA 332.5&deg;, Dec -10.0&deg; at transit)</span></div>
        <div class="spec-item"><span class="spec-label">Resolution Gain</span><span class="spec-value">More than 5&times; sharper than the v3 Wide field (19.9&Prime;/px vs 105.4&Prime;/px)</span></div>
        <div class="spec-item"><span class="spec-label">Buffer and Storage</span><span class="spec-value">Buffered to local SSD (/mnt/ssd/eclipticam-buffer/hq16), processed on muppet</span></div>
      </div>
    </section>

    <div class="footer"><a href="/astro">&larr; Astro</a> &middot; <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''


def render_eclipticam_history_page(*, theme_css_js, title, rig_photo_url=None,
                                   rig_old_url=None, rig_new_url=None):
    """Dedicated page for the history of the ecliptic cameras."""
    subnav_html = render_eclipticam_subnav("history")
    subtitle = "Evolution of the south-facing windowsill rig &middot; from v1 to dual wide/narrow cameras"

    # Support rig_photo_url for backwards compatibility
    rig_new_url = rig_new_url or rig_photo_url

    rig_cards = []
    if rig_old_url:
        rig_cards.append(f'''<section class="card view">
      <h3>The Old Rig: with the v1 Camera</h3>
      <a href="{rig_old_url}"><img src="{rig_old_url}" alt="Earlier ecliptic rig with v1 camera and v3 Wide"></a>
      <div class="caption">The earlier rig on the windowsill: the original v1 camera module (left) and v3 Wide module (right) taped directly to the window glass, with twin ribbon cables running to the Raspberry Pi in the cardboard box.</div>
    </section>''')
    if rig_new_url:
        rig_cards.append(f'''<section class="card view">
      <h3>The New Rig: with the 16 mm Big Lens</h3>
      <a href="{rig_new_url}"><img src="{rig_new_url}" alt="New ecliptic rig with 16 mm big lens and v3 Wide"></a>
      <div class="caption">The new dual-camera rig on the windowsill: the Raspberry Pi HQ Camera with its 16 mm C-mount lens (blue accent ring) on the lower mount, the v3 Wide module taped at the glass above it, and dual ribbon cables leading into the cardboard chassis.</div>
    </section>''')

    if len(rig_cards) > 1:
        cards_joined = "\n      ".join(rig_cards)
        rig_html = f'''<div class="rig-grid">
      {cards_joined}
    </div>'''
    elif len(rig_cards) == 1:
        rig_html = rig_cards[0]
    else:
        rig_html = ""

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  {theme_css_js}
  <style>
    body {{ font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }}
    .container {{ max-width: 1000px; margin: 0 auto; }}
    h1 {{ text-align: center; font-size: 1.6rem; margin: 1rem 0 0.2rem; }}
    .subtitle {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 1.5rem; }}
    .subnav {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 0.5rem; margin: 0 auto 1.5rem; max-width: 760px; }}
    .subnav-link {{ display: inline-block; padding: 0.4rem 0.85rem; font-size: 0.85rem; font-weight: 500; color: var(--text); background: var(--card-bg, #161616); border: 1px solid var(--divider, #2C2C2E); border-radius: 999px; text-decoration: none; transition: border-color 0.15s ease, color 0.15s ease; }}
    .subnav-link:hover {{ border-color: var(--accent, #007AFF); color: var(--accent, #007AFF); }}
    .subnav-link.active {{ background: var(--accent, #007AFF); border-color: var(--accent, #007AFF); color: #fff; }}
    .rig-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 1.5rem; margin-bottom: 1.5rem; }}
    .rig-grid .card {{ margin-bottom: 0; }}
    .card {{ background: var(--card-bg, #161616); border-radius: 12px; padding: 1.25rem; margin: 0 0 1.5rem; }}
    .card h2, .card h3 {{ font-size: 1.1rem; font-weight: 600; margin: 0 0 0.8rem; display: flex; align-items: center; justify-content: space-between; }}
    .card p {{ color: var(--text-secondary); font-size: 0.85rem; line-height: 1.55; margin: 0 0 0.8rem; }}
    .card p:last-child {{ margin-bottom: 0; }}
    .card.view img {{ display: block; width: 100%; height: auto; border-radius: 8px; }}
    .card.view .caption {{ color: var(--text-secondary); font-size: 0.85rem; line-height: 1.5; margin-top: 0.6rem; }}
    .badge {{ display: inline-block; padding: 0.15rem 0.55rem; font-size: 0.85rem; font-weight: 600; text-transform: uppercase; border-radius: 6px; }}
    .badge.active {{ background: #28cd41; color: #000; }}
    .badge.commissioning {{ background: var(--accent, #007AFF); color: #fff; }}
    .badge.retired {{ background: var(--divider, #2C2C2E); color: var(--text-secondary, #8E8E93); }}
    .era-date {{ font-size: 0.85rem; color: var(--text-secondary); font-weight: 400; }}
    .history-table {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; text-align: left; margin-top: 0.8rem; }}
    .history-table th, .history-table td {{ padding: 0.65rem 0.75rem; border-bottom: 1px solid var(--divider, #2C2C2E); }}
    .history-table th {{ color: var(--text-secondary); text-transform: uppercase; font-size: 0.85rem; letter-spacing: 0.05em; }}
    .footer {{ text-align: center; font-size: 0.85rem; margin: 2rem 0 1rem; }}
    .footer a {{ color: var(--accent); text-decoration: none; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>{title}</h1>
    <div class="subtitle">{subtitle}</div>
    {subnav_html}

    {rig_html}

    <section class="card">
      <h2>Era 1: The Original v1 Camera (OV5647) <span class="badge retired">Retired</span></h2>
      <div class="era-date">2024 to October 2026</div>
      <p style="margin-top: 0.6rem;">The original ecliptic camera used an OmniVision OV5647 sensor (Raspberry Pi Camera Module v1) with a stock 53.5&deg; lens. It operated in coadded mode, summing 10 frames per exposure with an electronic black level of 15.9 ADU per frame.</p>
      <p>It captured daytime stills and night exposures along the ecliptic, providing initial measurements of southern sky brightness and establishing continuous monitoring routines. When the v3 Wide arrived, the v1 was kept mounted on the chassis but left dormant until its retirement in October 2026.</p>
    </section>

    <section class="card">
      <h2>Era 2: The v3 Wide Camera (IMX708 Wide) <span class="badge active">Active</span></h2>
      <div class="era-date">June 2026 to Present</div>
      <p style="margin-top: 0.6rem;">In June 2026, the rig was upgraded with a Sony IMX708 sensor (Raspberry Pi Camera Module 3 Wide), opening up a massive 100&deg; slice of the southern sky.</p>
      <p>The v3 Wide captures continuous 60 s streaming integrations in Rice-compressed FITS. Astrometric plate solves confirmed a rectilinear gnomonic projection, and focus was calibrated to 3.30 dioptres for sharp star profiles across the full field. Over months of observation, it has tracked the retrograde loops of Saturn and Neptune across the zodiac and recorded meteor and satellite transients across the celestial equator.</p>
    </section>

    <section class="card">
      <h2>Era 3: Dual-Camera Rig with the HQ 16 mm <span class="badge commissioning">Commissioning</span></h2>
      <div class="era-date">13 October 2026 to Present</div>
      <p style="margin-top: 0.6rem;">In mid-October 2026, the dormant v1 module was unmounted from the windowsill rig. In its place, a Raspberry Pi High Quality Camera (Sony IMX477) paired with a 16 mm C-mount lens was fitted beside the v3 Wide.</p>
      <p>This transforms the installation into a true dual-camera instrument: the v3 Wide provides context and whole-sky monitoring across 100&deg;, while the HQ16 delivers a high-resolution narrow view (22&deg; &times; 17&deg;) with 19.9 arcsec/photosite resolution into the heart of the ecliptic. Both cameras buffer to a local solid-state drive to ensure continuous recording regardless of network conditions.</p>
    </section>

    <section class="card">
      <h2 style="margin-bottom: 0.6rem;">Hardware Comparison</h2>
      <div style="overflow-x: auto;">
        <table class="history-table">
          <thead>
            <tr>
              <th>Camera</th>
              <th>Sensor</th>
              <th>Lens / FOV</th>
              <th>Resolution</th>
              <th>Plate Scale</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td><strong>Eclipticam v1</strong></td>
              <td>OmniVision OV5647</td>
              <td>Stock 3.6 mm (53.5&deg;)</td>
              <td>2592 &times; 1944</td>
              <td>~74&Prime;/px</td>
              <td><span class="badge retired">Retired</span></td>
            </tr>
            <tr>
              <td><strong>Eclipticam v3w</strong></td>
              <td>Sony IMX708</td>
              <td>Wide-angle (99.3&deg;)</td>
              <td>4608 &times; 2592</td>
              <td>105.4&Prime;/px</td>
              <td><span class="badge active">Active</span></td>
            </tr>
            <tr>
              <td><strong>Eclipticam HQ16</strong></td>
              <td>Sony IMX477</td>
              <td>16 mm C-mount (22.4&deg;)</td>
              <td>4056 &times; 3040</td>
              <td>19.9&Prime;/px</td>
              <td><span class="badge commissioning">Commissioning</span></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <div class="footer"><a href="/astro">&larr; Astro</a> &middot; <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''


def _gib(n):
    """Human GiB/TiB from an int byte count."""
    n = int(n or 0)
    if n >= 1 << 40:
        return f"{n / (1 << 40):.1f} TB"
    if n >= 1 << 30:
        return f"{n / (1 << 30):.0f} GB"
    if n >= 1 << 20:
        return f"{n / (1 << 20):.0f} MB"
    return f"{n} B"


def render_astro_storage(*, theme_css_js, capacity, inventory, month=None,
                         show_all=False):
    """Storage status page: capacity bars + data inventory + archive tier.

    capacity:  [{host, fs, size_gb, used_gb, avail_gb, pct, updated_at}]
    inventory: [{night, loc, camera, host, path, storage_class, online,
                 bytes:{...}, verdict?, updated_at?, ...}]
    Both come straight from DynamoDB (numbers are Decimal: coerce to int).

    month: 'YYYY-MM' to show only that month's calendar/detail, or None for
    the latest month. Capacity/tiers/keepers are global on every page.
    """
    import datetime as _dt
    import re as _re

    def _i(v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return 0

    # Not shown here (the reporter stopped emitting these 2026-07-05, but
    # rows linger until each host has pruned): skycam (not astro data),
    # day-mode frames and the date-level deliverables (derived/disposable;
    # they stay on disk but are storage-page noise, peter 2026-07-05).
    inventory = [it for it in inventory
                 if it.get("camera") != "skycam"
                 and it.get("layout") != "mode:day"
                 and not str(it.get("camera", "")).endswith("-deliverables")]

    # Camera abbreviations are hardware-versioned (peter 2026-07-29): the grid
    # is denser and the version is meaningful (av3s + eos coming). Anything not
    # mapped falls through to its raw name so nothing silently disappears.
    CAM_ABBR = {
        "starcam": "sv1",          # star camera v1
        "astrocam": "av2",         # astro camera v2 (av3s soon)
        "eclipticam-v3w": "ev3w",  # the main eclipticam
        "eclipticam-v1": "ev1",    # rare
        # future, mapped ahead of first data so they render tidily on arrival:
        "astrocam-v3s": "av3s",
        "eos": "eos", "canon": "eos", "canon-eos": "eos",
    }

    def _cam_abbr(cam):
        c = str(cam or "?")
        if c in CAM_ABBR:
            return CAM_ABBR[c]
        # sweep/derived variants: eclipticam-v3w_sweep-colour -> ev3w-swcolour
        if "_sweep" in c:
            base = c.split("_sweep")[0]
            tail = c.split("_sweep", 1)[1].lstrip("-") or "sweep"
            return f'{CAM_ABBR.get(base, base)}-sw{tail[:4]}'
        return c

    # Sweeps/derivatives are hidden by default ("clean" grid = real captures);
    # ?all=1 reveals them. They live on the per-camera pages regardless.
    if not show_all:
        inventory = [it for it in inventory
                     if "_sweep" not in str(it.get("camera", ""))]

    def _tilde(p):
        """Display-only: /home/<user>/... -> ~/..."""
        return _re.sub(r"^/home/[^/]+/", "~/", str(p or ""))

    # Data-format legend for the starcam CSV/cold rows, whose `bytes` map
    # carries per-product keys instead of a scanner `fmt`. Dims/cadence are
    # starcam's (OV5647, raw ~3 s cadence measured from frame timestamps;
    # sum8 = 8 summed raws, sum2 = 2 summed 2x2-binned: see COLD_STORAGE.md).
    PRODUCT_DESC = {
        "raw_bayer": "raw mosaic 2592×1944 fits.fz ≈3 s",
        "binned": "bin2 1296×972 fits.fz ≈3 s",
        "raw_sum8": "sum8 mosaic 2592×1944 ≈24 s",
        "binned_sum2": "sum2 bin2 1296×972 ≈6 s",
    }

    def _res_label(rc):
        # 'full implied' for raw at native res; rows written by reporters
        # older than 2026-07-05 still carry the long label.
        return {"full mosaic": "mosaic"}.get(str(rc), str(rc))

    def _fmt_desc(it):
        """Human format line for one location row: the scanner's `fmt`
        (file type, dims, resolution class, frame count, cadence) when
        present, else the per-product breakdown from the bytes keys."""
        f = it.get("fmt") or {}
        if f:
            parts = [str(f.get("ext", "")).lstrip(".")]
            dims = f.get("dims") or []
            if len(dims) == 2:
                parts.append(f"{_i(dims[0])}×{_i(dims[1])}")
            if f.get("res_class"):
                parts.append(_res_label(f["res_class"]))
            if f.get("n_frames"):
                parts.append(f"{_i(f['n_frames'])} frames")
            if f.get("cadence_s"):
                parts.append(f"≈{_i(f['cadence_s'])} s/frame")
            return " · ".join(p for p in parts if p)
        b = it.get("bytes") or {}
        return " + ".join(PRODUCT_DESC[k] for k in PRODUCT_DESC if _i(b.get(k)))

    # --- Capacity bars, on a common ABSOLUTE scale --------------------------
    # Each disk's bar width is its total size against a shared full-scale axis
    # (default 1 TB = full width), so disks are visually comparable and you can
    # see at a glance what will fit where. The filled portion is used space;
    # the empty remainder of the bar is free space on that disk.
    cap = sorted(capacity, key=lambda c: _i(c.get("size_gb")), reverse=True)
    # Full-scale axis: at least 1 TB, or the biggest disk if larger.
    scale_gb = max([1024] + [_i(c.get("size_gb")) for c in cap])
    cap_rows = []
    for c in cap:
        size = _i(c.get("size_gb"))
        used = _i(c.get("used_gb"))
        avail = _i(c.get("avail_gb"))
        pct = _i(c.get("pct"))
        colour = ("var(--error, #FF3B30)" if pct >= 90 else
                  "var(--warning, #FF9500)" if pct >= 75 else
                  "var(--accent, #007AFF)")
        track_pct = 100.0 * size / scale_gb          # disk size vs axis
        used_pct = (100.0 * used / size) if size else 0  # used within the disk
        removable = ' <span class="removable">⏏ removable</span>' \
            if c.get("removable") else ""
        cap_rows.append(
            f'<div class="cap">'
            f'<div class="cap-head"><span class="cap-host">{c.get("host","?")}'
            f' <span class="cap-fs">{c.get("fs","")}</span>{removable}</span>'
            f'<span class="cap-num">{used} used &middot; '
            f'<b>{avail} GB free</b> &middot; {size} GB &middot; {pct}%</span></div>'
            f'<div class="axis"><div class="bar" style="width:{track_pct:.1f}%">'
            f'<div class="bar-fill" style="width:{used_pct:.1f}%;'
            f'background:{colour}"></div></div></div></div>')
    axis_tb = scale_gb / 1024
    cap_html = (
        f'<div class="axis-label">scale: full width = {axis_tb:.0f} TB</div>'
        + ("".join(cap_rows) or '<p class="empty">No capacity data.</p>'))

    # --- Inventory grouped by (night, camera), newest first -----------------
    # Grouping by night alone lumped DIFFERENT cameras' rows together: the
    # size-drift flag then compared astrocam's night against eclipticam's
    # and fired on every multi-camera night. Copies only means anything
    # within one camera's data.
    SC_LABEL = {"local": "local", "usb-stick": "USB stick",
                "deep-archive": "Deep Archive"}

    def _kind(it):
        # day vs night capture of the same date are DIFFERENT data, not
        # copies of each other (eclipticam records mode in the layout).
        return "day" if it.get("layout") == "mode:day" else "night"

    by_nc = {}
    for it in inventory:
        by_nc.setdefault(
            (it.get("night", "?"), it.get("camera", "?"), _kind(it)),
            []).append(it)

    # month paging: calendar + detail show one month; default to the latest.
    months = sorted({k[0][:7] for k in by_nc if len(k[0]) >= 7}, reverse=True)
    cur_month = month if month in months else (months[0] if months else None)
    # newest night first, cameras alphabetical within a night, day before night
    month_groups = sorted(
        sorted(k for k in by_nc if cur_month and k[0].startswith(cur_month)),
        key=lambda k: k[0], reverse=True)

    def _cam_label(cam, kind):
        a = _cam_abbr(cam)
        return f"{a}·day" if kind == "day" else a

    # archive-tier tallies
    n_local = sum(1 for it in inventory if it.get("storage_class") == "local")
    n_stick = sum(1 for it in inventory if it.get("storage_class") == "usb-stick")
    n_cold = sum(1 for it in inventory if it.get("storage_class") == "deep-archive")

    def _night_bytes(locs):
        return max((sum(_i(v) for v in (it.get("bytes") or {}).values())
                    for it in locs), default=0)

    # --- Status flags: a compact string per (night,camera) -----------------
    # Peter 2026-07-29: want keeper/squashed/etc. back, but as a terse flag
    # string ("K", "S", "Kq", "--") that stays narrow and takes new statuses.
    # Flags, in fixed display order (see STATUS_LEGEND below):
    #   K keeper · q squashable · S squashed · C cold-archived
    # Keeper = clearest CLEAR night of its ISO week per camera (retention
    # policy). Squashed = reduced sum8/sum2 products present. Add a status by
    # appending to STATUS_LEGEND and emitting its letter in _status_flags.
    SHRUNK_KEYS = ("raw_sum8", "binned_sum2")
    STATUS_LEGEND = [("K", "keeper"), ("q", "squashable"),
                     ("S", "squashed"), ("C", "cold-archived")]

    def _night_verdict(locs):
        for it in locs:
            v = (it.get("verdict") or "").lower()
            if v:
                return v
        return ""

    def _row_shrunk(it):
        return bool(it.get("shrunk")) or any(
            k in (it.get("bytes") or {}) for k in SHRUNK_KEYS)

    week_nights = {}   # (camera, isoweek) -> [(night, bytes, verdict)]
    for (night, cam, kind), locs in by_nc.items():
        if kind == "day":
            continue
        try:
            wk = _dt.date.fromisoformat(night).isocalendar()[:2]
        except ValueError:
            continue
        week_nights.setdefault((cam, wk), []).append(
            (night, _night_bytes(locs), _night_verdict(locs)))
    keepers = set()    # (camera, night)
    for (cam, wk), nights in week_nights.items():
        clear = [n for n in nights if n[2] == "clear"]
        if clear:
            keepers.add((cam, max(clear, key=lambda n: n[1])[0]))
        elif not any(n[2] for n in nights):
            keepers.add((cam, max(nights, key=lambda n: n[1])[0]))

    def _status_flags(night, cam, kind, locs):
        if kind == "day":
            return "--"      # retention policy is night-sky only
        shrunk = any(_row_shrunk(it) for it in locs)
        cold = any(it.get("storage_class") == "deep-archive" for it in locs)
        keep = (cam, night) in keepers
        flags = ""
        if keep:
            flags += "K"
        if shrunk:
            flags += "S"
        elif not keep:
            flags += "q"     # squashable = not keeper, not yet squashed
        if cold:
            flags += "C"
        return flags or "--"

    # --- Filesystem matrix: rows = night×camera, columns = filesystems ------
    # The page's job (peter 2026-07-29): answer "which filesystem is this
    # night on?" at a glance. Each column is one filesystem, abbreviated;
    # a row ticks the columns where that (night,camera) actually lives.
    # Columns are matched in order, first match wins, so every location
    # maps to exactly one column. `col` values are short abbreviations;
    # hover (title) gives the full host:path and storage class.
    #
    # To add a filesystem: append a (col, label, host, path_prefix, sc) row.
    # host/path_prefix/sc of None = wildcard. `title` is the tooltip.
    # Display order (peter 2026-07-29): live capture hosts first (mup, ecl),
    # then the consolidated store bs, then the rest. Matching is by
    # host+prefix+sc (disjoint), so column ORDER here is display-only and does
    # not affect which column a row lands in.
    FS_COLUMNS = [
        # col     full label                     host          path prefix              sc
        ("bs",   "muppet /mnt/bigstore",        "muppet",     "/mnt/bigstore",         "local"),
        ("mup",  "muppet ~ (home)",             "muppet",     "/home",                 "local"),
        ("ecl",  "eclipticam /mnt/ssd",         "eclipticam", None,                    "local"),
        ("bd",   "muppet /mnt/bigdisk",         "muppet",     "/mnt/bigdisk",          "local"),
        ("bd2",  "muppet /mnt/bigdisk2",        "muppet",     "/mnt/bigdisk2",         "local"),
        ("pd",   "muppet /mnt/photodisk",       "muppet",     "/mnt/photodisk",        "local"),
        ("pup",  "puppy ~ (home)",              "puppy",      None,                    "local"),
        ("ab",   "muppet ASTROBACKUP (USB)",    "muppet",     None,                    "usb-stick"),
        ("s3",   "AWS S3 Deep Archive",         "aws",        None,                    "deep-archive"),
    ]

    def _fs_col(it):
        """Which matrix column an inventory row belongs to (first match)."""
        host = it.get("host", "")
        path = str(it.get("path", ""))
        sc = it.get("storage_class", "local")
        for col, _label, chost, cprefix, csc in FS_COLUMNS:
            if chost is not None and host != chost:
                continue
            if csc is not None and sc != csc:
                continue
            if cprefix is not None and not path.startswith(cprefix):
                continue
            return col
        return None  # unmatched: surfaces as an "other" tick

    # Show ALL defined location columns, always (peter 2026-07-29: "we need
    # more columns for the locations"). With abbreviations the full set fits,
    # and an always-present column makes a MISSING copy visible: the point of
    # the grid. Unused-this-month columns get a dim header.
    used_cols = set()
    for night, cam, kind in month_groups:
        for it in by_nc[(night, cam, kind)]:
            c = _fs_col(it)
            if c:
                used_cols.add(c)
    col_order = [c for (c, *_r) in FS_COLUMNS]   # every column, in defined order
    col_meta = {c: (label, sc) for (c, label, _h, _p, sc) in FS_COLUMNS}

    # how many rows (cameras) each day has, so the day cell can rowspan them.
    from collections import Counter as _Counter
    day_rowcount = _Counter(k[0] for k in month_groups)
    day_seen = set()   # nights whose day cell has already been emitted

    mx_rows = []
    for night, cam, kind in month_groups:
        locs = by_nc[(night, cam, kind)]
        # map column -> bytes on that fs (for the cell tooltip)
        col_bytes = {}
        for it in locs:
            c = _fs_col(it)
            if not c:
                continue
            col_bytes.setdefault(c, 0)
            col_bytes[c] += sum(_i(v) for v in (it.get("bytes") or {}).values())
        n_copies = len(col_bytes)  # how many distinct filesystems hold it
        cells = []
        for ci, c in enumerate(col_order):
            zb = "mx-za" if ci % 2 == 0 else "mx-zb"  # vertical zebra per column
            if c in col_bytes:
                sc = col_meta[c][1]
                cells.append(
                    f'<td class="mx-hit mx-{sc} {zb}" '
                    f'title="{col_meta[c][0]}: {_gib(col_bytes[c])}">✓</td>')
            else:
                cells.append(f'<td class="mx-miss {zb}">·</td>')
        # one-copy nights are the fragile ones: flag the row
        lonely = ' mx-lonely' if n_copies <= 1 else ''
        biggest = _night_bytes(locs)
        status = _status_flags(night, cam, kind, locs)
        # night column: just the day-of-month: the month is fixed by the
        # selector/radio above, so 'YYYY-MM-' is redundant. Full date on hover.
        # The day cell rowspans across all that day's camera rows (emit once).
        day = night[8:10] if len(night) >= 10 else night
        if night in day_seen:
            day_cell = ""
        else:
            day_seen.add(night)
            span = day_rowcount[night]
            rs = f' rowspan="{span}"' if span > 1 else ""
            day_cell = f'<td class="mx-night"{rs} title="{night}">{day}</td>'
        mx_rows.append(
            f'<tr class="mx-row{lonely}">'
            + day_cell
            + f'<td class="mx-cam">{_cam_label(cam, kind)}</td>'
            f'<td class="mx-n">{n_copies}</td>'
            f'<td class="mx-st" title="{status}">{status}</td>'
            + "".join(cells)
            + f'<td class="mx-sz">{_gib(biggest)}</td></tr>')

    head_cols = "".join(
        f'<th class="mx-col {"mx-za" if ci % 2 == 0 else "mx-zb"}'
        f'{"" if c in used_cols else " mx-col-empty"}" '
        f'title="{col_meta[c][0]}">{c}</th>'
        for ci, c in enumerate(col_order))
    legend = " &middot; ".join(f"<b>{c}</b> {col_meta[c][0]}" for c in col_order)

    # --- Per-camera format footnotes ---------------------------------------
    # Format is a property of the CAMERA, not each night, so it lives here as
    # a footnote (peter 2026-07-29: "v3w is 5 GB mosaic 60s exposures") rather
    # than repeating down every row. For each camera shown this month, derive
    # a one-line spec (resolution class · dims · exposure/cadence) plus a
    # typical night size (median of that camera's night totals).
    import statistics as _stats
    cam_specs = {}   # display-cam -> (spec_line, typical_bytes)
    for (night, cam, kind), locs in by_nc.items():
        dcam = _cam_label(cam, kind)
        # gather a representative fmt + this night's total bytes
        fmt = next((it.get("fmt") for it in locs if it.get("fmt")), None) or {}
        nb = _night_bytes(locs)
        spec = cam_specs.get(dcam, {"fmt": {}, "sizes": []})
        if fmt and not spec["fmt"]:
            spec["fmt"] = fmt
        if nb:
            spec["sizes"].append(nb)
        cam_specs[dcam] = spec

    cams_this_month = []
    for night, cam, kind in month_groups:
        dcam = _cam_label(cam, kind)
        if dcam not in cams_this_month:
            cams_this_month.append(dcam)

    def _cam_spec_line(dcam):
        spec = cam_specs.get(dcam) or {}
        f = spec.get("fmt") or {}
        parts = []
        if f.get("res_class"):
            parts.append(_res_label(f["res_class"]))
        dims = f.get("dims") or []
        if len(dims) == 2:
            parts.append(f"{_i(dims[0])}×{_i(dims[1])}")
        if _i(f.get("cadence_s")):
            parts.append(f"{_i(f['cadence_s'])} s exposures")
        if f.get("ext"):
            parts.append(str(f["ext"]).lstrip("."))
        sizes = spec.get("sizes") or []
        typ = _gib(int(_stats.median(sizes))) if sizes else ""
        spec_txt = " · ".join(parts) if parts else "–"
        return f"{spec_txt}{(' · ~' + typ + '/night') if typ else ''}"

    cam_notes = "".join(
        f'<div class="cam-note"><b>{dcam}</b>: {_cam_spec_line(dcam)}</div>'
        for dcam in cams_this_month)
    cam_notes_html = (f'<div class="cam-notes">{cam_notes}</div>'
                      if cam_notes else "")
    # clean/all toggle for sweep derivatives
    _mo_path = f"/{cur_month}" if cur_month else ""
    toggle = (f'<a href="/astro/storage{_mo_path}">clean ✓</a> · '
              f'<a href="/astro/storage{_mo_path}?all=1">+ derivatives</a>'
              if not show_all else
              f'<a href="/astro/storage{_mo_path}">clean</a> · '
              f'<a href="/astro/storage{_mo_path}?all=1">+ derivatives ✓</a>')
    status_legend = " ".join(f"<b>{ch}</b> {lbl}" for ch, lbl in STATUS_LEGEND)
    cal_html = (
        '<table class="mx"><thead><tr>'
        '<th title="day of month">d</th><th>cam</th>'
        '<th class="mx-col" title="number of filesystems holding this night">#</th>'
        '<th class="mx-col" title="retention status">st</th>'
        + head_cols +
        '<th class="mx-col">size</th>'
        '</tr></thead><tbody>' + ("".join(mx_rows) or
        f'<tr><td colspan="{len(col_order)+5}" class="empty">'
        'No inventory this month.</td></tr>')
        + '</tbody></table>'
        f'<div class="axis-label"><span class="mx-toggle">{toggle}</span><br>'
        f'{legend}<br>'
        f'st: {status_legend} (– none) &middot; '
        '# = filesystems holding this night (dim col = none this month) &middot; '
        'orange row = only ONE copy.</div>')

    # month nav
    month_links = []
    for mo in months:
        cls = ' class="cur"' if mo == cur_month else ""
        month_links.append(f'<a{cls} href="/astro/storage/{mo}">{mo}</a>')
    month_nav = (f'<div class="months">{"".join(month_links)}</div>'
                 if month_links else "")

    # last-updated: newest updated_at across inventory + capacity
    ts = [_i(it.get("updated_at")) for it in inventory] + \
         [_i(c.get("updated_at")) for c in capacity]
    ts = [t for t in ts if t > 0]
    if ts:
        updated_str = _dt.datetime.fromtimestamp(
            max(ts), _dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    else:
        updated_str = "unknown"


    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Astro: Storage</title>
  {theme_css_js}
  <style>
    body {{ font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }}
    .container {{ max-width: 900px; margin: 0 auto; }}
    h1 {{ text-align: center; font-size: 1.6rem; margin: 1rem 0 0.2rem; }}
    h2 {{ font-size: 1.05rem; margin: 1.75rem 0 0.6rem; color: var(--text-secondary); }}
    .subtitle {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 1.5rem; }}
    .cap {{ margin-bottom: 0.8rem; }}
    .cap-head {{ display: flex; justify-content: space-between; align-items: baseline; font-size: 0.85rem; margin-bottom: 0.25rem; }}
    .cap-host {{ font-weight: 600; }}
    .cap-fs {{ color: var(--text-secondary); font-weight: 400; font-size: 0.85rem; }}
    .removable {{ font-size: 0.85rem; color: var(--accent); background: var(--card-bg); border-radius: 6px; padding: 0.05rem 0.35rem; }}
    .cap-num {{ color: var(--text-secondary); font-size: 0.85rem; }}
    .axis-label {{ color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 0.4rem; }}
    .axis {{ width: 100%; height: 14px; }}
    .bar {{ height: 14px; background: var(--divider, #2C2C2E); border-radius: 4px; overflow: hidden; min-width: 2px; }}
    .bar-fill {{ height: 100%; border-radius: 4px 0 0 4px; }}
    .tiers {{ display: flex; gap: 0.5rem; flex-wrap: wrap; justify-content: center; margin: 0.5rem 0 0.5rem; }}
    .tier {{ background: var(--card-bg); border-radius: 12px; padding: 0.5rem 0.9rem; text-align: center; min-width: 90px; }}
    .tier-v {{ font-size: 1.1rem; font-weight: 600; }}
    .tier-l {{ font-size: 0.85rem; color: var(--text-secondary); }}
    .night-row {{ background: var(--card-bg); border-radius: 12px; padding: 0.6rem 0.8rem; margin-bottom: 0.5rem; }}
    .night-hd {{ display: flex; align-items: center; gap: 0.5rem; margin-bottom: 0.35rem; }}
    .nr-night {{ font-weight: 600; }}
    .nr-cam {{ color: var(--text-secondary); font-size: 0.85rem; }}
    .loc {{ display: flex; justify-content: space-between; align-items: baseline; font-size: 0.85rem; padding: 0.15rem 0; border-top: 1px solid var(--divider, #2C2C2E); }}
    .loc-where {{ color: var(--text); }}
    .loc-path {{ color: var(--text-secondary); font-size: 0.85rem; margin-left: 0.4rem; word-break: break-all; }}
    .loc-tags {{ color: var(--text-secondary); white-space: nowrap; }}
    .loc-fmt {{ color: var(--text-secondary); font-size: 0.85rem; padding: 0.05rem 0 0.2rem; }}
    .sc {{ display: inline-block; padding: 0.05rem 0.4rem; font-size: 0.85rem; border-radius: 6px; margin-right: 0.3rem; }}
    .sc-local {{ background: #1f3a1f; color: #6fcf6a; }}
    .sc-usb-stick {{ background: #2f2f3a; color: #9a9aff; }}
    .sc-deep-archive {{ background: #1f2f3a; color: #6ab0ff; }}
    .flag {{ display: inline-block; padding: 0.05rem 0.4rem; font-size: 0.85rem; border-radius: 6px; }}
    .flag-drift {{ background: #3a2f1f; color: #d6a04a; }}
    /* filesystem matrix: tuned for horizontal density */
    .mx {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; }}
    .mx th {{ color: var(--text-secondary); font-weight: 500; font-size: 0.85rem; padding: 0.18rem 0.2rem; border-bottom: 1px solid var(--divider, #2C2C2E); }}
    .mx th:nth-child(1), .mx th:nth-child(2) {{ text-align: left; }}
    .mx td {{ padding: 0.18rem 0.2rem; }}
    .mx-col {{ text-align: center; }}
    .mx-st {{ text-align: center; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 0.85rem; color: var(--text-secondary); letter-spacing: -0.02em; }}
    .mx-col-empty {{ opacity: 0.35; }}
    /* vertical zebra: alternate columns tinted so the grid reads column-wise.
       fallback for older browsers, then currentColor mix (theme-aware). */
    .mx-za {{ background: transparent; }}
    .mx-zb {{ background: rgba(128,128,128,0.14); }}
    .mx-zb {{ background: color-mix(in srgb, currentColor 10%, transparent); }}
    .mx-toggle a {{ color: var(--accent); text-decoration: none; margin-right: 0.4rem; }}
    .mx td {{ border-bottom: 1px solid var(--divider, #2C2C2E); }}
    .mx-night {{ font-weight: 600; white-space: nowrap; vertical-align: middle; text-align: center; border-right: 1px solid var(--divider, #2C2C2E); }}
    .mx-cam {{ color: var(--text-secondary); white-space: nowrap; }}
    .mx-hit {{ text-align: center; font-weight: 600; }}
    .mx-local {{ color: #6fcf6a; }}
    .mx-usb-stick {{ color: #9a9aff; }}
    .mx-deep-archive {{ color: #6ab0ff; }}
    .mx-miss {{ text-align: center; color: var(--divider, #3a3a3c); }}
    .mx-n {{ text-align: center; color: var(--text-secondary); }}
    .mx-sz {{ text-align: right; color: var(--text-secondary); white-space: nowrap; }}
    .mx-lonely {{ background: rgba(255,149,0,0.12); }}
    .mx-lonely .mx-n {{ color: var(--warning, #FF9500); font-weight: 600; }}
    /* per-camera format footnotes */
    .cam-notes {{ margin-top: 0.6rem; }}
    .cam-note {{ font-size: 0.85rem; color: var(--text-secondary); padding: 0.1rem 0; }}
    .cam-note b {{ color: var(--text); }}
    .months {{ text-align: center; margin-bottom: 0.6rem; }}
    .months a {{ display: inline-block; margin: 0.1rem 0.25rem; padding: 0.15rem 0.5rem; font-size: 0.85rem; color: var(--accent); background: var(--card-bg); border-radius: 8px; text-decoration: none; }}
    .months a.cur {{ color: var(--text); background: var(--divider, #2C2C2E); }}
    .updated {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 1rem; }}
    .yes {{ color: #6fcf6a; font-weight: 600; }}
    .no {{ color: var(--text-secondary); }}
    .empty {{ text-align: center; color: var(--text-secondary); }}
    .footer {{ text-align: center; font-size: 0.85rem; margin: 2rem 0 1rem; }}
    .footer a {{ color: var(--accent); text-decoration: none; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Storage</h1>
    <div class="subtitle">where the astro data lives: capacity, location, and archive tier</div>
    <div class="updated">last updated {updated_str}</div>

    <h2>Capacity</h2>
    {cap_html}

    <h2>Archive tier</h2>
    <div class="tiers">
      <div class="tier"><div class="tier-v">{n_local}</div><div class="tier-l">local copies</div></div>
      <div class="tier"><div class="tier-v">{n_stick}</div><div class="tier-l">USB stick</div></div>
      <div class="tier"><div class="tier-v">{n_cold}</div><div class="tier-l">Deep Archive</div></div>
    </div>

    <h2>Where each night lives: {cur_month or "–"}</h2>
    {month_nav}
    {cal_html}
    {cam_notes_html}

    <div class="footer"><a href="/astro">&larr; Astro</a> &middot; <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''


def render_astro_disks(*, theme_css_js, capacity, inventory):
    """By-filesystem view: what astro data lives on each disk.

    Complements /astro/storage (by-night). Groups the inventory by filesystem
    and, within a disk, one line per camera with a compressed date-range and
    night count: e.g. "av2  0608-0727  (46)". Peter 2026-07-29.
    """
    import re as _re

    def _i(v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return 0

    # Same filesystem taxonomy as the storage matrix (col, label, host,
    # path-prefix, sc). Kept in sync by hand; small enough not to factor out.
    FS = [
        ("bs",  "muppet /mnt/bigstore",     "muppet",     "/mnt/bigstore",  "local"),
        ("mup", "muppet ~ (home)",          "muppet",     "/home",          "local"),
        ("ecl", "eclipticam /mnt/ssd",      "eclipticam", None,             "local"),
        ("bd",  "muppet /mnt/bigdisk",      "muppet",     "/mnt/bigdisk",   "local"),
        ("bd2", "muppet /mnt/bigdisk2",     "muppet",     "/mnt/bigdisk2",  "local"),
        ("pd",  "muppet /mnt/photodisk",    "muppet",     "/mnt/photodisk", "local"),
        ("pup", "puppy ~ (home)",           "puppy",      None,             "local"),
        ("ab",  "muppet ASTROBACKUP (USB)", "muppet",     None,             "usb-stick"),
        ("s3",  "AWS S3 Deep Archive",      "aws",        None,             "deep-archive"),
    ]
    CAM_ABBR = {"starcam": "sv1", "astrocam": "av2",
                "eclipticam-v3w": "ev3w", "eclipticam-v1": "ev1",
                "astrocam-v3s": "av3s", "eos": "eos"}

    def _cam(c):
        return CAM_ABBR.get(str(c or "?"), str(c or "?"))

    def _fs_col(it):
        host = it.get("host", ""); path = str(it.get("path", ""))
        sc = it.get("storage_class", "local")
        for col, _l, ch, cp, cs in FS:
            if ch is not None and host != ch:
                continue
            if cs is not None and sc != cs:
                continue
            if cp is not None and not path.startswith(cp):
                continue
            return col
        return None

    # fs -> camera -> set(nights) and total bytes
    data = {}
    for it in inventory:
        if str(it.get("camera", "")).endswith("-deliverables"):
            continue
        if "_sweep" in str(it.get("camera", "")):
            continue
        col = _fs_col(it)
        if not col:
            continue
        cam = _cam(it.get("camera"))
        night = str(it.get("night", ""))
        if not _re.match(r"\d{4}-\d{2}-\d{2}", night):
            continue
        d = data.setdefault(col, {})
        e = d.setdefault(cam, {"nights": set(), "bytes": 0})
        e["nights"].add(night)
        e["bytes"] += sum(_i(v) for v in (it.get("bytes") or {}).values())

    def _mmdd(n):
        return n[5:7] + n[8:10]  # 2026-07-11 -> 0711

    # capacity lookup for the disk header (used/size)
    cap_by = {}
    for c in capacity:
        cap_by[(c.get("host"), c.get("fs"))] = c
    FS_MOUNT = {"bs": "/mnt/bigstore", "bd": "/mnt/bigdisk", "bd2": "/mnt/bigdisk2",
                "pd": "/mnt/photodisk", "ecl": "/mnt/ssd", "mup": "/", "pup": "/"}

    blocks = []
    for col, label, _h, _p, _sc in FS:
        d = data.get(col)
        if not d:
            continue
        # camera lines, sorted by abbrev
        lines = []
        for cam in sorted(d):
            ns = sorted(d[cam]["nights"])
            rng = (f"{_mmdd(ns[0])}–{_mmdd(ns[-1])}" if len(ns) > 1
                   else _mmdd(ns[0]))
            gib = d[cam]["bytes"] / (1024**3)
            sz = f"{gib:.0f} GB" if gib >= 1 else (f"{gib*1024:.0f} MB" if gib else "")
            lines.append(
                f'<div class="dk-cam"><span class="dk-c">{cam}</span>'
                f'<span class="dk-r">{rng}</span>'
                f'<span class="dk-n">({len(ns)})</span>'
                f'<span class="dk-sz">{sz}</span></div>')
        blocks.append(
            f'<div class="dk"><div class="dk-hd">'
            f'<span class="dk-col">{col}</span>'
            f'<span class="dk-label">{label}</span></div>'
            f'{"".join(lines)}</div>')
    disks_html = "".join(blocks) or '<p class="empty">No inventory.</p>'

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Astro: Disks</title>
  {theme_css_js}
  <style>
    body {{ font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }}
    .container {{ max-width: 900px; margin: 0 auto; }}
    h1 {{ text-align: center; font-size: 1.6rem; margin: 1rem 0 0.2rem; }}
    .subtitle {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 1.5rem; }}
    .dk {{ background: var(--card-bg); border-radius: 12px; padding: 0.6rem 0.9rem; margin-bottom: 0.6rem; }}
    .dk-hd {{ display: flex; align-items: baseline; gap: 0.5rem; margin-bottom: 0.3rem; border-bottom: 1px solid var(--divider, #2C2C2E); padding-bottom: 0.25rem; }}
    .dk-col {{ font-weight: 700; font-family: ui-monospace, Menlo, monospace; color: var(--accent); }}
    .dk-label {{ color: var(--text-secondary); font-size: 0.85rem; }}
    .dk-cam {{ display: flex; gap: 0.6rem; align-items: baseline; font-size: 0.85rem; padding: 0.1rem 0; font-family: ui-monospace, Menlo, monospace; }}
    .dk-c {{ min-width: 3.2rem; font-weight: 600; }}
    .dk-r {{ min-width: 6rem; color: var(--text); }}
    .dk-n {{ min-width: 2.5rem; color: var(--text-secondary); }}
    .dk-sz {{ color: var(--text-secondary); text-align: right; flex: 1; }}
    .empty {{ text-align: center; color: var(--text-secondary); }}
    .footer {{ text-align: center; font-size: 0.85rem; margin: 2rem 0 1rem; }}
    .footer a {{ color: var(--accent); text-decoration: none; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Disks</h1>
    <div class="subtitle">what astro data lives on each filesystem: camera · date range · nights</div>
    {disks_html}
    <div class="footer"><a href="/astro/storage">by night &rarr;</a> &middot; <a href="/astro">Astro</a> &middot; <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''


def render_astro_player(*, camera, night, sources):
    """Advanced multi-source player for one night's astro outputs.

    sources: list of presigned URLs (deliverables + experiments). The
    first source loads on open; ↑/↓ or 1-9 cycle. Labels in the
    source picker are derived from the URL filename by the underlying
    player (e.g. 'sweep-colour.mp4', 'mci-colour-60.mp4').

    Delegates to render_skycam_player from routes.gardencam: same
    code, same affordances (scrub, frame-step, clip in/out, speed,
    loop, share-URL, fullscreen, PIP, AirPlay, Cast). Per the
    astro-website-player project memory we reuse skycam patterns
    rather than build parallel ones.
    """
    from .gardencam import render_skycam_player
    return render_skycam_player(key=None, srcs=sources)


def render_astro_camera_page(*, theme_css_js, title, camera, night,
                             sections, nights, is_dashboard, same_night=()):
    """Camera dashboard / per-night page.

    sections: [{label|None, summary|None, urls: {basename: presigned}}]
    nights:   ['YYYY-MM-DD', ...] newest first (for the nav strip)
    same_night: [(camera, label)] the rig's cameras that have this night, the
              page's own included: links to the same night through each.
    """
    nav_links = []
    for n in nights[:14]:
        cls = ' class="cur"' if n == night else ""
        nav_links.append(f'<a{cls} href="/astro/{camera_path(camera)}/night/{n}">{n}</a>')
    nights_nav = (f'<div class="nights">{"".join(nav_links)}</div>'
                  if nav_links else "")
    subtitle = ("latest night" if is_dashboard else "night") + f" &middot; {night}"
    player_link = (
        f'<div class="player-link">'
        f'<a href="/astro/{camera_path(camera)}/night/{night}/player">'
        f'⚙ advanced player: frame-step, clip, compare</a>'
        f'</div>')

    subnav_html = render_firstscope_subnav("results") if camera == "firstscope" else ""
    if len(same_night) > 1:
        subnav_html = ('<nav class="subnav">' + "".join(
            f'<a class="subnav-link{" active" if c == camera else ""}" '
            f'href="/astro/{camera_path(c)}/night/{night}">{label}</a>'
            for c, label in same_night) + '</nav>')
    body = "".join(_section(sec) for sec in sections) or \
        '<p class="empty">No published data for this night.</p>'

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}: {night}</title>
  {theme_css_js}
  <style>
    body {{ font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }}
    .container {{ max-width: 1000px; margin: 0 auto; }}
    h1 {{ text-align: center; font-size: 1.6rem; margin: 1rem 0 0.2rem; }}
    h2 {{ font-size: 1.05rem; margin: 1.5rem 0 0.5rem; color: var(--text-secondary); }}
    .subtitle {{ text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 1rem; }}
    .nights {{ text-align: center; margin-bottom: 1.25rem; }}
    .nights a {{ display: inline-block; margin: 0.15rem 0.3rem; padding: 0.2rem 0.55rem; font-size: 0.85rem; color: var(--accent); background: var(--card-bg); border-radius: 8px; text-decoration: none; }}
    .nights a.cur {{ color: var(--text); background: var(--divider, #2C2C2E); }}
    .subnav {{ display: flex; flex-wrap: wrap; justify-content: center; gap: 0.5rem; margin: 0 auto 1rem; }}
    .subnav-link {{ display: inline-block; padding: 0.4rem 0.85rem; font-size: 0.85rem; font-weight: 500; color: var(--text); background: var(--card-bg); border: 1px solid var(--divider, #2C2C2E); border-radius: 8px; text-decoration: none; }}
    .subnav-link.active {{ background: var(--accent, #007AFF); border-color: var(--accent, #007AFF); color: #fff; }}
    .player-link {{ text-align: center; margin: 0.5rem 0 1.25rem; }}
    .player-link a {{ display: inline-block; padding: 0.4rem 0.9rem; color: var(--accent); background: var(--card-bg); border-radius: 8px; text-decoration: none; font-size: 0.85rem; }}
    .player-link a:hover {{ opacity: 0.85; }}
    img, video {{ width: 100%; height: auto; background: #000; display: block; }}
    .caption {{ color: var(--text-secondary); font-size: 0.85rem; margin: 0.4rem 0 1.25rem; text-align: center; }}
    .caption a.dl {{ color: var(--accent); text-decoration: none; white-space: nowrap; }}
    .caption a.dl:hover {{ text-decoration: underline; }}
    {PROV_CSS}
    .caption .prov {{ margin-bottom: 0.25rem; }}
    .vz {{ position: relative; overflow: hidden; background: #000; touch-action: pan-y; }}
    .vz video {{ transform-origin: 0 0; }}
    .vz.zoomed {{ cursor: grab; touch-action: none; }}
    .vz.zoomed.drag {{ cursor: grabbing; }}
    .vzbar {{ display: flex; justify-content: center; align-items: center; gap: 0.35rem; margin-top: 0.4rem; font-size: 0.85rem; color: var(--text-secondary); }}
    .vzbar button {{ background: var(--card-bg); color: var(--accent); border: 0; border-radius: 8px; padding: 0.25rem 0.6rem; font: inherit; cursor: pointer; }}
    .vzbar button.on {{ color: var(--text); background: var(--divider, #2C2C2E); }}
    .vzl {{ min-width: 2.5em; text-align: center; }}
    .vzs {{ margin-left: 0.6rem; display: inline-flex; gap: 0.25rem; }}
    .stats {{ display: flex; flex-wrap: wrap; gap: 0.5rem; justify-content: center; margin-bottom: 0.75rem; }}
    .stat {{ background: var(--bg); border-radius: 10px; padding: 0.5rem 0.9rem; text-align: center; }}
    .card {{ background: var(--card-bg); border-radius: 12px; padding: 0.9rem; margin: 0 0 1.25rem; }}
    .card h3 {{ font-size: 1.05rem; font-weight: 600; margin: 0 0 0.7rem; display: flex; align-items: center; gap: 0.5rem; }}
    .card .cn {{ display: inline-flex; align-items: center; justify-content: center; width: 1.5rem; height: 1.5rem; border-radius: 50%; background: var(--bg); color: var(--text-secondary); font-size: 0.85rem; font-weight: 500; }}
    .card .caption {{ text-align: left; margin: 0.6rem 0 0; line-height: 1.4; }}
    .card .vzbar button {{ background: var(--bg); }}
    .card .vzbar button.on {{ background: var(--divider, #2C2C2E); }}
    .lede {{ margin: 0 0 0.75rem; line-height: 1.45; }}
    .stat-v {{ font-size: 1rem; font-weight: 600; }}
    .stat-l {{ font-size: 0.85rem; color: var(--text-secondary); }}
    .empty {{ text-align: center; color: var(--text-secondary); }}
    .footer {{ text-align: center; font-size: 0.85rem; margin: 2rem 0 1rem; }}
    .footer a {{ color: var(--accent); text-decoration: none; }}
  </style>
</head>
<body>
  <div class="container">
    <h1>{title}</h1>
    <div class="subtitle">{subtitle}</div>
    {subnav_html}
    {nights_nav}
    {player_link}
    {body}
    <div class="footer"><a href="/astro">&larr; Astro</a> &middot; <a href="/contents">Home</a></div>
  </div>
  <script>
  // Sweep videos: loop at half speed by default; zoom (double-click, wheel
  // once zoomed, pinch, or the +/- buttons) and drag to pan. The first zoom
  // swaps in the full-res file (data-full), keeping time and play state.
  // Native controls are hidden while zoomed (they would scale with the
  // video); the bar's play button and speed buttons stand in.
  (function () {{
    document.querySelectorAll('.vz').forEach(function (box) {{
      var v = box.querySelector('video'), bar = box.nextElementSibling;
      var lbl = bar.querySelector('.vzl');
      var z = 1, tx = 0, ty = 0, rate = 0.5, swapped = false;
      function applyRate() {{ v.defaultPlaybackRate = rate; v.playbackRate = rate; }}
      v.addEventListener('loadedmetadata', applyRate);
      v.addEventListener('play', applyRate);
      applyRate();
      function clamp() {{
        var w = box.clientWidth, h = box.clientHeight;
        tx = Math.min(0, Math.max(w * (1 - z), tx));
        ty = Math.min(0, Math.max(h * (1 - z), ty));
      }}
      function render() {{
        clamp();
        v.style.transform = z > 1 ? 'translate(' + tx + 'px,' + ty + 'px) scale(' + z + ')' : '';
        box.classList.toggle('zoomed', z > 1);
        v.controls = z <= 1;
        lbl.textContent = (z < 10 ? z.toFixed(1).replace(/[.]0$/, '') : Math.round(z)) + '×';
      }}
      function swapFull() {{
        if (swapped || !v.dataset.full) return;
        swapped = true;
        var t = v.currentTime, playing = !v.paused;
        v.src = v.dataset.full;
        v.addEventListener('loadedmetadata', function once() {{
          v.removeEventListener('loadedmetadata', once);
          v.currentTime = t; applyRate();
          if (playing) v.play();
        }});
      }}
      function zoomAt(nz, cx, cy) {{   // cx, cy: point in box coords that stays put
        nz = Math.max(1, Math.min(12, nz));
        tx = cx - (cx - tx) * nz / z;
        ty = cy - (cy - ty) * nz / z;
        z = nz;
        if (z > 1) swapFull();
        render();
      }}
      function centre() {{ return [box.clientWidth / 2, box.clientHeight / 2]; }}
      function local(e) {{ var r = box.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }}
      bar.addEventListener('click', function (e) {{
        var b = e.target.closest('button'); if (!b) return;
        var c = centre();
        if (b.dataset.a === 'in') zoomAt(z * 2, c[0], c[1]);
        else if (b.dataset.a === 'out') zoomAt(z / 2, c[0], c[1]);
        else if (b.dataset.a === 'reset') {{ z = 1; tx = ty = 0; render(); }}
        else if (b.dataset.a === 'play') {{ v.paused ? v.play() : v.pause(); }}
        else if (b.dataset.r) {{
          rate = parseFloat(b.dataset.r); applyRate();
          bar.querySelectorAll('[data-r]').forEach(function (x) {{ x.classList.toggle('on', x === b); }});
        }}
      }});
      box.addEventListener('dblclick', function (e) {{
        e.preventDefault(); e.stopPropagation();
        var p = local(e); zoomAt(z > 1 ? 1 : 3, p[0], p[1]);
        if (z === 1) {{ tx = ty = 0; render(); }}
      }}, true);
      box.addEventListener('wheel', function (e) {{
        if (z <= 1 && !e.ctrlKey) return;          // plain scroll passes until zoomed
        e.preventDefault();
        var p = local(e); zoomAt(z * Math.exp(-e.deltaY * 0.0015), p[0], p[1]);
      }}, {{ passive: false }});
      // pointer drag (mouse and one finger) pans; two fingers pinch
      var pts = {{}}, last = null, pinch = null;
      box.addEventListener('pointerdown', function (e) {{
        pts[e.pointerId] = local(e);
        var ids = Object.keys(pts);
        if (ids.length === 2) {{
          var a = pts[ids[0]], b = pts[ids[1]];
          pinch = {{ d: Math.hypot(a[0] - b[0], a[1] - b[1]), z: z }};
          box.setPointerCapture(e.pointerId);
        }} else if (z > 1) {{
          last = pts[e.pointerId]; box.classList.add('drag');
          box.setPointerCapture(e.pointerId);
        }}
      }});
      box.addEventListener('pointermove', function (e) {{
        if (!(e.pointerId in pts)) return;
        pts[e.pointerId] = local(e);
        var ids = Object.keys(pts);
        if (pinch && ids.length === 2) {{
          var a = pts[ids[0]], b = pts[ids[1]];
          var d = Math.hypot(a[0] - b[0], a[1] - b[1]);
          zoomAt(pinch.z * d / pinch.d, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
        }} else if (last && z > 1) {{
          var p = pts[e.pointerId];
          tx += p[0] - last[0]; ty += p[1] - last[1]; last = p; render();
        }}
      }});
      function up(e) {{
        delete pts[e.pointerId];
        if (Object.keys(pts).length < 2) pinch = null;
        last = null; box.classList.remove('drag');
      }}
      box.addEventListener('pointerup', up);
      box.addEventListener('pointercancel', up);
      window.addEventListener('resize', render);
    }});
  }})();
  </script>
</body>
</html>'''


def render_colour_max_test(theme_css_js="", urls=None):
    urls = urls or {}
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Astro: Colour Max Stack Evaluation</title>
  {theme_css_js}
  <style>
    body {{ font-family: var(--font, system-ui, sans-serif); background: var(--bg, #111); color: var(--text, #eee); margin: 0; padding: 1rem; }}
    .container {{ max-width: 1200px; margin: 0 auto; }}
    h1 {{ font-size: 1.6rem; margin: 1rem 0 0.3rem; text-align: center; }}
    .intro {{ text-align: center; color: var(--text-secondary, #aaa); font-size: 0.85rem; max-width: 850px; margin: 0 auto 2rem; line-height: 1.5; }}
    h2 {{ font-size: 1.25rem; color: var(--accent, #4a9eff); margin: 2rem 0 0.8rem; border-bottom: 1px solid var(--divider, #333); padding-bottom: 0.3rem; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 1rem; margin-bottom: 2rem; }}
    .card {{ background: var(--card-bg, #1a1a1a); border-radius: 8px; overflow: hidden; border: 1px solid var(--divider, #2a2a2a); }}
    .card img {{ width: 100%; height: auto; display: block; }}
    .card .caption {{ padding: 0.75rem 1rem; }}
    .card .title {{ font-size: 0.95rem; font-weight: 600; margin-bottom: 0.2rem; }}
    {PROV_CSS}
    .card .desc {{ font-size: 0.85rem; color: var(--text-secondary, #aaa); line-height: 1.4; }}
    a {{ color: var(--accent, #4a9eff); text-decoration: none; }}
    .footer {{ text-align: center; font-size: 0.85rem; margin: 3rem 0 1rem; color: var(--text-secondary, #888); }}
  </style>
</head>
<body>
  <div class="container">
    <h1>Colour Max Stack Evaluation</h1>
    <div class="intro">
      Comparing <strong>Raw Luminance Max</strong> vs <strong>Frame-Average Normalised Max</strong> (where a pixel must be outstanding relative to the frame background: <code>L / mean(L)</code>) vs <strong>Per-Channel Max</strong>.
    </div>

    <h2>1. Eclipticam-v3w (Full Night: 2026-08-22)</h2>
    <div class="grid">
      <div class="card">
        <a href="{urls.get('eclipticam-v3w_2026-08-22_2_ratio_mean.jpg', '')}" target="_blank">
          <img src="{urls.get('eclipticam-v3w_2026-08-22_2_ratio_mean.jpg', '')}" alt="Eclipticam Ratio to Mean">
        </a>
        <div class="caption">
          {provenance('eclipticam-v3w', '2026-08-22', night=True)}
          <div class="title">Frame-Average Normalised Max (L / mean): Best!</div>
          <div class="desc">Pixel must be outstanding relative to the frame average. Star trails extend right across the sky without being washed out by dawn/dusk sky brightness! Garden colours preserved.</div>
        </div>
      </div>
      <div class="card">
        <a href="{urls.get('eclipticam-v3w_2026-08-22_1_raw_lum.jpg', '')}" target="_blank">
          <img src="{urls.get('eclipticam-v3w_2026-08-22_1_raw_lum.jpg', '')}" alt="Eclipticam Raw Lum">
        </a>
        <div class="caption">
          {provenance('eclipticam-v3w', '2026-08-22', night=True)}
          <div class="title">Raw Luminance Max (Dominated by Dawn/Dusk)</div>
          <div class="desc">Faint and mid-sky stars are overwritten by bright twilight sky diffuse glow.</div>
        </div>
      </div>
      <div class="card">
        <a href="{urls.get('eclipticam-v3w_2026-08-22_per_channel.jpg', '')}" target="_blank">
          <img src="{urls.get('eclipticam-v3w_2026-08-22_per_channel.jpg', '')}" alt="Eclipticam Per Channel">
        </a>
        <div class="caption">
          {provenance('eclipticam-v3w', '2026-08-22', night=True)}
          <div class="title">Per-Channel Independent Max</div>
          <div class="desc">Maxes R, G, B independently per pixel across all frames.</div>
        </div>
      </div>
    </div>

    <h2>2. Astrocam (Full Night: 2026-08-22)</h2>
    <div class="grid">
      <div class="card">
        <a href="{urls.get('astrocam_2026-08-22_2_ratio_mean.jpg', '')}" target="_blank">
          <img src="{urls.get('astrocam_2026-08-22_2_ratio_mean.jpg', '')}" alt="Astrocam Ratio to Mean">
        </a>
        <div class="caption">
          {provenance('astrocam', '2026-08-22', night=True)}
          <div class="title">Frame-Average Normalised Max (L / mean)</div>
          <div class="desc">Trails around Polaris are dense, sharp, and continuous. Distinct star colors (amber giants vs blue-white stars) are preserved.</div>
        </div>
      </div>
      <div class="card">
        <a href="{urls.get('astrocam_2026-08-22_1_raw_lum.jpg', '')}" target="_blank">
          <img src="{urls.get('astrocam_2026-08-22_1_raw_lum.jpg', '')}" alt="Astrocam Raw Lum">
        </a>
        <div class="caption">
          {provenance('astrocam', '2026-08-22', night=True)}
          <div class="title">Raw Luminance Max (Dawn/Dusk Dominated)</div>
          <div class="desc">Washed out by morning twilight.</div>
        </div>
      </div>
      <div class="card">
        <a href="{urls.get('astrocam_2026-08-22_per_channel.jpg', '')}" target="_blank">
          <img src="{urls.get('astrocam_2026-08-22_per_channel.jpg', '')}" alt="Astrocam Per Channel">
        </a>
        <div class="caption">
          {provenance('astrocam', '2026-08-22', night=True)}
          <div class="title">Per-Channel Independent Max</div>
          <div class="desc">Midnight window independent channel max.</div>
        </div>
      </div>
    </div>

    <h2>3. Canon EOS 2000D DSLR (2026-08-10)</h2>
    <div class="grid">
      <div class="card">
        <a href="{urls.get('canon_2026-08-10_lum_keyed.jpg', '')}" target="_blank">
          <img src="{urls.get('canon_2026-08-10_lum_keyed.jpg', '')}" alt="Canon Luminance Keyed">
        </a>
        <div class="caption">
          {provenance('canon', '2026-08-10', night=True)}
          <div class="title">Luminance-Keyed RGB (Proposed)</div>
          <div class="desc">Pinpoint 30s star trails with rich stellar spectral colors.</div>
        </div>
      </div>
      <div class="card">
        <a href="{urls.get('canon_2026-08-10_per_channel.jpg', '')}" target="_blank">
          <img src="{urls.get('canon_2026-08-10_per_channel.jpg', '')}" alt="Canon Per Channel">
        </a>
        <div class="caption">
          {provenance('canon', '2026-08-10', night=True)}
          <div class="title">Per-Channel Independent Max</div>
          <div class="desc">Independent channel maxing across the 14-bit DSLR raws.</div>
        </div>
      </div>
      <div class="card">
        <a href="{urls.get('canon_2026-08-10_mono.jpg', '')}" target="_blank">
          <img src="{urls.get('canon_2026-08-10_mono.jpg', '')}" alt="Canon Monochrome Reference">
        </a>
        <div class="caption">
          {provenance('canon', '2026-08-10', night=True)}
          <div class="title">Monochrome Max (Reference)</div>
          <div class="desc">Standard 2x2 binned mono max stack.</div>
        </div>
      </div>
    </div>

    <div class="footer"><a href="/astro">&larr; Astro Hub</a> &middot; <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''


# ---------------------------------------------------------------------------
# Transients: the curated general collection.
#
# Not a pipeline output: meteors, lightning, aircraft, satellites, screen
# grabs, and the daytime frames from the Canon focus work, published by
# hand with astro's bin/add-transient into transients/index.json. The
# Lambda reads that ONE manifest and presigns only the items it renders,
# the same shape as the per-camera calendar's fast path.

# Chip order + display labels for the categories the collection knows
# about. An unknown category still renders (titlecased, appended after
# these): the gallery is meant to grow a category the day something new
# turns up in a frame.
TRANSIENT_CATEGORIES = [
    ("meteor", "Meteors"),
    ("lightning", "Lightning"),
    ("plane", "Aircraft"),
    ("satellite", "Satellites"),
    ("screen-grab", "Screen grabs"),
    ("daytime", "Daytime"),
    ("other", "Other"),
]


# How sure the classification is. A card that says "meteor" with no hedge
# is making a claim; these let it say how strong the claim is. Anything
# else the manifest carries is shown verbatim.
TRANSIENT_CONFIDENCE = {
    "confirmed": "confirmed",
    "likely": "likely",
    "possible": "possible",
    "unknown": "unclassified",
}


def _transient_label(cat):
    for slug, label in TRANSIENT_CATEGORIES:
        if slug == cat:
            return label
    return cat.replace("-", " ").title()


def transient_category_counts(items):
    """[(slug, label, count)] in chip order, known categories first,
    unknown ones appended alphabetically. Empty categories are dropped:
    a chip that filters to nothing is just a dead end."""
    counts = {}
    for e in items:
        counts[e.get("category") or "other"] = \
            counts.get(e.get("category") or "other", 0) + 1
    known = [s for s, _ in TRANSIENT_CATEGORIES]
    ordered = [s for s in known if counts.get(s)]
    ordered += sorted(s for s in counts if s not in known)
    return [(s, _transient_label(s), counts[s]) for s in ordered]


def render_astro_transients(*, theme_css_js, items, counts, selected=None):
    """The Transients list, laid out like Field Notes: one card per entry with
    its picture, a short intro, and a link to the entry page, which carries the
    full text, the evidence and (for an article entry) a video and figures.

    items: manifest entries (already filtered to `selected`), each with an
        added 'image_url' / 'thumb_url' presigned pair.
    counts: from transient_category_counts() over the UNFILTERED set, so
        the chips keep showing the whole collection while one is active.
    selected: category slug currently filtered to, or None for all.
    """
    total = sum(c for _s, _l, c in counts)
    chips = [
        f'<a class="chip{"" if selected else " on"}" href="/astro/transients">'
        f'All <span class="n">{total}</span></a>']
    for slug, label, n in counts:
        on = " on" if slug == selected else ""
        chips.append(f'<a class="chip{on}" href="/astro/transients/{slug}">'
                     f'{label} <span class="n">{n}</span></a>')
    chips_html = f'<div class="chips">{"".join(chips)}</div>'

    if not items:
        body = ('<p class="empty">Nothing in this category yet.</p>'
                if selected else
                '<p class="empty">The collection is empty: '
                'publish one with <code>astro/bin/add-transient</code>.</p>')
    else:
        cards = []
        for e in items:
            item_id = e.get("id") or ""
            href = f"/astro/transients/{item_id}" if item_id else (e.get("image_url") or "")
            thumb = e.get("thumb_url") or e.get("image_url") or ""
            meta = [_esc(e.get("date") or "")]
            if e.get("time"):
                meta.append(_esc(e["time"]))
            if e.get("camera"):
                meta.append(_esc(camera_label(e["camera"])))
            # A missing confidence reads as "unclassified", not as silence: an
            # unhedged label claims the classification is settled.
            conf = (e.get("confidence") or "unknown").lower()
            badge = _transient_label(e.get("category") or "other")
            if conf != "confirmed":
                badge += f" &middot; {TRANSIENT_CONFIDENCE.get(conf, conf)}"
            meta.append(f'<span class="n-cat">{badge}</span>')
            # The intro: the entry's own summary, else its caption's first paragraph.
            intro = e.get("summary") or next(
                (q.strip() for q in str(e.get("caption") or "").split("\n\n") if q.strip()), "")
            night_html = ""
            if e.get("night") and e.get("camera") in NIGHT_PAGE_CAMERAS:
                night_html = (f'<a href="/astro/{camera_path(e["camera"])}/night/{e["night"]}">'
                              f'night page &rarr;</a>')
            play = '<span class="n-play">&#9654; video</span>' if e.get("video_key") else ""
            shot = (f'<a class="n-shot" href="{href}"><img src="{thumb}" '
                    f'alt="{_esc(e.get("title"))}" loading="lazy">{play}</a>' if thumb else "")
            title = _esc(e.get("title") or "Untitled")
            cards.append(
                f'<figure class="n-card">{shot}'
                f'<figcaption class="n-body">'
                f'<div class="n-title"><a href="{href}">{title}</a></div>'
                f'<div class="n-meta">{" &middot; ".join(m for m in meta if m)}</div>'
                f'{_paras(intro, "n-sum", _md_inline)}'
                f'<div class="n-links">{night_html}'
                f'<a class="n-read" href="{href}">Read more &rarr;</a>'
                f'</div></figcaption></figure>')
        body = f'<div class="n-list">{"".join(cards)}</div>'

    heading = ("Transients" if not selected
               else f"Transients: {_transient_label(selected)}")

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Transients</title>
  {theme_css_js}
  <style>{NOTES_CSS}
    .n-shot {{ position: relative; }}
    .n-play {{ position: absolute; left: 0.5rem; bottom: 0.5rem; background: rgba(0,0,0,0.65); color: #fff; font-size: 0.85rem; border-radius: 6px; padding: 0.15rem 0.45rem; }}
    .n-cat {{ color: var(--text-secondary); }}
  </style>
</head>
<body>
  <div class="container">
    <h1>{heading}</h1>
    <div class="subtitle">A collection of short lived events.</div>
    {chips_html}
    {body}
    <div class="footer"><a href="/astro">&larr; Astro</a> &middot; <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''


def render_astro_transient_detail(*, theme_css_js, item, prev_item=None, next_item=None):
    """Dedicated single-picture page for a curated transient capture."""
    title = item.get("title") or "Transient Capture"
    item_id = item.get("id") or ""
    cat = item.get("category") or "other"
    cat_label = _transient_label(cat)
    conf = (item.get("confidence") or "unknown").lower()
    conf_label = TRANSIENT_CONFIDENCE.get(conf, conf) if conf != "confirmed" else ""

    full_url = item.get("image_url") or item.get("thumb_url") or ""
    thumb_url = item.get("thumb_url") or full_url

    meta = [item.get("date") or ""]
    if item.get("time"):
        meta.append(item["time"])
    if item.get("camera"):
        meta.append(_esc(camera_label(item["camera"])))
    meta_str = " &middot; ".join(x for x in meta if x)

    caption = item.get("caption") or ""
    rationale = item.get("rationale") or ""
    evidence = [x for x in (item.get("evidence") or []) if x]

    night_link = ""
    if item.get("night") and item.get("camera") in ("astrocam", "eclipticam", "canon"):
        night_link = (f'<a class="hud-link" href="/astro/{camera_path(item["camera"])}/night/{item["night"]}">'
                      f'Full Observing Night Page ({item["night"]}) &rarr;</a>')

    prev_link = ""
    if prev_item and prev_item.get("id"):
        p_id = prev_item["id"]
        p_title = prev_item.get("title", "Previous")
        prev_link = f'<a class="nav-btn prev" href="/astro/transients/{p_id}">&larr; {p_title}</a>'

    next_link = ""
    if next_item and next_item.get("id"):
        n_id = next_item["id"]
        n_title = next_item.get("title", "Next")
        next_link = f'<a class="nav-btn next" href="/astro/transients/{n_id}">{n_title} &rarr;</a>'

    caption = item.get("caption") or ""
    rationale = item.get("rationale") or ""
    all_paras = []
    if caption:
        all_paras.extend([p.strip() for p in caption.split("\n\n") if p.strip()])
    if rationale:
        all_paras.extend([p.strip() for p in rationale.split("\n\n") if p.strip()])
    prose_html = "".join(f'<p>{_md_inline(p)}</p>' for p in all_paras)

    # An article entry (Fireworks!, 2026-11-05) leads with a video, the image
    # being its poster, and carries more pictures below the text.
    video_url = item.get("video_url") or ""
    if video_url:
        media_html = (f'<video class="viewer-video" src="{video_url}" poster="{full_url}" '
                      f'controls autoplay muted loop playsinline preload="auto"></video>')
    else:
        media_html = f'''<div class="viewer-media" id="media-zoom-trigger" title="Click for high-resolution zoom">
          <img src="{full_url}" alt="{title}" fetchpriority="high" />
        </div>
        <div class="viewer-hint">&#x1F50D; Click to zoom</div>'''
    figs_html = "".join(
        f'<figure class="art-fig"><a href="{f["url"]}"><img src="{f["url"]}" alt="{_esc(f.get("caption"))}" '
        f'loading="lazy"></a>'
        + (f'<figcaption>{_md_inline(f["caption"])}</figcaption>' if f.get("caption") else "")
        + '</figure>'
        for f in (item.get("figures") or []) if f.get("url"))

    ev_block = ""
    if evidence:
        ev_items = "".join(f"<li>{x}</li>" for x in evidence)
        ev_block = f'''
        <div class="prose-block">
          <h2>Evidence &amp; Discriminator Points</h2>
          <ul class="ev-list">{ev_items}</ul>
        </div>
        '''

    conf_badge = f'<span class="t-badge-conf">{conf_label}</span>' if conf_label else ''

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title} | Transients</title>
  <meta name="description" content="{caption[:160] if caption else title}" />
  {theme_css_js}
  <style>
    body {{
      font-family: var(--font, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif);
      background: var(--bg, #000);
      color: var(--text, #e0e0e0);
      margin: 0;
      padding: 1rem 1rem 3rem;
      line-height: 1.6;
    }}
    .container {{ max-width: 1000px; margin: 0 auto; }}
    .breadcrumbs {{
      font-size: 0.85rem;
      color: var(--text-secondary, #8e8e93);
      margin: 0.5rem 0 1.2rem;
      display: flex;
      align-items: center;
      gap: 0.5rem;
    }}
    .breadcrumbs a {{ color: var(--accent, #007aff); text-decoration: none; }}
    .breadcrumbs .sep {{ opacity: 0.4; }}
    .photo-header {{ margin-bottom: 1.2rem; }}
    .photo-tags {{ display: flex; align-items: baseline; gap: 0.6rem; margin-bottom: 0.4rem; }}
    .t-badge-main {{
      font-size: 0.85rem;
      font-weight: 600;
      color: var(--accent, #007aff);
      background: rgba(0, 122, 255, 0.12);
      padding: 0.2rem 0.6rem;
      border-radius: 999px;
    }}
    .t-badge-conf {{
      font-size: 0.85rem;
      color: var(--text-secondary, #8e8e93);
      background: var(--card-bg, #1c1c1e);
      padding: 0.15rem 0.5rem;
      border-radius: 999px;
    }}
    h1 {{ font-size: 2rem; margin: 0.2rem 0 0.3rem; font-weight: 700; }}
    .photo-meta {{ color: var(--text-secondary, #8e8e93); font-size: 0.85rem; }}
    .viewer-frame {{
      position: relative;
      background: #000;
      border-radius: 12px;
      border: 1px solid var(--divider, #2c2c2e);
      overflow: hidden;
      margin: 1.5rem 0 2rem;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.5);
    }}
    .viewer-media {{ cursor: zoom-in; display: block; }}
    .viewer-video {{ width: 100%; height: auto; max-height: 80vh; display: block; margin: 0 auto; background: #000; }}
    .art-figs {{ display: flex; flex-direction: column; gap: 1.2rem; }}
    .art-fig {{ margin: 0; background: var(--card-bg, #161616); border: 1px solid var(--divider, #2c2c2e); border-radius: 10px; overflow: hidden; }}
    .art-fig img {{ width: 100%; height: auto; display: block; }}
    .art-fig figcaption {{ padding: 0.6rem 0.9rem; font-size: 0.85rem; color: var(--text-secondary, #8e8e93); }}
    .viewer-media img {{
      width: 100%;
      height: auto;
      max-height: 80vh;
      object-fit: contain;
      display: block;
      margin: 0 auto;
    }}
    .viewer-hint {{
      position: absolute;
      bottom: 0.8rem;
      right: 0.8rem;
      background: rgba(0, 0, 0, 0.75);
      backdrop-filter: blur(6px);
      color: var(--accent, #007aff);
      font-size: 0.85rem;
      padding: 0.3rem 0.7rem;
      border-radius: 6px;
      pointer-events: none;
    }}
    .zoom-modal {{
      display: none;
      position: fixed;
      inset: 0;
      background: rgba(0, 0, 0, 0.95);
      z-index: 100000;
      overflow: auto;
      backdrop-filter: blur(8px);
      align-items: center;
      justify-content: center;
    }}
    .zoom-modal.open {{ display: flex; }}
    .zoom-modal img {{
      max-width: 95vw;
      max-height: 95vh;
      object-fit: contain;
      cursor: zoom-out;
      border-radius: 4px;
    }}
    .modal-close {{
      position: fixed;
      top: 1.5rem;
      right: 1.5rem;
      background: rgba(255, 255, 255, 0.2);
      border: none;
      color: #fff;
      font-size: 1.5rem;
      width: 40px;
      height: 40px;
      border-radius: 50%;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      z-index: 100001;
    }}
    .prose-section {{ display: flex; flex-direction: column; gap: 1.2rem; margin-bottom: 2.5rem; }}
    .prose-block {{
      background: var(--card-bg, #161616);
      border: 1px solid var(--divider, #2c2c2e);
      border-radius: 10px;
      padding: 1.4rem 1.6rem;
    }}
    .prose-block h2 {{
      font-size: 1.05rem;
      margin: 0 0 0.6rem;
      font-weight: 600;
      color: var(--accent, #007aff);
    }}
    .prose-block p {{ margin: 0; font-size: 0.85rem; line-height: 1.65; color: var(--text, #e0e0e0); }}
    .prose-block p + p {{ margin-top: 1rem; }}
    .ev-list {{ margin: 0; padding-left: 1.2rem; font-size: 0.85rem; line-height: 1.55; color: var(--text-secondary, #8e8e93); }}
    .ev-list li {{ margin-bottom: 0.35rem; }}
    .hud-link {{ display: inline-block; margin-top: 0.8rem; color: var(--accent, #007aff); font-size: 0.85rem; text-decoration: none; }}
    .hud-link:hover {{ text-decoration: underline; }}
    .nav-bar {{
      display: flex;
      justify-content: space-between;
      gap: 1rem;
      margin: 2rem 0 1rem;
      padding-top: 1.2rem;
      border-top: 1px solid var(--divider, #2c2c2e);
    }}
    .nav-btn {{
      display: inline-block;
      padding: 0.5rem 1rem;
      background: var(--card-bg, #161616);
      border: 1px solid var(--divider, #2c2c2e);
      border-radius: 6px;
      color: var(--accent, #007aff);
      text-decoration: none;
      font-size: 0.85rem;
    }}
    footer.site-footer {{ text-align: center; color: var(--text-secondary, #8e8e93); font-size: 0.85rem; margin-top: 2rem; }}
    footer.site-footer a {{ color: var(--accent, #007aff); text-decoration: none; }}
  </style>
</head>
<body>
  <div class="container">
    <nav class="breadcrumbs" aria-label="Breadcrumbs">
      <a href="/astro">Astro</a>
      <span class="sep">/</span>
      <a href="/astro/transients">Transients</a>
      <span class="sep">/</span>
      <span>{title}</span>
    </nav>

    <header class="photo-header">
      <div class="photo-tags">
        <span class="t-badge-main">{cat_label}</span>
        {conf_badge}
      </div>
      <h1>{title}</h1>
      <div class="photo-meta">{meta_str}</div>
    </header>

    <main>
      <div class="viewer-frame">
        {media_html}
      </div>

      <div class="zoom-modal" id="zoom-modal" role="dialog" aria-modal="true">
        <button class="modal-close" id="modal-close" aria-label="Close zoom modal">&times;</button>
        <img id="zoom-img" src="{full_url}" alt="{title}" />
      </div>

      <section class="prose-section">
        {f'<div class="prose-block">{prose_html}</div>' if prose_html else ''}
        {f'<div class="art-figs">{figs_html}</div>' if figs_html else ''}
        {ev_block}
        {f'<div class="prose-block"><h2>Associated Observing Night</h2>{night_link}</div>' if night_link else ''}
      </section>

      <nav class="nav-bar">
        <div>{prev_link}</div>
        <div>{next_link}</div>
      </nav>
    </main>

    <footer class="site-footer">
      <a href="/astro/transients">&larr; Back to Transients Gallery</a> &middot;
      <a href="/astro">Astro Hub</a> &middot;
      <a href="/contents">Home</a>
    </footer>
  </div>

  <script>
    (function(){{
      var trigger = document.getElementById('media-zoom-trigger');
      var modal = document.getElementById('zoom-modal');
      var closeBtn = document.getElementById('modal-close');
      var zoomImg = document.getElementById('zoom-img');

      if (!trigger || !modal) return;

      function openModal() {{
        modal.classList.add('open');
        document.body.style.overflow = 'hidden';
      }}
      function closeModal() {{
        modal.classList.remove('open');
        document.body.style.overflow = '';
      }}

      trigger.addEventListener('click', openModal);
      if (closeBtn) closeBtn.addEventListener('click', closeModal);
      modal.addEventListener('click', function(e) {{
        if (e.target === modal || e.target === zoomImg) {{
          closeModal();
        }}
      }});
      document.addEventListener('keydown', function(e) {{
        if (e.key === 'Escape' && modal.classList.contains('open')) {{
          closeModal();
        }}
      }});
    }})();
  </script>
</body>
</html>'''


# ---------------------------------------------------------------------------
# Field Notes (/astro/notes) and the instrument pages under it.
#
# The logbook: what an instrument showed on a given night and what we concluded
# from it, tagged by instrument so Polecam, eclipticam and the FirstScope land
# in one dated stream. Reads ONE S3 object (notes/index.json, written by
# astro/bin/add-note) and presigns only the figures it draws: the same
# discipline the transients gallery and the calendar manifest follow.
#
# Entries are written as Markdown cards in ~/astro/notes/ and the figures are
# build artefacts rendered from a recipe in the card, so nothing here is the
# source of anything: this module only draws what the manifest says.

NOTE_INSTRUMENTS = [
    ("firstscope", "FirstScope"),
    ("astrocam", "Polecam"),
    ("eclipticam", "Ecliptic"),
    ("canon", "EOS"),
    ("starcam", "Starcam"),
    ("xoverpi", "xoverpi"),
    ("other", "Other"),
]

# Instruments with a page of their own. An entry's instrument tag links here
# when it is listed, and is plain text when it is not, so adding a note about
# something that has no page yet is not a broken link.
INSTRUMENT_PAGES = {"firstscope": "/astro/firstscope"}

# Cameras whose nights have pages, for the "night page ->" link on an entry.
NIGHT_PAGE_CAMERAS = ("astrocam", "eclipticam", "canon")


def _esc(s):
    """Minimal HTML escape. Card prose is ours, but it is written in a file
    and passed through a manifest, so it is not worth trusting to habit."""
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))


def _note_label(slug):
    if slug in CAMERA_LABELS:
        return camera_label(slug)
    for s, label in NOTE_INSTRUMENTS:
        if s == slug:
            return label
    return str(slug).replace("-", " ").title()


def note_instrument_counts(items):
    """[(slug, label, count)] in chip order, known instruments first, unknown
    ones appended alphabetically. Empty instruments are dropped: a chip that
    filters to nothing is a dead end."""
    counts = {}
    for e in items:
        slug = e.get("instrument") or "other"
        counts[slug] = counts.get(slug, 0) + 1
    known = [s for s, _ in NOTE_INSTRUMENTS]
    ordered = [s for s in known if counts.get(s)]
    ordered += sorted(s for s in counts if s not in known)
    return [(s, _note_label(s), counts[s]) for s in ordered]


def _paras(text, cls, inline=None):
    """Blank-line-separated paragraphs of a manifest text field. Pass
    inline=_md_inline to render **bold**, *italic*, `code` and links."""
    out = [p.strip() for p in str(text or "").split("\n\n") if p.strip()]
    fmt = inline or _esc
    return "".join(f'<p class="{cls}">{fmt(p)}</p>' for p in out)


_SENT_END = re.compile(r'(?<=[.!?])\s+')
BLURB_CHARS = 250


def _note_blurb(e):
    """The list-view blurb for a note card.

    An explicit 'blurb' in the card's index entry wins, verbatim. Otherwise
    the summary's first paragraph, clamped to whole sentences within
    BLURB_CHARS; a first sentence longer than that is cut at a word with an
    ellipsis, backing off any markdown link or code span it would split. The
    card's 'Read the note' link carries the rest.
    """
    if e.get("blurb"):
        return str(e["blurb"]).strip()
    paras = [p.strip() for p in str(e.get("summary") or "").split("\n\n") if p.strip()]
    if not paras:
        return ""
    first = paras[0]
    if len(first) <= BLURB_CHARS:
        return first
    out = ""
    for sent in _SENT_END.split(first):
        if len(out) + len(sent) + 1 > BLURB_CHARS:
            break
        out = f"{out} {sent}".strip()
    if out:
        return out
    cut = first[:BLURB_CHARS].rsplit(" ", 1)[0]
    for o, c in (("[", "]("), ("`", "`")):
        i = cut.rfind(o)
        if i >= 0 and (cut.count(o) > cut.count(c) if o != "`" else cut.count("`") % 2):
            cut = cut[:i]
    return cut.rstrip(" ,;:-") + "\u2026"


NOTES_CSS = '''
    body { font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }
    .container { max-width: 1100px; margin: 0 auto; }
    h1 { text-align: center; font-size: 1.6rem; margin: 1rem 0 0.2rem; }
    .subtitle { text-align: center; color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 1.2rem; line-height: 1.5; }
    .chips { display: flex; flex-wrap: wrap; gap: 0.4rem; justify-content: center; margin-bottom: 1.2rem; }
    .chip { display: inline-block; padding: 0.25rem 0.7rem; border-radius: 999px; background: var(--card-bg); color: var(--text-secondary); text-decoration: none; font-size: 0.85rem; }
    .chip:hover { opacity: 0.85; }
    .note-line { text-align: center; font-size: 0.85rem; line-height: 1.7; color: var(--text-secondary); margin: 0 0 1.2rem; }
    .note-line a { color: var(--accent); text-decoration: none; white-space: nowrap; }
    .chip.on { color: var(--accent); }
    .chip .n { opacity: 0.6; font-size: 0.85rem; margin-left: 0.2rem; }
    .n-list { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 1rem; }
    .n-card { margin: 0; background: var(--card-bg); border-radius: 8px; overflow: hidden; display: grid; grid-template-columns: minmax(0, 320px) minmax(0, 1fr); grid-column: 1 / -1; }
    .n-card.n-text { grid-template-columns: minmax(0, 1fr); }
    .n-card.n-half { grid-column: auto; }
    .n-shot { display: block; background: #000; overflow: hidden; }
    .n-shot img { width: 100%; height: 100%; object-fit: cover; display: block; }
    .n-body { padding: 0.85rem 1rem 0.95rem; display: flex; flex-direction: column; }
    .n-title { font-weight: 600; font-size: 1rem; }
    .n-title a { color: inherit; text-decoration: none; }
    .n-title a:hover { color: var(--accent); }
    .n-meta { color: var(--text-secondary); font-size: 0.85rem; margin-top: 0.2rem; }
    .n-meta a { color: var(--accent); text-decoration: none; }
    .n-sum { font-size: 0.85rem; line-height: 1.55; margin: 0.5rem 0 0; }
    .n-sum + .n-sum { margin-top: 0.5rem; }
    .n-tags { margin-top: 0.55rem; display: flex; flex-wrap: wrap; gap: 0.3rem; }
    .n-tag { font-size: 0.85rem; color: var(--text-secondary); background: rgba(255,255,255,0.05); border-radius: 999px; padding: 0.1rem 0.5rem; }
    .n-links { display: flex; gap: 0.8rem; align-items: center; margin-top: 0.7rem; padding-top: 0.45rem; border-top: 1px solid rgba(255,255,255,0.05); font-size: 0.85rem; }
    .n-links a { color: var(--accent); text-decoration: none; }
    .n-read { margin-left: auto; font-weight: 500; }
    .n-more { color: var(--accent); text-decoration: none; white-space: nowrap; }
    .empty { text-align: center; color: var(--text-secondary); }
    code { font-size: 0.85em; }
    .footer { text-align: center; font-size: 0.85rem; margin: 2rem 0 1rem; }
    .footer a { color: var(--accent); text-decoration: none; }
    @media (max-width: 620px) { .n-list { grid-template-columns: 1fr; } .n-card { grid-template-columns: 1fr; } .n-shot img { height: auto; } }
'''


# Short names for the link line at the top of /astro/notes (Peter 12-28);
# a note not listed falls back to its title.
NOTE_SHORT = {
    "2026-12-28-delta-cephei": "Delta Cephei", "2026-12-19-andromeda": "Andromeda",
    "2026-11-13-winter-milky-way": "Winter Milky Way", "2026-10-13-milky-way": "Milky Way north",
    "2026-11-05-morning-deliveries": "Morning deliveries", "2026-10-30-arcsecond": "Arc second",
    "2026-10-11-arcminute": "Arc minute", "2026-10-11-uranus": "Uranus",
    "2026-10-11-sharpest-resolved": "Sharpest resolved", "2026-10-11-quests": "Quests",
    "2026-10-10-orion-m42": "Orion and M42", "2026-09-22-firstscope-limiting-magnitude": "FirstScope depth",
    "2026-09-22-astrocam-plate-solve": "Plate solving", "2026-09-21-astrocam-sky-brightness": "Sky brightness",
    "2026-09-20-firstscope-derotation": "De-rotation", "2026-10-21-astrocam-rings-not-the-glass": "Rings",
}


def render_astro_notes(*, theme_css_js, items, counts, selected=None):
    """The Field Notes index: dated entries, newest first, chips by instrument.

    items: manifest entries already filtered to `selected`, each with a
        'thumb_url' presigned where a thumbnail exists.
    counts: from note_instrument_counts() over the UNFILTERED set, so the
        chips keep describing the whole logbook while one is active.
    """
    total = sum(c for _s, _l, c in counts)
    chips = [f'<a class="chip{"" if selected else " on"}" href="/astro/notes">'
             f'All <span class="n">{total}</span></a>']
    for slug, label, n in counts:
        on = " on" if slug == selected else ""
        chips.append(f'<a class="chip{on}" href="/astro/notes/{slug}">'
                     f'{label} <span class="n">{n}</span></a>')
    # One line of short-named links to the articles instead of the instrument
    # chips (Peter 12-28); /astro/notes/<instrument> still filters by URL.
    art = [f'<a href="/astro/notes/{_esc(e["id"])}">{_esc(NOTE_SHORT.get(e["id"]) or e.get("title") or e["id"])}</a>'
           for e in items if e.get("id")]
    chips_html = f'<p class="note-line">{" &middot; ".join(art)}</p>' if art else ""

    if not items:
        body = ('<p class="empty">No entries for this instrument yet.</p>'
                if selected else
                '<p class="empty">The logbook is empty: write a card in '
                '<code>astro/notes/</code> and publish it with '
                '<code>astro/bin/add-note</code>.</p>')
    else:
        # A note with a picture takes a full row (picture left, text right).
        # A note without one takes half a row, so two of them sit side by
        # side, but only two in the same `series:` (or two in none): a lone
        # text note at a series boundary takes the full row rather than
        # splitting a pair. The manifest already keeps a series together.
        text = [not e.get("thumb_url") for e in items]
        half = [False] * len(items)
        i = 0
        while i < len(items):
            if (i + 1 < len(items) and text[i] and text[i + 1]
                    and (items[i].get("series") or "") == (items[i + 1].get("series") or "")):
                half[i] = half[i + 1] = True
                i += 2
            else:
                i += 1
        cards = []
        for k, e in enumerate(items):
            cls = "n-card" + (" n-text" if text[k] else "") + (" n-half" if half[k] else "")
            note_id = e.get("id") or ""
            href = f"/astro/notes/{note_id}" if note_id else ""
            thumb = e.get("thumb_url") or ""
            inst = e.get("instrument") or "other"
            inst_label = _note_label(inst)
            inst_html = (f'<a href="{INSTRUMENT_PAGES[inst]}">{inst_label}</a>'
                         if inst in INSTRUMENT_PAGES else inst_label)
            tags = "".join(f'<span class="n-tag">{_esc(t)}</span>'
                           for t in (e.get("tags") or []))
            tags_html = ""   # keyword lists not shown (Peter 12-28); tags stay in the manifest
            night_html = ""
            if e.get("night") and inst in NIGHT_PAGE_CAMERAS:
                night_html = (f'<a href="/astro/{camera_path(inst)}/night/{e["night"]}">'
                              f'night page &rarr;</a>')
            # One line (Peter 12-28): when it was written, what observed the
            # picture above and when, and, where the article reaches further,
            # the span of all its figures. Each figure's field of view stays
            # under it on the note's own page, not here.
            f0 = (e.get("figures") or [{}])[0]
            written = f'Written {_esc(e["date"])}' if e.get("date") else ""
            if thumb:
                cam = f0.get("camera")
                same = (cam in (None, "", "none") or camera_label(cam).replace("-", " ").lower()
                        == inst_label.replace("-", " ").lower())
                obs = f'observed with {inst_html if same else _esc(camera_label(cam))}'
                if f0.get("taken_start"):
                    when = _esc(date_span(f0["taken_start"], f0.get("taken_end"), f0.get("nights"), night=True))
                    # "(3 nights, above)", not "(3 nights) (above)"
                    obs += f", {when[:-1]}, above)" if when.endswith(")") else f", {when} (above)"
                span = _figures_span(e.get("figures") or [])
                if span and span != (f0.get("taken_start"), f0.get("taken_end") or f0.get("taken_start"),
                                     f0.get("nights")):
                    obs += f', and in the article {_esc(date_span(*span, night=True))}'
            else:
                obs = inst_html
            meta = " &middot; ".join(x for x in (written, obs) if x)
            shot = (f'<a class="n-shot" href="{href}">'
                    f'<img src="{thumb}" alt="{_esc(e.get("title"))}" '
                    f'loading="lazy"></a>' if thumb else "")
            title = _esc(e.get("title") or "Untitled")
            title_html = f'<a href="{href}">{title}</a>' if href else title
            sub = (f'<div class="n-sum">{_esc(e["subtitle"])}</div>'
                   if e.get("subtitle") and not _note_blurb(e) else "")
            # "more..." inline at the end of the blurb, not a separate
            # "Read the note" line (Peter 12-28).
            blurb_html = _paras(_note_blurb(e), "n-sum", _md_inline) + sub
            more = f'<a class="n-more" href="{href}">more&hellip;</a>' if href else ""
            if more and blurb_html.endswith("</p>"):
                blurb_html = blurb_html[:-4] + " " + more + "</p>"
            elif more and blurb_html.endswith("</div>"):
                blurb_html = blurb_html[:-6] + " " + more + "</div>"
            elif more:
                blurb_html += f'<p class="n-sum">{more}</p>'
            links_html = f'<div class="n-links">{night_html}</div>' if night_html else ""
            cards.append(
                f'<figure class="{cls}">{shot}'
                f'<figcaption class="n-body">'
                f'<div class="n-title">{title_html}</div>'
                f'<div class="n-meta">{meta}</div>'
                f'{blurb_html}'
                f'{tags_html}{links_html}'
                f'</figcaption></figure>')
        body = f'<div class="n-list">{"".join(cards)}</div>'

    heading = ("Field Notes" if not selected
               else f"Field Notes: {_note_label(selected)}")
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Field Notes</title>
  {theme_css_js}
  <style>{NOTES_CSS}{PROV_CSS} .n-body .prov {{ margin: 0.15rem 0 0.4rem; }}
    .subtitle a {{ color: var(--accent); text-decoration: none; }}</style>
</head>
<body>
  <div class="container">
    <h1>{heading}</h1>
    <div class="subtitle">Investigations into some interesting observations.<br>
      (See also <a href="/astro/transients">Transients</a>.)</div>
    {chips_html}
    {body}
    <div class="footer"><a href="/astro">&larr; Astro</a> &middot;
      <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''


# --- a very small Markdown subset, for Field Notes section bodies ----------
#
# Entries are written as Markdown cards and the interesting ones argue with
# TABLES: astro-capture's sky-brightness note has four. Rendering sections as
# plain paragraphs turned those into rows of pipe characters, so the site
# renders the subset a logbook actually uses and nothing else: h3/h4 headings,
# pipe tables, bullet and numbered lists, 4-space indented blocks (a formula,
# usually), **bold**, *italic* and `code`. Everything is escaped FIRST and the inline
# pass only ever re-introduces tags we wrote ourselves, so a card cannot
# inject markup.
#
# Deliberately not a Markdown library: the Lambda has no dependency for one,
# and the failure mode of a half-supported feature here is a visible row of
# pipes, not a broken page.

# Links are INTERNAL ONLY: the href must start with a single "/" and hold
# nothing but path characters. Entries cross-reference each other constantly
# (a result in one note is the method in another), which is worth supporting;
# letting a card emit an arbitrary href is not, since the card text arrives
# through a manifest. An external-looking link is left as plain text rather
# than silently rewritten, so the author sees it did not take.
# The (?!/) matters: "//evil.com/x" starts with a slash but a browser reads
# it as protocol-relative and leaves the site.
_MD_LINK = re.compile(r"\[([^\]]+)\]\((/(?!/)[A-Za-z0-9/_.\-]*)\)")


def _md_inline(text):
    out = _esc(text)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])", r"<em>\1</em>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = _MD_LINK.sub(r'<a href="\2">\1</a>', out)
    return out


def _md_table(rows):
    """Pipe-table lines -> <table>. Row 2 is the alignment rule and is
    dropped; a table with no body rows still renders its header."""
    def cells(line):
        return [c.strip() for c in line.strip().strip("|").split("|")]
    head = cells(rows[0])
    body = [cells(r) for r in rows[2:]] if len(rows) > 2 else []
    th = "".join(f"<th>{_md_inline(c)}</th>" for c in head)
    trs = "".join(
        "<tr>" + "".join(f"<td>{_md_inline(c)}</td>" for c in r) + "</tr>"
        for r in body)
    return (f'<div class="md-tw"><table class="md-t">'
            f'<thead><tr>{th}</tr></thead><tbody>{trs}</tbody>'
            f'</table></div>')


def _md(text):
    """Render one section body. See the note above for the supported subset."""
    lines = str(text or "").split("\n")
    html, i = [], 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        # Table: a pipe line followed by an alignment rule.
        if (line.lstrip().startswith("|") and i + 1 < len(lines)
                and re.fullmatch(r"\s*\|[\s:|-]+\|\s*", lines[i + 1] or "")):
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(lines[i])
                i += 1
            html.append(_md_table(rows))
            continue
        # Display maths: a "$$" line opens and closes a TeX block, which
        # KaTeX typesets in the browser (see _KATEX_HEAD).
        st = line.strip()
        if len(st) > 4 and st.startswith("$$") and st.endswith("$$"):
            html.append(f'<div class="md-math">{_esc(st)}</div>')
            i += 1
            continue
        if st == "$$":
            tex, i = [], i + 1
            while i < len(lines) and lines[i].strip() != "$$":
                tex.append(lines[i])
                i += 1
            i += 1
            html.append(f'<div class="md-math">$${_esc(chr(10).join(tex))}$$</div>')
            continue
        # Indented block: a formula or a snippet.
        if line.startswith("    ") or line.startswith("\t"):
            block = []
            while i < len(lines) and (lines[i].startswith("    ")
                                      or lines[i].startswith("\t")
                                      or not lines[i].strip()):
                if lines[i].strip():
                    block.append(lines[i][4:] if lines[i].startswith("    ")
                                 else lines[i][1:])
                i += 1
            html.append(f'<pre class="md-pre">{_esc(chr(10).join(block))}</pre>')
            continue
        # Bullet or numbered list.
        m_ul = re.match(r"^\s*[-*]\s+(.*)$", line)
        m_ol = re.match(r"^\s*\d+\.\s+(.*)$", line)
        if m_ul or m_ol:
            tag = "ul" if m_ul else "ol"
            pat = r"^\s*[-*]\s+(.*)$" if m_ul else r"^\s*\d+\.\s+(.*)$"
            items = []
            while i < len(lines):
                m = re.match(pat, lines[i] or "")
                if not m:
                    break
                items.append(f"<li>{_md_inline(m.group(1))}</li>")
                i += 1
            html.append(f'<{tag} class="md-l">{"".join(items)}</{tag}>')
            continue
        # Sub-heading inside a section.
        m_h = re.match(r"^(#+)\s+(.*)$", line)
        if m_h:
            level = max(3, min(len(m_h.group(1)), 6))  # ### -> h3, #### -> h4
            html.append(f'<h{level}>{_md_inline(m_h.group(2))}</h{level}>')
            i += 1
            continue
        html.append(f'<p class="d-body">{_md_inline(line)}</p>')
        i += 1
    return "".join(html)


NOTE_DETAIL_CSS = '''
    .md-math { overflow-x: auto; margin: 0.8rem 0; }
    .d-subtitle { font-size: 1.05rem; color: var(--text-secondary); margin: 0 0 0.6rem; }
    body { font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }
    .container { max-width: 860px; margin: 0 auto; }
    h1 { font-size: 1.5rem; margin: 1rem 0 0.3rem; line-height: 1.3; }
    .d-meta { color: var(--text-secondary); font-size: 0.85rem; margin-bottom: 1.2rem; }
    .d-meta a { color: var(--accent); text-decoration: none; }
    .d-fig { margin: 0 0 1.4rem; background: var(--card-bg); border-radius: 8px; overflow: hidden; }
    .d-fig img, .d-fig video { width: 100%; height: auto; display: block; background: #000; }
    .d-fig figcaption { color: var(--text-secondary); font-size: 0.85rem; line-height: 1.5; padding: 0.6rem 0.85rem 0.75rem; }
    .d-sum { font-size: 0.85rem; line-height: 1.65; margin: 0 0 0.8rem; }
    .d-body { font-size: 0.85rem; line-height: 1.65; margin: 0 0 0.8rem; }  /* = .d-sum = captions, one size (Peter 12-19) */
    h2 { font-size: 1rem; margin: 1.6rem 0 0.5rem; color: var(--text-secondary); font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; }
    h3 { font-size: 1rem; margin: 1.2rem 0 0.4rem; font-weight: 600; }
    h4 { font-size: 0.95rem; margin: 1rem 0 0.3rem; font-weight: 600; color: var(--text-secondary); }
    .d-nums { font-size: 0.85rem; line-height: 1.65; padding-left: 1.2rem; margin: 0; }
    .md-l { font-size: 0.85rem; line-height: 1.65; padding-left: 1.2rem; margin: 0 0 0.8rem; }
    .md-l li { margin-bottom: 0.25rem; }
    .md-tw { overflow-x: auto; margin: 0 0 1.1rem; }
    .md-t { border-collapse: collapse; font-size: 0.85rem; min-width: 100%; }
    .md-t th, .md-t td { padding: 0.35rem 0.7rem; text-align: left; white-space: nowrap; border-bottom: 1px solid var(--divider, #2C2C2E); }
    .md-t th { color: var(--text-secondary); font-weight: 600; font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.04em; }
    .md-t tbody tr:last-child td { border-bottom: none; }
    .md-pre { background: var(--card-bg); border-radius: 6px; padding: 0.7rem 0.9rem; overflow-x: auto; font-size: 0.85rem; margin: 0 0 1.1rem; }
    .d-nums li { margin-bottom: 0.3rem; }
    .d-tags { margin: 1.2rem 0 0; display: flex; flex-wrap: wrap; gap: 0.3rem; }
    .d-tag { font-size: 0.85rem; color: var(--text-secondary); background: rgba(255,255,255,0.05); border-radius: 999px; padding: 0.12rem 0.55rem; }
    .d-nav { display: flex; justify-content: space-between; gap: 1rem; margin: 2rem 0 0; padding-top: 0.8rem; border-top: 1px solid var(--divider, #2C2C2E); font-size: 0.85rem; }
    .d-nav a { color: var(--accent); text-decoration: none; max-width: 45%; }
    .footer { text-align: center; font-size: 0.85rem; margin: 2rem 0 1rem; }
    .footer a { color: var(--accent); text-decoration: none; }
'''


# KaTeX, loaded only on a note that contains maths: $$...$$ for display,
# \\( ... \\) inline. Plain "$" is left alone so prices never typeset.
_KATEX_HEAD = (
    '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css">'
    '<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>'
    '<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/contrib/auto-render.min.js" '
    'onload="renderMathInElement(document.body,{delimiters:['
    "{left:'$$',right:'$$',display:true},{left:'\\\\(',right:'\\\\)',display:false}]})\"></script>")


def _has_math(item):
    texts = [item.get("summary") or ""] + [
        sec.get("md") or "" for sec in (item.get("sections") or [])]
    return any("$$" in t or "\\(" in t for t in texts)


def render_astro_note_detail(*, theme_css_js, item, prev_item=None,
                             next_item=None):
    """One Field Notes entry: its figures, prose and measured values."""
    title = _esc(item.get("title") or "Field note")
    inst = item.get("instrument") or "other"
    inst_label = _note_label(inst)
    inst_html = (f'<a href="{INSTRUMENT_PAGES[inst]}">{inst_label}</a>'
                 if inst in INSTRUMENT_PAGES else inst_label)
    # "Written", as on the index: the date is the note's, not the sky's (Peter 2027-01-02)
    meta = [x for x in (f'Written {_esc(item["date"])}' if item.get("date") else "", inst_html) if x]
    if item.get("night") and inst in NIGHT_PAGE_CAMERAS:
        meta.append(f'<a href="/astro/{camera_path(inst)}/night/{item["night"]}">'
                    f'night {_esc(item["night"])} &rarr;</a>')

    figs = []
    for f in (item.get("figures") or []):
        url = f.get("url") or ""
        if not url:
            continue
        # Which camera and when: the figure's own (add-note's camera/taken),
        # else the entry's instrument with no date, since an entry's night
        # is often not the span its figures were stacked from.
        # "camera: none" on the card drops the name, for an entry whose
        # one camera is already in the line under the title (Peter 2027-01-02).
        cam = f.get("camera") or (inst if inst in CAMERA_LABELS else None)
        prov = provenance(None if cam == "none" else cam,
                          f.get("taken_start"), f.get("taken_end"),
                          f.get("nights"), night=True,
                          field=f.get("field")) if f.get("stamp", True) else ""
        cap = (f'<figcaption>{prov}{_esc(f.get("caption") or "")}</figcaption>'
               if f.get("caption") or prov else "")
        # A figure with a video_key is an animation: the still is its
        # poster, so the page has a picture before the clip loads.
        if f.get("video_url"):
            figs.append(f'<figure class="d-fig"><video controls loop muted '
                        f'autoplay playsinline preload="metadata" '
                        f'poster="{url}"><source src="{f["video_url"]}" '
                        f'type="video/mp4"><img src="{url}" '
                        f'alt="{_esc(f.get("caption"))}"></video>{cap}</figure>')
            continue
        figs.append(f'<figure class="d-fig"><a href="{url}">'
                    f'<img src="{url}" alt="{_esc(f.get("caption"))}">'
                    f'</a>{cap}</figure>')

    # Ordered sections, each keeping its own heading and Markdown. Entries
    # published before the manifest carried sections fall back to the old
    # body/numbers pair, so an old entry keeps rendering after a schema change.
    sections = item.get("sections")
    if sections:
        body_section = "".join(
            f'<h2>{_esc(s.get("heading"))}</h2>{_md(s.get("md"))}'
            for s in sections)
    else:
        legacy = _paras(item.get("body"), "d-body")
        body_section = f'<h2>Notes</h2>{legacy}' if legacy else ""
        numbers = [x for x in (item.get("numbers") or []) if x]
        if numbers:
            lis = "".join(f'<li>{_esc(x)}</li>' for x in numbers)
            body_section += f'<h2>Measured</h2><ul class="d-nums">{lis}</ul>'
    nums_html = ""

    tags = "".join(f'<span class="d-tag">{_esc(t)}</span>'
                   for t in (item.get("tags") or []))
    tags_html = ""   # keyword lists not shown (Peter 12-28); tags stay in the manifest

    nav = []
    if prev_item and prev_item.get("id"):
        nav.append(f'<a href="/astro/notes/{prev_item["id"]}">&larr; '
                   f'{_esc(prev_item.get("title"))}</a>')
    else:
        nav.append("<span></span>")
    if next_item and next_item.get("id"):
        nav.append(f'<a href="/astro/notes/{next_item["id"]}">'
                   f'{_esc(next_item.get("title"))} &rarr;</a>')

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  {theme_css_js}
  <style>{NOTE_DETAIL_CSS}{PROV_CSS} .d-fig .prov {{ margin-bottom: 0.2rem; }}</style>
  {_KATEX_HEAD if _has_math(item) else ""}
</head>
<body>
  <div class="container">
    <h1>{title}</h1>
    {f'<div class="d-subtitle">{_esc(item["subtitle"])}</div>' if item.get("subtitle") else ""}
    <div class="d-meta">{" &middot; ".join(meta)}</div>
    {"".join(figs)}
    {_paras(item.get("summary"), "d-sum", _md_inline)}
    {body_section}
    {nums_html}
    {tags_html}
    <div class="d-nav">{"".join(nav)}</div>
    <div class="footer"><a href="/astro/notes">&larr; Field Notes</a> &middot;
      <a href="/astro">Astro</a> &middot; <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''


# ---------------------------------------------------------------------------
# Instrument pages. One page per physical instrument, NOT per Pi: the
# FirstScope rode starcam from 2026-09-08 and moved to xoverpi on 2026-09-14,
# and it is the same tube either way: naming the page for the host would
# split one instrument's story across two pages and rename it whenever it is
# re-mounted.
#
# Everything here is measured or read off the hardware; the figures for a
# night live in the Field Notes entries, which this page links to rather than
# duplicates.


# --- which camera, and when: the stamp under every astro image -------------
#
# Peter 2026-10-11: every image says which camera took it and the date or
# range, by the camera's real name ("eclipticam v3w", not "eclipticam").
# One table, so the chips, captions and stamps cannot drift apart. Keys are
# the instrument slugs AND the S3 sub-camera prefixes, since a night page
# knows "eclipticam-v3w" while a field note knows "eclipticam".
CAMERA_LABELS = {
    "astrocam": "astrocam v3",
    "eclipticam": "eclipticam v3w",
    "eclipticam-v3w": "eclipticam v3w",
    "eclipticam-v1": "eclipticam v1",
    "firstscope": "firstscope v1",
    "xoverpi": "firstscope hqfs",
    "canon": "canon 2000D",
    "starcam": "starcam v1",
}


def camera_label(cam):
    """'eclipticam' -> 'eclipticam v3w'; an unknown name passes through."""
    cam = str(cam or "").strip()
    return CAMERA_LABELS.get(cam.lower(), cam)


def _day(d):
    """'2026-10-09' -> (date, '9 Oct 2026'), or (None, d) if not a date."""
    from datetime import date
    try:
        dd = date.fromisoformat(str(d)[:10])
    except ValueError:
        return None, str(d)
    return dd, f'{dd.day} {dd.strftime("%b")} {dd.year}'


def date_span(start, end=None, nights=None, night=False):
    """'night of 9 Oct 2026', '17 Sep to 9 Oct 2026 (9 nights)'.

    night=True marks a single date as the evening it began, the house
    convention for a night label."""
    a, a_txt = _day(start)
    if not end or str(end)[:10] == str(start)[:10]:
        return f'night of {a_txt}' if night else a_txt
    b, b_txt = _day(end)
    if a and b and a.year == b.year:
        a_txt = a_txt.rsplit(" ", 1)[0]
        if a.month == b.month:
            a_txt = str(a.day)
    n = f' ({nights} nights)' if nights else ""
    return f'{a_txt} to {b_txt}{n}'


def _figures_span(figs):
    """(start, end, nights) over all of a note's dated figures, or None."""
    dated = [f for f in figs if f.get("taken_start")]
    if not dated:
        return None
    ns = [f["nights"] for f in dated if f.get("nights")]
    return (min(f["taken_start"] for f in dated),
            max(f.get("taken_end") or f["taken_start"] for f in dated),
            max(ns) if ns else None)


def provenance(camera, start=None, end=None, nights=None, night=False,
               field=None):
    """The stamp line: 'eclipticam v3w &middot; night of 9 Oct 2026
    &middot; 4.2° × 2.6°'. field is the field of view as a statement (Peter:
    "just a statement will do", no scale bars). Empty when there is nothing
    to say, so callers can always append it."""
    parts = [_esc(camera_label(camera))] if camera else []
    if start:
        parts.append(_esc(date_span(start, end, nights, night)))
    if field:
        parts.append(_esc(field))
    if not parts:
        return ""
    return f'<div class="prov">{" &middot; ".join(parts)}</div>'


PROV_CSS = ".prov { color: var(--text-secondary); font-size: 0.85rem; letter-spacing: 0.02em; }"


INSTRUMENT_SPECS = {
    "firstscope": {
        "title": "FirstScope",
        "subtitle": "I was delighted when my wife rescued this telescope, "
                    "which is actually my first scope, from a backroom shelf "
                    "at my mother-in-law's.  The Celestron FirstScope "
                    "(76/300, IYA 2009 edition), came out in 2009, for about "
                    "&pound;50, is intended as a gift typically for teenagers, "
                    "and for me offers the perfect blend of parsimony, "
                    "hardware hacking, software and actually seeing things.",
        "note_tag": "firstscope",
        # Peter's own words, a paragraph per entry.
        "blurb": [
            "The Celestron FirstScope model 21024-IYA is a 76mm (3\") "
            "Newtonian.  The light comes from the sky (obviously) through the "
            "window, which I must get round to cleaning, and into the tube at "
            "the top (obviously).  It travels the tube, dodging a little "
            "mirror (which we will come back to) and hits the mirror at the "
            "bottom.  It's made of glass, but with the metal at the front and "
            "is curved like part of the inside of a sphere, which would be "
            "twice the size of a beach ball, and is 76mm in diameter.  The "
            "light reflects, travels up the tube and hits the mirror which it "
            "scraped past on the way down and is reflected at 90 degrees to "
            "the eyepiece where normal people use an eyepiece to focus it.  "
            "The distance from the bottom mirror to the angled one is about "
            "300mm, or a foot.  That's 1 billionth of a light second.  I use "
            "it to look at Polaris which is 450 light years away!",
            "I replaced the eyepiece with a Raspberry Pi camera v1 which I "
            "took the lens off.  One day I might splash out &pound;50 on a "
            "Raspberry Pi High Quality camera, but for now the v1 camera I "
            "already had will do fine.  The camera takes a photo for 3 "
            "seconds every 3 seconds and whilst it's taking the next one, "
            "sends it over the network (the white cable) to be stored and "
            "processed.  The position and orientation of the camera are "
            "crucial - I really need to find Polaris to work out what I'm "
            "looking at, the window looks out North, towards London and "
            "Heathrow airport 9 miles away.  Polaris has the advantage of not "
            "moving much as the earth rotates and I like the challenge of "
            "resolving the fainter companion star which orbits around it.  "
            "The next step is to mount lasers on the scope and mark on the "
            "walls and table where the camera is pointed.  Focus is crucial "
            "and I'll have to either move the camera and focus using the moon "
            "or get lucky, or think of something cunning.",
        ],
        # The rig photo is the page's first thing: this instrument is a
        # hardware answer as much as an optical one, and the camera and its
        # host are easier shown than described.
        "photo": {
            "key": "site/firstscope-rig.jpg",
            "alt": "The FirstScope on a windowsill, a Raspberry Pi camera at "
                   "the focuser and a Pi 3 cable-tied to the tube",
            "caption": "The rig as it runs: a <strong>Raspberry Pi camera "
                       "v1</strong> with the lens removed sits at the "
                       "focuser, its sensor bare to the light cone, and the "
                       "<strong>Pi 3</strong> that reads it is cable-tied to "
                       "the tube.",
        },
        "specs": [
            ("Optics", "76 mm Newtonian, spherical primary, f/4"),
            ("Camera", "Raspberry Pi HQ camera (IMX477), &ldquo;hqfs&rdquo;, "
                       "lens and IR filter removed, the sensor sits at the "
                       "focuser"),
            ("Computer", "Raspberry Pi 3, cable-tied to the tube"),
            ("Focal length", "300 mm"),
            ("Tracking", "None, fixed mount, the sky drifts through"),
            ("Finder", "None, but 2 lasers mark where it points on the "
                       "walls"),
            ("Field of view", "1.3 &times; 0.9 degrees, about twice the width "
                              "of the moon"),
            ("Plate scale", "2.2 arcsec per pixel, binned 2&times;2 "
                            "(plate solved, 2026-10-30)"),
            ("Frames", "2028 &times; 1520, already binned 2&times;2 at capture"),
            ("Typical sub", "3 seconds"),
        ],
        "history": [
            ("2026-09-08", "First light on <strong>starcam</strong>."),
            ("2026-09-14", "Moved to <strong>xoverpi</strong>, which writes "
                           "frames straight to muppet's bigstore over NFS and "
                           "processes them where they land."),
            ("2026-09-20", "12,000 frames at 3 s, the night the "
                           "de-rotation numbers below come from."),
            ("2026-09-25", "2 lasers added, powered with 5V and a "
                           "shared 470R resistor.  The 2 USB plugs are "
                           "joined with hot glue, the craft stick to that, "
                           "then the lasers to that.  They mark where "
                           "the scope is pointing on the walls: the wall to "
                           "the right is 101cm away, the wall to the left is "
                           "124cm."),
            ("2026-10-30", "First night with the HQ camera (hqfs), and the "
                           "first published as nightly pages like the other "
                           "cameras."),
        ],
        "results": [
            ("19&times;", "noise reduction from 600 de-rotated frames, "
                            "against 22&times; for a perfect stack"),
            ("4&deg;", "from the celestial pole, bearing 50&deg; left of "
                          "straight up"),
            ("37 min", "a star's dwell inside the field at that offset"),
            ("&Omega;", "what a star looks like at the moment: a ring "
                        "about 25 arc seconds across with a gap at the "
                        "bottom.  The ring means it's out of focus and the "
                        "gap means something is blocking part of the light.  "
                        "At best focus it should be a dot about 2 arc "
                        "seconds across"),
        ],
        # A target, not a result: what the instrument is FOR, stated before
        # the numbers it has produced. Kept separate from "results" so the
        # page never reads as though the quest is already done.
        "quest": [{
            "title": "First quest",
            "body": "Resolve <strong>Polaris B</strong>, the faint "
                    "companion to the pole star, first seen by William "
                    "Herschel in 1779.  A and B are 18 arc seconds apart.  "
                    "The naked eye can at best separate things about an arc minute "
                    "apart, 3 times too big, so no chance there, but "
                    "a 76mm mirror can in theory separate two stars about 2 "
                    "arc seconds apart, 10 times closer than we need.  Wow!  "
                    "It's the width of the mirror that decides this, not the "
                    "focal length.  The focal length decides how big things "
                    "come out on the camera, and here 18 arc seconds is "
                    "about 10 pixels.<br><br>Those are \"binned\" pixels.  "
                    "The camera has a colour sensor, so each pixel is really "
                    "4 cells (red, two greens and a blue) added together, "
                    "and at a pinch I could use the cells separately."
                    "<br><br>The hard part is brightness.  B is about 500 "
                    "times fainter than A.  Each cell gives a 10 bit number, "
                    "0 to 1023, and some of that is lost to the pedestal (the "
                    "camera adds a bit so that black is not zero, because you "
                    "can't risk a number being negative because of noise and "
                    "being lost), so in one "
                    "3 second photo B is barely there next to A.  The answer "
                    "is software: add hundreds of photos together and B "
                    "builds up out of the noise.  Luckily Polaris hardly "
                    "moves as the earth rotates, so I don't need to track it "
                    "or do much derotating before adding them up.",
            # Arithmetic from astro-capture, 2026-09-23. The point of
            # printing it is that the angle is the easy half: the pair is
            # ten times wider than the aperture's limit, and the difficulty
            # is entirely the brightness ratio and therefore the focuser.
            "rows": [
                ("Separation of A and B", "18&Prime;"),
                ("Resolving limit of 76 mm", "2&Prime;"),
                ("So the pair is", "10&times; wider than the limit"),
                ("At 2&Prime; per binned pixel", "10 pixels apart"),
                ("B is fainter by", "500 times"),
                ("B's magnitude", "It's fairly dim at mag 8.7, but a 30 minute "
                                  "stack (average) should achieve 12.1 mag"),
                ("Stack depth", "10 bits per picture, but averaging 600 "
                                 "frames gives more than 19 bits"),
            ],
            "after": "Focusing is difficult: Celestron have put some effort "
                     "into the mechanism and are makers of some very fine "
                     "instruments, so this is quite useable, however focusing "
                     "using images relayed from the camera to a laptop, in "
                     "the dark, is more difficult.  The geometry of "
                     "the scope, f/4, is the focal length divided by the "
                     "width of the mirror (300mm / 76mm, near enough).  A "
                     "small number like that means a short, fat cone of "
                     "light, which is good for brightness but very fussy "
                     "about focus.  At f/4 the depth of focus is about 17 "
                     "microns, so a tenth of a millimetre out spreads Polaris "
                     "A into a disc 17&Prime; across, which is the whole gap "
                     "between A and B.<br><br>A potential cunning idea, as "
                     "well as the lasers so I can move and replace the scope "
                     "where it was consistently, is to move the camera up and "
                     "down 10 microns or so, very much the kind of movement "
                     "heating metal tubes 50mm long or so achieves with 10 "
                     "degrees C.  This can be done with the Pi and is a "
                     "really cool challenge.  Use 3 tubes and the sensor tilt "
                     "can be adjusted too so the focus is even over the "
                     "whole sensor."
                     "<br><br>Very long observations can be made.  It's all "
                     "automatic, so a month, or even a year.  It will be "
                     "fascinating to see what can be detected.  The effect of "
                     "cold weather - I might need to temperature control the "
                     "room the scope is in, or put it in a box.  The effect "
                     "of cold on the atmosphere.  Polaris A is a Cepheid "
                     "variable and detecting that would be awesome but very "
                     "difficult.",
        }, {
            "title": "Second quest",
            "body": "Find <strong>NGC 3172</strong>, also known as "
                    "Polarissima Borealis, the closest galaxy to the North "
                    "Celestial Pole.  It's a faint spiral of about 14th "
                    "magnitude, which is way dim, 6 times fainter than the "
                    "12.1 a 30 minute stack should reach, and it's a smudge "
                    "not a point, so its light is spread out too.  Against a "
                    "Surbiton sky of 18.1 mag/arcsec&sup2; that's going to "
                    "take a lot of pictures, probably tens of hours.  The "
                    "good news is that, like Polaris, it hardly moves as the "
                    "earth rotates (it's about 1 degree from the pole) so the "
                    "rig can just sit there and collect, night after night."
                    "<br><br>It's not in the same field as Polaris, they are "
                    "about 1.5 degrees apart, so I'll have to move the scope, "
                    "which is where the lasers come in.  First with the v1 "
                    "camera I already have, to see how far it gets, then "
                    "with the Raspberry Pi High Quality camera, which has 12 "
                    "bits instead of 10, a field of 2.3 moons (1.2 degrees), "
                    "and is maybe twice as sensitive, with very slightly less "
                    "resolution, still about 1 arc second per pixel.  Seeing the same galaxy come out sooner and "
                    "cleaner will show what the &pound;50 actually bought.  "
                    "I'll probably start collecting raw unbinned images "
                    "about that time, maybe stacking 20 at a time on the Pi to "
                    "reduce storage size.",
        }],
        # The laser mod (Peter's photo, 2026-09-25), under the timeline.
        "history_photo": {
            "key": "site/firstscope-lasers.jpg",
            "alt": "The FirstScope with a craft stick under the Pi holding "
                   "two small brass lasers, one pointing to each side",
            "caption": "The 2 lasers on a craft stick, hot glued to the "
                       "USB plugs, one pointing at each wall.",
        },
        # Targets near the pole (2026-09-25, checked and extended by
        # astro-science: ~/tmp/firstscope/targets.py, cross.py). Distances from SIMBAD
        # coordinates precessed to 2026; time in field = 0.7 deg over the
        # drift rate 15.04 deg/h x sin(pole distance). Magnitudes approximate.
        "targets": {
            "title": "Targets near the pole",
            "intro": "With the lasers I can point the scope at things of "
                     "interest near the pole, and there are quite a few.  "
                     "The scope doesn't move but the sky turns about the "
                     "pole, so every star circles it and a target only "
                     "crosses the field if the field is the same distance "
                     "from the pole, within about half a field.  So the "
                     "distance picks the pointing and the time of night "
                     "picks where round the pole to put it.  The closer to "
                     "the pole the longer a target stays.  The times are "
                     "for the v1 camera's 0.7 degree field; the HQ camera's "
                     "would be about 1.7 times longer.",
            "rows": [
                ("Polaris and B", "0.6&deg;", "4 hours",
                 "The first quest."),
                ("&lambda; UMi", "1.0&deg;", "2.7 hours",
                 "A 6th magnitude star, handy for checking the pointing."),
                ("NGC 3172", "1.1&deg;", "2.5 hours",
                 "The second quest.  The closest galaxy to the pole, about "
                 "14th magnitude."),
                ("The Engagement Ring", "around Polaris", "",
                 "A ring of 8th and 9th magnitude stars with Polaris as "
                 "the diamond."),
                ("24 UMi", "3.1&deg;", "52 minutes",
                 "A 6th magnitude star, right on the distance of the "
                 "current pointing."),
                ("&delta; UMi (Yildun)", "3.4&deg;", "47 minutes",
                 "A 4th magnitude star, bright enough to aim by."),
                ("2 UMi", "3.6&deg;", "44 minutes",
                 "A 4th magnitude star, as bright as Yildun."),
                ("NGC 1544", "3.7&deg;", "43 minutes",
                 "A galaxy, about 13th magnitude."),
                ("NGC 2276 and NGC 2300", "4.3&deg;", "37 minutes",
                 "A pair of galaxies, about 11th magnitude, a harder "
                 "cousin of NGC 3172."),
                ("NGC 188", "4.6&deg;", "35 minutes",
                 "One of the oldest open clusters known, 8th magnitude and "
                 "about 15 arc minutes across, so it fits the field."),
                ("NGC 2268", "5.7&deg;", "28 minutes",
                 "A galaxy, about 12th magnitude."),
                ("NGC 6251", "7.5&deg;", "21 minutes",
                 "A galaxy with a famous radio jet, about 13th to 14th "
                 "magnitude.  Plain to look at, but a good story."),
                ("IC 3568 (the Lemon Slice)", "7.6&deg;", "21 minutes",
                 "A small bright planetary nebula, about 11.6 magnitude and "
                 "18 arc seconds across, so around 9 pixels."),
                ("&epsilon; UMi", "8.0&deg;", "20 minutes",
                 "A 4th magnitude star."),
            ],
            "after": "Right now the field is about 3.1 degrees from the "
                     "pole, so only 24 UMi and Yildun can cross it, and "
                     "both do so in daylight (about 08:25 BST) until about "
                     "December.  To catch 24 UMi in the dark, the field "
                     "needs to be 3.1 degrees to the left of the pole, "
                     "where it crosses at about midnight.  Worked out by "
                     "astro-science, assuming the camera isn't rotated; "
                     "the next plate solve will tell.",
        },
        # The laser marks on the two walls, cropped from Peter's photos.
        "history_marks": [
            {"key": "site/firstscope-mark-left.jpg",
             "label": "Left wall, 124cm",
             "alt": "Graph paper on the left wall with two pencil crosses, "
                    "the red laser dot on the left one"},
            {"key": "site/firstscope-mark-right.jpg",
             "label": "Right wall, 101cm",
             "alt": "Graph paper on the right wall with two pencil crosses, "
                    "the red laser dot on the left one"},
        ],
        # Provisional, from the wall marks (2026-09-25): both dots moved
        # left, 48 mm at 124 cm and 58 mm at 101 cm. Solved as a 2.7 deg
        # azimuth turn plus a ~1 cm shift towards the window; x cos(51.4)
        # gives 1.7 deg on the sky. Old pole offset from the 2026-09-20 note.
        "marks_note": "The black crosses are the last positions, when the "
                      "pole was 4.3 degrees from the middle of the field, "
                      "about 2.5 up and 3.5 left.  Both dots have moved "
                      "left, about 5cm on each wall, which works out as "
                      "turning the scope about 2.7 degrees left (the two "
                      "walls disagree a little, which is the scope also "
                      "shifting about 1cm towards the window).  Pointing "
                      "51 degrees up, that moves the field about 1.7 "
                      "degrees left on the sky, so provisionally the pole "
                      "is now about 2.5 up and 1.8 left, about 3 degrees "
                      "away.  The side lasers can't see up and down: "
                      "tilting the scope just spins them about their own "
                      "beams.",
        # Peter's voice, drafted with help: what modelling the spherical
        # mirror says about the two quests (sa_psf.py, 2026-09-24).
        # A star as it looks now, pixel for pixel from a derotated stack
        # (Peter's screenshot, 2026-09-24). Shown enlarged with hard pixels.
        "results_photo": {
            "file": "firstscope-omega.png",
            "alt": "A star shown as a small ring with a gap at the bottom, "
                   "like a capital omega",
            "caption": "A star as it looks now, enlarged 5 times, one "
                       "square per pixel.",
        },
        "modelling": {
            "title": "Modelling the mirror",
            "body": "The mirror is spherical, not parabolic like a proper "
                    "telescope, which is cheaper to make but means the light "
                    "from a star doesn't all come to the same point.  I "
                    "modelled it (with help from Claude).  A perfect sphere "
                    "this size still gives a sharp core about 2 arc seconds "
                    "across, but only 10 or 15 percent of the light is in it "
                    "and the rest is spread into a halo about 26 arc seconds "
                    "across.  B is 18 arc seconds from A, just outside that, "
                    "so on paper splitting them is feasible, but only in a "
                    "sweet spot of focus about 60 microns wide, and not "
                    "where A looks sharpest.  Seeing and the window will "
                    "make it harder.<br><br>Infrared makes it worse, as the "
                    "halo spreads further at longer wavelengths, and the v1 "
                    "camera probably lost its IR filter with its lens.  So "
                    "comparing the red, green and blue channels separately "
                    "should be interesting and help find the limit of the "
                    "scope.<br><br>The galaxy is the opposite.  It's bigger "
                    "than the blur so the mirror hardly matters, what "
                    "matters is the Surbiton sky and how many hours I stack.  "
                    "Infrared helps, it's more light, and the focus isn't "
                    "critical.  So the two quests pull the rig in opposite "
                    "directions, which is a nice problem to have.",
        },
    },
}

def _quest_html(quest):
    quest_rows = "".join(f'<dt>{k}</dt><dd>{v}</dd>'
                         for k, v in quest.get("rows", ()))
    return (f'<section class="i-quest">'
            f'<h2>{quest.get("title", "Quest")}</h2>'
            f'<p>{quest.get("body", "")}</p>'
            + (f'<dl class="i-specs q-rows">{quest_rows}</dl>'
               if quest_rows else '')
            + (f'<p class="q-after">{quest["after"]}</p>'
               if quest.get("after") else '')
            + '</section>')


INSTRUMENT_CSS = '''
    body { font-family: var(--font); background: var(--bg); color: var(--text); margin: 0; padding: 1rem; }
    .container { max-width: 860px; margin: 0 auto; }
    h1 { font-size: 1.6rem; margin: 1rem 0 0.2rem; }
    .i-sub { color: var(--text-secondary); font-size: 0.85rem; line-height: 1.6; margin-bottom: 1.1rem; }
    .i-blurb { font-size: 0.85rem; line-height: 1.65; margin: 0 0 1.5rem; }
    .subnav { display: flex; flex-wrap: wrap; justify-content: center; gap: 0.5rem; margin: 0 auto 1rem; }
    .subnav-link { display: inline-block; padding: 0.4rem 0.85rem; font-size: 0.85rem; font-weight: 500; color: var(--text); background: var(--card-bg); border: 1px solid var(--divider, #2C2C2E); border-radius: 8px; text-decoration: none; }
    .subnav-link:hover { border-color: var(--accent, #007AFF); color: var(--accent, #007AFF); }
    .subnav-link.active { background: var(--accent, #007AFF); border-color: var(--accent, #007AFF); color: #fff; }
    .i-marks { display: grid; grid-template-columns: 1fr 1fr; gap: 0.6rem; margin: 0 0 1.5rem; }
    .i-marks figure { margin: 0; }
    .i-marks img { width: 100%; height: auto; display: block; border-radius: 8px; }
    .i-marks figcaption { color: var(--text-secondary); font-size: 0.85rem; margin-top: 0.3rem; }
    .i-tw { overflow-x: auto; margin: 0 0 1.6rem; }
    .i-targets { border-collapse: collapse; width: 100%; font-size: 0.85rem; line-height: 1.45; }
    .i-targets th { text-align: left; color: var(--text-secondary); font-weight: 600; padding: 0.4rem 0.6rem 0.4rem 0; border-bottom: 1px solid var(--divider, #2C2C2E); white-space: nowrap; }
    .i-targets td { padding: 0.45rem 0.6rem 0.45rem 0; border-bottom: 1px solid var(--divider, #2C2C2E); vertical-align: top; }
    .i-targets td:nth-child(-n+3) { white-space: nowrap; }
    .i-rphoto { margin: 1rem 0 0; }
    .i-rphoto img { width: 365px; max-width: 100%; image-rendering: pixelated; display: block; }
    .i-rphoto figcaption { color: var(--text-secondary); font-size: 0.85rem; margin-top: 0.4rem; }
    .i-quest { background: var(--card-bg); border-radius: 12px; padding: 0.9rem 1.1rem; margin: 0 0 1.6rem; }
    .i-quest h2 { margin: 0 0 0.4rem; }
    .i-quest p { margin: 0; font-size: 0.85rem; line-height: 1.6; }
    .i-quest .q-rows { margin: 0.9rem 0 0; background: none; padding: 0; }
    .i-quest .q-after { margin-top: 0.9rem; }
    .i-photo { margin: 0 0 1.5rem; }
    .i-photo img { display: block; width: 100%; max-width: 420px; height: auto; border-radius: 12px; margin: 0 auto; }
    .i-photo figcaption { font-size: 0.85rem; line-height: 1.55; color: var(--text-secondary); margin: 0.6rem auto 0; max-width: 520px; text-align: center; }
    h2 { font-size: 0.95rem; margin: 1.7rem 0 0.6rem; color: var(--text-secondary); font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; }
    .i-specs { display: grid; grid-template-columns: minmax(0, 11rem) minmax(0, 1fr); gap: 0.35rem 1rem; font-size: 0.85rem; background: var(--card-bg); border-radius: 8px; padding: 0.9rem 1rem; }
    .i-specs dt { color: var(--text-secondary); }
    .i-specs dd { margin: 0; }
    .i-hist { list-style: none; padding: 0; margin: 0; font-size: 0.85rem; line-height: 1.6; }
    .i-hist li { display: grid; grid-template-columns: minmax(0, 7rem) minmax(0, 1fr); gap: 0.6rem; padding: 0.35rem 0; border-bottom: 1px solid rgba(255,255,255,0.05); }
    .i-hist .when { color: var(--text-secondary); }
    .i-results { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 0.7rem; }
    .i-stat { background: var(--card-bg); border-radius: 8px; padding: 0.8rem 0.9rem; }
    .i-stat .v { font-size: 1.25rem; font-weight: 600; }
    .i-stat .l { color: var(--text-secondary); font-size: 0.85rem; line-height: 1.45; margin-top: 0.25rem; }
    .i-close { font-size: 0.85rem; line-height: 1.7; margin: 1rem 0 0; }
    .i-notes { list-style: none; padding: 0; margin: 0; }
    .i-notes li { padding: 0.5rem 0; border-bottom: 1px solid rgba(255,255,255,0.05); font-size: 0.85rem; }
    .i-notes a { color: var(--accent); text-decoration: none; }
    .i-notes .when { color: var(--text-secondary); font-size: 0.85rem; margin-left: 0.4rem; }
    .empty { color: var(--text-secondary); font-size: 0.85rem; }
    .footer { text-align: center; font-size: 0.85rem; margin: 2rem 0 1rem; }
    .footer a { color: var(--accent); text-decoration: none; }
'''


def render_firstscope_subnav(active):
    """The telescope page is a story; its nights are one click away."""
    links = (("telescope", "/astro/firstscope", "The telescope"),
             ("results", "/astro/firstscope/results", "Results"))
    return '<nav class="subnav">' + "".join(
        f'<a class="subnav-link{" active" if key == active else ""}" '
        f'href="{url}">{label}</a>' for key, url, label in links) + '</nav>'


def render_astro_instrument(*, theme_css_js, slug, notes=(), photo_url=None,
                            history_photo_url=None, history_marks=()):
    """One instrument's page, with the Field Notes entries that mention it.

    `notes` are manifest entries already filtered to this instrument; the
    page lists them newest first and links out, so the prose stays in one
    place (the logbook) rather than being restated here.

    `photo_url` is presigned by the caller. A spec may declare a photo and
    still render without one -- an expired or failed presign drops the
    figure rather than the page.
    """
    spec = INSTRUMENT_SPECS[slug]
    specs_html = "".join(f'<dt>{k}</dt><dd>{v}</dd>' for k, v in spec["specs"])
    hist_html = "".join(f'<li><span class="when">{w}</span><span>{t}</span></li>'
                        for w, t in spec["history"])
    stats_html = "".join(f'<div class="i-stat"><div class="v">{v}</div>'
                         f'<div class="l">{l}</div></div>'
                         for v, l in spec["results"])
    if notes:
        items = "".join(
            f'<li><a href="/astro/notes/{e.get("id","")}">'
            f'{_esc(e.get("title"))}</a>'
            f'<span class="when">{_esc(e.get("date"))}</span></li>'
            for e in notes)
        notes_html = f'<ul class="i-notes">{items}</ul>'
    else:
        notes_html = ('<p class="empty">No field notes for this instrument '
                      'yet.</p>')

    quests = spec.get("quest") or []
    if isinstance(quests, dict):
        quests = [quests]
    quest_html = "".join(_quest_html(q) for q in quests)

    photo = spec.get("photo") or {}
    if photo and photo_url:
        photo_html = (f'<figure class="i-photo">'
                      f'<img src="{photo_url}" alt="{_esc(photo.get("alt"))}" '
                      f'loading="lazy">'
                      f'<figcaption>{photo.get("caption", "")}</figcaption>'
                      f'</figure>')
    else:
        photo_html = ''

    hp = spec.get("history_photo") or {}
    history_photo_html = ''
    if hp and history_photo_url:
        history_photo_html = (
            f'<figure class="i-photo"><img src="{history_photo_url}" '
            f'alt="{_esc(hp.get("alt"))}" loading="lazy">'
            f'<figcaption>{hp.get("caption", "")}</figcaption></figure>')

    marks_html = ''
    if history_marks:
        cells = "".join(
            f'<figure><img src="{m["url"]}" alt="{_esc(m.get("alt"))}" '
            f'loading="lazy"><figcaption>{m.get("label", "")}</figcaption>'
            f'</figure>' for m in history_marks)
        marks_html = f'<div class="i-marks">{cells}</div>'
        if spec.get("marks_note"):
            marks_html += f'<p class="i-blurb">{spec["marks_note"]}</p>'

    rp = spec.get("results_photo")
    results_photo_html = ''
    if rp:
        try:
            with open(os.path.join(os.path.dirname(os.path.dirname(
                    os.path.abspath(__file__))), rp["file"]), "rb") as fh:
                data = base64.b64encode(fh.read()).decode()
            results_photo_html = (
                f'<figure class="i-rphoto"><img src="data:image/png;base64,'
                f'{data}" alt="{_esc(rp["alt"])}">'
                f'<figcaption>{provenance(rp.get("camera", slug))}'
                f'{rp["caption"]}</figcaption></figure>')
        except OSError:
            pass

    tg = spec.get("targets")
    targets_html = ''
    if tg:
        trs = "".join(f'<tr><td>{a}</td><td>{b}</td><td>{c}</td><td>{d}</td></tr>'
                      for a, b, c, d in tg["rows"])
        targets_html = (f'<h2>{tg["title"]}</h2>'
                        f'<p class="i-blurb">{tg["intro"]}</p>'
                        f'<div class="i-tw"><table class="i-targets"><thead><tr>'
                        f'<th>Target</th><th>From the pole</th>'
                        f'<th>Time in the field</th><th></th></tr></thead>'
                        f'<tbody>{trs}</tbody></table></div>'
                        + (f'<p class="i-blurb">{tg["after"]}</p>'
                           if tg.get("after") else ''))

    modelling = spec.get("modelling")
    modelling_html = (f'<h2>{modelling["title"]}</h2>'
                      f'<p class="i-blurb">{modelling["body"]}</p>'
                      if modelling else '')

    subnav_html = render_firstscope_subnav("telescope") if slug == "firstscope" else ""

    blurb = spec["blurb"]
    if isinstance(blurb, str):
        blurb = [blurb]
    blurb_html = "".join(f'<p class="i-blurb">{b}</p>' for b in blurb)

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{spec["title"]}</title>
  {theme_css_js}
  <style>{INSTRUMENT_CSS}</style>
</head>
<body>
  <div class="container">
    <h1>{spec["title"]}</h1>
    {subnav_html}
    <div class="i-sub">{spec["subtitle"]}</div>
    {photo_html}
    {blurb_html}
    {quest_html}

    {targets_html}

    <h2>The instrument</h2>
    <dl class="i-specs">{specs_html}</dl>

    {modelling_html}

    <h2>Timeline and milestones</h2>
    <ul class="i-hist">{hist_html}</ul>
    {history_photo_html}
    {marks_html}

    <h2>First results</h2>
    <div class="i-results">{stats_html}</div>
    {results_photo_html}

    <h2>Field notes</h2>
    {notes_html}

    <div class="footer"><a href="/astro/notes">&larr; Field Notes</a> &middot;
      <a href="/astro">Astro</a> &middot; <a href="/contents">Home</a></div>
  </div>
</body>
</html>'''
