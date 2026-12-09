"""Text helpers: dates in words, timestamps, sparklines. Escaping, message
limits and clipping come from botkit.text, plurals and durations from
botkit.i18n — re-exported here for the modules that import them from utils.text.
Pure functions, no project imports."""

from datetime import UTC, date, datetime

from botkit.i18n import fmt_duration, language
from botkit.i18n import plural_ru as plural
from botkit.text import (
    CLIPPED,
    SAFE_LIMIT,
    TG_MESSAGE_LIMIT,
    chunks,
    clean,
    clip,
    defang,
    err_text,
    esc,
    esc_attr,
    one_line,
)

_MONTHS = (("янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"),
           ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"))


def day_words(day: date, year: bool = False) -> str:
    """«5 дек» / "Dec 5", with the year «5 дек 2026» / "Dec 5, 2026": a date
    in words — "05.12" is the 12th of May to half of the readers."""
    en = language() == "en"
    out = f"{_MONTHS[1][day.month - 1]} {day.day}" if en else f"{day.day} {_MONTHS[0][day.month - 1]}"
    return out + (f"{',' if en else ''} {day.year}" if year else "")


def fmt_date(iso: str | None) -> str:
    """'2026-10-15…' → «15 окт 2026»."""
    try:
        return day_words(date.fromisoformat((iso or "")[:10]), year=True)
    except ValueError:
        return iso or "N/A"


def parse_sqlite_utc(value: str | None) -> datetime | None:
    """sqlite datetime('now') string ('YYYY-MM-DD HH:MM:SS', UTC) → aware dt."""
    try:
        return datetime.strptime(value or "", "%Y-%m-%d %H:%M:%S").replace(
            tzinfo=UTC)
    except ValueError:
        return None


def incident_start(incident: dict | None) -> datetime | None:
    """When a problem began: the first failed check of its series when that
    is known (incidents.started_at), else the moment the incident opened."""
    inc = incident or {}
    return parse_sqlite_utc(inc.get("started_at") or inc.get("created_at"))


def parse_iso_utc(value: str | None) -> datetime | None:
    """ISO string (naive = UTC) → aware datetime, None when unparseable."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


SPARK_CHARS = "▁▂▃▄▅▆▇█"


def sparkline(values: list, min_rel_range: float = 0.0) -> str:
    """▂▃▂▁▅▂ for response-time trends; '' when there is too little data.
    min_rel_range: a spread smaller than this share of the peak is drawn
    flat — millisecond noise must not look like a jump."""
    vals = [v for v in values if v is not None]
    if len(vals) < 3:
        return ""
    lo, hi = min(vals), max(vals)
    if hi <= lo or hi - lo < min_rel_range * hi:
        return SPARK_CHARS[1] * len(vals)
    return "".join(
        SPARK_CHARS[min(7, int((v - lo) / (hi - lo) * 7 + 0.5))] for v in vals)


__all__ = ["CLIPPED", "SAFE_LIMIT", "TG_MESSAGE_LIMIT", "chunks", "clean", "clip", "day_words", "defang", "err_text",
           "esc", "esc_attr", "fmt_date", "fmt_duration", "incident_start", "one_line", "parse_iso_utc",
           "parse_sqlite_utc", "plural", "sparkline"]
