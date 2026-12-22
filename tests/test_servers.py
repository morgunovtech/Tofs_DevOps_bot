"""🖥 Servers on the main screen, names the owner gives to hosts, payments
on the main screen."""

import json
import os
from datetime import UTC, datetime, timedelta

from aiohttp.test_utils import TestClient, TestServer
from conftest import FakeCall, FakeMessage, FakeState, buttons

from db.database import heartbeat_ping, set_name, set_state
from handlers import blocks, menu, overview, site_settings
from handlers import settings as settings_screen
from reports import scheduler
from services import billing, public_urls, sitestatus
from services import heartbeats as heartbeats_service
from services import settings as settings_service
from utils.urls import site_label
from web.webhook import create_app


async def _reporting(job: str, payload: dict):
    await settings_service.add_heartbeat_job(job, 60)
    await set_state(f"hb_added:{job}", (datetime.now(UTC) - timedelta(days=10)).isoformat())
    await heartbeat_ping(job)
    await heartbeats_service.save_status(job, heartbeats_service.parse_status(payload))


async def test_a_name_stands_for_the_host_everywhere(db):
    assert site_label("tcp://194.0.2.9:443") == "194.0.2.9:443"
    await set_name("194.0.2.9", "VPN")
    assert site_label("tcp://194.0.2.9:443") == "VPN:443"
    assert site_label("ping://194.0.2.9") == "ping VPN"
    await set_name("ex.test", "Сайт")
    assert site_label("https://ex.test/api") == "Сайт/api"
    await set_name("194.0.2.9", None)
    assert site_label("tcp://194.0.2.9:443") == "194.0.2.9:443"


async def test_the_name_form_on_the_site_settings(bot, db):
    sid = await db.activate_or_create_site("tcp://194.0.2.9:443")
    text, kb = await site_settings.sset_screen(await db.get_site(sid))
    assert f"snm:{sid}" in [b.callback_data for row in kb.inline_keyboard for b in row]
    state = FakeState()
    await site_settings.cb_site_name(FakeCall(f"snm:{sid}"), state)
    assert state.data["sset_site_id"] == sid
    msg = FakeMessage("<b>x</b>")
    await site_settings.msg_site_name(msg, state)
    assert "без &lt;" in msg.texts[-1] and site_label("tcp://194.0.2.9:443") == "194.0.2.9:443"
    msg = FakeMessage("  VPN   на  justhost ")
    await site_settings.msg_site_name(msg, state)
    assert site_label("tcp://194.0.2.9:443") == "VPN на justhost:443"
    text, _ = await site_settings.sset_screen(await db.get_site(sid))
    assert "Название «VPN на justhost» — вместо адреса 194.0.2.9" in text
    await site_settings.cb_site_name(FakeCall(f"snm:{sid}"), state)
    await site_settings.msg_site_name(FakeMessage("-"), state)
    assert site_label("tcp://194.0.2.9:443") == "194.0.2.9:443"


async def test_ports_and_the_report_of_one_host_are_one_server(bot, db):
    """The VPN box: two port checks and the report of its collector are one
    machine, not three — and not a site."""
    web_id = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(web_id, "avail", status="ok", ms=90, error=None)
    for port in (443, 2053):
        sid = await db.activate_or_create_site(f"tcp://194.0.2.9:{port}")
        await sitestatus.update(sid, "avail", status="ok", ms=1, error=None)
    await _reporting("vpn", {"title": "🛡 VPN", "kind": "server", "host": "194.0.2.9", "items": [
        {"name": "xray", "level": "ok", "text": "работает"},
        {"name": "Диск", "level": "warning", "text": "88 %"}]})
    await _reporting("zima", {"title": "🖥 Zima", "kind": "server", "items": [
        {"name": f"Проверка {n}", "level": "ok", "text": "ок"} for n in range(13)]})
    header, kb = await menu.build_main_menu()
    assert header.startswith("🟠 Нужно от тебя: 1") and "\n1. 🟠 VPN: Диск — 88 %\n" in header
    assert "\n✅ Сайты · 1 открывается\n" in header and "\n🟠 Машины · требует внимания: 1\n" in header
    assert "\n✅ Боты · пока нет\n" in header and "🖥 Машины" in buttons(kb)

    await set_name("194.0.2.9", "VPN justhost")
    call = FakeCall("blk:servers")
    await blocks.cb_machines(call)
    page = call.message.texts[-1]
    assert "🟠 <b>VPN justhost</b> — порты 443, 2053 открыты" in page and "✅ <b>Zima</b> — 13 проверок в порядке" in page
    data = [b.callback_data for row in call.message.reply_markup.inline_keyboard for b in row]
    assert data[:2] == ["ent:j:vpn", "ent:j:zima"]
    call = FakeCall("ent:j:vpn")
    await blocks.cb_entity(call)
    data = [b.callback_data for row in call.message.reply_markup.inline_keyboard for b in row]
    assert "blk:seen:vpn" in data and sum(d.startswith("check_site:") for d in data) == 2
    assert "\n    🟠 Диск — 88 %\n" in call.message.texts[-1]


async def test_a_port_down_is_said_on_its_server_line(bot, db):
    up = await db.activate_or_create_site("tcp://198.51.100.7:443")
    await sitestatus.update(up, "avail", status="ok", ms=1, error=None)
    down = await db.activate_or_create_site("tcp://198.51.100.7:2053")
    await sitestatus.update(down, "avail", status="down", ms=None, error="connection refused")
    header, _ = await menu.build_main_menu()
    assert "\n1. 🔴 198.51.100.7:2053 — " in header and "\n🔴 Машины · требует внимания: 1\n" in header
    assert "Сайты ·" not in header
    line = next(x for x in (await blocks.machines_page())[0].split("\n") if x.startswith("🔴"))
    assert line.startswith("🔴 <b>198.51.100.7</b> — 2053: ") and line.endswith("порт 443 открыт")


async def test_payments_are_on_the_main_screen(bot, db):
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "avail", status="ok", ms=90, error=None)
    header, kb = await menu.build_main_menu()
    assert header.endswith("✅ Сроки · пока нет") and "📅 Сроки" in buttons(kb)
    await billing.add("VPN", "500 ₽", billing.today() + timedelta(days=3), 1, 1, None)
    await billing.add("Proton", "€4", billing.today() + timedelta(days=40), 1, 1, None)
    header, _ = await menu.build_main_menu()
    assert header.startswith("🟠 Нужно от тебя: 1") and "\n1. 🟠 VPN — " in header and "500 ₽" in header
    text, _ = await blocks.ends_page()
    assert text.index("<b>VPN</b>") < text.index("<b>Proton</b>") and "🟠 " in text and "✅ " in text


async def test_the_railway_host_is_a_server(bot, db, cfg, monkeypatch):
    cfg(on_railway=True)
    monkeypatch.setattr("services.runtime.db_on_persistent_disk", lambda: True)
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "avail", status="ok", ms=90, error=None)
    header, _ = await menu.build_main_menu()
    assert "\n⏳ Машины · жду первой проверки\n" in header
    assert "<b>Railway</b> — " in (await blocks.machines_page())[0]
    call = FakeCall("ent:r")
    await blocks.cb_entity(call)
    card = call.message.texts[-1]
    assert "<b>Снаружи</b> — адрес держит Railway" in card and "<b>Копия</b> — первая — сегодня ночью" in card
    await set_state("disk_alerted", "critical")
    header, _ = await menu.build_main_menu()
    assert header.startswith("🔴 Нужно от тебя: 1") and "\n1. 🔴 Диск этого бота — почти заполнен\n" in header


async def test_a_server_takes_the_copy_without_secrets(bot, db, cfg, tmp_path):
    """Zima takes the copy every night by its address; the bot remembers
    when, and the Sunday file in the chat is not needed then."""
    cfg(db_path=str(tmp_path / "bot.db"))
    await set_state("secret:heartbeat", "x" * 32)
    async with TestClient(TestServer(create_app())) as c:
        assert (await c.get("/api/backup/wrong")).status == 403
        assert await scheduler.pulled_at() is None
        r = await c.get("/" + public_urls.backup_url().split("/", 3)[3])
        assert r.status == 200 and r.headers["Cache-Control"] == "no-store"
        body = await r.read()
    assert body.startswith(b"SQLite format 3") and b"x" * 32 not in body
    assert await scheduler.pulled_at() is not None
    assert not [n for n in os.listdir(scheduler._backups_dir()) if n.startswith("pull-")]   # nothing left
    await scheduler.send_db_backup_to_telegram()
    assert not [m for m in bot.sent if "document" in m]


async def test_the_backup_line_knows_the_server(db, monkeypatch):
    monkeypatch.setattr(overview, "backup_info", lambda: ("bot-1.db", datetime.now(UTC) - timedelta(hours=2)))
    assert (await overview.backup_state())[0] == "✅" and "сервер" not in (await overview.backup_state())[1]
    await set_state("backup_pulled_at", (datetime.now(UTC) - timedelta(hours=1)).isoformat())
    icon, words, line = await overview.backup_state()
    assert icon == "✅" and "сервер забрал в" in words and "не присылаю, пока он забирает" in line
    await set_state("backup_pulled_at", (datetime.now(UTC) - timedelta(hours=40)).isoformat())
    icon, words, line = await overview.backup_state()
    assert icon == "🟠" and words.startswith("сервер не забирает с") and "backup.sh" in line


async def test_the_copy_address_is_shown_in_the_private_chat_only(db):
    assert public_urls.backup_url() in await settings_screen.backup_text(private=True)
    assert "/api/backup/" not in await settings_screen.backup_text(private=False)


async def test_a_server_holding_back_its_mark_is_its_red_line_not_silence(bot, db):
    """zima-server sends heartbeat: false while its report has a 🔴: the
    server line names that line, the headline counts the report's problems,
    and «молчит» stays for a server with no report at all."""
    await settings_service.add_heartbeat_job("zima", 60)
    await set_state("hb_added:zima", (datetime.now(UTC) - timedelta(days=10)).isoformat())
    conn = await db.get_db()
    await conn.execute("INSERT INTO heartbeats (job, last_ping) VALUES ('zima', datetime('now', '-5 hours'))")
    await conn.commit()
    await heartbeats_service.save_status("zima", heartbeats_service.parse_status({
        "title": "🖥 Zima", "kind": "server", "heartbeat": False, "items": [
            {"name": "RAID", "level": "ok", "text": "оба диска в строю"},
            {"name": "Time Machine Nastya", "level": "critical", "text": "копии нет 49 дн."},
            {"name": "Диск", "level": "warning", "text": "88 %"}]}))
    header, _ = await menu.build_main_menu()
    assert ("1. 🔴 Zima: Time Machine Nastya — копии нет 49 дн.\n2. 🟠 Zima: Диск — 88 %\n") in header
    assert header.startswith("🔴 Нужно от тебя: 2") and "молчит" not in header
    assert "\n🔴 Копии · требует внимания: 1\n" in header              # a copy is a copy, wherever it is reported
    assert "🔴 <b>Zima</b> — Time Machine Nastya: копии нет 49 дн." in (await blocks.machines_page())[0]
    call = FakeCall("blk:seen:zima")
    await blocks.cb_seen(call)
    assert "✅ RAID — оба диска в строю" in call.message.texts[-1]
    # No report for the interval either: now it is silence, and its old lines say nothing.
    status = json.loads(await db.get_state("hb_status:zima"))
    await set_state("hb_status:zima", json.dumps(
        {**status, "at": (datetime.now(UTC) - timedelta(hours=3)).isoformat()}))
    header, _ = await menu.build_main_menu()
    assert "🟠 Zima — молчит 3 ч" in header and "Time Machine" not in header
    assert header.startswith("🟠 Нужно от тебя: 1")


async def test_a_failing_port_counts_next_to_a_report_without_its_mark(bot, db):
    """An hourly report that comes without its mark is 🟠 on its own; a port
    of its host that is down makes the server 🔴, and the headline says so."""
    await _reporting("vps", {"title": "VPS", "host": "198.51.100.9", "items": [
        {"name": "xray", "level": "ok", "text": "работает"}]})
    conn = await db.get_db()
    await conn.execute("UPDATE heartbeats SET last_ping = datetime('now', '-5 hours') WHERE job = 'vps'")
    await conn.commit()
    up = await db.activate_or_create_site("tcp://198.51.100.9:443")
    await sitestatus.update(up, "avail", status="ok", ms=1, error=None)
    header, _ = await menu.build_main_menu()
    assert header.startswith("🟠 Нужно от тебя: 1")
    down = await db.activate_or_create_site("tcp://198.51.100.9:2053")
    await sitestatus.update(down, "avail", status="down", ms=None, error="connection refused")
    header, _ = await menu.build_main_menu()
    assert header.startswith("🔴 Нужно от тебя: 2")
