"""The payments list kept as a file in the owner's GitHub repository — the
source of «💳 Оплаты» for an owner who keeps his subscriptions in
one text file instead of typing them into the chat.

One setting says where the file is: «owner/repo:path/to/file.toml» or a
link to the file (integrations «billing_register», BILLING_REGISTER in
.env; the chat wins). The file is read from the repository's default
branch through the GitHub contents API with the token the bot already has
(a public repository needs none), hourly before the reminders, when the
address is set and by «🔄 Прочитать снова».

    [[subscription]]
    name = "Example VPS"          # required, unique, up to 40 characters
    amount = "€5.00"              # text with the currency, up to 24; optional
    period = "month"              # month | quarter | half-year | year; default month
    next_charge = 2027-01-06      # a TOML date; optional
    panel = "https://…"           # https only; optional
    remind = true                 # default true
    note = "…"                    # optional, shown on the card

The same file may name dates that are not payments — a token or a key no
service will tell the bot about (services.deadlines reminds of them):

    [[deadline]]
    name = "Example token"        # required, unique, up to 40 characters
    until = 2027-12-20            # a TOML date; required
    todo = "issue a new one"      # what renews it, up to 200; optional
    url = "https://…"             # https only; optional

An entry with remind = true is an ordinary service of services.billing
(«billing:<n>», source «file»): the ladder, «✅ Оплачено», the tied checks
and the renewal work as for a typed one. Entries are matched by name:
  • in the file, not in the bot — created;
  • in the file and typed by hand under the same name — adopted: its id,
    tied checks, ladder step and date stay;
  • name, sum, period, panel and note — the file wins on every read;
  • the date — the file's only when next_charge changed since the last
    read (file_due remembers it): the bot's own date moves with «✅
    Оплачено» and the renewal, and an untouched file must not pull it back;
  • came from the file and is not in it any more (or turned remind =
    false) — removed; typed entries the file does not name stay.
A date in the past is an anchor: it is rolled forward by the period.

An entry with remind = false is charged by itself: it is said once, three
days before (a tap switches that off), and never rings. It is not a service, it lives in the cached copy of the file (bot_state
«billing_file») and is drawn as the second group of the screen.

An entry that breaks a rule is skipped and named on the screen; it changes
nothing — a service under that name stays as it was. A read that failed
keeps the last copy and every service; the screen says since when and
why, nobody is notified. With the file switched off, what came from it
stays as ordinary entries edited in the chat.

Nothing of the file reaches a log — neither its text nor a parser's
message (tomllib keeps the whole document in its error): counts and the
kind of a failure only. The cached copy stays out of the Sunday file
(db.database._PRIVATE_STATE): it is read again from GitHub."""

import asyncio
import json
import logging
import re
import tomllib
from collections.abc import Container
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import NamedTuple
from urllib.parse import quote

import aiohttp
from aiogram.types import InlineKeyboardMarkup

from db.database import get_state, set_state
from services import billing, integrations, notifier, settings, todo
from utils import validate
from utils.clock import now_local, stamp, utcnow
from utils.i18n import t
from utils.text import day_words, esc, parse_iso_utc

logger = logging.getLogger(__name__)

API = "https://api.github.com/repos/{repo}/contents/{path}"
REPO_API = "https://api.github.com/repos/{repo}"
STATE = "billing_file"
MAX_BYTES = 256 * 1024
SILENT_STEP = 3              # days before a charge that goes by itself: said once
TOLD = "billing_told"        # {key of the name: the charge already said}
MAX_SILENT = 30              # entries without reminders the screen has room for
MAX_NOTE = 200
MAX_DEADLINES = 30
SKIPPED_KEPT = 20            # skipped entries remembered by name; the count is kept whole
SKIPPED_SHOWN = 5
PERIODS = {"month": 1, "quarter": 3, "half-year": 6, "year": 12}
_TIMEOUT = aiohttp.ClientTimeout(total=30)
_TOML_LINE = re.compile(r"\(at line (\d+), column \d+\)")
_lock = asyncio.Lock()       # the hourly read and a tap on «🔄» must not both create an entry


class Unreadable(Exception):
    """The file could not be read; kind is one of FAILS, line — where TOML broke."""

    def __init__(self, kind: str, line: int | None = None):
        super().__init__(kind)
        self.kind, self.line = kind, line


@dataclass
class Entry:
    name: str
    amount: str = ""
    months: int = 1
    next: date | None = None
    panel: str | None = None
    remind: bool = True
    note: str | None = None


@dataclass
class Parsed:
    entries: list[Entry] = field(default_factory=list)
    deadlines: list[dict] = field(default_factory=list)       # {name, until, todo, url} — services.deadlines
    skipped: list[list[str]] = field(default_factory=list)    # [name, reason]
    named: set[str] = field(default_factory=set)              # keys of the skipped entries that have a name


# ── Where the file is ────────────────────────────────────────────────────────

def configured() -> bool:
    """A file is set — in the chat or in .env, readable or not."""
    return bool(integrations.billing_register())


def address() -> str | None:
    """«owner/repo:path», None when no file is set or .env carries something else."""
    return validate.github_file(integrations.billing_register())


def file_url(addr: str) -> str:
    """The file on GitHub, on the default branch."""
    repo, _, path = addr.partition(":")
    return f"https://github.com/{repo}/blob/HEAD/{quote(path)}"


_key = billing.key


def _now() -> str:
    return utcnow().isoformat(timespec="minutes")


# ── Reading ──────────────────────────────────────────────────────────────────

def _headers(accept: str) -> dict[str, str]:
    headers = {"Accept": accept, "User-Agent": "TofsDevOps"}
    if token := integrations.github_token():
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _refusal(status: int, limited: bool) -> str | None:
    """The kind of failure an answer of GitHub means; None for one that says nothing yet."""
    if status == 401:
        return "token"
    if status in (403, 429):
        return "limit" if limited or status == 429 else "forbidden"
    return None if status in (200, 404) else "net"


async def fetch(addr: str) -> str:
    """The text of the file. Raises Unreadable with the reason in the owner's
    terms: 404 is asked once more about the repository itself — «no such
    file» and «the token does not see the repository» need different fixes."""
    repo, _, path = addr.partition(":")
    seen = None
    try:
        async with aiohttp.ClientSession(timeout=_TIMEOUT) as session:
            async with session.get(API.format(repo=repo, path=quote(path)),
                                   headers=_headers("application/vnd.github.raw")) as resp:
                status, limited = resp.status, resp.headers.get("X-RateLimit-Remaining") == "0"
                body = bytearray()
                if status == 200:
                    async for chunk in resp.content.iter_chunked(65536):
                        body += chunk
                        if len(body) > MAX_BYTES:
                            raise Unreadable("big")
            if status == 404:
                async with session.get(REPO_API.format(repo=repo),
                                       headers=_headers("application/vnd.github+json")) as probe:
                    seen, limited = probe.status, probe.headers.get("X-RateLimit-Remaining") == "0"
    except (aiohttp.ClientError, TimeoutError) as e:
        # The class only: the text of a network error carries the address.
        logger.warning("GitHub contents: %s", type(e).__name__)
        raise Unreadable("net") from None
    if status == 404 and seen == 404:
        raise Unreadable("norepo" if integrations.github_token() else "notoken")
    if status == 404 and seen == 200:
        raise Unreadable("nofile")
    if kind := _refusal(status if seen is None else seen, limited):
        logger.warning("GitHub contents: HTTP %s", status if seen is None else seen)
        raise Unreadable(kind)
    try:
        return bytes(body).decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Unreadable("toml") from None


def _is_folder(text: str) -> bool:
    """GitHub answers a path of a folder with its listing, a JSON array."""
    if not text.lstrip().startswith("[{"):
        return False
    try:
        return isinstance(json.loads(text), list)
    except ValueError:
        return False


def roll(start: date, months: int, now: date) -> date:
    """The first charge on `now` or later: `start` moved by whole periods,
    on its day of the month (31 → 28 Feb → 31 Mar)."""
    if start >= now:
        return start
    behind = ((now.year - start.year) * 12 + now.month - start.month) // months * months
    found = billing.shift(start, start.day, behind)
    return found if found >= now else billing.shift(start, start.day, behind + months)


def _date(value) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value.strip()) if isinstance(value, str) else None
    except ValueError:
        return None


def _entry(item: dict, now: date) -> Entry | str:
    """The entry, or the reason it is skipped (a key of SKIPS). The name is checked by the caller."""
    amount = item.get("amount", "")
    if not isinstance(amount, str) or len(" ".join(amount.split())) > billing.MAX_AMOUNT:
        return "amount"
    period = item.get("period", "month")
    if not isinstance(period, str) or period.strip().lower() not in PERIODS:
        return "period"
    months, due = PERIODS[period.strip().lower()], None
    if "next_charge" in item:
        due = _date(item["next_charge"])
        if due is None:
            return "date"
        if due > now + timedelta(days=billing.AHEAD_DAYS):
            return "far"
    panel = item.get("panel")
    if panel is not None and (not isinstance(panel, str) or billing.valid_panel(panel) is None):
        return "panel"
    remind = item.get("remind", True)
    if not isinstance(remind, bool):
        return "remind"
    note = item.get("note")
    if note is not None and not isinstance(note, str):
        return "note"
    if remind and due is None:
        return "nodate"
    return Entry(name="", amount=" ".join(amount.split()), months=months, next=due,
                 panel=billing.valid_panel(panel) if panel else None, remind=remind,
                 note=" ".join(note.split())[:MAX_NOTE] or None if note else None)


def _deadlines(items, found: Parsed):
    """[[deadline]] of the file: into found.deadlines, what breaks a rule — into found.skipped."""
    if items is None:
        return
    if not isinstance(items, list):         # [deadline]: one table, a slip of a bracket — named, not lost
        found.skipped.append(["deadline", "brackets"])
        return
    seen = set()
    for number, item in enumerate(items, 1):
        item = item if isinstance(item, dict) else {}
        name = " ".join(item["name"].split()) if isinstance(item.get("name"), str) else ""
        until, todo, url = _date(item.get("until")), item.get("todo", ""), item.get("url")
        reason = ("noname" if not name else "longname" if len(name) > billing.MAX_NAME else
                  "dup" if _key(name) in seen else "nountil" if until is None else
                  "todo" if not isinstance(todo, str) else
                  "url" if url is not None and (not isinstance(url, str) or billing.valid_panel(url) is None) else
                  "manydeadlines" if len(found.deadlines) >= MAX_DEADLINES else None)
        if reason:
            found.skipped.append([name[:billing.MAX_NAME] or f"deadline #{number}", reason])
            continue
        seen.add(_key(name))
        found.deadlines.append({"name": name, "until": until.isoformat(), "todo": " ".join(todo.split())[:MAX_NOTE],
                                "url": billing.valid_panel(url) if url else None})


def parse(text: str, now: date | None = None) -> Parsed:
    """The entries of the file and what was skipped. Raises Unreadable when
    the text is not TOML or has no [[subscription]] at all — a wrong file
    must not read as «the list is empty now»."""
    now = now or billing.today()
    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError) as e:
        line = _TOML_LINE.search(str(e))
        # from None: the error object keeps the whole document.
        raise Unreadable("folder" if _is_folder(text) else "toml", int(line[1]) if line else None) from None
    items = data.get("subscription")
    if not isinstance(items, list) or not items or not all(isinstance(x, dict) for x in items):
        raise Unreadable("format")
    found, seen, silent = Parsed(), set(), 0
    for number, item in enumerate(items, 1):
        name = " ".join(item["name"].split()) if isinstance(item.get("name"), str) else ""
        if not name:
            found.skipped.append([f"#{number}", "noname"])
            continue
        if len(name) > billing.MAX_NAME:
            found.skipped.append([name[:billing.MAX_NAME] + "…", "longname"])
            continue
        if _key(name) in seen:
            found.skipped.append([name, "dup"])
            continue
        seen.add(_key(name))
        entry = _entry(item, now)
        if isinstance(entry, Entry) and not entry.remind:
            silent += 1
            entry = entry if silent <= MAX_SILENT else "manysilent"
        if isinstance(entry, str):
            found.skipped.append([name, entry])
            found.named.add(_key(name))
            continue
        entry.name = name
        found.entries.append(entry)
    _deadlines(data.get("deadline"), found)
    return found


# ── The copy of the file and the services ────────────────────────────────────

async def cache() -> dict:
    """What the last reads left: addr, read_at, reminded, silent, deadlines,
    skipped, skipped_n, fail {kind, line, since}. {} before the first read."""
    try:
        data = json.loads(await get_state(STATE) or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _merge(s: billing.Service, e: Entry, now: date):
    """What the file says about a service that is there already."""
    file_due = e.next.isoformat()
    if s.source and s.file_due != file_due:
        due = roll(e.next, e.months, now).isoformat()
        if due != s.due:
            s.due, s.said = due, None
        s.day = e.next.day
    s.name, s.amount, s.months, s.panel, s.note = e.name, e.amount, e.months, e.panel, e.note
    s.source, s.file_due = "file", file_due


def _free(s: billing.Service):
    s.source, s.file_due = "", None


async def _apply(parsed: Parsed, now: date) -> list[list[str]]:
    """«billing:<n>» after the file (the rules are in the module's head).
    Returns what the limit of services left out. Every change goes through
    billing.update — the row as stored at that moment, under the lock the
    chat's taps take too: «✅ Оплачено» pressed meanwhile is not overwritten
    by an older copy, and the tap does not undo what the file changed."""
    reminded = [e for e in parsed.entries if e.remind]
    keep = {_key(e.name) for e in reminded} | parsed.named
    for s in await billing.services():
        if s.source and _key(s.name) not in keep:
            await billing.remove(s.id)
    ids: dict[str, int] = {}
    for s in await billing.services():
        ids.setdefault(_key(s.name), s.id)
    left_out = []
    for e in reminded:
        sid = ids.get(_key(e.name))
        if sid is not None and await billing.update(sid, lambda s, e=e: _merge(s, e, now)):
            continue
        # Not there (or removed in the chat this very moment): a new one — while there is room;
        # billing.add counts under its lock, the chat form may be adding too.
        if await billing.add(e.name, e.amount, roll(e.next, e.months, now), e.next.day, e.months, e.panel,
                             source="file", file_due=e.next.isoformat(), note=e.note) is None:
            left_out.append([e.name, "many"])
    return left_out


async def release() -> int:
    """No file any more: what came from it stays — as ordinary entries
    edited in the chat, reminders and tied checks kept — and the copy of
    the file goes. Returns how many entries were released."""
    released = 0
    for s in await billing.services():
        if s.source and await billing.update(s.id, _free):
            released += 1
    if await get_state(STATE):
        await set_state(STATE, None)
    return released


async def sync(now: date | None = None) -> dict | None:
    """Read the file and bring the services in line with it. Returns the
    copy as it is kept now (cache()), None when no file is set."""
    async with _lock:
        now = now or billing.today()
        raw = integrations.billing_register()
        if not raw:
            await release()
            return None
        addr = validate.github_file(raw)
        state = await cache()
        if state.get("addr") != addr:
            state = {"addr": addr}      # another file: the copy of the old one is not its copy
        try:
            if addr is None:
                raise Unreadable("address")
            parsed = parse(await fetch(addr), now)
        except Unreadable as e:
            state["fail"] = {"kind": e.kind, "line": e.line, "since": (state.get("fail") or {}).get("since") or _now()}
            await set_state(STATE, json.dumps(state, ensure_ascii=False))
            logger.warning("Payments file not read: %s", e.kind)
            return state
        skipped = parsed.skipped + await _apply(parsed, now)
        silent = [{"name": e.name, "amount": e.amount, "months": e.months,
                   "next": e.next.isoformat() if e.next else None} for e in parsed.entries if not e.remind]
        state = {"addr": addr, "read_at": _now(), "reminded": sum(1 for s in await billing.services() if s.source),
                 "silent": silent, "deadlines": parsed.deadlines, "skipped": skipped[:SKIPPED_KEPT], "skipped_n": len(skipped), "fail": None}
        await set_state(STATE, json.dumps(state, ensure_ascii=False))
        await todo.healed(lambda key: key.startswith("own:payments"))
        logger.info("Payments file read: %s with reminders, %s without, %s skipped",
                    state["reminded"], len(silent), len(skipped))
        return state


async def run(now: datetime | None = None):
    """Hourly (reports.scheduler, job «billing»): the file first — at any
    hour, it says nothing — then the reminders and renewals."""
    now = now or now_local()
    try:
        await sync(now.date())
    except Exception as e:
        # No traceback on purpose: a line of it may quote the file.
        logger.error("Payments file sync failed: %s", type(e).__name__)
    await billing.run(now)
    try:
        await _remind_silent(now)
    except Exception as e:
        logger.error("Reminder of a charge failed: %s", type(e).__name__)


class Charge(NamedTuple):
    """An entry with remind = false: it is charged by itself."""
    name: str
    amount: str
    months: int
    due: date | None        # the next charge, counted now from the anchor in the file


def charges(state: dict, now: date) -> list[Charge]:
    """The nearest first, the undated last."""
    out = []
    for item in state.get("silent") or []:
        try:
            months = int(item.get("months") or 1)
            due = roll(date.fromisoformat(item["next"]), months, now) if item.get("next") else None
            out.append(Charge(str(item["name"]), str(item.get("amount") or ""), months, due))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return sorted(out, key=lambda c: (c.due or date.max, _key(c.name)))


async def _told() -> dict[str, str]:
    try:
        data = json.loads(await get_state(TOLD) or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def charge_text(due: list[Charge], now: date) -> str:
    """One quiet message for everything charged within SILENT_STEP days."""
    lines = [f"• {esc(c.name)} — {billing.when_words(c.due, now)}, {billing.with_sum(day_words(c.due), c)}" for c in due]
    return "\n".join([t("🟠 Скоро спишется само:"), *lines,
                      t("Ничего делать не нужно. Подписка больше не нужна — отмени её до этого дня.")])


async def _remind_silent(now: datetime):
    """Once per charge, from the morning-report hour on; «🔕 Не напоминать» under it, one per entry."""
    if now.hour < settings.morning_hour():
        return
    today, told, hushed, marks = now.date(), await _told(), await billing.quiet(), await todo.marks()
    soon = [c for c in charges(await cache() if configured() else {}, today)
            if c.due and (c.due - today).days <= SILENT_STEP]
    due = [c for c in soon if _key(c.name) not in hushed and told.get(_key(c.name)) != c.due.isoformat()]
    # Put aside in «📋 Дела»: counts as said, the morning message brings it back.
    aside = [c for c in due if todo.hidden(marks.get(f"charge:{_key(c.name)}:{c.due}"), "🟠")]
    due = [c for c in due if c not in aside]
    if aside:
        told |= {_key(c.name): c.due.isoformat() for c in aside}
        await set_state(TOLD, json.dumps(told, ensure_ascii=False))
    for i in range(0, len(due), 8):     # a message holds eight: neither its text nor its buttons are cut
        await _say_charges(due[i:i + 8], soon, today)


async def _say_charges(due: list[Charge], soon: list[Charge], today: date):
    kb = InlineKeyboardMarkup(inline_keyboard=[[billing.hush_button(c.name, ":a", named=True)] for c in due])
    if await notifier.send(charge_text(due, today), notifier.Priority.NORMAL, reply_markup=kb):
        told = await _told()
        kept = {_key(c.name): told[_key(c.name)] for c in soon if _key(c.name) in told}
        await set_state(TOLD, json.dumps(kept | {_key(c.name): c.due.isoformat() for c in due}, ensure_ascii=False))


# ── Words ────────────────────────────────────────────────────────────────────

# kind: (why, what to do)
FAILS = {
    "token": ("GitHub не принял токен",
              "Проверь, что токен не истёк, и введи новый: «🐙 GitHub» ниже."),
    "forbidden": ("токен не может читать этот репозиторий",
                  "Дай токену доступ на чтение Contents этого репозитория — в настройках токена на GitHub."),
    "norepo": ("токен не видит репозиторий {repo}",
               "Проверь адрес. Если он верный — токену нужен доступ на чтение Contents этого репозитория: "
               "в настройках токена на GitHub."),
    "notoken": ("без токена GitHub не показывает репозиторий {repo} — он закрытый, или в адресе опечатка",
                "Подключи токен с доступом на чтение Contents этого репозитория: «🐙 GitHub» ниже."),
    "nofile": ("в основной ветке репозитория нет файла {path}",
               "Проверь путь и что файл уже в основной ветке. Если всё верно — токену не хватает доступа на "
               "чтение Contents этого репозитория."),
    "folder": ("по этому адресу папка, а не файл", "Укажи путь до самого файла."),
    "big": ("файл больше 256 КБ", "Оставь в нём только список оплат."),
    "net": ("GitHub не ответил", "Попробую снова через час — или нажми «🔄 Прочитать снова»."),
    "limit": ("GitHub ограничил число запросов", "Попробую снова через час. С токеном GitHub лимит выше."),
    "toml": ("файл не разбирается как TOML", "Поправь файл — и нажми «🔄 Прочитать снова»."),
    "format": ("в файле нет записей [[subscription]]",
               "Каждая оплата — блок, который начинается строкой [[subscription]] в двойных скобках."),
    "address": ("адрес файла в .env не разобрать",
                "Нужно владелец/репозиторий:путь/к/файлу.toml — поправь BILLING_REGISTER или укажи файл здесь."),
}
TOML_LINE = "файл не разбирается как TOML — ошибка в строке {line}"
TOKEN_FAILS = ("token", "forbidden", "norepo", "notoken", "nofile")    # the token's wizard is one tap away

SKIPS = {
    "noname": "нет названия",
    "longname": "название длиннее {name} символов",
    "dup": "название повторяется",
    "amount": "сумма — не текст в кавычках или длиннее {amount} символов",
    "period": "period — не month, quarter, half-year или year",
    "date": "next_charge — не дата",
    "far": "дата дальше года",
    "panel": "panel — не адрес https://",
    "remind": "remind — не true и не false",
    "note": "note — не текст в кавычках",
    "nodate": "нет даты next_charge",
    "many": "с напоминанием уже {services} — больше не веду",
    "brackets": "нужны двойные скобки: [[deadline]]",
    "nountil": "until — нет даты",
    "todo": "todo — не текст в кавычках",
    "url": "url — не адрес https://",
    "manydeadlines": "сроков уже {deadlines} — больше не веду",
    "manysilent": "без напоминаний уже {silent} — больше не показываю",
}


def fail_words(state: dict) -> tuple[str, str] | None:
    """(why, what to do) of the failed read, in the owner's words; None when the last read went well."""
    fail = state.get("fail")
    if not fail:
        return None
    why, todo = FAILS.get(fail.get("kind"), FAILS["net"])
    if fail.get("kind") == "toml" and fail.get("line"):
        why = TOML_LINE
    repo, _, path = (state.get("addr") or "").partition(":")
    return t(why).format(repo=esc(repo), path=esc(path), line=fail.get("line")), t(todo)


def fail_line(state: dict) -> str | None:
    """«⚠️ Файл не читается с 5 дек 08:00: …» — the one line of the payments screen."""
    words = fail_words(state)
    if not words:
        return None
    since = parse_iso_utc(state["fail"].get("since"))
    return t("⚠️ Файл не читается с {since}: {why}.").format(since=stamp(since) if since else "—", why=words[0])


def skip_words(reason: str) -> str:
    return t(SKIPS.get(reason) or SKIPS["noname"]).format(name=billing.MAX_NAME, amount=billing.MAX_AMOUNT,
                                                  services=billing.MAX_SERVICES, silent=MAX_SILENT,
                                                  deadlines=MAX_DEADLINES)


def skipped_line(state: dict) -> str | None:
    """«🟠 Пропущено записей из файла: 2 — «A» (нет даты next_charge), …»"""
    skipped = [x for x in state.get("skipped") or [] if isinstance(x, list) and len(x) == 2]
    if not skipped:
        return None
    total = max(int(state.get("skipped_n") or 0), len(skipped))
    items = ", ".join(t("«{name}» ({reason})").format(name=esc(name), reason=skip_words(reason))
                      for name, reason in skipped[:SKIPPED_SHOWN])
    more = t(" и ещё {n}").format(n=total - SKIPPED_SHOWN) if total > SKIPPED_SHOWN else ""
    return t("🟠 Пропущено записей из файла: {n} — {items}{more}.").format(n=total, items=items, more=more)


def read_words(state: dict) -> str:
    """«5 дек 08:00» of the last good read, '' before the first."""
    at = parse_iso_utc(state.get("read_at"))
    return stamp(at) if at else ""


def silent_lines(state: dict, now: date, quiet: Container[str] = ()) -> list[str]:
    """«• Example Cloud — $2.99, каждый месяц, 14 дек 2026» per entry that
    is charged by itself: the nearest charge first, the undated last. The
    date is counted here, at display time, from the anchor in the file."""
    rows = []
    for c in charges(state, now):
        parts = [esc(c.amount)] if c.amount else []
        parts.append(billing.period_words(c.months))
        if c.due:
            parts.append(day_words(c.due, year=True))
        rows.append(f"{'🔕' if billing.key(c.name) in quiet else '•'} {esc(c.name)} — {', '.join(parts)}")
    return rows
