"""A 🟠 alert is short — the headline and what to do — and «ℹ️ Подробнее»
grows the same message to the full form kept when it was sent; a 🔴 stays
whole (~/BOT_PRINCIPLES.md §3)."""

import re
import sqlite3
from datetime import timedelta

from aiogram import Bot
from aiogram.methods import AnswerCallbackQuery
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from botkit.delivery import Brief, Letter, details_tag, headline
from conftest import FakeCall, buttons, full_text
from test_dispatcher import DP, MockedSession, _callback
from test_i18n import english_only, screen_english

from db import database
from handlers import alerts
from monitors.base import LinkCheck, LinksResult, SslInfo, SslResult
from reports import scheduler
from reports.formatter import format_links_report, format_ssl_alert
from services import notifier, runtime
from services.actions import explain_keyboard
from services.notifier import Priority
from utils import i18n


def _ssl(days: int, status: str) -> SslResult:
    return SslResult(url="https://ex.test", site_id=1, status=status, error=f"SSL expires in {days} days",
                     ssl_info=SslInfo("ex.test", "LE", "", "", days, "1"), incident_new=True, incident_id=5)


def test_an_orange_alert_has_a_short_form_and_a_red_one_has_none():
    warn = format_ssl_alert(_ssl(10, "warning"))
    assert isinstance(warn, Brief)
    assert warn.short.startswith("🟠 ex.test: сертификат истекает через 10 дн.\n\nЧто делать:\n• ")
    assert "Тех." not in warn.short and "<i>" not in warn.short           # the technical line waits
    assert "Что это обычно значит" in warn and "<i>" in warn and "Что делать:" in warn
    crit = format_ssl_alert(_ssl(2, "critical"))
    assert not isinstance(crit, Brief) and crit.startswith("🔴")


async def test_the_short_form_goes_out_and_details_open_it_in_place(bot, db):
    await scheduler._notify_transitions([_ssl(10, "warning")], format_ssl_alert, str, priority=scheduler._by_level)
    [msg] = bot.sent
    assert msg["silent"] is True
    full = format_ssl_alert(_ssl(10, "warning"))
    assert msg["text"] == full.short
    assert buttons(msg["reply_markup"]) == ["ℹ️ Подробнее"]                 # no «ℹ️ Что делать»: the steps are there
    assert await full_text(msg) == str(full)

    call = FakeCall(msg["reply_markup"].inline_keyboard[-1][0].callback_data)
    call.message.text, call.message.reply_markup = msg["text"], msg["reply_markup"]
    await alerts.cb_alert_more(call)
    assert call.message.texts == [str(full)] and call.message.markups == [None]


async def test_details_keep_the_other_buttons_and_the_red_alert_keeps_what_to_do(bot, db):
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔎 Поиск и ИИ", callback_data="seo_site:1")]])
    assert await notifier.send(Brief("🟠 a\nподробно", "🟠 a\n\nЧто делать:\n• шаг"), reply_markup=kb)
    msg = bot.sent[-1]
    assert buttons(msg["reply_markup"]) == ["🔎 Поиск и ИИ", "ℹ️ Подробнее"]   # what to do comes first
    call = FakeCall(msg["reply_markup"].inline_keyboard[-1][0].callback_data)
    call.message.text, call.message.reply_markup = msg["text"], msg["reply_markup"]
    await alerts.cb_alert_more(call)
    assert call.message.texts == ["🟠 a\nподробно"] and buttons(call.message.markups[0]) == ["🔎 Поиск и ИИ"]

    await scheduler._notify_transitions([_ssl(2, "critical")], format_ssl_alert, str, priority=scheduler._by_level)
    red = bot.sent[-1]
    assert red["text"].startswith("🔴") and buttons(red["reply_markup"]) == ["ℹ️ Что делать"]


async def test_a_short_alert_in_the_digest_opens_below_it(bot, db):
    await notifier.set_mute(timedelta(hours=1))
    assert await notifier.send(Brief("🟠 a\nполно", "🟠 a\n\nшаги"))
    assert await notifier.send("🟠 b", reply_markup=explain_keyboard(3))
    await notifier.set_mute(None)
    await notifier.flush_queue()
    [digest] = bot.sent
    assert "· 🟠 a\n2." in digest["text"] and "шаги" not in digest["text"]    # one line: the headline
    datas = [b.callback_data for row in digest["reply_markup"].inline_keyboard for b in row]
    assert buttons(digest["reply_markup"]) == ["ℹ️ 1", "ℹ️ 2"]
    call = FakeCall(datas[0])
    await alerts.cb_digest_line(call)
    assert call.message.texts == []                                      # below the digest, not over it
    assert re.fullmatch(r"🕒 \d\d:\d\d\n🟠 a\nполно", bot.sent[-1]["text"])
    await alerts.cb_digest_line(FakeCall(datas[1]))
    assert buttons(bot.sent[-1]["reply_markup"]) == buttons(explain_keyboard(3))       # its own buttons, as they were

    bot.fail = True
    call = FakeCall(datas[1])
    await alerts.cb_digest_line(call)
    assert "нажми ещё раз" in call.answers[0]
    call = FakeCall(datas[1][:-1] + ("0" if datas[1][-1] != "0" else "1"))    # another message has the number now
    await alerts.cb_digest_line(call)
    assert "Подробностей уже нет" in call.answers[0]


async def test_without_a_place_for_details_the_full_form_goes(bot, db, monkeypatch):
    async def refuse(text):
        raise sqlite3.OperationalError("database or disk is full")
    monkeypatch.setattr(database, "save_alert_details", refuse)
    assert await notifier.send(Brief("🟠 a\nполно", "🟠 a"), Priority.NORMAL)
    assert bot.sent[-1]["text"] == "🟠 a\nполно" and bot.sent[-1]["reply_markup"] is None


async def test_details_past_their_keeping_say_so(bot, db, monkeypatch):
    monkeypatch.setattr(database, "DETAILS_MAX", 2)
    ids = [await database.save_alert_details(f"t{i}") for i in range(3)]
    assert await database.get_alert_details(ids[0]) is None and await database.get_alert_details(ids[2]) == "t2"
    monkeypatch.setattr(runtime, "_chat_id", "777")
    monkeypatch.setattr(runtime, "_user_id", "777")
    session = MockedSession()
    tg = Bot(token="123456:TEST", session=session)
    await DP.feed_raw_update(tg, _callback(777, f"more:{ids[0]}:{details_tag('t0')}", 1))      # routed: no other handler takes it
    [answer] = [m for m in session.calls if isinstance(m, AnswerCallbackQuery)]
    assert answer.show_alert and "Подробностей уже нет" in answer.text


async def test_the_short_form_its_details_and_the_button_speak_english(bot, db):
    i18n.set_language("en")
    try:
        warn = format_ssl_alert(_ssl(10, "warning"))
        english_only(warn.short)
        assert await notifier.send(warn)
        msg = bot.sent[-1]
        screen_english(msg["text"], msg["reply_markup"])
        assert buttons(msg["reply_markup"]) == ["ℹ️ Details"]
        english_only(await full_text(msg))
        call = FakeCall("more:999:00000000")
        await alerts.cb_alert_more(call)
        english_only(call.answers[0])
    finally:
        i18n.set_language("ru")


async def test_a_button_from_before_a_restore_does_not_open_a_later_alert(bot, db):
    """A restored backup starts the ids again: the tag on the button tells the two apart."""
    details_id = await database.save_alert_details("🟠 b\nпозже")
    call = FakeCall(f"more:{details_id}:{details_tag('🟠 a\nраньше')}")
    await alerts.cb_alert_more(call)
    assert "Подробностей уже нет" in call.answers[0] and call.message.texts == []
    call = FakeCall(f"more:{details_id}:{details_tag('🟠 b\nпозже')}")
    await alerts.cb_alert_more(call)
    assert call.message.texts == ["🟠 b\nпозже"]


async def test_the_list_of_broken_links_is_behind_the_details():
    r = LinksResult(url="https://example.com", site_id=1, broken=[LinkCheck("https://example.com/gone", 404, False)])
    brief = format_links_report(r)
    assert "/gone" in str(brief) and "/gone" not in brief.short


def test_a_late_short_alert_keeps_its_headline_in_the_digest():
    assert headline(Letter("⏳ Задержалось с 03:12, отправляю сейчас:\n\n🟠 Диск 91 %\n\nшаги")) == "🟠 Диск 91 %"
