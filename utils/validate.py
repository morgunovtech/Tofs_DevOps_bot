"""One set of value rules for every door a value comes through: .env, a
button in the chat, the JSON import, a restored database and the scheduler
that finally uses it. A rule returns the clean value or None — the caller
says what it refused and falls back to its default. No project imports
beyond utils.parse: config imports this module."""

import json
import re
from urllib.parse import unquote, urlsplit

from utils.parse import parse_hour_range

HOURS = (0, 23)
CHECK_INTERVAL_MIN = (1, 1440)     # minutes between two checks of a site
FAIL_THRESHOLD = (1, 10)           # failed checks in a row before an alert
SLOW_MS = (100, 120_000)           # «slow» threshold, milliseconds
# The dials that used to live only in .env and are set in the chat too
# («🛠 Тонкие настройки»): config.py reads the .env value through the same
# bound, so a value is refused the same way whichever door it comes through.
ESCALATION_REPEAT_MIN = (0, 1440)  # first reminder about a down site; 0 = none
SSL_RENEW_WARN_DAYS = (0, 60)      # «auto-renewal looks broken» this close to expiry; 0 = off
DISK_ALERT_PCT = (50, 99)          # below 50 a prune would fire on a near-empty disk
LINKS_INTERVAL_HOURS = (0, 168)    # between two link crawls; 0 = no crawl
DEEP_SAMPLE = (0, 100)             # pages from the sitemap in the deep 5xx probe; 0 = off
SEO_PAGES = (1, 50)                # pages besides the home page in the search audit
SEO_MIN_TEXT = (0, 100_000)        # characters of text below which a page is «thin»; 0 = off
HB_NAME_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789-_")


def int_in(value, lo: int, hi: int) -> int | None:
    """An int — or a string of ASCII digits — within lo..hi; anything else
    (True, '²', 1.5, None, 10**12) → None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        raw = value.strip()
        if not raw.isascii() or not raw.lstrip("-").isdigit():
            return None
        value = int(raw)
    return value if isinstance(value, int) and lo <= value <= hi else None


def hour(value) -> int | None:
    """0..23: anything else crashes CronTrigger at every start."""
    return int_in(value, *HOURS)


def quiet_hours(value) -> str | None:
    """A '23-8' range utils.parse understands, else None."""
    return value.strip() if isinstance(value, str) and parse_hour_range(value.strip()) else None


def job_name(name) -> bool:
    """Latin, digits, «-» and «_», up to 20: the name goes into the ping URL
    and into 64-byte callback_data (20 CJK characters would be 60 bytes)."""
    return isinstance(name, str) and 0 < len(name) <= 20 and set(name) <= HB_NAME_CHARS


def headers_json(value) -> str | None:
    """A JSON object of string → string, as the «📡 Заголовки» screen saves it."""
    if not isinstance(value, str) or len(value) > 4000:
        return None
    try:
        parsed = json.loads(value)
    except ValueError:
        return None
    ok = isinstance(parsed, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in parsed.items())
    return value if ok else None


_GH_FILE = re.compile(r"([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9._-]{1,100}):/*(.+)")
_GH_LINK = re.compile(r"/([^/]+)/([^/]+)/(?:blob|raw)/[^/]+/(.+)")


def github_file(value) -> str | None:
    """«owner/repo:path/to/file» — from that form or from a link to the file
    on GitHub («https://github.com/owner/repo/blob/main/path/to/file»), else
    None. The branch of a link is dropped: the file is read from the
    repository's default branch. The branch is the one segment after
    «blob/» — where a branch name with a «/» in it ends cannot be told from
    the link alone (…/blob/feature/x/a.toml is «a.toml» on «feature/x» as
    much as «x/a.toml» on «feature»), so such a link gives a wrong path:
    the prompt and the docs ask for the first form then, and the screen
    shows the address as it was understood. The path keeps its spaces and letters as
    they are; an empty, «.» or «..» segment, a backslash or a control
    character refuses the whole value."""
    if not isinstance(value, str) or len(value) > 500:
        return None
    value = value.strip()
    if value.lower().startswith(("https://github.com/", "http://github.com/")):
        link = _GH_LINK.fullmatch(unquote(urlsplit(value).path))
        value = f"{link[1]}/{link[2]}:{link[3]}" if link else ""
    m = _GH_FILE.fullmatch(value)
    if not m or m[2] in (".", ".."):
        return None
    path = m[3].rstrip("/")
    if len(path) > 200 or "\\" in path or any(ord(c) < 32 or ord(c) == 127 for c in path):
        return None
    if any(part in ("", ".", "..") or part != part.strip() for part in path.split("/")):
        return None
    return f"{m[1]}/{m[2]}:{path}"
