"""db/letters.py: what the shared delivery (botkit.delivery) keeps in this
database — and that the version before it still reads what is written."""

from datetime import timedelta
from types import SimpleNamespace

from aiogram.types import InlineKeyboardMarkup
from botkit.delivery import Letter
from botkit.testing import check_store
from conftest import FakeCall, peek_notifications, queue_notification

from db import migrations
from db.letters import Letters
from handlers import common
from services import notifier, runtime
from services.actions import explain_keyboard
from services.notifier import Priority

KEYBOARD = explain_keyboard(3).model_dump_json(exclude_none=True)


async def test_the_store_does_what_the_courier_relies_on(db):
    await check_store(Letters(), Letter("🟠 <b>a</b>", buttons=KEYBOARD))


async def test_a_row_of_the_previous_version_is_a_letter(bot):
    await queue_notification("🟠 a.test: <b>медленно</b>", KEYBOARD)
    await queue_notification("🟠 b.test")
    first, second = await Letters().quiet_peek()
    assert first.text == "🟠 a.test: <b>медленно</b>" and first.html and first.at and "inc_explain:3" in first.buttons
    assert second.buttons is None and second.priority is Priority.NORMAL


async def test_the_previous_version_reads_the_rows_of_this_one(bot, monkeypatch):
    """A rollback needs nothing of the database: the same schema, and to
    4.4.0 a row is its text and a keyboard."""
    assert len(migrations.MIGRATIONS) == 12
    await notifier.set_mute(timedelta(hours=1))
    await notifier.send("🟠 a", reply_markup=explain_keyboard(3), opens="disk")
    await notifier.send("🟠 b")
    rows = await peek_notifications()
    assert [r["text"] for r in rows] == ["🟠 a", "🟠 b"]
    kept = InlineKeyboardMarkup.model_validate_json(rows[0]["reply_markup"])
    assert kept.inline_keyboard == explain_keyboard(3).inline_keyboard
    assert InlineKeyboardMarkup.model_validate_json(rows[1]["reply_markup"] or '{"inline_keyboard": []}').inline_keyboard == []


async def test_a_page_sent_again_keeps_its_full_texts_once(bot, db):
    await notifier.set_mute(timedelta(hours=1))
    await notifier.send("🟠 a\nподробно")
    await notifier.set_mute(None)
    bot.fail = True
    for _ in range(3):
        await notifier.flush_queue()
    assert len(await db._all("SELECT id FROM alert_details")) == 1


async def test_a_restored_database_gets_full_texts_of_its_own(bot, db):
    """The numbers of its lines may be those of the old one, waiting for a page Telegram did not take."""
    await notifier.set_mute(timedelta(hours=1))
    await notifier.send("🟠 old\nold details")
    await notifier.set_mute(None)
    bot.fail = True
    await notifier.flush_queue()
    async with db._tx() as conn:
        await conn.execute("UPDATE pending_notifications SET text = replace(text, 'old', 'new')")
        await conn.execute("DELETE FROM alert_details")
    notifier.forget_incidents()
    bot.fail = False
    await notifier.flush_queue()
    [row] = await db._all("SELECT text FROM alert_details")
    assert "new details" in row["text"]


async def test_a_press_in_another_chat_is_not_about_the_alert(bot, monkeypatch):
    """The alerts go to a group: message 7 of the owner's private chat is another message 7."""
    counted = []

    async def reacted(message_id):
        counted.append(message_id)

    async def handler(event, data):
        return "handled"
    monkeypatch.setattr(common.notifier, "reacted", reacted)
    here = int(runtime.admin_chat_id())
    for chat in (here, here + 1):
        call = SimpleNamespace(data="x", message=SimpleNamespace(message_id=7, chat=SimpleNamespace(id=chat)))
        assert await common.CountPress()(handler, call, {}) == "handled"
    assert counted == [7]


async def test_a_press_under_an_alert_is_counted_and_home_is_not(bot):
    async def handler(event, data):
        return "handled"

    said = await notifier.send("🟠 a")
    await notifier.send("🟠 b")
    for data, reacted in ((notifier.HOME_NEW, 0), ("inc_explain:3:a", 1), ("inc_explain:3:a", 1)):
        call = FakeCall(data)
        call.message.message_id, call.message.chat.id = said.message_id, runtime.admin_chat_id()
        assert await common.CountPress()(handler, call, {}) == "handled"
        assert (await notifier.lately(7)).reacted == reacted
