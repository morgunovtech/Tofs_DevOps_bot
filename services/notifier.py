"""The one door every message to the admin goes through.

Three priorities decide what happens with mute, quiet hours and per-site
pauses; nothing else in the codebase reasons about them:

    CRITICAL  rings; bypasses mute and quiet hours (site down, NS change…)
    NORMAL    silent delivery; deferred to the queue while muted or during
              quiet hours, flushed later as one digest
    DIGEST    silent; deferred only by an explicit mute (the morning report
              IS the digest, so it goes through quiet hours)

A site_id turns the message into a per-site alert: while that site is
paused («🔧 Я чиню») or inside a maintenance window it is dropped, whatever
the priority — unless it opens an incident (announces=<id>): then it is
HELD and said once the silence is over, if the problem is still there; and
the recovery of an announced fall (resolves=<id>) comes through the silence.
send() returns True when the message was delivered or queued — callers that
set one-shot "already alerted" flags must only do so on True.

Helpers (services.helpers) get only what a caller marks to_helpers=True —
«сайт лёг» and «снова работает» — as text without buttons (the buttons steer
the bot, and only the owner can), with helper_text in place of the owner's
text when the caller gives one (a public name of the site instead of a path
that may carry a token). The owner's mute, quiet hours and «будить только
когда сайт лёг» do not hold their copy back: the copy rings when the owner's
would have rung, and comes silently otherwise.

What happens to a message on its way — a retry when Telegram does not answer,
a simpler form when it refuses one, the night digest, the end of a trouble
written into the message about it, the count for the weekly report — is
botkit.delivery, the same for both bots (~/BOT_PRINCIPLES.md §3–4). Here is
what only this bot knows: the pauses of a site, the helpers, «будить только
когда сайт лёг», the mark on an incident, and _Desk, its buttons and settings.
"""

import asyncio
import json
import logging
import sqlite3
import time
from datetime import UTC, date, datetime, timedelta

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from botkit.delivery import Answer, Brief, Courier, Desk, Got, Letter, Outcome, State, StoreRefused
from botkit.noise import Lately, Noise
from botkit.notify import Priority, held, in_hours
from botkit.tg import AiogramTransport, keyboard

from db.database import (
    get_active_incidents,
    get_state,
    get_states_like,
    incident_alerted_at,
    mark_incident_alerted,
    set_state,
)
from db.letters import Letters
from services import health, helpers, maintenance, runtime, settings, todo
from utils.clock import now_local, stamp, to_local
from utils.i18n import t
from utils.text import SAFE_LIMIT, clip, parse_iso_utc, parse_sqlite_utc

logger = logging.getLogger(__name__)


def priority_for(severity: str | None) -> Priority:
    """Delivery class of an incident level: 🔴 (critical) rings, 🟠 is silent.
    Keeps the icon in the text and the way it arrives in agreement."""
    return Priority.CRITICAL if severity == "critical" else Priority.NORMAL


# ── Mute ─────────────────────────────────────────────────────────────────────

async def mute_until() -> datetime | None:
    """Aware UTC deadline while muted, else None."""
    deadline = parse_iso_utc(await get_state("mute_until"))
    if deadline and deadline > datetime.now(UTC):
        return deadline
    return None


async def is_muted() -> bool:
    return await mute_until() is not None


async def set_mute(duration: timedelta | None) -> datetime | None:
    """Mute for `duration` (None = unmute). Returns the deadline."""
    if duration is None:
        await set_state("mute_until", None)
        return None
    deadline = datetime.now(UTC) + duration
    await set_state("mute_until", deadline.isoformat())
    return deadline


def in_quiet_hours(hour: int | None = None) -> bool:
    """True during configured quiet hours (local time)."""
    return in_hours(settings.quiet_hours(), now_local().hour if hour is None else hour)


# ── This bot's side of the delivery ──────────────────────────────────────────

MORE = "more:"              # «ℹ️ Подробнее»: more:<alert_details id>:<tag> (botkit.delivery)
HOME_NEW = "home:new"       # the main screen as a new message: the alert above stays (handlers.menu)


def with_home(markup: InlineKeyboardMarkup | None) -> InlineKeyboardMarkup:
    """«🏠 Главная» under a message the bot sent by itself — next to «ℹ️
    Подробнее» when that is the last button, a row of its own otherwise."""
    rows = [list(row) for row in markup.inline_keyboard] if markup is not None else []
    if any(b.callback_data in (HOME_NEW, "menu_main") for row in rows for b in row):
        return markup
    home = InlineKeyboardButton(text=t("🏠 Главная"), callback_data=HOME_NEW)
    if rows and len(rows[-1]) == 1 and (rows[-1][0].callback_data or "").startswith(MORE):
        rows[-1].append(home)
    else:
        rows.append([home])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _json(markup: InlineKeyboardMarkup | None) -> str | None:
    return markup.model_dump_json(exclude_none=True) if markup is not None else None


class _Desk(Desk):
    def ready(self) -> bool:
        return bool(runtime.admin_chat_id()) and _bot is not None

    async def holds(self, priority: Priority) -> bool:
        """Mute holds everything but critical; quiet hours hold NORMAL only."""
        if priority is Priority.CRITICAL:
            return False
        try:
            muted = await is_muted()
        except sqlite3.Error as e:      # a database that does not answer holds nothing back
            logger.warning("Could not read the mute: %s", e)
            muted = False
        return held(priority, muted, in_quiet_hours())

    async def dress(self, letter: Letter) -> str:
        """Its own buttons, «ℹ️ Подробнее» last — what to do comes first — and «🏠 Главная»."""
        own = keyboard(letter.buttons)
        rows = list(own.inline_keyboard) if own else []
        if letter.more:
            rows.append([InlineKeyboardButton(text=t("ℹ️ Подробнее"), callback_data=letter.more)])
        return _json(with_home(InlineKeyboardMarkup(inline_keyboard=rows)))

    async def stamp(self, at: datetime) -> str:
        return stamp(at, day=to_local(at).date() != now_local().date())

    def store_ok(self) -> bool:
        return not health.db_failing()

    def store_failed(self, error: StoreRefused) -> None:
        health.db_write_failed(error)

    def answered(self, answer: Answer) -> None:
        if answer.got is Got.DELIVERED:
            health.delivery_ok()
        elif answer.got in (Got.GONE, Got.REFUSED):
            health.delivery_failed()       # blocked, thrown out of the admin chat, or it takes no form of a message


async def _today() -> date:
    return now_local().date()


async def _moved(new_id: int) -> bool:
    """The group became a supergroup: follow it; the owner whose .env still
    names the old one is asked to update it."""
    if await runtime.move_admin_chat(new_id) and runtime.env_chat_outdated():
        try:
            await _bot.send_message(chat_id=runtime.admin_chat_id(), text=(
                t("Группа стала супергруппой — теперь пишу сюда. В .env замени "
                  "TELEGRAM_ADMIN_CHAT_ID на <code>{chat_id}</code>.").format(chat_id=runtime.admin_chat_id())))
        except Exception as e:
            logger.warning("Could not ask to update TELEGRAM_ADMIN_CHAT_ID: %s", type(e).__name__)
    return runtime.admin_chat_id() == str(new_id)       # true as well when another message has just followed it


_bot: Bot | None = None
store: Letters
_noise: Noise
_courier: Courier


def configure(bot: Bot | None):
    """Before anything is sent: a new courier has nothing on its way."""
    global _bot, store, _noise, _courier
    _bot, store = bot, Letters()
    _noise = Noise(store, _today)
    _courier = Courier(AiogramTransport(lambda: _bot, runtime.admin_chat_id, _moved), store, _Desk(), _noise)


configure(None)


# ── Sending ──────────────────────────────────────────────────────────────────

NOT_SENT = Outcome(State.NOBODY)


def what_rings_through_mute() -> str:
    """What passes a /mute — exactly what send() and _Desk.holds() let through."""
    if settings.ring_only_down():
        return t("Если сайт ляжет — всё равно позвоню. Остальное пришлю сводкой, когда тишина закончится.")
    return t("Все 🔴 — сайт лёг или снова открылся, истекает сертификат, открыт .env — придут сразу, со звуком. "
             "Остальное пришлю сводкой, когда тишина закончится. Будить только когда сайт лёг: "
             "⚙️ Настройки → 🔔 Когда писать.")


async def send(text: str, priority: Priority = Priority.NORMAL, *,
               reply_markup=None, site_id: int | None = None, always_ring: bool = False,
               to_helpers: bool = False, helper_text: str | None = None, announces: int | None = None,
               resolves: int | None = None, details: str | None = None, opens: str | None = None,
               closes: str | None = None, asks: bool | None = None, counts: bool = True) -> Outcome:
    """True when the message is taken care of — delivered (then with its
    message_id), queued, kept for a retry, or refused by Telegram for good —
    so `if sent:` works for one-shot flags. False when a pause dropped or
    holds it, there is nobody to write to, or an incident was refused.
    With «будить только когда сайт лёг» on, CRITICAL messages that are not
    marked always_ring are treated as NORMAL.

    to_helpers=True: a CRITICAL message (by its original priority) is also
    copied to the helpers — helper_text instead of text when given — once
    the owner's copy is on its way; a message dropped (no admin, a pause
    without an incident) or held by a pause is not copied either.

    announces=<incident id>: the message opens an incident — on any success
    (delivered, queued, kept for a retry) the incident is marked announced;
    a pause or a maintenance window holds it instead of dropping it.
    resolves=<incident id>: the message says the problem is gone — it passes
    a pause or a window only when the fall itself was announced (a ✅ about a
    fall nobody heard of would ring at night for nothing).

    details=<full text>: text is the short form of a 🟠 alert — the headline
    and what to do (~/BOT_PRINCIPLES.md §3); the full form is kept and
    «ℹ️ Подробнее» under the message opens it in place (handlers.alerts).
    A Brief carries both.

    opens=<key>: the message says a trouble began; closes=<key>: it is over.
    The end of a 🟠 is written into the message about it, without a new one;
    the end of a 🔴 — or of a 🟠 that cannot be edited — is a message
    (~/BOT_PRINCIPLES.md §4). An incident is its own key: announces and
    resolves do the same.

    asks: whether the owner has something to do about it — for the weekly
    «написал 8 раз, действия требовали 3» (lately). By default the icon
    says it: 🔴 and 🟠 do. counts=False: he asked for this message himself."""
    original = priority
    opens = opens or (_incident_key(announces) if announces is not None else None)
    closes = closes or (_incident_key(resolves) if resolves is not None else None)
    if priority is Priority.CRITICAL and settings.ring_only_down() and not always_ring:
        priority = Priority.NORMAL
    text, short = (details, str(text)) if details else (str(text), getattr(text, "short", None))
    if not _courier.desk.ready():
        logger.warning("No admin yet, dropping message: %s", text[:60])
        return NOT_SENT
    if site_id is not None and await maintenance.is_paused(site_id) \
            and not (resolves is not None and await announced_at(resolves)):
        if announces is not None:
            try:
                await _hold(announces, site_id, text, short, reply_markup, original, always_ring, to_helpers,
                            helper_text)
                logger.info("Site %s paused — holding until the silence ends: %s", site_id, text[:60])
            except sqlite3.OperationalError as e:
                health.db_write_failed(e)
                logger.error("Site %s paused and the database refuses the hold — dropped: %s", site_id, text[:60])
        else:
            logger.info("Site %s paused — dropping: %s", site_id, text[:60])
        return NOT_SENT
    # When Telegram is away the letter is already kept for a retry on return: the helpers below may take a while.
    sent = await _courier.send(
        Letter(text, priority, buttons=_json(reply_markup), short=short, opens=opens, asks=asks, counts=counts),
        closes=closes, loud=original is Priority.CRITICAL)
    if sent.state is State.WRITTEN:
        return sent
    if to_helpers and original is Priority.CRITICAL and (announces is None or announces not in _copied):
        # The owner's settings are the owner's: the copy goes through mute
        # and quiet hours, and rings when the owner's would have rung —
        # «будить только когда сайт лёг» makes the recovery silent for both.
        await tell_helpers(helper_text or text, ring=priority is Priority.CRITICAL)
        if sent.state is State.REFUSED:
            copied([announces])
    if announces is not None:
        if sent.state is State.REFUSED:
            refused[announces] = time.monotonic()
            return NOT_SENT             # an incident nobody was told of stays owed (deliver_missed_alerts)
        if sent:
            _copied.discard(announces)
            await _mark_announced(announces)
    return sent


def _incident_key(incident_id: int) -> str:
    return f"inc:{incident_id}"


async def edit(message_id: int, text: str, reply_markup=None) -> bool:
    """Update an alert in place (follow-up re-checks)."""
    return await _courier.edit(message_id, Letter(text, buttons=_json(reply_markup)))


async def send_direct(text: str) -> bool:
    """Straight to the owner with no database on the way (no pause check, no
    quiet queue, no outbox): for «не могу записать в базу» itself. Rings —
    unless the owner asked to be woken only by «сайт лёг»."""
    return await _courier.direct(
        Letter(text, Priority.NORMAL if settings.ring_only_down() else Priority.CRITICAL, counts=False))


async def flush_outbox():
    """Every minute: what Telegram did not take."""
    await _courier.flush_outbox()


async def flush_queue():
    """Every ten minutes: what the silence held back, as one digest."""
    await _courier.flush_queue()


async def open_line(data: str) -> bool | None:
    """«ℹ️ N» of a digest: the message whole, with its buttons, below it.
    None: it is not kept any more; False: Telegram did not take it."""
    letter = await store.shelved(data)
    return await _courier.open(letter) if letter else None


async def lately(days: int) -> Lately:
    """How much the bot wrote by itself — for the weekly report."""
    return await _noise.lately(days)


async def reacted(message_id: int):
    """The owner pressed a button under this message (handlers.common)."""
    try:
        await _noise.reacted(message_id)
    except StoreRefused as e:
        logger.warning("Could not count a press: %s", e)


# ── Pauses and windows postpone, they do not throw away ─────────────────────

HELD = "held:"
_released: set[int] = set()     # held alerts said this process; a refused delete must not repeat them
# Telegram refused the alert for good (the owner blocked the bot, no admin
# chat yet, a text it will never take): the incident stays owed, but the
# next try waits this long — a refusal every minute would only fill the log.
REFUSED_RETRY_SEC = 30 * 60
refused: dict[int, float] = {}  # incident → monotonic time its alert was last refused
_copied: set[int] = set()       # still owed to the owner, and the helpers heard: the next try is not news to them


def refused_lately(incident_id: int) -> bool:
    return time.monotonic() - refused.get(incident_id, -REFUSED_RETRY_SEC) < REFUSED_RETRY_SEC


def copied(incident_ids: list[int | None]):
    """The helpers heard about these, the owner did not. None: an incident the database did not take."""
    _copied.update(i for i in incident_ids if i is not None)


def forget_incidents():
    """Another database: its numbers mean other incidents and other letters."""
    for known in (_released, refused, _copied):
        known.clear()
    store.forget()


async def announced_at(incident_id: int) -> datetime | None:
    """When the owner was told about this incident (delivered, queued or
    kept for a retry); None — never. The one place that reads the mark:
    incidents.alerted_at, which reports.scheduler.deliver_missed_alerts
    uses to re-send what is still owed."""
    return parse_sqlite_utc(await incident_alerted_at(incident_id))


async def _mark_announced(incident_id: int):
    """Best effort: the message is out, a database that refuses the write
    must not turn into «not announced» and a repeat (PLAN-09 watches the disk)."""
    try:
        await mark_incident_alerted(incident_id)
    except sqlite3.OperationalError as e:
        logger.warning("Could not mark incident %s as announced: %s", incident_id, e)


async def _hold(incident_id: int, site_id: int, text: str, short: str | None, reply_markup, priority: Priority,
                always_ring: bool, to_helpers: bool, helper_text: str | None):
    await set_state(f"{HELD}{incident_id}", json.dumps({
        "site_id": site_id, "text": text, "short": short, "markup": _json(reply_markup), "priority": priority.value,
        "always_ring": always_ring, "to_helpers": to_helpers, "helper_text": helper_text,
        "at": datetime.now(UTC).isoformat()}))


async def note_held(incident_id: int, about: tuple[str, str] | None):
    """What the held alert is about, for «📋 Дела» to know once it is said."""
    raw = await get_state(f"{HELD}{incident_id}")
    if raw and about:
        await set_state(f"{HELD}{incident_id}", json.dumps({**json.loads(raw), "about": about}))


async def _forget_held(key: str):
    try:
        await set_state(key, None)
    except sqlite3.OperationalError as e:
        logger.warning("Could not drop %s: %s", key, e)


async def release_held():
    """Every minute: an alert held by a «🔧» pause or a maintenance window
    is said once the silence is over — if its problem is still open. A
    problem that came and went inside the silence is forgotten quietly."""
    held = await get_states_like(HELD)
    if not held:
        return
    open_ids = {inc["id"] for inc in await get_active_incidents()}
    for key, raw in held.items():
        incident_id = int(key.removeprefix(HELD))
        if incident_id in _released:            # said already; only the delete failed
            await _forget_held(key)
            continue
        try:
            item = json.loads(raw)
        except ValueError:
            item = None
        if incident_id not in open_ids or not isinstance(item, dict):
            await _forget_held(key)
            continue
        if refused_lately(incident_id) or await maintenance.is_paused(item["site_id"]):
            continue
        at = parse_iso_utc(item.get("at"))
        note = (t("🔕 Это случилось в {time}, пока про сайт было тихо "
                  "(«🔧 Я чиню» или плановые работы), и до сих пор не прошло:").format(time=to_local(at).strftime("%H:%M"))
                + "\n\n") if at else ""
        helper_text = item.get("helper_text")
        whole, short = note + item["text"], item.get("short")
        sent = await send(Brief(whole, note + short) if short else whole, Priority(item["priority"]),
                          reply_markup=keyboard(item.get("markup")), site_id=item["site_id"],
                          always_ring=item.get("always_ring", False), to_helpers=item.get("to_helpers", False),
                          helper_text=note + helper_text if isinstance(helper_text, str) else None,
                          announces=incident_id, asks=Letter(item["text"]).asking)
        if sent:
            _released.add(incident_id)
            await _forget_held(key)
            if item.get("about"):
                await todo.remember([tuple(item["about"])])


# ── To someone else: the helpers, the owner's private chat ───────────────────

async def send_to(chat_id: str, text: str) -> bool:
    """One line to someone who is not the admin (a helper being removed)."""
    if _bot is None:
        return False
    try:
        await _bot.send_message(chat_id=chat_id, text=text)
        return True
    except Exception as e:
        logger.warning("Could not tell a helper: %s", e)
        return False


HELPER_TIMEOUT = 15      # s: a silent helper must not hold the owner's alert
# At the end: at the start it would replace «🔴 …» in the phone's notification.
HELPER_FOOTER = "\n\n👥 Это копия для помощника: управляет ботом владелец, кнопки — у него."

async def _tell_helper(chat_id: str, text: str, ring: bool):
    try:
        await _bot.send_message(chat_id=chat_id, text=text, disable_notification=not ring,
                                request_timeout=HELPER_TIMEOUT)
    except TelegramBadRequest:
        await _bot.send_message(chat_id=chat_id, text=text, parse_mode=None, disable_notification=not ring,
                                request_timeout=HELPER_TIMEOUT)


async def tell_helpers(text: str, ring: bool = True):
    """The helpers' copy: send() makes it, and so does a message the owner got
    as an EDIT of an earlier one (a group alert that took more sites). Best
    effort, all at once, 15 s each: the owner's copy is the one that is retried."""
    targets = await helpers.helpers()
    if not targets:
        return
    footer = t(HELPER_FOOTER)
    text = clip(text, SAFE_LIMIT - len(footer)) + footer
    results = await asyncio.gather(*(_tell_helper(h["chat_id"], text, ring) for h in targets),
                                   return_exceptions=True)
    for result in results:
        if isinstance(result, Exception):
            logger.warning("A helper did not get the alert: %s", result)


async def send_document_to_owner(document, caption: str) -> str | None:
    """A file only the owner may hold (a copy of the database) goes to the
    owner's private chat — never to a group admin chat, where every member
    would get it. None when sent; otherwise why not, in words for the owner.
    Not through _call(): a private chat never becomes a supergroup."""
    chat_id = runtime.owner_private_chat()
    if _bot is None:
        return t("бот ещё не запущен")
    if not chat_id:
        return t("не знаю твой личный чат со мной: укажи TELEGRAM_ADMIN_USER_ID в настройках сервера")
    try:
        await _bot.send_document(chat_id=chat_id, document=document, caption=caption, disable_notification=True,
                                 reply_markup=with_home(None) if chat_id == runtime.admin_chat_id() else None)
        return None
    except (TelegramForbiddenError, TelegramBadRequest) as e:
        # A bot cannot write first: until the owner opens the private chat
        # Telegram answers 403 «bot can't initiate conversation» or 400 «chat
        # not found» [not verified against the official Bot API text].
        logger.warning("Could not send a file to the owner's private chat: %s", e)
        return t("ты ещё не открывал личный чат со мной — открой его и нажми /start")
    except Exception as e:
        # Not str(e): aiohttp's messages can carry the API address with the bot token.
        logger.error("Failed to send a file to the owner: %r", type(e).__name__)
        return t("Telegram не принял файл (сеть или сбой на его стороне)")
