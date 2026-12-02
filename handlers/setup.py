"""🔌 Connections: what works, what needs a hand, what could be added.

Every line is one of three kinds — works / needs attention / can be
connected — and every non-green line carries a button that either fixes it
right here (toggle, regenerate) or opens a two-three step wizard whose
steps are buttons too. Optional integrations are entered from the chat and
stored in the DB (services.integrations); .env stays a fallback.
"""

import asyncio
import json
import platform
import re
import time
from dataclasses import dataclass
from datetime import date, timedelta

import aiohttp
from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from config import config
from db.database import get_all_sites, get_state, set_state
from handlers.common import (
    HEARTBEAT_SECRET_NOTE,
    RECHECK,
    STALE_TAP,
    ack,
    back_button,
    cancel_kb,
    forget_secret,
    render,
    set_wizard_door,
    wizard_back,
)
from handlers.settings import publish_screen
from reports.scheduler import rerun_visitors_soon
from services import (
    automation,
    bing,
    crux,
    docker_api,
    github,
    gsc,
    heartbeats,
    integrations,
    notifier,
    public_urls,
    railway,
    runtime,
    secrets,
    settings,
    updates,
    yandex_webmaster,
)
from services.actions import cf_token_form_url, cf_token_status
from services.integrations import Probe
from services.notifier import Priority
from utils.clock import now_local
from utils.geo import region_words
from utils.i18n import plural, t
from utils.text import esc
from utils.urls import host_of, is_http_url, proxy_label

router = Router(name="setup")

# Said after every «🗑 Отключить»: copies of the database sent before this
# version carried the tokens — removing one here does not recall it.
OLD_COPIES_NOTE = ("Если я раньше присылал копии базы — токен остался в них: отзови его у "
                   "провайдера.")
# A key the service could not be asked about is kept: «не достучался» is
# not «не принял», and the owner must not reissue a key the provider shows once.
UNCHECKED_NOTE = ("⚠️ Сохранил, но проверить не смог: {service} не ответил. Проверю при следующем "
                  "открытии «🔌 Подключения».")
# All eight rights the bot uses (services.actions.CF_TOKEN_RIGHTS), not only
# the two the purge needs: a token made from the shorter list left the audit
# log, the cause of an outage and the unwatched check silently off.
CF_TOKEN_ASK = ("🧹 Пришли API-токен Cloudflare.\n\n"
                "«↗️ Создать токен в Cloudflare» открывает форму, где все права уже отмечены: нажми "
                "«Continue to summary» → «Create Token» и скопируй токен — Cloudflare показывает его один раз. "
                "Форма даёт доступ ко всем твоим доменам; сузить до одного можно в «Zone policy».\n\n"
                "Права, если создаёшь сам: на зону — Zone → Read, Cache Purge → Purge, DNS → Read, "
                "Workers Routes → Read, Bot Management → Read; на аккаунт — Account Settings → Read, "
                "Cloudflare Pages → Read, Workers Scripts → Read. Без первых двух токен не подойдёт; остальные "
                "дают журнал изменений, причину простоя, опубликованное без присмотра и проверку ИИ-ботов.")


class SetupForm(StatesGroup):
    gsc_property = State()
    gsc_key = State()
    yx_token = State()
    bing_key = State()
    cf_hook = State()
    cf_token = State()
    cf_zone = State()
    watchdog_url = State()
    gh_token = State()
    gh_owner = State()
    crux_key = State()


@dataclass
class Item:
    key: str
    status: str                # ok | warn | off
    title: str                 # shown in the "works" line or as the bullet
    detail: str = ""           # what is wrong / what it gives (HTML-escaped)
    button: tuple[str, str] | None = None   # (label, callback_data)
    manage: tuple[str, str] | None = None   # shown while it works: switch off, settings


# ── Probes ───────────────────────────────────────────────────────────────────

async def _web_ok() -> bool:
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as s:
            async with s.get(f"http://127.0.0.1:{config.webhook_port}/health") as resp:
                return resp.status == 200
    except Exception:
        return False


async def _db_ok() -> bool:
    try:
        await set_state("diag_ping", now_local().isoformat())
        return True
    except Exception:
        return False


async def _gsc_probe() -> bool:
    d = (date.today() - timedelta(days=3)).isoformat()
    return await gsc.search_totals(d, d) is not None


async def _yandex_probe() -> int | None:
    summaries = await yandex_webmaster.get_summaries()
    return None if summaries is None else len(summaries)


# The live probes of the screen run together, each under the one deadline,
# and their answers are kept for a while: «← К подключениям» from a wizard
# must not wait for every API again. «🔄 Проверить снова» and a new value
# in a wizard forget them (forget_probes).
PROBE_DEADLINE_S = 10
PROBE_TTL_S = 300
_probes: dict[str, tuple[float, object]] = {}


def forget_probes():
    _probes.clear()


def _back_button() -> InlineKeyboardButton:
    """The way out of a wizard: «← К подключениям», or «← Что можно
    подключить» when the wizard was opened from «📖» (handlers.common)."""
    label, data = wizard_back()
    return InlineKeyboardButton(text=t(label), callback_data=data)


async def _probe_all() -> dict[str, object]:
    """{web: bool, gsc: bool, yandex: Probe, github: (Probe, login)} for
    what is configured; None for a probe that raised or ran out of time."""
    wanted = {"web": _web_ok}
    if gsc.available():
        wanted["gsc"] = _gsc_probe
    if yandex_webmaster.available():
        wanted["yandex"] = yandex_webmaster.check_token
    if github.available():
        wanted["github"] = github.check_token
    now = time.monotonic()
    fresh = {k: v for k, (at, v) in _probes.items() if now - at < PROBE_TTL_S and k in wanted}
    todo = [k for k in wanted if k not in fresh]
    results = await asyncio.gather(*(asyncio.wait_for(wanted[k](), PROBE_DEADLINE_S) for k in todo),
                                   return_exceptions=True)
    for k, r in zip(todo, results, strict=True):
        fresh[k] = None if isinstance(r, BaseException) else r
        _probes[k] = (now, fresh[k])
    return fresh


# ── Checklist ────────────────────────────────────────────────────────────────

async def build_items(probe: bool = True) -> list[Item]:
    """probe=False: no live calls — for a screen that only needs to know
    what is configured («➕ Подключить ещё»)."""
    probed = await _probe_all() if probe else {}
    items: list[Item] = []
    me = runtime.bot_username()
    via = t(" через прокси {proxy_label}").format(proxy_label=proxy_label(config.telegram_proxy)) if config.telegram_proxy else ""
    items.append(Item("telegram", "ok", (f"Telegram @{me}" if me else "Telegram") + via))
    if runtime.db_on_persistent_disk() is False:
        items.append(Item("db", "warn", t("база данных"),
                          t("не на постоянном диске — при каждом обновлении сотрётся. Railway: правый клик по сервису → Attach Volume → /app/data, DB_PATH=/app/data/bot.db")))
    else:
        items.append(Item("db", "ok" if await _db_ok() else "warn", t("база данных"),
                          t("не пишется — проверь volume /app/data и права на файл")))
    if config.on_railway:
        days = await railway.days_since_claim()
        if await railway.is_paid():
            items.append(Item("railway", "ok", "Railway Hobby"))
        elif days is not None and days < railway.TRIAL_DAYS + 3:
            # Unknown date = an install from before this check; still running
            # past the trial = the account pays. Neither needs the warning.
            items.append(Item("railway", "warn", t("тариф Railway"),
                              t("на пробном периоде через 30 дней с регистрации я остановлюсь молча — нужен Hobby"),
                              (t("💳 Railway: тариф"), "setup:railway")))
    items.append(Item("web", "ok" if probed.get("web", True) else "warn", t("веб-сервер"),
                      t("не отвечает на localhost:{webhook_port} — перезапусти бота, проверь WEBHOOK_PORT").format(webhook_port=config.webhook_port)))
    if public_urls.base_url().startswith("http://") and public_urls.is_public():
        items.append(Item("url", "warn", t("публичный адрес без TLS"),
                          t("http:// — секрет heartbeat идёт открытым текстом. Нужен reverse proxy с TLS и адрес https://"),
                          (t("🌍 Как задать адрес"), "setup:url")))
    elif public_urls.is_public():
        src = t("из PUBLIC_BASE_URL") if config.public_base_url else t("домен Railway")
        items.append(Item("url", "ok", t("публичный адрес ({src})").format(src=src)))
    else:
        items.append(Item("url", "warn", t("публичный адрес"),
                          t("не задан — ссылки для задач и статус-страницы будут с заглушкой {PLACEHOLDER_HOST}").format(PLACEHOLDER_HOST=public_urls.PLACEHOLDER_HOST),
                          (t("🌍 Как задать адрес"), "setup:url")))

    n_sites = len(await get_all_sites())
    if n_sites:
        items.append(Item("sites", "ok", f"{n_sites} {plural(n_sites, 'сайт', 'сайта', 'сайтов')}"))
    else:
        items.append(Item("sites", "warn", t("сайты"), t("пока ни одного — нечего мониторить"),
                          (t("➕ Добавить сайт"), "site_add")))

    if secrets.ignored_env():
        items.append(Item("secrets", "warn", t("ключи ссылок"),
                          t("в окружении задан {items}, но я его не использую: он совпадает с ключом бывшего виджета обратной связи (тот был виден посетителям) или был заменён кнопкой 🔑. Удали переменную из окружения — ссылки на карточках задач уже новые").format(items=', '.join(secrets.ignored_env()))))
    elif secrets.webhook_secret() != secrets.heartbeat_secret():
        items.append(Item("secrets", "ok", t("ключи ссылок")))
    else:
        items.append(Item("secrets", "warn", t("ключи ссылок"),
                          t("ключ ссылок для задач совпадает с ключом бывшего виджета обратной связи — он был виден посетителям сайтов, и любой из них сможет выдавать молчащую задачу за живую"),
                          (t("🔑 Новый ключ ссылок для задач"), "setup:hb_regen")))

    if settings.status_page_enabled():
        items.append(Item("status_page", "ok", t("статус-страница")))
    else:
        items.append(Item("status_page", "off", t("🌐 Статус-страница"),
                          t("публичная страница «всё ли работает» с аптаймом и бейджами для README"),
                          (t("🌐 Включить статус-страницу"), "setup:sp_on")))

    if integrations.second_opinion_enabled():
        h = await integrations.health("checkhost")
        if integrations.is_broken(h):
            items.append(Item("second_opinion", "warn", t("вторая точка проверки (check-host.net)"),
                              t("check-host.net не отвечает ({v}): тревога «сайт лёг» уходит без перепроверки извне").format(v=h.get('reason') or t("нет ответа")), (t("🌐 Вторая точка"), "setup:so")))
        else:
            items.append(Item("second_opinion", "ok", t("вторая точка проверки (check-host.net)"),
                              manage=(t("🌐 Вторая точка: выключить"), "setup:so")))
    else:
        # A screen with what goes where, not a one-tap switch: the service
        # learns the sites' addresses, and that is the owner's choice.
        items.append(Item("second_opinion", "off", t("🌐 Вторая точка"),
                          t("перед тревогой «сайт лежит» перепроверка с серверов check-host.net — им уходят адреса сайтов"),
                          (t("🌐 Вторая точка"), "setup:so")))

    if settings.heartbeat_jobs():
        items.append(Item("heartbeats", "ok", t("задачи и боты")))
    else:
        items.append(Item("heartbeats", "off", t("⏰ Задачи и боты"),
                          t("скажу, если другой бот или задача по расписанию замолчит"),
                          (t("⏰ Добавить задачу или бота"), "hb_add")))

    if gsc.available():
        ok = probed.get("gsc", True) is not False
        items.append(Item("gsc", "ok" if ok else "warn", "Google Search Console",
                          t("настроен, но API отвечает ошибкой: проверь, что email сервис-аккаунта добавлен в пользователи ресурса в Search Console"),
                          (t("🔎 Google: проверить"), "setup:gsc")))
    else:
        items.append(Item("gsc", "off", "🔎 Google Search Console",
                          t("«главная выпала из индекса» тем же днём, клики и показы в недельном отчёте"),
                          (t("🔎 Подключить Google"), "setup:gsc")))

    if yandex_webmaster.available():
        # Only a refusal is the token's fault; a Webmaster that did not
        # answer in time is not a reason to reissue it (UNREACHABLE / None).
        answer = probed.get("yandex", Probe.OK)
        if answer is Probe.REJECTED:
            items.append(Item("yandex", "warn", t("Яндекс.Вебмастер"),
                              t("токен есть, но Яндекс его не принял: токен истёк или у приложения нет права webmaster:hostinfo"),
                              (t("🔎 Яндекс: проверить"), "setup:yx")))
        elif answer is Probe.OK:
            items.append(Item("yandex", "ok", t("Яндекс.Вебмастер")))
        else:
            items.append(Item("yandex", "warn", t("Яндекс.Вебмастер"),
                              t("сейчас не ответил — проверю позже, токен не виноват")))
    else:
        items.append(Item("yandex", "off", t("🔎 Яндекс.Вебмастер"),
                          t("страницы в поиске, ИКС и фатальные проблемы сайта от Яндекса"),
                          (t("🔎 Подключить Яндекс"), "setup:yx")))

    if bing.available():
        h = await integrations.health("bing")
        if integrations.is_broken(h):
            items.append(Item("bing", "warn", "Bing Webmaster",
                              t("Bing не отвечает на ключ ({v}): индекс и ошибки обхода не проверяются").format(
                                  v=esc(t(h.get("reason") or "нет ответа"))), (t("🔎 Bing: проверить"), "setup:bing")))
        else:
            items.append(Item("bing", "ok", "Bing Webmaster"))
    else:
        items.append(Item("bing", "off", t("🔎 Bing Webmaster"),
                          t("страницы в индексе Bing, ошибки обхода и sitemap — по этому индексу ищут ChatGPT и Copilot"),
                          (t("🔎 Подключить Bing"), "setup:bing")))

    if crux.available():
        h = await integrations.health("crux")
        if integrations.is_broken(h):
            items.append(Item("crux", "warn", t("скорость у посетителей Chrome (Google)"),
                              t("Google не отвечает на ключ ({v}): строка «у посетителей» не обновляется").format(v=h.get('reason') or t("нет ответа")), (t("⚡ Заменить ключ"), "setup:crux")))
        else:
            items.append(Item("crux", "ok", t("скорость у посетителей Chrome (Google)")))
    else:
        items.append(Item("crux", "off", t("⚡ Скорость у посетителей Chrome"),
                          t("сколько реальные посетители ждут твой сайт — данные Google за 28 дней, для сайтов, где посетителей достаточно"),
                          (t("⚡ Подключить данные Google"), "setup:crux")))

    h = await integrations.health("cf_audit")
    if integrations.cf_purge_configured() and integrations.is_broken(h):
        items.append(Item("cloudflare", "warn", "Cloudflare",
                          t("журнал изменений не читается ({v}): об опасных изменениях в аккаунте не узнаю").format(
                              v=esc(t(h.get("reason") or "нет ответа"))), (t("☁️ Cloudflare"), "setup:cf")))
    elif integrations.deploy_hooks() or integrations.cf_purge_configured():
        items.append(Item("cloudflare", "ok", "Cloudflare"))
    else:
        items.append(Item("cloudflare", "off", "☁️ Cloudflare",
                          t("кнопки «пересобрать» и «сбросить кэш» в тревогах, пересборка сама при падении, журнал изменений аккаунта и опубликованное без присмотра"),
                          (t("☁️ Подключить Cloudflare"), "setup:cf")))

    if github.available():
        answer = probed.get("github") or (Probe.UNREACHABLE, None)
        if answer[0] is Probe.REJECTED:
            items.append(Item("github", "warn", "GitHub",
                              t("токен есть, но GitHub его не принимает: истёк, отозван или скопирован не целиком"),
                              (t("🐙 GitHub: проверить"), "setup:gh")))
        elif answer[0] is Probe.OK or not probe:
            items.append(Item("github", "ok", "GitHub"))
        else:
            items.append(Item("github", "warn", "GitHub", t("сейчас не ответил — проверю позже, токен не виноват")))
    else:
        items.append(Item("github", "off", "🐙 GitHub",
                          t("по воскресеньям — что прибрать в репозиториях: старые PR, лишние ветки, красный CI, пропавшие репозитории"),
                          (t("🐙 Подключить GitHub"), "setup:gh")))

    if not config.on_railway:
        # A live probe, not the file's existence: a socket nobody listens on is a mounted file too.
        if docker_api.docker_available() and await docker_api.ping():
            items.append(Item("docker", "ok", t("доступ к Docker")))
        elif docker_api.docker_available() and config.docker_socket_root_group:
            items.append(Item("docker", "warn", t("доступ к Docker"),
                              t("сокет Docker принадлежит группе root: нужна ALLOW_ROOT_GROUP_SOCKET=1 в .env или отфильтрованный доступ через socket-proxy (docs/SETUP.md)"),
                              (t("🐳 Как подключить"), "setup:docker")))
        elif docker_api.docker_available():
            items.append(Item("docker", "warn", t("доступ к Docker"),
                              t("сокет смонтирован, но Docker не отвечает — автоперезапуск и очистка не работают; обычно помогает docker compose up -d"),
                              (t("🐳 Как подключить"), "setup:docker")))
        else:
            items.append(Item("docker", "off", t("🐳 Docker на хосте"),
                              t("автоперезапуск контейнеров; очистка диска — по желанию, AUTO_CLEANUP=1"),
                              (t("🐳 Как подключить"), "setup:docker")))

    w = await heartbeats.watchdog()
    if w and w.icon == "🟠":
        items.append(Item("watchdog", "warn", t("Внешний сторож {name}").format(name=w.name),
                          t("{state} — если бот упадёт, никто не узнает").format(state=w.state),
                          (t("🛡 Сторож: проверить"), "setup:watchdog")))
    elif w:
        items.append(Item("watchdog", "ok", t("внешний сторож")))
    else:
        items.append(Item("watchdog", "off", t("🛡 Внешний сторож"),
                          t("healthchecks.io скажет, если умрёт сам бот"),
                          (t("🛡 Подключить сторожа"), "setup:watchdog")))
    return items


# The wizard of a working integration: to replace a key or switch it off
# without hunting for it in «➕ Подключить ещё».
_CONFIGURE = {"gsc": ("⚙️ Google", "setup:gsc"), "yandex": ("⚙️ Яндекс", "setup:yx"),
              "crux": ("⚙️ Скорость Chrome", "setup:crux"), "cloudflare": ("⚙️ Cloudflare", "setup:cf"),
              "github": ("⚙️ GitHub", "setup:gh"), "watchdog": ("⚙️ Сторож", "setup:watchdog")}


def _button_rows(items: list[Item]) -> list[list[InlineKeyboardButton]]:
    rows, row = [], []
    for i in items:
        if i.button:
            row.append(InlineKeyboardButton(text=i.button[0], callback_data=i.button[1]))
            if len(row) == 2:
                rows.append(row)
                row = []
    return rows + [row] if row else rows


async def render_checklist() -> tuple[str, InlineKeyboardMarkup]:
    """What works is one line, not a list of components; what is broken
    comes with its fix; what could be connected waits behind one button."""
    items = await build_items()
    warn = [i for i in items if i.status == "warn"]
    off = [i for i in items if i.status == "off"]
    deploy = await updates.deploy_problem()
    ok = [i for i in items if i.status == "ok"]
    lines = [t("🔌 Подключения"), ""]
    if warn or deploy:
        lines.append(t("Нужна твоя помощь:"))
        lines += [f"⚠️ {esc(i.title)}: {esc(i.detail)}" for i in warn]
        if deploy:
            lines.append(t("🟠 Новая версия ({sha}) не запустилась — работаю на прежней. Лог сборки — в сообщении «Новая версия бота не запустилась».").format(sha=esc(deploy['sha'])))
        lines.append("")
    if ok:
        lines.append(t("✅ Работает: ") + ", ".join(esc(i.title) for i in ok))
    if off:
        lines.append(t("➕ Можно подключить: ") + ", ".join(esc(i.title) for i in off))
    lines.append(f"\n<i>Python {platform.python_version()}"
                 + (t(" · сборка {app_commit}").format(app_commit=esc(config.app_commit[:7])) if config.app_commit else "") + "</i>")

    rows = _button_rows(warn)
    # What works has a way into its wizard too (to switch off, replace a key) — three to a row.
    manage = [InlineKeyboardButton(text=i.manage[0], callback_data=i.manage[1]) for i in ok if i.manage]
    if manage:
        rows.append(manage)
    configure = [InlineKeyboardButton(text=t(_CONFIGURE[i.key][0]), callback_data=_CONFIGURE[i.key][1])
                 for i in ok + [w for w in warn if not w.button] if i.key in _CONFIGURE]
    rows += [configure[n:n + 3] for n in range(0, len(configure), 3)]
    if warn:
        rows.append([InlineKeyboardButton(text=t(RECHECK), callback_data="setup:recheck")])
    if integrations.deploy_hooks() or docker_api.docker_available():
        rows.append([InlineKeyboardButton(text=t("🤖 Что делаю сам"), callback_data="auto:menu")])
    if off:
        rows.append([InlineKeyboardButton(text=t("➕ Подключить ещё ({n})").format(n=len(off)), callback_data="setup:more")])
    rows.append([InlineKeyboardButton(text=t("← Настройки"), callback_data="menu_settings")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "setup:more")
async def cb_more(call: CallbackQuery):
    """Optional integrations — each with what it gives and one button."""
    await ack(call)
    off = [i for i in await build_items(probe=False) if i.status == "off"]
    if not off:
        await render(call, t("Всё уже подключено."), back_button(*wizard_back()))
        return
    lines = [t("➕ Можно подключить — всё необязательно:\n")]
    lines += [f"• {esc(i.title)} — {esc(i.detail)}" for i in off]
    rows = _button_rows(off)
    rows.append([_back_button()])
    await render(call, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))


async def show_checklist(target):
    text, kb = await render_checklist()
    await render(target, text, kb)


@router.callback_query(F.data.in_({"menu_diag", "setup:check", "setup:recheck"}))
async def cb_checklist(call: CallbackQuery, state: FSMContext):
    """«🔄 Проверить снова» (setup:recheck) asks every API again; the way
    back from a wizard (setup:check) reuses the answers of the last minutes."""
    await ack(call)
    await state.clear()
    set_wizard_door("")   # from here every wizard leads back here
    if call.data == "setup:recheck":
        forget_probes()
    await render(call, t("▱▱▱ Проверяю сам себя..."))
    await show_checklist(call)


# ── Will an alert actually ring? ─────────────────────────────────────────────
#
# The bot cannot see a muted chat or a phone in «Не беспокоить» — and then
# a fallen site rings nobody. The test comes in a minute: Telegram keeps the
# phone quiet while you sit in it on any device, so a test sent right after
# the tap would not ring even when everything is fine.

RING_DELAY_S = 60
RING_TEST = ("🔴 Пробная тревога\n"
             "Так придёт сообщение, если сайт ляжет: со звуком, даже ночью и когда остальное "
             "приглушено.\n\nТелефон зазвонил?")
NO_RING_HELP = ("🔕 Тревога пришла без звука. Что обычно мешает:\n\n"
                "1. Звук выключен у этого чата: нажми моё имя вверху чата → «Уведомления» → включить.\n"
                "2. Уведомления Telegram на телефоне: настройки Telegram → «Уведомления и звуки» → "
                "«Личные чаты» включены.\n"
                "3. Режим «Не беспокоить» или «Фокусирование» на телефоне глушит всё — добавь Telegram "
                "в разрешённые приложения.\n"
                "4. Открыт Telegram на компьютере: пока ты там, телефон молчит. Это нормально — "
                "уйдёшь, и тревоги снова будут звонить на телефоне.\n\n"
                "Поправь и попробуй ещё раз.")
_ring_tasks: set[asyncio.Task] = set()


def _ring_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=t("✅ Да, зазвонил"), callback_data="ring:yes"),
        InlineKeyboardButton(text=t("🔕 Нет"), callback_data="ring:no")]])


async def _ring_later():
    await asyncio.sleep(RING_DELAY_S)
    await notifier.send(t(RING_TEST), Priority.CRITICAL, reply_markup=_ring_kb(), always_ring=True)


def schedule_ring_test() -> asyncio.Task:
    task = asyncio.get_running_loop().create_task(_ring_later())
    _ring_tasks.add(task)
    task.add_done_callback(_ring_tasks.discard)
    return task


@router.callback_query(F.data == "ring:test")
async def cb_test_alert(call: CallbackQuery):
    if any(not t.done() for t in _ring_tasks):
        await ack(call, t("Пробная тревога уже в пути — придёт в течение минуты."), show_alert=True)
        return
    schedule_ring_test()
    await ack(call, t("Через минуту пришлю пробную тревогу. Сверни Telegram везде — на телефоне и на компьютере — и жди звонка."), show_alert=True)


@router.callback_query(F.data == "ring:yes")
async def cb_ring_yes(call: CallbackQuery):
    await ack(call)
    await set_state("ring_ok", "1")
    await render(call, t("🔴 Пробная тревога\n✅ Звонит: если сайт ляжет, ты узнаешь сразу."))


@router.callback_query(F.data == "ring:no")
async def cb_ring_no(call: CallbackQuery):
    await ack(call)
    await render(call, t(NO_RING_HELP), InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("🔔 Ещё раз через минуту"), callback_data="ring:test")]]))


async def last_steps() -> tuple[str, InlineKeyboardMarkup] | None:
    """After the first site: what makes the bot's silence trustworthy — an
    alert that rings and a watchdog for the bot itself. None when both are
    done."""
    steps, rows = [], []
    if not await get_state("ring_ok"):
        steps.append(t("🔔 Пробная тревога — проверим, что телефон зазвонит, если сайт ляжет. Чаще всего тревогу пропускают из-за выключенного звука у чата."))
        rows.append([InlineKeyboardButton(text=t("🔔 Пробная тревога"), callback_data="ring:test")])
    if not integrations.self_heartbeat_url():
        steps.append(t("🛡 Сторож — если я остановлюсь, зависну или потеряю связь с Telegram, тебе напишет healthchecks.io. Бесплатно, 2 минуты."))
        rows.append([InlineKeyboardButton(text=t("🛡 Подключить сторожа"), callback_data="onb:watchdog")])
    if await railway.asks():
        steps.append(t(railway.STEP))
        rows += railway.keyboard("railway:paid:onb").inline_keyboard
    if not steps:
        return None
    count = {1: t("Ещё один шаг"), 2: t("Ещё два шага")}.get(len(steps), t("Ещё три шага"))
    head = t("{count}, чтобы моё молчание точно значило «всё в порядке»:").format(count=count)
    return "\n\n".join([head, *(f"{i}. {step}" for i, step in enumerate(steps, 1))]), \
        InlineKeyboardMarkup(inline_keyboard=rows)


# ── A key without its wizard ─────────────────────────────────────────────────

_URL_SECRET = re.compile(r"https://\S*(deploy_hooks/|hc-ping\.com/|/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-)")
# A host name as people type one: lowercase labels, a letters-only zone at
# the end. No token the wizards ask for looks like this (ghp_…, y0_…, AIza…,
# a 32–40-character hex or base64 word): a bare domain is a site, not a key.
_HOST_NAME = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}\.?")


def looks_like_key(text: str | None) -> bool:
    """Does this message look like what the wizards ask for — a token (one
    long word of letters AND digits), a service-account JSON, a deploy hook
    or a watchdog address? The checks are the wizards' own patterns
    (yandex / crux / cloudflare / github tokens, gsc key, cf_hook,
    watchdog_url), narrowed so that an ordinary message never matches —
    a domain typed on its own (my-shop-2024.example.com) included."""
    t = (text or "").strip()
    if "private_key" in t and "client_email" in t:
        return True
    if _URL_SECRET.search(t):
        return True
    if _HOST_NAME.fullmatch(t):
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9_\-.]{20,255}", t) and re.search(r"\d", t) and re.search(r"[A-Za-z]", t))


@router.message(F.text, StateFilter(None), F.text.func(looks_like_key))
async def msg_key_without_wizard(message: Message):
    """The wizard's state lives in memory: a restart between «Пришли токен»
    and the token leaves the token in the chat with no handler to delete
    it (SEC-010). A key-like message outside any wizard is removed the same
    way, and the owner is told to start the wizard again."""
    await forget_secret(message)
    await message.answer(t("⌛ Мастер прервался после перезапуска — начни заново: ⚙️ Настройки → 🔌 Подключения."),
                         reply_markup=back_button(*wizard_back()))


# ── One-tap fixes ────────────────────────────────────────────────────────────

@router.callback_query(F.data == "setup:sp_on")
async def cb_status_page_on(call: CallbackQuery):
    """Not one tap: the same question as in ⚙️ — what becomes public, and a
    secret link; the screen after publishing leads back here."""
    await ack(call)
    await render(call, *await publish_screen(back=wizard_back()[1]))


def _switch_source(key: str, env_name: str, env_value: bool) -> str:
    """Where the current on/off comes from — the owner must see that a tap
    here overrides .env."""
    env = f"{env_name}={'1' if env_value else '0'}"
    if integrations.stored().get(key) in ("on", "off"):
        return t("задано здесь, в чате (в .env {env})").format(env=env)
    return t("из .env ({env})").format(env=env)


def second_opinion_screen() -> tuple[str, InlineKeyboardMarkup]:
    """What goes to check-host.net, the switches and where each comes from:
    turning the service on is a choice made on this screen, not one tap."""
    so_on = integrations.second_opinion_enabled()
    rs_on = integrations.region_speed_enabled()
    text = (t("🌐 Вторая точка — бесплатный сервис check-host.net\n\n• Перепроверка перед тревогой «сайт лёг»: адрес сайта уходит на check-host.net, его серверы в других странах пробуют открыть сайт. Открывается у них — значит, сбой у меня, и я тебя не бужу. Туда же уходят почтовые серверы домена — проверить порт 25.\n• Скорость из региона: раз в 6 часов адрес главной каждого сайта уходит туда же — для строки «из России, 0.8 с» в карточке.\n\nВнутренние адреса (192.168.x, 10.x, .local, .lan) туда не уходят никогда.\n\nПерепроверка: {words} — {switch_source}.\nСкорость из региона: {words2} — {switch_source2}.").format(words=t("включена") if so_on else t("выключена"), switch_source=esc(_switch_source('second_opinion', 'SECOND_OPINION', config.second_opinion)), words2=t("включена") if rs_on else t("выключена"), switch_source2=esc(_switch_source('region_speed', 'REGION_SPEED', config.region_speed))))
    rows = [[InlineKeyboardButton(text=t("🌐 Перепроверку выключить") if so_on else t("🌐 Перепроверку включить"),
                                  callback_data="setup:so:off" if so_on else "setup:so:on")],
            [InlineKeyboardButton(text=t("⏱ Скорость из региона выключить") if rs_on
                                  else t("⏱ Скорость из региона включить"),
                                  callback_data="setup:rs:off" if rs_on else "setup:rs:on")],
            [InlineKeyboardButton(text=t("🌍 Страны аудитории: {now}").format(now=_audience_words()),
                                  callback_data="setup:au")],
            [_back_button()]]
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


# Countries offered on «🌍 Страны аудитории»: the ones check-host.net has
# nodes in and the bot has words for (utils.geo.NODE_NAMES).
AUDIENCE_CHOICES = ("ru", "kz", "ua", "tr", "de", "nl", "fr", "uk", "pl", "us", "il", "in",
                    "ir", "it", "es", "pt", "ch", "se", "bg", "rs", "md", "hu", "br", "jp", "hk")


def _audience_words() -> str:
    picked = integrations.audience_countries()
    return ", ".join(region_words(c) for c in picked) if picked else t("не выбраны")


def audience_screen() -> tuple[str, InlineKeyboardMarkup]:
    """Where the sites must open from: picking a country switches the check
    on, picking none switches it off — and says what leaves the server."""
    picked = integrations.audience_countries()
    text = (t("🌍 Страны аудитории\n\nОтметь страны, где живут посетители твоих сайтов. Раз в 30 минут я попрошу серверы check-host.net в этих странах открыть главную каждого сайта. Если у меня сайт открывается, а там — нет два раза подряд, пришлю 🔴: «не открывается из России».\n\nТуда уходит только адрес главной, без пути и параметров; внутренние адреса не уходят никогда. Серверы стоят в дата-центрах: блокировку только у домашних или мобильных провайдеров они могут не увидеть.\n\nСейчас: {now}. Не больше {limit} стран.").format(
        now=_audience_words(), limit=integrations.AUDIENCE_MAX))
    buttons = [InlineKeyboardButton(text=("✅ " if c in picked else "") + region_words(c),
                                    callback_data=f"setup:au:{c}") for c in AUDIENCE_CHOICES]
    rows = [buttons[i:i + 3] for i in range(0, len(buttons), 3)]
    rows.append([InlineKeyboardButton(text=t("← Вторая точка"), callback_data="setup:so")])
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "setup:au")
async def cb_audience_screen(call: CallbackQuery):
    await ack(call)
    await render(call, *audience_screen())


@router.callback_query(F.data.startswith("setup:au:"))
async def cb_audience_pick(call: CallbackQuery):
    country = call.data.rsplit(":", 1)[1]
    picked = list(integrations.audience_countries())
    if country not in AUDIENCE_CHOICES:
        await ack(call)
        return
    adding = country not in picked
    if adding and len(picked) >= integrations.AUDIENCE_MAX:
        await ack(call, t("Не больше {limit} стран — сними одну").format(limit=integrations.AUDIENCE_MAX))
        return
    # Adding a country sends the sites' addresses there: a tap that waited in
    # the queue while the bot was down does not give that consent.
    fresh = await ack(call, t("Добавил") if adding else t("Убрал"))
    if adding and not fresh:
        await call.message.answer(t(STALE_TAP))
        return
    picked = [*picked, country] if adding else [c for c in picked if c != country]
    await integrations.set_value("audience", ",".join(picked) or "off")
    await render(call, *audience_screen())


@router.callback_query(F.data == "setup:so")
async def cb_second_opinion_screen(call: CallbackQuery):
    await ack(call)
    await render(call, *second_opinion_screen())


@router.callback_query(F.data.startswith(("setup:so:", "setup:rs:")))
async def cb_second_opinion(call: CallbackQuery):
    key, env_value = (("second_opinion", config.second_opinion) if call.data.startswith("setup:so:")
                      else ("region_speed", config.region_speed))
    on = call.data.endswith(":on")
    # Switching the service ON is consent: a tap that waited in the queue
    # while the bot was down does not give it (handlers.common.ack).
    fresh = await ack(call, t("Включено") if on else t("Выключено"))
    if on and not fresh:
        await call.message.answer(t(STALE_TAP))
        return
    # The same as .env says → forget the chat value, so .env is the master again.
    await integrations.set_value(key, None if on == env_value else ("on" if on else "off"))
    await render(call, *second_opinion_screen())


@router.callback_query(F.data == "setup:hb_regen")
async def cb_regen_heartbeat_ask(call: CallbackQuery):
    """Rotation is always one tap away — and never one tap long: every job's
    address derives from the one secret (services.secrets), so every task
    and bot that marks in with its old address goes silent until updated."""
    await ack(call)
    jobs = list(settings.heartbeat_jobs())
    who = (t("Перестанут выходить на связь: {items} — пока не вставишь им новые ссылки (покажу их сразу).").format(items=esc(', '.join(jobs))) if jobs else t("Задач и ботов пока нет — ссылки для новых будут с новым ключом."))
    await render(call, t("🔑 Выпустить новый ключ ссылок для задач?\n\n{who} Делай это, если ссылка могла попасть в чужие руки — например, лежала в файле репозитория.").format(who=who),
                 InlineKeyboardMarkup(inline_keyboard=[
                     [InlineKeyboardButton(text=t("🔑 Да, выпустить"), callback_data="setup:hb_regen:ok"),
                      InlineKeyboardButton(text=t("✖️ Отмена"), callback_data="setup:check")]]))


@router.callback_query(F.data == "setup:hb_regen:ok")
async def cb_regen_heartbeat(call: CallbackQuery):
    if not await ack(call, t("Готово")):
        await call.message.answer(t(STALE_TAP))
        return
    await secrets.regenerate("heartbeat")
    jobs = list(settings.heartbeat_jobs()) or ["backup"]
    links = "\n".join(f"{esc(job)}:\n<code>curl -fsS {esc(public_urls.heartbeat_url(job))}</code>" for job in jobs)
    note = (t("\n\nHEARTBEAT_SECRET в окружении больше не используется — удали переменную.")
            if config.heartbeat_secret_env else "")
    await render(call, t("🔑 Новый ключ выпущен. Вставь каждой задаче и боту её новую ссылку (они есть и в карточке задачи, «🔗 Как подключена»):\n{links}\n\n{HEARTBEAT_SECRET_NOTE}{note}").format(links=links, HEARTBEAT_SECRET_NOTE=HEARTBEAT_SECRET_NOTE, note=note),
                 back_button(*wizard_back()))


# ── «🗑 Отключить» asks first ────────────────────────────────────────────────
#
# One tap turns nothing off: the question names what goes, says when .env
# carries the value too (it is hidden then — «Отключено» must be true), and
# «🗑 Да, отключить» does it under the stale-tap rule of handlers.common.ack.

_OFF = {"watchdog": (("self_heartbeat_url",), "ссылку внешнего сторожа"),
        "yx": (("yandex_token",), "токен Яндекса"),
        "bing": (("bing_key",), "ключ Bing"),
        "crux": (("crux_key",), "ключ Google о скорости"),
        "gsc": (("gsc_key", "gsc_property"), "ключ и ресурс Search Console"),
        "cf": (("deploy_hooks", "cf_api_token", "cf_zone_id"), "хуки, токен и Zone ID Cloudflare"),
        "gh": (("github_token", "github_owner"), "токен GitHub")}
OFF_LINE = "Отключено здесь — значение из .env не использую."


def _off_button(group: str) -> tuple[str, str] | None:
    """«🗑 Отключить» while a value is in use (from the chat or .env);
    «↩️ Брать из .env» once it is switched off over a value in .env."""
    keys = _OFF[group][0]
    sources = {integrations.source(k) for k in keys}
    if sources & {"bot", "env"}:
        return (t("🗑 Отключить"), f"setup:{group}_off")
    if "off" in sources and any(integrations.env_value(k) for k in keys):
        return (t("↩️ Брать из .env"), f"setup:env:{group}")
    return None


@router.callback_query(F.data.in_({f"setup:{g}_off" for g in _OFF}))
async def cb_off_ask(call: CallbackQuery):
    group = call.data.removeprefix("setup:").removesuffix("_off")
    keys, what = _OFF[group]
    what = t(what)
    text = t("Отключить {what}?").format(what=what)
    if any(integrations.env_value(k) for k in keys):
        text += (t("\n\nЭто значение задано и в .env на сервере — его я тоже перестану использовать, пока не введёшь новое здесь или не нажмёшь «↩️ Брать из .env»."))
    else:
        text += t(" Вернуть можно только новым значением.")
    if group == "watchdog":
        text += t("\n\nПоставь check на паузу в healthchecks.io — иначе он пришлёт письмо «бот упал».")
    await ack(call)
    await render(call, text, InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("🗑 Да, отключить"), callback_data=f"{call.data}:ok"),
         InlineKeyboardButton(text=t("✖️ Отмена"), callback_data=f"setup:{group}")]]))


async def _switch_off(call: CallbackQuery, group: str, toast: str) -> bool:
    """The «🗑 Да, отключить» tap: ack first — a tap that waited in the queue
    while the bot was down does nothing (STALE_TAP) — then the tombstones."""
    if not await ack(call, toast, show_alert=True):
        await call.message.answer(t(STALE_TAP))
        return False
    for key in _OFF[group][0]:
        await integrations.switch_off(key)
    forget_probes()
    return True


@router.callback_query(F.data.startswith("setup:env:"))
async def cb_use_env(call: CallbackQuery):
    """«↩️ Брать из .env»: the tombstones of the group go, .env is in use again."""
    group = call.data.removeprefix("setup:env:")
    if group not in _OFF:
        await ack(call)
        return
    if not await ack(call, t("Снова беру из .env")):
        await call.message.answer(t(STALE_TAP))
        return
    for key in _OFF[group][0]:
        if integrations.source(key) == "off":
            await integrations.set_value(key, None)
    if group == "gsc":
        gsc.reset_token_cache()
    forget_probes()
    await show_checklist(call)


# ── Guides ───────────────────────────────────────────────────────────────────

def _guide_kb(*buttons: tuple[str, str], recheck: bool = False) -> InlineKeyboardMarkup:
    """recheck: the guide ends with «нажми «🔄 Проверить снова»» — so that
    button is here, not only on the checklist."""
    rows = [[InlineKeyboardButton(text=t, callback_data=c)] for t, c in buttons]
    rows.append([InlineKeyboardButton(text=t(RECHECK), callback_data="setup:recheck")] if recheck
                else [_back_button()])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "setup:url")
async def cb_guide_url(call: CallbackQuery):
    await ack(call)
    if config.on_railway:
        text = (t("🌍 Публичный адрес на Railway\n\n1. Открой сервис → <b>Settings → Networking → Generate Domain</b>, порт <b>{webhook_port}</b>.\n2. Railway передеплоит бота, и адрес подхватится сам — переменная PUBLIC_BASE_URL не нужна.\n3. Нажми «🔄 Проверить снова».").format(webhook_port=config.webhook_port))
    else:
        text = (t("🌍 Публичный адрес\n\n1. Поставь перед ботом reverse proxy с TLS (Caddy, nginx или Cloudflare Tunnel) на 127.0.0.1:{webhook_port}. Голый проброс порта не подходит: секрет heartbeat пойдёт открытым текстом.\n2. Пропиши в .env: <code>PUBLIC_BASE_URL=https://bot.example.com</code>.\n3. Перезапусти бота и нажми «🔄 Проверить снова».\n\nПошагово — README.ru.md, раздел «Публичный адрес на своём сервере».").format(webhook_port=config.webhook_port))
    await render(call, text, _guide_kb(recheck=True))


@router.callback_query(F.data == "setup:docker")
async def cb_guide_docker(call: CallbackQuery):
    await ack(call)
    await render(call, (t("🐳 Docker на хосте бота\n\nДаёт автоперезапуск упавших контейнеров из списка. Очистка диска — отдельно и по желанию: с <code>AUTO_CLEANUP=1</code> при переполнении удаляю только висячие образы и кэш сборки старше суток, не чаще раза в 12 ч, и пишу, что удалил. Остановленные контейнеры и образы с тегами не трогаю.\n\n1. В docker-compose.yml раскомментируй строку\n<code>- /var/run/docker.sock:/var/run/docker.sock</code>\n2. В .env перечисли контейнеры: <code>AUTORESTART_CONTAINERS=app,db</code> — кроме контейнера самого бота: его я не перезапускаю\n3. <code>docker compose up -d</code> и «🔄 Проверить снова».\n\nСокет даёт root-доступ к хосту: через него можно сделать с сервером что угодно. Включай только на сервере, который полностью твой. Безопаснее — отфильтрованный доступ через socket-proxy: docs/SETUP.md, «Свой сервер: доступ к Docker».")),
                 _guide_kb(recheck=True))


def _watchdog_kb() -> InlineKeyboardMarkup:
    buttons = [(t("🔗 Вставить ссылку"), "setup:watchdog_url")]
    if off := _off_button("watchdog"):
        buttons.append(off)
    return _guide_kb(*buttons)


@router.callback_query(F.data == "setup:railway")
async def cb_guide_railway(call: CallbackQuery):
    await ack(call)
    await render(call, t(railway.GUIDE), InlineKeyboardMarkup(inline_keyboard=[
        *railway.keyboard("railway:paid:setup").inline_keyboard, *_guide_kb().inline_keyboard]))


@router.callback_query(F.data.startswith("railway:paid"))
async def cb_railway_paid(call: CallbackQuery):
    """«✅ Уже на Hobby» — from the first-site steps (:onb), the guide
    (:setup) or the day-25 reminder (bare). Never asked again."""
    await railway.set_paid()
    await ack(call, t("Понял, больше не напоминаю"))
    where = call.data.removeprefix("railway:paid").lstrip(":")
    if where == "setup":
        await show_checklist(call)
    elif where == "onb" and (steps := await last_steps()):
        await render(call, *steps)
    else:
        await render(call, t("✅ Понял: аккаунт Railway на Hobby — больше не напоминаю."))


@router.callback_query(F.data.in_({"setup:watchdog", "onb:watchdog"}))
async def cb_guide_watchdog(call: CallbackQuery):
    """onb: from the first-site steps — answers below, so the other step's
    button stays where it was."""
    await ack(call)
    state_line = {"bot": t("Подключён, ссылка введена в боте."), "env": t("Подключён через .env."),
                  "off": t(OFF_LINE)}.get(integrations.source("self_heartbeat_url"), t("Пока не подключён."))
    target = call.message if call.data == "onb:watchdog" and call.message is not None else call
    await render(target, (t("🛡 Внешний сторож\n\n{state_line}\n\nБот следит за сайтами, а кто следит за ботом? healthchecks.io (бесплатно).\n\n1. Зарегистрируйся на <a href=\"https://healthchecks.io\">healthchecks.io</a>, создай check с периодом 5 минут.\n2. Скопируй ссылку вида <code>https://hc-ping.com/…</code> и нажми «🔗 Вставить ссылку».\n3. Бот будет выходить с ним на связь каждые 5 минут; замолчит — healthchecks пришлёт письмо.").format(state_line=state_line)),
                 _watchdog_kb())


@router.callback_query(F.data == "setup:watchdog_url")
async def cb_watchdog_url(call: CallbackQuery, state: FSMContext):
    await ack(call)
    await state.set_state(SetupForm.watchdog_url)
    await render(call, t("🔗 Пришли ссылку check-а из healthchecks.io (начинается с https://hc-ping.com/)."),
                 cancel_kb("setup:watchdog"))


@router.message(SetupForm.watchdog_url)
async def msg_watchdog_url(message: Message, state: FSMContext):
    await forget_secret(message)
    url = (message.text or "").strip()
    if not re.fullmatch(r"https://[^\s]{10,300}", url):
        await message.answer(t("Нужна https-ссылка. Попробуй ещё раз:"), reply_markup=cancel_kb("setup:watchdog"))
        return
    error = await heartbeats.ping_watchdog(url)
    if error:
        # The step stays open: the next paste is answered, not left in the chat.
        await message.answer(t("❌ Сторож не на связи: {error}. Проверь, что скопировал ссылку целиком и check не удалён, — и пришли её ещё раз, или «✖️ Отмена».").format(error=esc(error)),
                             reply_markup=cancel_kb("setup:watchdog"))
        return
    await state.clear()
    forget_probes()
    await integrations.set_value("self_heartbeat_url", url)
    await heartbeats.forget_watchdog()   # the old link's failures are not this one's
    await heartbeats.record_watchdog(None)
    await message.answer(t("✅ Сторож подключён и на связи. Дальше выхожу с ним на связь каждые 5 минут."),
                         reply_markup=back_button(*wizard_back()))


@router.callback_query(F.data == "setup:watchdog_off:ok")
async def cb_watchdog_off(call: CallbackQuery):
    if not await _switch_off(call, "watchdog", t("Отключено. Если я раньше присылал копии базы — ссылка сторожа осталась в них: пересоздай check на healthchecks.io.")):
        return
    await heartbeats.forget_watchdog()
    await show_checklist(call)


# ── Yandex.Webmaster wizard ──────────────────────────────────────────────────

def _yx_kb() -> InlineKeyboardMarkup:
    buttons = [(t("🔑 Ввести токен"), "setup:yx_token")]
    if off := _off_button("yx"):
        buttons.append(off)
    return _guide_kb(*buttons)


@router.callback_query(F.data == "setup:yx")
async def cb_guide_yandex(call: CallbackQuery):
    await ack(call)
    src = integrations.source("yandex_token")
    state_line = {"bot": t("Токен введён в боте."), "env": t("Токен взят из .env."),
                  "off": t(OFF_LINE)}.get(src, t("Пока не подключено."))
    await render(call, (t("🔎 Яндекс.Вебмастер\n\n{state_line}\n\nДаёт число страниц в поиске, ИКС и тревоги о фатальных проблемах сайта.\n\n1. Открой <a href=\"https://oauth.yandex.ru/\">oauth.yandex.ru</a> → «Создать» → «Для авторизации пользователей». Название и иконка — любые, платформа «Веб-сервисы», Redirect URI <code>https://oauth.yandex.ru/verification_code</code>, в дополнительных правах — только <b>webmaster:hostinfo</b>.\n2. Открой <code>https://oauth.yandex.ru/authorize?response_type=token&amp;client_id=</code> и допиши ClientID со страницы приложения — Яндекс покажет токен. Надпись «Сервис не верифицирован» не мешает: приложение твоё.\n3. Нажми «🔑 Ввести токен» и пришли его сюда — я сразу проверю живым запросом.").format(state_line=state_line)),
                 _yx_kb())


@router.callback_query(F.data == "setup:yx_token")
async def cb_yx_token(call: CallbackQuery, state: FSMContext):
    await ack(call)
    await state.set_state(SetupForm.yx_token)
    await render(call, t("🔑 Пришли OAuth-токен Яндекса одним сообщением."), cancel_kb("setup:yx"))


@router.message(SetupForm.yx_token)
async def msg_yx_token(message: Message, state: FSMContext):
    await forget_secret(message)
    token = (message.text or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-.]{20,200}", token):
        await message.answer(t("Не похоже на токен. Попробуй ещё раз:"), reply_markup=cancel_kb("setup:yx"))
        return
    previous = integrations.stored().get("yandex_token")
    was_off = integrations.source("yandex_token") == "off"
    await integrations.set_value("yandex_token", token)
    answer = await yandex_webmaster.check_token()
    if answer is Probe.REJECTED:
        await integrations.set_value("yandex_token", previous)
        if was_off:
            await integrations.switch_off("yandex_token")
        await message.answer(t("❌ Яндекс не принял токен (401/403): проверь, что у приложения есть право webmaster:hostinfo и токен не истёк — и пришли другой, или «✖️ Отмена»."), reply_markup=cancel_kb("setup:yx"))
        return
    await state.clear()
    forget_probes()
    if answer is Probe.UNREACHABLE:
        await message.answer(t(UNCHECKED_NOTE).format(service=t("Яндекс")),
                             reply_markup=back_button(*wizard_back()))
        return
    hosts = await _yandex_probe()
    counted = t(": верифицированных хостов {hosts}").format(hosts=hosts) if hosts is not None else ""
    await message.answer(t("✅ Яндекс.Вебмастер подключён{counted}.").format(counted=counted),
                         reply_markup=back_button(*wizard_back()))


@router.callback_query(F.data == "setup:yx_off:ok")
async def cb_yx_off(call: CallbackQuery):
    if await _switch_off(call, "yx", t("Отключено. ") + t(OLD_COPIES_NOTE)):
        await show_checklist(call)


# ── Bing Webmaster wizard ────────────────────────────────────────────────────

def _bing_kb() -> InlineKeyboardMarkup:
    buttons = [(t("🔑 Ввести ключ"), "setup:bing_key")]
    if off := _off_button("bing"):
        buttons.append(off)
    return _guide_kb(*buttons)


@router.callback_query(F.data == "setup:bing")
async def cb_guide_bing(call: CallbackQuery):
    await ack(call)
    src = integrations.source("bing_key")
    state_line = {"bot": t("Ключ введён в боте."), "env": t("Ключ взят из .env."),
                  "off": t(OFF_LINE)}.get(src, t("Пока не подключено."))
    await render(call, t("🔎 Bing Webmaster\n\n{state_line}\n\nДаёт: подтверждён ли сайт в Bing, сколько страниц в его индексе, ошибки обхода и sitemap — и клики с показами в воскресном отчёте. По индексу Bing ищут ChatGPT и Copilot.\n\n1. Открой <a href=\"https://www.bing.com/webmasters\">Bing Webmaster Tools</a> и добавь сайт (можно импортом из Search Console).\n2. Settings (шестерёнка справа вверху) → API Access → прими условия → Generate API Key.\n3. Нажми «🔑 Ввести ключ» и пришли его сюда — я сразу проверю живым запросом.").format(state_line=state_line),
                 _bing_kb())


@router.callback_query(F.data == "setup:bing_key")
async def cb_bing_key(call: CallbackQuery, state: FSMContext):
    await ack(call)
    await state.set_state(SetupForm.bing_key)
    await render(call, t("🔑 Пришли ключ API Bing Webmaster одним сообщением."), cancel_kb("setup:bing"))


@router.message(SetupForm.bing_key)
async def msg_bing_key(message: Message, state: FSMContext):
    await forget_secret(message)
    key = (message.text or "").strip()
    if not integrations.RULES["bing_key"](key):
        await message.answer(t("Не похоже на ключ API Bing. Попробуй ещё раз:"), reply_markup=cancel_kb("setup:bing"))
        return
    answer, sites = await bing.check_key(key)
    if answer is Probe.REJECTED:
        await message.answer(t("❌ Bing не принял ключ: проверь, что он скопирован целиком и не перевыпущен, — и пришли "
                               "другой, или «✖️ Отмена»."), reply_markup=cancel_kb("setup:bing"))
        return
    await state.clear()
    forget_probes()
    await integrations.set_value("bing_key", key)
    if answer is Probe.UNREACHABLE:
        await message.answer(t(UNCHECKED_NOTE).format(service="Bing"), reply_markup=back_button(*wizard_back()))
        return
    await message.answer(t("✅ Bing Webmaster подключён: сайтов в аккаунте {sites}.").format(sites=sites),
                         reply_markup=back_button(*wizard_back()))


@router.callback_query(F.data == "setup:bing_off:ok")
async def cb_bing_off(call: CallbackQuery):
    if await _switch_off(call, "bing", t("Отключено. ") + t(OLD_COPIES_NOTE)):
        await show_checklist(call)


# ── Chrome UX Report wizard ──────────────────────────────────────────────────

def _crux_kb() -> InlineKeyboardMarkup:
    buttons = [(t("🔑 Ввести ключ"), "setup:crux_key")]
    if off := _off_button("crux"):
        buttons.append(off)
    return _guide_kb(*buttons)


@router.callback_query(F.data == "setup:crux")
async def cb_guide_crux(call: CallbackQuery):
    await ack(call)
    src = integrations.source("crux_key")
    state_line = {"bot": t("Ключ введён в боте."), "env": t("Ключ взят из .env."),
                  "off": t(OFF_LINE)}.get(src, t("Пока не подключено."))
    await render(call, (t("⚡ Скорость у посетителей Chrome\n\n{state_line}\n\nGoogle собирает, сколько реальные посетители в Chrome ждут каждый сайт, и отдаёт эти числа бесплатно. На сайты ничего ставить не нужно. У небольших сайтов данных часто нет: Google считает только сайты, у которых достаточно посетителей в Chrome.\n\n1. Открой <a href=\"https://console.cloud.google.com/apis/library/chromeuxreport.googleapis.com\">Chrome UX Report API</a> в Google Cloud (войди, создай проект, если спросит) и нажми <b>Enable</b>.\n2. Там же: <b>Credentials → Create credentials → API key</b>. Скопируй ключ.\n3. Нажми «🔑 Ввести ключ» и пришли его сюда — я сразу проверю живым запросом.\n\nКлюч бесплатный и даёт доступ только к этим общедоступным числам.").format(state_line=state_line)),
                 _crux_kb())


@router.callback_query(F.data == "setup:crux_key")
async def cb_crux_key(call: CallbackQuery, state: FSMContext):
    await ack(call)
    await state.set_state(SetupForm.crux_key)
    await render(call, t("🔑 Пришли ключ Google API одним сообщением."), cancel_kb("setup:crux"))


@router.message(SetupForm.crux_key)
async def msg_crux_key(message: Message, state: FSMContext):
    await forget_secret(message)
    key = (message.text or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-]{30,60}", key):
        await message.answer(t("Не похоже на ключ Google API (он вида AIza…). Попробуй ещё раз:"),
                             reply_markup=cancel_kb("setup:crux"))
        return
    answer = await crux.check_key(key)
    if answer is Probe.REJECTED:
        await message.answer(t("❌ Google не принял ключ. Проверь, что Chrome UX Report API включён в том же проекте, где создан ключ, и что ключ скопирован целиком, — и пришли другой, или «✖️ Отмена»."), reply_markup=cancel_kb("setup:crux"))
        return
    await state.clear()
    forget_probes()
    await integrations.set_value("crux_key", key)
    rerun_visitors_soon()
    if answer is Probe.UNREACHABLE:
        await message.answer(t(UNCHECKED_NOTE).format(service="Google"),
                             reply_markup=back_button(*wizard_back()))
        return
    await message.answer(t("✅ Данные Google о скорости подключены. Спрошу про твои сайты в ближайшие минуты, дальше — каждое утро; числа появятся на карточках."),
                         reply_markup=back_button(*wizard_back()))


@router.callback_query(F.data == "setup:crux_off:ok")
async def cb_crux_off(call: CallbackQuery):
    if await _switch_off(call, "crux", t("Отключено. ") + t(OLD_COPIES_NOTE)):
        await show_checklist(call)


# ── Google Search Console wizard ─────────────────────────────────────────────

def _gsc_kb() -> InlineKeyboardMarkup:
    buttons = [(t("1️⃣ Указать ресурс"), "setup:gsc_prop"), (t("2️⃣ Прислать JSON-ключ"), "setup:gsc_key")]
    if off := _off_button("gsc"):
        buttons.append(off)
    return _guide_kb(*buttons)


def _gsc_state_line() -> str:
    prop = integrations.gsc_property()
    creds = integrations.gsc_credentials()
    problem = integrations.gsc_key_problem()
    parts = [t("Ресурс: <code>{prop}</code>").format(prop=esc(prop)) if prop else t("Ресурс не указан"),
             t("ключ: {client_email}").format(client_email=esc(creds.get('client_email', '?'))) if creds
             else t("ключ не загружен: {problem}").format(problem=esc(problem)) if problem else t("ключ не загружен")]
    if "off" in (integrations.source("gsc_key"), integrations.source("gsc_property")):
        parts.append(OFF_LINE.rstrip("."))
    return " · ".join(parts)


@router.callback_query(F.data == "setup:gsc")
async def cb_guide_gsc(call: CallbackQuery):
    await ack(call)
    await render(call, (t("🔎 Google Search Console\n\n{gsc_state_line}\n\nДаёт тревогу «главная выпала из индекса» тем же днём и клики/показы неделя к неделе в воскресном отчёте.\n\n1. <a href=\"https://console.cloud.google.com/iam-admin/serviceaccounts\">Google Cloud → Service Accounts</a>: создай аккаунт, вкладка Keys → Add key → JSON. Файл скачается.\n2. <a href=\"https://console.cloud.google.com/apis/library/searchconsole.googleapis.com\">Включи Google Search Console API</a> в том же проекте.\n3. В Search Console → настройки ресурса → Пользователи → добавь email сервис-аккаунта (он есть в JSON, поле client_email).\n4. Здесь: «1️⃣ Указать ресурс» (например <code>sc-domain:example.com</code>) и «2️⃣ Прислать JSON-ключ» файлом.").format(gsc_state_line=_gsc_state_line())), _gsc_kb())


@router.callback_query(F.data == "setup:gsc_prop")
async def cb_gsc_prop(call: CallbackQuery, state: FSMContext):
    await ack(call)
    await state.set_state(SetupForm.gsc_property)
    await render(call, t("1️⃣ Пришли ресурс Search Console: <code>sc-domain:example.com</code> (доменный, покрывает поддомены) или <code>https://example.com/</code>."),
                 cancel_kb("setup:gsc"))


@router.message(SetupForm.gsc_property)
async def msg_gsc_prop(message: Message, state: FSMContext):
    prop = (message.text or "").strip()
    if not re.fullmatch(r"(sc-domain:[a-z0-9.-]+|https?://[^\s]+)", prop, re.I):
        await message.answer(t("Формат: <code>sc-domain:example.com</code> или <code>https://example.com/</code>"),
                             reply_markup=cancel_kb("setup:gsc"))
        return
    await state.clear()
    forget_probes()
    await integrations.set_value("gsc_property", prop)
    gsc.reset_token_cache()
    await message.answer(t("✅ Ресурс сохранён: <code>{prop}</code>\n{gsc_state_line}").format(prop=esc(prop), gsc_state_line=_gsc_state_line()),
                         reply_markup=_gsc_kb())


@router.callback_query(F.data == "setup:gsc_key")
async def cb_gsc_key(call: CallbackQuery, state: FSMContext):
    await ack(call)
    await state.set_state(SetupForm.gsc_key)
    await render(call, t("2️⃣ Пришли JSON-ключ сервис-аккаунта файлом (или вставь его текст)."),
                 cancel_kb("setup:gsc"))


@router.message(SetupForm.gsc_key)
async def msg_gsc_key(message: Message, state: FSMContext):
    raw = message.text or ""
    if message.document:
        if (message.document.file_size or 0) > 64 * 1024:
            await message.answer(t("Файл слишком большой для ключа сервис-аккаунта."), reply_markup=cancel_kb("setup:gsc"))
            return
        buf = await message.bot.download(message.document)
        raw = buf.read().decode("utf-8", errors="replace")
    await forget_secret(message)            # the file is in hand; the key must not stay in the chat
    creds = integrations.valid_gsc_key(raw)
    if not creds:
        await message.answer(t("Это не JSON-ключ сервис-аккаунта (нужны поля client_email и private_key)."),
                             reply_markup=cancel_kb("setup:gsc"))
        return
    await state.clear()
    forget_probes()
    await integrations.set_value("gsc_key", json.dumps(creds))
    gsc.reset_token_cache()
    if not integrations.gsc_property():
        await message.answer(t("✅ Ключ сохранён. Теперь укажи ресурс: «1️⃣ Указать ресурс»."),
                             reply_markup=_gsc_kb())
        return
    if await _gsc_probe():
        await message.answer(t("✅ Google Search Console подключён, API отвечает."),
                             reply_markup=back_button(*wizard_back()))
    else:
        await message.answer(t("Ключ сохранён, но API пока отвечает ошибкой. Чаще всего не сделан шаг 3: добавь <code>{client_email}</code> в пользователи ресурса в Search Console и нажми «{back}».").format(client_email=esc(creds.get('client_email', '')), back=t(wizard_back()[0])),
                             reply_markup=_gsc_kb())


@router.callback_query(F.data == "setup:gsc_off:ok")
async def cb_gsc_off(call: CallbackQuery):
    if not await _switch_off(call, "gsc", t("Отключено. ") + t(OLD_COPIES_NOTE)):
        return
    gsc.reset_token_cache()
    await show_checklist(call)


# ── Cloudflare wizard ────────────────────────────────────────────────────────

def _cf_kb() -> InlineKeyboardMarkup:
    buttons = [(t("🚀 Добавить deploy hook"), "setup:cf_hook"),
               (t("🧹 Токен для сброса кэша"), "setup:cf_token"),
               ("🆔 Zone ID", "setup:cf_zone")]
    if integrations.deploy_hooks():
        buttons.append((t("🤖 Что делаю сам"), "auto:menu"))
    if off := _off_button("cf"):
        buttons.append(off)
    return _guide_kb(*buttons)


def _cf_state_line() -> str:
    hooks = integrations.deploy_hooks()
    parts = [f"deploy hooks: {', '.join(sorted(hooks))}" if hooks else t("deploy hooks: нет"),
             t("сброс кэша: настроен") if integrations.cf_purge_configured() else t("сброс кэша: нет")]
    if hooks:
        parts.append(t("пересобираю сам: ") + (t("да, ") + automation.limit_text("redeploy")
                                            if integrations.auto_enabled("redeploy") else t("нет")))
    if any(integrations.source(k) == "off" for k in _OFF["cf"][0]):
        parts.append(OFF_LINE.rstrip("."))
    return " · ".join(parts)


@router.callback_query(F.data == "setup:cf")
async def cb_guide_cf(call: CallbackQuery):
    await ack(call)
    await render(call, (t("☁️ Cloudflare\n\n{cf_state_line}\n\n<b>Deploy hook</b> даёт кнопку «🚀 Пересобрать сайт» в тревогах. ⚠️ Пока пересборка не выключена, я и сам вызываю хук, когда сайт падает, — не чаще раза в час на хук и никогда на паузе; выключить — «🤖 Что делаю сам». Где взять: Cloudflare Pages → проект → Settings → Builds → Deploy hooks → Add. Пришли сюда «хост URL».\n\n<b>Сброс кэша</b> даёт кнопку «🧹»: API-токен с правами Zone → Read и Zone → Cache Purge — без первого Cloudflare не даст боту зону; «🧹 Токен для сброса кэша» откроет форму Cloudflare, где все нужные права уже отмечены, — и Zone ID со страницы Overview домена.\n\n<b>Журнал и деплои</b>: добавь тому же токену Account → Account Settings → Read и Account → Cloudflare Pages → Read — тогда я звоню об опасных изменениях в аккаунте (удалили запись DNS или правило переадресации, сменили DNSSEC, NS или режим SSL, создали API-токен, вошли с нового адреса), пишу в утренней сводке, сколько изменилось за сутки, и называю причину короткого простоя («деплой Pages … в 14:02»). С Zone → DNS → Read, Zone → Workers Routes → Read и Account → Workers Scripts → Read раз в сутки сверяю, что опубликовано, но не под присмотром, и звоню о записях DNS, через которые можно захватить поддомен. С Zone → Bot Management → Read вижу, пускает ли Cloudflare ИИ-ассистентов.").format(cf_state_line=esc(_cf_state_line()))), _cf_kb())


@router.callback_query(F.data == "setup:cf_hook")
async def cb_cf_hook(call: CallbackQuery, state: FSMContext):
    await ack(call)
    await state.set_state(SetupForm.cf_hook)
    await render(call, t("🚀 Пришли хост и URL deploy hook через пробел:\n<code>example.com https://api.cloudflare.com/client/v4/pages/webhooks/deploy_hooks/…</code>"),
                 cancel_kb("setup:cf"))


@router.message(SetupForm.cf_hook)
async def msg_cf_hook(message: Message, state: FSMContext):
    await forget_secret(message)
    parts = re.split(r"[\s=]+", (message.text or "").strip(), maxsplit=1)
    host = host_of("https://" + parts[0]) if parts and parts[0] else ""
    url = parts[1].strip() if len(parts) == 2 else ""
    if not host or "." not in host or not url.startswith("https://"):
        await message.answer(t("Формат: <code>example.com https://api.cloudflare.com/…</code>"),
                             reply_markup=cancel_kb("setup:cf"))
        return
    # A hook is keyed by the host of a site: one nobody opens would never fire.
    hosts = sorted({host_of(s["url"]) for s in await get_all_sites() if is_http_url(s["url"])})
    if host not in hosts:
        like = [h for h in hosts if h.endswith("." + host) or host.endswith("." + h)] or hosts
        hint = (t(" У тебя есть {items}: пришли «{like} URL».").format(items=esc(', '.join(like[:3])), like=esc(like[0])) if like
                else t(" Сначала добавь сайт, потом хук."))
        await message.answer(t("Ни один сайт не открывается по {host} — хук не сработал бы.{hint}").format(host=esc(host), hint=hint),
                             reply_markup=cancel_kb("setup:cf"))
        return
    await state.clear()
    forget_probes()
    await integrations.set_deploy_hook(host, url)
    await message.answer(t("✅ Deploy hook для {host} сохранён.\n{cf_state_line}").format(host=esc(host), cf_state_line=esc(_cf_state_line())),
                         reply_markup=_cf_kb())


@router.callback_query(F.data == "setup:cf_token")
async def cb_cf_token(call: CallbackQuery, state: FSMContext):
    await ack(call)
    await state.set_state(SetupForm.cf_token)
    kb = cancel_kb("setup:cf")
    kb.inline_keyboard.insert(0, [InlineKeyboardButton(text=t("↗️ Создать токен в Cloudflare"), url=cf_token_form_url())])
    await render(call, t(CF_TOKEN_ASK), kb)


@router.message(SetupForm.cf_token)
async def msg_cf_token(message: Message, state: FSMContext):
    await forget_secret(message)
    token = (message.text or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-]{30,100}", token):
        await message.answer(t("Не похоже на API-токен Cloudflare."), reply_markup=cancel_kb("setup:cf"))
        return
    answer = await cf_token_status(token)
    if answer is Probe.REJECTED:
        await message.answer(t("❌ Cloudflare не принял токен: нужен API-токен с правами Zone → Zone → Read и Zone → Cache Purge на зону сайта, скопированный целиком. Пришли другой, или «✖️ Отмена»."), reply_markup=cancel_kb("setup:cf"))
        return
    await state.clear()
    forget_probes()
    await integrations.set_value("cf_api_token", token)
    verdict =(t("✅ Токен сохранён, Cloudflare его принял.") if answer is Probe.OK else
               t("⚠️ Токен сохранил, но подтвердить не смог: Cloudflare не ответил (или это токен аккаунта) — проверю при первом сбросе кэша."))
    await message.answer(f"{verdict}\n{esc(_cf_state_line())}", reply_markup=_cf_kb())


@router.callback_query(F.data == "setup:cf_zone")
async def cb_cf_zone(call: CallbackQuery, state: FSMContext):
    await ack(call)
    await state.set_state(SetupForm.cf_zone)
    await render(call, t("🆔 Пришли Zone ID (32 hex-символа со страницы Overview домена в Cloudflare)."),
                 cancel_kb("setup:cf"))


@router.message(SetupForm.cf_zone)
async def msg_cf_zone(message: Message, state: FSMContext):
    zone = (message.text or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{32}", zone):
        await message.answer(t("Zone ID — это 32 hex-символа. Попробуй ещё раз:"), reply_markup=cancel_kb("setup:cf"))
        return
    await state.clear()
    forget_probes()
    await integrations.set_value("cf_zone_id", zone)
    # No live check: whether the token may read this zone shows at the first purge.
    await message.answer(t("✅ Zone ID сохранён — проверю при первом сбросе кэша.\n{cf_state_line}").format(cf_state_line=esc(_cf_state_line())),
                         reply_markup=_cf_kb())


@router.callback_query(F.data == "setup:cf_off:ok")
async def cb_cf_off(call: CallbackQuery):
    if await _switch_off(call, "cf", t("Отключено. ") + t(OLD_COPIES_NOTE)):
        await show_checklist(call)


# ── GitHub wizard ────────────────────────────────────────────────────────────

def _gh_kb() -> InlineKeyboardMarkup:
    buttons = [(t("🔑 Ввести токен"), "setup:gh_token"), (t("👤 Чьи репозитории"), "setup:gh_owner")]
    if off := _off_button("gh"):
        buttons.append(off)
    return _guide_kb(*buttons)


def _gh_state_line() -> str:
    src = integrations.source("github_token")
    token = {"bot": t("токен введён в боте"), "env": t("токен из .env"),
             "off": t("токен из .env отключён здесь")}.get(src, t("токена нет"))
    owner = integrations.github_owner()
    return t("{token} · репозитории: {words}").format(token=token, words=esc(owner) if owner else t("владельца токена"))


@router.callback_query(F.data == "setup:gh")
async def cb_guide_github(call: CallbackQuery):
    await ack(call)
    await render(call, (t("🐙 GitHub\n\n{gh_state_line}\n\nРаз в неделю, в воскресном отчёте — что прибрать в репозиториях: PR старше недели, лишние ветки, выключенное удаление веток после мержа, красный CI на основной ветке, репозитории, которые пропали, уязвимости от Dependabot. Только чтение; когда всё в порядке, раздела нет.\n\n1. <a href=\"https://github.com/settings/personal-access-tokens/new\">GitHub → Settings → Developer settings → Fine-grained tokens → Generate new token</a>.\n2. Repository access: <b>All repositories</b>. Permissions → Repository, всё <b>Read-only</b>: Metadata, Contents, Pull requests, Commit statuses; по желанию Dependabot alerts.\n3. «🔑 Ввести токен» — пришли его сюда, я проверю живым запросом и удалю сообщение.\n\nРепозитории организации: выбери её в Resource owner при создании токена и укажи её в «👤 Чьи репозитории».").format(gh_state_line=_gh_state_line())), _gh_kb())


@router.callback_query(F.data == "setup:gh_token")
async def cb_gh_token(call: CallbackQuery, state: FSMContext):
    await ack(call)
    await state.set_state(SetupForm.gh_token)
    await render(call, t("🔑 Пришли токен GitHub одним сообщением (начинается с <code>github_pat_</code>)."),
                 cancel_kb("setup:gh"))


@router.message(SetupForm.gh_token)
async def msg_gh_token(message: Message, state: FSMContext):
    await forget_secret(message)
    token = (message.text or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_]{30,255}", token):
        await message.answer(t("Не похоже на токен GitHub. Попробуй ещё раз:"), reply_markup=cancel_kb("setup:gh"))
        return
    answer, login = await github.check_token(token)
    if answer is Probe.REJECTED:
        await message.answer(t("❌ GitHub не принял токен. Проверь, что он скопирован целиком и не истёк, — и пришли другой, или «✖️ Отмена»."), reply_markup=cancel_kb("setup:gh"))
        return
    await state.clear()
    forget_probes()
    await integrations.set_value("github_token", token)
    if answer is Probe.UNREACHABLE:
        await message.answer(t(UNCHECKED_NOTE).format(service="GitHub"),
                             reply_markup=back_button(*wizard_back()))
        return
    await message.answer(t("✅ GitHub подключён: аккаунт {login}. Первый раздел придёт в воскресном отчёте — если будет что прибрать.").format(login=esc(login)),
                         reply_markup=back_button(*wizard_back()))


@router.callback_query(F.data == "setup:gh_owner")
async def cb_gh_owner(call: CallbackQuery, state: FSMContext):
    await ack(call)
    await state.set_state(SetupForm.gh_owner)
    await render(call, t("👤 Пришли логин пользователя или организации, чьи репозитории смотреть. <code>-</code> — репозитории владельца токена."), cancel_kb("setup:gh"))


@router.message(SetupForm.gh_owner)
async def msg_gh_owner(message: Message, state: FSMContext):
    owner = (message.text or "").strip().lstrip("@")
    if owner != "-" and not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})", owner):
        await message.answer(t("Логин GitHub — латиница, цифры и дефис, до 39 символов."), reply_markup=cancel_kb("setup:gh"))
        return
    await state.clear()
    forget_probes()
    await integrations.set_value("github_owner", None if owner == "-" else owner)
    await message.answer(t("✅ Сохранено: {gh_state_line}").format(gh_state_line=_gh_state_line()), reply_markup=_gh_kb())


@router.callback_query(F.data == "setup:gh_off:ok")
async def cb_gh_off(call: CallbackQuery):
    if await _switch_off(call, "gh", t("Отключено. ") + t(OLD_COPIES_NOTE)):
        await show_checklist(call)
