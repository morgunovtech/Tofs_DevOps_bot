"""Bot screens rendered against the test DB with fake Telegram objects —
catches attribute errors in handlers without a Telegram connection."""

import json
from datetime import UTC, datetime, timedelta

from aiohttp import web
from aiohttp.test_utils import TestServer
from conftest import FakeCall, FakeMessage, FakeState, buttons

from db.database import get_active_incidents, save_incident, set_state
from handlers import (
    blocks,
    heartbeats,
    incidents,
    links,
    maintenance,
    menu,
    overview,
    seo,
    settings,
    site_settings,
    sites,
)
from monitors import links_checker
from monitors.base import LinkCheck, SeoResult
from reports import scheduler
from services import heartbeats as heartbeats_service
from services import integrations, notifier, screenshots, search_closed, secrets, sitestatus
from services import maintenance as maint_service
from services import settings as settings_service
from services.actions import heartbeat_keyboard
from utils.clock import to_local

NOW = datetime.now(UTC).isoformat(timespec="seconds")


async def test_main_menu_header_states(bot, db):
    header, kb = await menu.build_main_menu()
    assert "Пока ни за чем не слежу" in header
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "avail", status="ok", ms=90, error=None)
    await save_incident(sid, "ssl", "expiring", "warning")
    await maint_service.pause_site(sid, 30)
    header, kb = await menu.build_main_menu()
    first = header.split("\n")[0]
    # The worst level first, the problems counted as the screen shows them, one time for all.
    assert first.startswith("🟠 Нужно от тебя: 1 · проверено в ")
    assert "\n1. 🟠 ex.test — чинится, expiring\n" in header and "\n🟠 Сайты · требует внимания: 1\n" in header
    labels = [b.text for row in kb.inline_keyboard for b in row]
    # What waits for the owner first, then a button per section — not one per site.
    assert labels == ["🟠 Разобрать дела (1)", "🌐 Сайты", "🤖 Боты", "💾 Копии", "📅 Сроки", "🔕 Помолчать", "⚙️ Настройки"]
    assert kb.inline_keyboard[1][0].callback_data == "blk:sites"
    await maint_service.pause_site(sid, None)
    await save_incident(sid, "availability", "Site down: HTTP 502", "critical")
    await sitestatus.update(sid, "avail", status="error", ms=None, error="HTTP 502")
    header, kb = await menu.build_main_menu()
    assert header.startswith("🔴 Нужно от тебя: 1") and "🔴 ex.test — хостинг отвечает ошибкой 502" in header
    assert "🔴 Разобрать дела (1)" in [b.text for row in kb.inline_keyboard for b in row]


async def test_main_menu_site_line_takes_the_worst_level(bot, db):
    """A site that opens but has notes: 🟠 for «act, not today», 🔴 when one
    of the notes is critical — and it still counts as opening."""
    sid = await db.activate_or_create_site("https://notes.test")
    await sitestatus.update(sid, "avail", status="ok", ms=90, error=None)
    await sitestatus.update(sid, "ssl", days_left=10, issuer="LE", not_after=None, error=None)
    await sitestatus.update(sid, "seo", status="warning", critical=0, improve=3, problems=[])
    icon, state, _ = await overview.site_state(await db.get_site(sid))
    assert icon == "🟠" and state == "сертификат через 10 дн., 3 помехи в поиске"
    header, _ = await menu.build_main_menu()
    assert header.startswith("🟠 Нужно от тебя: 1")
    await sitestatus.update(sid, "seo", status="critical", critical=1, improve=0, problems=[])
    icon, state, _ = await overview.site_state(await db.get_site(sid))
    assert icon == "🔴" and state.endswith("закрыт от поиска")


async def test_site_add_flow_and_detail_screen(bot, db):
    async def h(_):
        return web.Response(text="<html>ok</html>", content_type="text/html")
    app = web.Application()
    app.router.add_get("/", h)
    async with TestServer(app) as server:
        url = str(server.make_url("")).rstrip("/")
        msg = FakeMessage(f"http://127.0.0.1:{server.port}")
        state = FakeState()
        await sites.msg_site_add(msg, state)
        assert any("под присмотром" in t for t in msg.texts) and state.state is None
        assert any("Как я работаю" in t for t in msg.texts)   # first site → rules of the game
        assert url in await db.get_active_site_urls()

        sid = (await db.get_site_by_url(url))["id"]
        call = FakeCall(f"check_site:{sid}")
        await sites.cb_check_single_site(call)            # instant: from the snapshot the add flow wrote
        assert call.message.texts[-1].startswith("<b>127.0.0.1</b>") and "✅ Открывается за " in call.message.texts[-1]
        assert "Домен: ещё не проверял" in call.message.texts[-1]
        call = FakeCall(f"check_site_live:{sid}")
        await sites.cb_check_site_live(call)              # live: domain gets checked
        assert "Домен: это IP-адрес" in call.message.texts[-1]          # one screen, no pointer elsewhere
        await sitestatus.update(sid, "links", status="ok", broken=0, pending=0)
        await sitestatus.update(sid, "seo", status="warning", critical=0, improve=2)
        call = FakeCall(f"check_site:{sid}")
        await sites.cb_check_single_site(call)
        assert "Ссылки: все открываются" in call.message.texts[-1]
        assert "🟠 Поиск и ИИ: 2 помехи" in call.message.texts[-1] and "✅ Без сбоев ни за неделю, ни за месяц" in call.message.texts[-1]
        assert "В поиске" not in call.message.texts[-1]          # the card never claims index status

        text, kb = await site_settings.sset_screen(await db.get_site(sid))
        assert "Проверяю обычно" in text and any("Для продвинутых" in b.text for r in kb.inline_keyboard for b in r)
        text, kb = await site_settings.advanced_screen(await db.get_site(sid))
        assert "по умолчанию" in text and any("Метод" in b.text for r in kb.inline_keyboard for b in r)
        call = FakeCall(f"ssv:s:{sid}:5000")
        await site_settings.cb_site_setting_value(call)
        assert "5000 мс" in call.message.texts[-1]
        call = FakeCall(f"ssm:{sid}:HEAD")
        await site_settings.cb_site_method(call)
        assert "Запрос: HEAD" in call.message.texts[-1]

        headers_msg = FakeMessage("Authorization: Bearer x")
        state = FakeState(sset_site_id=sid)
        await site_settings.msg_site_headers(headers_msg, state)
        assert "заголовков: 1" in headers_msg.texts[-1]

        call = FakeCall(f"pause:{sid}:120")
        await sites.cb_pause(call)
        assert "🔧 Режим «я чиню»" in call.message.texts[-1]
        assert await maint_service.is_paused(sid)

        # An export from an older version, sent to the chat, still restores.
        text = await sites._restore_bytes(
            b'{"sites": [{"url": "https://imported.test", "slow_ms": 1234}, {"url": "bad host!"}]}')
        assert "добавлено 1" in text and "Пропущено" in text
        assert (await db.get_site_by_url("https://imported.test"))["slow_ms"] == 1234


async def test_incidents_settings_maintenance_heartbeats_screens(bot, db):
    sid = await db.get_or_create_site("https://ex.test")
    inc_id, _ = await save_incident(sid, "availability", "Site down: <b>", "critical")
    call = FakeCall("menu_incidents")
    await incidents.cb_incidents(call)
    assert "&lt;b&gt;" in call.message.texts[-1] and "не открывается" in call.message.texts[-1]
    assert call.message.texts[-1].startswith("🔴 Что сейчас не так (1)")
    assert buttons(call.message.reply_markup)[0] == "ℹ️ 1"      # «🔧 Я чиню» and «✓ Закрыть» are on its «ℹ️» screen
    call = FakeCall(f"inc_explain:{inc_id}")                       # the button used to have no handler at all
    await incidents.cb_incident_explain(call)
    text = call.message.texts[-1]
    assert text.startswith("🔴 ex.test не открывается") and "Что делать:" in text and "&lt;b&gt;" in text
    assert "🔧 Я чиню, час тишины" in buttons(call.message.reply_markup)

    call = FakeCall("menu_settings")
    await settings.cb_settings(call)
    text = call.message.texts[-1]
    # Five questions, a line each; no export/import, no separate diagnostics.
    assert text.startswith("⚙️ Настройки\n\n🔔 Когда писать — сводка 9:00")
    assert "👥 Помощники — нет" in text and "🔌 Подключения — " in text and "🌍 Для посетителей — " in text
    labels = [b.text for row in call.message.reply_markup.inline_keyboard for b in row]
    assert labels == ["🔔 Когда писать", "🔕 Тишина", "👥 Помощники", "🔌 Подключения", "🌍 Для посетителей",
                      "💾 Копия базы", "🕐 Часовой пояс", "🛠 Тонкие настройки", "💳 Оплаты", "📖 Как я работаю", "🏠 Главная"]
    assert "🛠 Тонкие настройки — проверка раз в 5 мин · «медленно» от 3 с · напоминание через 30 мин" in text and ".env" not in text
    assert "🔕 Тишина — тихих часов нет" in text and "💾 Копия базы — " in text
    call = FakeCall("menu_reports")                                   # the digests, the ring and the test alert
    await settings.cb_reports(call)
    assert "🔔 Пробная тревога" in buttons(call.message.reply_markup)
    assert not {"🔕 Помолчать…", "🗓 Плановые работы"} & set(buttons(call.message.reply_markup))
    call = FakeCall("menu_quiet")                                     # the five silences live here
    await settings.cb_quiet(call)
    assert call.message.texts[-1].startswith("🔕 Тишина\n\n🔕 Помолчать: не молчу, кнопка — на 🏠 Главной")
    # «🔕 Помолчать…» is on the home screen only; here — the other silences.
    assert buttons(call.message.reply_markup)[:4] == ["🌙 23–8", "🌙 0–7", "✅ 🌙 выкл", "🗓 Плановые работы"]
    call = FakeCall("menu_backup")
    await settings.cb_backup(call)
    assert call.message.texts[-1].startswith("💾 Копия базы\n\n⏳ Резервная копия базы")
    assert buttons(call.message.reply_markup)[0] == "💾 Скачать копию базы"
    call = FakeCall("menu_visitors")
    await settings.cb_visitors(call)
    assert buttons(call.message.reply_markup) == ["🌐 Статус-страница", "← Настройки"]
    call = FakeCall("set_w:18")
    await settings.cb_settings_pick(call)
    assert settings_service.weekly_hour() == 18

    call = FakeCall("mw_time:0:w:120-240")
    await maintenance.cb_mw_time(call)
    assert "Окно добавлено" in call.message.texts[-1] and "будни" in call.message.texts[-1]

    await settings_service.add_heartbeat_job("backup", 1440)
    call = FakeCall("hb_show:backup")
    await heartbeats.cb_hb_show(call)
    text = call.message.texts[-1]
    # One question first; no curl line and no secret until the answer.
    assert text.startswith("🤖 backup\n⏳ Пока не выходит на связь · жду раз в сутки")
    assert text.endswith("Что такое «backup» у тебя?") and "curl" not in text and "secret" not in text
    assert [b.callback_data for row in call.message.reply_markup.inline_keyboard for b in row] == [
        "hb_bot:backup", "hb_cron:backup", "hb_del:backup", "hs::backup", "blk:bots"]
    call = FakeCall("hb_bot:backup")
    await heartbeats.cb_hb_bot(call)
    assert f"{secrets.heartbeat_token('backup')}/backup</code>" in call.message.texts[-1]
    assert "unit-test-heartbeat-secret" not in call.message.texts[-1] and "HEALTHCHECK_URL" in call.message.texts[-1]
    call = FakeCall("hb_cron:backup")
    await heartbeats.cb_hb_cron(call)
    text = call.message.texts[-1]
    assert "GitHub Actions" in text and "- run: curl -fsS" in text and "&& curl -fsS" in text
    assert "secrets.HEARTBEAT_URL" in text and "- run: curl -fsS http" not in text
    assert buttons(call.message.reply_markup) == ["🔑 Адрес мог утечь — сменить", "← Назад"]
    # From the morning digest: the answer goes below, the digest stays as it was.
    call = FakeCall("hb_how:backup")

    async def no_edit(*a, **kw):
        raise AssertionError("the digest must not be overwritten")

    call.message.edit_text = no_edit
    await heartbeats.cb_hb_show(call)
    assert "Что такое «backup» у тебя?" in call.message.texts[-1]
    # «🗑 Удалить» under the alert: the task goes, its buttons go, the text stays.
    call = FakeCall("hb_rm:backup")
    call.message.text = "⚠️ «backup» так и не выходит на связь"
    call.message.reply_markup = heartbeat_keyboard(["backup"])
    call.message.edit_text = no_edit
    await heartbeats.cb_hb_remove_here(call)
    assert "backup" not in settings_service.heartbeat_jobs() and call.message.reply_markup is None
    assert any(a and a.startswith("Удалил «backup»") for a in call.answers)


async def test_main_menu_header_is_short_when_all_is_well(bot, db):
    for i in range(3):
        sid = await db.activate_or_create_site(f"https://ok{i}.test")
        await sitestatus.update(sid, "avail", status="ok", ms=90, error=None)
    header, kb = await menu.build_main_menu()
    lines = header.split("\n")
    # One time for the whole screen: «проверено в», not «2 мин назад» that goes stale in the chat.
    assert lines[0].startswith("✅ Всё в порядке · проверено в ")
    # A line per section, the same five every day; no names of what is fine.
    assert lines[1:] == ["", "✅ Сайты · 3 открываются", "✅ Боты · пока нет", "⏳ Копии · жду первой проверки",
                         "✅ Сроки · пока нет"]
    assert not any(e in header for e in ("🌐", "<b>🤖", "📣"))      # status icons only
    labels = [b.text for row in kb.inline_keyboard for b in row]
    # A button per section, not per site; no «Разобрать дела» on a good day, no
    # «Проверить всё сейчас» — the screen is never older than a minute or two.
    assert labels == ["🌐 Сайты", "🤖 Боты", "💾 Копии", "📅 Сроки", "🔕 Помолчать", "⚙️ Настройки"]
    assert [len(row) for row in kb.inline_keyboard] == [2, 2, 2]


async def _long_standing(*jobs):
    """These jobs have been around for days: their silence counts from the
    last mark, not from when they were added."""
    past = datetime.now(UTC) - timedelta(days=10)
    for job in jobs:
        await set_state(f"hb_added:{job}", past.isoformat())


async def test_tasks_and_bots_sit_on_the_main_screen(bot, db):
    """03.11.2026: SocialBot was added to «⏰ Контроль задач» and the owner
    could not find it — the main screen showed sites only."""
    sid = await db.activate_or_create_site("https://ok.test")
    await sitestatus.update(sid, "avail", status="ok", ms=90, error=None)
    await settings_service.add_heartbeat_job("socialbot", 1440)
    await _long_standing("socialbot")
    header, kb = await menu.build_main_menu()
    # Not marked yet and not alerted: waiting, not counted, not a problem.
    assert header.startswith("✅ Всё в порядке") and "\n⏳ Боты · жду первой проверки\n" in header
    call = FakeCall("blk:bots")                                       # its card: one tap from the bots page
    await blocks.cb_bots(call)
    assert "ent:j:socialbot" in [b.callback_data for row in call.message.reply_markup.inline_keyboard for b in row]
    assert "⏳ socialbot" in call.message.texts[-1]

    await db.heartbeat_ping("socialbot")
    header, kb = await menu.build_main_menu()
    assert header.startswith("✅ Всё в порядке") and "\n✅ Боты · 1 на связи\n" in header

    conn = await db.get_db()
    await conn.execute("UPDATE heartbeats SET last_ping = datetime('now', '-31 hours') WHERE job = 'socialbot'")
    await conn.commit()
    header, kb = await menu.build_main_menu()
    assert header.startswith("🟠 Нужно от тебя: 1") and "🟠 socialbot — молчит 1 дн 7 ч" in header   # late: the time
    call = FakeCall("hb_show:socialbot")
    await heartbeats.cb_hb_show(call)
    assert "🟠 Молчит 1 дн 7 ч, а выходит на связь раз в сутки." in call.message.texts[-1]

    await settings_service.add_heartbeat_job("backup", 60)
    await db.set_state("hb_alerted:backup", NOW)                 # the watch already said «never marked»
    header, _ = await menu.build_main_menu()
    assert header.startswith("🟠 Нужно от тебя: 2") and "⚠️ backup — так и не выходит на связь" in header

    # Only tasks, no sites: still a dashboard, not the «add your first site» greeting.
    await db.deactivate_site(sid)
    header, kb = await menu.build_main_menu()
    assert "Пока ни за чем не слежу" not in header and "🟠 Боты · требует внимания: 2" in header
    assert "Сайты" not in header
    assert buttons(kb)[1:] == ["➕ Сайт", "🤖 Боты", "💾 Копии", "📅 Сроки", "🔕 Помолчать", "⚙️ Настройки"]


async def test_main_screen_shows_the_watchdog(bot, db, monkeypatch):
    """A watchdog that does not take the marks is a thing to do, like a silent
    task; one that is not there is a line of «🤖 Боты», not a problem."""
    sid = await db.activate_or_create_site("https://a.test")
    await sitestatus.update(sid, "avail", status="ok", ms=100)
    header, _ = await menu.build_main_menu()
    assert header.startswith("✅ Всё в порядке")
    assert "сторожа нет" in (await blocks.bots_page())[0]                  # not a problem, not hidden
    await integrations.set_value("self_heartbeat_url", "https://hc-ping.com/abc")
    await heartbeats_service.record_watchdog(None)
    header, _ = await menu.build_main_menu()
    assert header.startswith("✅ Всё в порядке")
    await db.set_state("watchdog", json.dumps({"ok_at": NOW, "error": "отвечает ошибкой 404",
                                               "fail_since": (datetime.now(UTC) - timedelta(minutes=40)).isoformat()}))
    header, _ = await menu.build_main_menu()
    assert header.startswith("🟠 Нужно от тебя: 1")
    assert "🟠 Сторож healthchecks.io — не на связи 40 мин (отвечает ошибкой 404)" in header
    await integrations.set_value("self_heartbeat_url", None)


async def test_add_offers_every_kind_and_old_screens_land_on_main(bot, db):
    call = FakeCall("site_add")
    state = FakeState()
    await sites.cb_site_add(call, state)
    assert "адрес сайта" in call.message.texts[-1]
    assert [b.callback_data for row in call.message.reply_markup.inline_keyboard for b in row] == [
        "site_add_adv", "hb_add", "fsm_cancel"]
    call = FakeCall("hb_add")
    await heartbeats.cb_hb_add(call, state)
    assert state.state == heartbeats.AddHeartbeatForm.name and "socialbot" in call.message.texts[-1]
    msg = FakeMessage("SocialBot")
    await heartbeats.msg_hb_name(msg, state)
    call = FakeCall("hbint:1440")
    await heartbeats.cb_hb_interval(call, state)
    assert settings_service.ui_heartbeat_jobs() == {"socialbot": 1440}
    assert "на главном экране" in call.message.texts[-1]
    call = FakeCall("hb_del:socialbot")
    await heartbeats.cb_hb_del(call)                           # one tap: the question, the task stays
    assert settings_service.heartbeat_jobs() and "Перестать ждать «socialbot»?" in call.message.texts[-1]
    assert [b.callback_data for row in call.message.reply_markup.inline_keyboard for b in row] == [
        "hb_del_ok:socialbot", "hb_show:socialbot"]
    call = FakeCall("hb_del_ok:socialbot")
    await heartbeats.cb_hb_del_ok(call)
    assert not settings_service.heartbeat_jobs() and "больше не жду" in call.message.texts[-1]

    for old in ("menu_sites", "menu_hb"):                     # buttons on messages sent before this layout
        call = FakeCall(old)
        await menu.cb_main_menu(call, FakeState())
        assert "Пока ни за чем не слежу" in call.message.texts[-1]


async def test_seo_screen_from_snapshot_with_fix_steps(bot, db):
    sid = await db.activate_or_create_site("https://seo.test")
    await sitestatus.set_field(sid, "hosting", "cloudflare")
    await sitestatus.update(
        sid, "seo", status="warning", critical=0, improve=5, pages=3, no_js_chars=60,
        problems=[{"code": "no_js", "severity": "warning", "message": "без JavaScript на главной всего 60 символов текста"},
                  {"code": "soft404", "severity": "warning", "message": "несуществующий адрес ответил «всё хорошо» (HTTP 200)"},
                  {"code": "no_title", "severity": "warning", "message": "/about: нет заголовка <title>"},
                  {"code": "no_title", "severity": "warning", "message": "/blog: нет заголовка <title>"},
                  {"code": "og_image", "severity": "warning", "message": "нет картинки для превью в мессенджерах (og:image)"}])
    call = FakeCall(f"seo_site:{sid}")
    await seo.cb_seo(call)
    text = call.message.texts[-1]
    assert len(call.message.texts) == 1                              # instant: no «Смотрю…» progress screen
    # Says what was measured («открыт для поисковиков»), never «в поиске виден».
    assert "🟠 Сайт открыт для поисковиков, но есть 4 помехи" in text and "В поиске виден" not in text
    assert "видят почти пустую страницу — 60 символов" in text
    assert "1. 🟠 <b>ИИ-ассистенты" in text and "2. 🟠" in text and "3. 🟠" in text and "&lt;title&gt;" in text
    assert "/about: " in text and "/blog: " in text                   # both pages under one numbered item
    assert "4. 🟠 <b>Нет картинки для превью" in text                # og:image is an action now, not a «мелочь»
    assert "Мелочи" not in text and "проверил 3 страницы" in text
    assert "знают только Google и Яндекс" in text                     # no GSC/Webmaster → say so, don't pretend
    assert "остальное (🟠) не шлю" in text                              # there are 🟠 findings: said how they come
    labels = buttons(call.message.reply_markup)
    assert labels[0].startswith("1. 💡") and labels[2] == "3. 💡 Добавить заголовок страницы"
    assert labels[3] == "4. 💡 Добавить картинку для превью"
    assert "🔌 Подключить Google или Яндекс" in labels and "🔄 Проверить снова" in labels
    assert not any("Мелочи" in label for label in labels)

    call = FakeCall(f"seo_fix:{sid}:soft404")
    await seo.cb_seo_fix(call)
    text = call.message.texts[-1]
    assert "Чем грозит" in text and "_redirects" in text and "Шаги для Cloudflare" in text and "Что я увидел" in text
    labels = buttons(call.message.reply_markup)
    assert "🔗 Открыть панель Cloudflare" in labels and "🔗 Открыть несуществующую страницу" in labels

    # The card says it all at once: the count matches the numbered list (a
    # kind of finding on two pages is one item), each item by name.
    lines = await sites.card_lines(await db.get_site(sid))
    assert any(line.startswith("🟠 Поиск и ИИ: 4 помехи") for line in lines)
    assert any(line.startswith("    1. 🟠 ИИ-ассистенты") for line in lines)
    assert any(line.startswith("    4. 🟠 Нет картинки для превью") for line in lines)
    await sitestatus.update(sid, "avail", status="ok", ms=90, error=None)
    _, state, _ = await overview.site_state(await db.get_site(sid))
    assert "4 помехи в поиске" in state                                # the main screen counts the same


def _snap(status="ok", problems=(), **extra):
    return {"seo": {"status": status, "critical": sum(p["severity"] == "critical" for p in problems),
                    "improve": sum(p["severity"] != "critical" for p in problems),
                    "problems": list(problems), "pages": 3, "no_js_chars": 500, "at": NOW}, **extra}


def test_seo_headline_asserts_only_what_was_measured():
    """Three cases from the task: no GSC/Webmaster, connected with fresh data,
    connected with old data — plus the negative answers."""
    url = "https://ex.test"
    clean = seo.seo_text(url, _snap())
    assert "✅ Сайт открыт для поисковиков и ИИ-ассистентов, помех нет." in clean
    assert "без JavaScript видно 500 символов" in clean and "🤖" not in clean   # a fact → caption, no icon
    assert "знают только Google и Яндекс" in clean and "📇" not in clean
    # nothing 🟠 here: nothing to promise; the button below says «подключи»
    assert "остальное (🟠) не шлю" not in clean and "подключи Search Console" not in clean

    fresh = {"verdict": "PASS", "coverage": "Submitted and indexed", "last_crawl": "2026-09-20T10:00:00Z", "at": NOW}
    text = seo.seo_text(url, _snap(google=fresh), google_on=True)
    assert "📇 Google: главная в индексе (обход 20 сен)" in text and "знают только" not in text
    assert "✅ Сайт открыт для поисковиков" in text

    gone = dict(fresh, verdict="FAIL", coverage="Crawled - currently not indexed")
    text = seo.seo_text(url, _snap(google=gone), google_on=True)
    assert "🔴 <b>В Google сайта нет</b>. С моей стороны помех нет" in text
    assert "📇 Google: главной нет в индексе 🔴 (просканирована, но не проиндексирована — Google обошёл" in text

    then = datetime.now(UTC) - timedelta(days=4)
    old = dict(gone, at=then.isoformat(timespec="seconds"))
    text = seo.seo_text(url, _snap(google=old), google_on=True)
    assert "✅ Сайт открыт" in text and "свежих нет" in text         # old data is dated, not asserted
    # The owner's day, not UTC's: from 21:00 UTC they differ in Moscow.
    assert f"📇 Google: по данным на {search_closed.day(to_local(then).date().isoformat())} главная не была в индексе 🔴" in text

    text = seo.seo_text(url, _snap(), google_on=True, yandex_on=True)
    assert "📇 Google: подключён, данные появятся после утренней проверки" in text and "📇 Яндекс: подключён, данные появятся" in text
    # a refused token gives no data «after the morning check»: the reason is said instead (until 3.17.1 the promise stood)
    assert "⚠️ Яндекс.Вебмастер: не смог получить данные — токен не принят (HTTP 403)" in seo.seo_text(url, _snap(), yandex_on="токен не принят (HTTP 403)")

    yx = {"searchable_pages": 0, "sqi": 0, "alert_problems": {"FATAL": 1}, "at": NOW}
    text = seo.seo_text(url, _snap(yandex=yx), yandex_on=True)
    assert "🔴 <b>В Яндексе сайта нет</b>" in text
    assert "📇 Яндекс: в поиске 0 страниц 🔴, ИКС 0, 🔴 1 проблема в Вебмастере" in text
    yx = {"searchable_pages": 12, "sqi": 10, "alert_problems": {"CRITICAL": 2}, "at": NOW}
    text = seo.seo_text(url, _snap(yandex=yx), yandex_on=True)
    assert "📇 Яндекс: 12 стр. в поиске, ИКС 10, 🟠 2 проблемы в Вебмастере" in text

    hindered = [{"code": "sitemap_missing", "severity": "warning", "message": "нет карты сайта (sitemap.xml)"}]
    text = seo.seo_text(url, _snap("warning", hindered, google=gone), google_on=True)
    assert "🔴 <b>В Google сайта нет</b>. Есть 1 помеха — начни с неё." in text

    closed = [{"code": "noindex_meta", "severity": "critical", "message": "главная: в коде стоит meta robots noindex"}]
    text = seo.seo_text(url, _snap("critical", closed, google=fresh), google_on=True)
    assert "🔴 <b>Сайт закрыт от поиска</b>" in text and "📇 Google: главная в индексе (обход 20 сен)" in text

    text = seo.seo_text(url, {"seo": {"status": "error", "problems": [], "at": NOW}})
    assert "⚠️ Сайт не открывался, когда я проверял" in text


async def test_explain_button_opens_the_level_matching_explanation(bot, db):
    sid = await db.activate_or_create_site("https://ex.test")
    inc_id, _ = await save_incident(sid, "seo", "2 помехи в поиске, напр.: Нет карты сайта (sitemap.xml)", "warning")
    call = FakeCall(f"inc_explain:{inc_id}")
    await incidents.cb_incident_explain(call)
    text = call.message.texts[-1]
    assert text.startswith("🟠 ex.test: нет карты сайта (sitemap.xml) и ещё 1 помеха") and "Поисковикам ничего не мешает" in text
    assert "исчезает из Google" not in text                            # warning is explained as a warning
    assert "🔎 Поиск и ИИ" in buttons(call.message.reply_markup) and "✓ Закрыть" in buttons(call.message.reply_markup)
    call = FakeCall("inc_explain:999")
    await incidents.cb_incident_explain(call)
    assert call.answers[-1] == "Этой проблемы уже нет в списке" and not call.message.texts


async def test_timezone_ring_and_status_page_screens(bot, db):
    call = FakeCall("menu_tz")
    await settings.cb_tz(call)
    assert "Часовой пояс: <b>Europe/Moscow</b>" in call.message.texts[-1]
    call = FakeCall("set_tz:4")                                       # Новосибирск
    await settings.cb_settings_pick(call)
    assert settings_service.timezone() == "Asia/Novosibirsk" and "Asia/Novosibirsk" in call.message.texts[-1]
    state = FakeState()
    msg = FakeMessage("Europe/Prague")
    await settings.msg_tz(msg, state)
    assert settings_service.timezone() == "Europe/Prague" and state.state is None
    msg = FakeMessage("Mars/Olympus")
    await settings.msg_tz(msg, FakeState())
    assert "не знаю" in msg.texts[-1] and settings_service.timezone() == "Europe/Prague"
    await settings.cb_settings_pick(FakeCall("set_tz:env"))
    assert settings_service.timezone() == "Europe/Moscow"
    assert "🕐 Часовой пояс — Europe/Moscow" in await settings.hub_text()

    call = FakeCall("set_ring:on")
    await settings.cb_settings_pick(call)
    assert settings_service.ring_only_down() and "только когда сайт лёг" in call.message.texts[-1]
    await settings.cb_settings_pick(FakeCall("set_ring:off"))
    assert not settings_service.ring_only_down()

    call = FakeCall("menu_statuspage")
    await settings.cb_status_page(call)
    assert "Выключена" in call.message.texts[-1]
    call = FakeCall("set_sp:on")
    await settings.cb_settings_pick(call)
    assert "Её увидит любой" in call.message.texts[-1]                 # asked first
    call = FakeCall("sp_pub:open")
    await settings.cb_status_page_publish(call)
    assert "Включена: https://bot.example.test/status" in call.message.texts[-1]
    call = FakeCall("sp_secret:on")
    await settings.cb_status_page_secret(call)
    slug = integrations.status_page_slug()
    assert slug and slug in call.message.texts[-1] and "Секретная ссылка включена" in call.message.texts[-1]
    await settings.cb_status_page_secret(FakeCall("sp_secret:off_ok"))
    assert not integrations.status_page_slug()
    await settings.cb_settings_pick(FakeCall("set_sp:off"))


async def test_declined_keyword_is_not_suggested_again(bot, db, monkeypatch):
    """The phrase offered when a site is added takes one tap; «Не надо»
    takes the buttons off and is remembered."""
    sid = await db.activate_or_create_site("https://kw.test")
    await db.set_state(f"kw_suggest:{sid}", "Семён Моргунов")
    call = FakeCall(f"kwok:{sid}")
    await sites.cb_keyword_accept(call)
    assert "Слежу" in call.message.texts[-1] and (await db.get_site_by_url("https://kw.test"))["keyword"] == "Семён Моргунов"
    await db.update_site_settings(sid, keyword="")
    call = FakeCall(f"kwno:{sid}")
    call.message.reply_markup = object()
    await sites.cb_keyword_decline(call)
    assert any(a and a.startswith("Ок") for a in call.answers)
    assert call.message.reply_markup is None and not call.message.texts   # the question loses its buttons, nothing else
    assert await db.get_state(f"kw_declined:{sid}")


async def test_a_clean_live_audit_closes_a_stale_search_finding(bot, db, monkeypatch):
    """3 Nov 2026: the fixed audit said «помех нет» on the screen while the
    false incident from the morning stayed in «Проблемы» until next 07:30."""
    sid = await db.activate_or_create_site("https://ex.test")
    await save_incident(sid, "seo", "1 помеха в поиске, напр.: Нет карты сайта (sitemap.xml)", "warning")
    status = {"value": "warning"}

    async def audit(urls, manage=True):
        assert manage is False                       # still a read-only observer otherwise
        return [SeoResult(url=urls[0], site_id=sid, status=status["value"])]

    async def no_index(site_id, url):
        return None

    monkeypatch.setattr(seo, "check_all_seo", audit)
    monkeypatch.setattr(seo.index_status, "refresh", no_index)
    await seo.cb_seo_live(FakeCall(f"seo_live:{sid}"))
    assert [i["check_type"] for i in await get_active_incidents()] == ["seo"]   # findings remain → stays
    status["value"] = "error"
    await seo.cb_seo_live(FakeCall(f"seo_live:{sid}"))
    assert await get_active_incidents()                                      # could not check → stays
    status["value"] = "ok"
    await seo.cb_seo_live(FakeCall(f"seo_live:{sid}"))
    assert await get_active_incidents() == []


async def test_a_clean_manual_link_check_closes_the_links_alert(bot, db, monkeypatch):
    """03.11.2026: the sites were fixed, «🔗 Ссылки» said all links open, and
    the 🟠 stayed in «Проблемы» until the next six-hourly crawl."""
    sid = await db.activate_or_create_site("https://ex.test")
    page = {"html": '<a href="https://gone.test/x">x</a>'}

    async def fetch(session, url):
        return page["html"], url

    async def link(session, url):
        return LinkCheck(url, 404 if "gone" in url else 200, "gone" not in url)

    async def no_llms(session, url):
        return []

    monkeypatch.setattr(links_checker, "_fetch_page", fetch)
    monkeypatch.setattr(links_checker, "_fetch_llms", no_llms)
    monkeypatch.setattr(links_checker, "_check_link", link)
    await links_checker.check_links("https://ex.test")                       # the crawl opens it
    assert [i["check_type"] for i in await get_active_incidents()] == ["links"]
    await links.cb_check_links(FakeCall(f"check_links:{sid}"))               # still broken → stays
    assert await get_active_incidents()
    page["html"] = '<a href="https://ok.test/y">y</a>'
    await links.cb_check_links(FakeCall(f"check_links:{sid}"))
    assert await get_active_incidents() == []


async def test_a_task_from_the_server_variable_can_be_removed_in_the_bot(bot, db, cfg):
    """HEARTBEAT_JOBS on the server used to mean «убрать можно только там» —
    a dead end for someone who never set that variable consciously."""
    cfg(heartbeat_jobs={"backup": 1440})
    assert "backup" in settings_service.heartbeat_jobs() and settings_service.heartbeat_job_from_env("backup")
    call = FakeCall("hb_del_ok:backup")
    await heartbeats.cb_hb_del_ok(call)
    assert "backup" not in settings_service.heartbeat_jobs()
    assert "больше не жду" in call.message.texts[-1] and "HEARTBEAT_JOBS" in call.message.texts[-1]
    await settings_service.load()                                    # survives a restart
    assert "backup" not in settings_service.heartbeat_jobs()
    await settings_service.add_heartbeat_job("backup", 60)           # added again on purpose
    assert settings_service.heartbeat_jobs()["backup"] == 60
    await settings_service.remove_heartbeat_job("backup")
    assert "backup" not in settings_service.heartbeat_jobs()
    assert heartbeat_keyboard(["backup"]).inline_keyboard[0][1].callback_data == "hb_rm:backup"


async def test_what_a_bot_sees_is_on_the_main_screen_card_and_digest(bot, db):
    """«Соцсети живы, подписчики подписываются» under «🤖 Боты»: one
    line per reporting bot, its bad lines under it; a problem line spoils
    the headline; a silent bot is its silence, not its old lines."""
    sid = await db.activate_or_create_site("https://a.test")
    await sitestatus.update(sid, "avail", status="ok", ms=100)
    await settings_service.add_heartbeat_job("socialtracker", 1440)
    await _long_standing("socialtracker")
    await db.heartbeat_ping("socialtracker")
    await heartbeats_service.save_status("socialtracker", heartbeats_service.parse_status({
        "title": "📣 Соцсети", "open_url": "https://t.me/social_tracker_bot",
        "items": [{"name": "Telegram-канал", "level": "ok", "text": "12 340, +18 за сутки"},
                  {"name": "LinkedIn", "level": "warning", "text": "cookie истекает через 3 дн."}]}))
    header, _ = await menu.build_main_menu()
    # The title as words: another bot's emoji does not reach the screen; a line that is fine stays in the card.
    assert header.startswith("🟠 Нужно от тебя: 1")
    assert "\n1. 🟠 Соцсети: LinkedIn — cookie истекает через 3 дн.\n" in header
    assert "Telegram-канал" not in header
    call = FakeCall("ent:j:socialtracker")                          # its card: the same rows as everywhere
    await blocks.cb_entity(call)
    card = call.message.texts[-1]
    assert card.startswith("🤖 <b>Соцсети</b>\n\n🟠 <b>Работает</b> — ")
    assert "\n    🟠 LinkedIn — cookie истекает через 3 дн.\n" in card and "<b>Копия</b>" in card and "<b>Сроки</b>" in card
    assert "blk:seen:socialtracker" in [b.callback_data for row in call.message.reply_markup.inline_keyboard for b in row]
    call = FakeCall("blk:seen:socialtracker")
    await blocks.cb_seen(call)
    text = call.message.texts[-1]
    assert text.startswith("📣 Соцсети · от socialtracker, ") and "🟠 LinkedIn — cookie истекает через 3 дн." in text
    assert call.message.reply_markup.inline_keyboard[0][0].url == "https://t.me/social_tracker_bot"
    call = FakeCall("hb_show:socialtracker")
    await heartbeats.cb_hb_show(call)
    assert "✅ Telegram-канал · 12 340" in call.message.texts[-1]
    assert call.message.reply_markup.inline_keyboard[0][0].url == "https://t.me/social_tracker_bot"
    watch = await scheduler._watch_lines(morning=False)
    assert watch[:4] == [("📣 Соцсети:", False), ("✅ Telegram-канал — 12 340, +18 за сутки", True),
                         ("🟠 LinkedIn — cookie истекает через 3 дн.", False), ("", True)]

    conn = await db.get_db()
    await conn.execute("UPDATE heartbeats SET last_ping = datetime('now', '-3 days') WHERE job = 'socialtracker'")
    await conn.commit()
    # Its report still comes, the daily mark does not: in touch, the work stopped finishing.
    header, _ = await menu.build_main_menu()
    assert "🟠 Соцсети — на связи, но работа не завершалась 3 дн\n" in header and "LinkedIn" in header
    # Neither comes: silent — and its old lines say nothing about now.
    status = json.loads(await db.get_state("hb_status:socialtracker"))
    await db.set_state("hb_status:socialtracker", json.dumps(
        {**status, "at": (datetime.now(UTC) - timedelta(days=3)).isoformat()}, ensure_ascii=False))
    header, _ = await menu.build_main_menu()
    assert "🟠 Соцсети — молчит" in header and "LinkedIn" not in header

    call = FakeCall("hb_del_ok:socialtracker")
    await heartbeats.cb_hb_del_ok(call)
    assert await heartbeats_service.job_status("socialtracker") is None


async def test_sites_block_is_a_list_with_problems_first(bot, db):
    """«🌐 Сайты» is a list, the site that needs a look first; the card has
    ◀ ▶ and «🌐 Сайты» back to the list."""
    ids = []
    for name in ("a", "b", "c"):
        sid = await db.activate_or_create_site(f"https://{name}.test")
        await sitestatus.update(sid, "avail", status="ok", ms=90, error=None)
        ids.append(sid)
    await sitestatus.update(ids[1], "ssl", days_left=5, issuer="LE", not_after=None, error=None)
    call = FakeCall("blk:sites")
    await sites.cb_sites_block(call)
    assert call.message.texts[-1].startswith("🌐 Сайты (3)")
    assert [b.callback_data for b in call.message.reply_markup.inline_keyboard[0]] == [f"check_site:{ids[1]}"]
    call = FakeCall(f"check_site:{ids[1]}")
    await sites.cb_check_single_site(call)
    nav = call.message.reply_markup.inline_keyboard[-2]
    assert [(b.text, b.callback_data) for b in nav] == [("◀", f"check_site:{ids[0]}"),
                                                         ("🌐 Сайты · 2/3", "blk:sites"),
                                                         ("▶", f"check_site:{ids[2]}")]
    assert buttons(call.message.reply_markup)[-2:] == ["▶", "🏠 Главная"]     # «➕ Добавить сайт» is on the list


async def test_bots_page_says_everything_and_hands_out_a_backup(bot, db, cfg, tmp_path):
    cfg(db_path=str(tmp_path / "bot.db"))
    await settings_service.add_heartbeat_job("socialbot", 1440)
    await db.heartbeat_ping("socialbot")
    text, kb = await blocks.bots_page()
    assert text.startswith("🤖 Боты\n\n✅ socialbot — на связи, только что (выходит на связь раз в сутки)")
    assert "🛡 Внешнего сторожа нет — если я упаду, никто не напишет.\n" in text + "\n"
    assert buttons(kb) == ["✅ socialbot", "🛡 Подключить сторожа", "➕ Бот или задача", "🏠 Главная"]
    text, kb = await blocks.copies_page()
    assert text.startswith("💾 Копии\n\n⏳ <b>База этого бота</b> — первая — сегодня ночью")
    assert buttons(kb) == ["💾 Скачать копию базы", "🏠 Главная"]
    call = FakeCall("sys:backup")
    await blocks.cb_backup_now(call)
    assert bot.sent[-1]["chat_id"] == "777" and "секретов в ней нет" in bot.sent[-1]["caption"]
    assert call.message.texts[-1] == "💾 Прислал копию тебе в личку."
    text, _ = await blocks.copies_page()
    assert "первая — сегодня ночью" in text   # a manual copy is not a nightly one


async def test_old_check_everything_button_lands_on_main(bot, db):
    call = FakeCall("run_full_check")
    await menu.cb_main_menu(call, FakeState())
    assert "Пока ни за чем не слежу" in call.message.texts[-1]


async def test_site_card_says_everything_without_extra_buttons(bot, db, cfg, tmp_path, monkeypatch):
    """The card is the whole story: broken links with their reasons, each
    search finding by name, speed over the week, the page itself above the
    text — and one «как исправить» instead of «🔎 Поиск и ИИ» (now the one «как исправить» for search) / «🔗 Ссылки»
    / «📸 Как выглядит» buttons."""
    cfg(db_path=str(tmp_path / "bot.db"), public_base_url="https://bot.example")
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "avail", status="ok", ms=90, error=None)
    for _ in range(3):
        await db.save_check(sid, "availability", "ok", response_time_ms=120)
    await sitestatus.update(sid, "links", status="warning", broken=1, pending=0, total=24,
                            items=[{"url": "https://github.com/x/gone", "code": 404, "error": None}])
    await sitestatus.update(sid, "seo", status="warning", critical=0, improve=1, pages=1,
                            problems=[{"code": "sitemap_missing", "severity": "warning", "message": "нет sitemap.xml"}])

    async def shot(url):
        return b"\x89PNG fake", None
    monkeypatch.setattr(screenshots, "fetch_screenshot", shot)
    assert await screenshots.refresh(sid, "https://ex.test")

    call = FakeCall(f"check_site:{sid}")
    await sites.cb_check_single_site(call)
    text = call.message.texts[-1]
    assert "🟠 Ссылки: 1 из 24 не открывается" in text and "• https://github.com/x/gone — " in text
    assert "🟠 Поиск и ИИ: 1 помеха" in text and "    1. 🟠 " in text
    labels = buttons(call.message.reply_markup)
    assert labels[0] == "🔎 Поиск и ИИ" and "🔄 Проверить снова" in labels
    assert not {"🔗 Ссылки", "📸 Как выглядит сайт"} & set(labels)              # the old extra buttons are gone
    picture = call.message.previews[-1]
    assert picture.startswith("https://bot.example/shot/") and f"/{sid}?v=" in picture
    # Said outright: an unset field takes the bot-wide «no previews» and the
    # picture silently never shows (09.11.2026).
    assert call.message.preview_options[-1].is_disabled is False

    _, kb = await site_settings.sset_screen(await db.get_site(sid))
    assert "📸 Как выглядит сайт" not in buttons(kb)


async def test_recheck_renews_links_and_search_too(bot, db, monkeypatch):
    sid = await db.activate_or_create_site("https://ex.test")
    calls = []

    async def avail(url, manage=True):
        calls.append("avail")
    async def links(url, manage=True):
        calls.append("links")
    async def audit(site):
        calls.append("seo")
    async def nothing(*args, **kwargs):
        return None
    monkeypatch.setattr(sites, "check_availability", avail)
    monkeypatch.setattr(sites, "check_ssl", nothing)
    monkeypatch.setattr(sites, "check_domain", nothing)
    monkeypatch.setattr(sites, "check_mail", nothing)        # DNS of ex.test — not in tests
    monkeypatch.setattr(sites, "check_security", nothing)
    monkeypatch.setattr(sites, "check_links", links)
    monkeypatch.setattr(sites.seo_screen, "audit_now", audit)
    await sites.cb_check_site_live(FakeCall(f"check_site_live:{sid}"))
    assert calls == ["avail", "links", "seo"]


async def test_site_card_tells_when_it_fell_where_it_lives_and_how_the_rest_is(bot, db):
    """What the bot knew and the card did not say: the last outage with its
    cause, the watched phrase, hosting and the domain's DNS, the pages from
    the sitemap."""
    sid = await db.activate_or_create_site("https://ex.test")
    await db.update_site_settings(sid, keyword="Привет", keyword_mode="present")
    await sitestatus.update(sid, "avail", status="ok", ms=90, error=None)
    await sitestatus.update(sid, "deep", sampled=10, errors=0)
    await db.set_state(f"hosting:{sid}", "cloudflare")
    await db.set_dns_state("ex.test", "NS", "ada.ns.cloudflare.com,bob.ns.cloudflare.com")
    inc_id, _ = await save_incident(sid, "availability", "Site down: HTTP 502", "critical")
    conn = await db.get_db()
    await conn.execute("UPDATE incidents SET created_at = datetime('now', '-2 days'), "
                       "resolved = 1, resolved_at = datetime('now', '-2 days', '+5 minutes') WHERE id = ?", (inc_id,))
    await conn.commit()
    text = "\n".join(await sites.card_lines(await db.get_site(sid)))
    assert "\nПоследний сбой " in text and " — 5 мин, хостинг отвечает ошибкой 502" in text
    assert "✅ Фраза «Привет» на месте" in text
    assert await sites.hosting_words(await db.get_site(sid)) == " · Cloudflare"   # in the card's title
    assert "✅ DNS не менялись с " in text
    assert "✅ Страницы из карты сайта: 10 из 10 отвечают" in text
    # Each page with its own mark, when the check kept them.
    await sitestatus.update(sid, "deep", sampled=3, errors=1, pages=[["/", None], ["/a", 502], ["/b", None]])
    lines = await sites.card_lines(await db.get_site(sid))
    assert lines[:2] == ["🟠 Страницы из карты сайта: 1 из 3 отвечают ошибкой сервера", "    🔴 /a — ошибка 502"]
    assert "    ✅ /" not in lines                                     # a problem at the top, only the broken ones


def test_on_cloudflare_the_screen_does_not_claim_what_it_cannot_see():
    """Cloudflare recognises the real AI crawlers by address — a request with
    their signature passing proves nothing there. The headline drops «и
    ИИ-ассистентов», the caption says why, a button leads to the panel."""
    url = "https://ex.test"
    text = seo.seo_text(url, _snap(hosting="cloudflare"))
    assert "✅ Сайт открыт для поисковиков, помех нет." in text and "и ИИ-ассистентов" not in text
    assert "настоящих ботов Cloudflare узнаёт по адресу" in text
    kb = seo.seo_keyboard(1, _snap()["seo"], hosting="cloudflare")
    assert "seo_fix:1:ai_cloudflare" in [b.callback_data for row in kb.inline_keyboard for b in row]

    refused = [{"code": "ai_blocked", "severity": "warning",
                "message": "обычный запрос сайт пропустил, а запрос с подписью GPTBot (HTTP 403) — нет"}]
    text = seo.seo_text(url, _snap("warning", refused, hosting="cloudflare"))
    assert "🤖 ИИ-ассистенты: запрос с их подписью получает отказ — скорее всего, сайт для них закрыт." in text
    assert "узнаёт по адресу" not in text                          # the refusal is already the answer
    kb = seo.seo_keyboard(1, _snap("warning", refused)["seo"], hosting="cloudflare")
    assert "ai_cloudflare" not in " ".join(b.callback_data for row in kb.inline_keyboard for b in row)

    text = seo.seo_text(url, _snap(hosting="vercel"))
    assert "✅ Сайт открыт для поисковиков и ИИ-ассистентов, помех нет." in text   # a block by signature is all there is


async def test_card_says_the_cloudflare_caveat_once(bot, db):
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "avail", status="ok", ms=90, error=None)
    await sitestatus.set_field(sid, "hosting", "cloudflare")
    await sitestatus.update(sid, "seo", status="ok", critical=0, improve=0, pages=1, problems=[])

    call = FakeCall(f"check_site:{sid}")
    await sites.cb_check_single_site(call)
    assert "✅ Поиск и ИИ: помех нет" in call.message.texts[-1]
    assert "    Пускает ли Cloudflare ИИ-ассистентов, снаружи не видно" in call.message.texts[-1]
    assert "🤖 Проверить в Cloudflare" in buttons(call.message.reply_markup)

    fix = FakeCall(f"seo_fix:{sid}:ai_cloudflare")
    await seo.cb_seo_fix(fix)
    assert "AI Crawl Control" in fix.message.texts[-1]
    assert "🔗 Открыть Cloudflare" in buttons(fix.message.reply_markup)

    call = FakeCall(f"check_site:{sid}")
    await sites.cb_check_single_site(call)
    assert "Пускает ли Cloudflare" not in call.message.texts[-1]
    assert "🤖 Проверить в Cloudflare" not in buttons(call.message.reply_markup)



async def test_a_healthy_sites_card_still_leads_to_its_screens(bot, db):
    """The audit, the mail records and the headers used to be reachable only
    once something was wrong with them; a good day has the same doors."""
    sid = await db.activate_or_create_site("https://good.test")
    call = FakeCall(f"check_site:{sid}")
    await sites.cb_check_single_site(call)
    labels = buttons(call.message.reply_markup)
    assert labels[:3] == ["🔎 Поиск и ИИ", "✉️ Почта", "🛡 Безопасность"]
    assert "🔧 Я чиню, час тишины" in labels and "⚙️ Настройки сайта" in labels
    assert not {"🔗 Ссылки", "📸 Как выглядит сайт", "🚀 Пересобрать сайт"} & set(labels)   # a crawl, an automatic picture, no hook


async def test_the_status_page_screen_lists_the_badges(bot, db, cfg):
    cfg(public_base_url="https://bot.example.com")
    await db.activate_or_create_site("https://shop.example.com")
    await settings_service.set_status_page(True)
    call = FakeCall("menu_statuspage")
    await settings.cb_status_page(call)
    text = call.message.texts[-1]
    assert "🏷 Бейдж аптайма" in text and "shop.example.com: <code>https://bot.example.com/badge/" in text


async def test_deleting_a_maintenance_window_asks_first(bot, db):
    await maint_service.add_window(None, [0, 1, 2, 3, 4], 120, 240)
    win_id = maint_service.windows()[0]["id"]
    call = FakeCall(f"mw_del:{win_id}")
    await maintenance.cb_mw_del(call)
    assert call.message.texts[-1].startswith("Удалить окно ") and len(maint_service.windows()) == 1
    assert buttons(call.message.reply_markup) == ["🗑 Да, удалить", "✖️ Отмена"]
    call = FakeCall(f"mw_del_ok:{win_id}")
    await maintenance.cb_mw_del_ok(call)
    assert maint_service.windows() == [] and call.message.texts[-1].startswith("✅ Окно удалено.")


async def test_the_silence_screen_names_what_is_quiet_and_lifts_it(bot, db):
    sid = await db.activate_or_create_site("https://fix.test")
    await maint_service.pause_site(sid, 60)
    await notifier.set_mute(timedelta(hours=2))
    call = FakeCall("menu_quiet")
    await settings.cb_quiet(call)
    text, labels = call.message.texts[-1], buttons(call.message.reply_markup)
    assert "🔕 Помолчать: молчу до " in text and "🔧 Я чиню: fix.test" in text
    assert labels[0] == "🔔 Снова писать" and "✅ Починил fix.test, пиши снова" in labels
    header, kb = await menu.build_main_menu()
    assert buttons(kb)[-2] == "🔔 Снова писать"                          # the main screen too, while it lasts


async def test_a_stale_backup_is_a_thing_to_do(bot, db, monkeypatch):
    await db.activate_or_create_site("https://a.test")
    async def fine():
        return "✅", "сегодня 03:00", ""

    async def stale():
        return "🟠", "последняя 1 дек 03:00", ""

    monkeypatch.setattr(overview, "backup_state", fine)
    assert "\n✅ Копии · все свежие\n" in (await menu.build_main_menu())[0]
    monkeypatch.setattr(overview, "backup_state", stale)
    assert "\n1. 🟠 База этого бота — последняя 1 дек 03:00\n" in (await menu.build_main_menu())[0]
