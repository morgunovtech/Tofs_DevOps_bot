"""Shared UI helpers: rendering a screen to either a message or a callback,
keyboards, the running progress bar, the error handler and the ⛔ router."""

import asyncio
import contextlib
import logging
import time

from aiogram import BaseMiddleware, F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest, TelegramRetryAfter
from aiogram.filters import StateFilter
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    ErrorEvent,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    Message,
)

from db.database import get_site
from handlers.filters import AdminFilter
from services import helpers, notifier, runtime
from utils import validate
from utils.i18n import t
from utils.text import clip

logger = logging.getLogger(__name__)

DENIED = "⛔ Доступ только для администратора."
HELPER_NOTE = ("👥 Ты помощник: я присылаю тебе только «сайт лёг» и «снова работает», управляет ботом "
               "владелец. Перестать — /stop.")
ELSEWHERE = ("Здесь я не управляюсь: пиши мне в наш личный чат "
             "(или в группу из TELEGRAM_ADMIN_CHAT_ID).")
NO_OWNER = ("Мной сейчас никто не может управлять: в .env задан TELEGRAM_ADMIN_CHAT_ID группы, "
            "но не задан TELEGRAM_ADMIN_USER_ID. Впиши туда свой числовой id (его покажет @userinfobot) "
            "и перезапусти бота.")
# The heartbeat address is a password: whoever has it can mark in for any task.
HEARTBEAT_SECRET_NOTE = ("🔐 Этот адрес — как пароль: кто его знает, может выходить на связь вместо "
                         "задачи. Не публикуй его и не клади в файлы репозитория.")
NOT_DELETED = ("⚠️ Не смог удалить твоё сообщение с ключом — удали его сам. "
               "В группе для этого мне нужно право администратора «Удаление сообщений».")


async def forget_secret(message: Message) -> bool:
    """A token, key, password or hook URL must not stay in the chat history.
    Called first, before the input is checked: a mistyped secret is still a
    secret. When Telegram refuses (a group where the bot is not an admin),
    the owner is told — silence would leave the key on view."""
    try:
        await message.delete()
        return True
    except TelegramAPIError as e:
        logger.warning("Could not delete a message with a secret: %s", type(e).__name__)
        try:
            await message.answer(t(NOT_DELETED))
        except TelegramAPIError:
            pass
        return False

# The two doors of Telegram's ☰ menu (handlers.start.publish_commands).
# Nothing sits under the input field: every button is inside a message.
HOME, HOW = "🏠 Главная", "📖 Как я работаю"

MAX_SITES = 20
# One word for one thing on every screen: the way home, a check again, a
# way out of a step (UX-051).
RECHECK, CANCEL = "🔄 Проверить снова", "✖️ Отмена"
STALE_BUTTON = "Кнопка устарела — открой «🏠 Главная» в ☰ Меню"
NOT_UNDERSTOOD = "Не понял. Всё — кнопками на главном экране."


def mark(on: bool, text: str) -> str:
    """✅ before the value that is current — every row says what is chosen."""
    return f"✅ {text}" if on else text


def back_button(text: str = HOME, callback: str = "menu_main") -> InlineKeyboardMarkup:
    """One button back; the label is translated here, so a caller passes its Russian source."""
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(text), callback_data=callback)]])


def cancel_kb(back: str = "menu_main") -> InlineKeyboardMarkup:
    """«✖️ Отмена» under an input step; back — the callback of the screen
    the step was opened from, which «Отмена» draws again (handlers.menu)."""
    data = "fsm_cancel" if back == "menu_main" else f"fsm_cancel:{back}"
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(CANCEL), callback_data=data)]])


# ── Where a connection wizard was opened from ────────────────────────────────
# «🔌 Подключения» by default; «📖 Что можно подключить» sets the door
# (handlers.about, about:go:…) and the «←» at the end of every wizard —
# and «✖️ Отмена» under its steps — leads back there. One owner and one
# chat, so a module variable is enough: a restart forgets it, and the
# wizard then leads to «🔌 Подключения» — never wrong, only one tap longer.
WIZARD_DOORS = {"": ("← К подключениям", "setup:check"), "about": ("← Что можно подключить", "about:modules")}
_wizard_door = ""
# The buttons that keep the door: a wizard's own (setup:…), «✖️ Отмена»
# inside it and the door itself. Any other tap leaves the wizard.
WIZARD_KEEP = ("setup:", "fsm_cancel:setup:", "about:go:")


def set_wizard_door(door: str) -> None:
    global _wizard_door
    _wizard_door = door if door in WIZARD_DOORS else ""


def wizard_door() -> str:
    return _wizard_door


def wizard_back() -> tuple[str, str]:
    """(Russian label, callback) of the way out of a connection wizard —
    the label is a t() key, translated where the button is drawn."""
    return WIZARD_DOORS[_wizard_door]


class ForgetWizardDoor(BaseMiddleware):
    """A tap outside a wizard (the checklist, a settings screen, the main
    screen) closes the door opened from «📖»: the next wizard, wherever it
    is opened from, leads back to «🔌 Подключения» again unless «📖» opens it."""

    async def __call__(self, handler, event, data):
        if not (event.data or "").startswith(WIZARD_KEEP):
            set_wizard_door("")
        return await handler(event, data)


class CountPress(BaseMiddleware):
    """A press under a message the bot sent by itself says the message was of
    use (services.notifier.lately); «🏠 Главная» says nothing about it. A
    screen is not in that count: no match. When the messages go to a group,
    the owner's private chat has numbers of its own."""

    async def __call__(self, handler, event, data):
        if (event.message is not None and event.data != notifier.HOME_NEW
                and str(event.message.chat.id) == str(runtime.admin_chat_id())):
            await notifier.reacted(event.message.message_id)
        return await handler(event, data)


class DropInputOnNavigation(BaseMiddleware):
    """Any button but the step's own ones ends a pending input step: a
    forgotten «пришли токен» must not swallow the next text or file. KEEP
    lists the prefixes of buttons that live inside a step (checked against
    the wizards of planned work and tasks, and the step buttons of the
    phrase form); a new button inside a step goes here. The pending
    restore file (handlers.sites) is kept without a state and is not touched."""
    KEEP = ("fsm_cancel", "hbint:", "sskwf:", "billf:")

    async def __call__(self, handler, event, data):
        state = data.get("state")
        if state is not None and await state.get_state() and not (event.data or "").startswith(self.KEEP):
            await state.clear()
        return await handler(event, data)


async def render(target: Message | CallbackQuery, text: str,
                 kb: InlineKeyboardMarkup | None = None, picture: str | None = None) -> None:
    """Show a screen: edit in place for a button tap, send for a command.
    A re-render with identical content ("message is not modified") is not
    an error — the screen is already right. picture: an image address that
    Telegram draws above the text (link previews are off everywhere else)."""
    text = clip(text)
    # is_disabled=False must be said: aiogram fills an unset field from the
    # bot-wide default, and that default switches every preview off.
    extra = {"link_preview_options": LinkPreviewOptions(is_disabled=False, url=picture, prefer_large_media=True,
                                                         show_above_text=True)} if picture else {}
    editable = getattr(target, "message", None)   # CallbackQuery → its message
    if editable is not None and not hasattr(editable, "edit_text"):
        # InaccessibleMessage (too old to edit): answer below instead.
        await _waiting_out_flood(lambda: editable.answer(text, reply_markup=kb, **extra))
    elif editable is not None:
        try:
            await _waiting_out_flood(lambda: editable.edit_text(text, reply_markup=kb, **extra))
        except TelegramBadRequest as e:
            if "not modified" not in str(e):
                raise
    else:
        await _waiting_out_flood(lambda: target.answer(text, reply_markup=kb, **extra))


def on_alert(call: CallbackQuery) -> bool:
    """The button lives on an alert or a digest: «:a» in its data or — on
    alerts from before the marker — a neighbouring «ℹ️ Что делать»
    (inc_explain:…:a) or an act: button. Such a screen must not replace
    the alert text."""
    if (call.data or "").endswith(":a"):
        return True
    markup = getattr(call.message, "reply_markup", None)
    datas = [b.callback_data or "" for row in (markup.inline_keyboard if markup else []) for b in row]
    return any(d.startswith("act:") or (d.startswith("inc_explain:") and d.endswith(":a")) for d in datas)


async def show(call: CallbackQuery, text: str, kb: InlineKeyboardMarkup | None = None) -> None:
    """A screen from a button: below the message when the button sits on an
    alert (the alert and its buttons stay), in place everywhere else."""
    if on_alert(call) and call.message is not None:
        await _waiting_out_flood(lambda: call.message.answer(clip(text), reply_markup=kb))
    else:
        await render(call, text, kb)


# A screen waits out Telegram's flood control (429) when the wait is short;
# a longer one goes to on_handler_error, which says so instead of «устарело».
SCREEN_FLOOD_WAIT_SEC = 5


async def _waiting_out_flood(send):
    try:
        return await send()
    except TelegramRetryAfter as e:
        if e.retry_after > SCREEN_FLOOD_WAIT_SEC:
            raise
        await asyncio.sleep(e.retry_after)
        return await send()


STALE_TAP = ("⌛ Это нажатие пришло, пока я был выключен или перезапускался, — ничего не сделал. "
             "Если это ещё нужно, нажми кнопку снова.")


async def ack(call: CallbackQuery, text: str | None = None, show_alert: bool = False) -> bool:
    """Answer a button tap. False when Telegram says the tap is too old to
    answer ('query is too old') — it was pressed while the bot was down and
    came from the queue after a restart. A screen may still render then, but
    a handler that changes something (a rebuild, a purge, deleting, a new
    secret) must call ack FIRST and do nothing on False (reply STALE_TAP)."""
    try:
        await call.answer(text, show_alert=show_alert)
    except TelegramBadRequest as e:
        if "query is too old" not in str(e) and "query ID is invalid" not in str(e):
            raise
        return False
    return True


def cb_args(call: CallbackQuery, n: int) -> list[str] | None:
    """Split 'prefix:a:b' into exactly n parts after the prefix, else None."""
    parts = (call.data or "").split(":")
    return parts[1:] if len(parts) == n + 1 else None


def cb_int(arg: str | None, lo: int = 0, hi: int = 10**12) -> int | None:
    """A number out of callback_data, or None. ASCII digits only: «²».isdigit()
    is True and int(«²») raises — an error screen for a tap the owner made."""
    return validate.int_in(arg, lo, hi) if isinstance(arg, str) else None


async def site_by_cb(arg: str | None) -> dict | None:
    """Resolve a callback site id back to an active site row."""
    site_id = cb_int(arg)
    if site_id is None:
        return None
    site = await get_site(site_id)
    return site if site and site["active"] else None


async def with_running_bar(message: Message, base_text: str, coro, tick: float = 4.0):
    """Await a long coroutine while a runner segment (▰▱▱ → ▱▰▱ → ▱▱▰)
    metronomes on the status message. A frame that cannot be drawn — a
    message too old to edit, flood control, the network — never cancels
    the check: the animation is decoration. The task is cancelled only if
    the caller itself is, so nothing is left running as an orphan."""
    task = asyncio.ensure_future(coro)
    frames = ("▰▱▱", "▱▰▱", "▱▱▰", "▱▰▱")
    can_edit = hasattr(message, "edit_text")   # not an InaccessibleMessage
    i = 0
    try:
        while True:
            try:
                return await asyncio.wait_for(asyncio.shield(task), timeout=tick)
            except TimeoutError:
                if task.done():   # a TimeoutError from INSIDE the task
                    return task.result()
                i += 1
                if can_edit:
                    with contextlib.suppress(TelegramAPIError):
                        await message.edit_text(f"{frames[i % len(frames)]} {base_text}")
    except BaseException:
        if not task.done():
            task.cancel()
        raise


# ── Errors ───────────────────────────────────────────────────────────────────
# Registered on the ROOT router (handlers/__init__.py): aiogram looks for
# error handlers in the failing handler's router and its parents, never in
# sibling routers.

async def on_handler_error(event: ErrorEvent):
    """Catch-all so a failed check (lookup timeout etc.) doesn't leave the
    menu stuck on a '▱▱▱ …' message with no keyboard and no way back."""
    update = event.update
    call = update.callback_query if update else None
    if isinstance(event.exception, TelegramRetryAfter):
        # Flood control on this chat (e.g. a storm of alerts): nothing is
        # broken, and any message to the chat would get the same 429.
        logger.warning("Telegram flood control: a screen waits %s s", event.exception.retry_after)
        if call:
            try:
                await call.answer(t("Telegram просит подождать {sec} с — нажми ещё раз чуть позже")
                                  .format(sec=event.exception.retry_after), show_alert=True)
            except TelegramAPIError:
                pass   # the tap was already answered: there is nothing else to say it with
        return True
    if "message is not modified" in str(event.exception):
        if call:
            try:
                await call.answer()
            except TelegramAPIError:
                pass   # the tap was already answered or is too old
        return True
    logger.exception("Handler error: %s", event.exception)
    try:
        data = (call.data or "") if call else ""
        if call and (data.startswith(("act:", "home:", "hb_how:", "hb_rm:", "hb_rm_ok:")) or data.endswith(":a")):
            # Buttons that live ON alert messages and digests — never
            # overwrite that text with an error screen; reply separately.
            await call.message.answer(t("❌ Действие не удалось. Попробуй ещё раз чуть позже."))
        elif call and call.message:
            # «во время проверки» only where a check was running: a screen
            # that failed to draw was not checking anything.
            checking = data.startswith("check_") or data.endswith("_live") or data == "setup:check" \
                or data.split(":")[0].endswith("_live")
            await call.message.edit_text(
                t("❌ Что-то пошло не так во время проверки.\nПопробуй ещё раз чуть позже.") if checking
                else t("❌ Не получилось открыть экран. Попробуй ещё раз чуть позже."),
                reply_markup=back_button())
        elif update and update.message:
            await update.message.answer(t("❌ Что-то пошло не так. Попробуй ещё раз чуть позже."))
        if call:
            # The handler died before its own ack: the button would spin until
            # Telegram's timeout. Answering a second time is harmless.
            with contextlib.suppress(Exception):
                await call.answer()
    except Exception:
        if call:  # message too old to edit (48h+) — at least acknowledge the tap
            try:
                await call.answer(t(STALE_BUTTON), show_alert=True)
            except TelegramAPIError:
                pass   # the tap is too old to answer as well
    return True


# ── Stale buttons ────────────────────────────────────────────────────────────

stale_router = Router(name="stale")


@stale_router.callback_query()
async def stale_callback(call: CallbackQuery):
    """A button no handler knows any more (an old alert, a removed feature):
    say so instead of leaving the spinner hanging."""
    await ack(call, t(STALE_BUTTON), show_alert=True)


@stale_router.message(StateFilter(None), F.chat.type == "private")
async def unknown_message(message: Message):
    """Text from the admin outside any input step (a key-like one is taken
    by handlers.setup before this): say where the buttons are, not nothing.
    In the admin group a word under an alert («смотрю») gets no answer."""
    await message.answer(t(NOT_UNDERSTOOD), reply_markup=back_button())


# ── Non-admins ───────────────────────────────────────────────────────────────

deny_router = Router(name="deny")


def _admin_elsewhere(event: Message | CallbackQuery) -> bool:
    """The real admin, but in a chat that is not ours."""
    user = event.from_user
    on_behalf = not isinstance(event, CallbackQuery) and event.sender_chat is not None
    return bool(user and not user.is_bot and not on_behalf and runtime.is_admin(user.id))


def refusal(message: Message) -> str:
    """Why this message gets no screen: the owner is misconfigured, the admin
    is in a foreign chat, or it is simply not the admin."""
    if runtime.nobody_steers() and str(message.chat.id) == runtime.admin_chat_id():
        return NO_OWNER
    return ELSEWHERE if _admin_elsewhere(message) else DENIED


# A stranger hears «⛔» once in DENY_EVERY_S, not for every message: a flood
# of strangers' messages must not take the connection pool from the alerts
# (SEC-014). In memory — a restart forgives, that is fine.
DENY_EVERY_S = 600
_denied: dict[int, float] = {}


def deny_due(who: int) -> bool:
    """True when this person may hear the refusal now (and is marked as told)."""
    now = time.monotonic()
    if now - _denied.get(who, -DENY_EVERY_S) < DENY_EVERY_S:
        return False
    if len(_denied) >= 1000:
        _denied.clear()
    _denied[who] = now
    return True


async def deny(message: Message, text: str = DENIED) -> None:
    """The refusal (or a helper's own note) — at most once in DENY_EVERY_S
    per person, and never into a foreign group (a bot that answers every
    stranger there is a toy for them). The owner's own mistakes — a foreign
    chat, a missing TELEGRAM_ADMIN_USER_ID — are answered every time: the
    limit is for strangers and helpers, who may be many. Each refusal that
    is said goes to the log, no more."""
    who = message.from_user.id if message.from_user else message.chat.id
    if (message.chat.type != "private" and str(message.chat.id) != str(runtime.admin_chat_id())
            and not _admin_elsewhere(message)):
        return
    if text in (ELSEWHERE, NO_OWNER):
        await message.answer(t(text))
        return
    if deny_due(who):
        logger.info("Refused a stranger: not the admin, not a helper")
        await message.answer(t(text))


@deny_router.message(F.text.startswith("/"), ~AdminFilter())
async def deny_command(message: Message):
    if await helpers.is_helper(message.chat.id):
        await deny(message, HELPER_NOTE)
        return
    await deny(message, refusal(message))


@deny_router.callback_query(~AdminFilter())
async def deny_callback(call: CallbackQuery):
    who = call.from_user.id if call.from_user else 0
    text = t(ELSEWHERE) if _admin_elsewhere(call) else t("⛔ Доступ запрещён")
    await ack(call, text if deny_due(who) else None, show_alert=True)


# ── FSM storage ──────────────────────────────────────────────────────────────

class LeanMemoryStorage(MemoryStorage):
    """MemoryStorage creates a record for every key it is asked about —
    every stranger who writes once leaves an entry for ever (STAB-016).
    This one reads without creating and drops a record that became empty."""

    async def get_state(self, key):
        rec = self.storage.get(key)
        return rec.state if rec else None

    async def get_data(self, key):
        rec = self.storage.get(key)
        return rec.data.copy() if rec else {}

    async def get_value(self, storage_key, dict_key, default=None):
        rec = self.storage.get(storage_key)
        return rec.data.get(dict_key, default) if rec else default

    async def set_state(self, key, state=None):
        await super().set_state(key, state)
        self._drop_if_empty(key)

    async def set_data(self, key, data):
        await super().set_data(key, data)
        self._drop_if_empty(key)

    def _drop_if_empty(self, key):
        rec = self.storage.get(key)
        if rec is not None and rec.state is None and not rec.data:
            del self.storage[key]
