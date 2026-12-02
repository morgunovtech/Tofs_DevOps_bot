"""Text helpers: Telegram HTML escaping, message limits, Russian plurals,
durations, sparklines. Pure functions, no project imports."""

import html
import re
from datetime import UTC, date, datetime

from botkit.i18n import language

TG_MESSAGE_LIMIT = 4096
SAFE_LIMIT = TG_MESSAGE_LIMIT - 100
# What clip() writes after a cut. This module has no project imports, so the
# chat language sets it from utils.i18n.set_language (the Russian source here).
CLIPPED = "… (обрезано)"
CLIP_SUFFIX = "\n" + CLIPPED


# Characters that change how the rest of a line reads while staying invisible:
# direction overrides and isolates (U+202A–U+202E, U+2066–U+2069 — «exe.png»
# reads «gnp.exe»), zero-width and joiner marks (U+200B–U+200F, U+2060–U+2064),
# the byte-order mark and C0 controls other than newline and tab.
_INVISIBLE = dict.fromkeys([*range(0x202A, 0x202F), *range(0x2066, 0x206A), *range(0x200B, 0x2010),
                            *range(0x2060, 0x2065), 0xFEFF, 0x7F,
                            *(c for c in range(0x20) if c not in (0x09, 0x0A))])


def clean(value) -> str:
    """Someone else's text as it will be shown: no direction overrides, no
    zero-width marks, no control characters. Every esc() goes through it, so a
    page title or a task name cannot redraw the line around it."""
    if value is None:
        return ""
    return str(value).translate(_INVISIBLE)


def esc(value) -> str:
    """HTML-escape a value for the text of a ParseMode.HTML message; inside
    a tag attribute (href="…") use esc_attr. Invisible direction and format
    characters are removed first (clean)."""
    if value is None:
        return ""
    return html.escape(clean(value), quote=False)


_URL_IN_TEXT = re.compile(r"(?i)\b(https?)://([^\s<>\"'()]+)")
_WWW_IN_TEXT = re.compile(r"(?i)(?<![\w.])www\.((?:[a-z0-9-]+\.)+[a-z]{2,})")


def esc_attr(value) -> str:
    """esc() plus the double quote, for a value inside href="…": a quote in
    a URL would end the attribute and Telegram would refuse the message."""
    return esc(value).replace('"', "&quot;")


def err_text(e: BaseException) -> str:
    """Never empty: TimeoutError() and friends stringify to ''."""
    return str(e) or type(e).__name__


def one_line(value) -> str:
    """A stranger's text (a visitor's message, a page address) as ONE
    escaped line: no line breaks, control, direction or zero-width
    characters (clean) — it cannot draw lines that look like the bot's own,
    in an alert or on a screen alike."""
    text = "".join(ch if ch.isprintable() else " " for ch in clean(value))
    return esc(" ".join(text.split()))


_TAG = re.compile(r"<(/?)([a-zA-Z][\w-]*)[^>]*>")


def clip(text: str, limit: int = SAFE_LIMIT) -> str:
    """Cut to the limit without breaking Telegram HTML: a tag or an entity
    cut in half is dropped and tags left open are closed — otherwise
    Telegram rejects the whole message («can't parse entities»)."""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if cut.rfind("<") > cut.rfind(">"):
        cut = cut[:cut.rfind("<")]
    amp = cut.rfind("&")
    if amp > cut.rfind(";") and len(cut) - amp < 10:
        cut = cut[:amp]
    open_tags: list[str] = []
    for m in _TAG.finditer(cut):
        name = m.group(2).lower()
        if not m.group(1):
            open_tags.append(name)
        elif name in open_tags:
            del open_tags[len(open_tags) - 1 - open_tags[::-1].index(name)]
    return cut.rstrip() + "".join(f"</{t}>" for t in reversed(open_tags)) + CLIP_SUFFIX


def chunks(text: str, limit: int = SAFE_LIMIT) -> list[str]:
    """Split a long message on newlines into Telegram-sized pieces without
    losing anything (unlike clip)."""
    if len(text) <= limit:
        return [text]
    out: list[str] = []
    buf = ""
    for line in text.split("\n"):
        while len(line) > limit:
            if buf:
                out.append(buf)
                buf = ""
            out.append(line[:limit])
            line = line[limit:]
        candidate = f"{buf}\n{line}" if buf else line
        if len(candidate) > limit:
            out.append(buf)
            buf = line
        else:
            buf = candidate
    if buf:
        out.append(buf)
    return out


def plural(n: int, one: str, few: str, many: str) -> str:
    """Russian numeral agreement: 1 символ, 2 символа, 5 символов."""
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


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


def fmt_duration(minutes: float, units: tuple[str, str, str] = ("мин", "ч", "дн")) -> str:
    """The one duration formatter: '12 мин' · '3 ч 5 мин' · '2 дн 3 ч'
    (units — minute, hour, day words, e.g. ("min", "h", "d") for visitors)."""
    mins, hours, days = units
    m = max(0, round(minutes))
    if m < 60:
        return f"{m} {mins}"
    if m < 24 * 60:
        h, rest = divmod(m, 60)
        return f"{h} {hours} {rest} {mins}" if rest else f"{h} {hours}"
    d, rest = divmod(m, 24 * 60)
    h = rest // 60
    return f"{d} {days} {h} {hours}" if h else f"{d} {days}"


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
