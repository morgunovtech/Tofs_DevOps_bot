"""Local-time helpers. The container runs in UTC; everything shown to the
user goes through the configured IANA timezone (stdlib zoneinfo)."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from config import config
from utils.text import day_words, parse_sqlite_utc

_override: str | None = None


def set_timezone(key: str | None):
    """Runtime override (from the chat); None falls back to TIMEZONE."""
    global _override
    _override = key or None


def timezone_key() -> str:
    return _override or config.timezone


def local_tz() -> ZoneInfo:
    return ZoneInfo(timezone_key())


def now_local() -> datetime:
    return datetime.now(local_tz())


def to_local(dt: datetime) -> datetime:
    return dt.astimezone(local_tz())


def zone_label(dt: datetime | None = None) -> str:
    """Short name of the owner's zone for people elsewhere: «MSK», «CET»;
    «UTC+05» where the zone has no letter abbreviation."""
    name = (dt or now_local()).strftime("%Z")
    return f"UTC{name}" if name[:1] in "+-" else name


def stamp(dt: datetime, day: bool = True) -> str:
    """«5 дек 08:00» in the owner's zone; «08:00» with day=False (the caller
    knows it is today)."""
    return f"{day_words(to_local(dt))} {to_local(dt):%H:%M}" if day else f"{to_local(dt):%H:%M}"


def fmt_local(sqlite_utc: str | None, fmt: str | None = None) -> str:
    dt = parse_sqlite_utc(sqlite_utc)
    if not dt:
        return (sqlite_utc or "")[:16]
    return to_local(dt).strftime(fmt) if fmt else stamp(dt)


def utcnow() -> datetime:
    return datetime.now(UTC)


def parse_until(raw: str) -> date:
    """The day of an ISO date or date-time, in the owner's zone. Raises ValueError."""
    if len(raw) == 10:
        return date.fromisoformat(raw)
    at = datetime.fromisoformat(raw)
    return to_local(at if at.tzinfo else at.replace(tzinfo=UTC)).date()
