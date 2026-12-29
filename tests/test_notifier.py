from datetime import timedelta

import pytest
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from botkit.delivery import OUTBOX_MAX
from conftest import outbox_peek, peek_notifications, queue_notification

from handlers import setup
from services import maintenance, notifier, settings
from services.notifier import Priority


async def said_lately() -> tuple[int, int]:
    week = await notifier.lately(7)
    return week.said, week.asked


async def test_priorities_vs_mute(bot):
    assert await notifier.send("normal", Priority.NORMAL)
    assert bot.sent[-1]["silent"] is True
    assert await notifier.send("critical", Priority.CRITICAL)
    assert bot.sent[-1]["silent"] is False

    await notifier.set_mute(timedelta(hours=1))
    assert await notifier.is_muted()
    n = len(bot.sent)
    assert await notifier.send("queued", Priority.NORMAL)          # deferred, not lost
    assert await notifier.send("digest too", Priority.DIGEST)
    assert len(bot.sent) == n
    assert [r["text"] for r in await peek_notifications()] == ["queued", "digest too"]
    assert await notifier.send("rings", Priority.CRITICAL)         # bypasses mute
    assert bot.sent[-1]["text"] == "rings"
    await notifier.set_mute(None)


async def test_quiet_hours_defer_normal_but_not_digest(bot, monkeypatch):
    monkeypatch.setattr(notifier, "in_quiet_hours", lambda hour=None: True)
    n = len(bot.sent)
    assert await notifier.send("night alert", Priority.NORMAL)
    assert len(bot.sent) == n                                      # queued
    assert await notifier.send("morning report", Priority.DIGEST)
    assert bot.sent[-1]["text"] == "morning report"


async def test_paused_site_drops_even_critical(bot):
    await maintenance.pause_site(42, 30)
    n = len(bot.sent)
    assert not await notifier.send("down!", Priority.CRITICAL, site_id=42)
    assert len(bot.sent) == n
    assert await notifier.send("other site", Priority.CRITICAL, site_id=43)


async def test_flush_queue_keeps_undelivered_rows(bot, monkeypatch):
    for i in range(30):
        await queue_notification(f"alert {i} " + "x" * 300)     # ~9.3k chars → 3 messages
    calls = {"n": 0}
    original = bot.send_message

    async def flaky(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("telegram hiccup")
        return await original(*args, **kwargs)

    monkeypatch.setattr(bot, "send_message", flaky)
    await notifier.flush_queue()
    left = await peek_notifications()
    assert 0 < len(left) < 30                                     # first chunk delivered & deleted
    assert bot.sent[0]["text"].startswith("🌙 Накопилось")
    await notifier.flush_queue()                                  # second run delivers the rest
    assert await peek_notifications() == []


async def test_priority_follows_the_level(bot, monkeypatch):
    """🔴 rings, 🟠 is silent — and «будить только когда сайт лёг» turns a
    🔴 that is not a downed site into a silent one, as documented."""
    assert notifier.priority_for("critical") is Priority.CRITICAL
    assert notifier.priority_for("warning") is Priority.NORMAL and notifier.priority_for(None) is Priority.NORMAL
    await notifier.send("🔴 cert", notifier.priority_for("critical"))
    assert bot.sent[-1]["silent"] is False
    await notifier.send("🟠 cert", notifier.priority_for("warning"))
    assert bot.sent[-1]["silent"] is True
    monkeypatch.setattr(settings, "ring_only_down", lambda: True)
    await notifier.send("🔴 cert", notifier.priority_for("critical"))
    assert bot.sent[-1]["silent"] is True
    await notifier.send("🔴 down", Priority.CRITICAL, always_ring=True)
    assert bot.sent[-1]["silent"] is False


def test_in_quiet_hours_windows(monkeypatch):
    monkeypatch.setattr(settings, "quiet_hours", lambda: (23, 8))
    assert notifier.in_quiet_hours(hour=23) and notifier.in_quiet_hours(hour=3)
    assert not notifier.in_quiet_hours(hour=8) and not notifier.in_quiet_hours(hour=12)
    monkeypatch.setattr(settings, "quiet_hours", lambda: None)
    assert not notifier.in_quiet_hours(hour=3)


async def test_deferred_message_keeps_its_buttons(bot):
    """«Задача есть — нажми «Подключить»» arrived at night without the button."""
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔗 Подключить backup",
                                                                      callback_data="hb_how:backup")]])
    await notifier.set_mute(timedelta(hours=1))
    assert await notifier.send("plain one")
    assert await notifier.send("⚠️ Задача «backup»", reply_markup=kb)
    await notifier.set_mute(None)
    await notifier.flush_queue()
    [digest] = bot.sent                                             # a line of the digest like the rest…
    assert digest["text"].startswith("🌙 Накопилось") and "⚠️ Задача «backup»" in digest["text"]
    [[line]] = digest["reply_markup"].inline_keyboard
    assert line.text == "ℹ️ 2"
    assert await notifier.open_line(line.callback_data) is True     # …and whole, with its button, by «ℹ️ N»
    assert bot.sent[-1]["text"].startswith("🕒 ") and bot.sent[-1]["text"].endswith("⚠️ Задача «backup»")
    assert bot.sent[-1]["reply_markup"].inline_keyboard[0][0].callback_data == "hb_how:backup"
    assert await peek_notifications() == []


@pytest.mark.telegram_rejects
async def test_a_batch_telegram_rejects_does_not_jam_the_queue(bot):
    await queue_notification("<b>broken")          # FakeBot refuses it as Telegram would
    await notifier.flush_queue()
    assert await peek_notifications() == [] and "1. " in bot.sent[-1]["text"] and "broken" in bot.sent[-1]["text"]
    assert bot.sent[-1]["parse_mode"] is None        # a digest is plain text: no line can break it


async def test_a_message_telegram_did_not_take_comes_later(bot, monkeypatch):
    """No network or a 5xx: the message waits in the outbox and arrives with
    the time it should have come — a lost «сайт лёг» would never come back,
    the incident is already open. Silent ones still respect quiet hours."""
    bot.fail = True
    assert await notifier.send("🔴 a.test не открывается", Priority.CRITICAL)   # kept, so flags are set
    assert await notifier.send("🟠 b.test медленно", Priority.NORMAL)
    assert bot.sent == []
    await notifier.flush_outbox()                                   # still down: nothing lost
    assert len(await outbox_peek()) == 2

    bot.fail = False
    monkeypatch.setattr(notifier, "in_quiet_hours", lambda hour=None: True)
    await notifier.flush_outbox()
    assert bot.sent[-1]["text"].startswith("⏳ Задержалось с ") and "a.test не открывается" in bot.sent[-1]["text"]
    assert bot.sent[-1]["silent"] is False                          # 🔴 still rings
    assert len(bot.sent) == 1 and await outbox_peek() == []
    assert "b.test медленно" in (await peek_notifications())[-1]["text"]   # 🟠 waits for the morning


@pytest.mark.telegram_rejects
async def test_text_telegram_cannot_parse_still_arrives(bot):
    assert await notifier.send("🔴 <b>broken", Priority.CRITICAL)
    assert bot.sent[-1]["text"] == "🔴 broken" and await outbox_peek() == []
    assert bot.sent[-1]["parse_mode"] is None


async def test_outbox_keeps_only_the_newest(bot):
    bot.fail = True
    for i in range(OUTBOX_MAX + 5):
        await notifier.send(f"m{i}", Priority.CRITICAL)
    rows = await outbox_peek()
    assert len(rows) == OUTBOX_MAX and rows[0]["text"] == "m5"


# ── «Снова в порядке» goes into the message about the trouble ────────────────

async def test_the_end_of_a_silent_alert_is_written_into_it(bot):
    said = await notifier.send("🟠 disk is 88 % full\nClean it", opens="disk", details="🟠 disk is 88 % full, at length")
    n = len(bot.sent)
    assert await notifier.send("✅ disk is fine again", closes="disk")
    assert len(bot.sent) == n                                      # no message of its own
    edited = bot.edited[-1]
    assert edited["message_id"] == said.message_id
    assert edited["text"] == "✅ disk is fine again\n\nБыло:\n🟠 disk is 88 % full\nClean it"
    assert edited["reply_markup"] is None                          # nothing to do any more: only «🏠 Главная»
    # Said once: the next end has no message to go into.
    assert await notifier.send("✅ disk is fine again", closes="disk")
    assert len(bot.sent) == n + 1


async def test_the_end_of_a_ringing_alert_is_a_message(bot):
    await notifier.send("🟠 disk is 88 % full", opens="disk")
    await notifier.send("🔴 disk is 97 % full", Priority.CRITICAL, opens="disk")
    n = len(bot.sent)
    assert await notifier.send("✅ disk is fine again", closes="disk")
    assert bot.sent[-1]["text"] == "✅ disk is fine again" and len(bot.sent) == n + 1


async def test_the_end_is_a_message_when_the_alert_cannot_be_edited(bot, monkeypatch):
    await notifier.send("🟠 disk is 88 % full", opens="disk")

    async def gone(*args, **kwargs):
        raise RuntimeError("message to edit not found")

    monkeypatch.setattr(bot, "edit_message_text", gone)
    n = len(bot.sent)
    assert await notifier.send("✅ disk is fine again", closes="disk")
    assert bot.sent[-1]["text"] == "✅ disk is fine again" and len(bot.sent) == n + 1


async def test_the_end_of_a_queued_alert_is_queued_after_it(bot, monkeypatch):
    """The first alert was delivered, the second waits for the morning: the
    end belongs to the second, not to the message of the first."""
    await notifier.send("🟠 first", opens="disk")
    monkeypatch.setattr(notifier, "in_quiet_hours", lambda hour=None: True)
    n = len(bot.edited)
    await notifier.send("🟠 second", opens="disk")
    await notifier.send("✅ fine", closes="disk")
    assert len(bot.edited) == n
    assert [r["text"] for r in await peek_notifications()] == ["🟠 second", "✅ fine"]


async def test_the_end_of_an_incident_is_written_into_its_alert(bot, db):
    sid = await db.activate_or_create_site("https://a.test")
    inc, _ = await db.save_incident(sid, "ssl", "expires in 10 days", severity="warning")
    said = await notifier.send("🟠 a.test: certificate", site_id=sid, announces=inc)
    n = len(bot.sent)
    assert await notifier.send("✅ a.test: certificate renewed", site_id=sid, resolves=inc)
    assert len(bot.sent) == n and bot.edited[-1]["message_id"] == said.message_id


# ── How much the bot wrote by itself ─────────────────────────────────────────

async def test_what_the_bot_wrote_is_counted_and_what_asked_for_something(bot):
    await notifier.send("🟠 pay for the server")
    await notifier.send("🔴 the site is down", Priority.CRITICAL)
    await notifier.send("🟠 no mains there; it will come back by itself", asks=False)
    await notifier.send("✅ fine again")
    await notifier.send("📊 the week", Priority.DIGEST)             # a report is not an interruption
    await notifier.send("🟠 disk", opens="disk")
    await notifier.send("✅ disk", closes="disk")                   # an edit is not a message
    assert await said_lately() == (5, 3)


async def test_an_alert_said_after_a_pause_is_still_a_red_one(bot, db, monkeypatch):
    """Held while «🔧» was on, with «ring only when a site is down»: it asks for
    something, and its end is a message, not a silent edit."""
    await settings.set_ring_only_down(True)
    sid = await db.activate_or_create_site("https://a.test")
    inc, _ = await db.save_incident(sid, "ssl", "expired", severity="critical")
    monkeypatch.setattr(notifier.maintenance, "maintenance_now", lambda site_id=None: True)
    assert not await notifier.send("🔴 a.test: certificate", Priority.CRITICAL, site_id=sid, announces=inc)
    monkeypatch.setattr(notifier.maintenance, "maintenance_now", lambda site_id=None: False)
    await notifier.release_held()
    assert "certificate" in bot.sent[-1]["text"] and bot.sent[-1]["silent"]
    assert await said_lately() == (1, 1)
    n = len(bot.sent)
    await notifier.send("✅ a.test: certificate", site_id=sid, resolves=inc)
    assert len(bot.sent) == n + 1


async def test_a_test_ring_the_owner_asked_for_is_not_counted(bot, monkeypatch):
    monkeypatch.setattr(setup, "RING_DELAY_S", 0)
    await setup._ring_later()
    assert len(bot.sent) == 1 and await said_lately() == (0, 0)
