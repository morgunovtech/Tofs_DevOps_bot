"""The sections of the main screen — 🤖 bots, 🖥 machines, 💾 copies, 📅
dates — and the card of one bot or machine, with the same rows on each:
Работает / Снаружи / Копия / Сроки. 🌐 sites are handlers.sites."""

from datetime import UTC, datetime

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from handlers.common import STALE_TAP, ack, cb_int, render
from handlers.overview import End, View, card_of, gather
from reports.scheduler import send_copy_to_owner
from reports.weekly import build_weekly_report
from services import deadlines, heartbeats, outside, servers
from services.heartbeats import Job, job_states
from utils.clock import stamp
from utils.i18n import fmt_duration, t
from utils.text import chunks, day_words, esc, parse_iso_utc
from utils.urls import site_label

router = Router(name="blocks")


def _home() -> InlineKeyboardButton:
    return InlineKeyboardButton(text=t("🏠 Главная"), callback_data="menu_main")


# ── One card for a bot, a machine, a backup job: the same rows everywhere ────

def _job_row(job: str, icon: str, name: str) -> list[InlineKeyboardButton]:
    data = card_of(job)
    return [InlineKeyboardButton(text=f"{icon} {name}"[:60], callback_data=data)] if data else []


def _row(icon: str, name: str, words: str) -> str:
    return f"{icon} <b>{name}</b> — {esc(words)}"


def _copy_row(v: View, job: str | None) -> str:
    mine = [c for c in v.copies if job and c.job == job]
    if not mine:
        return _row("ℹ️", t("Копия"), t("в отчёте о ней ничего нет"))
    # «Zima: Копия B2» — on Zima's own card its name is not said again.
    return _row(servers.worst(c.icon for c in mine), t("Копия"),
                "; ".join(f"{c.name.split(': ', 1)[-1]}: {c.words}" for c in mine))


def _end_row(v: View, job: str | None, urls: list[str] = ()) -> str:
    mine = [e for e in v.ends if (job and e.job == job) or set(e.checks) & set(urls)]
    if not mine:
        return _row("ℹ️", t("Сроки"), t("ничего не заканчивается"))
    first = mine[0]
    more = t(" и ещё {n}").format(n=len(mine) - 1) if len(mine) > 1 else ""
    return _row(servers.worst(e.icon for e in mine if e.icon != "🔕"), t("Сроки"),
                f"{first.name.split(' · ', 1)[-1]}, {day_words(first.until, year=True)}{more}")


def _outside_row(v: View, s: servers.Server) -> tuple[str, outside.Verdict | None]:
    key = outside.key_of(s)
    if key is None:
        return _row("ℹ️", t("Снаружи"), t("адрес держит Railway, лишнего он не открывает")), None
    verdict = v.outside.get(key)
    if verdict is None:
        verdict = outside.unknown() if s.sites or s.job in v.server_jobs else None
    if verdict is None:
        return _row("ℹ️", t("Снаружи"), t("не проверяю — это не сервер")), None
    return _row(verdict.icon, t("Снаружи"), verdict.words), verdict


def _back(section: str) -> list[InlineKeyboardButton]:
    label, data = {"bots": ("← Боты", "blk:bots"), "machines": ("← Машины", "blk:servers"),
                   "copies": ("← Копии", "blk:copies")}[section]
    return [InlineKeyboardButton(text=t(label), callback_data=data), _home()]


def machine_card(v: View, s: servers.Server) -> tuple[str, InlineKeyboardMarkup]:
    outside_line, verdict = _outside_row(v, s)
    job = s.job
    own = job is None and not s.sites
    lines = [f"🖥 <b>{esc(s.name)}</b>", "", _row(s.icon, t("Работает"), s.words),
             *(f"    {icon} {esc(name)} — {esc(text)}" for icon, name, text in s.problems), outside_line]
    if own:
        lines += [_row(v.backup[0], t("Копия"), v.backup[1]), _end_row(v, None)]
    else:
        lines += [_copy_row(v, job), _end_row(v, job, [x["url"] for x in s.sites])]
    rows = []
    if verdict and verdict.bad:
        rows.append([outside.allow_button(outside.key_of(s), verdict.bad, ":m")])
    if s.items and job:
        rows.append([InlineKeyboardButton(text=t("📋 Все проверки: {n}").format(n=len(s.items)),
                                          callback_data=f"blk:seen:{job}")])
    icons = {site["id"]: icon for site, icon, _ in v.states}
    rows += [[InlineKeyboardButton(text=f"{icons.get(x['id'], '')} {site_label(x['url'])}".strip(),
                                   callback_data=f"check_site:{x['id']}")] for x in s.sites]
    if job:
        rows.append([InlineKeyboardButton(text=t("⚙️ Связь и раздел"), callback_data=f"hb_show:{job}")])
    if own:
        rows.append([InlineKeyboardButton(text=t("💾 Скачать копию базы"), callback_data="sys:backup")])
    rows.append(_back("machines"))
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


def job_card(v: View, job: Job) -> tuple[str, InlineKeyboardMarkup]:
    """A bot or a backup job. Its report says more than «на связи»: it goes under the first row."""
    section, r = v.sections[job.name], v.reports.get(job.name)
    icon, words, bad = servers.report_line(r) if r else (job.icon, job.state, [])
    title = servers.plain_title(r.title).split(" · ")[0] if r else job.name
    if r and servers.in_touch(job) and icon != "🔴":
        words = f"{job.state}; {words}" if words != job.state else words
    lines = [f"{'💾' if section == 'copies' else '🤖'} <b>{esc(title)}</b>", "", _row(icon, t("Работает"), words),
             *(f"    {i} {esc(name)} — {esc(text)}" for i, name, text in bad)]
    if section != "copies":         # the job is the copy itself there
        lines.append(_copy_row(v, job.name))
    lines.append(_end_row(v, job.name))
    rows = []
    key = outside.job_key(job.name)
    if verdict := v.outside.get(key):       # a server moved to this section
        lines.append(_row(verdict.icon, t("Снаружи"), verdict.words))
        if verdict.bad:
            rows.append([outside.allow_button(key, verdict.bad)])
    if r and r.items:
        rows.append([InlineKeyboardButton(text=t("📋 Все проверки: {n}").format(n=len(r.items)),
                                          callback_data=f"blk:seen:{job.name}")])
    rows += [[InlineKeyboardButton(text=t("⚙️ Связь и раздел"), callback_data=f"hb_show:{job.name}")], _back(section)]
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data.startswith("ent:"))
async def cb_entity(call: CallbackQuery):
    """ent:j:<job> · ent:s:<id of one of a server's checks> · ent:r — the bot's own host."""
    _, kind, *rest = call.data.split(":", 2)
    arg = rest[0] if rest else ""
    v = await gather()
    if kind == "j":
        job = next((j for j in v.jobs if j.name == arg), None)
        server = next((s for s in v.servers if s.job == arg), None) if job else None
        screen = machine_card(v, server) if server else job_card(v, job) if job else None
    else:
        server = next((s for s in v.servers if (kind == "r" and s.job is None and not s.sites)
                       or (kind == "s" and cb_int(arg) in [x["id"] for x in s.sites])), None)
        screen = machine_card(v, server) if server else None
    if screen is None:
        await ack(call, t("Этого в списке уже нет"), show_alert=True)
        return
    await ack(call)
    await render(call, *screen)


# ── The whole weekly report, from the button under its summary ───────────────

@router.callback_query(F.data.startswith("weekly:full"))
async def cb_week(call: CallbackQuery):
    await ack(call, t("Собираю — до минуты…"))
    text, speed = await build_weekly_report()
    if speed:
        text += "\n\n" + "\n".join([t("⏱ Скорость за неделю — где она менялась:"), *speed])
    parts = chunks(text)
    for part in parts[:-1]:
        await call.message.answer(part)
    await call.message.answer(parts[-1], reply_markup=InlineKeyboardMarkup(inline_keyboard=[[_home()]]))


# ── The sections ─────────────────────────────────────────────────────────────

def _job_icon(v: View, job: Job) -> str:
    """The same as on its card: a mark in time says nothing of a 🔴 in the report."""
    r = v.reports.get(job.name)
    return servers.report_line(r)[0] if r else job.icon


def _job_line(v: View, job: Job) -> str:
    icon = _job_icon(v, job)
    if icon == job.icon:
        return heartbeats.digest_line(job)[0]
    return f"{icon} {esc(job.name)} — {esc(servers.report_line(v.reports[job.name])[1])}"


async def bots_page() -> tuple[str, InlineKeyboardMarkup]:
    v = await gather()
    jobs = v.in_section("bots")
    lines = [t("🤖 Боты"), ""]
    if jobs:
        lines += [_job_line(v, j) for j in jobs]
    else:
        lines.append(t("Ботов и задач по расписанию пока нет. Добавь — и я скажу, если они замолчат."))
    lines += ["", heartbeats.watchdog_digest_line(v.watchdog)[0]]
    if v.deploy:
        lines.append(t("🟠 Новая версия бота не запустилась — работаю на прежней. Лог сборки — в сообщении «Новая версия бота не запустилась»."))
    buttons = [b for j in jobs for b in _job_row(j.name, _job_icon(v, j), j.name)]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    rows.append([InlineKeyboardButton(text=t("🛡 Подключить сторожа") if v.watchdog is None else t("🛡 Сторож"),
                                      callback_data="setup:watchdog")])
    rows.append([InlineKeyboardButton(text=t("➕ Бот или задача"), callback_data="hb_add"), _home()])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "blk:bots")
async def cb_bots(call: CallbackQuery):
    await ack(call)
    await render(call, *await bots_page())


async def machines_page() -> tuple[str, InlineKeyboardMarkup]:
    """A line each; the report, the ports and the dates are on the card."""
    v = await gather()
    lines, rows = [t("🖥 Машины"), ""], []
    for s in v.servers:
        lines.append(f"{s.icon} <b>{esc(s.name)}</b> — {esc(s.words)}")
        key = outside.key_of(s)
        verdict = v.outside.get(key) if key else None
        if verdict and verdict.bad:
            lines.append(f"    {verdict.icon} {esc(verdict.words)}")
        data = card_of(s.job) if s.job else f"ent:s:{s.sites[0]['id']}" if s.sites else "ent:r"
        if data:
            icon = servers.worst([s.icon, *([verdict.icon] if verdict and verdict.bad else [])])
            rows.append(InlineKeyboardButton(text=f"{icon} {s.name}"[:60], callback_data=data))
    rows = [rows[i:i + 2] for i in range(0, len(rows), 2)]
    if not v.servers:
        lines.append(t("Машин пока нет. Машина — это проверка порта (tcp://адрес:порт) или ping, "
                       "либо бот или задача, чей отчёт помечен как сервер."))
    lines += ["", t("Дважды в день смотрю снаружи, не открыт ли у серверов лишний порт.")]
    rows.append([InlineKeyboardButton(text=t("➕ Проверка порта"), callback_data="site_add"), _home()])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "blk:servers")
async def cb_machines(call: CallbackQuery):
    await ack(call)
    await render(call, *await machines_page())


async def copies_page() -> tuple[str, InlineKeyboardMarkup]:
    """💾 Every backup in one list, wherever it is made and whoever reports it."""
    v = await gather()
    lines = [t("💾 Копии"), "", *(f"{c.icon} <b>{esc(c.name)}</b> — {esc(c.words)}" for c in v.copies)]
    if len(v.copies) == 1:
        lines += ["", t("Здесь появятся и другие копии: строки о них я беру из отчётов машин и ботов. Задачу, которая "
                        "делает копию, можно перенести сюда на её карточке: «⚙️ Связь и раздел».")]
    buttons, seen = [], set()
    for c in v.copies:
        if c.job and c.job not in seen:
            seen.add(c.job)
            buttons += _job_row(c.job, servers.worst(x.icon for x in v.copies if x.job == c.job), c.name.split(": ")[0])
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    rows.append([InlineKeyboardButton(text=t("💾 Скачать копию базы"), callback_data="sys:backup"), _home()])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "blk:copies")
async def cb_copies(call: CallbackQuery):
    await ack(call)
    await render(call, *await copies_page())


def _end_line(e: End) -> str:
    line = f"{e.icon} {day_words(e.until, year=True)} · <b>{esc(e.name)}</b> — {esc(e.words)}"
    return line + ("\n   ↳ " + t("Что сделать: {todo}.").format(todo=esc(e.todo.rstrip("."))) if e.todo else "")


async def ends_page(wanted: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    """📅 Every date — payments, domains, certificates, tokens — the nearest
    first; as many as fit one message to a page (blk:ends:<page>)."""
    v = await gather()
    pages = deadlines.groups([*map(_end_line, v.ends), *await deadlines.unknown()], str) or [[t("Сроков пока нет.")]]
    page = min(max(wanted, 0), len(pages) - 1)
    nav = [InlineKeyboardButton(text=arrow, callback_data=f"blk:ends:{n}")
           for arrow, n in (("◀", page - 1), ("▶", page + 1)) if 0 <= n < len(pages)]
    head = t("📅 Сроки") + (t(" · страница {n} из {pages}").format(n=page + 1, pages=len(pages)) if nav else "")
    return ("\n".join([head, "", *pages[page], "",
                       t("Напомню заранее. Продлишь — дата сдвинется сама; ту, что из файла оплат, поправь в файле.")]),
            InlineKeyboardMarkup(inline_keyboard=[
                *([nav] if nav else []),
                [InlineKeyboardButton(text=t("💳 Оплаты"), callback_data="bill:list"),
                 InlineKeyboardButton(text=t("🔔 О чём напоминать"), callback_data="bill:bells")],
                [_home()]]))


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
    if status.get("open_url"):
        lines += ["", t("Подробности — графики, тревоги, безопасность аккаунтов — в самом {name}.").format(name=esc(name))]
    rows = []
    if status.get("open_url"):
        rows.append([InlineKeyboardButton(text=t("↗️ Открыть {name}").format(name=name), url=status["open_url"])])
    rows.append([InlineKeyboardButton(text=t("← Назад"), callback_data=f"ent:j:{name}"), _home()])
    await render(call, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))

