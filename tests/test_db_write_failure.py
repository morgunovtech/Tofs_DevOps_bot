"""A database that refuses writes (full disk, «database is locked») must not
silence the monitoring: the verdict, the alert and the undelivered messages
live on in memory, and the owner hears that the database is in trouble."""

import asyncio
import contextlib
import logging
import os
import sqlite3
from datetime import UTC, datetime, timedelta

from aiohttp import web
from aiohttp.test_utils import TestServer
from botkit import delivery
from conftest import outbox_peek

from db import database
from monitors import base, host_checker
from monitors.base import gather_checks
from reports import scheduler
from services import health, heartbeats, notifier, settings
from services.notifier import Priority

_WRITES = ("INSERT", "UPDATE", "DELETE", "REPLACE")


class _RefusingWrites:
    """The shared connection as on a full volume: reads work, writes raise."""

    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    async def execute(self, sql, *args, **kwargs):
        if sql.lstrip().upper().startswith(_WRITES):
            raise sqlite3.OperationalError("database or disk is full")
        return await self._conn.execute(sql, *args, **kwargs)

    async def executemany(self, sql, *args, **kwargs):
        raise sqlite3.OperationalError("database or disk is full")


@contextlib.contextmanager
def _refusing_writes():
    real = database._conn
    database._conn = _RefusingWrites(real)
    try:
        yield
    finally:
        database._conn = real


async def _server(state: dict):
    async def handler(_):
        return web.Response(status=state["status"], text="<html>hi</html>", content_type="text/html")
    app = web.Application()
    app.router.add_get("/", handler)
    return TestServer(app)


async def _tick():
    scheduler._next_avail_check.clear()
    await scheduler.run_availability_checks()
    await scheduler.drain_alert_worker()


async def test_site_down_is_alerted_while_the_database_refuses_writes(bot, db):
    state = {"status": 500}
    async with await _server(state) as server:
        url = str(server.make_url("")).rstrip("/")
        await db.activate_or_create_site(url)
        with _refusing_writes():
            await _tick()
            assert bot.sent == []                                  # one failure is not an alert yet
            await _tick()
            alerts = [m for m in bot.sent if "не открывается" in m["text"]]
            assert len(alerts) == 1 and alerts[0]["silent"] is False
            await _tick()
            assert len([m for m in bot.sent if "не открывается" in m["text"]]) == 1   # said once
            state["status"] = 200
            await _tick()
            assert "снова открывается" not in bot.sent[-1]["text"]   # one good answer is not «up» yet
            await _tick()
            assert "снова открывается" in bot.sent[-1]["text"]


async def test_a_check_starts_without_writing(db):
    await db.get_or_create_site("https://a.test")
    with _refusing_writes():
        assert (await db.get_site_by_url("https://a.test"))["url"] == "https://a.test"


async def test_telegram_away_and_database_full_message_waits_in_memory(bot, db):
    bot.fail = True
    with _refusing_writes():
        assert await notifier.send("🔴 a.test не открывается", Priority.CRITICAL)
        assert bot.sent == []
        bot.fail = False
        await notifier.flush_outbox()
        await notifier.flush_outbox()
    assert len(bot.sent) == 1
    assert bot.sent[0]["text"].startswith("⏳ Задержалось с ") and "a.test не открывается" in bot.sent[0]["text"]


async def test_quiet_queue_refused_delivers_now_silently(bot, db, monkeypatch):
    monkeypatch.setattr(notifier, "in_quiet_hours", lambda hour=None: True)
    with _refusing_writes():
        assert await notifier.send("🟠 копия базы не сохранилась", Priority.NORMAL)
    assert bot.sent[-1]["text"] == "🟠 копия базы не сохранилась" and bot.sent[-1]["silent"] is True


async def test_outbox_row_is_not_sent_twice_when_its_delete_fails(bot, db, monkeypatch):
    monkeypatch.setattr(delivery, "FLUSH_PACE", 0)
    bot.fail = True
    await notifier.send("🔴 b.test не открывается", Priority.CRITICAL)      # an outbox row
    bot.fail = False
    with _refusing_writes():
        await notifier.flush_outbox()
        await notifier.flush_outbox()
    health.reset()                                                         # writes work again
    await notifier.flush_outbox()
    assert len(bot.sent) == 1 and await outbox_peek() == []


async def test_database_trouble_is_said_once_an_hour_then_once_fixed(bot, db, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(health, "_clock", lambda: now[0])
    with _refusing_writes():
        await scheduler.run_alive()
        await scheduler.run_alive()
    assert len(bot.sent) == 1 and bot.sent[0]["silent"] is False
    assert bot.sent[0]["text"].startswith("🔴 Не могу записать в базу: на диске с базой кончилось место")
    now[0] += health.DB_ALERT_EVERY_SEC + 1
    with _refusing_writes():
        await scheduler.run_alive()
    assert len(bot.sent) == 2                                              # an hour later, once more
    await scheduler.run_alive()                                            # works, but just failed
    assert len(bot.sent) == 2
    now[0] += health.FAILING_FOR_SEC + 1
    await scheduler.run_alive()
    assert bot.sent[-1]["text"].startswith("✅ База снова записывается")
    await scheduler.run_alive()
    assert len(bot.sent) == 3


async def test_database_volume_is_watched_and_escalates_to_ringing(bot, db, cfg, monkeypatch):
    db_dir = os.path.dirname(os.path.abspath(database.db_file()))
    usage = {"/": (6, 6.0, 100.0), db_dir: (86, 0.86, 1.0)}
    monkeypatch.setattr(host_checker, "disk_usage_pct", lambda path="/": usage[path])
    cfg(auto_cleanup=False)
    await scheduler.run_host_checks()
    assert bot.sent[-1]["text"].startswith("🟠 Диск с базой бота заполнен на 86%")
    assert bot.sent[-1]["silent"] is True
    usage[db_dir] = (97, 0.97, 1.0)
    await scheduler.run_host_checks()
    assert bot.sent[-1]["text"].startswith("🔴 Диск с базой бота заполнен на 97%")
    assert bot.sent[-1]["silent"] is False
    n = len(bot.sent)
    await scheduler.run_host_checks()
    assert len(bot.sent) == n


async def test_disk_level_is_remembered_when_the_flag_cannot_be_written(bot, db, cfg, monkeypatch):
    """The flag lives on the full volume: without memory 🔴 would ring every half hour."""
    db_dir = os.path.dirname(os.path.abspath(database.db_file()))
    usage = {"/": (6, 6.0, 100.0), db_dir: (97, 0.97, 1.0)}
    monkeypatch.setattr(host_checker, "disk_usage_pct", lambda path="/": usage[path])
    cfg(auto_cleanup=False)
    with _refusing_writes():
        await scheduler.run_host_checks()
        await scheduler.run_host_checks()
    assert len([m for m in bot.sent if "заполнен на 97%" in m["text"]]) == 1


def test_disk_percent_counts_like_df(monkeypatch):
    usage = type("U", (), {"total": 100, "used": 90, "free": 5})()       # 5 blocks reserved for root
    monkeypatch.setattr(host_checker.shutil, "disk_usage", lambda path: usage)
    assert host_checker.disk_usage_pct("/")[0] == 95                     # df: 90 / (90 + 5)


async def test_crashed_check_is_logged_with_the_site_and_the_traceback(caplog):
    async def check(url, **kwargs):
        if "bad" in url:
            raise ValueError("Invalid IPv6 URL")
        return url

    with caplog.at_level(logging.ERROR, logger="monitors.base"):
        out = await gather_checks(["https://ok.test", "https://bad.test/x?token=1"], check, "links")
    assert out == ["https://ok.test"]
    record = caplog.records[-1]
    assert "bad.test/x" in record.getMessage() and "token" not in record.getMessage()
    assert record.exc_info and record.exc_info[0] is ValueError


async def test_a_stale_pause_key_on_a_full_disk_does_not_silence_the_alert(bot, db):
    """«🔧 Я чиню» pressed yesterday, the pause long over, the key still in
    the database: its clean-up is a write, and a write that fails must not
    take the «site down» alert with it."""
    state = {"status": 500}
    async with await _server(state) as server:
        url = str(server.make_url("")).rstrip("/")
        site_id = await db.activate_or_create_site(url)
        await db.set_state(f"paused:{site_id}", (datetime.now(UTC) - timedelta(hours=20)).isoformat())
        with _refusing_writes():
            for _ in range(3):
                await _tick()
        alerts = [m for m in bot.sent if "не открывается" in m["text"]]
        assert len(alerts) == 1 and alerts[0]["silent"] is False
    assert health.db_failing()                                     # said as a database problem, not swallowed


async def test_heartbeat_silence_is_counted_while_the_database_refuses_writes(db):
    """silence_since remembers when it first saw a job — a write on a read path."""
    with _refusing_writes():
        since = await heartbeats.silence_since("nightly", None)
    assert datetime.now(UTC) - since < timedelta(minutes=1)


async def test_a_delivered_report_is_not_called_broken_when_its_mark_fails(bot, db, monkeypatch):
    """The morning report went out; only the last_run mark hit the full disk."""
    async def snapshot(report_type, extras):
        return "🌅 Доброе утро"
    monkeypatch.setattr(scheduler, "_status_snapshot", snapshot)
    monkeypatch.setattr(settings, "digest_full", lambda: True)
    with _refusing_writes():
        await scheduler.send_morning_report()                        # must not raise
    assert [m["text"] for m in bot.sent if m["text"].startswith("🌅")] == ["🌅 Доброе утро"]
    assert health.db_failing()


async def test_a_batch_of_checks_runs_at_most_a_handful_at_once():
    running, peak = [0], [0]

    async def check(url, **kwargs):
        running[0] += 1
        peak[0] = max(peak[0], running[0])
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        running[0] -= 1
        return url

    out = await gather_checks([f"https://s{i}.test" for i in range(50)], check, "availability")
    assert len(out) == 50 and peak[0] <= base.CHECKS_AT_ONCE
