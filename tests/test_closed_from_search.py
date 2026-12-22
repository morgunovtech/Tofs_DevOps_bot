"""A site closed from search on purpose (services.search_closed): the owner
says so once — under the 🔴 alert or on «🔎 Поиск и ИИ» — and the ban stops
being a problem: no alert, no line in the morning report, a plain note on
the card. Found open again, the choice ends and is said once."""

from aiohttp import web
from aiohttp.test_utils import TestServer
from conftest import FakeCall, buttons

from db.database import get_active_incidents
from handlers import overview, sites
from handlers import seo as seo_screen
from monitors import seo_checker
from monitors.base import SeoProblem, SeoResult
from reports import scheduler
from services import integrations, search_closed, seo_fixes, sitestatus

PAGE = ("<html lang='ru'><head><title>Магазин кофе в Ташкенте</title>{head}"
        "<meta name='description' content='Свежая обжарка каждый день, доставка по городу за час.'>"
        "<meta property='og:title' content='Кофе'><meta property='og:image' content='https://example.com/p.jpg'>"
        "</head><body><h1>Кофе</h1>" + "<p>текст страницы</p>" * 60 + "</body></html>")
NOINDEX = PAGE.format(head="<meta name='robots' content='noindex'>")
OPEN = PAGE.format(head="")


async def _no(*args):
    return False


def _server(state: dict) -> TestServer:
    """A site with no robots.txt and no sitemap: its homepage is whatever state["home"] holds."""
    async def home(_request):
        return web.Response(text=state["home"], content_type="text/html")

    app = web.Application()
    app.router.add_get("/", home)
    return TestServer(app)


async def _seo_incidents() -> list[str]:
    return [i["severity"] for i in await get_active_incidents() if i["check_type"] == "seo"]


async def _age(db, sid: int):
    """Not a site added today: the daily audit treats it as an old one."""
    conn = await db.get_db()
    await conn.execute("UPDATE sites SET added_at = datetime('now', '-3 days') WHERE id = ?", (sid,))
    await conn.commit()


def test_what_the_choice_hides_and_what_it_keeps():
    assert search_closed.BLOCKS <= search_closed.SEARCH_ONLY <= set(seo_fixes.FIXES)
    # Still the owner's on a closed site: the closed site leaking through its
    # technical address, http without https, previews, AI blocks of their own.
    for code in ("pages_twin", "https_redirect", "og_title", "og_image", "no_lang", "ai_blocked",
                 "ai_cf_blocked", "no_js", "robots_http_error", "verify_placeholder", "verify_conflict"):
        assert code not in search_closed.SEARCH_ONLY, code
    found = [SeoProblem("noindex_meta", "critical", "главная: noindex"), SeoProblem("og_image", "warning", "нет og:image"),
             SeoProblem("sitemap_missing", "warning", "нет карты сайта")]
    kept, hidden = search_closed.split(found)
    assert [p.code for p in kept] == ["og_image"] and [p.code for p in hidden] == ["noindex_meta", "sitemap_missing"]
    assert search_closed.is_blocked(found) and search_closed.is_blocked([p.as_dict() for p in found])
    # noindex on an inner page is 🟠 and does not close the site.
    assert not search_closed.is_blocked([SeoProblem("noindex_meta", "warning", "/privacy: noindex")])
    assert search_closed.day("2026-12-01") == "1 дек" and search_closed.day("x") == ""


async def test_closed_from_the_alert_then_quiet_then_open_again(bot, db, cfg, monkeypatch):
    cfg(seo_pages_sample=1)
    monkeypatch.setattr(seo_checker, "plain_http_opens", _no)
    state = {"home": NOINDEX}
    async with _server(state) as server:
        url = str(server.make_url("")).rstrip("/")
        sid = await db.activate_or_create_site(url)
        await _age(db, sid)

        # The daily audit: 🔴, rings, and the alert carries the way out.
        await scheduler.run_seo_checks()
        assert await _seo_incidents() == ["critical"]
        assert len(bot.sent) == 1 and "исчезает из поиска" in bot.sent[0]["text"] and not bot.sent[0]["silent"]
        alert_kb = bot.sent[0]["reply_markup"]
        assert "🙈 Закрыт от поиска нарочно" in buttons(alert_kb)
        assert f"seo_closed:{sid}:1:a" in [b.callback_data for row in alert_kb.inline_keyboard for b in row]

        # The owner taps it: the finding closes quietly, everything agrees at once.
        call = FakeCall(f"seo_closed:{sid}:1:a")
        await seo_screen.cb_seo_closed(call)
        assert call.answers == ["Понял: закрыт нарочно"]
        assert call.message.texts[-1].startswith("🙈 Понял:") and "↩︎ Сайт должен быть в поиске" in call.message.texts[-1]
        assert await _seo_incidents() == [] and len(bot.sent) == 1          # no «✅ поисковикам ничего не мешает»
        snap = await sitestatus.get(sid)
        seo = snap["seo"]
        assert seo["status"] == "ok" and seo["closed"] == await search_closed.since(sid)
        assert {p["code"] for p in seo["hidden"]} == {"noindex_meta", "sitemap_missing"}
        assert sites._seo_lines(snap)[0] == "ℹ️ Поиск и ИИ: закрыт от поисковиков нарочно"
        icon, words, _ = await overview.site_state(await db.get_site(sid))
        assert "закрыт от поиска" not in words
        text = seo_screen.seo_text(url, snap)
        assert "ℹ️ <b>Сайт закрыт от поисковиков нарочно</b>" in text and "🔴" not in text
        assert "🙈 Что закрывает: главная: в коде стоит meta robots noindex" in text
        kb = buttons(seo_screen.seo_keyboard(sid, seo))
        assert "↩︎ Сайт должен быть в поиске" in kb and "🙈 Закрыт от поиска нарочно" not in kb

        # The next mornings: the ban is still there, and nothing is said.
        await scheduler.run_seo_checks()
        assert await _seo_incidents() == [] and len(bot.sent) == 1
        assert (await db.get_last_check(sid, "seo"))["status"] == "ok"
        extras = await scheduler._morning_extras([], [])
        assert not any("Поиск и ИИ" in line for line in extras)      # calm: nothing to say

        # The ban is gone: the choice ends, said once and quietly; the 🟠
        # it was hiding (no sitemap) is a finding again, silent as ever.
        state["home"] = OPEN
        await scheduler.run_seo_checks()
        assert await search_closed.since(sid) is None
        assert len(bot.sent) == 2 and bot.sent[1]["silent"]
        assert bot.sent[1]["text"].startswith(f"ℹ️ {server.host}") and "снова открыт для поисковиков" in bot.sent[1]["text"]
        assert await _seo_incidents() == ["warning"]
        await scheduler.run_seo_checks()
        assert len(bot.sent) == 2                                           # said once


async def test_undo_puts_the_ban_back_and_the_daily_audit_rings_again(bot, db, cfg, monkeypatch):
    cfg(seo_pages_sample=1)
    monkeypatch.setattr(seo_checker, "plain_http_opens", _no)
    async with _server({"home": NOINDEX}) as server:
        url = str(server.make_url("")).rstrip("/")
        sid = await db.activate_or_create_site(url)
        await _age(db, sid)
        await seo_checker.check_seo(url)                                    # 🔴 incident, as at 07:30
        call = FakeCall(f"seo_site:{sid}")
        await seo_screen.cb_seo(call)
        assert "🙈 Закрыт от поиска нарочно" in buttons(call.message.markups[-1])

        call = FakeCall(f"seo_closed:{sid}:1")                              # from the screen: the screen again
        await seo_screen.cb_seo_closed(call)
        assert "нарочно</b>" in call.message.texts[-1] and await _seo_incidents() == []

        call = FakeCall(f"seo_closed:{sid}:0")
        await seo_screen.cb_seo_closed(call)
        assert call.answers == ["Снова слежу, чтобы сайт был в поиске"]
        assert await search_closed.since(sid) is None
        assert "🔴 <b>Сайт закрыт от поиска</b>" in call.message.texts[-1]
        assert "🙈 Закрыт от поиска нарочно" in buttons(call.message.markups[-1])
        assert (await sitestatus.get(sid))["seo"]["status"] == "critical"
        assert await _seo_incidents() == []                                 # like any live finding: the audit opens it

        await scheduler.run_seo_checks()
        assert await _seo_incidents() == ["critical"] and "исчезает из поиска" in bot.sent[-1]["text"]


async def test_marking_lowers_a_finding_that_has_more_than_the_ban(bot, db):
    """A closed site with an open technical twin: the 🔴 becomes the 🟠 that
    still matters — not closed, not «запрет снят»."""
    sid = await db.activate_or_create_site("https://ex.test")
    problems = [SeoProblem("noindex_header", "critical", "главная: сервер отдаёт X-Robots-Tag: noindex"),
                SeoProblem("pages_twin", "warning", "технический адрес ex.pages.dev открыт поисковикам")]
    await db.save_incident(sid, "seo", seo_checker.incident_message(problems), severity="critical")
    await sitestatus.update(sid, "seo", status="critical", critical=1, improve=1, pages=1,
                            problems=[p.as_dict() for p in problems])
    await db.set_state(f"held:{(await get_active_incidents())[0]['id']}", '{"site_id": 1}')
    await seo_screen.cb_seo_closed(FakeCall(f"seo_closed:{sid}:1:a"))
    assert await _seo_incidents() == ["warning"]
    assert await db.get_states_like("held:") == {}                          # the held 🔴 is not said after the pause
    seo = (await sitestatus.get(sid))["seo"]
    assert seo["status"] == "warning" and [p["code"] for p in seo["problems"]] == ["pages_twin"]
    lines = sites._seo_lines({"seo": seo})
    assert lines[0].startswith("🟠") and lines[1] == "    От поисковиков закрыт нарочно — ты так решил"


async def test_an_old_alert_cannot_mark_an_open_site(bot, db):
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "seo", status="ok", critical=0, improve=0, pages=3, problems=[])
    call = FakeCall(f"seo_closed:{sid}:1:a")
    await seo_screen.cb_seo_closed(call)
    assert call.answers == ["Последняя проверка видит сайт открытым для поиска — запрета нет."]
    assert await search_closed.since(sid) is None and call.message.texts == []
    for data in (f"seo_closed:{sid}:2", f"seo_closed:{sid}:1:x", f"seo_closed:{sid}"):
        call = FakeCall(data)
        await seo_screen.cb_seo_closed(call)
        assert call.answers == ["Кнопка устарела — открой «🔎 Поиск и ИИ» заново"]


async def test_a_live_check_that_finds_it_open_says_so_once(bot, db, monkeypatch):
    sid = await db.activate_or_create_site("https://ex.test")
    await search_closed.mark(sid)

    async def open_now(urls, manage=True):
        await search_closed.unmark(sid)
        return [SeoResult(url="https://ex.test", site_id=sid, reopened=True)]

    async def no_index(*args):
        return None, None
    monkeypatch.setattr(seo_screen, "check_all_seo", open_now)
    monkeypatch.setattr(seo_screen.index_status, "refresh", no_index)
    assert await seo_screen.audit_now(await db.get_site(sid))
    assert [m["text"].split(" ", 2)[:2] for m in bot.sent] == [["ℹ️", "ex.test"]]


async def test_the_index_is_not_a_problem_for_a_closed_site(bot, db):
    sid = await db.activate_or_create_site("https://ex.test")
    site = await db.get_site(sid)
    await search_closed.mark(sid)
    google = {"verdict": "FAIL", "coverage": "Excluded by ‘noindex’ tag"}
    await scheduler._google_change(site, google)
    await scheduler._bing_change(site, {"in_index": 40})
    await scheduler._bing_change(site, {"in_index": 0})
    assert bot.sent == []
    snap = {"google": {**google, "at": sitestatus.now_iso()}, "yandex": {"searchable_pages": 0, "at": sitestatus.now_iso()},
            "seo": {"status": "ok", "problems": [], "closed": "2026-12-01"}}
    lines, absent = seo_screen.index_lines(snap, True, True, closed=True)
    assert absent == [] and not any("🔴" in line for line in lines)
    assert "🔴" not in seo_screen.seo_text("https://ex.test", snap, google_on=True, yandex_on=True)

    await search_closed.unmark(sid)                                         # the same answer about an open site rings
    other = await db.get_site(await db.activate_or_create_site("https://b.test"))
    await scheduler._google_change(other, google)
    assert bot.sent and bot.sent[0]["text"].startswith("🔴 Google не показывает")


async def test_yandex_does_not_ring_about_a_closed_site(bot, db):
    """Webmaster counts «closed to the robot» as a fatal problem: its 🔴 rang
    about a site closed on purpose (until 3.14.2). Still there when the
    choice ends — said then."""
    sid = await db.activate_or_create_site("https://ex.test")
    site = await db.get_site(sid)
    await search_closed.mark(sid)
    fatal = {"alert_problems": {"FATAL": 1}}
    await scheduler._yandex_change(site, fatal)
    assert bot.sent == []
    snap = {"yandex": {"searchable_pages": 0, "alert_problems": {"FATAL": 1}, "at": sitestatus.now_iso()}}
    assert seo_screen.index_lines(snap, False, True, closed=True)[0] == ["📇 Яндекс: в поиске 0 страниц, 1 проблема в Вебмастере"]
    await integrations.set_value("yandex_token", "y" * 40)      # a token Webmaster refuses: what a screen is told
    await integrations.record_result("yandex", False, "токен не принят (HTTP 403)", refused=True)
    assert await seo_screen.index_status.engines() == [False, "токен не принят (HTTP 403)"]
    await search_closed.unmark(sid)
    await scheduler._yandex_change(site, fatal)
    assert [m["text"].split(":")[0] for m in bot.sent] == ["🔴 Яндекс.Вебмастер"]
    await scheduler._yandex_change(site, fatal)                      # once
    assert len(bot.sent) == 1


async def test_an_index_lost_while_closed_is_said_when_the_choice_ends(bot, db):
    """Google's FAIL and Bing's empty index were stored quietly, so after
    «↩︎ Сайт должен быть в поиске» nothing ever said the site is still out
    (until 3.14.2)."""
    sid = await db.activate_or_create_site("https://ex.test")
    site = await db.get_site(sid)
    await scheduler._google_change(site, {"verdict": "PASS", "coverage": "Submitted and indexed"})
    await scheduler._bing_change(site, {"in_index": 40})
    await search_closed.mark(sid)
    gone = {"verdict": "FAIL", "coverage": "Excluded by ‘noindex’ tag"}
    await scheduler._google_change(site, gone)
    await scheduler._bing_change(site, {"in_index": 0})
    assert bot.sent == []
    await search_closed.unmark(sid)
    await scheduler._google_change(site, gone)
    await scheduler._bing_change(site, {"in_index": 0})
    assert [m["text"][:22] for m in bot.sent] == ["🔴 Google убрал ex.test", "🟠 Bing больше не держи"]
    await scheduler._google_change(site, gone)
    await scheduler._bing_change(site, {"in_index": 0})
    assert len(bot.sent) == 2


async def test_an_old_alert_cannot_mark_a_site_no_audit_saw_closed(bot, db):
    """The last audit did not reach the site and no 🔴 finding is open: the
    mark would only be taken back with «снова открыт» (until 3.14.2). With
    the 🔴 finding still open the ban is what the bot last saw."""
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "seo", status="error", critical=0, improve=0, pages=0, problems=[])
    call = FakeCall(f"seo_closed:{sid}:1:a")
    await seo_screen.cb_seo_closed(call)
    assert call.answers == ["Последняя проверка не дошла до сайта, запрета я не видел. Открой «🔎 Поиск и ИИ» и "
                            "нажми «🔄 Проверить снова»."]
    assert await search_closed.since(sid) is None
    await db.save_incident(sid, "seo", "noindex", severity="critical")
    await seo_screen.cb_seo_closed(FakeCall(f"seo_closed:{sid}:1:a"))
    assert await search_closed.since(sid)


async def test_removing_the_site_forgets_the_choice(db):
    sid = await db.activate_or_create_site("https://ex.test")
    await search_closed.mark(sid)
    await db.deactivate_site(sid)
    assert await search_closed.since(sid) is None
