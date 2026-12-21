"""📅 Deadlines: what stops working on a known day unless the owner renews
it — a sign-in, a token, a key. One list from three places:
- a line of a report that carries "until" (services.heartbeats): the
  machine knows the date, the bot counts the days — also when the machine
  has gone silent since;
- [[deadline]] in the owner's file on GitHub (services.register) — a date
  no machine can tell;
- the bot's own GitHub and Cloudflare tokens: both services name the end.

Domains, certificates and payments have ladders of their own. Here nothing
rings: what ends stops work in the background, never a site. One quiet 🟠
at 14, 7, 3, 1 days and on the day, everything due the same day in one
message (a second only when they do not fit), and one ✅ when the date has moved on. A later date is all it
takes: there is no «done» button to forget."""

import json
import logging
from collections import Counter
from collections.abc import Callable, Container
from datetime import date, datetime, timedelta
from typing import NamedTuple

import aiohttp
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from db.database import get_state, set_state
from monitors.ladder import current_threshold, step_to_say
from services import cloudflare, heartbeats, integrations, notifier, register, servers, settings
from services.notifier import Priority
from utils.clock import now_local, to_local
from utils.i18n import t
from utils.text import day_words, esc
from utils.urls import host_of

logger = logging.getLogger(__name__)

STEPS = [0, 1, 3, 7, 14]
SOON = STEPS[-1]
_SAID = "deadlines_said"        # {key: [the step already said, the day the date was last seen]}
FORGET_DAYS = 60                # a date gone from its source: what was said about it is kept this long
MAIN_ENDS = 5                   # as many dates on the main screen, the rest on the page
_ROOM = 3500                    # of one message, for the dates in it
_CF_ASKED = "deadlines_cf"      # «<day> <mark of the token>»: when Cloudflare was last asked, and about which token
_REFUSED = " refused"           # …after them: it would not say when the token ends
_TIMEOUT = aiohttp.ClientTimeout(total=20)
# token: (what it is, what to do about it)
TOKENS = {
    "github": ("Токен GitHub этого бота",
               "выпусти новый на GitHub и вставь его: «⚙️ Настройки → 🔌 Подключения → 🐙 GitHub»"),
    "cloudflare": ("Токен Cloudflare этого бота",
                   "продли его в Cloudflare: My Profile → API Tokens или Manage Account → Account API Tokens"),
}


class Deadline(NamedTuple):
    key: str
    name: str
    until: date
    todo: str = ""
    url: str | None = None
    marked_by: str | None = None        # the job whose report has this line not ✅ already

    def days(self, now: date) -> int:
        return (self.until - now).days


# ── Where the dates come from ────────────────────────────────────────────────

async def _from_reports() -> list[Deadline]:
    out = []
    for job in settings.heartbeat_jobs():
        status = await heartbeats.job_status(job) or {}
        title = servers.plain_title(status.get("title") or job).split(" · ")[0]
        names = Counter()       # two lines of a report may share a name: each keeps its own steps
        for item in status.get("items", []):
            name = item["name"]
            if until := _day(item.get("until")):
                out.append(Deadline(f"report:{job}:{names[name]}:{name}", f"{title} · {name}", until,
                                    item.get("todo") or "", marked_by=job if item["level"] != "ok" else None))
            names[name] += 1        # a line without its date this time keeps its number too
    return out


async def _from_file() -> list[Deadline]:
    state = await register.cache() if register.configured() else {}
    return [Deadline(f"file:{d['name'].casefold()}", d["name"], until, d.get("todo") or "", d.get("url"))
            for d in state.get("deadlines") or [] if (until := _day(d.get("until")))]


async def _from_tokens() -> list[Deadline]:
    live = {"github": integrations.github_token(), "cloudflare": integrations.cf_api_token()}
    return [Deadline(f"token:{kind}", t(name), until, t(todo)) for kind, (name, todo) in TOKENS.items()
            if live[kind] and (until := _day(await integrations.token_end(kind)))]


def _day(raw) -> date | None:
    try:
        return date.fromisoformat(raw or "")
    except (TypeError, ValueError):
        return None


async def known() -> list[Deadline]:
    """Every date, the nearest first."""
    found = [*await _from_reports(), *await _from_file(), *await _from_tokens()]
    return sorted(found, key=lambda d: (d.until, d.name))


# ── Words ────────────────────────────────────────────────────────────────────

def icon(d: Deadline, now: date) -> str:
    return "🟠" if d.days(now) <= SOON else "✅"


def ends_words(d: Deadline, now: date) -> str:
    """«закончится через 14 дн., 17 янв» / «закончится сегодня» / «срок вышел 17 янв»."""
    days = d.days(now)
    if days < 0:
        return t("срок вышел {date}").format(date=day_words(d.until))
    if days == 0:
        return t("закончится сегодня")
    if days == 1:
        return t("закончится завтра, {date}").format(date=day_words(d.until))
    return t("закончится через {days} дн., {date}").format(days=days, date=day_words(d.until))


def _groups(items: list, words: Callable[..., str]) -> list[list]:
    """The items in runs that fit one message each: none is cut or lost."""
    out, size = [], 0
    for item in items:
        length = len(words(item)) + 2
        if not out or size + length > _ROOM:
            out.append([])
            size = 0
        out[-1].append(item)
        size += length
    return out


def _due_words(d: Deadline, now: date) -> str:
    return "\n".join([f"<b>{esc(d.name)}</b>: {ends_words(d, now)}.", *_todo(d)])


def _todo(d: Deadline) -> list[str]:
    return [t("Что сделать: {todo}.").format(todo=esc(d.todo.rstrip(".")))] if d.todo else []


def _renewed_words(d: Deadline) -> str:
    return t("✅ {name}: продлено, теперь до {date}.").format(name=esc(d.name), date=day_words(d.until, year=True))


def reminder_text(due: list[Deadline], now: date) -> str:
    if len(due) == 1:
        d = due[0]
        return "\n".join([f"🟠 {esc(d.name)}: {ends_words(d, now)}.", *_todo(d)])
    return "\n\n".join([t("🟠 Заканчиваются сроки: {n}").format(n=len(due)), *(_due_words(d, now) for d in due)])


def _links(due: list[Deadline]) -> InlineKeyboardMarkup | None:
    rows = [[InlineKeyboardButton(text=f"↗️ {host_of(d.url)}", url=d.url)] for d in due if d.url][:3]
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


async def _unknown() -> list[str]:
    """The end of the Cloudflare token, when Cloudflare refused to name it."""
    token = integrations.cf_api_token()
    if not token or await integrations.token_end("cloudflare") \
            or not (await get_state(_CF_ASKED) or "").endswith(f" {integrations.token_mark(token)}{_REFUSED}"):
        return []
    return [t("⚠️ {name} — Cloudflare не сказал, когда он закончится. Посмотри сам в списке токенов.").format(
        name=t(TOKENS["cloudflare"][0]))]


async def main_block(now: date, in_touch: Container[str] = ()) -> tuple[list[str], list[str]]:
    """(lines, problems) for the main screen: what ends within two weeks —
    the first MAIN_ENDS of it — else the nearest date alone, and that
    Cloudflare would not name its own (said, but not a problem). `in_touch`:
    the jobs whose reports the headline counts line by line — a date on a
    line that is not ✅ there is not counted again."""
    found = await known()
    soon = [d for d in found if d.days(now) <= SOON]
    lines = [f"{icon(d, now)} {esc(d.name)} · {ends_words(d, now)}" for d in soon[:MAIN_ENDS]] or \
            [t("✅ ближайший — {name} · {date}").format(name=esc(d.name), date=day_words(d.until, year=True))
             for d in found[:1]]
    if len(soon) > MAIN_ENDS:
        lines.append(t("… и ещё {n}").format(n=len(soon) - MAIN_ENDS))
    return lines + await _unknown(), [icon(d, now) for d in soon if d.marked_by not in in_touch]


async def pages(now: date) -> list[list[str]]:
    """Every date with what to do about the near ones, in pages of one message each."""
    dates = ["\n   ↳ ".join([f"{icon(d, now)} {esc(d.name)} — {day_words(d.until, year=True)}",
                             *(_todo(d) if d.days(now) <= SOON else [])]) for d in await known()]
    return _groups(dates + await _unknown(), str)


# ── The scheduled run ────────────────────────────────────────────────────────

async def _verify_token(session: aiohttp.ClientSession) -> object:
    """A token of the owner's profile answers at /user, one issued by an account — only at its account."""
    try:
        return (await cloudflare.get(session, "/user/tokens/verify", "zone"))[0]
    except cloudflare.CloudflareError as e:
        if not e.refused or not cloudflare.configured():
            raise
    account = await cloudflare.account_id(session)
    return (await cloudflare.get(session, f"/accounts/{account}/tokens/verify", "zone"))[0]


async def _ask_cloudflare(now: date):
    """Once a day: when the bot's Cloudflare token ends. A token that never
    ends has no date; a refusal leaves the last answer, and with none the
    page says the end is not known. Whether the token works at all is
    services.integrations' to say."""
    token = integrations.cf_api_token()
    asked = f"{now.isoformat()} {integrations.token_mark(token)}"
    if not token or (await get_state(_CF_ASKED) or "").startswith(asked):
        return
    try:
        async with aiohttp.ClientSession(timeout=_TIMEOUT) as session:
            result = await _verify_token(session)
    except cloudflare.CloudflareError as e:
        if e.refused and token == integrations.cf_api_token():      # not again today
            await set_state(_CF_ASKED, asked + _REFUSED)
        return
    if token != integrations.cf_api_token():        # replaced meanwhile: the new one is asked about in an hour
        return
    ends = cloudflare.parse_time(result.get("expires_on")) if isinstance(result, dict) else None
    await integrations.set_token_end("cloudflare", to_local(ends).date() if ends else None, token)
    await set_state(_CF_ASKED, asked)


async def _said() -> dict[str, tuple[int, str]]:
    try:
        return {k: (int(step), str(seen)) for k, (step, seen) in json.loads(await get_state(_SAID) or "{}").items()}
    except (ValueError, TypeError, AttributeError):
        return {}


async def run(now: datetime | None = None):
    """Hourly, from the morning-report hour on: one message for everything
    that crossed a step, one for everything renewed (its date is past the
    first step again) — more only when the dates do not fit one. What was in
    a message that did not go is owed: the next hour."""
    now = now or now_local()
    if now.hour < settings.morning_hour():
        return
    today = now.date()
    await _ask_cloudflare(today)
    was, found = await _said(), await known()
    before = {key: step for key, (step, _) in was.items()}
    steps = {d.key: current_threshold(d.days(today), STEPS) for d in found}
    due = [d for d in found if step_to_say(d.days(today), before.get(d.key), STEPS) is not None]
    renewed = [d for d in found if d.key in before and steps[d.key] is None]
    said = dict(steps)
    for group in _groups(due, lambda d: _due_words(d, today)):
        if not await notifier.send(reminder_text(group, today), Priority.NORMAL, reply_markup=_links(group)):
            said |= {d.key: before.get(d.key) for d in group}
    for group in _groups(renewed, _renewed_words):
        if not await notifier.send("\n".join(map(_renewed_words, group)), Priority.NORMAL):
            said |= {d.key: before[d.key] for d in group}
    # A line may miss one report (a check that timed out): its step is kept, or it would be said again.
    oldest = (today - timedelta(days=FORGET_DAYS)).isoformat()
    kept = {key: v for key, v in was.items() if key not in steps and v[1] >= oldest}
    kept |= {key: (step, today.isoformat()) for key, step in said.items() if step is not None}
    if kept != was:
        await set_state(_SAID, json.dumps(kept, ensure_ascii=False))
