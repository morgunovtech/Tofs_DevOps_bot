"""Structured snapshot of the last check results per site.

The main screen and the site card read this — never the network, never a
parsed string. Every monitor writes its section after a check, manage or
not, because an observation is an observation.

    {"avail": {"status", "ms", "error", "at"},
     "ssl": {"days_left", "issuer", "not_after", "error", "renewed_at", "at"},
     "domain": {"days_left", "expiration", "registrar", "unsupported", "error", "at"},
     "links": {"status", "broken", "pending", "total", "at",
               "items": [{"url", "code", "error"}],      # the broken ones, five at most
               "waiting": [{"url", "code", "error"}],    # broken before, no answer this time; five at most
               "waiting_total"},                         # how many there are
     "seo": {"status", "critical", "improve",
             "problems": [{"code", "severity", "message", "own"}],   # own: the finding without the page's text, absent when there is none
             "pages", "no_js_chars", "at",
             "closed",                 # the day the owner closed the site from search on purpose, or None
             "hidden": [{"code", "severity", "message"}]},   # findings that choice makes moot (services.search_closed)
     "google": {"verdict", "coverage", "last_crawl", "user_canonical", "google_canonical",
                "rich_issues": [{"type", "message", "severity"}], "at"},     # Search Console: is the homepage indexed, remarks on its structured data
     "yandex": {"searchable_pages", "sqi", "alert_problems", "at"},
     "region": {"ms", "name", "at"},          # response time from the audience's region
     "reach": {"seen": {"ru": [opened, answered]}, "at"},   # does it open in the audience's countries
     "hosting": "cloudflare"}
"""

import asyncio
import json
from datetime import UTC, datetime

from db.database import get_state, record_check, set_state


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def now_iso() -> str:
    """The same format as the «at» of every section — for a field that keeps
    its own moment (when the card's picture was taken)."""
    return _now()


async def get(site_id: int) -> dict:
    raw = await get_state(f"status:{site_id}")
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


# Monitors finish concurrently: without one lock around read-modify-write,
# the SEO audit and the per-minute check overwrite each other's section.
_lock = asyncio.Lock()


async def update(site_id: int, section: str, **fields):
    """Replace one section (plus its timestamp) and keep the rest."""
    async with _lock:
        data = await get(site_id)
        data[section] = {**fields, "at": _now()}
        await set_state(f"status:{site_id}", json.dumps(data, ensure_ascii=False))


async def known_marks(site_id: int, section: str) -> dict:
    """{"marks": […]} of the last look that saw something, {} — none yet:
    a look that failed passes them on."""
    found = (await get(site_id)).get(section)
    return {"marks": found["marks"]} if isinstance(found, dict) and "marks" in found else {}


async def update_with_check(site_id: int, section: str, fields: dict, check: dict,
                            hosting: str | None = None):
    """update() plus the check's history row (and a changed hosting) in
    one transaction — one fsync per check. `check` holds record_check()'s
    arguments: check_type, status, response_time_ms, status_code, details,
    scheduled. Lock order as everywhere: this _lock, then the DB write lock."""
    async with _lock:
        data = await get(site_id)
        data[section] = {**fields, "at": _now()}
        state: dict[str, str | None] = {}
        if hosting is not None:
            data["hosting"] = hosting
            state[f"hosting:{site_id}"] = hosting
        state[f"status:{site_id}"] = json.dumps(data, ensure_ascii=False)
        await record_check(site_id, **check, state=state)


async def patch(site_id: int, section: str, **fields):
    """Merge fields into an existing section and keep its «at»: a choice of
    the owner applied to what the last check saw is not a new check."""
    async with _lock:
        data = await get(site_id)
        if not isinstance(data.get(section), dict):
            return
        data[section] = {**data[section], **fields}
        await set_state(f"status:{site_id}", json.dumps(data, ensure_ascii=False))


async def set_field(site_id: int, key: str, value):
    async with _lock:
        data = await get(site_id)
        if value is None:
            data.pop(key, None)
        else:
            data[key] = value
        await set_state(f"status:{site_id}", json.dumps(data, ensure_ascii=False))


def age_minutes(section: dict | None) -> float | None:
    """Minutes since the section was written, None when unknown."""
    if not section or not section.get("at"):
        return None
    try:
        at = datetime.fromisoformat(section["at"])
    except ValueError:
        return None
    return (datetime.now(UTC) - at).total_seconds() / 60
