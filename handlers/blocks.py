"""The full page of a main-screen block — one tap, everything at once:
🤖 bots and the bot's own systems, 📣 what another bot sees. The 🌐 sites
block opens the site cards (handlers.sites), 🖥 servers handlers.menu."""

from datetime import UTC, datetime, timedelta

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from handlers.common import STALE_TAP, ack, cb_int, render
from reports.scheduler import PULLED_FRESH_HOURS, backup_info, pulled_at, send_copy_to_owner
from services import billing, deadlines, heartbeats, settings, updates
from services.heartbeats import job_states
from utils.clock import stamp
from utils.i18n import fmt_duration, t
from utils.text import esc, parse_iso_utc

router = Router(name="blocks")

def _home() -> InlineKeyboardButton:
    return InlineKeyboardButton(text=t("🏠 Главная"), callback_data="menu_main")


async def backup_state() -> tuple[str, str, str]:
    """(icon, a few words for the main screen, the full line for the page)
    of the bot's own database backup — the one thing about it that matters:
    is there a fresh copy, and is one off the bot's host. A server that
    took it by its address once is expected every night after."""
    backup = backup_info()
    if backup is None:
        return "⏳", t("первая — сегодня ночью"), t("⏳ Резервная копия базы — первую сделаю сегодня ночью.")
    age_h = (datetime.now(UTC) - backup[1]).total_seconds() / 3600
    when = stamp(backup[1])
    if age_h >= 36:
        return ("🟠", t("последняя {when}").format(when=when),
                t("🟠 Резервная копия базы — последняя {when}: ночные копии не делаются. Чаще всего "
                  "кончилось место на диске.").format(when=when))
    pulled = await pulled_at()
    if pulled and datetime.now(UTC) - pulled >= timedelta(hours=PULLED_FRESH_HOURS):
        took = stamp(pulled, day=True)
        return ("🟠", t("сервер не забирает с {when}").format(when=took),
                t("🟠 Резервная копия базы — {when}, но сервер, который забирал её по адресу из «💾 Копия базы», "
                  "не приходил с {took}: копии вне Railway нет. Проверь ночную задачу на нём "
                  "(на Zima — backup.sh).").format(when=when, took=took))
    if pulled:
        took = stamp(pulled)
        return ("✅", t("{when}, сервер забрал в {took}").format(when=when, took=took),
                t("✅ Резервная копия базы — {when}. Делаю каждую ночь; сервер забрал её в {took} — "
                  "в Telegram по воскресеньям не присылаю, пока он забирает.").format(when=when, took=took))
    weekly = (t("по воскресеньям присылаю тебе в личку — без ключей подключений") if settings.weekly_backup()
              else t("в Telegram не присылаю (включить — «⚙️ Настройки → 💾 Копия базы»)"))
    return "✅", when, t("✅ Резервная копия базы — {when}. Делаю каждую ночь, {weekly}.").format(when=when, weekly=weekly)


async def bots_page() -> tuple[str, InlineKeyboardMarkup]:
    jobs = await job_states()
    watchdog = await heartbeats.watchdog()
    lines = [t("🤖 Боты и задачи"), ""]
    if jobs:
        lines += [heartbeats.digest_line(j)[0] for j in jobs]
    else:
        lines.append(t("Ботов и задач по расписанию пока нет. Добавь — и я скажу, если они замолчат."))
    lines += ["", heartbeats.watchdog_digest_line(watchdog)[0], (await backup_state())[2]]
    if await updates.deploy_problem():
        lines.append(t("🟠 Новая версия бота не запустилась — работаю на прежней. Лог сборки — в сообщении «Новая версия бота не запустилась»."))
    job_buttons = [InlineKeyboardButton(text=f"⚙️ {j.name}", callback_data=f"hb_show:{j.name}")
                   for j in jobs if len(f"hb_show:{j.name}".encode()) <= 64]
    rows = [job_buttons[i:i + 2] for i in range(0, len(job_buttons), 2)]
    rows.append([InlineKeyboardButton(text=t("🛡 Подключить сторожа") if watchdog is None else t("🛡 Сторож"),
                                      callback_data="setup:watchdog")])
    rows.append([InlineKeyboardButton(text=t("💾 Скачать копию базы"), callback_data="sys:backup")])
    rows.append([InlineKeyboardButton(text=t("➕ Бот или задача"), callback_data="hb_add"), _home()])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "blk:bots")
async def cb_bots(call: CallbackQuery):
    await ack(call)
    await render(call, *await bots_page())


async def ends_page(wanted: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    """📅 Every date the bot reminds of (services.deadlines), the nearest
    first; as many as fit one message to a page (blk:ends:<page>)."""
    pages = await deadlines.pages(billing.today()) or [[t("Сроков пока нет.")]]
    page = min(max(wanted, 0), len(pages) - 1)
    nav = [InlineKeyboardButton(text=arrow, callback_data=f"blk:ends:{n}")
           for arrow, n in (("◀", page - 1), ("▶", page + 1)) if 0 <= n < len(pages)]
    head = t("📅 Сроки") + (t(" · страница {n} из {pages}").format(n=page + 1, pages=len(pages)) if nav else "")
    return ("\n".join([head, "", *pages[page], "",
                       t("Напомню за 14, 7, 3 и 1 день и в последний день. Продлишь — дата сдвинется сама, а из файла "
                         "оплат — когда поправишь её там.")]),
            InlineKeyboardMarkup(inline_keyboard=[*([nav] if nav else []), [_home()]]))


@router.callback_query(F.data.startswith("blk:ends"))
async def cb_ends(call: CallbackQuery):
    await ack(call)
    await render(call, *await ends_page(cb_int(call.data.removeprefix("blk:ends").lstrip(":")) or 0))


@router.callback_query(F.data == "sys:backup")
async def cb_backup_now(call: CallbackQuery):
    """A fresh copy, now — not last night's: its own file, so the nightly
    ones stay as they were; to the owner's private chat only, without
    tokens and secrets (reports.scheduler.send_copy_to_owner). A double tap
    is safe: the copies are made one after another."""
    if not await ack(call, t("Делаю копию…")):
        await call.message.answer(t(STALE_TAP))
        return
    problem = await send_copy_to_owner(
        t("💾 Копия базы бота на {time}: сайты, настройки, история. Ключей подключений и секретов в ней нет. Чтобы восстановить — пришли мне этот файл.").format(time=stamp(datetime.now(UTC))))
    if call.message is not None:
        await call.message.answer(t("❌ Копию не прислал: {problem}.").format(problem=esc(problem)) if problem
                                  else t("💾 Прислал копию тебе в личку."))


@router.callback_query(F.data.startswith("blk:seen:"))
async def cb_seen(call: CallbackQuery):
    """What another bot sees — its lines in full, when it last said so, and
    the way to its own screens (charts, security)."""
    name = call.data.split(":", 2)[2]
    job = next((j for j in await job_states() if j.name == name), None)
    status = await heartbeats.job_status(name) if job else None
    if not job or not status:
        await ack(call, t("Этот бот больше ничего не присылает"), show_alert=True)
        return
    await ack(call)
    at = parse_iso_utc(status.get("at"))
    ago = t(", {duration} назад").format(duration=fmt_duration((datetime.now(UTC) - at).total_seconds() / 60)) if at else ""
    lines = [t("{status_title} · от {name}{ago}").format(status_title=esc(heartbeats.status_title(job, status)), name=esc(name), ago=ago), ""]
    lines += [f"{icon} {esc(item)} — {esc(text)}" for icon, item, text in heartbeats.status_items(job, status)]
    lines += ["", t("Подробности — графики, тревоги, безопасность аккаунтов — в самом {name}.").format(name=esc(name))]
    rows = []
    if status.get("open_url"):
        rows.append([InlineKeyboardButton(text=t("↗️ Открыть {name}").format(name=name), url=status["open_url"])])
    rows.append([InlineKeyboardButton(text=f"⚙️ {name}", callback_data=f"hb_show:{name}"), _home()])
    await render(call, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))

