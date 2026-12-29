"""«📖 Как я работаю» (☰ → /how): when the bot writes, where things are and
what the icons mean — and every optional connection with what it gives and
who needs it, so the owner decides what is worth connecting."""

from dataclasses import dataclass

from aiogram import Bot, Dispatcher, F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Update

from config import config
from handlers.common import ack, render, set_wizard_door
from services import bing, crux, docker_api, github, gsc, heartbeats, integrations, settings, yandex_webmaster
from utils.i18n import t

router = Router(name="about")


def _morning_line() -> str:
    return (t("🌅 Каждое утро — сводка по всем сайтам.") if settings.digest_full()
            else t("🌅 Утром — только если появилось новое, о чём я ещё не писал."))


def _red_line() -> str:
    return (t("🔴 Сломалось — сразу. Со звуком, даже ночью, — только когда сайт не открывается: так ты выбрал в настройках.")
            if settings.ring_only_down()
            else t("🔴 Сломалось — сразу и со звуком, даже ночью: сайт не открывается, сменили настройки домена, сайт закрыт от поиска."))


def how_text() -> str:
    """«📖 Как я работаю»: when the bot writes, where things are, what it
    watches, the ways to silence it and the icons — one message."""
    return "\n".join([
        t("<b>📖 Как я работаю</b>"), "",
        t("Пока всё в порядке — молчу. Посмотреть можно в любой момент: 🏠 Главная."), "",
        t("<b>Когда пишу сам</b>"),
        _red_line(),
        t("🟠 Нужно твоё действие — один раз и без звука. Дальше оно ждёт в «📋 Дела»; о сроках напомню ещё раз ближе к дате."),
        t("✅ Заработало — если писал, что сломалось: после 🔴 новым сообщением, после 🟠 — в том же, без звука."),
        _morning_line(),
        t("📊 По воскресеньям — итоги недели одним сообщением."), "",
        t("<b>Где что</b>"),
        t("📋 Дела — всё, что ждёт тебя. У каждого — «Сделал», «Напомнить позже», «Не надо»."),
        t("🌐 Сайты — открываются ли, видны ли в поиске, сертификат, домен, почта, защита."),
        t("🤖 Боты — на связи ли боты и задачи по расписанию; «➕ Бот или задача» добавит ещё."),
        t("🖥 Машины — серверы и компьютеры: работают ли и закрыты ли снаружи."),
        t("💾 Копии — каждая резервная копия: где и когда сделана."),
        t("📅 Сроки — оплаты, подписки, домены, сертификаты, токены, ближайшие сверху. «🔔 О чём напоминать» — выключить "
          "напоминания об оплате."),
        t("⚙️ Настройки — когда писать, тишина, помощники, подключения, язык."), "",
        t("<b>Как меня приглушить</b>"),
        t("🔕 Помолчать — на время, кроме того, что звонит. 🔧 Я чиню — один сайт на час. 🗓 Плановые работы — по "
          "расписанию. 👀 Не напоминать — об одной поломке. ⏸ Не пересобирать сам — ничего не чиню сам."),
        t("Звонить, только когда сайт лёг, — ⚙️ Настройки → 🔔 Когда писать."), "",
        t("<b>Значки</b>"),
        t("🔴 действуй сейчас · 🟠 действуй, но не срочно · ✅ в порядке · ⚠️ не смог проверить, попробую ещё · "
          "⏳ жду первой проверки · 🔧 ты чинишь, молчу · 🔕 напоминания выключены · 💤 отложено · ℹ️ к сведению"),
    ])


def how_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("🔌 Что можно подключить"), callback_data="about:modules")],
        [InlineKeyboardButton(text=t("🏠 Главная"), callback_data="menu_main")]])


@dataclass(frozen=True)
class Module:
    title: str
    gives: str          # what it gives
    who: str            # who needs it — «подключать ли»
    button: tuple[str, str]


# Russian, like every constant: modules_page() translates each field as it draws it.
MODULES = (
    ("second_opinion", Module(
        "🌐 Вторая точка",
        "перед тревогой «сайт лёг» перепроверю с серверов check-host.net в других странах; по желанию — "
        "скорость из страны твоей аудитории",
        "почти всем: меньше ложных тревог. Бесплатный сервис check-host.net, ему уходят адреса сайтов",
        ("🌐 Вторая точка", "setup:so"))),
    ("watchdog", Module(
        "🛡 Внешний сторож",
        "healthchecks.io напишет тебе, если перестану работать я сам",
        "всем: иначе моё молчание может значить, что я упал. Бесплатно",
        ("🛡 Сторож", "setup:watchdog"))),
    ("gsc", Module(
        "🔎 Google Search Console",
        "в тот же день скажу, если главная выпала из поиска Google; клики и показы — в отчёте за неделю",
        "если клиенты приходят из поиска Google",
        ("🔎 Search Console", "setup:gsc"))),
    ("yandex", Module(
        "🔎 Яндекс.Вебмастер",
        "сколько страниц в поиске Яндекса, ИКС и проблемы, которые видит Яндекс",
        "если твоя аудитория ищет через Яндекс",
        ("🔎 Вебмастер", "setup:yx"))),
    ("crux", Module(
        "⚡ Скорость у посетителей",
        "сколько реальные посетители в Chrome ждут твой сайт — по данным Google; станет медленно — скажу",
        "если у сайта заметный трафик: о небольших сайтах Google данных не собирает",
        ("⚡ Скорость", "setup:crux"))),
    ("cloudflare", Module(
        "☁️ Cloudflare и хостинг",
        "кнопки «передеплой» и «сброс кэша» прямо в тревоге, упавший сайт перезапущу сам; позвоню, если в аккаунте удалили запись DNS, сменили SSL или вошли из новой сети, и найду опубликованное без присмотра",
        "если сайт на Cloudflare или у хостинга есть deploy hook",
        ("☁️ Cloudflare", "setup:cf"))),
    ("github", Module(
        "🐙 GitHub",
        "по воскресеньям — уязвимые пакеты в твоих репозиториях и репозитории, которые пропали",
        "если код сайтов лежит на GitHub",
        ("🐙 GitHub", "setup:gh"))),
    ("bing", Module(
        "🔎 Bing Webmaster",
        "сколько страниц в индексе Bing, ошибки обхода и карта сайта",
        "если важно, чтобы сайт находили ChatGPT и Copilot: они ищут по индексу Bing",
        ("🔎 Bing", "setup:bing"))),
    ("heartbeats", Module(
        "🤖 Боты",
        "скажу, если бэкап, рассылка или другой бот молча перестанет работать",
        "если у тебя есть задачи по расписанию или другие боты",
        ("➕ Бот или задача", "hb_add"))),
    ("docker", Module(
        "🐳 Docker на хосте",
        "упавшие контейнеры перезапущу сам; очистка диска — по желанию",
        "если бот стоит на твоём сервере рядом с сайтами",
        ("🐳 Docker", "setup:docker"))),
    ("status_page", Module(
        "🌐 Статус-страница",
        "публичная страница «всё работает» с аптаймом и бейджи для README",
        "если хочешь показывать клиентам или команде, что всё в порядке",
        ("🌐 Статус-страница", "setup:sp_on"))),
)


async def _connected() -> dict[str, bool]:
    """What is connected — the cheap way, without asking any API."""
    return {
        "second_opinion": integrations.second_opinion_enabled(),
        "watchdog": await heartbeats.watchdog() is not None,
        "gsc": gsc.available(),
        "yandex": yandex_webmaster.available(),
        "crux": crux.available(),
        "cloudflare": bool(integrations.deploy_hooks() or integrations.cf_purge_configured()),
        "github": github.available(),
        "status_page": settings.status_page_enabled(),
        "bing": bing.available(),
        "heartbeats": bool(settings.heartbeat_jobs()),
        "docker": docker_api.docker_available(),
    }


async def modules_page(from_setup: bool = False) -> tuple[str, InlineKeyboardMarkup]:
    """The one list of what can be connected: «📖 Как я работаю» opens it, and
    so does «➕ Подключить ещё» on «🔌 Подключения» (from_setup: the way back
    and the wizards' «←» lead there)."""
    on = await _connected()
    # Connected, but its key is refused (🟠) or it has not answered for a day (⚠️).
    health = {key: await integrations.health(key) for key in ("gsc", "yandex", "crux", "github", "bing") if on.get(key)}
    silent = {key: h.get("refused") for key, h in health.items() if integrations.is_broken(h)}
    lines = [t("🔌 <b>Что можно подключить</b> — всё необязательно, я работаю и без этого."),
             t("<i>Что даёт → кому нужно</i>")]
    off = []
    for key, m in MODULES:
        if key == "docker" and config.on_railway:   # no Docker of its own there
            continue
        mark = ((t(" 🟠 подключено, но не работает") if silent[key] else t(" ⚠️ подключено, но не отвечает")) if key in silent
                else t(" ✅ подключено")) if on.get(key) else ""
        gives = t(m.gives)
        lines += ["", f"<b>{t(m.title)}</b>{mark}", f"{gives[:1].upper()}{gives[1:]} → <i>{t(m.who)}</i>."]
        label = t(m.button[0])
        if not on.get(key) or key == "second_opinion":   # its screen is where it is switched off too
            off.append((label, m.button[1]))
        elif key not in ("status_page", "heartbeats"):   # tasks are managed on «🤖 Боты»   # a connected one keeps a way into its wizard: a new key, «🗑 Отключить»
            off.append((f"⚙️ {label.split(' ', 1)[-1]}", m.button[1]))
    rows, row = [], []
    for label, data in off:
        # Through the door: the wizard's «←» then leads back here, not to «🔌 Подключения».
        through_door = data.startswith("setup:") and not from_setup
        row.append(InlineKeyboardButton(text=label, callback_data=f"about:go:{data}" if through_door else data))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([InlineKeyboardButton(text=t("← К подключениям"), callback_data="setup:check")] if from_setup else
                [InlineKeyboardButton(text=t("← Как я работаю"), callback_data="about:main"),
                 InlineKeyboardButton(text=t("🏠 Главная"), callback_data="menu_main")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "about:main")
async def cb_about(call: CallbackQuery):
    await ack(call)
    await render(call, how_text(), how_keyboard())


@router.callback_query(F.data.startswith("about:modules"))
async def cb_modules(call: CallbackQuery):
    await ack(call)
    await render(call, *await modules_page(from_setup=call.data.endswith(":setup")))


@router.callback_query(F.data.startswith("about:go:setup:"))
async def cb_go(call: CallbackQuery, dispatcher: Dispatcher, bot: Bot):
    """A wizard opened from here: the door is set, and the wizard's own
    handler draws its screen (through the dispatcher, as «✖️ Отмена» does)
    with «← Что можно подключить» at the end instead of «← К подключениям»."""
    set_wizard_door("about")
    target = call.data.partition("about:go:")[2]
    await dispatcher.feed_update(bot, Update(update_id=0, callback_query=call.model_copy(update={"data": target})))
