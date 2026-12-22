"""📋 Дела — everything that waits for the owner, in one numbered list: what
broke, what a bot or a machine asks for, what is to be paid, what ends. The
main screen shows its first lines, the morning message only what is new
in it. A thing opens as a card: what it is, the way to its own screen and
three answers — «Сделал», «Напомнить позже», «Не надо» (services.todo)."""

import hashlib
import re
from datetime import UTC, date, datetime, time, timedelta

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from db.database import get_state, set_state
from handlers.blocks import machines_page
from handlers.common import STALE_TAP, ack, cb_int, render, show
from handlers.overview import PROBLEM_ICONS, View, card_of, gather, is_backup, plain_title
from monitors.mail_checker import MAIL_CHECKS
from monitors.reach import is_down
from reports.scheduler import ACK_UNTIL_UP
from services import billing, deadlines, heartbeats, outside, register, sitestatus, todo
from services import servers as servers_mod
from services.todo import Thing
from utils.clock import local_tz, stamp, utcnow
from utils.i18n import t
from utils.text import day_words, esc
from utils.urls import is_web_page, site_label

router = Router(name="todo")

PAGE = "todo"
PER_PAGE = 8
SNOOZES = {1: "🕘 Завтра утром", 7: "🗓 Через неделю", 30: "📆 Через месяц"}


def _same(words: str) -> str:
    """The trouble behind the words: «5 помех в поиске» and «1 помеха…» are
    one — no numbers, the first letters of each word."""
    stems = "".join(w[:4] for w in re.findall(r"[^\W\d]+", words))
    return hashlib.sha1(stems.encode()).hexdigest()[:8]


def _said(v: View, site_id: int, *, mail: bool = False) -> bool:
    """Every open incident behind the line has been announced. A 🟠 search
    finding never is: its alerted_at means «decided not to write»."""
    mine = [i for i in v.incidents if i["site_id"] == site_id and (i["check_type"] in MAIL_CHECKS) == mail]
    return bool(mine) and all(i["alerted_at"] and (i["check_type"] != "seo" or i["severity"] == "critical") for i in mine)


def _from_looks(status: dict) -> dict[str, list[str]]:
    """Search obstacles and dead links by the last look, with an incident or
    not yet (the first day of a site); «?…» — that look did not see all."""
    out = {}
    for kind in ("seo", "links"):
        found = status.get(kind) or {}
        marks = [f"{kind}.{x}" for x in found.get("marks") or [] if found.get("status") != "error"]
        if found.get("status") == "error" or found.get("incomplete"):
            marks.append(f"?{kind}")
        if marks:
            out[kind] = marks
    return out


def _of_incident(i: dict, status: dict) -> list[str]:
    """The number tells this trouble from the next one of its kind."""
    kind, name, red = i["check_type"], f"{i['check_type']}{i['id']}", "!" * (i["severity"] == "critical")
    found = status.get(kind) or {}
    if kind == "reach":
        down = [f"{name}.{c}{red}" for c, seen in sorted((found.get("seen") or {}).items()) if is_down(*seen)]
        return down or [name + red]
    if kind == "deep":      # other pages at every look: twice as many is news, not another page
        return [name + red, f"?{name}", *(f"{name}.{n}{red}" for n in (2, 4, 8, 16, 32) if n <= (found.get("errors") or 0))]
    if kind == "security":
        return [name + red, *(f"{name}.{f['code']}" for f in found.get("findings") or [])]
    return [name + red]


async def _kinds(v: View, site_id: int, words: str) -> tuple[str, int | None]:
    """(everything the site suffers from, the incident when it is down):
    «Не надо» to one trouble must not hide another (services.todo.covers) —
    nor the next fall of a site that got up."""
    mine = [i for i in v.incidents if i["site_id"] == site_id and i["check_type"] not in MAIL_CHECKS]
    down = next((i["id"] for i in mine if i["check_type"] == "availability"), None)
    status = await sitestatus.get(site_id)
    looks = _from_looks(status)
    out = {k for marks in looks.values() for k in marks}
    out |= {k for i in mine if i["check_type"] not in looks for k in _of_incident(i, status)}
    return "+".join(sorted(out)) or _same(words.replace(t("чинится, "), "")), down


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
            kind, down = await _kinds(v, site["id"], words)
            out.append(Thing(f"site:{site['id']}:{kind}", icon, section, site_label(site["url"]), words, f"check_site:{site['id']}",
                             incident=down, said=_said(v, site["id"])))
    out += [Thing(f"mail:{domain}:{await _mail_kinds(v, sid, words)}", icon, "sites", t("Почта {domain}").format(domain=domain), words,
                  f"mail:{sid}", said=_said(v, sid, mail=True)) for icon, domain, words, sid in v.mail if icon in PROBLEM_ICONS]
    return out


async def _job_things(v: View) -> list[Thing]:
    out = []
    for j in v.jobs:
        section, r = v.sections[j.name], v.reports.get(j.name)
        title = plain_title(r.title).split(" · ")[0] if r else j.name
        # A 🔴 line says itself why the mark is missing.
        if j.icon in PROBLEM_ICONS and not (r and j.icon == "🔴"):
            out.append(Thing(f"job:{j.name}", j.icon, section, title, j.state, f"hb_show:{j.name}" if card_of(j.name) else None, said=True))
        if r is None or not servers_mod.in_touch(j):
            continue
        raw = {i["name"]: i for i in (await heartbeats.job_status(j.name) or {}).get("items", [])}
        rung = await heartbeats.red_said(j.name) if j.reporting else None
        for icon, name, text in r.items:
            if icon not in PROBLEM_ICONS:
                continue
            item = raw.get(name, {})
            where = "copies" if section != "bots" and is_backup({"name": name, **item}) else section
            out.append(Thing(f"report:{j.name}:{name}", icon, where, f"{title}: {name}", text, card_of(j.name),
                             item.get("todo") or "", said=icon == "🔴" and name == rung))
    return out


async def _own_things(v: View) -> list[Thing]:
    out = []
    if v.watchdog and v.watchdog.icon in PROBLEM_ICONS:
        out.append(Thing("own:watchdog", v.watchdog.icon, "bots", t("Сторож {name}").format(name=v.watchdog.name),
                         v.watchdog.state, "setup:watchdog", said=await get_state("watchdog_alerted") is not None))
    if v.backup[0] in PROBLEM_ICONS:
        out.append(Thing("own:backup", v.backup[0], "copies", t("База этого бота"), v.backup[1], "blk:copies"))
    if v.deploy:
        out.append(Thing("own:deploy", "🟠", "machines" if v.railway else "bots", t("Новая версия бота"),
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
        out.append(Thing("own:payments", "⚠️", "ends", t("Файл оплат"), why[0], "bill:reg", why[1]))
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
    out = [*await _site_things(v), *await _job_things(v), *await _own_things(v), *_outside_things(v), *await _end_things(v)]
    return sorted(out, key=lambda x: servers_mod.RANK.get(x.icon, 9))


async def split(v: View) -> tuple[list[Thing], list[Thing]]:
    """(what to show, what the owner has put aside)"""
    fine = [f"open:{key}:" for key, x in v.outside.items() if x.icon == "✅"]
    fine += [f"mail:{domain}:" for icon, domain, *_ in v.mail if icon == "✅"]
    fine += [f"site:{site['id']}:" for site, icon, _ in v.states if icon == "✅"
             and not any(k[0] == "?" for marks in _from_looks(await sitestatus.get(site["id"])).values() for k in marks)]
    things = await collect(v)
    own = {x.key for x in things if x.key.startswith("own:")}
    await todo.healed(lambda key: key.startswith("own:") and key not in own or key.startswith(tuple(fine)))
    await todo.narrow(x.key for x in things)
    marks = await todo.marks()
    aside = [x for x in things if todo.hiding(marks, x.key, x.icon)]
    return [x for x in things if x not in aside], aside


async def _now() -> tuple[list[Thing], list[Thing]]:
    return await split(await gather())


todo.provide(_now)      # the morning and the weekly message ask without knowing the screens


# ── The list ─────────────────────────────────────────────────────────────────

async def page(wanted: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    things, aside = await split(await gather())
    pages = max(1, -(-len(things) // PER_PAGE))
    n = min(max(wanted, 0), pages - 1)
    shown = things[n * PER_PAGE:(n + 1) * PER_PAGE]
    await todo.remember(todo.seen(shown))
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
    return "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


async def aside_page() -> tuple[str, InlineKeyboardMarkup]:
    _, aside = await split(await gather())
    marks = await todo.marks()
    lines = [t("💤 Отложено"), ""]
    for x in aside:
        until = marks.get(todo.hiding(marks, x.key, x.icon) or "", {}).get("until")
        when = (t("вернётся {when}").format(when=stamp(datetime.fromisoformat(until))) if until
                else t("молчу, пока не станет хуже"))
        lines.append(f"{todo.line(x)}\n   ↳ {when}")
    if not aside:
        lines.append(t("Ничего не отложено."))
    rows = [[InlineKeyboardButton(text=t("↩️ Вернуть все в дела"), callback_data="todo:back")]] if aside else []
    rows.append([InlineKeyboardButton(text=t("← Дела"), callback_data=PAGE)])
    return "\n".join(lines[:60]), InlineKeyboardMarkup(inline_keyboard=rows)


def card(x: Thing) -> tuple[str, InlineKeyboardMarkup]:
    lines = [f"{x.icon} <b>{esc(x.title)}</b>", esc(x.words[:1].upper() + x.words[1:])]
    if x.todo:
        lines += ["", t("Что сделать: {todo}.").format(todo=esc(x.todo.rstrip(".")))]
    rows = []
    if x.url:
        rows.append([InlineKeyboardButton(text=t("↗️ Открыть сайт"), url=x.url)])
    if x.callback:
        rows.append([InlineKeyboardButton(text=t("🔍 Подробно"), callback_data=x.callback)])
    if x.ports:
        rows.append([outside.allow_button(x.ports[0], list(x.ports[1]))])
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


async def _find(tag: str) -> Thing | None:
    return next((x for x in await collect(await gather()) if x.tag == tag), None)


def _morning(days: int) -> datetime:
    """The start of the day `days` ahead, in the owner's zone: the thing is back before the morning message."""
    day = billing.today() + timedelta(days=days)
    return datetime.combine(day, time(), local_tz())


async def _put_aside(x: Thing, until: datetime | None):
    await todo.hide(x.key, x.icon, until)
    if x.incident is not None:      # «лежит уже…» rings by itself: the answer is for it too
        await set_state(f"ack:{x.incident}", until.astimezone(UTC).isoformat() if until else ACK_UNTIL_UP)


async def _answer(x: Thing, what: str) -> str:
    """Carry out one of the three answers; the words for the toast."""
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
    await render(call, *await page())


@router.callback_query(F.data == "todo:a")
async def cb_page_from_alert(call: CallbackQuery):
    """From the morning message: the list comes below, the message stays."""
    await ack(call)
    await show(call, *await page())


@router.callback_query(F.data.startswith("todo:p:"))
async def cb_turn(call: CallbackQuery):
    await ack(call)
    await render(call, *await page(cb_int(call.data.split(":")[2]) or 0))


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
    await render(call, *await page())


@router.callback_query(F.data.regexp(r"^todo:(done|never|later|d1|d7|d30):[0-9a-f]{12}$"))
async def cb_answer(call: CallbackQuery):
    _, what, tag = call.data.split(":")
    x = await _find(tag)
    if x is None:
        await ack(call, t("Этого дела уже нет — всё в порядке"), show_alert=True)
        await render(call, *await page())
        return
    if what == "later":
        await ack(call)
        await render(call, f"{card(x)[0]}\n\n{t('Когда напомнить?')}", _later_kb(x))
        return
    if not await ack(call, t("Записываю…")):
        await call.message.answer(t(STALE_TAP))
        return
    said = await _answer(x, what)
    text, kb = await page()
    await render(call, f"{t('«{name}»: {said}.').format(name=esc(x.title), said=said[:1].lower() + said[1:])}\n\n{text}", kb)


@router.callback_query(F.data.regexp(r"^todo:[0-9a-f]{12}$"))
async def cb_card(call: CallbackQuery):
    x = await _find(call.data.split(":")[1])
    if x is None:
        await ack(call, t("Этого дела уже нет — всё в порядке"), show_alert=True)
        await render(call, *await page())
        return
    await ack(call)
    await render(call, *card(x))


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
    text, kb = await (machines_page() if call.data.endswith(":m") else page())
    await render(call, f"{words}\n\n{text}", kb)
