"""A broken instrument cannot tell a visitor whether the site is down."""

from datetime import datetime

from monitors import availability
from reports import scheduler
from services import maintenance
from web import status_page


async def test_probe_failure_is_unknown_and_real_http_errors_still_open_incidents(bot, db, monkeypatch):
    async def broken(url, site, result):
        raise RuntimeError("synthetic fault")

    async def server_error(url, site, result):
        result.status, result.status_code, result.error = "error", 500, "HTTP 500"

    url = "https://shop.example.com"
    sid = await db.activate_or_create_site(url)
    monkeypatch.setattr(availability, "_probe_http", broken)
    for _ in range(2):
        r = await availability.check_availability(url)
        assert r.status == "unknown" and scheduler._tick_kind(r) == "cannot"
        await scheduler._note_cannot_check(r.url, sid, r.error)
    assert len(bot.sent) == 1
    assert not await db.get_active_incidents()
    assert (await db.get_uptime_stats(sid))["total_checks"] == 0
    monkeypatch.setattr(availability, "_probe_http", server_error)
    await availability.check_availability(url)
    assert (await availability.check_availability(url)).incident_new


async def test_public_measurement_windows(bot, db):
    assert status_page._status(await status_page.build_payload()) == "stale"
    sid = await db.activate_or_create_site("https://shop.example.com")
    assert (await status_page.status_json())["status"] == "stale"
    await db.save_check(sid, "availability", "unknown")
    row = (await status_page.build_payload())["sites"][0]
    assert all(row[k] is None for k in ("up24", "up7d", "up30d", "up90d"))
    assert await status_page.badge_pct(sid) == (True, None)
    await db.save_check(sid, "availability", "ok")
    conn = await db.get_db()
    await conn.execute("UPDATE checks SET checked_at = datetime('now','-8 days') WHERE status = 'ok'")
    await conn.commit()
    row = (await status_page.build_payload())["sites"][0]
    assert row["up7d"] is None and row["up30d"] == 100
    await db.save_check(sid, "availability", "error")
    await db.save_check(sid, "availability", "error")          # two in a row: an outage, not a blink
    assert (await status_page.build_payload())["sites"][0]["up24"] == 0


async def test_maintenance_only_counts_visible_sites(bot, db, monkeypatch):
    sid = await db.activate_or_create_site("https://shop.example.com")
    await db.save_check(sid, "availability", "ok")
    hidden = await db.activate_or_create_site("https://intranet.local")
    monkeypatch.setattr(maintenance, "now_local", lambda: datetime(2026, 12, 15, 12))
    monkeypatch.setattr(maintenance, "_windows", [])
    await maintenance.add_window(hidden, [], 660, 780)
    assert status_page._status(await status_page.build_payload()) == "up"
    await maintenance.add_window(None, [], 660, 780)
    assert status_page._status(await status_page.build_payload()) == "maintenance"
