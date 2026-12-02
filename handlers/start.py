"""/start (public: claims the admin seat on first run; with a helper
invite, makes a helper), /stop for helpers, and /help."""

import logging

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import DEFAULT_TIMEZONE, config
from db.database import get_all_sites, get_state, set_state
from handlers.common import HELPER_NOTE, back_button, bottom, deny, deny_due, refusal
from handlers.filters import in_admin_chat
from handlers.menu import send_main_menu
from handlers.setup import last_steps
from reports.scheduler import reschedule_all
from services import helpers, notifier, railway, runtime, settings
from utils.clock import now_local
from utils.i18n import t
from utils.text import esc

logger = logging.getLogger(__name__)
router = Router(name="start")

# Telegram's clock and ours may differ by a few seconds.
CLAIM_CLOCK_SLACK_SEC = 5
PRIVATE_ONLY = ("Владельцем можно стать только в личном чате со мной: открой его и нажми Start. "
                "Группа для тревог задаётся переменными TELEGRAM_ADMIN_CHAT_ID и TELEGRAM_ADMIN_USER_ID.")
TRY_AGAIN = "Я только что запустился — нажми /start ещё раз."

# Set once the owner has the bottom buttons (main.py announces them otherwise).
BOTTOM_SHOWN = "ui:bottom_keyboard"

HELP = (
    "🐕 TofsDevOps следит за твоими сайтами и пишет, только когда что-то сломалось.\n\n"
    "Что значат значки:\n"
    "🔴 — нужно действие сейчас: сайт не открывается, кто-то сменил настройки домена, сайт закрыли "
    "от поисковиков. Звоню даже ночью и в тишину.\n"
    "🟠 — нужно действие, но не сегодня: например, сертификат скоро закончится. Приходит без звука.\n"
    "✅ — всё в порядке или снова работает.\n"
    "⚠️ — не смог проверить: сам попробую ещё раз.\n"
    "⏳ — жду первой проверки или первой связи.\n"
    "ℹ️ — к сведению: не проблема, делать ничего не нужно.\n"
    "🔧 — ты чинишь сайт («🔧 Я чиню»): проверяю, но не пишу о нём.\n\n"
    "Где что:\n"
    "🏠 Главная (кнопка под полем ввода) — всё на одном экране, по блокам: сайты, почта, боты и "
    "системы (и то, что о себе присылают твои боты). Кнопка блока открывает всё о нём, там же «➕ Добавить».\n"
    "🌐 Сайты → карточка сайта — проверить снова, «🔧 Я чиню», 🔎 Поиск и ИИ, ✉️ Почта, 🛡 Безопасность; "
    "⚙️ Настройки сайта — как часто проверять, фраза на странице, метод и заголовки запроса для API.\n"
    "🤖 Боты и задачи — задачи по расписанию и другие боты, внешний сторож.\n"
    "⚙️ Настройки — 🔔 Когда писать (сводки, звонок, пробная тревога), 🔕 Тишина (помолчать, тихие часы, "
    "плановые работы), 👥 Помощники, 🔌 Подключения (вторая точка, Google, Яндекс, Cloudflare, GitHub, сторож), "
    "🌍 Для посетителей (статус-страница, бейджи), 💾 Копия базы, 🕐 Часовой пояс, 🛠 Тонкие настройки "
    "(интервал проверки, порог «медленно», напоминания, язык — то, что раньше было только в .env).\n\n"
    "Пять видов тишины: «🔧 Я чиню» — один сайт на час, продлить можно сразу под ответом; «🔕 Помолчать…» "
    "(и /mute) — всё, кроме звонящего; «🗓 Плановые работы» — по расписанию; «⏸ Не пересобирать сам» — только "
    "автодействия; «👀 Знаю, не напоминать» — только напоминания об одной проблеме. Всё это — «⚙️ Настройки → 🔕 Тишина».\n\n"
    "Нужно, чтобы я помолчал: /mute 8h — приходят только звонящие: сайт лёг, а при «🔔 Будить: всё "
    "критичное» ещё снова работает, смена настроек домена, сайт закрыт от поисковиков; остальное — когда "
    "тишина кончится. Будить только когда сайт лёг — ⚙️ Настройки → 🔔 Когда писать.\n\n"
    "Команды: /menu — главный экран, /mute 8h — помолчать, /unmute — снова писать обо всём, /help — эта справка."
)

# Set once the owner has seen «Как я работаю» (/start or the first site) and
# once the «last steps» after the first thing under watch were offered.
RULES_SHOWN = "ui:rules_shown"
LAST_STEPS_SHOWN = "ui:last_steps_shown"
BOTTOM_NOTE = "Главные кнопки — под полем ввода: 🏠 Главная, 📖 Что я умею и ❓ Значки."


def rules_of_the_game() -> str:
    """One message that removes the novice's main fear: «will it spam me?»"""
    quiet = settings.quiet_hours()
    quiet_line = (t("Ночью с {start}:00 до {end}:00 не бужу — некритичное подожду до утра.")
                  .format(start=quiet[0], end=quiet[1])
                  if quiet else t("Тихих часов нет — можно включить в ⚙️ Настройках."))
    return (t("Как я работаю:") + "\n"
            + t("• Проверяю каждый сайт каждые {minutes} мин.").format(minutes=settings.check_interval_minutes()) + "\n"
            + t("• Пишу только если что-то сломалось, и сразу говорю, что делать.") + "\n"
            + t("• Каждое утро в {hour}:00 одно короткое «всё в порядке».").format(hour=settings.morning_hour()) + "\n"
            f"• {quiet_line}\n"
            f"• {_down_line()}\n"
            # Moscow by default (UTC with BOT_LANG=en): an owner elsewhere would get «9:00» at night otherwise.
            + t("• Время — по поясу {zone}: у меня сейчас {now}. Если у тебя другое — ⚙️ Настройки → 🕐 Часовой пояс.")
            .format(zone=esc(settings.timezone()), now=f"{now_local():%H:%M}"))


def tz_button() -> InlineKeyboardMarkup:
    """Under «Как я работаю» after /start: the timezone screen (handlers.settings)."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("🕐 Сменить часовой пояс"), callback_data="menu_tz")]])


def _down_line() -> str:
    """What the escalation really does (reports.scheduler.run_escalation_watch):
    reminders at a growing pause, none at all with 0 repeats."""
    repeat = settings.escalation_repeat_min()
    return (t("Если сайт лёг, напишу в любое время")
            + (t(" и напомню через {repeat} мин, потом всё реже (не чаще раза в 4 ч), пока не поднимется.")
               .format(repeat=repeat) if repeat else "."))


_HELPER_ANSWERS = {
    "ok": "✅ Готово: теперь, если сайт ляжет, я позвоню и тебе — и напишу, когда он снова заработает. "
          "Больше ничего присылать не буду, управляет ботом владелец. Перестать — /stop.",
    "already": "Ты уже помощник — «сайт лёг» и «снова работает» приходят и тебе. Перестать — /stop.",
    "full": "У владельца уже три помощника — больше нельзя. Попроси его убрать кого-нибудь.",
    "invalid": "Ссылка не сработала: она одноразовая и живёт сутки. Попроси у владельца новую.",
}


@router.message(CommandStart(deep_link=True, magic=F.args.startswith(helpers.PAYLOAD_PREFIX)))
async def cmd_start_helper(message: Message, command: CommandObject, state: FSMContext):
    """An invite link from «⚙️ Настройки → 👥 Помощники». Never claims the
    admin seat, whatever happens."""
    await state.clear()
    if runtime.is_admin(message.from_user.id if message.from_user else None):
        await message.answer(t("Это приглашение для помощника — перешли ссылку тому, кто подстрахует тебя."))
        return
    if message.chat.type != "private":
        await message.answer(t("Открой эту ссылку в личном чате со мной."))
        return
    name = message.from_user.full_name if message.from_user else ""
    result = await helpers.accept(command.args[len(helpers.PAYLOAD_PREFIX):], message.chat.id, name)
    if result in ("invalid", "full") and not deny_due(message.from_user.id if message.from_user else message.chat.id):
        return          # a stranger replaying a dead link hears it once in DENY_EVERY_S, like any refusal (SEC-014)
    await message.answer(t(_HELPER_ANSWERS[result]))
    if result == "ok":
        await notifier.send(t("👥 {name} теперь получает «сайт лёг» и «снова работает». "
                              "Убрать — ⚙️ Настройки → 👥 Помощники.").format(name=esc(name)))


@router.message(F.migrate_from_chat_id)
async def on_group_upgraded(message: Message):
    """Telegram turned the admin group into a supergroup: follow it at once,
    not at the next alert — commands from the new chat count from now on."""
    if str(message.migrate_from_chat_id) == runtime.admin_chat_id():
        await runtime.move_admin_chat(message.chat.id)
        if runtime.env_chat_outdated():
            await message.answer(t("Группа стала супергруппой — теперь пишу сюда. В .env замени "
                                   "TELEGRAM_ADMIN_CHAT_ID на <code>{chat_id}</code>.").format(chat_id=message.chat.id))


@router.message(Command("stop"))
async def cmd_stop(message: Message):
    if runtime.is_admin(message.from_user.id if message.from_user else None):
        await message.answer(t("Ты владелец. Чтобы я помолчал — /mute 8h.") + f" {notifier.what_rings_through_mute()}")
        return
    gone = await helpers.remove(message.chat.id)
    if not gone:
        await deny(message)
        return
    await message.answer(t("Больше не присылаю тревоги. Вернуться можно по новой ссылке от владельца."))
    await notifier.send(t("👥 {name} больше не получает «сайт лёг» и «снова работает».").format(name=esc(gone["name"])))


def _claim_refusal(message: Message) -> str | None:
    """Why this /start may not take the free admin seat, or None."""
    user = message.from_user
    if message.chat.type != "private" or message.sender_chat is not None or user.is_bot:
        return PRIVATE_ONLY
    age = runtime.STARTED_AT - message.date.timestamp()
    if age > CLAIM_CLOCK_SLACK_SEC:
        # Queued while the bot was down: the owner may not even know the seat is free.
        logger.warning("Ignoring a /start sent %.0f s before this process started — if this "
                       "repeats, check the server clock", age)
        return TRY_AGAIN
    return None


async def adopt_owner_language(code: str | None) -> bool:
    """The seat was just taken and nobody chose a language — neither BOT_LANG
    nor the chat: the owner's Telegram decides. Russian stays Russian, any
    other language becomes English, and the default time zone follows it
    (UTC) unless TIMEZONE or the chat set one. True when the bot switched."""
    if config.lang_from_env or not settings.text_from_env("lang"):
        return False
    if not code or code.lower().split("-")[0] == "ru":
        return False
    await settings.set_lang("en")
    if not config.timezone_from_env and settings.timezone() == config.timezone:
        await settings.set_timezone(DEFAULT_TIMEZONE["en"])
        reschedule_all()
    return True


def lang_button() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗣 Русский / English", callback_data="tune:lang")]])


async def offer_last_steps(message: Message):
    """«Ещё два шага…» (the test alert, the watchdog) once, as soon as
    something is under watch — whichever way it got there: typed in, seeded
    from SITES, restored from a copy, a task."""
    if await get_state(LAST_STEPS_SHOWN) or not (await get_all_sites() or settings.heartbeat_jobs()):
        return
    steps = await last_steps()
    if steps:
        await message.answer(steps[0], reply_markup=steps[1])
    await set_state(LAST_STEPS_SHOWN, "1")


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    """The /start that takes the seat gets the greeting and «Как я
    работаю»; every later /start is the main screen (and the bottom
    buttons, once) — not the welcome speech again."""
    await state.clear()  # /start always aborts any pending input flow
    claimed = adopted = False
    if not runtime.has_admin() and message.from_user:
        refusal_text = _claim_refusal(message)
        if refusal_text:
            await message.answer(t(refusal_text))
            return
        claimed = await runtime.claim(message.chat.id, message.from_user.id)
        if claimed:
            adopted = await adopt_owner_language(getattr(message.from_user, "language_code", None))
            await railway.note_claim()   # the trial clock: the day-25 reminder counts from here
            await message.answer(t("🔑 Ты стал администратором этого бота — все отчёты "
                                   "и тревоги будут приходить сюда."))
            if runtime.db_on_persistent_disk() is False:   # now, before the first site is typed in
                await message.answer(t(runtime.NO_VOLUME))
    if not in_admin_chat(message):
        await deny(message, HELPER_NOTE if await helpers.is_helper(message.chat.id) else refusal(message))
        return
    if claimed:
        await message.answer(
            t("👋 Привет! Я TofsDevOps — слежу за твоими сайтами, чтобы тебе не пришлось.\n"
              "Всё под рукой — кнопки под полем ввода: 🏠 Главная, 📖 Что я умею и ❓ Значки.\n\n"
              "Назван в честь Тофса — ирландского терьера, который принимает "
              "аптайм близко к сердцу."),
            reply_markup=bottom())
        await set_state(BOTTOM_SHOWN, "1")   # nothing left for main.py to announce
        await message.answer(rules_of_the_game(), reply_markup=tz_button())
        await set_state(RULES_SHOWN, "1")
        if adopted:
            await message.answer(t("🗣 Говорю по-английски, как твой Telegram. Русский — кнопка ниже."),
                                 reply_markup=lang_button())
    elif not await get_state(BOTTOM_SHOWN):
        await message.answer(t(BOTTOM_NOTE), reply_markup=bottom())
        await set_state(BOTTOM_SHOWN, "1")
    await send_main_menu(message)
    await offer_last_steps(message)


@router.message(Command("help"))
async def cmd_help(message: Message):
    if not in_admin_chat(message):
        await deny(message, HELPER_NOTE if await helpers.is_helper(message.chat.id) else refusal(message))
        return
    await message.answer(t(HELP), reply_markup=back_button())
