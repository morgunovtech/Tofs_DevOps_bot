"""The main screen answers «is everything OK?» without a tap: blocks —
🌐 sites, 🖥 servers, mail, 💳 payments, 🤖 bots and what they report —
a line per thing with its key number, problems right in the text, at
most three lines of one report. One button per block opens its full page
or card; the summary itself stays short."""


from datetime import datetime, timedelta

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message, Update

from config import config
from db.database import (
    get_active_host_urls,
    get_active_incidents,
    get_all_sites,
    get_state,
)
from handlers import seo as seo_screen
from handlers.blocks import backup_state
from handlers.common import ack, render
from handlers.mail import mail_brief
from monitors import domain_checker, ssl_checker
from monitors.mail_checker import MAIL_CHECKS, carriers
from services import (
    billing,
    deadlines,
    heartbeats,
    humanize,
    maintenance,
    notifier,
    settings,
    sitestatus,
    updates,
)
from services import servers as servers_mod
from services.heartbeats import Job, Watchdog, job_states
from utils.clock import stamp, to_local, utcnow
from utils.i18n import plural, t
from utils.text import day_words, esc
from utils.urls import is_api_check, is_server_check, is_web_page, site_label, ssl_applies

router = Router(name="menu")

# The region's timing is measured every 6 hours (reports.scheduler): a
# number younger than seven is the current one.
FRESH_REGION_MINUTES = 7 * 60

# The sites block shows this many lines, the worst first; the rest are a
# count with how many of them are problems.
MAIN_SITES = 10
_RANK = servers_mod.RANK
# A server or a report shows at most this many of its bad lines.
MAIN_PROBLEMS = 3
plain_title = servers_mod.plain_title


async def mute_until_local() -> str | None:
    deadline = await notifier.mute_until()
    if not deadline:
        return None
    return stamp(deadline, day=deadline - utcnow() >= timedelta(hours=20))


def best_ms(status: dict) -> tuple[int | None, str | None]:
    """Response time to show: from the audience's region when fresh, else
    from the bot's own probe."""
    region = status.get("region") or {}
    age = sitestatus.age_minutes(region)
    if region.get("ms") is not None and age is not None and age < FRESH_REGION_MINUTES:
        return region["ms"], region.get("name")
    return (status.get("avail") or {}).get("ms"), None


def _without_label(text: str, label: str) -> str:
    """«example.com медленно отвечает» → «медленно отвечает»: the line names the site already."""
    for sep in (": ", " "):
        if text.startswith(label + sep):
            return text[len(label) + len(sep):]
    return text


def _due(what: str, days: int) -> str:
    """«сертификат истёк» · «сертификат истекает сегодня» · «сертификат через 5 дн.» —
    short, for the main screen; the last days in words (services.humanize)."""
    if days < 0:
        return t("{what} истёк").format(what=t(what))
    return humanize.expires_words(what, days) if days <= 1 else t("{what} через {days} дн.").format(what=t(what), days=days)


async def site_state(site: dict, incidents: list[dict] | None = None) -> tuple[str, str, float | None]:
    """(icon, short state, minutes since the last availability check) from
    the stored snapshot — no network, the menu must open instantly. The
    icon is the worst level among the site's notes (🔴 / 🟠), ✅ when the
    site is up and nothing needs action. An API check speaks only of its
    answer — and of its certificate and domain when no site shares them."""
    st = await sitestatus.get(site["id"])
    avail = st.get("avail")
    if not avail:
        return "⏳", t("ждёт первой проверки"), None
    age = sitestatus.age_minutes(avail)
    if avail.get("status") == "unknown":
        return (humanize.UNCHECKED,
                t("не могу проверить: {why}").format(why=humanize.describe_error(avail.get("error"))), age)
    if avail.get("status") != "ok":
        return "🔴", humanize.describe_error(avail.get("error")), age
    if is_api_check(site["url"], site.get("http_method")):
        own_host = site["url"] in await get_active_host_urls()
        st = {k: v for k, v in st.items() if k in ("avail", "region") or (own_host and k in ("ssl", "domain"))}
    notes: list[tuple[str, str, str]] = []   # (kind, severity, words)
    # A certificate snapshot left on an http:// site by an older version says nothing.
    ssl = (st.get("ssl") or {}) if ssl_applies(site["url"]) else {}
    dom = st.get("domain") or {}
    days = ssl.get("days_left")
    if days is not None and days <= ssl_checker.WARN_DAYS:
        notes.append(("ssl", "critical" if days <= ssl_checker.CRITICAL_DAYS else "warning", _due("сертификат", days)))
    days = dom.get("days_left")
    if not dom.get("unsupported") and days is not None and days <= domain_checker.WARN_DAYS:
        notes.append(("domain", "critical" if days <= domain_checker.CRITICAL_DAYS else "warning", _due("домен", days)))
    links = st.get("links") or {}
    n = links.get("broken", links.get("internal"))   # «internal»: snapshots from before 11.2026
    if n:
        notes.append(("links", "warning",
                      f"{n} {plural(n, 'ссылка не открывается', 'ссылки не открываются', 'ссылок не открываются')}"))
    seo = st.get("seo") or {}
    if seo.get("status") == "critical":
        notes.append(("seo", "critical", t("закрыт от поиска")))
    elif seo.get("status") == "warning" and seo.get("improve"):
        # as many as the card lists: a kind of finding on two pages is one
        n = len(seo_screen.grouped(seo.get("problems") or [])) or seo["improve"]
        notes.append(("seo", "warning", t("{n} {obstacles} в поиске").format(n=n, obstacles=plural(n, 'помеха', 'помехи', 'помех'))))
    # The site's other open problems (slow answers, 5xx deeper in, security)
    # come from the incidents; mail has a block of its own — it is the
    # domain's, not a site's.
    if incidents is None:
        incidents = await get_active_incidents()
    said, label = {kind for kind, *_ in notes}, site_label(site["url"])
    for inc in incidents:
        if inc["site_id"] == site["id"] and inc["check_type"] not in (*said, *MAIL_CHECKS):
            words = humanize.incident_headline(inc["check_type"], inc.get("message"), label,
                                               page=is_web_page(site["url"], site.get("http_method")))
            notes.append((inc["check_type"], inc["severity"], _without_label(words, label)))
    paused = t("чинится, ") if await maintenance.is_paused(site["id"]) else ""
    if notes:
        icon = humanize.level_icon(humanize.worst_severity(sev for _, sev, _ in notes))
        return icon, paused + ", ".join(words for *_, words in notes), age
    ms = best_ms(st)[0]
    if is_server_check(site["url"]):   # a port that connects in 0.00 s says only that it is open
        word = t("отвечает") if site["url"].startswith("ping://") else t("открыт")
    else:
        word = humanize.fmt_seconds(ms) if ms is not None else t("открывается")
    return ("🔧" if paused else "✅"), paused + word, age


def main_job_lines(jobs: list[Job]) -> list[str]:
    """The main screen: a job on time is its name — the headline says when
    things were checked; the time is said only when it is late."""
    return [f"{j.icon} {esc(j.name)}" if j.icon == "✅" else f"{j.icon} {esc(j.name)} · {esc(j.state)}"
            for j in jobs]


async def mail_rows(sites: list[dict]) -> list[tuple[str, str, str]]:
    """(icon, domain, words) per mail domain — mail is the domain's, not a site's."""
    by_url = {s["url"]: s for s in sites}
    out = []
    for domain, url in sorted(carriers(await get_active_host_urls()).items()):
        if url in by_url:
            icon, words = mail_brief((await sitestatus.get(by_url[url]["id"])).get("mail"))
            if words != t("почты нет"):   # a domain without mail has nothing to watch here
                out.append((icon, domain, words))
    return out


PROBLEM_ICONS = ("🔴", "🟠", "⚠️")


def icon_of(line: str) -> str:
    """The status icon a line starts with ('' for a plain one)."""
    return next((i for i in (*PROBLEM_ICONS, "✅", "⏳", "🔧") if line.startswith(i)), "")


def checked_at(section: dict | None) -> str:
    """« · проверено в 17:33» — a time, not «2 мин назад»: the message stays
    in the chat and an age would soon be wrong."""
    try:
        when = datetime.fromisoformat((section or {}).get("at") or "")
    except ValueError:
        return ""
    return t(" · проверено в {time}").format(time=stamp(when, day=to_local(when).date() != to_local(utcnow()).date()))


def headline(problem_icons: list[str], checked: str) -> str:
    """«✅ Всё в порядке · проверено в 17:33» / «🟠 2 проблемы · …» — the worst first."""
    if not problem_icons:
        return t("✅ Всё в порядке") + checked
    worst = next(i for i in ("🔴", "🟠", "⚠️") if i in problem_icons)
    n = len(problem_icons)
    return f"{worst} {n} {plural(n, 'проблема', 'проблемы', 'проблем')}{checked}"


async def reports(jobs: list[Job]) -> list[servers_mod.Report]:
    """What every bot that reports says; a silent bot's report is one «не знаю» line."""
    out = []
    for j in jobs:
        status = await heartbeats.job_status(j.name)
        if status:
            out.append(servers_mod.Report(j, heartbeats.status_title(j, status), heartbeats.status_items(j, status),
                                          status.get("host"), bool(status.get("server"))))
    return out


async def system_lines(watchdog: Watchdog | None) -> list[tuple[str, str, str]]:
    """(icon, name, state) of the bot's own systems: the watchdog that would
    tell if it died, its database backup, a deploy that did not start — on
    Railway the last two are on its line under «Серверы»."""
    out = []
    if watchdog:
        out.append((watchdog.icon, t("сторож {name}").format(name=watchdog.name),
                    "" if watchdog.icon == "✅" else watchdog.state))
    else:
        out.append(("", t("Внешнего сторожа нет"), t("подключи в «🤖 Боты и задачи»")))
    if config.on_railway:
        return out
    icon, words, _ = await backup_state()
    if icon != "✅":
        out.append((icon, t("резервная копия"), words))
    if await updates.deploy_problem():
        out.append(("🟠", t("новая версия бота"), t("не запустилась, работаю на прежней")))
    return out


async def all_servers(states: list[tuple[dict, str, str]], reported: list[servers_mod.Report]) -> list[servers_mod.Server]:
    """The servers, the bot's own Railway host first when it runs there."""
    out = servers_mod.servers(states, reported)
    if config.on_railway:
        out.insert(0, servers_mod.own_host(await backup_state(), bool(await updates.deploy_problem()),
                                           await get_state("disk_alerted")))
    return out


def server_lines(srv: list[servers_mod.Server], limit: int | None = MAIN_PROBLEMS) -> list[str]:
    """A line per server; under it the lines of its report that are not ✅,
    at most limit of them."""
    lines = []
    for s in srv:
        lines.append(f"{s.icon} {esc(s.name)} · {esc(s.words)}")
        shown = s.problems if limit is None else s.problems[:limit]
        lines += [f"   ↳ {icon} {esc(name)} · {esc(text)}" for icon, name, text in shown]
        if len(s.problems) > len(shown):
            lines.append("   ↳ " + t("… и ещё {n}").format(n=len(s.problems) - len(shown)))
    return lines


def report_lines(r: servers_mod.Report) -> list[str]:
    """A bot's report under «Боты и задачи»: its title with the key number
    when all is well, else what is wrong (servers.report_line) and the
    lines that are not ✅ under it."""
    icon, words, bad = servers_mod.report_line(r)
    title = servers_mod.plain_title(r.title)
    if icon == "✅":
        return [f"✅ {esc(title)}" + ("" if " · " in title else f" · {esc(words)}")]
    lines = [f"{icon} {esc(title)} · {esc(words)}"]
    lines += [f"   ↳ {i} {esc(name)} · {esc(text)}" for i, name, text in bad[:MAIN_PROBLEMS]]
    if len(bad) > MAIN_PROBLEMS:
        lines.append("   ↳ " + t("… и ещё {n}").format(n=len(bad) - MAIN_PROBLEMS))
    return lines


async def billing_lines() -> list[tuple[str, str]]:
    """(icon, line) per paid service, the nearest date first."""
    now = billing.today()
    return [(billing.icon(s, now), f"{billing.icon(s, now)} {esc(s.name)} · {billing.with_sum(day_words(s.due_date), s)}")
            for s in sorted(await billing.services(), key=lambda s: s.due_date)]


async def build_main_menu() -> tuple[str, InlineKeyboardMarkup]:
    sites = await get_all_sites()
    jobs, watchdog = await job_states(), await heartbeats.watchdog()
    if not sites and not jobs:
        ends, _ = await deadlines.main_block(billing.today())
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=t("➕ Добавить первый сайт"), callback_data="site_add")],
            *([[InlineKeyboardButton(text=t("📅 Сроки"), callback_data="blk:ends")]] if ends else []),
            [InlineKeyboardButton(text=t("⚙️ Настройки"), callback_data="menu_settings")]])
        return (t("👋 Пока ни за чем не слежу. Добавь первый сайт — и я начну проверять его каждые "
                  "{minutes} мин и напишу, только если что-то сломается. Там же "
                  "можно добавить бота или задачу по расписанию: скажу, если замолчит.")
                .format(minutes=settings.check_interval_minutes())
                + ("\n".join(["\n", t("<b>Сроки</b>"), *ends]) if ends else ""), kb)

    incidents = await get_active_incidents()
    # Problems first (a stable sort: within a level the sites keep their
    # order), so a down site is never below the fold of the first ten.
    all_states = [(s, *await site_state(s, incidents)) for s in sites]
    all_states.sort(key=lambda t: _RANK.get(t[1], 9))
    states = [x for x in all_states if not is_server_check(x[0]["url"])]
    avail = [(await sitestatus.get(s["id"])).get("avail") for s in sites]
    newest = max((a for a in avail if a and a.get("at")), key=lambda a: a["at"], default=None)
    mail = await mail_rows(sites)
    reported = await reports(jobs)
    srv = await all_servers([(s, icon, state) for s, icon, state, _ in all_states], reported)
    server_jobs = {r.job.name for r in reported if r.server}
    others = {r.job.name: r for r in reported if not r.server}
    bills = await billing_lines()
    ends, ends_soon = await deadlines.main_block(
        billing.today(), {r.job.name for r in reported if servers_mod.in_touch(r.job)})
    systems = await system_lines(watchdog)

    lines: list[str] = []
    if states:
        shown, hidden = states[:MAIN_SITES], states[MAIN_SITES:]
        lines += ["", t("<b>Сайты</b>"), *(f"{icon} {esc(site_label(s['url']))} · {esc(state)}"
                                           for s, icon, state, _ in shown)]
        if hidden:
            bad = sum(1 for _, icon, _, _ in hidden if icon in PROBLEM_ICONS)
            lines.append(t("… и ещё {n}").format(n=len(hidden))
                         + (t(", из них с проблемами: {bad}").format(bad=bad) if bad else ""))
    if srv:
        lines += ["", t("<b>Серверы</b>"), *server_lines(srv)]
    if mail:
        lines += ["", t("<b>Почта</b>"), *(f"{icon} {esc(domain)} · {esc(words)}" for icon, domain, words in mail)]
    lines += ["", t("<b>Оплаты</b>"), *(line for _, line in bills)] if bills else \
             ["", t("<b>Оплаты</b>"), t("Пока не заведены — кнопка «💳 Оплаты»: напомню за неделю до списания.")]
    if ends:
        lines += ["", t("<b>Сроки</b>"), *ends]
    lines += ["", t("<b>Боты и задачи</b>")]
    for j in jobs:
        if j.name in others:
            lines += report_lines(others[j.name])
        elif j.name not in server_jobs:
            lines += main_job_lines([j])
    lines += [f"{icon} {esc(name)}{f' · {esc(state)}' if state else ''}".lstrip() for icon, name, state in systems]

    # Counted by the things themselves, not by the lines on the screen: a
    # site below the fold still counts, a server with two bad lines in its
    # report is two, a silent bot is one.
    problems = [icon for _, icon, _, _ in states if icon in PROBLEM_ICONS]
    problems += [icon for s in srv if s.icon in PROBLEM_ICONS for icon in (s.count or [s.icon])]
    problems += [icon for icon, _, _ in mail if icon in PROBLEM_ICONS]
    problems += [icon for icon, _ in bills if icon in PROBLEM_ICONS] + ends_soon
    for r in others.values():
        problems += servers_mod.report_problems(r)
    problems += [j.icon for j in jobs if j.icon in PROBLEM_ICONS and j.name not in others and j.name not in server_jobs]
    problems += [icon for icon, _, _ in systems if icon in PROBLEM_ICONS]
    if not newest and not any(j.ago is not None for j in jobs):
        head = t("⏳ Первая проверка через минуту") if sites else t("⏳ Жду первой связи")
    else:
        head = headline(problems, checked_at(newest))
    lines = [head, *lines]

    chips = []
    mute_until = await mute_until_local()
    if mute_until:
        chips.append(t("🔕 Молчу до {time}").format(time=mute_until))
    if maintenance.maintenance_now(None):
        chips.append(t("плановые работы"))
    if notifier.in_quiet_hours():
        chips.append(t("тихие часы"))
    if chips:
        lines += ["", " · ".join(chips)]

    rows = []
    if incidents:   # first: on a bad day this is the button that matters
        inc_icon = humanize.level_icon(humanize.worst_severity(i["severity"] for i in incidents))
        rows.append([InlineKeyboardButton(text=f"{inc_icon} " + t("Что не так"),
                                          callback_data="menu_incidents")])
    blocks = []
    if states:
        blocks.append(InlineKeyboardButton(text=t("🌐 Сайты"), callback_data="blk:sites"))
    else:   # no sites: the way to the first one stays on the screen
        blocks.append(InlineKeyboardButton(text=t("➕ Сайт"), callback_data="site_add"))
    if srv:
        blocks.append(InlineKeyboardButton(text=t("🖥 Серверы"), callback_data="blk:servers"))
    blocks += [InlineKeyboardButton(text=r.title.split(" · ")[0], callback_data=f"blk:seen:{name}")
               for name, r in others.items() if len(f"blk:seen:{name}".encode()) <= 64]
    blocks.append(InlineKeyboardButton(text=t("🤖 Боты и задачи"), callback_data="blk:bots"))
    blocks.append(InlineKeyboardButton(text=t("💳 Оплаты"), callback_data="bill:list"))
    if ends:
        blocks.append(InlineKeyboardButton(text=t("📅 Сроки"), callback_data="blk:ends"))
    rows += [blocks[i:i + 3] for i in range(0, len(blocks), 3)]
    # Silence is one tap from the main screen: a pause when the owner is
    # about to work on something, and the way out of it while it lasts.
    rows.append([InlineKeyboardButton(text=t("⚙️ Настройки"), callback_data="menu_settings"),
                 InlineKeyboardButton(text=t("🔔 Снова писать"), callback_data="mute:off") if mute_until
                 else InlineKeyboardButton(text=t("🔕 Помолчать…"), callback_data="menu_mute")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "blk:servers")
async def cb_servers(call: CallbackQuery):
    """🖥 Every server with every line of its report; a button to each
    report's card and to each port or ping check."""
    await ack(call)
    incidents = await get_active_incidents()
    states = [(s, *(await site_state(s, incidents))[:2]) for s in await get_all_sites()]
    srv = await all_servers(states, await reports(await job_states()))
    icons = {site["id"]: icon for site, icon, _ in states}
    lines = [t("🖥 Серверы"), ""]
    rows = []
    for s in srv:
        lines.append(f"{s.icon} <b>{esc(s.name)}</b> · {esc(s.words)}")
        lines += [f"   {icon} {esc(name)} — {esc(text)}" for icon, name, text in s.items]
        if s.job and len(f"blk:seen:{s.job}".encode()) <= 64:
            rows.append([InlineKeyboardButton(text=t("📋 Отчёт {name}").format(name=s.name), callback_data=f"blk:seen:{s.job}")])
        rows += [[InlineKeyboardButton(text=f"{icons.get(site['id'], '')} {site_label(site['url'])}".lstrip(),
                                       callback_data=f"check_site:{site['id']}")] for site in s.sites]
    if not srv:
        lines.append(t("Серверов пока нет. Сервер — это проверка порта (tcp://адрес:порт) или ping, "
                       "либо бот или задача, чей отчёт помечен как сервер."))
    lines += ["", t("Своё название серверу — в карточке его проверки: «⚙️ Настройки сайта → ✏️ Название».")]
    rows.append([InlineKeyboardButton(text=t("➕ Проверка порта"), callback_data="site_add"), InlineKeyboardButton(text=t("🏠 Главная"), callback_data="menu_main")])
    await render(call, "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows))


async def send_main_menu(target: Message | CallbackQuery):
    header, kb = await build_main_menu()
    await render(target, header, kb)


@router.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext):
    await state.clear()  # a menu tap always aborts any pending input flow
    await send_main_menu(message)


# Old buttons from earlier layouts still land somewhere sensible: the
# «🌍 Сайты» list and «⏰ Контроль задач» are the main screen now.
_LEGACY_MAIN = {"menu_main", "menu_more", "menu_health", "menu_connections", "menu_sites", "menu_check_site",
                "menu_hb", "menu_uptime", "menu_ssl", "menu_domains", "menu_links", "menu_seo", "menu_status",
                "run_full_check"}   # «🔎 Проверить всё сейчас» — the main screen is never older than a minute or two


@router.callback_query(F.data.in_(_LEGACY_MAIN))
async def cb_main_menu(call: CallbackQuery, state: FSMContext):
    await ack(call)
    await state.clear()
    await send_main_menu(call)


@router.callback_query(F.data.startswith("fsm_cancel"))
async def cb_fsm_cancel(call: CallbackQuery, state: FSMContext, dispatcher: Dispatcher, bot: Bot):
    """«✖️ Отмена» under an input step: back to the screen the step was
    opened from (fsm_cancel:<its callback>, drawn by its own handler through
    the dispatcher), else the main screen. On a prompt whose step is already
    closed (a bottom button, another tap, a restart) the way back is the
    same — only the toast differs."""
    closed = await state.get_state() is None
    await state.clear()
    back = call.data.partition(":")[2]
    if not back or back == "menu_main":
        await ack(call, t("Нечего отменять — этот шаг уже закрыт") if closed else t("Отменено"))
        await send_main_menu(call)
        return
    if closed:
        await ack(call, t("Нечего отменять — этот шаг уже закрыт"))
    await dispatcher.feed_update(bot, Update(update_id=0, callback_query=call.model_copy(update={"data": back})))
