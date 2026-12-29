"""Paid servers and subscriptions whose balance the bot cannot read. A
hosting panel without an API (justhost, December 2026) blocks a VPS when
the monthly charge finds too little on the balance — and the outage alert
said only «не открывается». The owner tells the bot in the chat what is
paid, how much and when the next charge is (handlers.billing); the bot
reminds once, 🟠 quietly, 3 days before — and 🔴 on the day itself when the
service is a prepaid server (its checks are tied): it is what goes dark —
and, once the date has come and every check tied to the
server stopped answering, names «похоже на блокировку за неоплату» in the
outage alert (services.causes).

A day after the charge, when every tied check answers, the period counts
as renewed: the date moves one period forward by itself and one line says
so. Without tied checks the bot cannot tell — «✅ Оплачено» moves it.

Nothing is said before the morning-report hour: the 🔴 of the day must not
ring at midnight. State: bot_state «billing:<n>», one JSON per service — in
the nightly copy and the Sunday file (a name, a sum, a date and the panel's
address; no secret). Railway's own trial is a one-time question with its
own words (services.railway); it shares the reminder's buttons (pay_row).

The list may also live as a file in the owner's GitHub repository
(services.register): an entry read from it is the same Service with source
«file» — its name, sum, period, panel and note are the file's, the bot
keeps the date, the ladder step and the tied checks. Such an entry may
carry no sum: every line here has its words for that."""

import asyncio
import calendar
import hashlib
import json
import logging
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from db.database import (
    get_all_sites,
    get_last_check,
    get_open_incident,
    get_state,
    get_states_like,
    set_state,
)
from monitors.ladder import step_to_say
from services import notifier, settings, todo
from services.notifier import Priority
from utils.clock import local_tz, now_local
from utils.i18n import t
from utils.text import day_words, esc, parse_sqlite_utc
from utils.urls import host_of, site_label

logger = logging.getLogger(__name__)

PREFIX = "billing:"
SOON = 3                     # days before the charge: the reminder
MAX_SERVICES = 10
MAX_NAME = 40
MAX_AMOUNT = 24
PERIODS = {1: "каждый месяц", 3: "раз в 3 месяца", 6: "раз в полгода", 12: "раз в год"}
AHEAD_DAYS = 400             # a date further than this is a typo
# Every change of a «billing:<n>» row — a tap in the chat, the hourly run, the
# payments file — reads the row, changes it and saves it as one step under
# this lock: none of them writes back a copy another has changed meanwhile.
_lock = asyncio.Lock()


@dataclass
class Service:
    id: int
    name: str
    amount: str                     # as the owner typed it: «¥62.60»
    due: str                        # the next charge, ISO date in the owner's zone
    day: int                        # the day of the month it falls on (31 → the month's last)
    months: int = 1
    panel: str | None = None        # https:// only
    checks: list[str] = field(default_factory=list)   # addresses of the sites of this server
    said: int | None = None         # the ladder step already said for this date
    source: str = ""                # «file»: read from the payments file (services.register)
    file_due: str | None = None     # next_charge of the file as last read, ISO
    note: str | None = None         # a line of the file for the card

    @property
    def due_date(self) -> date:
        return date.fromisoformat(self.due)


def today() -> date:
    return now_local().date()


def _on_day(year: int, month: int, day: int) -> date:
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def shift(due: date, day: int, months: int) -> date:
    """The charge `months` later on the same day of the month (31 → 28 Feb → 31 Mar)."""
    index = due.month - 1 + months
    return _on_day(due.year + index // 12, index % 12 + 1, day)


_DATE = re.compile(r"(\d{1,2})(?:[./-](\d{1,2})(?:[./-](\d{4}|\d{2}))?)?")


def parse_due(raw: str, now: date) -> tuple[date, int] | None:
    """(the next charge, its day of the month) from «06.01.2027», «6.1»,
    «2027-01-06» or a bare day of the month «6» — the next such day. None
    for anything else, a past date or one more than AHEAD_DAYS away."""
    raw, anchor = (raw or "").strip(), None
    try:
        found = date.fromisoformat(raw)
    except ValueError:
        m = _DATE.fullmatch(raw)
        if not m:
            return None
        day, month, year = int(m[1]), m[2] and int(m[2]), m[3] and int(m[3])
        try:
            if not month:
                if not 1 <= day <= 31:
                    return None
                # «31» in February: the 28th now, the 31st again in March.
                anchor = day
                found = _on_day(now.year, now.month, day)
                found = found if found >= now else shift(found, day, 1)
            elif not year:
                found = date(now.year, month, day)
                found = found if found >= now else date(now.year + 1, month, day)
            else:
                found = date(year + 2000 if year < 100 else year, month, day)
        except ValueError:
            return None
    if not now <= found <= now + timedelta(days=AHEAD_DAYS):
        return None
    return found, anchor or found.day


def parse_amount(raw: str) -> str | None:
    """The sum with its currency, as typed — something with a digit in it."""
    raw = " ".join((raw or "").split())
    return raw if raw and len(raw) <= MAX_AMOUNT and any(c.isdigit() for c in raw) else None


def valid_panel(raw: str) -> str | None:
    raw = (raw or "").strip()
    return raw if raw.startswith("https://") and host_of(raw) and len(raw) <= 300 and " " not in raw else None


# ── Storage ──────────────────────────────────────────────────────────────────

def _load(raw: str | None) -> Service | None:
    try:
        data = json.loads(raw or "")
        s = Service(**{k: data[k] for k in Service.__dataclass_fields__ if k in data})
        date.fromisoformat(s.due)       # a date that does not parse is a broken row
    except (ValueError, TypeError, KeyError):
        return None
    return s


async def services() -> list[Service]:
    found = [_load(v) for v in (await get_states_like(PREFIX)).values()]
    return sorted((s for s in found if s), key=lambda s: (s.due, s.id))


async def get(sid: int) -> Service | None:
    return _load(await get_state(f"{PREFIX}{sid}"))


async def save(s: Service):
    await set_state(f"{PREFIX}{s.id}", json.dumps(asdict(s), ensure_ascii=False))


async def update(sid: int, change: Callable[[Service], object]) -> Service | None:
    """The row as it is stored now, changed by `change` and saved — one step
    under the lock. `change` sets only what its caller owns, so a date moved
    by «✅ Оплачено» survives a read of the payments file and the file's
    fields survive the tap. Returns the row as stored, None when it is gone."""
    async with _lock:
        s = await get(sid)
        if s is None:
            return None
        before = asdict(s)
        change(s)
        if asdict(s) != before:
            await save(s)
        return s


async def remove(sid: int, typed_only: bool = False) -> bool:
    """False, and the row stays, when typed_only and the payments file owns
    it by now: it is removed in the file."""
    async with _lock:
        if typed_only and (s := await get(sid)) and s.source:
            return False
        await set_state(f"{PREFIX}{sid}", None)
        return True


async def add(name: str, amount: str, due: date, day: int, months: int, panel: str | None,
              **more) -> Service | None:
    """A new row, None when MAX_SERVICES are there already. The count, the
    next number and the row under it are one step under the lock: the chat
    form and the payments file adding at once get two numbers and never
    one row over the limit."""
    async with _lock:
        known = await services()
        if len(known) >= MAX_SERVICES:
            return None
        s = Service(id=max((x.id for x in known), default=0) + 1, name=name, amount=amount, due=due.isoformat(),
                    day=day, months=months, panel=panel, **more)
        await save(s)
        return s


async def _pay(s: Service, now: date) -> tuple[Service | None, bool]:
    """(the row as stored now, whether this call moved its date). The date
    moves only while the row still stands on the charge `s` was read with:
    a second tap, the renewal or a new date of the file that got there
    first is not moved once more."""
    seen, moved = s.due, []

    def move(x: Service):
        if x.due != seen:
            return
        due = shift(x.due_date, x.day, x.months)
        while due < now:
            due = shift(due, x.day, x.months)
        x.due, x.said = due.isoformat(), None
        moved.append(x.id)

    return await update(s.id, move), bool(moved)


async def mark_paid(s: Service, now: date | None = None) -> Service | None:
    """«✅ Оплачено»: the next charge, one period on — and past today.
    Returns the row as it is stored now, None when it is gone."""
    return (await _pay(s, now or today()))[0]


# ── Words ────────────────────────────────────────────────────────────────────

def period_words(months: int) -> str:
    return t(PERIODS.get(months, "каждый месяц"))


def when_words(due: date, now: date) -> str:
    days = (due - now).days
    if days < 0:
        return t("было {date}").format(date=day_words(due))
    if days == 0:
        return t("сегодня")
    return t("завтра") if days == 1 else t("через {days} дн.").format(days=days)


def steps(s: Service) -> list[int]:
    """The ladder of monitors.ladder. Only a server whose checks are tied is
    blocked when the balance is short: anything else is just charged."""
    return [0, SOON] if s.checks else [SOON]


def icon(s: Service, now: date) -> str:
    days = (s.due_date - now).days
    return "✅" if days > SOON else "🔴" if days <= 0 and s.checks else "🟠"


def line(s: Service, now: date, hushed: bool = False) -> str:
    """«✅ justhost VPN — 6 янв 2027, ¥62.60»"""
    return f"{'🔕' if hushed else icon(s, now)} {esc(s.name)} — {with_sum(day_words(s.due_date, year=True), s)}"


def with_sum(words: str, s: Service) -> str:
    """«6 янв 2027, ¥62.60» — the sum after a date; an entry of the file may have none."""
    return f"{words}, {esc(s.amount)}" if s.amount else words


def with_sum_words(amount: str) -> str:
    """«спишется $5.00» — without a sum, «списание»."""
    return t("спишется {amount}").format(amount=amount) if amount else t("списание")


# ── Reminders switched off ───────────────────────────────────────────────────
# By name, for the typed entries, the file's and those charged by themselves
# alike: the file is read every hour and its entries have no lasting number.

QUIET = "billing_quiet"


def key(name: str) -> str:
    return " ".join(name.split()).casefold()


def hush_id(name: str) -> str:
    """A short name for an entry in callback_data (64 bytes at most)."""
    return hashlib.sha1(key(name).encode()).hexdigest()[:12]


async def quiet() -> set[str]:
    """The keys of the entries the owner wants no reminders of."""
    try:
        data = json.loads(await get_state(QUIET) or "[]")
    except ValueError:
        return set()
    return {k for k in data if isinstance(k, str)} if isinstance(data, list) else set()


async def set_quiet(name: str, on: bool):
    async with _lock:
        names = await quiet()
        names = names | {key(name)} if on else names - {key(name)}
        await set_state(QUIET, json.dumps(sorted(names), ensure_ascii=False) if names else None)


def hush_button(name: str, tail: str = "", named: bool = False) -> InlineKeyboardButton:
    """«🔕 Не напоминать» — under a reminder (tail «:a») and on the card."""
    text = t("🔕 Не напоминать: {name}").format(name=name) if named else t("🔕 Не напоминать")
    return InlineKeyboardButton(text=text[:60], callback_data=f"bill:hush:{hush_id(name)}{tail}")


def pay_row(panel: str | None, panel_label: str, paid_text: str, paid_cb: str) -> list[InlineKeyboardButton]:
    """Where to pay, and «it is paid» — the buttons of every payment reminder."""
    row = [InlineKeyboardButton(text=panel_label, url=panel)] if panel else []
    return [*row, InlineKeyboardButton(text=paid_text, callback_data=paid_cb)]


def paid_cb(s: Service, tail: str = "") -> str:
    """«✅ Оплачено» names the charge it was shown for: a tap on an old
    reminder after the date moved on must not skip the next charge."""
    return f"bill:paid:{s.id}:{s.due.replace('-', '')}{tail}"


def reminder_kb(s: Service) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[pay_row(
        s.panel, f"↗️ {host_of(s.panel)}" if s.panel else "", t("✅ Оплачено"), paid_cb(s, ":a")),
        [hush_button(s.name, ":a")]])


def reminder_text(s: Service, now: date) -> str:
    days = (s.due_date - now).days
    said = {"name": esc(s.name), "when": when_words(s.due_date, now), "date": day_words(s.due_date),
            "amount": esc(s.amount), "icon": icon(s, now)}
    if days > 0:
        head = (t("🟠 {name}: {when}, {date}, спишется {amount}") if s.amount else
                t("🟠 {name}: списание {when}, {date}")).format(**said)
    elif days == 0:
        head = (t("{icon} {name}: сегодня спишется {amount}") if s.amount else
                t("{icon} {name}: списание сегодня")).format(**said)
    else:
        head = (t("{icon} {name}: {date} должно было списаться {amount}") if s.amount else
                t("{icon} {name}: {date} должно было пройти списание")).format(**said)
    # Only a server whose checks are tied can be blocked: a mailbox or a tunnel is just charged.
    risk = t("Если на балансе не хватит, хостинг заблокирует сервер — и он перестанет отвечать.") + "\n" if s.checks else ""
    return (head + "\n" + risk + t("Проверь баланс и пополни, если нужно. Уже оплатил — нажми «✅ Оплачено»."))


# ── The tied checks ──────────────────────────────────────────────────────────

async def _tied(s: Service) -> dict[str, int]:
    """url → site id of the active sites tied to s."""
    active = {site["url"]: site["id"] for site in await get_all_sites()}
    return {url: active[url] for url in s.checks if url in active}


async def _answers(site_id: int, after: datetime | None = None) -> bool:
    """The last availability verdict is «answers» (and came after `after`)."""
    last = await get_last_check(site_id, "availability")
    if not last or last["status"] != "ok" or await get_open_incident(site_id, "availability"):
        return False
    at = parse_sqlite_utc(last.get("checked_at"))
    return after is None or (at is not None and at >= after)


async def unpaid_line(url: str, since: datetime | None) -> str | None:
    """«💳 Похоже на блокировку за неоплату…» for the outage alert of url —
    when url is tied to a service whose charge was today or earlier and no
    other check of that server has answered since url went down. None
    otherwise: before the date it is not the cause."""
    now = today()
    for s in await services():
        tied = await _tied(s)
        if url not in tied or s.due_date > now:
            continue
        if any([await _answers(sid, since) for u, sid in tied.items() if u != url]):
            continue
        where = (t(" в панели: <a href=\"{panel}\">{host}</a>").format(panel=esc(s.panel), host=esc(host_of(s.panel)))
                 if s.panel else "")
        words = (t("💳 Похоже на блокировку за неоплату: {date} за «{name}» должно было списаться {amount}. "
                   "Проверь баланс{where}.") if s.amount else
                 t("💳 Похоже на блокировку за неоплату: {date} должно было пройти списание за «{name}». "
                   "Проверь баланс{where}."))
        return words.format(date=day_words(s.due_date), name=esc(s.name), amount=esc(s.amount), where=where)
    return None


async def tied_labels(s: Service) -> list[str]:
    return [site_label(url) for url in await _tied(s)]


# ── The scheduled run ────────────────────────────────────────────────────────

async def _renewed(s: Service, now: date, silent: bool) -> bool:
    """After the charge day every tied check answers — a verdict of the day
    after, not one from before the charge: the period is paid. The date
    moves past today, one line says so (silent — its reminders are off)."""
    tied, after = await _tied(s), datetime.combine(s.due_date + timedelta(days=1), time(), local_tz())
    if s.due_date >= now or not tied or not all([await _answers(sid, after) for sid in tied.values()]):
        return False
    was = s.due_date
    s, moved = await _pay(s, now)
    if not moved or silent:
        return True         # paid or removed in the chat this very moment: nothing left to say about that charge
    words = (t("✅ {name}: списание {was} прошло, сервер отвечает — считаю, что оплачено. "
               "Следующее — {next}, {amount}.") if s.amount else
             t("✅ {name}: списание {was} прошло, сервер отвечает — считаю, что оплачено. Следующее — {next}."))
    await notifier.send(words.format(name=esc(s.name), was=day_words(was), next=day_words(s.due_date, year=True),
                                     amount=esc(s.amount)), Priority.NORMAL)
    return True


def _said(s: Service, due: str, step: int):
    """The step is said for the charge it was sent for — not for the next
    one, when «✅ Оплачено» was pressed while the reminder was on its way."""
    if s.due == due:
        s.said = step


async def run(now: datetime | None = None):
    """Hourly: the renewals and the ladder of every service, from the
    morning-report hour on."""
    now = now or now_local()
    if now.hour < settings.morning_hour():
        return
    hushed, marks = await quiet(), await todo.marks()
    for sid in [s.id for s in await services()]:
        try:
            # Read here, not once for all: the reminders before this one took their time to send.
            if (s := await get(sid)) is None or await _renewed(s, now.date(), key(s.name) in hushed):
                continue
            if key(s.name) in hushed:
                # Nobody will press «✅ Оплачено»: the date moves by itself — unless its server
                # does not answer: then the charge is the cause to name (unpaid_line).
                if s.due_date < now.date() and not await _tied(s):
                    await _pay(s, now.date())
                continue
            step = step_to_say((s.due_date - now.date()).days, s.said, steps(s))
            if step is None:
                continue
            if todo.hidden(marks.get(f"bill:{s.id}:{s.due}"), icon(s, now.date())):     # put aside in «📋 Дела»
                await update(sid, lambda x, due=s.due, step=step: _said(x, due, step))
                continue
            sent = await notifier.send(reminder_text(s, now.date()), Priority.CRITICAL if step == 0 else Priority.NORMAL,
                                       reply_markup=reminder_kb(s))
            if sent:
                await update(sid, lambda x, due=s.due, step=step: _said(x, due, step))
        except Exception:
            logger.exception("Payment reminder of service %s failed", sid)
