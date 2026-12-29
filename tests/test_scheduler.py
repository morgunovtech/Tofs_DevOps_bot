"""Scheduler jobs run end-to-end against a local HTTP server and the test
DB — the paths tests of pure functions cannot reach."""

import ast
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from aiohttp import web
from aiohttp.test_utils import TestServer

from db.database import get_active_incidents, get_state, save_incident, set_state
from monitors import host_checker
from monitors.base import AvailabilityResult, SslInfo, SslResult
from reports import scheduler
from services import gsc, heartbeats, integrations, settings, sitestatus, updates
from utils.clock import now_local
from utils.text import fmt_duration


async def _site_server(status: int = 200):
    async def handler(_):
        return web.Response(status=status, text="<html>hello</html>", content_type="text/html")
    app = web.Application()
    app.router.add_get("/", handler)
    return TestServer(app)


async def test_availability_job_alerts_and_recovers(bot, db):
    async with await _site_server(500) as server:
        url = str(server.make_url("")).rstrip("/")
        sid = await db.activate_or_create_site(url)
        await db.update_site_settings(sid, fail_threshold=1)
        scheduler._next_avail_check.clear()
        await scheduler.run_availability_checks()
        await scheduler.drain_alert_worker()
        assert bot.sent and "не открывается" in bot.sent[-1]["text"] and bot.sent[-1]["silent"] is False
        labels = [b.text for row in bot.sent[-1]["reply_markup"].inline_keyboard for b in row]
        assert "ℹ️ Что делать" in labels and "🔧 Я чиню, час тишины" in labels
        assert bot.sent[-1]["reply_markup"] is not None
        # Not due again within the interval → no second alert.
        n = len(bot.sent)
        await scheduler.run_availability_checks()
        await scheduler.drain_alert_worker()
        assert len(bot.sent) == n
    async with await _site_server(200) as server2:
        # Same URL cannot be reused (port changes), so simulate recovery on a new site.
        url2 = str(server2.make_url("")).rstrip("/")
        sid2 = await db.activate_or_create_site(url2)
        await save_incident(sid2, "availability", "Site down: HTTP 500", "critical")
        for _ in range(2):                          # up after two planned successes
            scheduler._next_avail_check.clear()
            await scheduler.run_availability_checks()
            await scheduler.drain_alert_worker()
        assert "снова открывается" in bot.sent[-1]["text"]


async def test_slow_streak_opens_performance_incident(bot, db):
    r = type("R", (), {})()
    r.site_id, r.url, r.response_time_ms, r.ok = 1, "https://slow.test", 5000, True
    await db.get_or_create_site("https://slow.test")
    scheduler._slow_streak.clear()
    scheduler._fast_streak.clear()
    for _ in range(scheduler.SLOW_RESPONSE_STREAK):
        await scheduler._track_slow(r, slow_ms=3000)
    assert any("медленно" in m["text"] for m in bot.sent)
    assert len([i for i in await get_active_incidents() if i["check_type"] == "performance"]) == 1
    r.response_time_ms = 2900                       # not slow, not clearly fast either
    await scheduler._track_slow(r, slow_ms=3000)
    r.response_time_ms = 100
    for _ in range(2):
        await scheduler._track_slow(r, slow_ms=3000)
        assert bot.over == []                       # closes after three clearly fast answers
    await scheduler._track_slow(r, slow_ms=3000)
    assert "снова открывается за 0.10 с" in bot.over[-1]
    assert not [i for i in await get_active_incidents() if i["check_type"] == "performance"]


async def test_a_slow_site_is_looked_at_again_after_the_alert(bot, db, monkeypatch):
    jobs = []
    monkeypatch.setattr(scheduler, "_scheduler",
                        type("S", (), {"add_job": lambda self, *a, **kw: jobs.append((a[0], kw))})())
    r = type("R", (), {})()
    r.site_id, r.url, r.response_time_ms, r.ok = await db.get_or_create_site("https://slow.test"), "https://slow.test", 5000, True
    scheduler.forget_slow_streak(r.site_id)
    for _ in range(scheduler.SLOW_RESPONSE_STREAK):
        await scheduler._track_slow(r, slow_ms=3000)
    [(job, how)] = jobs
    assert job is scheduler._followup_slow and how["args"][2] == len(bot.sent)      # its message


async def test_escalation_respects_ack(bot, db, cfg):
    cfg(escalation_repeat_min=1)
    sid = await db.get_or_create_site("https://down.test")
    inc_id, _ = await save_incident(sid, "availability", "Site down", "critical")
    conn = await db.get_db()
    await conn.execute("UPDATE incidents SET created_at = datetime('now', '-10 minutes') WHERE id = ?",
                       (inc_id,))
    await conn.commit()
    await scheduler.run_escalation_watch()
    assert "лежит уже" in bot.sent[-1]["text"] and "Я чиню" in bot.sent[-1]["text"]
    n = len(bot.sent)
    await scheduler.run_escalation_watch()                 # within repeat window
    assert len(bot.sent) == n
    await set_state(f"escalated:{inc_id}", (datetime.now(UTC) - timedelta(hours=1)).isoformat())
    await set_state(f"ack:{inc_id}", (datetime.now(UTC) + timedelta(hours=1)).isoformat())
    await scheduler.run_escalation_watch()                 # acknowledged → silent
    assert len(bot.sent) == n


async def test_heartbeat_watch_and_recovery_flag(bot, db, monkeypatch):
    await settings.add_heartbeat_job("backup", 60)
    await set_state("hb_added:backup", (datetime.now(UTC) - timedelta(hours=2)).isoformat())   # added 2 h ago
    await scheduler.run_heartbeat_watch()
    # Never marked = not connected: no «крон упал», and both ways out are one tap.
    assert bot.sent[-1]["text"].startswith("⚠️ «backup» так и не выходит на связь") and await get_state("hb_alerted:backup")
    assert "крон" not in bot.sent[-1]["text"]
    buttons = [b.callback_data for row in bot.sent[-1]["reply_markup"].inline_keyboard for b in row]
    assert buttons == ["hb_how:backup", "hb_rm:backup"]
    await db.heartbeat_ping("backup")
    await scheduler.run_heartbeat_watch()
    assert await get_state("hb_alerted:backup") is None
    await settings.remove_heartbeat_job("backup")


async def test_reports_do_not_crash_on_empty_and_populated_db(bot, db, cfg, tmp_path, monkeypatch):
    cfg(db_path=str(tmp_path / "bot.db"))   # backups go next to the DB — keep them out of the repo

    async def no_checks(urls, manage=True):
        return []                                     # a report must not need the network to render
    for name in ("check_all", "check_all_ssl", "check_all_domains"):
        monkeypatch.setattr(scheduler, name, no_checks)
    await scheduler.send_morning_report()
    await scheduler.send_evening_report()                  # nothing new → nothing
    assert bot.sent == []
    await settings.set_digest_full(True)
    await scheduler.send_morning_report()
    assert "Доброе утро" in bot.sent[-1]["text"]
    sid = await db.get_or_create_site("https://ex.test")
    await db.save_check(sid, "availability", "ok", response_time_ms=100)
    await save_incident(sid, "links", "2 broken links")
    await scheduler.send_evening_report()
    assert "Вечер" in bot.sent[-1]["text"]
    await scheduler.send_weekly_report()
    texts = [m.get("text", "") for m in bot.sent]
    assert any("Итоги недели" in t and "за месяц" in t for t in texts)
    assert not any("<pre>" in t for t in texts)
    assert any(m.get("document") is not None for m in bot.sent)   # DB copy sent


async def test_ssl_alert_rings_only_at_the_critical_level(bot, db, monkeypatch):
    """The icon in the text and the way it arrives must agree: 🔴 rings,
    🟠 is silent. A certificate that renewed by itself is not a message."""
    sid = await db.activate_or_create_site("https://ex.test")

    async def fake(urls, manage=True):
        return [result]

    monkeypatch.setattr(scheduler, "check_all_ssl", fake)
    result = SslResult(url="https://ex.test", site_id=sid, status="warning", error="SSL expires in 10 days",
                       ssl_info=SslInfo("ex.test", "LE", "", "", 10, "1"), incident_new=True, incident_id=1)
    await scheduler.run_ssl_checks()
    assert bot.sent[-1]["text"].startswith("🟠 ex.test") and bot.sent[-1]["silent"] is True
    result = SslResult(url="https://ex.test", site_id=sid, status="critical", error="SSL expires in 1 days!",
                       ssl_info=SslInfo("ex.test", "LE", "", "", 1, "1"), incident_new=True, incident_id=1)
    await scheduler.run_ssl_checks()
    assert bot.sent[-1]["text"].startswith("🔴 ex.test") and bot.sent[-1]["silent"] is False
    n = len(bot.sent)
    result = SslResult(url="https://ex.test", site_id=sid, ssl_info=SslInfo("ex.test", "LE", "", "", 80, "2"),
                       renewed=True)
    await scheduler.run_ssl_checks()
    assert len(bot.sent) == n                                        # normal operation: silence


async def test_index_checks_write_the_snapshot_and_alert_on_change(bot, db, monkeypatch):
    sid = await db.activate_or_create_site("https://ex.test")
    answer = {"verdict": "PASS", "coverage": "Submitted and indexed", "last_crawl": "2026-09-20T10:00:00Z"}

    async def inspect(url):
        return answer

    monkeypatch.setattr(gsc, "available", lambda: True)
    monkeypatch.setattr(gsc, "inspect_url", inspect)
    n = len(bot.sent)
    await scheduler.run_index_checks()
    google = (await sitestatus.get(sid)).get("google")
    assert google["verdict"] == "PASS" and google["at"] and len(bot.sent) == n    # first PASS: nothing to say
    answer = {"verdict": "FAIL", "coverage": "Crawled - currently not indexed", "last_crawl": None}
    await scheduler.run_index_checks()
    assert bot.sent[-1]["text"].startswith("🔴 Google убрал ex.test из поиска") and bot.sent[-1]["silent"] is False
    assert "«🔎 Поиск и ИИ»" in bot.sent[-1]["text"]
    assert (await sitestatus.get(sid))["google"]["verdict"] == "FAIL"
    n = len(bot.sent)
    await scheduler.run_index_checks()                               # same state → no repeat
    assert len(bot.sent) == n


async def test_local_network_note_is_said_once_per_episode(bot, db):
    sid = await db.activate_or_create_site("https://ext.test")
    scheduler._ext_ok_noted.clear()
    await scheduler._note_local_network_problem("https://ext.test", sid, 2, 3)
    n = len(bot.sent)
    text = bot.sent[-1]["text"]
    assert text.startswith("🟠") and "не открылся с моего сервера, но открывается с 2 из 3 внешних серверов" in text
    assert "в том же регионе" in text and "у всех остальных" not in text and bot.sent[-1]["silent"] is True
    await scheduler._note_local_network_problem("https://ext.test", sid, 2, 3)
    assert len(bot.sent) == n
    up = AvailabilityResult(url="https://ext.test", site_id=sid, status="ok", response_time_ms=120)
    await scheduler._site_is_up(up, 3000)                            # the site opens from here again
    assert bot.over == ["✅ ext.test снова открывается и с моего сервера."] and len(bot.sent) == n
    await scheduler._site_is_up(up, 3000)                            # said once; an ordinary OK is silent
    assert len(bot.sent) == n and len(bot.over) == 1
    await scheduler._note_local_network_problem("https://ext.test", sid)
    assert len(bot.sent) == n + 1 and "открывается с внешних серверов" in bot.sent[-1]["text"]


async def test_host_checks_disk_thresholds(bot, db, cfg, monkeypatch):
    monkeypatch.setattr(host_checker, "disk_usage_pct", lambda path="/": (96, 38.4, 40.0))
    cfg(auto_cleanup=False)
    await scheduler.run_host_checks()
    assert "заполнен на 96%" in bot.sent[-1]["text"] and bot.sent[-1]["silent"] is False
    assert bot.sent[-1]["text"].startswith("🔴")                    # ≥95% rings, and looks like it
    n = len(bot.sent)
    await scheduler.run_host_checks()                      # already alerted
    assert len(bot.sent) == n
    monkeypatch.setattr(host_checker, "disk_usage_pct", lambda path="/": (40, 16.0, 40.0))
    await scheduler.run_host_checks()
    assert "в норме" in bot.sent[-1]["text"]


def test_setup_scheduler_registers_jobs(db):
    sched = scheduler.setup_scheduler()
    ids = {j.id for j in sched.get_jobs()}
    assert {"availability_checks", "ssl_checks", "domain_checks", "seo_checks", "links_checks",
            "dns_checks", "deep_checks", "heartbeat_watch", "escalation_watch", "quiet_flush",
            "retention", "db_backup", "morning_report", "evening_report", "weekly_report",
            "alive", "outbox_flush", "card_pictures", "card_pictures_soon", "mail_checks", "mail_checks_soon",
            "security_checks", "security_checks_soon", "visitor_checks", "visitor_checks_soon"} <= ids
    scheduler.reschedule_all()   # works on a not-yet-started scheduler too


async def test_every_scheduled_job_has_a_title(bot, db, cfg):
    """A job that keeps failing, or could not be scheduled, is told to the
    owner by its title; one without a title would be told by its id. The ids
    are read off the file: every job() of setup_scheduler and every one-off
    add_job() with a plain id (the «followup:…» and «catchup:…» ones are
    built at run time and answer for another job or for the log)."""
    tree = ast.parse(Path(scheduler.__file__).read_text(encoding="utf-8"))
    ids, computed = set(), []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
        if name == "job" and len(node.args) >= 3:
            if isinstance(node.args[2], ast.Constant) and isinstance(node.args[2].value, str):
                ids.add(node.args[2].value)
            else:
                computed.append(node.lineno)
        if name == "add_job":
            ids |= {kw.value.value for kw in node.keywords
                    if kw.arg == "id" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str)}
    assert computed == [] and len(ids) > 40
    assert sorted(ids - set(scheduler._JOB_TITLES)) == []        # a job without a title
    assert sorted(set(scheduler._JOB_TITLES) - ids) == []        # a title of a job that is gone
    cfg(on_railway=True)
    assert {j.id for j in scheduler.setup_scheduler().get_jobs()} <= set(scheduler._JOB_TITLES)
    # A schedule that could not be set is named the same way after the start.
    scheduler._failed_jobs[:] = ["visitor_checks", "deploy_lag"]
    await scheduler.catch_up_after_restart()
    assert bot.sent[0]["text"].startswith(
        "⚠️ Не смог запустить по расписанию: скорость у посетителей, проверка «влито, но не выложено».")


async def test_morning_digest_says_each_thing_once(bot, db, monkeypatch):
    """A search finding that is an open incident is not repeated in the
    «🔎 Поиск и ИИ» line; a clean week is one phrase; a task is a line of
    its own under the sites, and one that never marked brings its buttons."""
    a = await db.activate_or_create_site("https://a.test")
    b = await db.activate_or_create_site("https://b.test")
    for sid in (a, b):
        await db.save_check(sid, "availability", "ok", response_time_ms=100)
    await db.save_check(a, "seo", "warning", details="2 проблемы")
    await save_incident(a, "seo", "2 помехи в поиске, напр.: Нет карты сайта (sitemap.xml)", "warning")
    await db.save_check(b, "seo", "ok")
    await settings.add_heartbeat_job("backup", 1440)
    extras = await scheduler._morning_extras([], await get_active_incidents())
    text = "\n".join(extras)
    assert "За неделю" not in text                                  # no outage: nothing to say
    assert "Поиск и ИИ" not in text                                 # a.test is in «Открытых проблем»
    assert "backup" not in text                                     # under the sites, not in the tail
    assert (await scheduler._watch_lines(morning=True))[0] == ("⏳ backup — пока не выходит на связь (жду раз в сутки)", True)
    await set_state("hb_alerted:backup", "1")                       # the watch has said «never marked»
    assert (await scheduler._watch_lines(morning=True))[0] == (
        "⚠️ backup — так и не выходит на связь: подключи или удали, кнопки ниже", False)

    for _ in range(2):          # two in a row: an outage, not a blink
        await db.save_check(b, "availability", "error", details="Timeout (15s)")
    await db.save_check(b, "seo", "error", details="site unreachable, audit skipped")
    text = "\n".join(await scheduler._morning_extras([], await get_active_incidents()))
    assert "📈 За неделю:\n• b.test — недоступен" in text and "\n• остальные — без сбоев" in text
    assert "🔎 Поиск и ИИ: b.test ⚠️" in text and "a.test" not in text.split("Поиск и ИИ")[1]

    async def snapshot(report_type, extras):
        return "🌅 Доброе утро"

    monkeypatch.setattr(scheduler, "_status_snapshot", snapshot)
    await settings.set_digest_full(True)
    # The short digest names the missing watchdog on Mondays only — and its
    # button comes with the line, never under a digest that does not say it.
    monkeypatch.setattr(scheduler, "now_local", lambda: datetime(2026, 11, 9, 9, 0, tzinfo=UTC))   # a Monday
    await scheduler.send_morning_report()
    buttons = [btn.callback_data for row in bot.sent[-1]["reply_markup"].inline_keyboard for btn in row]
    assert buttons == ["menu_incidents:a", "hb_how:backup", "hb_rm:backup", "onb:watchdog"]   # problems first; no watchdog: its button stays
    assert (await scheduler._watch_lines(morning=True, short=True))[-1][0].startswith("🛡 Внешнего сторожа нет")
    await db.heartbeat_ping("backup")
    # «1 дн назад» alone read like trouble: the expected rhythm says it is on time.
    assert (await scheduler._watch_lines(morning=True))[0] == (
        "✅ backup — на связи, только что (выходит на связь раз в сутки)", True)
    await scheduler.send_morning_report()
    assert [b.callback_data for row in bot.sent[-1]["reply_markup"].inline_keyboard for b in row] == ["menu_incidents:a", "onb:watchdog"]
    monkeypatch.setattr(scheduler, "now_local", lambda: datetime(2026, 11, 10, 9, 0, tzinfo=UTC))  # a Tuesday
    assert not any(line.startswith("🛡") for line, _ in await scheduler._watch_lines(morning=True, short=True))
    # The view with every site says it every day, and its button comes with the line.
    assert any(line.startswith("🛡") for line, _ in await scheduler._watch_lines(morning=True))
    await scheduler.send_morning_report()
    assert [b.callback_data for row in bot.sent[-1]["reply_markup"].inline_keyboard for b in row] == ["menu_incidents:a", "onb:watchdog"]
    await settings.set_digest_full(False)
    await settings.remove_heartbeat_job("backup")


async def test_watchdog_on_watch_is_seen_and_a_deaf_one_is_said_once(bot, db, monkeypatch):
    """«If the bot dies, will anyone know?» — the digest answers it: ✅ while
    the watchdog takes the marks; a blip stays ✅, a quarter of an hour of
    refusals is 🟠 and half an hour one alert; the recovery is said once."""
    assert (await scheduler._watch_lines(morning=True))[-1][0].startswith("🛡 Внешнего сторожа нет")
    assert await scheduler._watch_lines(morning=False) == []        # the evening report does not nag
    await scheduler.run_self_heartbeat()                            # nothing to ping, nothing stored
    assert await get_state("watchdog") is None

    await integrations.set_value("self_heartbeat_url", "https://hc-ping.com/abc")
    answer = [None]

    async def ping(url):
        return answer[0]
    monkeypatch.setattr(heartbeats, "ping_watchdog", ping)
    assert (await heartbeats.watchdog()).icon == "⏳"
    await scheduler.run_self_heartbeat()
    assert (await scheduler._watch_lines(morning=False))[-1] == (
        "✅ Сторож healthchecks.io — на связи: если я упаду, он сообщит", True)

    async def failing_for(minutes):
        rec = json.loads(await get_state("watchdog"))
        rec["fail_since"] = (datetime.now(UTC) - timedelta(minutes=minutes)).isoformat()
        await set_state("watchdog", json.dumps(rec))

    answer[0] = "check не найден"
    n = len(bot.sent)
    await scheduler.run_self_heartbeat()
    assert (await heartbeats.watchdog()).icon == "✅"                # one refused mark is a blip
    await failing_for(20)
    line, fine = (await scheduler._watch_lines(morning=False))[-1]
    assert line == ("🟠 Сторож healthchecks.io — не на связи 20 мин (check не найден): "
                    "если я упаду, никто не узнает") and not fine
    await scheduler.run_self_heartbeat()
    assert len(bot.sent) == n                                       # not yet worth a message
    await failing_for(35)
    await scheduler.run_self_heartbeat()
    assert len(bot.sent) == n + 1
    assert bot.sent[-1]["text"].startswith("🟠 Сторож healthchecks.io не на связи уже 35 мин: check не найден")
    await scheduler.run_self_heartbeat()
    assert len(bot.sent) == n + 1                                   # said once
    answer[0] = None
    await scheduler.run_self_heartbeat()
    assert "снова на связи" in bot.over[-1] and not await get_state("watchdog_alerted")
    await scheduler.run_self_heartbeat()
    assert len(bot.sent) == n + 1
    await integrations.set_value("self_heartbeat_url", None)


async def test_watchdog_ping_reads_the_answer_not_just_the_code(db):
    """healthchecks.io answers a check that does not exist with HTTP 200 and
    «OK (not found)» — that is not a mark taken."""
    async def handler(request):
        if request.path == "/gone":
            return web.Response(text="OK (not found)")
        if request.path == "/broken":
            return web.Response(status=503, text="nope")
        return web.Response(text="OK")
    app = web.Application()
    app.router.add_get("/{tail:.*}", handler)
    async with TestServer(app) as server:
        ok_url = str(server.make_url("/ok"))
        assert await heartbeats.ping_watchdog(ok_url) is None
        assert await heartbeats.ping_watchdog(str(server.make_url("/gone"))) == "check не найден — удалён или ссылка скопирована не целиком"
        assert await heartbeats.ping_watchdog(str(server.make_url("/broken"))) == "отвечает ошибкой 503"
    assert await heartbeats.ping_watchdog(ok_url) == "не удаётся подключиться — сеть или DNS"   # server gone


async def test_a_long_absence_is_said_and_the_missed_morning_comes_late(bot, db, monkeypatch):
    """While the bot was gone its silence meant nothing: after a restart
    past a redeploy's minute or two it says when it was gone, and a morning
    report that fell into the gap comes late."""
    sched = scheduler.setup_scheduler()
    monkeypatch.setattr(scheduler, "_scheduler", sched)
    await scheduler.catch_up_after_restart()                         # first run ever: nothing to say
    assert sched.get_job("downtime_note") is None and await get_state("alive_at")

    await set_state("alive_at", (datetime.now(UTC) - timedelta(minutes=3)).isoformat())
    await scheduler.catch_up_after_restart()                         # a redeploy
    assert sched.get_job("downtime_note") is None

    now = now_local()
    monkeypatch.setattr(settings, "morning_hour", lambda: now.hour)
    gone = datetime.now(UTC) - timedelta(minutes=now.minute + 90)    # before this hour's «morning»
    await set_state("alive_at", gone.isoformat())
    await scheduler.catch_up_after_restart()
    job = sched.get_job("downtime_note")
    assert job is not None
    assert (sched.get_job("catchup:morning_report") is not None) == (now.hour < scheduler.LATE_MORNING_UNTIL)

    async with await _site_server(200) as server:
        await db.activate_or_create_site(str(server.make_url("")).rstrip("/"))
        await scheduler._report_downtime(*job.args)
    text = bot.sent[-1]["text"]
    assert text.startswith(f"⏸ Меня не было {fmt_duration(now.minute + 90)} (")
    assert "не следил за сайтами" in text and "✅ Сейчас всё работает: 1 из 1." in text and bot.sent[-1]["silent"]

    async def snapshot(report_type, extras):
        return report_type
    monkeypatch.setattr(scheduler, "_status_snapshot", snapshot)
    await settings.set_digest_full(True)
    await scheduler.send_morning_report(late=True)
    assert bot.sent[-1]["text"] == "morning_late"


async def test_an_update_reruns_the_seo_audit_soon(bot, db, cfg, monkeypatch):
    """A new build that fixes a check should not leave yesterday's findings
    until 07:30: the start after an update queues one SEO audit."""
    assert await updates.report_startup_changes() is False          # first boot: nothing to compare
    assert await updates.report_startup_changes() is False          # same build
    snap = json.loads(await get_state("deps:snapshot"))
    snap["commit"] = "c370117c0c25"
    await set_state("deps:snapshot", json.dumps(snap))
    cfg(app_commit="a03ef0ccbc5c")
    sched = scheduler.setup_scheduler()
    monkeypatch.setattr(scheduler, "_scheduler", sched)
    if await updates.report_startup_changes():
        scheduler.rerun_seo_after_update()
    job = sched.get_job("seo_after_update")
    assert job is not None and job.func is scheduler.run_seo_checks
