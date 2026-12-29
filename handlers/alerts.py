"""One-tap actions attached to alert messages: act:<action>:<site_id>.
Results go out as replies — the alert text itself stays intact and the
buttons remain usable. «🚀»/«🧹» change production: the first tap asks,
«Да» (act:ok:…) within automation.CONFIRM_TTL does — once, journaled."""

import contextlib
import json
from datetime import UTC, datetime, timedelta

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from botkit.delivery import details_tag

from db.database import DETAILS_MAX, get_active_incidents, get_alert_details, get_state, set_state
from db.letters import SHELF
from handlers.common import CANCEL, STALE_TAP, ack, cb_args, cb_int, render, site_by_cb
from monitors.availability import check_availability
from reports.formatter import incident_line
from services import automation, humanize, maintenance, notifier, settings
from services.actions import purge_cf_cache, trigger_redeploy
from services.screenshots import fetch_screenshot
from utils.clock import now_local, stamp
from utils.i18n import t
from utils.text import esc
from utils.urls import host_of, is_web_page, short_host, site_label

router = Router(name="alerts")

# «🚀»/«🧹» change production: the first tap asks, «Да» within CONFIRM_TTL does.
_CONFIRM = {
    "redeploy": ("🚀 Да, пересобрать",
                 "🚀 Пересобрать {label}? Cloudflare Pages выложит то, что сейчас лежит в ветке сайта, "
                 "сборка займёт 1–2 минуты."),
    "purge": ("🧹 Да, сбросить кэш",
              "🧹 Сбросить кэш Cloudflare для {host}? Первые посетители после сброса пойдут мимо кэша "
              "прямо на сервер сайта."),
}


def _target(action: str, url: str) -> str:
    """What the double-tap guard and the journal key the action by: the hook
    for a rebuild (never its secret address), the host for a purge."""
    return (automation.redeploy_target(url) or host_of(url)) if action == "redeploy" else host_of(url)


async def _ask(call: CallbackQuery, action: str, site: dict):
    url = site["url"]
    button, question = (t(x) for x in _CONFIRM[action])
    text = question.format(label=esc(site_label(url)), host=esc(host_of(url)))
    if action == "redeploy":
        done = await automation.last_auto("redeploy", _target(action, url), automation.BUDGETS["redeploy"][1])
        if done:
            text += "\n" + t("Я уже пересобирал его сам в {done}.").format(done=done)
    stamp = int(datetime.now(UTC).timestamp())
    await call.message.answer(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=button, callback_data=f"act:ok:{action}:{site['id']}:{stamp}"),
        InlineKeyboardButton(text=t(CANCEL), callback_data=f"act:no:{site['id']}")]]))


GONE = "Подробностей уже нет: храню их для последних {n} тревог."


@router.callback_query(F.data.startswith(SHELF))
async def cb_digest_line(call: CallbackQuery):
    """«ℹ️ N» under a digest: the message of that line, whole and with its
    buttons, comes below; the digest stays as it is."""
    opened = await notifier.open_line(call.data)
    if opened is None:
        await ack(call, t(GONE).format(n=DETAILS_MAX), show_alert=True)
    elif opened:
        await ack(call)
    else:
        await ack(call, t("Telegram не принял сообщение — нажми ещё раз."), show_alert=True)


@router.callback_query(F.data.startswith(notifier.MORE))
async def cb_alert_more(call: CallbackQuery):
    """«ℹ️ Подробнее» under a short 🟠 alert (~/BOT_PRINCIPLES.md §3): the
    same message grows to the full form kept when it was sent, the button
    goes, the others stay. «:d» — the «ℹ️ N» of a digest sent before 4.5.0."""
    parts = call.data.split(":")
    details_id = cb_int(parts[1]) if len(parts) > 2 else None
    text = await get_alert_details(details_id) if details_id is not None else None
    if text and details_tag(text) != parts[2]:
        text = None         # the number was given again after a restore: not this alert's details
    if not text:
        await ack(call, t(GONE).format(n=DETAILS_MAX),
                  show_alert=True)
        return
    await ack(call)
    message = call.message
    if message is None:
        return
    if parts[-1] == "d" or not hasattr(message, "edit_text"):    # a digest, or too old to grow
        await message.answer(text)
        return
    rows = [[b for b in row if b.callback_data != call.data] for row in
            (message.reply_markup.inline_keyboard if message.reply_markup else [])]
    rows = [row for row in rows if row]
    first = (message.text or "").split("\n", 1)[0]
    late = f"{first}\n\n" if first.startswith(("🕒", "⏳")) else ""     # when it should have arrived stays
    try:
        await message.edit_text(late + text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows) if rows else None)
    except TelegramBadRequest as e:
        if "not modified" not in str(e):
            await message.answer(text)          # the message can no longer be edited: below it


# Registered BEFORE cb_alert_action: its F.data.startswith("act:") would take «act:ok:…» first.
@router.callback_query(F.data.startswith("act:ok:"))
async def cb_alert_confirmed(call: CallbackQuery):
    """act:ok:<redeploy|purge>:<site_id>:<unix time of the question>."""
    parts = (call.data or "").split(":")
    if len(parts) != 5 or parts[2] not in _CONFIRM or cb_int(parts[3]) is None or cb_int(parts[4]) is None:
        await ack(call, t("Не понял действие"), show_alert=True)
        return
    action, sid, asked = parts[2], parts[3], int(parts[4])
    if not await ack(call, t("Запускаю…")):
        await call.message.answer(t(STALE_TAP))
        return
    site = await site_by_cb(sid)
    if not site:
        await call.message.answer(t("Сайт не найден или убран из мониторинга — ничего не делаю."))
        return
    if datetime.now(UTC).timestamp() - asked > automation.CONFIRM_TTL.total_seconds():
        await call.message.answer(t("⌛ Этот вопрос устарел — нажми кнопку под тревогой ещё раз."))
        return
    url = site["url"]
    row, why = await automation.tap(action, _target(action, url), label=host_of(url))
    if row is None:
        await call.message.answer(t("⏳ Не запускаю второй раз: {why}.").format(why=esc(why)))
        return
    # The hook may take up to 30 s: a line that says so at once, replaced by the outcome.
    status = await call.message.answer(t("⏳ Запускаю пересборку…") if action == "redeploy" else t("⏳ Сбрасываю кэш…"))
    if action == "redeploy":
        res = await trigger_redeploy(url)
        text = ("🚀 " if res.ok else "❌ ") + res.text
    else:
        text = await purge_cf_cache(url)
    await automation.finish(row, text)
    await status.edit_text(text)


def _until_morning_min() -> int:
    """Minutes from now to the next morning digest (the pause's ceiling is a day)."""
    now = now_local()
    target = now.replace(hour=settings.morning_hour(), minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return max(1, min(24 * 60, int((target - now).total_seconds() // 60) + 1))


def fix_more_kb(site_id: int) -> InlineKeyboardMarkup:
    """Under «🔧 Понял, ты чинишь …»: an hour is the default, not the only
    length — a longer pause, or the end of it, without the site card."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("🔧 2 часа"), callback_data=f"pause:{site_id}:120"),
         InlineKeyboardButton(text=t("🔧 До утра"), callback_data=f"pause:{site_id}:{_until_morning_min()}"),
         InlineKeyboardButton(text=t("✅ Починил"), callback_data=f"pause:{site_id}:off")]])


async def _quiet_hour(site_id: int):
    """«🔧 Я чиню»: FIX_MINUTES without messages about the site and without
    escalation reminders; the checks go on, the ✅ ends the silence."""
    await maintenance.pause_site(site_id, maintenance.FIX_MINUTES)
    until = datetime.now(UTC) + timedelta(minutes=maintenance.FIX_MINUTES)
    for inc in await get_active_incidents():
        if inc["site_id"] == site_id:
            await set_state(f"ack:{inc['id']}", until.isoformat())


@router.callback_query(F.data.startswith("grp:"))
async def cb_alert_group(call: CallbackQuery):
    """Buttons of a message about several sites at once (reports.scheduler,
    GROUP_FROM): grp:list:<id> — the sites one by one, below the alert;
    grp:fix:<id> — «🔧 Я чиню» for all of them."""
    args = cb_args(call, 2)
    raw = await get_state(f"alert_group:{args[1]}") if args and cb_int(args[1]) is not None else None
    try:
        ids = [int(i) for i in json.loads(raw)] if raw else []
    except (ValueError, TypeError):
        ids = []
    by_id = {inc["id"]: inc for inc in await get_active_incidents()}
    group = [by_id[i] for i in ids if i in by_id]
    if not group:
        await ack(call, t("Все сайты из этой тревоги уже открываются") if raw else t("Тревога устарела — открой «📋 Дела»"),
                  show_alert=True)
        return
    if args[0] == "fix":
        if not await ack(call, t("Понял, молчу {length}").format(length=maintenance.fix_length())):
            await call.message.answer(t(STALE_TAP))
            return
        for site_id in dict.fromkeys(inc["site_id"] for inc in group):
            await _quiet_hour(site_id)
        length = maintenance.fix_length()
        await call.message.answer(t("🔧 Понял, ты чинишь: {items}. {capitalize} не пишу про них, проверки продолжаются. Поднимутся раньше — сразу напишу и сниму тишину.").format(items=esc(', '.join(site_label(inc['url']) for inc in group)), capitalize=length.capitalize()))
        return
    await ack(call)
    lines = [f"{n}. 🔴 {esc(incident_line(inc))}" for n, inc in enumerate(group, 1)]
    if len(group) <= GROUP_ROWS_MAX:
        # A row per site with the alert's own actions: what the single
        # alert gives in one tap, the group used to hide behind «ℹ️».
        rows = []
        for n, inc in enumerate(group, 1):
            row = [InlineKeyboardButton(text=f"ℹ️ {n}", callback_data=f"inc_explain:{inc['id']}:a"),
                   InlineKeyboardButton(text=f"🔄 {n}", callback_data=f"act:recheck:{inc['site_id']}")]
            if is_web_page(inc["url"], inc.get("http_method")):
                row.append(InlineKeyboardButton(text=f"📸 {n}", callback_data=f"act:shot:{inc['site_id']}"))
            row.append(InlineKeyboardButton(text=f"🔧 {n}", callback_data=f"act:fix:{inc['site_id']}"))
            rows.append(row)
        note = t("\n\nПо номеру: ℹ️ что это и что делать, 🔄 проверить снова, 📸 как выглядит сайт, 🔧 я чиню — {length} тишины.").format(length=maintenance.fix_length())
    else:
        buttons = [InlineKeyboardButton(text=f"ℹ️ {n}", callback_data=f"inc_explain:{inc['id']}:a")
                   for n, inc in enumerate(group, 1)]
        rows = [buttons[i:i + 4] for i in range(0, len(buttons), 4)]
        note = t("\n\nНомер — что делать с этим сайтом: «🔧 Я чиню», «🔄 Проверить снова», «✓ Закрыть».")
    await call.message.answer("\n".join(lines) + note, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


# A group list gets a row of actions per site up to this many sites; past
# it, only the «ℹ️» buttons — 12 rows of four is a screen, not a keyboard.
GROUP_ROWS_MAX = 12
# Long buttons under way, by (action, site id): a second tap while the
# first is still running gets a toast, not a second run.
_busy: set[tuple[str, int]] = set()


@router.callback_query(F.data.startswith("act:"))
async def cb_alert_action(call: CallbackQuery):
    args = cb_args(call, 2)
    if not args:
        await ack(call, t("Не понял действие"), show_alert=True)
        return
    action, sid = args
    site = await site_by_cb(sid)
    if not site:
        await ack(call, t("Сайт не найден или убран из мониторинга"), show_alert=True)
        return
    url = site["url"]
    label = esc(site_label(url))
    if action in ("recheck", "shot"):
        if (action, site["id"]) in _busy:
            await ack(call, t("Уже проверяю — ответ будет в чате"))
            return
        _busy.add((action, site["id"]))
        try:
            await _recheck(call, site) if action == "recheck" else await _shot(call, site)
        finally:
            _busy.discard((action, site["id"]))
    elif action == "fix":
        # An old alert about a site that opens by now: a pause would mute the
        # next real fall for an hour. Pages with errors (deep) are still a fix.
        if not any(i["site_id"] == site["id"] and i["check_type"] in ("availability", "deep")
                   for i in await get_active_incidents()):
            await ack(call, t("Сайт сейчас работает — пауза не нужна. Чинишь что-то другое — поставь паузу на карточке сайта."), show_alert=True)
            return
        length = maintenance.fix_length()
        # ack FIRST: a tap that waited out a restart in Telegram's queue must
        # not put an hour of silence on the site behind the owner's back.
        if not await ack(call, t("Понял, молчу {length}").format(length=length)):
            await call.message.answer(t(STALE_TAP))
            return
        await _quiet_hour(site["id"])
        await call.message.answer(t("🔧 Понял, ты чинишь {label}. {capitalize} не пишу про него, проверки продолжаются. Поднимется раньше — сразу напишу и сниму тишину.").format(label=label, capitalize=length.capitalize()),
                                  reply_markup=fix_more_kb(site["id"]))
    elif action in _CONFIRM:
        await ack(call)
        await _ask(call, action, site)
    elif action == "no":
        await ack(call)
        await render(call, t("✖️ Хорошо, ничего не делаю."))
    else:
        await ack(call, t("Неизвестное действие"), show_alert=True)


async def _recheck(call: CallbackQuery, site: dict):
    """«🔍»: a line below the alert at once (the check takes up to half a
    minute on a dead host), then the same line becomes the outcome."""
    url, label = site["url"], esc(site_label(site["url"]))
    await ack(call)
    status = await call.message.answer(t("⏳ Проверяю {label}…").format(label=label))
    r = await check_availability(url, manage=False)
    speed = f" {humanize.speed(r.response_time_ms)}" if r.response_time_ms is not None else ""
    if r.ok:
        text = (t("✅ {label} сейчас открывается{speed}.").format(label=label, speed=speed) if is_web_page(url, site.get("http_method"))
                else t("✅ {label} сейчас отвечает{speed}.").format(label=label, speed=speed))
    elif r.transient:
        text = t("⚠️ {label}: проверить сейчас не могу — {why}.").format(label=label, why=esc(humanize.describe_error(r.error)))
    else:
        text = t("🔴 {label} всё ещё не открывается: {why}.").format(label=label, why=esc(humanize.describe_error(r.error)))
    await status.edit_text(text)


async def _shot(call: CallbackQuery, site: dict):
    """«📸»: the screenshot service may take minutes — said below the alert,
    not in a toast that promises 15 seconds."""
    url = site["url"]
    if not is_web_page(url, site.get("http_method")):
        await ack(call, t("Здесь нет страницы, которую можно сфотографировать: это API или порт"), show_alert=True)
        return
    await ack(call)
    status = await call.message.answer(t("📸 Делаю снимок — до нескольких минут"))
    with contextlib.suppress(Exception):
        await call.bot.send_chat_action(call.message.chat.id, "upload_photo")
    image, reason = await fetch_screenshot(url)
    if image:
        await call.message.answer_photo(
            BufferedInputFile(image, filename="screenshot.png"),
            caption=f"📸 {esc(short_host(url))} · {stamp(now_local())}")
        with contextlib.suppress(TelegramAPIError):
            await status.delete()
    else:
        await status.edit_text(t("❌ Не получилось сделать снимок {host}: {reason}.").format(host=esc(short_host(url)), reason=esc(reason)))
