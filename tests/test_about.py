"""«📖 Как я работаю», Telegram's ☰ menu, the row of buttons that is gone,
and what each connection gives — and who needs it."""

import pathlib

from aiogram.types import ReplyKeyboardRemove
from conftest import FakeCall, FakeMessage, FakeState, buttons

import handlers
from db.database import set_state
from handlers import about, bottom, commands
from services import integrations, runtime


def test_bottom_buttons_win_over_any_pending_input():
    """A tap on «🏠 Главная» while the bot waits for a site address must open
    the main screen, not be read as the address: its router goes first."""
    assert handlers.admin.sub_routers[0] is bottom.router


async def test_the_old_row_answers_and_goes_away(bot, db):
    """A phone may still show the row of 3.x: a tap works and takes it away."""
    state = FakeState()
    await state.set_state("SiteForm:url")
    msg = FakeMessage("🏠 Главная")
    await bottom.on_home(msg, state)
    assert state.state is None and isinstance(msg.markups[0], ReplyKeyboardRemove)
    assert "Пока ни за чем не слежу" in msg.texts[-1]                 # the main screen, input aborted
    msg = FakeMessage("❓ Значки")
    await bottom.on_help(msg, FakeState())
    assert isinstance(msg.markups[0], ReplyKeyboardRemove) and msg.texts[-1] == about.how_text()
    assert buttons(msg.reply_markup) == ["🔌 Что можно подключить", "🏠 Главная"]


async def test_the_row_is_taken_away_once_at_the_first_start(bot, db, monkeypatch):
    monkeypatch.setattr(runtime, "_chat_id", "777")
    await commands.take_old_keyboard_away(bot)
    assert bot.sent == []                                             # never had one
    await set_state(commands.BOTTOM_SHOWN, "1")
    await commands.take_old_keyboard_away(bot)
    await commands.take_old_keyboard_away(bot)
    [said] = bot.sent
    assert isinstance(said["reply_markup"], ReplyKeyboardRemove) and "☰ Меню" in said["text"] and said["silent"]


async def test_the_menu_button_has_two_doors_for_the_owner_alone(monkeypatch):
    calls = []

    class Tg:
        async def delete_my_commands(self):
            calls.append("deleted for everyone")

        async def set_my_commands(self, commands, scope):
            calls.append(([c.command for c in commands], scope.chat_id))

        async def set_chat_menu_button(self, menu_button):
            calls.append(menu_button.type)

    monkeypatch.setattr(runtime, "_chat_id", None)
    await commands.publish_commands(Tg())
    assert calls == ["deleted for everyone"]
    monkeypatch.setattr(runtime, "_chat_id", "777")
    await commands.publish_commands(Tg())
    assert calls[2:] == ["commands", (["menu", "how"], "777")]


def test_how_i_work_names_the_levels_the_sections_and_the_silences(cfg):
    """The one text the owner reads: when it writes, where things are, what the icons mean."""
    text = about.how_text()
    assert len(text) < 3500
    for section in ("📋 Дела", "🌐 Сайты", "🤖 Боты", "🖥 Машины", "💾 Копии", "📅 Сроки", "⚙️ Настройки"):
        assert f"\n{section} — " in text
    for icon in ("🔴 ", "🟠 ", "✅ ", "⚠️ ", "⏳ ", "🔧 ", "🔕 ", "ℹ️ "):
        assert icon in text.split("<b>Значки</b>")[1]
    for silence in ("🔕 Помолчать", "🔧 Я чиню", "🗓 Плановые работы", "👀 Не напоминать", "⏸ Не пересобирать сам"):
        assert silence in text
    # Plain words: the owner is not expected to know the jargon.
    for word in ("алерт", "дашборд", "mute", "дайджест", "noindex", "NS"):
        assert word not in text


async def test_connections_say_what_they_give_and_who_needs_them(bot, db, monkeypatch):
    text, kb = await about.modules_page()
    assert len(text) < 4096 and "всё необязательно" in text
    for _, m in about.MODULES:
        assert m.title in text and f"{m.gives[:1].upper()}{m.gives[1:]} → <i>{m.who}</i>." in text
    assert "⚡ Скорость" in buttons(kb) and "<b>⚡ Скорость у посетителей</b>\n" in text
    # The same list behind «➕ Подключить ещё» on «🔌 Подключения»: the way back and the wizards lead there.
    same, from_setup = await about.modules_page(from_setup=True)
    data = [b.callback_data for row in from_setup.inline_keyboard for b in row]
    assert same == text and data[-1] == "setup:check" and {"setup:bing", "hb_add", "setup:cf"} <= set(data)
    assert not any(d.startswith("about:go:") for d in data) and "about:go:setup:bing" in [b.callback_data for row in kb.inline_keyboard for b in row]

    monkeypatch.setattr(integrations, "crux_key", lambda: "AIza-test")
    call = FakeCall("about:modules")
    await about.cb_modules(call)
    text = call.message.texts[-1]
    assert "<b>⚡ Скорость у посетителей</b> ✅ подключено" in text
    assert "⚡ Скорость" not in buttons(call.message.reply_markup)    # nothing to connect there


def test_every_connect_button_leads_somewhere():
    source = pathlib.Path("handlers/setup.py").read_text() + pathlib.Path("handlers/heartbeats.py").read_text()
    for _, m in about.MODULES:
        callback = m.button[1]
        assert f'"{callback}"' in source or f'"{callback.rsplit(":", 1)[0]}:' in source, callback
