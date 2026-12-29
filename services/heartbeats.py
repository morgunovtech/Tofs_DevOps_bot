"""🤖 Bots and tasks that mark in with the bot, and the bot's own external
watchdog (healthchecks.io): one verdict for the main screen, the task
card, the morning digest and the alerts.

A task is late 25% past its interval — slack for a late cron. The
watchdog counts as working only when it says it took the mark:
healthchecks.io answers a check that does not exist with HTTP 200 and
«OK (not found)», so the status code alone proves nothing."""

import json
import logging
import sqlite3
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import NamedTuple
from urllib.parse import urlsplit

import aiohttp

from db.database import get_heartbeats, get_state, set_state
from services import health, humanize, integrations, power, settings
from utils.clock import parse_until
from utils.i18n import fmt_duration, t
from utils.text import esc, parse_iso_utc, parse_sqlite_utc

logger = logging.getLogger(__name__)

INTERVALS = [("раз в час", 60), ("раз в 6 часов", 360), ("раз в сутки", 1440), ("раз в неделю", 10080)]
LATE = 1.25
MACHINE_PATIENCE = 180          # minutes
MAX_PATIENCE = 14 * 1440
# The watchdog is pinged every 5 minutes: one lost ping is a blip, three
# in a row turn its line 🟠, and half an hour of them is an alert.
WATCHDOG_FAIL_MIN = 15
WATCHDOG_ALERT_MIN = 30
_WATCHDOG_KEY = "watchdog"
# The bot hears nothing while it is not running. Its last such gap —
# [the last «alive» mark, this start] — is kept here (note_downtime) and
# taken out of every job's silence. Only the latest one: an earlier gap was
# already allowed for when the jobs' silence was last judged.
_DOWN_KEY = "bot_down"


def every(interval: int) -> str:
    """«раз в сутки» for a preset interval, «каждые 3 ч» for any other."""
    return next((t(label) for label, mins in INTERVALS if mins == interval),
                t("каждые {duration}").format(duration=fmt_duration(interval)))


def is_late(interval: int, ago: float) -> bool:
    return ago > interval * LATE


def is_silent(interval: int, ago: float, status: dict | None) -> bool:
    """Nothing came for longer than this sender may be away: a machine loses
    its internet for an hour or two by itself, and a report may name its own
    `patience`. Only silence waits for it — a report without its mark, and
    the 🔴 in it, are judged by is_late."""
    status = status or {}
    return is_late(interval, ago) and ago > max(status.get("patience") or 0,
                                                MACHINE_PATIENCE if status.get("server") else 0)


async def note_downtime(down_from: datetime | None, down_until: datetime):
    """Remember the bot's last downtime, once at startup: from the last
    «alive» mark (reports.scheduler.run_alive) to this start."""
    if down_from is None or down_from >= down_until:
        return
    await set_state(_DOWN_KEY, json.dumps([down_from.isoformat(timespec="seconds"),
                                           down_until.isoformat(timespec="seconds")]))


async def last_downtime() -> tuple[datetime, datetime] | None:
    try:
        raw = json.loads(await get_state(_DOWN_KEY) or "null")
    except ValueError:
        return None
    if not isinstance(raw, list) or len(raw) != 2 or not all(isinstance(v, str) for v in raw):
        return None
    start, end = parse_iso_utc(raw[0]), parse_iso_utc(raw[1])
    return (start, end) if start and end and start < end else None


async def silence_since(name: str, last: datetime | None) -> datetime:
    """Where a job's silence is counted from: its last mark or when it was
    added — the later. A job is not to blame for the time it did not exist.
    A job the bot sees for the first time without either (one from
    HEARTBEAT_JOBS on the server) is taken as added now — or at its last
    mark, when it has one: it existed at least since then."""
    added = parse_iso_utc(await get_state(f"hb_added:{name}"))
    if added is None:
        added = last or datetime.now(UTC)
        # A read path (the watch, the main screen): a database that refuses
        # the mark must not take the screen or the «молчит» alert with it.
        try:
            await set_state(f"hb_added:{name}", added.isoformat(timespec="seconds"))
        except sqlite3.OperationalError as e:
            health.db_write_failed(e)
    return max(t for t in (last, added) if t)


async def silent_minutes(name: str, last: datetime | None, now: datetime | None = None) -> float:
    """How long nothing has been heard from the job, less the time the bot
    itself was down to hear it (the last such gap, note_downtime). The one
    rule for the card, the main screen, the digest and the watch — so a
    restart neither forgives a dead job nor makes a live one «молчит»."""
    now = now or datetime.now(UTC)
    since = await silence_since(name, last)
    silent = now - since
    down = await last_downtime()
    if down:
        overlap = min(now, down[1]) - max(since, down[0])
        if overlap > timedelta(0):
            silent -= overlap
    return max(silent, timedelta(0)).total_seconds() / 60


class Job(NamedTuple):
    name: str
    icon: str            # ✅ in touch · 🔴/🟠 in touch by its report alone (reporting) · 🟠 silent · ⏳ not in touch yet · ⚠️ still not, after the alert
    state: str           # short words, as on the main screen
    interval: int        # minutes
    ago: float | None    # minutes since it was last in touch — a mark or a report; None — never
    reporting: bool = False   # no mark on time, but its report comes: the report says why
    heard: datetime | None = None    # when it was last in touch
    machine: bool = False    # silent, and its last report was a whole machine's
    dark: str | None = None  # silent, and before that it said the power was gone (services.power)
    stuck: int | None = None    # …so long ago that its UPS may have stayed off: which shutdown (power.stuck)

    @property
    def needs_you(self) -> bool:
        return self.icon != "✅"


def red_item(status: dict | None) -> dict | None:
    """The first 🔴 line of a report: the one that says why a sender keeps
    back its mark (zima-server's health.sh marks only without a 🔴)."""
    return next((i for i in (status or {}).get("items", []) if i.get("level") == "critical"), None)


async def red_said(job: str) -> str | None:
    """The 🔴 line of its report the bot has rung about (reports.scheduler._watch_report)."""
    try:
        said = json.loads(await get_state(f"hb_report:{job}") or "null")
    except ValueError:
        return None
    return (said.get("line") or None) if isinstance(said, dict) else None


def _in_touch(ago: float) -> str:
    return (t("на связи, только что") if ago < 1
            else t("на связи, последний раз {duration} назад").format(duration=fmt_duration(ago)))


async def job_state(name: str, interval: int, marked: str | None, now: datetime | None = None) -> Job:
    """One task's verdict, from its stored mark and report — no network.
    In touch is a mark or a report: a sender that keeps back its mark while
    its report has a 🔴 is not silent — that line is the verdict. With no
    🔴, a report that comes while the mark does not says the work stopped
    finishing. «Молчит» only when neither came for longer than the sender
    may be away (is_silent). Never in
    touch is ⏳ until the watch has said so, then ⚠️ like its alert."""
    now = now or datetime.now(UTC)
    last = parse_sqlite_utc(marked)
    status = await job_status(name)
    reported = parse_iso_utc(status.get("at")) if status else None
    heard = max((d for d in (last, reported) if d), default=None)
    ago = (now - heard).total_seconds() / 60 if heard else None
    # Late by the silence the bot could hear; the words still say how long since it was in touch.
    if last and not is_late(interval, await silent_minutes(name, last, now)):
        return Job(name, "✅", _in_touch(ago), interval, ago, heard=heard)
    if heard and not is_silent(interval, await silent_minutes(name, heard, now), status):
        # The last report came without its mark: it says why. One that came with it says nothing of the kind.
        alone = reported and (not last or reported - last > timedelta(minutes=1))
        red = red_item(status) if alone else None
        if red:
            words = f"{red['name']}: {red['text']}" if red["text"] else red["name"]
            return Job(name, "🔴", words, interval, ago, True, heard)
        if alone and (last or is_late(interval, await silent_minutes(name, None, now))):
            words = (t("на связи, но работа не завершалась {duration}").format(
                         duration=fmt_duration((now - last).total_seconds() / 60)) if last
                     else t("на связи, но работа ещё не завершалась"))
            return Job(name, "🟠", words, interval, ago, True, heard)
        return Job(name, "✅", _in_touch(ago), interval, ago, heard=heard)   # new, or away for a while
    if heard:
        dark, stuck = await _dark(name, heard, now)
        words = t("молчит {duration}").format(duration=fmt_duration(ago))
        return Job(name, "🟠", f"{words}: {dark}" if dark else words, interval, ago, heard=heard,
                   machine=bool(dark or (status and status.get("server"))), dark=dark, stuck=stuck)
    dark, stuck = await _dark(name, None, now)
    if dark:                                # no report yet, but it did say why
        return Job(name, "🟠", t("ещё не присылала отчёт: {dark}").format(dark=dark), interval, None, machine=True, dark=dark, stuck=stuck)
    if await get_state(f"hb_alerted:{name}"):
        return Job(name, humanize.UNCHECKED, t("так и не выходит на связь — подключали?"), interval, None)
    return Job(name, "⏳", t("пока не выходит на связь"), interval, None)


async def _dark(name: str, heard: datetime | None, now: datetime | None = None) -> tuple[str | None, int | None]:
    """The power cut a silent machine told of. Heard from after it had shut
    down, it did come up: what it said then is no longer why it is silent."""
    cut = await power.of(name)
    if not cut.dark or (heard and cut.last["event"] == "off" and heard.timestamp() > cut.last["at"] + 300):
        return None, None
    stuck = power.stuck(cut, now)
    return power.dark_words(cut, stuck is not None), stuck


async def job_states() -> list[Job]:
    """Every task under watch (job_state)."""
    jobs = settings.heartbeat_jobs()
    if not jobs:
        return []
    beats = await get_heartbeats()
    now = datetime.now(UTC)
    return [await job_state(name, interval, beats.get(name), now) for name, interval in jobs.items()]


def digest_line(job: Job) -> tuple[str, bool]:
    """(line, fine) for the morning report, worded like a site's line: the
    expected rhythm next to the last mark says why «1 дн назад» is fine."""
    name, rhythm = esc(job.name), every(job.interval)
    if job.icon == "✅":
        return t("✅ {name} — {state} (выходит на связь {rhythm})").format(name=name, state=job.state, rhythm=rhythm), True
    if job.icon == "🔴":
        return t("🔴 {name} — на связи, но в отчёте 🔴: {state}").format(name=name, state=esc(job.state)), False
    if job.reporting:
        return t("🟠 {name} — {state}, а должна завершаться {rhythm}: посмотри её лог").format(
            name=name, state=job.state, rhythm=rhythm), False
    if job.dark:
        return t("🟠 {name} — {state}").format(name=name, state=job.state), False
    if job.machine:
        return t("🟠 {name} — молчит {duration}, а выходит на связь {rhythm}: у неё нет интернета, света или она "
                 "зависла — отсюда не различить").format(
            name=name, duration=fmt_duration(job.ago or 0), rhythm=rhythm), False
    if job.icon == "🟠":
        return t("🟠 {name} — молчит {duration}, а выходит на связь {rhythm}: проверь, запускается ли").format(
            name=name, duration=fmt_duration(job.ago or 0), rhythm=rhythm), False
    if job.icon == "⏳":
        return t("⏳ {name} — пока не выходит на связь (жду {rhythm})").format(name=name, rhythm=rhythm), True
    return t("{icon} {name} — так и не выходит на связь: подключи или удали, кнопки ниже").format(
        icon=job.icon, name=name), False


# ── Status that a bot sends with its mark ────────────────────────────────────
#
# A bot that does more than «I ran» — SocialTracker watching channels and
# followers — POSTs its verdict with the mark: one line per thing it
# watches, so «всё в порядке» is one screen for sites, bots and what they
# see. The bot keeps its own alerts and deep screens; here it is shown only.
#
#   POST /api/heartbeat/<job's token>/<job>  Content-Type: application/json
#   {"title": "📣 Соцсети",                       ≤ 40 chars
#    "items": [{"name": "Telegram-канал",         ≤ 16 items, name ≤ 40
#               "level": "ok",                    ok | warning | critical | unknown
#               "text": "12 340, +18 за сутки",   ≤ 120
#               "until": "2027-01-17",            optional: the day it ends (ISO date or date-time) and
#               "todo": "claude auth login"}],    what renews it, ≤ 120 — services.deadlines reminds
#               "topic": "backup"                 optional, in an item: the line is a copy — «💾 Копии»
#    "open_url": "https://t.me/some_bot",         optional, https
#    "kind": "server",                            optional: the block is a server
#    "host": "203.0.113.7",                       optional: one line with the tcp/ping checks of this host
#    "patience": 4320,                            optional: minutes this sender may be silent (a laptop that is shut)
#    "heartbeat": true}                           false: status only, not a mark
#   "power": […], beside "items" or alone: the mains there, as the machine saw it — services.power

STATUS_ICONS = {"ok": "✅", "warning": "🟠", "critical": "🔴", "unknown": humanize.UNCHECKED}
MAX_STATUS_ITEMS = 16
BACKUP = "backup"               # the topic of a line about a copy, when its name does not say it


class StatusError(ValueError):
    """The payload is not a status; the message says what is wrong."""


def parse_status(data) -> dict:
    """Validated and trimmed status, or StatusError."""
    if not isinstance(data, dict):
        raise StatusError("body must be a JSON object")
    items = data.get("items")
    if not isinstance(items, list) or not items:
        raise StatusError("items: a non-empty list is required")
    if len(items) > MAX_STATUS_ITEMS:
        raise StatusError(f"items: at most {MAX_STATUS_ITEMS}")
    out_items = []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            raise StatusError(f"items[{i}]: an object is required")
        name, level, text = item.get("name"), item.get("level", "ok"), item.get("text", "")
        if not isinstance(name, str) or not name.strip():
            raise StatusError(f"items[{i}].name is required")
        if not isinstance(level, str) or level not in STATUS_ICONS:
            raise StatusError(f"items[{i}].level: one of {', '.join(STATUS_ICONS)}")
        if not isinstance(text, str):
            raise StatusError(f"items[{i}].text: a string is required")
        out_items.append({"name": name.strip()[:40], "level": level, "text": text.strip()[:120],
                          **({"topic": BACKUP} if item.get("topic") == BACKUP else {}),
                          **_deadline(item, i)})
    title = data.get("title")
    open_url = data.get("open_url")
    if open_url is not None and not _https_link(open_url):
        raise StatusError("open_url: an https link up to 200 characters")
    host, patience = data.get("host"), data.get("patience")
    if patience is not None and (type(patience) is not int or not 0 < patience <= MAX_PATIENCE):
        raise StatusError(f"patience: minutes, 1 to {MAX_PATIENCE}")
    return {**({"patience": patience} if patience else {}),
            "title": title.strip()[:40] if isinstance(title, str) and title.strip() else None,
            "items": out_items, "open_url": open_url,
            "server": data.get("kind") == "server" or bool(host),
            "host": host.strip().lower()[:100] if isinstance(host, str) and host.strip() else None}


def _deadline(item: dict, i: int) -> dict:
    """«until» and «todo» of a line, when it has them."""
    until, todo = item.get("until"), item.get("todo")
    if until is None:
        return {}
    try:
        day = parse_until(until)
    except (TypeError, ValueError, OverflowError):
        raise StatusError(f"items[{i}].until: an ISO date") from None
    if todo is not None and not isinstance(todo, str):
        raise StatusError(f"items[{i}].todo: a string is required")
    return {"until": day.isoformat(), **({"todo": todo.strip()[:120]} if todo and todo.strip() else {})}


def _https_link(value) -> bool:
    """An absolute https URL with a host, no spaces or control characters —
    what Telegram takes for a URL button."""
    if not isinstance(value, str) or len(value) > 200 or any(c.isspace() or ord(c) < 32 for c in value):
        return False
    try:
        p = urlsplit(value)
    except ValueError:
        return False
    return p.scheme == "https" and bool(p.hostname)


def link_host(url: str) -> str:
    """The host to name on a button: the owner sees where it leads before tapping."""
    return urlsplit(url).hostname or url


async def save_status(job: str, status: dict):
    await set_state(f"hb_status:{job}", json.dumps({**status, "at": datetime.now(UTC).isoformat()},
                                                   ensure_ascii=False))


async def job_status(job: str) -> dict | None:
    try:
        status = json.loads(await get_state(f"hb_status:{job}") or "null")
    except ValueError:
        return None
    return status if isinstance(status, dict) and status.get("items") else None


def silence_explained(job: Job) -> humanize.Explanation:
    """Why a job is silent: a whole machine goes quiet with the power or
    the internet around it, a task with its cron."""
    return humanize.explanation("machine_silent" if job.machine else "heartbeat")


async def forget_status(job: str):
    await set_state(f"hb_status:{job}", None)


def status_title(job: Job, status: dict) -> str:
    return status.get("title") or t("⏰ Что видит {name}").format(name=job.name)


def line_names(items: list[dict]) -> list[str]:
    """What each line is known by: its name — numbered from the second of the
    same name on, or an answer to one would be an answer to both. The number
    is past the longest name a report may have: no line can be called that."""
    seen, out = Counter(), []
    for i in items:
        name = i["name"].rstrip()       # cut at 40, it may end with a space
        seen[name] += 1
        out.append(name if seen[name] == 1 else f"{name:<40}#{seen[name]}")
    return out


def _age(status: dict) -> float | None:
    """Minutes since the lines came."""
    at = parse_iso_utc(status.get("at"))
    return (datetime.now(UTC) - at).total_seconds() / 60 if at else None


def outdated(job: Job, status: dict) -> bool:
    """The mark comes, its lines do not: they say nothing about now."""
    age = _age(status)
    return not job.reporting and (age is None or is_silent(job.interval, age, status))


def status_items(job: Job, status: dict) -> list[tuple[str, str, str]]:
    """(icon, name, text) for each line — only while the job is in touch
    and the lines themselves are fresh: a status from a bot that went
    silent, or one it last sent an interval ago, says nothing about now.
    A report that came without its mark is fresh by its verdict."""
    if job.icon != "✅" and not job.reporting:
        return [(humanize.UNCHECKED, job.name, t("молчит — не знаю, что сейчас"))]
    if outdated(job, status):
        age = _age(status)
        when = t(" {duration} назад").format(duration=fmt_duration(age)) if age is not None else ""
        return [(humanize.UNCHECKED, job.name, t("что видит, присылал последний раз{when} — строки устарели").format(when=when))]
    return [(STATUS_ICONS[i["level"]], i["name"], i["text"]) for i in status["items"]]


# ── The bot's own watchdog ───────────────────────────────────────────────────

class Watchdog(NamedTuple):
    icon: str     # ✅ in touch · 🟠 not for a while · ⏳ not yet
    name: str     # «healthchecks.io» or the host of another service
    state: str


def watchdog_name(url: str) -> str:
    host = (urlsplit(url).hostname or "").lower()
    return "healthchecks.io" if host.endswith(("hc-ping.com", "healthchecks.io")) else host


async def ping_watchdog(url: str) -> str | None:
    """Mark in with the watchdog: None when it took the mark, else why not,
    in a few words."""
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
            async with s.get(url) as resp:
                status, body = resp.status, (await resp.content.read(512)).decode(errors="replace")
    except TimeoutError:
        return t("не ответил за 10 с")
    except aiohttp.ClientConnectorError:
        return t("не удаётся подключиться (сеть или DNS на моей стороне)")
    except Exception as e:
        # Never the exception text: it may carry the whole address, and the address is a secret.
        logger.warning("Watchdog ping to %s failed: %s", watchdog_name(url), type(e).__name__)
        return t("не отвечает")
    if status >= 400:
        return t("отвечает ошибкой {status}").format(status=status)
    if "not found" in body.lower():
        return t("check не найден")
    return None


async def _watchdog_record() -> dict:
    try:
        return json.loads(await get_state(_WATCHDOG_KEY) or "{}")
    except ValueError:
        return {}


async def record_watchdog(error: str | None) -> dict:
    """Store the outcome of a ping; the first failure in a row keeps its
    time, so the silence is measured from it."""
    rec = await _watchdog_record()
    now = datetime.now(UTC).isoformat()
    if error is None:
        rec.update(ok_at=now, fail_since=None, error=None)
    else:
        rec["fail_since"] = rec.get("fail_since") or now
        rec["error"] = error
    await set_state(_WATCHDOG_KEY, json.dumps(rec))
    return rec


async def forget_watchdog():
    await set_state(_WATCHDOG_KEY, None)
    await set_state("watchdog_alerted", None)


def failing_minutes(rec: dict) -> float:
    since = parse_iso_utc(rec.get("fail_since"))
    return (datetime.now(UTC) - since).total_seconds() / 60 if since else 0.0


async def watchdog() -> Watchdog | None:
    """None when no watchdog is connected."""
    url = integrations.self_heartbeat_url()
    if not url:
        return None
    rec, name = await _watchdog_record(), watchdog_name(url)
    failing = failing_minutes(rec)
    if failing >= WATCHDOG_FAIL_MIN:
        return Watchdog("🟠", name, t("не на связи {duration} ({why})").format(duration=fmt_duration(failing),
                                                                                why=rec.get("error")))
    if rec.get("ok_at"):
        return Watchdog("✅", name, t("на связи"))
    return Watchdog("⏳", name, t("пока не на связи"))


def watchdog_digest_line(w: Watchdog | None) -> tuple[str, bool]:
    """(line, fine): what happens if the bot itself goes down."""
    if w is None:
        return t("🛡 Внешнего сторожа нет — если я упаду, никто не напишет."), True
    head = t("{icon} Сторож {name} — {state}").format(icon=w.icon, name=esc(w.name), state=esc(w.state))
    if w.icon == "✅":
        return t("{head}: если я упаду, он сообщит").format(head=head), True
    if w.icon == "🟠":
        return t("{head}: если я упаду, никто не узнает").format(head=head), False
    return head, True
