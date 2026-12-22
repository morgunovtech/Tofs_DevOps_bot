"""🔎 Search & AI visibility for one site.

One screen: what the audit measured (nothing blocks the robots / the site
is closed), what Search Console and Webmaster know about the index (when
connected, with the age of that data), and a numbered list of what gets in
the way — each with a «💡» button that opens the steps for this site's
hosting. Every list entry is an action; what is fine is a caption line.
The screen opens instantly from the snapshot; «🔄 Проверить снова» runs a
live audit (~30 s) and refreshes the index data too. A site closed from
search on purpose (services.search_closed) says so instead of 🔴, and the
choice is made and undone here or under the 🔴 alert."""

from aiogram import F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from db.database import get_open_incident, get_state, resolve_incident, save_incident, set_state
from handlers.common import STALE_TAP, ack, render, site_by_cb, with_running_bar
from monitors.base import SeoProblem
from monitors.seo_checker import check_all_seo, incident_message
from reports.scheduler import tell_search_reopened
from services import bing, claude_fix, findings, index_status, notifier, search_closed, seo_fixes, sitestatus
from services import hosting as hosting_svc
from services.actions import closed_on_purpose_button, seo_fix_keyboard
from services.humanize import level_icon
from utils.i18n import fmt_duration, plural, t
from utils.text import clip, esc
from utils.urls import is_web_page, site_label

router = Router(name="seo")

FRESH_MINUTES = 24 * 60
MAX_ITEMS = 6
AI_CODES = {"robots_ai", "ai_blocked", "ai_cf_blocked", "no_js"}
CF_SEEN = "ai_cf_seen:{}"   # the owner opened the Cloudflare check for this site


def grouped(problems: list[dict]) -> list[tuple[str, str, list[str]]]:
    """[(code, severity, [messages])] in first-seen order — one list item and
    one button per kind of problem, however many pages share it."""
    out: dict[str, tuple[str, list[str]]] = {}
    for p in problems:
        code = p.get("code") or "?"
        if code not in out:
            out[code] = (p.get("severity", "warning"), [])
        out[code][1].append(p.get("message", ""))
    return [(code, sev, msgs) for code, (sev, msgs) in out.items()]


def _ago(seo: dict) -> str:
    age = sitestatus.age_minutes(seo)
    if age is None:
        return ""
    return t("только что") if age < 2 else t("{duration} назад").format(duration=fmt_duration(int(age)))


def _hindrances(n: int) -> str:
    return f"{n} {plural(n, "помеха", "помехи", "помех")}"


def index_lines(snap: dict, google_on: bool | str, yandex_on: bool | str, bing_on: bool = False,
                closed: bool = False) -> tuple[list[str], list[str]]:
    """(lines about the index, engines that say the site is NOT there).
    Says only what a fresh answer says; old data is dated, not asserted.
    google_on, yandex_on: index_status.engines() — connected, or the reason
    the service gives nothing (a refused token).
    closed: the owner closed the site from search on purpose — «not in the
    index» is what they asked for, a fact without a level."""
    lines, absent = [], []
    level = "" if closed else " 🔴"
    g = snap.get("google") if google_on else None
    if google_on:
        if not g:
            lines.append(t("⚠️ Google Search Console: не смог получить данные — {why}").format(why=esc(google_on)) if isinstance(google_on, str) else t("📇 Google: подключён, данные появятся после утренней проверки"))
        else:
            indexed = g.get("verdict") == "PASS"
            crawl = index_status.fmt_day(g.get("last_crawl"))
            if index_status.is_stale(g):
                on = index_status.fmt_day(g.get("at"))
                lines.append(t("📇 Google: по данным на {on} главная {words} в индексе").format(on=on, words=t("была") if indexed else t("не была"))
                             + ("" if indexed else f"{level} ({esc(index_status.coverage_words(g.get('coverage')))})")
                             + t(" — свежих нет"))
            elif indexed:
                lines.append(t("📇 Google: главная в индексе") + (t(" (обход {crawl})").format(crawl=crawl) if crawl else ""))
            elif closed:
                lines.append(t("📇 Google: главной нет в индексе ({v})").format(
                    v=esc(index_status.coverage_words(g.get('coverage')))))
            else:
                lines.append(t("📇 Google: главной нет в индексе 🔴 ({v})").format(
                    v=esc(index_status.coverage_words(g.get('coverage')))))
                absent.append("Google")
            if not index_status.is_stale(g) and index_status.canonical_differs(g):
                lines.append(t("📇 Google: главной копией считает {google}, а страница называет {user} 🟠").format(
                    google=esc(g["google_canonical"]), user=esc(g["user_canonical"])))
            if (rich := g.get("rich_issues") or []) and not index_status.is_stale(g):
                lines.append(t("📇 Google: в разметке страницы {words} ({types}) 🟠").format(
                    words=index_status.rich_count_words(rich), types=esc(index_status.rich_types(rich))))
    y = snap.get("yandex") if yandex_on else None
    if yandex_on:
        if not y:
            lines.append(t("⚠️ Яндекс.Вебмастер: не смог получить данные — {why}").format(why=esc(yandex_on)) if isinstance(yandex_on, str) else t("📇 Яндекс: подключён, данные появятся после утренней проверки"))
        else:
            chunk, pages, stale = [], y.get("searchable_pages"), index_status.is_stale(y)
            if pages is not None:
                if pages > 0:
                    chunk.append(t("{pages} стр. в поиске").format(pages=pages))
                elif closed:
                    chunk.append(t("в поиске 0 страниц"))
                else:
                    chunk.append(t("в поиске 0 страниц 🔴"))
                    if not stale:
                        absent.append(t("Яндекс"))
            if y.get("sqi") is not None:
                chunk.append(t("ИКС {sqi}").format(sqi=y['sqi']))
            if problems := y.get("alert_problems") or {}:
                n = index_status.yandex_problem_count(problems)
                words = plural(n, 'проблема', 'проблемы', 'проблем')
                if closed:      # «closed to the robot» is one of them, and the summary does not say which
                    chunk.append(t("{n} {words} в Вебмастере").format(n=n, words=words))
                else:
                    chunk.append(t("{icon} {n} {words} в Вебмастере").format(icon=level_icon(index_status.yandex_problem_level(problems)), n=n, words=words))
            if chunk:
                prefix = t("по данным на {fmt_day}: ").format(fmt_day=index_status.fmt_day(y.get('at'))) if stale else ""
                lines.append(t("📇 Яндекс: ") + prefix + ", ".join(chunk))
    b = snap.get("bing") if bing_on else None
    if b:
        prefix = t("по данным на {fmt_day}: ").format(fmt_day=index_status.fmt_day(b.get("at"))) if index_status.is_stale(b) else ""
        if b.get("verified") is False:
            lines.append(t("📇 Bing: ") + prefix + t("сайт не подтверждён 🟠"))
        else:
            chunk = []
            if isinstance(b.get("in_index"), int):
                chunk.append(t("{n} стр. в индексе").format(n=b["in_index"]) + (" 🟠" if b["in_index"] == 0 and not closed else ""))
            if b.get("issues"):
                chunk.append(t("🟠 ошибок обхода: {n}").format(n=b["issues"]))
            if b.get("bad_feeds"):
                chunk.append(t("🟠 sitemap не читается"))
            if chunk:
                lines.append(t("📇 Bing: ") + prefix + ", ".join(chunk))
    return lines, absent


def ai_unseen(seo: dict, codes: set[str], hosting: str | None) -> bool:
    """A Cloudflare site the audit found open to AI: robots.txt lets the bots
    in and a request with their signature passed. Cloudflare recognises the
    real crawlers by address (and blocks them by default on domains added
    since July 2025), which no request from here can show — so the screen
    does not say «open to AI assistants» and offers the check in the panel.
    With the token's Zone → Bot Management → Read the audit reads the zone's
    «Block AI bots» itself (cf_ai) — then it is seen, not guessed. A
    robots.txt ban hidden by «closed from search on purpose» still counts:
    the site is not open to AI either."""
    codes = codes | hidden_codes(seo)
    return (hosting == "cloudflare" and seo.get("status") not in (None, "error")
            and seo.get("cf_ai") not in ("open", "block")
            and not codes & {"robots_ai", "ai_blocked", "ai_cf_blocked"})


def hidden_codes(seo: dict) -> set[str]:
    """The findings «closed from search on purpose» keeps off the list."""
    return {p.get("code") for p in seo.get("hidden") or []}


async def cloudflare_check_pending(site_id: int, snap: dict) -> bool:
    """The site card says it once: until the owner has opened «🤖 Проверить
    в Cloudflare», a clean Cloudflare site carries a line and a button about
    what the audit cannot see. The search screen keeps it in its caption."""
    seo = snap.get("seo") or {}
    codes = {p.get("code") for p in seo.get("problems") or []}
    return ai_unseen(seo, codes, snap.get("hosting")) and not await get_state(CF_SEEN.format(site_id))


def headline(seo: dict, groups: list[tuple[str, str, list[str]]], absent: list[str],
             ai_checked: bool = True) -> str:
    """Asserts only what was measured: robots/noindex → «открыт/закрыт»,
    an index verdict → only when Search Console / Webmaster said so, access
    for AI assistants → only where the probe can see it (not on Cloudflare)."""
    n = len(groups)
    if not seo or seo.get("status") is None:
        return t("⏳ Аудита ещё не было — нажми «🔄 Проверить снова».")
    if seo.get("incomplete"):
        # robots.txt or the homepage did not answer: the audit saw a part of
        # the site and has no verdict — and closed nothing (monitors.seo_checker).
        return (t("⚠️ Часть проверки не удалась (robots.txt или главная не ответили) — вердикта нет; открытые проблемы остаются в «Что сейчас не так»."))
    if seo.get("status") == "error":
        return t("⚠️ Сайт не открывался, когда я проверял — аудит пропущен. Нажми «🔄 Проверить снова».")
    if seo.get("closed"):
        # The owner's choice, not a finding: no level icon, the list below
        # holds only what still matters on a closed site.
        tail = (t(" Ещё есть {hindrances} — у каждой кнопка «что делать».").format(hindrances=_hindrances(n))
                if n else "")
        day = search_closed.day(seo["closed"])
        return (t("ℹ️ <b>Сайт закрыт от поисковиков нарочно</b> — ты так решил{when}. Запрет не считаю проблемой "
                  "и не напоминаю о нём; если сайт снова откроется поиску, скажу один раз.").format(
                    when=f" {day}" if day else "") + tail)
    if any(g[1] == "critical" for g in groups):
        return t("🔴 <b>Сайт закрыт от поиска</b> — Google и Яндекс уберут его при следующем обходе.")
    if absent:
        where = t(" и ").join(absent).replace("Яндекс", "Яндексе")
        tail = (t(" Есть {hindrances} — начни с {words}.").format(hindrances=_hindrances(n), words=t("неё") if n == 1 else t("них")) if n
                else t(" С моей стороны помех нет — причину покажет Search Console или Вебмастер."))
        return t("🔴 <b>В {where} сайта нет</b>.{tail}").format(where=where, tail=tail)
    if n:
        return t("🟠 Сайт открыт для поисковиков, но есть {hindrances} — у каждой кнопка «что делать».").format(hindrances=_hindrances(n))
    if not ai_checked:
        return t("✅ Сайт открыт для поисковиков, помех нет.")
    return t("✅ Сайт открыт для поисковиков и ИИ-ассистентов, помех нет.")


def seo_text(url: str, snap: dict, *, google_on: bool | str = False, yandex_on: bool | str = False) -> str:
    """Pure: the audit screen from the site snapshot. Messages may contain
    raw tags («нет <title>») and are escaped here."""
    label = esc(site_label(url))
    seo = snap.get("seo") or {}
    problems = seo.get("problems") or []
    groups = grouped(problems)
    closed = bool(seo.get("closed"))
    idx_lines, absent = index_lines(snap, google_on, yandex_on, bing.available(), closed=closed)
    codes = {g[0] for g in groups}
    seen = codes | hidden_codes(seo)       # what the audit found, listed or not
    unseen = ai_unseen(seo, codes, snap.get("hosting"))
    lines = [t("🔎 {label} в поиске и у ИИ").format(label=label), "", headline(seo, groups, absent, ai_checked=not unseen)]
    blocks = [p.get("message", "") for p in seo.get("hidden") or [] if p.get("code") in search_closed.BLOCKS]
    if closed and blocks:
        lines.append(t("🙈 Что закрывает: {what}").format(what="; ".join(esc(m) for m in blocks[:3])))
    chars = seo.get("no_js_chars")
    if "robots_ai" in seen:
        lines.append(t("🤖 ИИ-ассистенты: сайт для них закрыт."))
    elif "ai_cf_blocked" in codes:
        lines.append(t("🤖 ИИ-ассистенты: Cloudflare их не пускает — в зоне включено «Block AI bots»."))
    elif "ai_blocked" in codes:
        lines.append(t("🤖 ИИ-ассистенты: запрос с их подписью получает отказ — скорее всего, сайт для них закрыт."))
    elif "no_js" in codes:
        lines.append(t("🤖 ИИ-ассистенты: видят почти пустую страницу — {chars} {words} текста без JavaScript.").format(chars=chars, words=plural(chars or 0, 'символ', 'символа', 'символов')))
    lines += idx_lines
    if groups:
        lines += ["", t("<b>Что мешает</b> (номер — кнопка ниже):")]
        for i, (code, sev, msgs) in enumerate(groups[:MAX_ITEMS], 1):
            f = seo_fixes.fix(code)
            lines.append(f"{i}. {level_icon(sev)} <b>{esc(f.title)}</b>")
            msgs = [m for m in msgs if m.casefold() != f.title.casefold()]   # the title said it already
            lines += [f"    {esc(m)}" for m in msgs[:3]]
            if len(msgs) > 3:
                lines.append(t("    … и ещё {n} стр.").format(n=len(msgs) - 3))
        if len(groups) > MAX_ITEMS:
            lines.append(t("… и ещё {n}: покажу после того, как починишь эти.").format(n=len(groups) - MAX_ITEMS))
    # The caption: what was measured and found in order, dated — no icons,
    # no counters of non-problems.
    tail = []
    pages = seo.get("pages")
    if pages:
        tail.append(t("проверил {pages} {words}").format(pages=pages, words=plural(pages, 'страницу', 'страницы', 'страниц')))
    if chars is not None and not (seen & AI_CODES):
        tail.append(t("без JavaScript видно {chars} {words} текста").format(chars=chars, words=plural(chars, 'символ', 'символа', 'символов')))
    if _ago(seo):
        tail.append(_ago(seo))
    caption = " · ".join(tail) if tail else t("ещё не проверял")
    if unseen:
        caption += (t(". ИИ-ассистентов robots.txt пускает, и запрос с их подписью проходит, но настоящих ботов Cloudflare узнаёт по адресу — пускает ли он их, видно только в его панели (кнопка ниже)"))
    if any(sev == "warning" for _, sev, _ in groups):
        caption += t(". Критичное (🔴) присылаю сразу, как замечу; остальное (🟠) не шлю — оно здесь и в «📋 Дела»")
    if not google_on and not yandex_on:   # the button to connect them is right below
        caption += t(". В индексе ли сайт, знают только Google и Яндекс")
    caption += "."
    lines += ["", f"<i>{caption}</i>"]
    return "\n".join(lines)


def seo_keyboard(site_id: int, seo: dict, *, google_on: bool = False, yandex_on: bool = False,
                 hosting: str | None = None) -> InlineKeyboardMarkup:
    groups = grouped(seo.get("problems") or [])
    rows = seo_fix_keyboard(site_id, [g[0] for g in groups[:MAX_ITEMS]], numbered=True).inline_keyboard
    if ai_unseen(seo, {g[0] for g in groups}, hosting):
        rows += seo_fix_keyboard(site_id, ["ai_cloudflare"]).inline_keyboard
    # The owner's choice: offered while the audit finds the site closed,
    # undone while it is set. An open site has nothing to mark.
    if seo.get("closed"):
        rows.append([InlineKeyboardButton(text=t(search_closed.UNMARK), callback_data=f"seo_closed:{site_id}:0")])
    elif any(sev == "critical" and code in search_closed.BLOCKS for code, sev, _ in groups):
        rows.append([closed_on_purpose_button(site_id)])
    if not google_on and not yandex_on:
        rows.append([InlineKeyboardButton(text=t("🔌 Подключить Google или Яндекс"), callback_data="menu_diag")])
    rows.append([InlineKeyboardButton(text=t("🔄 Проверить снова"), callback_data=f"seo_live:{site_id}"),
                 InlineKeyboardButton(text=t("← К сайту"), callback_data=f"check_site:{site_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def fix_text(url: str, code: str, seo: dict, hosting: str | None) -> str:
    f = seo_fixes.fix(code)
    found = [p.get("message", "") for p in (seo.get("problems") or []) if p.get("code") == code]
    lines = [f"{f.icon} <b>{esc(f.title)}</b>", f"<i>{esc(site_label(url))}</i>"]
    if found:
        lines += ["", t("Что я увидел:")] + [f"  • {esc(m)}" for m in found[:4]]
    if f.why:
        lines += ["", t("<b>Чем грозит:</b> {why}").format(why=esc(f.why))]
    steps = seo_fixes.steps(code, hosting, url)
    lines += ["", t("<b>Что делать:</b>")] + [f"{i}. {esc(s)}" for i, s in enumerate(steps, 1)]
    if hosting in f.by_hosting:
        lines += ["", t("<i>Шаги для {v} — я узнал хостинг по ответам сервера.</i>").format(v=esc(hosting_svc.label(hosting) or hosting))]
    return "\n".join(lines)


def fix_keyboard(site_id: int, url: str, code: str, hosting: str | None) -> InlineKeyboardMarkup:
    rows = []
    if claude_fix.offered(code):
        rows.append([InlineKeyboardButton(text=t("🤖 Починить с Claude"), callback_data=f"cfix:{site_id}:{code}")])
    rows += [[InlineKeyboardButton(text=label, url=target)] for label, target in seo_fixes.links(code, hosting, url)]
    rows.append([InlineKeyboardButton(text=t("🔄 Проверить снова"), callback_data=f"seo_live:{site_id}"),
                 InlineKeyboardButton(text=t("← Назад"), callback_data=f"seo_site:{site_id}")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def show_seo(call: CallbackQuery, site: dict):
    snap = await sitestatus.get(site["id"])
    google_on, yandex_on = await index_status.engines()
    await render(call, seo_text(site["url"], snap, google_on=google_on, yandex_on=yandex_on),
                 seo_keyboard(site["id"], snap.get("seo") or {}, google_on=google_on, yandex_on=yandex_on,
                              hosting=snap.get("hosting")))


async def run_live(call: CallbackQuery, site: dict):
    base = (t("Смотрю на {label} глазами Google, Яндекса и ИИ-ассистентов…\n(это занимает около 30 секунд)").format(label=esc(site_label(site['url']))))
    await render(call, f"▰▱▱ {base}")
    done = await with_running_bar(call.message, base, audit_now(site))
    await show_seo(call, site)
    if not done:
        await call.message.answer(t("⚠️ Проверка не удалась — на экране прошлые данные. Попробуй ещё раз позже."))


async def audit_now(site: dict) -> bool:
    """A live audit for a screen; False when the audit itself did not run
    (an error inside the check — the snapshot shows the previous data).
    Read-only, with one exception: a clean audit closes an open search
    finding — the screen says «помех нет», the list must not disagree. A
    new finding still waits for the daily audit to become an incident. A
    site closed from search on purpose that this audit found open is said
    here once (tell_search_reopened), not left for the morning."""
    results = await check_all_seo([site["url"]], manage=False)
    if results and results[0].status == "ok":
        await resolve_incident(site["id"], "seo")
    if results and results[0].reopened:
        await tell_search_reopened(site["id"], site["url"])
    await index_status.refresh(site["id"], site["url"])
    return bool(results)


async def _auditable(call: CallbackQuery, site: dict | None) -> bool:
    """Search and AI visibility is a question about web pages only — an old
    button on a monitor that became an API check answers so instead."""
    if not site:
        await ack(call, t("Сайт не найден"), show_alert=True)
        return False
    if not is_web_page(site["url"], site.get("http_method")):
        await ack(call, t("Это API-проверка или порт: поиск и ИИ к ним не относятся"), show_alert=True)
        return False
    return True


@router.callback_query(F.data.startswith("seo_site:"))
async def cb_seo(call: CallbackQuery):
    """Instant when the daily audit is fresh, live otherwise."""
    site = await site_by_cb(call.data.split(":", 1)[1])
    if not await _auditable(call, site):
        return
    await ack(call)
    seo = (await sitestatus.get(site["id"])).get("seo") or {}
    age = sitestatus.age_minutes(seo)
    if "problems" in seo and age is not None and age < FRESH_MINUTES:
        await show_seo(call, site)
    else:
        await run_live(call, site)


@router.callback_query(F.data.startswith("seo_live:"))
async def cb_seo_live(call: CallbackQuery):
    site = await site_by_cb(call.data.split(":", 1)[1])
    if not await _auditable(call, site):
        return
    await ack(call, t("Проверяю…"))
    await run_live(call, site)


@router.callback_query(F.data.startswith("seo_fix:"))
async def cb_seo_fix(call: CallbackQuery):
    """seo_fix:<site>:<code>[:a] — «:a» when the button sits on an alert."""
    parts = call.data.split(":")
    args = parts[1:3] if len(parts) in (3, 4) else None
    on_alert = len(parts) == 4 and parts[3] == "a"
    site = await site_by_cb(args[0]) if args else None   # an active site, like every other button
    if not site:
        await ack(call, t("Сайт не найден"), show_alert=True)
        return
    await ack(call)
    snap = await sitestatus.get(site["id"])
    code = args[1]
    if code == "ai_cloudflare":
        await set_state(CF_SEEN.format(site["id"]), "1")
    text = fix_text(site["url"], code, snap.get("seo") or {}, snap.get("hosting"))
    kb = fix_keyboard(site["id"], site["url"], code, snap.get("hosting"))
    if on_alert and call.message is not None:
        await call.message.answer(clip(text), reply_markup=kb)   # the 🔴 alert stays as it was
    else:
        await render(call, text, kb)


@router.callback_query(F.data.startswith("cfix:"))
async def cb_claude_fix(call: CallbackQuery):
    """cfix:<site>:<code> — Claude fixes the finding in the site's repository
    (services.claude_fix); the answer goes below the fix screen, the PR comes later."""
    parts = call.data.split(":")
    site = await site_by_cb(parts[1]) if len(parts) == 3 else None
    if not site:
        await ack(call, t("Сайт не найден"), show_alert=True)
        return
    await ack(call, t("Запускаю…"))
    snap = await sitestatus.get(site["id"])
    code = parts[2]
    # Only the finding in the bot's own words leaves for the workflow (`own`,
    # monitors.base.SeoProblem): `message` may quote the page — a canonical, a
    # host of the sitemap — and a program would read that as part of its task.
    # A finding stored before `own` existed sends nothing until the next audit.
    found = [p["own"] for p in ((snap.get("seo") or {}).get("problems") or [])
             if p.get("code") == code and isinstance(p.get("own"), str) and p["own"]]
    answer = await claude_fix.start(site["id"], site["url"], code, found, snap.get("hosting"))
    if call.message is not None:
        await call.message.answer(answer)


def _marks_after(seo: dict, found: list[dict], kept: list[dict], on_purpose: bool) -> list[str]:
    """What an incomplete audit could not read again is not in its problems: it stays."""
    listed = {p.get("code") for p in found} | (search_closed.SEARCH_ONLY if on_purpose else set())
    return sorted({*findings.seo_marks(kept), *(m for m in seo.get("marks") or [] if m.rstrip("!") not in listed)})


async def apply_choice(site_id: int, on_purpose: bool) -> None:
    """«🙈 Закрыт от поиска нарочно» / «↩︎ Сайт должен быть в поиске»,
    applied at once to what the last audit saw — no new audit, so the
    screen, the card, the main screen and the morning report agree right
    away. Marking closes the open search finding when nothing is left on
    it (quietly: nothing was fixed, the question stopped applying) or
    lowers it to what is left, and drops a 🔴 alert a «🔧 Я чиню» pause
    still holds. Unmarking only puts the hidden findings back on the
    screen: the 🔴 becomes an incident at the next daily audit, like any
    finding of a live audit (audit_now)."""
    if on_purpose:
        await search_closed.mark(site_id)
    else:
        await search_closed.unmark(site_id)
    seo = (await sitestatus.get(site_id)).get("seo") or {}
    if "problems" not in seo:
        return                      # no audit yet: the first one reads the choice
    found = sorted([*seo["problems"], *(seo.get("hidden") or [])], key=lambda p: p.get("severity") != "critical")
    kept, hidden = search_closed.split(found) if on_purpose else (found, [])
    critical = sum(p.get("severity") == "critical" for p in kept)
    fields = {"problems": kept, "marks": _marks_after(seo, found, kept, on_purpose), "hidden": hidden, "closed": await search_closed.since(site_id),
              "critical": critical, "improve": len(kept) - critical}
    if seo.get("status") != "error" or seo.get("incomplete"):     # «the site did not open» stays as it was
        fields["status"] = ("critical" if critical else "warning" if kept
                            else "error" if seo.get("incomplete") else "ok")
    await sitestatus.patch(site_id, "seo", **fields)
    inc = await get_open_incident(site_id, "seo") if on_purpose else None
    if not inc:
        return
    await set_state(f"{notifier.HELD}{inc['id']}", None)
    if not kept:
        await resolve_incident(site_id, "seo")
    else:
        problems = [SeoProblem(p.get("code") or "?", p.get("severity") or "warning", p.get("message") or "",
                               p.get("own")) for p in kept]
        await save_incident(site_id, "seo", incident_message(problems),
                            severity="critical" if critical else "warning")


@router.callback_query(F.data.startswith("seo_closed:"))
async def cb_seo_closed(call: CallbackQuery):
    """seo_closed:<site>:<1|0>[:a] — the site is closed from search on
    purpose (1) or must be in search (0). «:a» — the button sits on the 🔴
    alert: the answer goes below it, the alert stays as it was."""
    parts = (call.data or "").split(":")
    on_alert = parts[3:] == ["a"]
    if len(parts) not in (3, 4) or parts[2] not in ("0", "1") or (len(parts) == 4 and not on_alert):
        await ack(call, t("Кнопка устарела — открой «🔎 Поиск и ИИ» заново"), show_alert=True)
        return
    site = await site_by_cb(parts[1])
    if not await _auditable(call, site):
        return
    on_purpose = parts[2] == "1"
    seo = (await sitestatus.get(site["id"])).get("seo") or {}
    if on_purpose and not seo.get("closed") and not search_closed.is_blocked(seo.get("problems") or []):
        # An old alert. The last audit saw the site open: the next one would
        # only take the choice back. Or it did not reach the site (down, no
        # audit yet): then the ban counts while its 🔴 finding is still
        # open — without one nothing says the site is closed, and the next
        # full audit would answer «снова открыт» about a choice that never
        # applied (3.14.2).
        seen_open = seo.get("status") in ("ok", "warning") and not seo.get("incomplete")
        inc = None if seen_open else await get_open_incident(site["id"], "seo")
        if seen_open:
            await ack(call, t("Последняя проверка видит сайт открытым для поиска — запрета нет."), show_alert=True)
            return
        if not inc or inc.get("severity") != "critical":
            await ack(call, t("Последняя проверка не дошла до сайта, запрета я не видел. Открой «🔎 Поиск и ИИ» и "
                              "нажми «🔄 Проверить снова»."), show_alert=True)
            return
    if not await ack(call, t("Понял: закрыт нарочно") if on_purpose else t("Снова слежу, чтобы сайт был в поиске")):
        await call.message.answer(t(STALE_TAP))
        return
    await apply_choice(site["id"], on_purpose)
    if on_alert and call.message is not None:
        await call.message.answer(
            t("🙈 Понял: {label} закрыт от поиска нарочно. Больше не напоминаю — ни тревогой, ни в утренней сводке; "
              "если запрет снимут, скажу один раз. Передумаешь — «🔎 Поиск и ИИ» → «{undo}».").format(
                label=esc(site_label(site["url"])), undo=t(search_closed.UNMARK)),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text=t("🔎 Поиск и ИИ"), callback_data=f"seo_site:{site['id']}")]]))
    else:
        await show_seo(call, site)
