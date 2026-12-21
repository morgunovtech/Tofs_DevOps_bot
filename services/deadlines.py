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
message, and one ✅ when the date has moved on. A later date is all it
takes: there is no «done» button to forget."""

import json
import logging
from collections import Counter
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
_CF_ASKED = "deadlines_cf"      # the day Cloudflare was last asked about its token
_REFUSED = " refused"           # …after that day: it would not say when the token ends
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
                                    item.get("todo") or ""))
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


def reminder_text(due: list[Deadline], now: date) -> str:
    if len(due) == 1:
        d = due[0]
        return "\n".join([f"🟠 {esc(d.name)}: {ends_words(d, now)}.",
                          *([t("Что сделать: {todo}.").format(todo=esc(d.todo.rstrip(".")))] if d.todo else [])])
    lines = [t("🟠 Заканчиваются сроки: {n}").format(n=len(due))]
    for d in due:
        lines += ["", f"<b>{esc(d.name)}</b>: {ends_words(d, now)}."]
        if d.todo:
            lines.append(t("Что сделать: {todo}.").format(todo=esc(d.todo.rstrip("."))))
    return "\n".join(lines)


def _links(due: list[Deadline]) -> InlineKeyboardMarkup | None:
    rows = [[InlineKeyboardButton(text=f"↗️ {host_of(d.url)}", url=d.url)] for d in due if d.url][:3]
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


async def _unknown() -> list[str]:
    """The end of the Cloudflare token, when Cloudflare refused to name it."""
    if not integrations.cf_api_token() or await integrations.token_end("cloudflare") \
            or not (await get_state(_CF_ASKED) or "").endswith(_REFUSED):
        return []
    return [t("⚠️ {name} — Cloudflare не сказал, когда он закончится. Посмотри сам в списке токенов.").format(
        name=t(TOKENS["cloudflare"][0]))]


async def main_lines(now: date) -> list[tuple[str, str]]:
    """(icon, line) for the main screen: what ends within two weeks, else the
    nearest date alone; with no date — nothing, or that Cloudflare named none
    (the way to the page would be missing otherwise)."""
    found = await known()
    soon = [d for d in found if d.days(now) <= SOON]
    return [(icon(d, now), f"{icon(d, now)} {esc(d.name)} · {ends_words(d, now)}") for d in soon] or \
           [("✅", t("✅ ближайший — {name} · {date}").format(name=esc(d.name), date=day_words(d.until, year=True)))
            for d in found[:1]] or [("", line) for line in await _unknown()]      # said, but not counted as a problem


async def page_lines(now: date) -> list[str]:
    lines = []
    for d in await known():
        lines.append(f"{icon(d, now)} {esc(d.name)} — {day_words(d.until, year=True)}")
        if d.todo and d.days(now) <= SOON:
            lines.append("   ↳ " + t("Что сделать: {todo}.").format(todo=esc(d.todo.rstrip("."))))
    return lines + await _unknown()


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
    if not integrations.cf_api_token() or (await get_state(_CF_ASKED) or "").startswith(now.isoformat()):
        return
    try:
        async with aiohttp.ClientSession(timeout=_TIMEOUT) as session:
            result = await _verify_token(session)
    except cloudflare.CloudflareError as e:
        if e.refused:       # not again today
            await set_state(_CF_ASKED, now.isoformat() + _REFUSED)
        return
    ends = cloudflare.parse_time(result.get("expires_on")) if isinstance(result, dict) else None
    await integrations.set_token_end("cloudflare", to_local(ends).date() if ends else None)
    await set_state(_CF_ASKED, now.isoformat())


async def _said() -> dict[str, tuple[int, str]]:
    try:
        return {k: (int(step), str(seen)) for k, (step, seen) in json.loads(await get_state(_SAID) or "{}").items()}
    except (ValueError, TypeError, AttributeError):
        return {}


async def run(now: datetime | None = None):
    """Hourly, from the morning-report hour on: one message for everything
    that crossed a step, one for everything renewed (its date is past the
    first step again). A message that did not go is owed: the next hour."""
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
    said = steps
    if due and not await notifier.send(reminder_text(due, today), Priority.NORMAL, reply_markup=_links(due)):
        said = said | {d.key: before.get(d.key) for d in due}
    if renewed and not await notifier.send(
            "\n".join(t("✅ {name}: продлено, теперь до {date}.").format(
                name=esc(d.name), date=day_words(d.until, year=True)) for d in renewed), Priority.NORMAL):
        said = said | {d.key: before[d.key] for d in renewed}
    # A line may miss one report (a check that timed out): its step is kept, or it would be said again.
    oldest = (today - timedelta(days=FORGET_DAYS)).isoformat()
    kept = {key: v for key, v in was.items() if key not in steps and v[1] >= oldest}
    kept |= {key: (step, today.isoformat()) for key, step in said.items() if step is not None}
    if kept != was:
        await set_state(_SAID, json.dumps(kept, ensure_ascii=False))
