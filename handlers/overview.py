"""What is watched and how it is, read from the stored snapshots — no
network, a screen must open instantly. One `gather()` for the main screen,
the sections, «Дела» and the morning message, so they never disagree.

Five sections: 🌐 sites (their mail with them), 🤖 bots, 🖥 machines,
💾 copies — every backup in one list, wherever it is made — and 📅 dates:
payments, domains, certificates, tokens. A job that marks in belongs to one
of three: a report that says "kind": "server" is a machine, any other is a
bot, and the owner moves it with a button on its card (`set_section`)."""

import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import NamedTuple

from config import config
from db.database import (
    get_active_host_urls,
    get_active_incidents,
    get_all_sites,
    get_state,
    get_states_like,
    set_state,
)
from handlers import seo as seo_screen
from handlers.mail import mail_brief
from monitors import domain_checker, ssl_checker
from monitors.mail_checker import MAIL_CHECKS, carriers
from reports.scheduler import PULLED_FRESH_HOURS, backup_info, pulled_at
from services import (
    billing,
    deadlines,
    heartbeats,
    humanize,
    maintenance,
    notifier,
    outside,
    register,
    settings,
    sitestatus,
    updates,
)
from services import servers as servers_mod
from services.heartbeats import Job, Watchdog, job_states
from utils.clock import stamp, to_local, utcnow
from utils.i18n import plural, t
from utils.urls import (
    host_of,
    is_api_check,
    is_server_check,
    is_web_page,
    registrable_domain,
    site_label,
    ssl_applies,
)

# The region's timing is measured every 6 hours (reports.scheduler): a
# number younger than seven is the current one.
FRESH_REGION_MINUTES = 7 * 60

_RANK = servers_mod.RANK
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


async def mail_rows(sites: list[dict]) -> list[tuple[str, str, str, int]]:
    """(icon, domain, words, site id) per mail domain — mail is the domain's, not a site's."""
    by_url = {s["url"]: s for s in sites}
    out = []
    for domain, url in sorted(carriers(await get_active_host_urls()).items()):
        if url in by_url:
            icon, words = mail_brief((await sitestatus.get(by_url[url]["id"])).get("mail"))
            if words != t("почты нет"):   # a domain without mail has nothing to watch here
                out.append((icon, domain, words, by_url[url]["id"]))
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


def backup_late() -> bool:
    """The nightly copies are no longer made."""
    backup = backup_info()
    return backup is not None and datetime.now(UTC) - backup[1] >= timedelta(hours=36)


async def backup_state() -> tuple[str, str, str]:
    """(icon, a few words for the main screen, the full line for the page)
    of the bot's own database backup — the one thing about it that matters:
    is there a fresh copy, and is one off the bot's host. A server that
    took it by its address once is expected every night after."""
    backup = backup_info()
    if backup is None:
        return "⏳", t("первая — сегодня ночью"), t("⏳ Резервная копия базы — первую сделаю сегодня ночью.")
    when = stamp(backup[1])
    if backup_late():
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
        return ("✅", t("{when}, сервер забрал {took}").format(when=when, took=took),
                t("✅ Резервная копия базы — {when}. Делаю каждую ночь; сервер забрал её {took} — "
                  "в Telegram по воскресеньям не присылаю, пока он забирает.").format(when=when, took=took))
    weekly = (t("по воскресеньям присылаю тебе в личку — без ключей подключений") if settings.weekly_backup()
              else t("в Telegram не присылаю (включить — «⚙️ Настройки → 💾 Копия базы»)"))
    return "✅", when, t("✅ Резервная копия базы — {when}. Делаю каждую ночь, {weekly}.").format(when=when, weekly=weekly)


# ── Which section a job belongs to ───────────────────────────────────────────

SECTIONS = ("bots", "machines", "copies")
_SECTION = "hb_section:"


async def set_section(job: str, section: str):
    await set_state(f"{_SECTION}{job}", section if section in SECTIONS else None)


async def section_of(job: str) -> str:
    chosen = await get_state(f"{_SECTION}{job}")
    if chosen in SECTIONS:
        return chosen
    return "machines" if (await heartbeats.job_status(job) or {}).get("server") else "bots"


# ── Copies ───────────────────────────────────────────────────────────────────

# A line of a report is about a backup when it says so ("topic": "backup")
# or is named like one.
_BACKUP = re.compile(r"копи[яию]|бэкап|бекап|архив|резерв|\bback-?ups?\b|\bcop(?:y|ies)\b|time machine|\bsnapshots?\b", re.I)


def is_backup(item: dict) -> bool:
    return item.get("topic") == heartbeats.BACKUP or bool(_BACKUP.search(item.get("name") or ""))


class Copy(NamedTuple):
    icon: str
    name: str
    words: str
    callback: str | None
    job: str | None = None      # whose report said it


def _report_copies(r: servers_mod.Report, raw: dict) -> list[Copy]:
    """The backup lines of one report; one «не знаю» line while its sender is out of touch."""
    items = raw.get("items", [])
    title = servers_mod.plain_title(r.title).split(" · ")[0]
    if not any(map(is_backup, items)):
        return []
    found = [Copy(icon, f"{title}: {name}", text, card_of(r.job.name), r.job.name)
             for (icon, name, text), item in zip(r.items, items, strict=False)      # line by line; a «не на связи» line is none of them
             if is_backup(item) and item["name"] == name]
    return found or [Copy(humanize.UNCHECKED, title, t("не на связи — не знаю, свежие ли копии"),
                          card_of(r.job.name), r.job.name)]


def card_of(job: str) -> str | None:
    """The button to a job's card (handlers.blocks); None when its name does not fit one."""
    data = f"ent:j:{job}"
    return data if len(data.encode()) <= 64 else None


# ── Dates ────────────────────────────────────────────────────────────────────

class End(NamedTuple):
    """One date of «📅 Сроки»."""
    until: date
    icon: str
    name: str
    words: str
    todo: str = ""
    quiet: bool = False         # its reminders are off
    auto: bool = False          # renews by itself (a certificate): never «the nearest»
    job: str | None = None      # whose report named it
    checks: tuple[str, ...] = ()        # a payment: the checks of the server it pays for


async def _site_ends(states: list[tuple], now: date) -> list[End]:
    out, domains = [], set()
    owners = await get_active_host_urls()
    for site, *_ in states:
        if site["url"] not in owners:
            continue
        st, host = await sitestatus.get(site["id"]), host_of(site["url"])
        dom, ssl = st.get("domain") or {}, st.get("ssl") or {}
        days, name = dom.get("days_left"), registrable_domain(host)
        if days is not None and not dom.get("unsupported") and name not in domains:
            domains.add(name)
            bad = humanize.level_icon("critical" if days <= domain_checker.CRITICAL_DAYS else "warning")
            out.append(End(_ends_on(dom, now), bad if days <= domain_checker.WARN_DAYS else "✅", name, t("домен")))
        days = ssl.get("days_left")
        if days is not None and ssl_applies(site["url"]):
            bad = humanize.level_icon("critical" if days <= ssl_checker.CRITICAL_DAYS else "warning")
            out.append(End(_ends_on(ssl, now), bad if days <= ssl_checker.WARN_DAYS else "✅", host,
                           t("сертификат"), auto=days > ssl_checker.WARN_DAYS))
    return out


def _ends_on(snapshot: dict, now: date) -> date:
    """The day a certificate or a domain ends: named by the snapshot, else counted from the day it was taken."""
    named = snapshot.get("not_after") or snapshot.get("expiration") or ""
    try:
        return date.fromisoformat(named) if len(named) == 10 else to_local(datetime.fromisoformat(named)).date()
    except ValueError:
        pass
    try:
        now = to_local(datetime.fromisoformat(snapshot.get("at") or "")).date()
    except ValueError:
        pass
    return now + timedelta(days=snapshot["days_left"])


async def all_ends(states: list[tuple], now: date) -> list[End]:
    """Every date, the nearest first."""
    quiet = await billing.quiet()
    out = [End(s.due_date, "🔕" if billing.key(s.name) in quiet else billing.icon(s, now), s.name,
               billing.with_sum_words(s.amount), quiet=billing.key(s.name) in quiet,
               checks=tuple(s.checks)) for s in await billing.services()]
    out += [End(c.due, "🔕" if billing.key(c.name) in quiet else "🟠" if (c.due - now).days <= register.SILENT_STEP else "✅",
                c.name, billing.with_sum_words(c.amount), quiet=billing.key(c.name) in quiet)
            for c in register.charges(await register.cache() if register.configured() else {}, now) if c.due]
    out += [End(d.until, deadlines.icon(d, now), d.name, t("срок"), d.todo if d.days(now) <= deadlines.SOON else "", job=d.job)
            for d in await deadlines.known()]
    return sorted(out + await _site_ends(states, now), key=lambda e: (e.until, e.name))


# ── Everything at once ───────────────────────────────────────────────────────

@dataclass
class View:
    now: date
    sites: list[dict]                               # every active check, ports included
    incidents: list[dict]
    states: list[tuple[dict, str, str]]             # (site, icon, words) of every check
    mail: list[tuple[str, str, str, int]]           # (icon, domain, words, the site that carries it)
    jobs: list[Job]
    sections: dict[str, str]                        # job → section
    reports: dict[str, servers_mod.Report]          # job → its report
    servers: list[servers_mod.Server]
    copies: list[Copy]
    ends: list[End]
    watchdog: Watchdog | None
    backup: tuple[str, str, str]
    deploy: str               # the commit that did not start, «» — none
    outside: "dict[str, outside.Verdict]" = field(default_factory=dict)     # services.outside.key_of → verdict
    server_jobs: frozenset[str] = frozenset()       # jobs whose report says "kind": "server"
    railway: bool = False                           # the bot runs on Railway
    disk: str | None = None                         # the icon of its own disk, when it is almost full
    checked: dict | None = None                     # the newest availability snapshot
    pages: list[tuple[dict, str, str]] = field(default_factory=list)     # states without the ports

    def in_section(self, section: str) -> list[Job]:
        return [j for j in self.jobs if self.sections[j.name] == section]


async def gather() -> View:
    sites, incidents = await get_all_sites(), await get_active_incidents()
    states = [(s, *(await site_state(s, incidents))[:2]) for s in sites]
    states.sort(key=lambda x: _RANK.get(x[1], 9))
    jobs = await job_states()
    chosen = {k.removeprefix(_SECTION): v for k, v in (await get_states_like(_SECTION)).items()}
    sections, reports, copies, server_jobs = {}, {}, [], []
    for j in jobs:
        status = await heartbeats.job_status(j.name)
        default = "machines" if status and status.get("server") else "bots"
        section = sections[j.name] = chosen[j.name] if chosen.get(j.name) in SECTIONS else default
        items = heartbeats.status_items(j, status) if status else []
        if default == "machines":
            server_jobs.append(j.name)
        r = servers_mod.Report(j, heartbeats.status_title(j, status) if status else j.name, items,
                               (status or {}).get("host"), section == "machines")
        if status:
            reports[j.name] = r
        if section == "copies":
            icon, words, _ = servers_mod.report_line(r)
            copies.append(Copy(icon, servers_mod.plain_title(r.title).split(" · ")[0], words, card_of(j.name), j.name))
        elif status:
            copies += _report_copies(r, status)
    backup, deploy = await backup_state(), (await updates.deploy_problem() or {}).get("sha", "")
    copies.append(Copy(backup[0], t("База этого бота"), backup[1], None))
    machines = [reports.get(j.name) or servers_mod.Report(j, j.name, [], None, True)
                for j in jobs if sections[j.name] == "machines"]
    srv = servers_mod.servers(states, machines)
    disk = await get_state("disk_alerted")
    if config.on_railway:
        srv.insert(0, servers_mod.own_host(backup, bool(deploy), disk))
    avail = [(await sitestatus.get(s["id"])).get("avail") for s in sites]
    now = billing.today()
    return View(now, sites, incidents, states, await mail_rows(sites), jobs, sections, reports, srv,
                sorted(copies, key=lambda c: _RANK.get(c.icon, 9)), await all_ends(states, now),
                await heartbeats.watchdog(), backup, deploy, await outside.verdicts(),
                frozenset(server_jobs), config.on_railway,
                humanize.level_icon(disk) if disk else None,
                max((a for a in avail if a and a.get("at")), key=lambda a: a["at"], default=None),
                [x for x in states if not is_server_check(x[0]["url"])])
