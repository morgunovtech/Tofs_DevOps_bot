"""💳 Оплаты: a hosting without an API blocked the owner's VPS for
non-payment (December 2026) and the alert said only «не отвечает». The
ladder of reminders, the renewal by the server's own checks, the cause in
the outage alert, the chat form, and the Sunday copy."""

import json
import sqlite3
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import AnswerCallbackQuery
from conftest import FakeCall, FakeMessage, FakeState, buttons

from db.database import get_active_incidents, save_check, save_incident, shareable_copy
from db.database import get_db as db_conn
from handlers import billing as screens
from handlers import settings as settings_screen
from monitors.base import AvailabilityResult
from monitors.ladder import step_to_say
from reports import scheduler
from reports.formatter import format_availability_alert
from services import billing, causes, notifier, settings
from utils.clock import local_tz

VPN = ["tcp://194.58.40.90:443", "tcp://194.58.40.90:2053"]


def _at(day: date, hour: int = 12) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=local_tz())


async def _vpn(db, due: date, checks=VPN, panel="https://my.justhost.asia/") -> billing.Service:
    ids = [await db.activate_or_create_site(url) for url in checks]
    s = await billing.add("justhost VPN", "¥62.60", due, due.day, 1, panel)
    s.checks = list(checks)
    await billing.save(s)
    return s, ids


async def _up(ids, at: datetime | None = None):
    """«Answers» — now, or recorded at `at` (a check of the day after)."""
    for sid in ids:
        await save_check(sid, "availability", "ok")
    if at:
        conn = await db_conn()
        await conn.execute("UPDATE checks SET checked_at = ?", (at.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S"),))
        await conn.commit()


class StaleCall(FakeCall):
    """A tap that waited in Telegram's queue while the bot was down."""

    async def answer(self, text=None, show_alert=False):
        raise TelegramBadRequest(method=AnswerCallbackQuery(callback_query_id="1"),
                                 message="Bad Request: query is too old and response timeout expired")


async def _down(ids):
    for sid in ids:
        await save_check(sid, "availability", "error", details="Connection refused")
        await save_incident(sid, "availability", "Site down: Connection refused", "critical")


# ── Dates ────────────────────────────────────────────────────────────────────

def test_dates_the_owner_types():
    today = date(2026, 12, 7)
    assert billing.parse_due("06.01.2027", today) == (date(2027, 1, 6), 6)
    assert billing.parse_due("2027-01-06", today) == (date(2027, 1, 6), 6)
    assert billing.parse_due("6.1", today) == (date(2027, 1, 6), 6)          # past this year → next year
    assert billing.parse_due("6", today) == (date(2027, 1, 6), 6)            # the 6th is past → next month
    assert billing.parse_due("7", today) == (date(2026, 12, 7), 7)           # today counts
    assert billing.parse_due("31", date(2027, 2, 1)) == (date(2027, 2, 28), 31)    # the 31st again in March
    for bad in ("", "завтра", "32", "31.02.2027", "06.12.2026", "06.01.2029", "1.2.3.4"):
        assert billing.parse_due(bad, today) is None, bad


def test_a_period_keeps_the_day_of_the_month():
    assert billing.shift(date(2027, 1, 6), 6, 1) == date(2027, 2, 6)
    assert billing.shift(date(2026, 12, 6), 6, 1) == date(2027, 1, 6)
    assert billing.shift(date(2027, 1, 31), 31, 1) == date(2027, 2, 28)
    assert billing.shift(date(2027, 2, 28), 31, 1) == date(2027, 3, 31)       # back to the 31st
    assert billing.shift(date(2027, 1, 6), 6, 12) == date(2028, 1, 6)


def test_the_sum_and_the_panel():
    assert billing.parse_amount("  ¥62.60 ") == "¥62.60"
    assert billing.parse_amount("сколько-то") is None and billing.parse_amount("9" * 30) is None
    assert billing.valid_panel("https://my.justhost.asia/") == "https://my.justhost.asia/"
    for bad in ("http://my.justhost.asia/", "my.justhost.asia", "https://", "https://a b"):
        assert billing.valid_panel(bad) is None, bad


# ── The ladder ───────────────────────────────────────────────────────────────

def test_the_ladder_says_each_step_once():
    assert step_to_say(30, None, [0, 3]) is None
    assert step_to_say(3, None, [0, 3]) == 3
    assert step_to_say(1, 3, [0, 3]) is None
    assert step_to_say(0, 3, [0, 3]) == 0
    assert step_to_say(-4, 0, [0, 3]) is None
    assert step_to_say(2, None, [0, 3]) == 3          # added two days before: the nearest step, once


async def test_three_days_before_quietly_the_day_itself_rings(bot, db):
    due = date(2027, 1, 6)
    s, _ = await _vpn(db, due)
    await billing.run(_at(due - timedelta(days=7)))
    await billing.run(_at(due - timedelta(days=4)))
    assert bot.sent == []
    await billing.run(_at(due - timedelta(days=3), hour=settings.morning_hour() - 1))
    assert bot.sent == []                                     # not before the morning report
    await billing.run(_at(due - timedelta(days=3)))
    first = bot.sent[-1]
    assert first["text"].startswith("🟠 justhost VPN: через 3 дн., 6 янв, спишется ¥62.60") and first["silent"]
    assert buttons(first["reply_markup"]) == ["↗️ my.justhost.asia", "✅ Оплачено", "🔕 Не напоминать"]
    assert first["reply_markup"].inline_keyboard[0][0].url == "https://my.justhost.asia/"
    await billing.run(_at(due - timedelta(days=2)))
    await billing.run(_at(due - timedelta(days=3), hour=23))
    assert len(bot.sent) == 1                                 # once per step
    await billing.run(_at(due))
    day = bot.sent[-1]
    assert day["text"].startswith("🔴 justhost VPN: сегодня спишется ¥62.60") and day["silent"] is False
    assert "заблокирует сервер" in day["text"] and len(bot.sent) == 2
    await billing.run(_at(due, hour=20))
    assert len(bot.sent) == 2
    assert (await billing.get(s.id)).said == 0


async def test_only_a_prepaid_server_rings_on_the_day(bot, db):
    """No checks are tied: nothing goes dark when the charge fails, so one
    quiet message is all — on the day too, when it was added that late."""
    due = date(2027, 1, 6)
    s = await billing.add("Mail", "$5", due, due.day, 1, None)
    await billing.run(_at(due - timedelta(days=3)))
    await billing.run(_at(due))
    await billing.run(_at(due + timedelta(days=2)))
    [only] = bot.sent
    assert only["text"].startswith("🟠 Mail: через 3 дн.") and only["silent"]
    assert billing.icon(await billing.get(s.id), due) == "🟠"
    await billing.add("Late", "$6", due, due.day, 1, None)
    await billing.run(_at(due))
    assert bot.sent[-1]["text"].startswith("🟠 Late: сегодня спишется $6") and bot.sent[-1]["silent"]


# ── The renewal ──────────────────────────────────────────────────────────────

async def test_the_day_after_the_charge_a_live_server_means_paid(bot, db):
    due = date(2027, 1, 6)
    s, ids = await _vpn(db, due)
    s.said = 0
    await billing.save(s)
    await _up(ids, _at(due))
    await billing.run(_at(due))                                    # the day itself: not yet
    assert (await billing.get(s.id)).due == "2027-01-06"
    await billing.run(_at(due + timedelta(days=1)))                # a verdict from the charge day: not yet either
    assert (await billing.get(s.id)).due == "2027-01-06"
    await _up(ids, _at(due + timedelta(days=1), hour=0))
    await billing.run(_at(due + timedelta(days=1)))
    moved = await billing.get(s.id)
    assert moved.due == "2027-02-06" and moved.said is None
    assert len(bot.sent) == 1 and bot.sent[-1]["text"] == ("✅ justhost VPN: списание 6 янв прошло, сервер отвечает — считаю, что оплачено. "
                                    "Следующее — 6 фев 2027, ¥62.60.")
    await billing.run(_at(due + timedelta(days=1), hour=20))
    assert len(bot.sent) == 1                                      # one line


async def test_a_dark_server_or_none_tied_keeps_the_date(bot, db):
    due = date(2027, 1, 6)
    s, ids = await _vpn(db, due)
    await _up(ids[:1])
    await _down(ids[1:])
    await billing.run(_at(due + timedelta(days=2)))
    assert (await billing.get(s.id)).due == "2027-01-06"           # one port is down: not renewed
    await billing.set_quiet(s.name, True)                          # reminders off: the cause is still to be named
    await billing.run(_at(due + timedelta(days=2)))
    assert (await billing.get(s.id)).due == "2027-01-06"
    bare = await billing.add("VPS без проверок", "$5", due, due.day, 1, None)
    await billing.run(_at(due + timedelta(days=2)))
    assert (await billing.get(bare.id)).due == "2027-01-06"        # nothing to tell by


async def test_paid_while_a_reminder_was_on_its_way_keeps_the_new_date(bot, db, monkeypatch):
    """The hourly run read the row, Telegram took its time with the 🟠 —
    and «✅ Оплачено» on an older reminder landed meanwhile: the run must
    not write its older copy back over the new date."""
    due = billing.today() + timedelta(days=3)
    s = await billing.add("VPS", "$5", due, due.day, 1, None)
    other = await billing.add("VPS 2", "$6", due, due.day, 1, None)
    send = notifier.send

    async def slow(text, *args, **kwargs):
        await billing.mark_paid(s)
        return await send(text, *args, **kwargs)
    monkeypatch.setattr(notifier, "send", slow)
    await billing.run(_at(billing.today()))
    paid, said = await billing.get(s.id), await billing.get(other.id)
    assert paid.due == billing.shift(due, due.day, 1).isoformat() and paid.said is None
    assert (said.due, said.said) == (due.isoformat(), 3)        # the step is still noted for the one it was said for
    assert len(bot.sent) == 2


async def test_paid_by_the_owner_moves_past_today(db):
    s = await billing.add("VPS", "$5", date(2027, 1, 6), 6, 1, None)
    assert (await billing.mark_paid(s, date(2027, 1, 2))).due == "2027-02-06"
    end = await billing.add("VPS", "$5", *billing.parse_due("31", date(2027, 2, 1)), 1, None)
    assert (await billing.mark_paid(end, date(2027, 2, 1))).due == "2027-03-31"
    s = await billing.add("VPS", "$5", date(2027, 1, 6), 6, 1, None)
    assert (await billing.mark_paid(s, date(2027, 3, 10))).due == "2027-04-06"


# ── The cause in the outage alert ────────────────────────────────────────────

async def test_the_cause_only_once_the_date_has_come_and_the_whole_server_is_down(bot, db):
    today = billing.today()
    s, ids = await _vpn(db, today + timedelta(days=1))
    await _down(ids)
    since = datetime.now(UTC) - timedelta(minutes=5)
    assert await billing.unpaid_line(VPN[0], since) is None        # the date has not come
    s.due = today.isoformat()
    await billing.save(s)
    words = await billing.unpaid_line(VPN[0], since)
    assert words.startswith("💳 Похоже на блокировку за неоплату:") and "«justhost VPN»" in words
    assert "¥62.60" in words and '<a href="https://my.justhost.asia/">my.justhost.asia</a>' in words
    assert await causes.likely(VPN[0], since) == words             # Cloudflare is not connected
    assert await billing.unpaid_line("tcp://10.0.0.9:22", since) is None   # not tied to it

    s.due = (today - timedelta(days=3)).isoformat()
    await billing.save(s)
    assert await billing.unpaid_line(VPN[1], since) is not None    # past the date — still the cause
    await save_check(ids[1], "availability", "ok")                 # the other port answers after the fall
    await db.resolve_incident(ids[1], "availability")
    assert await billing.unpaid_line(VPN[0], since) is None        # not the whole server: not the bill


async def test_a_lone_tied_check_not_yet_rechecked_does_not_hide_the_cause(bot, db):
    """The checks of one interval are spread over its minutes: the other
    port's last «ok» from before the fall says nothing about now."""
    s, ids = await _vpn(db, billing.today())
    await _up(ids[1:])
    assert await billing.unpaid_line(VPN[0], datetime.now(UTC) + timedelta(minutes=1)) is not None


async def test_the_alert_says_it_on_a_line_of_its_own(bot, db):
    s, ids = await _vpn(db, billing.today(), panel=None)
    await _down(ids)
    r = AvailabilityResult(url=VPN[0], site_id=ids[0], status="error", error="Connection refused")
    text = format_availability_alert(r, False, nearby=await causes.likely(VPN[0], None))
    assert text.startswith("🔴 194.58.40.90:443 не отвечает")
    assert "\n💳 Похоже на блокировку за неоплату:" in text
    assert "Проверь баланс." in text                               # no panel — no link


# ── The chat ─────────────────────────────────────────────────────────────────

async def test_the_form_from_name_to_the_checks(bot, db):
    await db.activate_or_create_site(VPN[0])
    await billing.set_quiet("justhost VPN", True)      # an old answer about a payment removed since
    state = FakeState()
    call = FakeCall("bill:add")
    await screens.cb_add(call, state)
    assert "Как назвать?" in call.message.texts[-1]
    for handler, raw in ((screens.msg_name, "justhost VPN"), (screens.msg_amount, "¥62.60")):
        await handler(FakeMessage(raw), state)
    bad = FakeMessage("вчера")
    await screens.msg_due(bad, state)
    assert bad.texts[-1].startswith("Не понял дату")
    msg = FakeMessage((billing.today() + timedelta(days=30)).strftime("%d.%m.%Y"))
    await screens.msg_due(msg, state)
    assert buttons(msg.reply_markup)[:4] == ["каждый месяц", "раз в 3 месяца", "раз в полгода", "раз в год"]
    await screens.cb_period(FakeCall("billf:per:1"), state)
    wrong = FakeMessage("http://my.justhost.asia")
    await screens.msg_panel(wrong, state)
    assert wrong.texts[-1].startswith("Нужен адрес")
    done = FakeMessage("https://my.justhost.asia/")
    await screens.msg_panel(done, state)
    assert state.state is None and done.texts[-1].startswith("✅ Записал «justhost VPN».")
    assert await billing.quiet() == set()
    assert buttons(done.reply_markup) == ["194.58.40.90:443", "Готово"]

    (s,) = await billing.services()
    assert (s.name, s.amount, s.months, s.panel) == ("justhost VPN", "¥62.60", 1, "https://my.justhost.asia/")
    site_id = done.reply_markup.inline_keyboard[0][0].callback_data.split(":")[3]
    call = FakeCall(f"bill:tog:{s.id}:{site_id}")
    await screens.cb_toggle(call)
    assert (await billing.get(s.id)).checks == [VPN[0]] and buttons(call.message.reply_markup)[0] == "✅ 194.58.40.90:443"

    call = FakeCall(f"bill:show:{s.id}")
    await screens.cb_show(call)
    text = call.message.texts[-1]
    assert "через 30 дн." in text and "¥62.60, каждый месяц" in text and "Проверки этого сервера: 194.58.40.90:443" in text
    assert buttons(call.message.reply_markup)[0] == "↗️ my.justhost.asia"


async def test_paid_from_the_reminder_answers_in_its_place(bot, db):
    s = await billing.add("VPS", "$5", billing.today() + timedelta(days=3), 6, 1, None)
    old = billing.reminder_kb(s).inline_keyboard[0][-1].callback_data
    call = FakeCall(old)
    await screens.cb_paid(call)
    moved = await billing.get(s.id)
    assert moved.due_date > billing.today() + timedelta(days=3)
    assert call.message.texts[-1].startswith("✅ VPS: записал оплату. Следующее списание —")
    await screens.cb_paid(FakeCall(old))                           # the same reminder again — or an old one
    assert (await billing.get(s.id)).due == moved.due              # does not skip the next charge
    call = FakeCall(billing.paid_cb(moved))
    await screens.cb_paid(call)
    assert call.message.texts[-1].startswith("💳 VPS")             # from the card — the card
    assert (await billing.get(s.id)).due_date > moved.due_date


async def test_a_tap_queued_while_the_bot_was_down_changes_nothing(bot, db):
    s, ids = await _vpn(db, date(2027, 1, 6))
    for data, handler in ((billing.paid_cb(s, ":a"), screens.cb_paid), (f"bill:rm:{s.id}", screens.cb_rm),
                          (f"bill:tog:{s.id}:{ids[0]}", screens.cb_toggle)):
        call = StaleCall(data)
        await handler(call)
        assert call.message.texts[-1].startswith("⌛ Это нажатие пришло")
    kept = await billing.get(s.id)
    assert (kept.due, kept.checks) == ("2027-01-06", VPN)
    state = FakeState(bill_name="VPS", bill_amount="$5", bill_due="2027-01-06", bill_day=6, bill_months=1)
    await state.set_state(screens.BillingForm.panel)
    await screens.cb_skip_panel(StaleCall("billf:skip"), state)
    assert len(await billing.services()) == 1


async def test_the_group_alert_keeps_the_bill_after_the_rebuild_line(bot, db, monkeypatch):
    third = "tcp://194.58.40.90:22"
    s, ids = await _vpn(db, billing.today(), checks=[*VPN, third])
    await _down(ids)
    monkeypatch.setattr(scheduler, "deploy_hook_for", lambda url: True)

    async def rebuild(url, site_id, incident_id):
        return "🤖 Пересобираю"

    monkeypatch.setattr(scheduler.automation, "auto_redeploy", rebuild)
    fresh = [SimpleNamespace(incident_id=inc["id"], url=inc["url"], site_id=inc["site_id"])
             for inc in await get_active_incidents()]
    assert await scheduler._group_down([], fresh, None)
    assert "💳 Похоже на блокировку за неоплату" in bot.sent[0]["text"]
    assert "🤖" in bot.edited[-1]["text"] and "💳 Похоже на блокировку за неоплату" in bot.edited[-1]["text"]


async def test_removal_asks_first_and_settings_show_the_nearest(bot, db):
    s = await billing.add("justhost VPN", "¥62.60", date(2027, 1, 6), 6, 1, None)
    assert "💳 Оплаты — justhost VPN — 6 янв" in await settings_screen.hub_text()
    call = FakeCall(f"bill:del:{s.id}")
    await screens.cb_del(call)
    assert call.message.texts[-1].startswith("🗑 Убрать «justhost VPN»?") and await billing.get(s.id)
    await screens.cb_rm(FakeCall(f"bill:rm:{s.id}"))
    assert await billing.get(s.id) is None
    assert "💳 Оплаты — нет" in await settings_screen.hub_text()
    gone = FakeCall(f"bill:show:{s.id}")
    await screens.cb_show(gone)
    assert gone.answers == ["Такой записи больше нет"]


async def test_the_sunday_copy_keeps_the_services(db, tmp_path):
    await billing.add("justhost VPN", "¥62.60", date(2027, 1, 6), 6, 1, "https://my.justhost.asia/")
    dest = str(tmp_path / "share.db")
    await shareable_copy(dest)
    con = sqlite3.connect(dest)
    try:
        (raw,) = con.execute("SELECT value FROM bot_state WHERE key = 'billing:1'").fetchone()
    finally:
        con.close()
    assert json.loads(raw)["due"] == "2027-01-06"
