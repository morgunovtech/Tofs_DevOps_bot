"""📋 Дела — everything that waits for the owner, in one numbered list: what
broke, what a bot or a machine asks for, what is to be paid, what ends. The
main screen shows its first lines, the morning message only what is new
in it. A thing opens as a card: what it is, the way to its own screen and
three answers — «Сделал», «Напомнить позже», «Не надо» (services.todo)."""

import hashlib
import json
import re
from datetime import UTC, date, datetime, time, timedelta

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from config import config
from db.database import get_state, set_state
from handlers.blocks import machines_page
from handlers.common import STALE_TAP, ack, cb_int, render, show
from handlers.overview import PROBLEM_ICONS, View, backup_late, card_of, gather, is_backup, plain_title
from monitors.mail_checker import MAIL_CHECKS
from reports.scheduler import ACK_UNTIL_UP, broken_jobs
from services import (
    billing,
    bing,
    deadlines,
    docker_api,
    findings,
    github,
    gsc,
    heartbeats,
    humanize,
    index_status,
    integrations,
    lag,
    outside,
    power,
    published,
    railway,
    register,
    runtime,
    search_closed,
    sitestatus,
    todo,
    updates,
    yandex_webmaster,
)
from services import servers as servers_mod
from services.todo import Thing
from utils.clock import local_tz, stamp, utcnow
from utils.i18n import t
from utils.text import day_words, esc
from utils.urls import host_of, is_web_page, short_host, site_label

router = Router(name="todo")

PAGE = "todo"
GONE = "gh:gone:"
PER_PAGE = 8
CARD_CHARS = 3000        # of the names on one card
SNOOZES = {1: "🕘 Завтра утром", 7: "🗓 Через неделю", 30: "📆 Через месяц"}


def _same(words: str) -> str:
    """The trouble behind the words: «5 помех в поиске» and «1 помеха…» are
    one — no numbers, the first letters of each word."""
    stems = "".join(w[:4] for w in re.findall(r"[^\W\d]+", words))
    return hashlib.sha1(stems.encode()).hexdigest()[:8]


def _mail_said(v: View, site_id: int) -> bool:
    mine = [i for i in v.incidents if i["site_id"] == site_id and i["check_type"] in MAIL_CHECKS]
    return bool(mine) and all(i["alerted_at"] for i in mine)


async def _kinds(v: View, site_id: int, words: str, icon: str) -> tuple[str, int | None]:
    """(everything the site suffers from, the incident when it is down):
    «Не надо» to one trouble must not hide another (services.todo.covers) —
    nor the next fall of a site that got up."""
    mine = [i for i in v.incidents if i["site_id"] == site_id and i["check_type"] not in MAIL_CHECKS]
    down = next((i["id"] for i in mine if i["check_type"] == "availability"), None)
    url = next(s["url"] for s in v.sites if s["id"] == site_id)
    out = findings.of_site(url, await sitestatus.get(site_id), mine)
    return "+".join(sorted(out)) or _same(words.replace(t("чинится, "), "")) + "!" * (icon == "🔴"), down


async def _mail_kinds(v: View, site_id: int, words: str) -> str:
    """Every finding by its code: the line names only the first."""
    codes = {f["code"] for f in ((await sitestatus.get(site_id)).get("mail") or {}).get("findings") or []}
    mine = {f"{i['check_type']}{i['id']}{'!' * (i['severity'] == 'critical')}" for i in v.incidents
            if i["site_id"] == site_id and (i["check_type"] == "mail" or i["check_type"] in MAIL_CHECKS and not codes)}
    return "+".join(sorted(codes | mine)) or _same(words)


async def _site_things(v: View) -> list[Thing]:
    out = []
    for site, icon, words in v.states:
        if icon in PROBLEM_ICONS:
            page = is_web_page(site["url"], site.get("http_method"))
            section = "sites" if any(site is s for s, *_ in v.pages) or page else "machines"
            kind, down = await _kinds(v, site["id"], words, icon)
            out.append(Thing(f"site:{site['id']}:{kind}", icon, section, site_label(site["url"]), words, f"check_site:{site['id']}",
                             incident=down))        # its alerts are told finding by finding (services.findings)
    out += [Thing(f"mail:{domain}:{await _mail_kinds(v, sid, words)}", icon, "sites", t("Почта {domain}").format(domain=domain), words,
                  f"mail:{sid}", said=_mail_said(v, sid)) for icon, domain, words, sid in v.mail if icon in PROBLEM_ICONS]
    return out


async def _job_things(v: View) -> list[Thing]:
    out = []
    for j in v.jobs:
        section, r = v.sections[j.name], v.reports.get(j.name)
        title = plain_title(r.title).split(" · ")[0] if r else j.name
        # A 🔴 line says itself why the mark is missing.
        if j.icon in PROBLEM_ICONS and not (r and j.icon == "🔴"):
            out.append(Thing(f"job:{j.name}:{'unfinished' if j.reporting else 'silent'}", j.icon, section, title, j.state, f"hb_show:{j.name}" if card_of(j.name) else None, said=True))
        if r is None or not servers_mod.in_touch(j):
            continue
        status = await heartbeats.job_status(j.name) or {}
        if heartbeats.outdated(j, status):      # one line instead of them all: not behind an answer to any of them
            icon, _, text = r.items[0]
            out.append(Thing(f"stale:{j.name}", icon, section, title, text, card_of(j.name),
                             t("проверь на машине, почему отчёт не отправляется: сама она на связи")))
            continue
        raw = status.get("items", [])      # in touch: r.items, line by line
        lost = (await power.of(j.name)).ups or {}
        lost = lost if lost.get("told", True) else {}  # «does not see its UPS» was a message, the line says the same
        rung, first = await heartbeats.red_said(j.name) if j.reporting else None, heartbeats.red_item({"items": raw})
        for (icon, name, text), item, line in zip(r.items, raw, heartbeats.line_names(raw), strict=False):
            if icon not in PROBLEM_ICONS:
                continue
            where = "copies" if section != "bots" and is_backup(item) else section
            alone = icon == "🔴" or bool(item.get("until"))       # its own alarm, its own date and steps
            out.append(Thing(f"report:{j.name}:{line}", icon, where, f"{title}: {name}", text, card_of(j.name),
                             item.get("todo") or "", said=(item is first and name == rung) or (icon == "🟠" and line == lost.get("line")),
                             report=(j.name, title, name), alone=alone))
    return out


async def _own_things(v: View) -> list[Thing]:
    out = []
    if v.watchdog and v.watchdog.icon in PROBLEM_ICONS:
        out.append(Thing("own:watchdog", v.watchdog.icon, "bots", t("Сторож {name}").format(name=v.watchdog.name),
                         v.watchdog.state, "setup:watchdog", said=await get_state("watchdog_alerted") is not None))
    if v.backup[0] in PROBLEM_ICONS:
        out.append(Thing(f"own:backup:{'old' if backup_late() else 'pull'}", v.backup[0], "copies", t("База этого бота"), v.backup[1], "blk:copies"))
    if v.deploy:
        out.append(Thing(f"own:deploy:{v.deploy}", "🟠", "machines" if v.railway else "bots", t("Новая версия бота"),
                         t("не запустилась, работаю на прежней"), "blk:bots", said=True))
    if v.disk:
        out.append(Thing("own:disk", v.disk, "machines" if v.railway else "bots", t("Диск этого бота"),
                         t("почти заполнен"), "blk:bots", said=True))
    return out


def _charge_words(due: date, amount: str, now: date) -> str:
    return f"{day_words(due)} ({billing.when_words(due, now)}) {billing.with_sum_words(amount)}"


async def _end_things(v: View) -> list[Thing]:
    out, quiet, now = [], await billing.quiet(), v.now
    for s in await billing.services():
        icon = billing.icon(s, now)
        if icon in PROBLEM_ICONS and billing.key(s.name) not in quiet:
            words = _charge_words(s.due_date, s.amount, now)
            out.append(Thing(f"bill:{s.id}:{s.due}", icon, "ends", s.name, words, f"bill:show:{s.id}",
                             t("проверь, что денег хватит"), s.panel, bill=s.id, hush=s.name, said=True))
    state = await register.cache() if register.configured() else {}
    for c in register.charges(state, now):
        if c.due and (c.due - now).days <= register.SILENT_STEP and billing.key(c.name) not in quiet:
            words = _charge_words(c.due, c.amount, now)
            out.append(Thing(f"charge:{billing.key(c.name)}:{c.due}", "🟠", "ends", c.name, words, "bill:list",
                             t("спишется само; не нужна — отмени подписку"), hush=c.name, said=True))
    touch = {j.name for j in v.jobs if servers_mod.in_touch(j)}
    out += [Thing(f"end:{d.key}", deadlines.icon(d, now), "ends", d.name, deadlines.ends_words(d, now), "blk:ends",
                  d.todo, d.url, said=True)
            for d in await deadlines.known() if d.days(now) <= deadlines.SOON and d.marked_by not in touch]
    if state and (why := register.fail_words(state)):
        out.append(Thing(f"own:payments:{state['fail'].get('kind')}", "⚠️", "ends", t("Файл оплат"), why[0], "bill:reg",
                         t("открой «🔍 Подробно»: там написано, что исправить, и есть нужные кнопки")))
    if skipped := [_short("\n".join(map(str, x))) for x in state.get("skipped") or []]:
        out.append(Thing(f"skipped:file:{'+'.join(sorted(skipped))}", "🟠", "ends", t("Файл оплат"),
                         t("пропущено записей: {n} — о них не напомню").format(n=max(int(state.get("skipped_n") or 0), len(skipped))),
                         "bill:reg", t("открой «🔍 Подробно»: там написано, что исправить, и есть нужные кнопки")))
    return out


BING_SAYS = {"unverified": "не подтверждён в Bing Webmaster", "index_told": "Bing не держит сайт в индексе",
             "issues": "Bing видит ошибки обхода", "bad_feeds": "Bing не может прочитать sitemap"}


async def _state(key: str) -> dict:
    try:
        data = json.loads(await get_state(key) or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


PUBLISHED_SAYS = {"unwatched": ("адреса без присмотра: {listing}", "добавь их через «➕ Добавить сайт» или ответь «🚫 Не надо»"),
                  "nowhere": ("записи ведут в никуда: {listing}", "удали их в настройках DNS"),
                  "leftovers": ("остались записи почтовых сервисов, которыми ты не пользуешься: {listing}", "удали их в настройках DNS")}
GITHUB_SAYS = {"gone": ("пропали репозитории: {names}", "если это не ты — проверь доступы аккаунта"),
               "red_ci": ("тесты не прошли на основной ветке: {names}", "открой последний коммит и посмотри, что красное"),
               "vulns": ("уязвимые пакеты: {names}", "открой вкладку Security: обычно лечится обновлением пакета"),
               "unpatched": ("уязвимые пакеты: {names}", ""),
               "stale_prs": ("PR висят дольше недели: {names}", "влей или закрой")}


async def _github_things() -> list[Thing]:
    out, report = [], await github.last_report() or {}
    for kind, found in github.waiting(report) if github.available() else []:
        words, do = GITHUB_SAYS[kind]
        every = ", ".join(name for _, name, _ in found)
        names = ", ".join(name for _, name, _ in found[:4]) + t(" и ещё {n}").format(n=len(found) - 4) if len(found) > 4 else every
        ids = [_short(x) for x, *_ in found]
        if kind == "vulns":     # one more hole in the same repository is not behind the answer to the first
            ids = [f"{_short(x)}-{n + 1}" for x, *_ in found for n in range(min(report["vulns"][x], 100))]
        out.append(Thing(f"gh:{kind}:{'+'.join(sorted(ids))}", "🟠", "bots", "GitHub",
                         t(words).format(names=names), None, t(do) if do else "", found[0][2] or None,
                         full=t(words).format(names=every),
                         waits=t("исправления пока нет — появится, верну в дела") if kind == "unpatched" else ""))
    return out


async def _said_things(v: View) -> list[Thing]:
    """What had one message of its own and is not mended yet: a service that
    refuses the key, a container, a DNS record anyone can take over, merged
    code that is not deployed, what the search engines say."""
    out = []

    def add(key: str, title: str, words: str, callback: str | None, icon: str = "🟠", section: str = "bots", do: str = ""):
        out.append(Thing(f"own:{key}", icon, section, title, words, callback, do, said=True))
    for name, (title, _, setup) in integrations.HEALTH.items():
        h = await integrations.health(name)
        if h.get("told") and integrations.is_broken(h):
            add(f"conn:{name}{':refused' * bool(h.get('refused'))}", t(title), t(h["reason"]) if h.get("reason") else t("не работает"), setup,
                do="" if setup else t("подожди: сервис чужой, ключа у него нет — скажу, когда заработает"))
    if config.autorestart_containers and await get_state("docker_api_down"):
        add("docker", t("Docker на сервере бота"), t("не отвечает — контейнеры не перезапускаю"), "setup:docker",
            do=t("подключи сокет Docker к контейнеру бота — «🔍 Подробно» покажет как") if not docker_api.docker_available()
            else t("открой доступ к сокету: ALLOW_ROOT_GROUP_SOCKET=1 в .env или socket-proxy") if config.docker_socket_root_group
            else t("перезапусти контейнер бота: docker compose up -d"))
    for name in config.autorestart_containers:
        if await get_state(f"container_missing:{name}"):
            add(f"container:{name}:missing", name, t("не найден в Docker"), None, do=t("проверь имя контейнера: docker ps -a"))
        elif await get_state(f"container_gave_up:{name}") or await get_state(f"container_alerted:{name}"):
            add(f"container:{name}", name, t("контейнер не работает, перезапуск не помог"), None, "🔴",
                do=t("посмотри лог контейнера: docker logs {name}").format(name=name))
    for name, target in (await published.dangling()).items():
        add(f"dns:{_short(name + target)}", name, t("адрес можно захватить: запись ведёт на {target}").format(target=target), None,
            "🔴", "sites", t("удали запись в DNS у Cloudflare или создай у себя то, на что она ведёт"))
    for kind, ids, listing in await published.waiting():
        words, do = PUBLISHED_SAYS[kind]
        out.append(Thing(f"pub:{kind}:{'+'.join(sorted(map(_short, ids)))}", "🟠", "sites", t("Адреса") if kind == "unwatched" else "DNS",
                         t(words).format(listing=listing), None, t(do)))      # Sunday's message is days away: the morning says it
    for key, name in (await lag.behind_now()).items():
        add(f"lag:{key}", name, t("код влит, но не выложен"), None, section="sites",
            do=t("запусти деплой ещё раз и посмотри, почему упал прошлый"))
    out += [Thing(f"own:event:{key}", e["icon"], e["section"], e["title"], e["words"], e["callback"], e["todo"], said=True,
                  event=None if e.get("failing") else key)      # still failing: a state like any other, tomorrow it is back
            for key, e in (await todo.events()).items()]
    if broken := broken_jobs():
        out.append(Thing(f"jobs:bot:{'+'.join(sorted(map(_short, broken)))}", "⚠️", "bots", t("Проверки бота"),
                         t("не работает: {names}").format(names=", ".join(broken.values())), None,
                         t("перезапусти бота; не поможет — причина в его логе"), said=True))
    if runtime.db_on_persistent_disk() is False:
        add("volume", t("База этого бота"), t("не на постоянном диске: обновление сотрёт настройки"), None, section="copies",
            do=t("в Railway: правый клик по сервису → Attach Volume → /app/data"))
    deps = await updates.last_check() or {} if config.dependency_watch else {}
    for kind, words, do in (("stuck", t("не встали сами, тесты не прошли: {names}"), t("открой PR и посмотри, что упало")),
                            ("major", t("ждут твоего решения: {names}"), t("открой PR, прочитай, что поменялось, и нажми Merge"))):
        if prs := [p for p in deps.get("waiting_prs") or [] if bool(p.get("major")) == (kind == "major")]:
            out.append(Thing(f"pr:{kind}:{'+'.join(sorted(str(p['number']) for p in prs))}", "🟠", "bots", t("Обновления этого бота"),
                             words.format(names=", ".join(p.get("label") or p.get("title") or f"#{p['number']}" for p in prs)),
                             None, do, prs[0].get("url") or None))
    vulns = deps.get("vulns")
    if vulns:
        ids = {i for ids in vulns.values() for i in ids}
        told = set((await get_state("deps:vulns_alerted") or "").split(","))
        out.append(Thing(f"vulns:bot:{'+'.join(sorted(ids))}", "🟠", "bots", t("Пакеты этого бота"), t("есть известные уязвимости"), None,
                         t("слей PR от Dependabot, когда он появится: {names}").format(names=", ".join(sorted(vulns))), said=ids <= told))
    if await railway.asks() and await get_state(railway.REMINDED):
        out.append(Thing("own:railway", "🟠", "ends", "Railway", t("заканчивается пробный период"), None,
                         t("перейди на Hobby; уже на нём — нажми «✅ Уже на Hobby» под моим сообщением"), railway.PRICING_URL, said=True))
    out += [*await _github_things(), *await _search_things(v)]
    return out


def _short(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:8]


async def _search_things(v: View) -> list[Thing]:
    """What Google, Bing and Yandex say of the sites; one that is not connected any more says nothing."""
    out, hosts = [], set()
    for site in v.sites:
        sid, host, found = site["id"], host_of(site["url"]), []
        closed = await search_closed.since(sid)
        if gsc.available():
            if (await _state(f"gsc_idx:{sid}")).get("told") and not closed:
                found.append(("google", "🔴", t("Google не показывает сайт в поиске")))
            if await get_state(f"gsc_canon:{sid}"):
                found.append(("canon", "🟠", t("Google считает главной копией другой адрес")))
            if rich := (await _state(f"gsc_rich:{sid}")).get("told"):
                found.append((f"rich:{'+'.join(sorted(_short(str(x)) for x in rich))}", "🟠", t("Google нашёл замечания к разметке")))
        if host not in hosts:
            hosts.add(host)
            said = await _state(f"bing:{host}") if bing.available() else {}
            for kind, words in BING_SAYS.items():
                if (value := said.get(kind)) and not (closed and kind == "index_told"):
                    # One more unreadable sitemap is not behind the answer to the first.
                    which = f":{'+'.join(sorted(_short(str(x)) for x in value))}" if isinstance(value, list) else ""
                    found.append((f"bing-{kind}{which}", "🟠", t(words)))
            if yandex_webmaster.available():
                if await get_state(f"yx_unverified:{short_host(site['url'])}"):
                    found.append(("yandex", "🟠", t("не подтверждён в Яндекс.Вебмастере")))
                if not closed and (codes := await get_state(f"yx_problems:{short_host(site['url'])}")):
                    level = index_status.yandex_problem_level(dict.fromkeys(codes.split(",")))
                    found.append((f"yx:{'+'.join(sorted(codes.split(',')))}", humanize.level_icon(level), t("Яндекс видит проблемы на сайте")))
        out += [Thing(f"search:{sid}-{kind}" if ":" in kind else f"search:{sid}-{kind}:said", icon, "sites", site_label(site["url"]), words, f"seo_site:{sid}", said=True)
                for kind, icon, words in found]
    return out


def _outside_things(v: View) -> list[Thing]:
    """A server's report moved to another section is still a server."""
    names = {outside.key_of(s): (s.name, "machines") for s in v.servers}
    names |= {key: (plain_title(v.reports[j.name].title).split(" · ")[0] if j.name in v.reports else j.name, v.sections[j.name])
              for j in v.jobs if (key := outside.job_key(j.name)) not in names}
    out = []
    for key, (name, section) in names.items():
        verdict = v.outside.get(key) if key else None
        if verdict and verdict.bad:
            out.append(Thing(f"open:{key}:{'+'.join(map(str, verdict.bad))}", "🟠", section, name, verdict.words,
                             None, t("закрой порт на сервере или в роутере"), ports=(key, tuple(verdict.bad)), said=True))
    return out


async def collect(v: View) -> list[Thing]:
    """Everything that is not in order, the worst first — hidden things included."""
    out = [*await _site_things(v), *await _job_things(v), *await _own_things(v), *await _said_things(v), *_outside_things(v), *await _end_things(v)]
    return sorted(out, key=lambda x: servers_mod.RANK.get(x.icon, 9))


async def split(v: View) -> tuple[list[Thing], list[Thing]]:
    """(what to show, what the owner has put aside)"""
    fine = [f"open:{key}:" for key, x in v.outside.items() if x.icon == "✅"]
    fine += [f"mail:{domain}:" for icon, domain, *_ in v.mail if icon == "✅"]
    fine += [f"site:{site['id']}:" for site, icon, _ in v.states if icon == "✅"
             and not findings.of_site(site["url"], await sitestatus.get(site["id"]), [])]
    things = await collect(v)
    states = ("own:", "stale:", "job:")
    own = {x.key for x in things if x.key.startswith(states)}
    sets = ("pub:", "jobs:", "search:", "vulns:", "skipped:", "pr:", "gh:")
    there = {x.key.rpartition(":")[0] for x in things if x.key.startswith(sets)}
    await todo.healed(lambda key: key.startswith(states) and key not in own or key.startswith(tuple(fine))
                      or key.startswith(sets) and key.rpartition(":")[0] not in there)
    await todo.narrow(x.key for x in things)
    marks = await todo.marks()
    aside = [x for x in things if x.waits or todo.hiding(marks, x.key, x.icon)]
    return [x for x in things if x not in aside], aside


def _until(marks: dict[str, dict], x: Thing) -> str | None:
    """The day the answer to it ends; None — «пока не станет хуже»."""
    return marks.get(todo.hiding(marks, x.key, x.icon) or "", {}).get("until")


def _folded_aside(marks: dict[str, dict], aside: list[Thing]) -> list[Thing]:
    return todo.fold(aside, lambda x: _until(marks, x))     # put off together — one line; to another day — another


async def folded(v: View) -> tuple[list[Thing], list[Thing]]:
    """split() as the owner sees it: the lines of one report are one thing."""
    things, aside = await split(v)
    return todo.fold(things), _folded_aside(await todo.marks(), aside)


async def _now() -> tuple[list[Thing], list[Thing]]:
    return await split(await gather())


todo.provide(_now)      # the morning and the weekly message ask without knowing the screens


# ── The list ─────────────────────────────────────────────────────────────────

async def _page(wanted: int) -> tuple[str, InlineKeyboardMarkup, list[Thing]]:
    """(text, keyboard, the things in it)"""
    things, aside = await folded(await gather())
    pages = max(1, -(-len(things) // PER_PAGE))
    n = min(max(wanted, 0), pages - 1)
    shown = things[n * PER_PAGE:(n + 1) * PER_PAGE]
    lines = [t("📋 Дела"), ""]
    rows = []
    for i, x in enumerate(shown, n * PER_PAGE + 1):
        lines.append(f"{i}. {todo.line(x)}")
        rows.append([InlineKeyboardButton(text=f"{i}. {x.icon} {x.title}"[:60], callback_data=f"todo:{x.tag}")])
    if things:
        lines += ["", t("Нажми на дело — скажу, что с ним сделать. Там же его можно отложить.")]
    else:
        lines.append(t("✅ Делать ничего не нужно."))
    nav = [InlineKeyboardButton(text=arrow, callback_data=f"todo:p:{to}")
           for arrow, to in (("◀", n - 1), ("▶", n + 1)) if 0 <= to < pages]
    if nav:
        rows.append(nav)
    if aside:
        rows.append([InlineKeyboardButton(text=t("💤 Отложено: {n}").format(n=len(aside)), callback_data="todo:aside")])
    rows.append([InlineKeyboardButton(text=t("🏠 Главная"), callback_data="menu_main")])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows), shown


async def page(wanted: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    return (await _page(wanted))[:2]


async def open_page(call: CallbackQuery, wanted: int = 0, above: str = "", draw=render):
    """Draw the list, under a line about what was just done; its things are
    seen once Telegram has taken the screen."""
    text, kb, shown = await _page(wanted)
    await draw(call, f"{above}\n\n{text}" if above else text, kb)
    await todo.remember(todo.seen(shown))


async def aside_page() -> tuple[str, InlineKeyboardMarkup]:
    _, aside = await split(await gather())
    marks = await todo.marks()
    aside = _folded_aside(marks, aside)
    lines = [t("💤 Отложено"), ""]
    for x in aside:
        until = _until(marks, x.each[0])
        when = x.waits or (t("вернётся {when}").format(when=stamp(datetime.fromisoformat(until))) if until
                           else t("молчу, пока не станет хуже"))
        lines.append(f"{todo.line(x)}\n   ↳ {when}")
    if not aside:
        lines.append(t("Ничего не отложено."))
    rows = [[InlineKeyboardButton(text=t("↩️ Вернуть все в дела"), callback_data="todo:back")]] if any(not x.waits for x in aside) else []
    rows.append([InlineKeyboardButton(text=t("← Дела"), callback_data=PAGE)])
    return "\n".join(lines[:60]), InlineKeyboardMarkup(inline_keyboard=rows)


def _card_lines(x: Thing) -> list[str]:
    """The lines of a joined thing that fit its card."""
    lines = [f"{p.icon} {esc(p.report[2])} — {esc(p.words)}" for p in x.parts]
    while len("\n".join(lines)) > CARD_CHARS:
        lines.pop()
    return lines


def card(x: Thing) -> tuple[str, InlineKeyboardMarkup]:
    parts = _card_lines(x)
    if len(parts) < len(x.parts):
        parts.append(t("… и ещё {n}").format(n=len(x.parts) - len(parts)))
    whole = x.full if len(x.full) <= CARD_CHARS else ""
    said = whole or x.words
    lines = [f"{x.icon} <b>{esc(x.title)}</b>", *(parts or
                                                  [esc(said[:1].upper() + said[1:])])]
    if x.todo:
        lines += ["", t("Что сделать: {todo}.").format(todo=esc(x.todo.rstrip(".")))]
    rows = []
    if x.url:
        rows.append([InlineKeyboardButton(text=t("↗️ Открыть сайт"), url=x.url)])
    if x.callback:
        rows.append([InlineKeyboardButton(text=t("🔍 Подробно"), callback_data=x.callback)])
    if x.ports:
        rows.append([outside.allow_button(x.ports[0], list(x.ports[1]))])
    if x.key.startswith(GONE) and whole:       # only for what the card has named
        rows.append([InlineKeyboardButton(text=t("🗑 Удалил сам"), callback_data=f"todo:gone:{x.tag}")])
    rows.append([InlineKeyboardButton(text=t("✅ Сделал"), callback_data=f"todo:done:{x.tag}"),
                 InlineKeyboardButton(text=t("🕘 Напомнить позже"), callback_data=f"todo:later:{x.tag}")])
    rows.append([InlineKeyboardButton(text=t("🔕 Не напоминать") if x.hush else t("🚫 Не надо"),
                                      callback_data=f"todo:never:{x.tag}")])
    rows.append([InlineKeyboardButton(text=t("← Дела"), callback_data=PAGE)])
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


def _later_kb(x: Thing) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        *([InlineKeyboardButton(text=t(words), callback_data=f"todo:d{days}:{x.tag}")] for days, words in SNOOZES.items()),
        [InlineKeyboardButton(text=t("← Назад"), callback_data=f"todo:{x.tag}")]])


async def _all() -> list[Thing]:
    """As the screens draw them, then line by line, then what is put aside: a button may be of any."""
    things, aside = await split(await gather())
    return [*todo.fold(things), *things, *_folded_aside(await todo.marks(), aside), *aside]


async def _find(tag: str) -> Thing | None:
    return next((x for x in await _all() if x.tag[6:] == tag[6:]), None)       # by what is wrong: it is enough


async def _open_card(call: CallbackQuery, x: Thing):
    await render(call, *card(x))
    await todo.remember(todo.seen([x], len(_card_lines(x)) or 1))


async def _gone(call: CallbackQuery, tag: str):
    """No such thing: over, or it has changed since the list was drawn."""
    now = next((x for x in await _all() if x.tag[:6] == tag[:6]), None)
    if now is None:
        await ack(call, t("Этого дела уже нет — всё в порядке"), show_alert=True)
        await open_page(call)
        return
    await ack(call, t("Дело изменилось — вот что сейчас"), show_alert=True)
    await _open_card(call, now)


def _morning(days: int) -> datetime:
    """The start of the day `days` ahead, in the owner's zone: the thing is back before the morning message."""
    day = billing.today() + timedelta(days=days)
    return datetime.combine(day, time(), local_tz())


async def _put_aside(x: Thing, until: datetime | None):
    for part in x.each:
        await todo.hide(part.key, part.icon, until)
    if x.incident is not None:      # «лежит уже…» rings by itself: the answer is for it too
        await set_state(f"ack:{x.incident}", until.astimezone(UTC).isoformat() if until else ACK_UNTIL_UP)


async def _answer(x: Thing, what: str) -> str:
    """Carry out one of the three answers; the words for the toast."""
    if x.event and what in ("done", "never"):       # it happened once: nothing to look at again
        await todo.close([x.event])
        return t("Убрал из дел")
    if what == "done":
        if x.bill is not None and (s := await billing.get(x.bill)) and x.key == f"bill:{s.id}:{s.due}":
            s = await billing.mark_paid(s)
            return t("Записал. Следующее списание — {date}").format(date=day_words(s.due_date)) if s else t("Записал")
        await _put_aside(x, utcnow() + timedelta(days=1))
        return t("Хорошо. Если завтра не изменится — верну в дела")
    if what == "never":
        if x.hush:
            await billing.set_quiet(x.hush, True)
            return t("Больше не напоминаю. Вернуть — «📅 Сроки»")
        await _put_aside(x, None)
        return t("Убрал. Станет хуже — скажу")
    days = int(what[1:])
    await _put_aside(x, _morning(days))
    return t("Отложил до {date}").format(date=day_words(_morning(days).date()))


@router.callback_query(F.data == PAGE)
async def cb_page(call: CallbackQuery):
    await ack(call)
    await open_page(call)


@router.callback_query(F.data == "todo:a")
async def cb_page_from_alert(call: CallbackQuery):
    """From the morning message: the list comes below, the message stays."""
    await ack(call)
    await open_page(call, draw=show)


@router.callback_query(F.data.startswith("todo:p:"))
async def cb_turn(call: CallbackQuery):
    await ack(call)
    await open_page(call, cb_int(call.data.split(":")[2]) or 0)


@router.callback_query(F.data == "todo:aside")
async def cb_aside(call: CallbackQuery):
    await ack(call)
    await render(call, *await aside_page())


@router.callback_query(F.data == "todo:back")
async def cb_back(call: CallbackQuery):
    if not await ack(call):
        await call.message.answer(t(STALE_TAP))
        return
    _, aside = await split(await gather())
    marks = await todo.marks()
    await todo.show([said for said in marks if any(todo.covers(said, x.key) or todo.covers(x.key, said)
                                                          for x in aside)])
    for x in aside:
        if x.incident is not None:
            await set_state(f"ack:{x.incident}", None)
    await open_page(call)


@router.callback_query(F.data.regexp(r"^todo:(done|never|later|d1|d7|d30):[0-9a-f]{12}$"))
async def cb_answer(call: CallbackQuery):
    _, what, tag = call.data.split(":")
    x = await _find(tag)
    if x is None:
        await _gone(call, tag)
        return
    if what == "later":
        await ack(call)
        await render(call, f"{card(x)[0]}\n\n{t('Когда напомнить?')}", _later_kb(x))
        return
    if not await ack(call, t("Записываю…")):
        await call.message.answer(t(STALE_TAP))
        return
    said = await _answer(x, what)
    await open_page(call, above=t("«{name}»: {said}.").format(name=esc(x.title), said=said[:1].lower() + said[1:]))


@router.callback_query(F.data.regexp(r"^todo:gone:[0-9a-f]{12}$"))
async def cb_deleted(call: CallbackQuery):
    """«🗑 Удалил сам»: exactly the repositories the card named are not missed any more."""
    tag = call.data.split(":")[2]
    x = await _find(tag)
    if x is None or not x.key.startswith(GONE):
        await _gone(call, tag)
        return
    if not await ack(call, t("Записываю…")):
        await call.message.answer(t(STALE_TAP))
        return
    named = set(x.key.removeprefix(GONE).split("+"))
    await github.forget([name for name in (await github.last_report() or {}).get("gone") or [] if _short(name) in named])
    await open_page(call, above=t("🗑 Запомнил: удалены нарочно, больше о них не напомню."))


@router.callback_query(F.data.regexp(r"^todo:[0-9a-f]{12}$"))
async def cb_card(call: CallbackQuery):
    x = await _find(call.data.split(":")[1])
    if x is None:
        await _gone(call, call.data.split(":")[1])
        return
    await ack(call)
    await _open_card(call, x)


@router.callback_query(F.data.startswith("out:ok:"))
async def cb_allow(call: CallbackQuery):
    """«👌 Так и должно быть» under an open port — on the alert or in the list."""
    if not await ack(call):
        await call.message.answer(t(STALE_TAP))
        return
    _, _, tag, ports, *_ = call.data.split(":")
    key = await outside.allow(tag, outside.unpack(ports))
    words = (t("👌 Запомнил: этот порт открыт нарочно, больше о нём не напомню.") if key
             else t("Этого сервера уже нет в списке."))
    if call.data.endswith(":a"):
        await call.message.answer(words)
        return
    if not call.data.endswith(":m"):
        await open_page(call, above=words)
        return
    text, kb = await machines_page()
    await render(call, f"{words}\n\n{text}", kb)
