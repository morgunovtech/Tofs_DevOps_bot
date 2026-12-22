import ast
import pathlib
import re
from types import SimpleNamespace

from aiogram.types import InlineKeyboardMarkup, Message
from conftest import FakeMessage, FakeState

from handlers import start
from handlers.filters import AdminFilter
from handlers.sites import parse_site_input
from handlers.start import rules_of_the_game
from services import runtime


def test_the_rules_say_when_the_bot_writes():
    assert "Пишу только если что-то сломалось" in rules_of_the_game()


def test_parse_site_input():
    assert parse_site_input("Example.COM") == ("https://example.com", None)
    assert parse_site_input("http://httpbin.org/get") == ("http://httpbin.org", None)
    assert parse_site_input("https://app.example.com:8443") == ("https://app.example.com:8443", None)
    assert parse_site_input("tcp://mail.example.com:25") == ("tcp://mail.example.com:25", None)
    assert parse_site_input("ping://10.0.0.1") == ("ping://10.0.0.1", None)
    assert parse_site_input("tcp://mail.example.com")[0] is None
    assert parse_site_input("not a domain")[0] is None
    assert parse_site_input("localhost")[0] is None          # web sites need a real domain
    assert parse_site_input("a" * 70 + ".com")[0] is None    # label too long


def _tg_message(uid: int | None, chat_id: int, chat_type: str = "private", **extra) -> Message:
    data = {"message_id": 1, "date": 0, "text": "/menu", "chat": {"id": chat_id, "type": chat_type}, **extra}
    if uid is not None:
        data["from"] = {"id": uid, "is_bot": False, "first_name": "T"}
    return Message.model_validate(data)


async def test_admin_filter(monkeypatch):
    monkeypatch.setattr(runtime, "_chat_id", "10")
    monkeypatch.setattr(runtime, "_user_id", "10")
    f = AdminFilter()
    assert await f(_tg_message(10, 10))
    assert not await f(_tg_message(11, 11))
    assert not await f(_tg_message(None, 10))
    assert not await f(_tg_message(10, -300, "group"))      # the admin, in somebody else's group
    assert not await f(_tg_message(10, 10, sender_chat={"id": -5, "type": "channel"}))


def test_one_word_for_being_alive():
    """«Отметка» meant nothing to the owner; «на связи / молчит» did. No
    user-facing string may bring the old word back."""
    old = re.compile(r"отметк|отмеча|отметил|отчитал", re.IGNORECASE)
    found = []
    for folder in ("handlers", "services", "reports", "web"):
        for path in pathlib.Path(folder).glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and old.search(node.value):
                    if not node.value.lstrip().startswith(("A ", "The ", "«")):   # docstrings are English
                        found.append(f"{path}:{node.lineno}")
    assert found == []


async def test_start_opens_the_main_screen_with_buttons_in_the_messages_only(bot, db):
    msg = FakeMessage("/start")
    msg.from_user, msg.chat = SimpleNamespace(id=777, is_bot=False), SimpleNamespace(id=777, type="private")
    await start.cmd_start(msg, FakeState())
    assert "Пока ни за чем не слежу" in msg.texts[-1]
    assert all(m is None or isinstance(m, InlineKeyboardMarkup) for m in msg.markups)
