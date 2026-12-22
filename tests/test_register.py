"""📄 Список из GitHub: the payments list kept as a file in the owner's
repository. The address forms, the format and its skipped entries, every
rule of bringing «billing:<n>» in line with the file, a read that failed,
the two groups of the screen, the card of an entry of the file, the chat
steps, the Sunday copy — and the token and the file's text staying out of
the log. GitHub is a local server here."""

import asyncio
import json
import logging
import sqlite3
from datetime import date, datetime, timedelta

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import AnswerCallbackQuery
from aiohttp import web
from aiohttp.test_utils import TestServer
from conftest import FakeCall, FakeMessage, FakeState, buttons

from db.database import activate_or_create_site, get_state, set_state, shareable_copy
from handlers import billing as screens
from handlers import settings as settings_screen
from reports import scheduler
from services import billing, integrations, register
from services.register import Unreadable
from utils import validate
from utils.clock import local_tz, stamp
from utils.text import parse_iso_utc

NOW = date(2026, 12, 11)
ADDR = "someone/notes:money/payments.toml"
TOKEN = "github_pat_" + "Z9" * 20
VPN = ["tcp://194.58.40.90:443", "tcp://194.58.40.90:2053"]
GOOD = """
# Everything I pay for.
[[subscription]]
name = "Example VPS"
amount = "€5.00"
period = "month"
next_charge = 2027-01-06
panel = "https://panel.example.com/billing"
remind = true
note = "the VPN lives here"

[[subscription]]
name = "Example Cloud"
amount = "$2.99"
next_charge = 2026-11-14
remind = false

[[subscription]]
name = "Example Domain"
amount = "€12"
period = "year"
next_charge = 2027-03-03
remind = false

[[subscription]]
name = "Example Mail"
remind = false
"""


def _block(name: str, **fields) -> str:
    """One [[subscription]] of a file; a date goes bare, a bool as true/false, the rest in quotes."""
    lines = ["[[subscription]]", f"name = {json.dumps(name, ensure_ascii=False)}"]
    for key, value in fields.items():
        bare = isinstance(value, (bool, date, int))
        lines.append(f"{key} = {str(value).lower() if isinstance(value, bool) else value}" if bare else
                     f"{key} = {json.dumps(value, ensure_ascii=False)}")
    return "\n".join(lines) + "\n\n"


class Hub:
    """A local GitHub: the file it serves, the status it answers with and what it was asked."""

    def __init__(self):
        self.text, self.status, self.repo_status, self.headers = GOOD, 200, 200, {}
        self.raw: bytes | None = None       # bytes instead of the text
        self.asked: list[tuple[str, dict]] = []

    async def contents(self, request: web.Request) -> web.Response:
        self.asked.append((request.path, dict(request.headers)))
        if self.status != 200:
            return web.json_response({"message": "no"}, status=self.status, headers=self.headers)
        if self.raw is not None:
            return web.Response(body=self.raw, content_type="application/vnd.github.raw")
        return web.Response(text=self.text, content_type="application/vnd.github.raw")

    async def repo(self, request: web.Request) -> web.Response:
        self.asked.append((request.path, dict(request.headers)))
        return web.json_response({"private": True}, status=self.repo_status, headers=self.headers)


@pytest.fixture
async def hub(db, monkeypatch):
    hub, app = Hub(), web.Application()
    app.router.add_get("/repos/{owner}/{repo}/contents/{path:.*}", hub.contents)
    app.router.add_get("/repos/{owner}/{repo}", hub.repo)
    async with TestServer(app) as server:
        root = f"http://127.0.0.1:{server.port}/repos/{{repo}}"
        monkeypatch.setattr(register, "API", root + "/contents/{path}")
        monkeypatch.setattr(register, "REPO_API", root)
        monkeypatch.setattr(billing, "today", lambda: NOW)
        await integrations.set_value("billing_register", ADDR)
        yield hub


class StaleCall(FakeCall):
    """A tap that waited in Telegram's queue while the bot was down."""

    async def answer(self, text=None, show_alert=False):
        raise TelegramBadRequest(method=AnswerCallbackQuery(callback_query_id="1"),
                                 message="Bad Request: query is too old and response timeout expired")


async def _named() -> dict[str, billing.Service]:
    return {s.name: s for s in await billing.services()}


# ── Where the file is ────────────────────────────────────────────────────────

def test_the_address_is_taken_in_both_forms():
    assert validate.github_file(ADDR) == ADDR
    assert validate.github_file("  someone/notes:/money/payments.toml\n") == ADDR
    link = "https://github.com/someone/notes/blob/main/money/payments.toml"
    assert validate.github_file(link) == ADDR
    assert validate.github_file(link + "?plain=1#L3") == ADDR
    assert validate.github_file("https://github.com/someone/notes/raw/main/money/payments.toml") == ADDR
    assert validate.github_file("https://github.com/someone/notes/blob/main/my%20money/list.toml") == \
        "someone/notes:my money/list.toml"
    # Where a branch with a «/» in its name ends cannot be told from a link: one segment is the branch,
    # the rest is the path — the prompt asks for the first form for such a branch.
    assert validate.github_file("https://github.com/someone/notes/blob/feature/billing/payments.toml") == \
        "someone/notes:billing/payments.toml"
    assert "если в её названии есть «/», пришли адрес в первом виде" in screens.FILE_ASK
    for bad in ("", "someone/notes", "someone/notes:", "someone:payments.toml", "https://github.com/someone/notes",
                "https://github.com/someone/notes/tree/main/money", "someone/notes:a/../b.toml", "someone/notes:a//b",
                "-someone/notes:a.toml", "someone/..:a.toml", "someone/notes:a\\b.toml", "someone/notes:a\nb",
                "https://example.com/someone/notes/blob/main/a.toml", "x" * 501, None, 5):
        assert validate.github_file(bad) is None, bad
    assert register.file_url("someone/notes:my money/list.toml") == \
        "https://github.com/someone/notes/blob/HEAD/my%20money/list.toml"
    assert integrations.RULES["billing_register"](ADDR) and not integrations.RULES["billing_register"]("nope")


async def test_the_chat_beats_env_and_a_broken_env_value_is_said(hub, cfg):
    await integrations.set_value("billing_register", None)
    assert not register.configured() and await register.sync() is None
    cfg(billing_register="https://github.com/other/repo/blob/main/list.toml")
    assert register.address() == "other/repo:list.toml" and integrations.source("billing_register") == "env"
    await integrations.set_value("billing_register", ADDR)
    assert register.address() == ADDR and integrations.source("billing_register") == "bot"
    await integrations.set_value("billing_register", None)
    await billing.add("Hand", "$5", date(2027, 1, 6), 6, 1, None)
    cfg(billing_register="not an address")
    state = await register.sync()
    assert state["fail"]["kind"] == "address" and hub.asked == [] and list(await _named()) == ["Hand"]
    assert "адрес файла в .env не разобрать" in register.fail_line(state)


# ── The format ───────────────────────────────────────────────────────────────

def test_a_good_file_is_read_whole():
    parsed = register.parse(GOOD, NOW)
    assert parsed.skipped == []
    vps, cloud, domain, mail = parsed.entries
    assert vps == register.Entry("Example VPS", "€5.00", 1, date(2027, 1, 6), "https://panel.example.com/billing",
                                 True, "the VPN lives here")
    assert (cloud.months, cloud.next, cloud.remind, cloud.panel, cloud.note) == (1, date(2026, 11, 14), False, None, None)
    assert (domain.amount, domain.months) == ("€12", 12)
    assert mail == register.Entry("Example Mail", remind=False)
    periods = "".join(_block(p, period=p, remind=False) for p in ("month", "quarter", "half-year", "year"))
    assert [e.months for e in register.parse(periods, NOW).entries] == [1, 3, 6, 12]
    loose = register.parse(_block("  Spaced   name ", amount=" 5  USD ", next_charge="2027-01-06", period="YEAR"), NOW)
    assert loose.entries == [register.Entry("Spaced name", "5 USD", 12, date(2027, 1, 6))]
    timed = register.parse("[[subscription]]\nname = 'Timed'\nnext_charge = 2027-01-06T10:00:00Z", NOW)
    assert timed.entries[0].next == date(2027, 1, 6)


def test_an_entry_that_breaks_a_rule_is_skipped_and_the_rest_load():
    text = (_block("Fine", next_charge=date(2027, 1, 6))
            + "[[subscription]]\namount = \"$1\"\n\n"
            + _block("N" * 41, remind=False)
            + _block("fine", remind=False)
            + _block("Sum", amount=5, remind=False)
            + _block("Long sum", amount="1" * 25, remind=False)
            + _block("Period", period="weekly", remind=False)
            + _block("Date", next_charge="soon", remind=False)
            + _block("Far", next_charge=date(2029, 1, 1), remind=False)
            + _block("Panel", panel="http://panel.example.com", remind=False)
            + _block("Remind", remind="no")
            + _block("Note", note=5, remind=False)
            + _block("No date")
            + _block("Also fine", remind=False))
    parsed = register.parse(text, NOW)
    assert [e.name for e in parsed.entries] == ["Fine", "Also fine"]
    assert parsed.skipped == [["#2", "noname"], ["N" * 40 + "…", "longname"], ["fine", "dup"], ["Sum", "amount"],
                              ["Long sum", "amount"], ["Period", "period"], ["Date", "date"], ["Far", "far"],
                              ["Panel", "panel"], ["Remind", "remind"], ["Note", "note"], ["No date", "nodate"]]
    line = register.skipped_line({"skipped": parsed.skipped[:register.SKIPPED_KEPT], "skipped_n": len(parsed.skipped)})
    assert line.startswith("🟠 Пропущено записей из файла: 12 — «#2» (нет названия), ")
    assert "«No date»" not in line and line.endswith("«Sum» (сумма — не текст в кавычках или длиннее 24 символов), "
                                                    "«Long sum» (сумма — не текст в кавычках или длиннее 24 символов)"
                                                    " и ещё 7.")
    for reason in register.SKIPS:
        assert "{" not in register.skip_words(reason)


def test_a_file_that_is_not_a_list_is_refused_whole():
    broken = GOOD.replace('amount = "$2.99"', 'amount = "$2.99')
    with pytest.raises(Unreadable) as e:
        register.parse(broken, NOW)
    assert (e.value.kind, e.value.line) == ("toml", 14)
    assert e.value.__cause__ is None and e.value.__suppress_context__       # the parser's error keeps the document
    for text in ("", "title = 1", "[subscription]\nname = 'x'", "subscription = ['x']", "subscription = []"):
        with pytest.raises(Unreadable) as e:
            register.parse(text, NOW)
        assert e.value.kind == "format", text
    with pytest.raises(Unreadable) as e:
        register.parse('[{"name": "payments.toml", "type": "file"}]', NOW)
    assert e.value.kind == "folder"
    state = {"addr": ADDR, "fail": {"kind": "toml", "line": 14, "since": "2026-12-11T06:00+00:00"}}
    assert register.fail_line(state) == (f"⚠️ Файл не читается с {stamp(parse_iso_utc('2026-12-11T06:00+00:00'))}: "
                                         "файл не разбирается как TOML — ошибка в строке 14.")


def test_every_failure_has_its_words():
    for kind in register.FAILS:
        why, todo = register.fail_words({"addr": ADDR, "fail": {"kind": kind, "since": "2026-12-11T06:00+00:00"}})
        assert why and todo and "{" not in why + todo, kind
    assert register.fail_words({"addr": ADDR, "fail": None}) is None and register.fail_line({}) is None
    assert "someone/notes" in register.fail_words({"addr": ADDR, "fail": {"kind": "norepo"}})[0]
    assert "money/payments.toml" in register.fail_words({"addr": ADDR, "fail": {"kind": "nofile"}})[0]
    assert "доступ на чтение Contents этого репозитория" in register.fail_words({"fail": {"kind": "norepo"}})[1]


def test_a_past_date_is_an_anchor_rolled_by_the_period():
    assert register.roll(date(2027, 1, 6), 1, NOW) == date(2027, 1, 6)
    assert register.roll(NOW, 1, NOW) == NOW
    assert register.roll(date(2026, 11, 14), 1, NOW) == date(2026, 12, 14)
    assert register.roll(date(2026, 11, 10), 1, NOW) == date(2027, 1, 10)
    assert register.roll(date(2026, 1, 31), 1, date(2026, 2, 1)) == date(2026, 2, 28)
    assert register.roll(date(2026, 1, 31), 1, date(2026, 3, 1)) == date(2026, 3, 31)
    assert register.roll(date(2025, 3, 3), 12, NOW) == date(2027, 3, 3)
    assert register.roll(date(2026, 1, 15), 3, NOW) == date(2027, 1, 15)
    assert register.roll(date(2026, 6, 20), 6, NOW) == date(2026, 12, 20)
    assert register.roll(date(1999, 5, 5), 1, NOW) == date(2027, 1, 5)


# ── Reading ──────────────────────────────────────────────────────────────────

async def test_the_file_is_read_with_the_token_and_raw(hub):
    await integrations.set_value("github_token", TOKEN)
    state = await register.sync()
    path, headers = hub.asked[0]
    assert path == "/repos/someone/notes/contents/money/payments.toml" and len(hub.asked) == 1
    assert headers["Authorization"] == f"Bearer {TOKEN}" and headers["Accept"] == "application/vnd.github.raw"
    assert (state["addr"], state["reminded"], len(state["silent"]), state["skipped"], state["fail"]) == \
        (ADDR, 1, 3, [], None)
    await integrations.set_value("github_token", None)
    await register.sync()                                    # a public repository needs no token
    assert "Authorization" not in hub.asked[-1][1]


@pytest.mark.parametrize("status, repo_status, headers, token, kind", [
    (401, 200, {}, True, "token"),
    (403, 200, {}, True, "forbidden"),
    (403, 200, {"X-RateLimit-Remaining": "0"}, False, "limit"),
    (429, 200, {}, False, "limit"),
    (404, 200, {}, True, "nofile"),
    (404, 404, {}, True, "norepo"),
    (404, 404, {}, False, "notoken"),
    (404, 401, {}, True, "token"),
    (404, 500, {}, True, "net"),
    (500, 200, {}, True, "net"),
])
async def test_what_github_answers_is_told_apart(hub, status, repo_status, headers, token, kind):
    await integrations.set_value("github_token", TOKEN if token else None)
    hub.status, hub.repo_status, hub.headers = status, repo_status, headers
    state = await register.sync()
    assert state["fail"]["kind"] == kind and await billing.services() == []
    assert len(hub.asked) == (2 if status == 404 else 1)


async def test_a_file_too_big_a_folder_and_silence_are_failures_too(hub, monkeypatch):
    hub.text = "# " + "x" * register.MAX_BYTES
    assert (await register.sync())["fail"]["kind"] == "big"
    hub.text = '[{"name": "payments.toml", "path": "money/payments.toml", "type": "file"}]'
    assert (await register.sync())["fail"]["kind"] == "folder"
    hub.text = '[{"name": broken json'
    assert (await register.sync())["fail"]["kind"] == "toml"
    hub.raw = "name = «Пример»".encode("cp1251")               # not UTF-8
    assert (await register.sync())["fail"]["kind"] == "toml"
    hub.raw = "\ufeff".encode() + _block("With a mark", remind=False).encode()     # a BOM of a Windows editor
    assert (await register.sync())["silent"][0]["name"] == "With a mark"
    hub.raw = None
    hub.text = GOOD.replace("[[subscription]]", "[[subscription", 1)
    assert (await register.sync())["fail"] == {"kind": "toml", "line": 3, "since": (await register.cache())["fail"]["since"]}
    monkeypatch.setattr(register, "API", "http://127.0.0.1:1/repos/{repo}/contents/{path}")
    assert (await register.sync())["fail"]["kind"] == "net"


async def test_a_failed_read_keeps_the_last_copy_and_every_service(hub, bot, monkeypatch):
    good = await register.sync()
    hand = await billing.add("Hand", "$5", date(2027, 1, 6), 6, 1, None)
    before = await _named()
    stamps = iter(["2026-12-11T07:00+00:00", "2026-12-11T08:00+00:00", "2026-12-11T09:00+00:00"])
    monkeypatch.setattr(register, "_now", lambda: next(stamps))
    hub.status = 500
    failed = await register.sync()
    assert failed["fail"] == {"kind": "net", "line": None, "since": "2026-12-11T07:00+00:00"}
    assert (failed["silent"], failed["read_at"], failed["reminded"]) == (good["silent"], good["read_at"], 1)
    hub.status, hub.text = 200, "not toml at all ["
    again = await register.sync()
    assert again["fail"]["kind"] == "toml" and again["fail"]["since"] == "2026-12-11T07:00+00:00"   # since the first one
    assert again["silent"] == good["silent"] and await _named() == before and hand.name in before
    text, _ = await screens.list_screen()
    assert text.count("⚠️") == 1 and f"⚠️ Файл не читается с {stamp(parse_iso_utc('2026-12-11T07:00+00:00'))}: " in text
    assert "• Example Cloud — $2.99, каждый месяц, 14 дек 2026" in text      # the last copy is still shown
    assert bot.sent == []                                                      # nobody is notified
    hub.text = GOOD
    assert (await register.sync())["fail"] is None
    assert "⚠️" not in (await screens.list_screen())[0]


async def test_the_token_and_the_file_never_reach_the_log(hub, caplog):
    await integrations.set_value("github_token", TOKEN)
    with caplog.at_level(logging.DEBUG):
        await register.sync()
        hub.text = GOOD.replace('amount = "€5.00"', 'amount = "€777.77" SECRETLINE')
        await register.sync()
        hub.text = GOOD
        for hub.status in (401, 404, 500):
            await register.sync()
    assert hub.asked[0][1]["Authorization"] == f"Bearer {TOKEN}"
    assert TOKEN not in caplog.text and "SECRETLINE" not in caplog.text and "€777.77" not in caplog.text
    said = [r.getMessage() for r in caplog.records if r.name == "services.register"]
    assert said == ["Payments file read: 1 with reminders, 3 without, 0 skipped",
                    "Payments file not read: toml",
                    "GitHub contents: HTTP 401", "Payments file not read: token",
                    "Payments file not read: nofile",
                    "GitHub contents: HTTP 500", "Payments file not read: net"]
    assert all(r.exc_info is None for r in caplog.records if r.name == "services.register")


# ── The services after the file ──────────────────────────────────────────────

async def test_an_entry_of_the_file_becomes_a_service(hub):
    await register.sync()
    (s,) = await billing.services()
    assert (s.name, s.amount, s.due, s.day, s.months, s.panel) == \
        ("Example VPS", "€5.00", "2027-01-06", 6, 1, "https://panel.example.com/billing")
    assert (s.source, s.file_due, s.note, s.checks, s.said) == ("file", "2027-01-06", "the VPN lives here", [], None)
    await register.sync()
    assert await billing.services() == [s]                    # a second read of the same file changes nothing


async def test_a_typed_entry_with_the_same_name_is_adopted(hub):
    """The owner typed three by hand and tied checks to them: the file must
    not make twins of them or drop their checks."""
    for url in VPN:
        await activate_or_create_site(url)
    typed = await billing.add("justhost VPN", "¥62.60", date(2027, 1, 6), 6, 1, None)
    typed.checks, typed.said = list(VPN), 7
    await billing.save(typed)
    other = await billing.add("Hand", "$5", date(2027, 2, 1), 1, 1, None)
    hub.text = _block("  JustHost   vpn", amount="¥70", period="quarter", next_charge=date(2027, 2, 1),
                      panel="https://my.justhost.asia/", note="three months at once")
    state = await register.sync()
    named = await _named()
    assert set(named) == {"JustHost vpn", "Hand"} and state["reminded"] == 1
    s = named["JustHost vpn"]
    assert (s.id, s.checks, s.said, s.due, s.day) == (typed.id, VPN, 7, "2027-01-06", 6)      # its own stay
    assert (s.amount, s.months, s.panel, s.note) == ("¥70", 3, "https://my.justhost.asia/", "three months at once")
    assert (s.source, s.file_due) == ("file", "2027-02-01")
    assert named["Hand"] == other                               # a typed entry the file does not name stays
    hub.text = hub.text.replace("2027-02-01", "2027-02-02")
    await register.sync()
    s = (await _named())["JustHost vpn"]
    assert (s.due, s.day, s.said, s.checks) == ("2027-02-02", 2, None, VPN)     # the file's date once it changed there


async def test_the_date_is_the_files_only_when_it_changed_there(hub):
    await register.sync()
    (s,) = await billing.services()
    s.said = 7
    await billing.save(s)
    await billing.mark_paid(s, date(2027, 1, 6))               # «✅ Оплачено»: the bot's own date moves on
    await register.sync()
    (s,) = await billing.services()
    assert (s.due, s.file_due) == ("2027-02-06", "2027-01-06")  # the untouched file does not pull it back
    hub.text = GOOD.replace('amount = "€5.00"', 'amount = "€6.00"').replace("the VPN lives here", "moved")
    await register.sync()
    (s,) = await billing.services()
    assert (s.due, s.amount, s.note) == ("2027-02-06", "€6.00", "moved")        # the rest is the file's every time
    s.said = 7
    await billing.save(s)
    hub.text = hub.text.replace("2027-01-06", "2027-03-20")
    await register.sync()
    (s,) = await billing.services()
    assert (s.due, s.day, s.file_due, s.said) == ("2027-03-20", 20, "2027-03-20", None)
    hub.text = hub.text.replace("2027-03-20", "2026-10-31")    # a date in the past: rolled forward by the period
    await register.sync()
    (s,) = await billing.services()
    assert (s.due, s.day, s.file_due) == ("2026-12-31", 31, "2026-10-31")


async def test_what_left_the_file_is_removed_and_a_skipped_entry_changes_nothing(hub):
    due = date(2027, 1, 6)
    hand = await billing.add("Hand", "$5", due, 6, 1, None)
    hub.text = _block("A", next_charge=due) + _block("B", amount="$3", next_charge=due)
    await register.sync()
    named = await _named()
    assert set(named) == {"A", "B", "Hand"} and named["B"].source == "file" and named["Hand"].source == ""
    hub.text = _block("A", next_charge=due) + _block("B", amount="$4", next_charge=due, period="weekly")
    state = await register.sync()
    assert state["skipped"] == [["B", "period"]] and (await _named())["B"] == named["B"]      # as it was
    hub.text = _block("A", next_charge=due) + _block("B", amount="$4")
    assert (await register.sync())["skipped"] == [["B", "nodate"]] and (await _named())["B"] == named["B"]
    hub.text = _block("A", next_charge=due) + _block("Hand", amount="$9", period="weekly", next_charge=due)
    await register.sync()                                       # B left the file; a skipped «Hand» adopts nothing
    assert await _named() == {"A": named["A"], "Hand": hand}
    hub.text = _block("A", amount="$1", next_charge=due, remind=False)
    state = await register.sync()                               # remind = false: not a service any more
    assert await _named() == {"Hand": hand} and [x["name"] for x in state["silent"]] == ["A"]
    assert state["reminded"] == 0


async def test_the_limits_of_both_groups(hub):
    await billing.add("Hand", "$5", date(2027, 1, 6), 6, 1, None)
    hub.text = ("".join(_block(f"Paid {n:02}", next_charge=date(2027, 1, 6)) for n in range(1, 13))
                + "".join(_block(f"Quiet {n:02}", remind=False) for n in range(1, 34)))
    state = await register.sync()
    assert billing.MAX_SERVICES == 10 and len(await billing.services()) == 10 and state["reminded"] == 9
    assert len(state["silent"]) == register.MAX_SILENT == 30
    assert state["skipped"] == [["Quiet 31", "manysilent"], ["Quiet 32", "manysilent"], ["Quiet 33", "manysilent"],
                                ["Paid 10", "many"], ["Paid 11", "many"], ["Paid 12", "many"]]
    assert "➕ Сервер или подписка" not in buttons((await screens.list_screen())[1])
    await register.sync()
    assert len(await billing.services()) == 10                  # the same nine every time, not the next three


async def test_two_reads_at_once_make_no_twins(hub):
    await asyncio.gather(register.sync(), register.sync(), register.sync())
    assert [s.name for s in await billing.services()] == ["Example VPS"]


async def test_two_adds_at_once_get_two_numbers(hub):
    """The read of the file creates an entry while the chat form saves another."""
    typed, *_ = await asyncio.gather(billing.add("Hand", "$5", date(2027, 1, 6), 6, 1, None), register.sync(),
                                     billing.add("Hand 2", "$6", date(2027, 1, 7), 7, 1, None))
    assert sorted(s.id for s in await billing.services()) == [1, 2, 3]
    assert set(await _named()) == {"Hand", "Hand 2", "Example VPS"} and await billing.get(typed.id) == typed


async def test_the_limit_holds_when_the_form_and_the_file_add_at_once(hub):
    """Nine entries, the form is on its last step — and the file brings the
    tenth: the form's entry would be the eleventh."""
    for n in range(1, 10):
        await billing.add(f"Typed {n}", "$5", date(2027, 1, 6), 6, 1, None)
    state = FakeState(bill_name="One <more>", bill_amount="$7", bill_due="2027-01-09", bill_day=9, bill_months=1)
    await state.set_state(screens.BillingForm.panel)
    await register.sync()
    call = FakeCall("billf:skip")
    await screens.cb_skip_panel(call, state)
    assert len(await billing.services()) == billing.MAX_SERVICES and "One <more>" not in await _named()
    assert call.message.texts[-1].startswith("Не записал «One &lt;more&gt;» (9 янв 2027, $7): оплат с напоминанием уже 10")
    assert buttons(call.message.markups[-1]) == ["← Оплаты"] and state.state is None
    assert await billing.add("Eleventh", "$5", date(2027, 1, 6), 6, 1, None) is None

    # …and truly at once: one free place, the file and two adds reach for it.
    await billing.remove((await _named())["Example VPS"].id)
    await integrations.set_value("billing_register", None)          # no file while the place is freed
    made = await asyncio.gather(billing.add("A", "$1", date(2027, 1, 6), 6, 1, None),
                                billing.add("B", "$1", date(2027, 1, 6), 6, 1, None))
    assert [m is None for m in made].count(True) == 1 and len(await billing.services()) == billing.MAX_SERVICES
    await integrations.set_value("billing_register", ADDR)
    state = await register.sync()                                   # the file's entry finds no room and says so
    assert ["Example VPS", "many"] in state["skipped"] and len(await billing.services()) == billing.MAX_SERVICES


def _right_after_the_read(monkeypatch, act) -> list:
    """`act` starts the moment a row has been read for a change — before that
    change is saved — and gets 0.2 s to get in first. Returns its task."""
    read, started = billing.get, []

    async def get(sid):
        row = await read(sid)
        if not started:
            started.append(asyncio.ensure_future(act()))
            await asyncio.wait(started, timeout=0.2)
        return row
    monkeypatch.setattr(billing, "get", get)
    return started


async def test_paid_while_the_file_is_read_keeps_both_the_date_and_the_files_sum(hub, monkeypatch):
    await register.sync()
    (s,) = await billing.services()
    hub.text = GOOD.replace('amount = "€5.00"', 'amount = "€6.00"')
    started = _right_after_the_read(monkeypatch, lambda: billing.mark_paid(s, date(2027, 1, 6)))
    await register.sync()                                       # reads the row — «✅ Оплачено» lands — saves the row
    await started[0]
    (s,) = await billing.services()
    assert (s.due, s.said, s.amount) == ("2027-02-06", None, "€6.00")

    # The other way round: the file's new sum and date land while the tap holds the row.
    hub.text = hub.text.replace("€6.00", "€7.00")
    started = _right_after_the_read(monkeypatch, register.sync)
    paid = await billing.mark_paid(s, date(2027, 1, 6))        # reads the row — the file is read — saves the row
    assert paid.due == "2027-03-06"
    await started[0]
    (s,) = await billing.services()
    assert (s.due, s.amount) == ("2027-03-06", "€7.00")


async def test_a_second_tap_on_the_same_charge_moves_the_date_once(hub):
    await register.sync()
    (s,) = await billing.services()
    first, second = await asyncio.gather(billing.mark_paid(s, NOW), billing.mark_paid(s, NOW))
    assert first.due == second.due == (await billing.get(s.id)).due == "2027-02-06"
    await billing.remove(s.id)
    assert await billing.mark_paid(s, NOW) is None              # removed meanwhile: nothing comes back
    call = FakeCall(billing.paid_cb(s))
    await screens.cb_paid(call)
    assert call.answers == ["Такой записи больше нет"] and await billing.services() == []


async def test_an_entry_the_file_took_over_during_the_tap_is_not_removed(hub):
    """«🗑 Да, убрать» on a typed entry — and the hourly read adopts it while
    Telegram answers the tap: the file owns it now, it is removed there."""
    typed = await billing.add("example vps", "$1", date(2027, 1, 20), 20, 1, None)
    await billing.update(typed.id, lambda x: setattr(x, "checks", VPN[:1]))
    call = FakeCall(f"bill:rm:{typed.id}")
    answer = call.answer

    async def slow_answer(text=None, show_alert=False):
        await register.sync()
        await answer(text, show_alert)
    call.answer = slow_answer
    await screens.cb_rm(call)
    (s,) = await billing.services()
    assert (s.id, s.name, s.source, s.checks, s.due) == (typed.id, "Example VPS", "file", VPN[:1], "2027-01-20")
    assert "📄 Запись из файла" in call.message.texts[-1]
    assert "🗑 Убрать" not in buttons(call.message.markups[-1])
    assert await billing.remove(s.id, typed_only=True) is False and await billing.get(s.id) == s
    hand = await billing.add("Hand", "$5", date(2027, 1, 6), 6, 1, None)
    await screens.cb_rm(FakeCall(f"bill:rm:{hand.id}"))            # a typed one goes as before
    assert [x.name for x in await billing.services()] == ["Example VPS"]


async def test_checks_picked_while_the_file_is_read_stay_with_the_files_fields(hub, monkeypatch):
    sid = await activate_or_create_site(VPN[0])
    await register.sync()
    (s,) = await billing.services()
    hub.text = GOOD.replace("the VPN lives here", "moved")
    started = _right_after_the_read(monkeypatch, lambda: screens.cb_toggle(FakeCall(f"bill:tog:{s.id}:{sid}")))
    await register.sync()
    await started[0]
    (s,) = await billing.services()
    assert (s.checks, s.note) == ([VPN[0]], "moved")


async def test_the_hourly_job_reads_the_file_at_any_hour_and_reminds_from_the_morning(hub, bot):
    assert scheduler.setup_scheduler().get_job("billing").func is register.run
    hub.text = _block("Soon", amount="$5", next_charge=NOW + timedelta(days=3)) + _block("No sum", next_charge=NOW)
    await register.run(datetime(NOW.year, NOW.month, NOW.day, 3, tzinfo=local_tz()))
    assert set(await _named()) == {"Soon", "No sum"} and bot.sent == []       # read at night, said in the morning
    await register.run(datetime(NOW.year, NOW.month, NOW.day, 12, tzinfo=local_tz()))
    heads = sorted(m["text"].split("\n")[0] for m in bot.sent)
    assert heads == ["🔴 No sum: списание сегодня", "🟠 Soon: через 3 дн., 14 дек, спишется $5"]
    hub.status = 500
    await register.run(datetime(NOW.year, NOW.month, NOW.day, 13, tzinfo=local_tz()))
    assert len(bot.sent) == 2                                    # a failed read says nothing


async def test_a_sync_that_broke_does_not_stop_the_reminders(hub, bot, monkeypatch, caplog):
    await billing.add("Hand", "$5", NOW, NOW.day, 1, None)

    async def boom(now=None):
        raise RuntimeError('amount = "€777.77"')
    monkeypatch.setattr(register, "sync", boom)
    await register.run(datetime(NOW.year, NOW.month, NOW.day, 12, tzinfo=local_tz()))
    assert bot.sent[-1]["text"].startswith("🔴 Hand: сегодня спишется $5")
    assert "Payments file sync failed: RuntimeError" in caplog.text and "€777.77" not in caplog.text


# ── The screens ──────────────────────────────────────────────────────────────

async def test_the_screen_has_both_groups(hub, bot, monkeypatch):
    monkeypatch.setattr(register, "_now", lambda: "2026-12-11T06:00+00:00")
    await billing.add("Hand", "$5", date(2026, 12, 13), 13, 1, None)
    await register.sync()
    text, kb = await screens.list_screen()
    assert text == ("💳 Оплаты\n\n"
                    "<b>С напоминанием</b>\n"
                    "🟠 Hand — 13 дек 2026, $5\n"
                    "✅ Example VPS — 6 янв 2027, €5.00\n\n"
                    "<b>Списываются сами</b> — скажу один раз, за 3 дня\n"
                    "• Example Cloud — $2.99, каждый месяц, 14 дек 2026\n"
                    "• Example Domain — €12, раз в год, 3 мар 2027\n"
                    "• Example Mail — каждый месяц\n\n"
                    f"📄 Из файла <code>{ADDR}</code>, прочитан 11 дек 09:00.")
    assert buttons(kb) == ["⚙️ Hand", "⚙️ Example VPS", "➕ Сервер или подписка", "🔔 О чём напоминать", "📄 Список из GitHub",
                           "← Сроки", "← Настройки"]
    assert await screens.summary() == "Hand — 13 дек и ещё 1"                 # the hub counts the reminded ones only
    assert "💳 Оплаты — Hand — 13 дек и ещё 1" in await settings_screen.hub_text()
    # A year on, the charged-by-themselves entries show their next charge, not the anchor of the file.
    assert register.silent_lines({"silent": [{"amount": "$1"}, {"name": "X", "next": "soon"}, "junk"]}, NOW) == []
    assert register.silent_lines(await register.cache(), date(2027, 12, 1)) == [
        "• Example Cloud — $2.99, каждый месяц, 14 дек 2027",
        "• Example Domain — €12, раз в год, 3 мар 2028",
        "• Example Mail — каждый месяц"]


async def test_without_a_file_the_screen_is_as_it_was(db):
    text, kb = await screens.list_screen()
    assert text == "💳 Оплаты\n\n" + screens.INTRO
    assert buttons(kb) == ["➕ Сервер или подписка", "📄 Список из GitHub", "← Сроки", "← Настройки"]
    await billing.add("Hand", "$5", date(2027, 1, 6), 6, 1, None)
    text, _ = await screens.list_screen()
    assert text.endswith("Hand — 6 янв 2027, $5") and "📄" not in text and "<b>" not in text


async def test_ten_reminded_and_thirty_silent_fit_one_message(hub):
    """Telegram's limits with the longest names and sums the format allows —
    and with a failed read and skipped entries on top (the fakes refuse
    4096+ characters and long callback data)."""
    wide = "".join(_block(f"{n:02} " + "W&" * 18 + "W", amount="9" * 24, period="quarter",
                          next_charge=date(2027, 11, 28)) for n in range(1, 11))
    wide += "".join(_block(f"{n:02} " + "M<" * 18 + "M", amount="8" * 24, period="quarter",
                           next_charge=date(2027, 11, 28), remind=False) for n in range(1, 31))
    hub.text = wide + "".join(_block("N" * 41, remind=False) for _ in range(6))
    await register.sync()
    hub.status = 404
    await register.sync()
    call = FakeCall("bill:list")
    await screens.cb_list(call)
    (text,) = call.message.texts
    assert len(text) <= 4096 and text.count("\n• ") < 30 and "… и ещё " in text and "⚠️" in text and "🟠 Пропущено" in text
    assert len(buttons(call.message.markups[0])) == 14

    hub.status, hub.text = 200, (
        "".join(_block(f"Hosting number {n}", amount="€12.50", next_charge=date(2027, 1, n)) for n in range(1, 11))
        + "".join(_block(f"Subscription number {n}", amount="$14.99", period="year", next_charge=date(2027, 3, n),
                         remind=False) for n in range(1, 31)))
    await register.sync()
    call = FakeCall("bill:list")
    await screens.cb_list(call)
    assert call.message.texts[0].count("\n• ") == 30 and "… и ещё" not in call.message.texts[0]


async def test_the_card_of_an_entry_of_the_file(hub):
    sid = await activate_or_create_site(VPN[0])
    await register.sync()
    (s,) = await billing.services()
    call = FakeCall(f"bill:show:{s.id}")
    await screens.cb_show(call)
    text, kb = call.message.texts[-1], call.message.markups[-1]
    assert buttons(kb) == ["↗️ panel.example.com", "✅ Оплачено — следующее 6 фев", "🔗 Проверки сервера",
                           "↗️ Файл на GitHub", "🔕 Не напоминать", "← Оплаты"]
    assert kb.inline_keyboard[1][1].url == "https://github.com/someone/notes/blob/HEAD/money/payments.toml"
    assert "📝 the VPN lives here" in text
    assert f"📄 Запись из файла <code>{ADDR}</code> — название, сумма, период и ссылка меняются там." in text
    for data, handler in ((f"bill:del:{s.id}", screens.cb_del), (f"bill:rm:{s.id}", screens.cb_rm)):
        call = FakeCall(data)
        await handler(call)                                     # no way to remove it here, even by an old button
        assert call.answers == ["Эта запись из файла — убери её там, и она исчезнет здесь."]
        assert call.message.texts == [] and await billing.get(s.id) == s
    await screens.cb_toggle(FakeCall(f"bill:tog:{s.id}:{sid}"))
    await screens.cb_paid(FakeCall(billing.paid_cb(s)))         # «✅ Оплачено» and the checks work as for a typed one
    paid = await billing.get(s.id)
    assert (paid.due, paid.checks, paid.source) == ("2027-02-06", [VPN[0]], "file")
    await register.sync()
    assert await billing.get(s.id) == paid

    typed = await billing.add("Hand", "$5", date(2027, 1, 6), 6, 1, None)
    text, kb = await screens.card(typed)
    assert "🗑 Убрать" in buttons(kb) and "↗️ Файл на GitHub" not in buttons(kb) and "📄" not in text


async def test_an_entry_without_a_sum_has_its_own_words(hub, bot):
    hub.text = _block("No sum", next_charge=date(2026, 12, 14), panel="https://panel.example.com/")
    await register.sync()
    (s,) = await billing.services()
    assert billing.line(s, NOW) == "🟠 No sum — 14 дек 2026"
    assert billing.reminder_text(s, NOW).startswith("🟠 No sum: списание через 3 дн., 14 дек\n")
    assert billing.reminder_text(s, date(2026, 12, 14)).startswith("🔴 No sum: списание сегодня\n")
    assert billing.reminder_text(s, date(2026, 12, 16)).startswith("🔴 No sum: 14 дек должно было пройти списание\n")
    text, _ = await screens.card(s)
    assert "🟠 Следующее списание — 14 дек 2026 (через 3 дн.), каждый месяц." in text
    call = FakeCall(billing.paid_cb(s, ":a"))
    await screens.cb_paid(call)
    assert call.message.texts == ["✅ No sum: записал оплату. Следующее списание — 14 янв 2027."]


# ── The chat steps ───────────────────────────────────────────────────────────

async def test_the_file_is_set_read_and_switched_off_in_the_chat(hub, monkeypatch):
    await integrations.set_value("billing_register", None)
    call, state = FakeCall("bill:reg"), FakeState()
    await screens.cb_file(call)
    assert "[[subscription]]" in call.message.texts[-1] and "доступ на чтение Contents" in call.message.texts[-1]
    assert buttons(call.message.markups[-1]) == ["📄 Указать файл", "← Оплаты"]
    await screens.cb_file_set(call, state)
    assert await state.get_state() == "RegisterForm:address" and "владелец/репозиторий:путь/к/файлу.toml" in call.message.texts[-1]

    msg = FakeMessage("payments.toml")
    await screens.msg_file_address(msg, state)
    assert msg.texts[0].startswith("Не похоже на адрес файла.") and await state.get_state() == "RegisterForm:address"
    assert not register.configured() and hub.asked == []

    monkeypatch.setattr(register, "_now", lambda: "2026-12-11T06:00+00:00")
    msg = FakeMessage("https://github.com/someone/notes/blob/main/money/payments.toml")
    await screens.msg_file_address(msg, state)
    assert await state.get_state() is None and await get_state("int:billing_register") == ADDR
    assert msg.texts == [f"📄 Список из GitHub\n\nФайл: <code>{ADDR}</code>\n"
                         "✅ Прочитан 11 дек 09:00: с напоминанием — 1, списываются сами — 3.\n\n"
                         "Читаю раз в час. Название, сумма, период, ссылка и заметка записи — всегда из файла. Дату "
                         "двигаю сам — по «✅ Оплачено» и когда сервер отвечает после списания; из файла беру её, "
                         "когда она там изменилась."]
    assert buttons(msg.markups[0]) == ["🔄 Прочитать снова", "↗️ Файл на GitHub", "✏️ Другой файл", "🗑 Отключить",
                                       "← Оплаты"]
    assert [s.name for s in await billing.services()] == ["Example VPS"]

    hub.status, hub.repo_status = 404, 404                      # the token cannot see the repository
    call = FakeCall("bill:reg:sync")
    await screens.cb_file_sync(call)
    assert call.answers == ["Читаю файл…"]
    text = call.message.texts[-1]
    assert "⚠️ Файл не читается с 11 дек 09:00: без токена GitHub не показывает репозиторий someone/notes" in text
    assert "Подключи токен с доступом на чтение Contents этого репозитория: «🐙 GitHub» ниже." in text
    assert "Показываю то, что прочитал 11 дек 09:00: с напоминанием — 1, списываются сами — 3." in text
    assert "🐙 GitHub" in buttons(call.message.markups[-1])
    assert [s.name for s in await billing.services()] == ["Example VPS"]

    call = FakeCall("bill:reg:off")
    await screens.cb_file_off_ask(call)
    assert call.message.texts[-1].startswith("Отключить список из файла? Записи с напоминанием останутся")
    assert buttons(call.message.markups[-1]) == ["🗑 Да, отключить", "✖️ Отмена"] and register.configured()
    call = FakeCall("bill:reg:offok")
    await screens.cb_file_off(call)
    (s,) = await billing.services()                             # the entry stays, an ordinary one now
    assert (s.name, s.source, s.file_due, s.note) == ("Example VPS", "", None, "the VPN lives here")
    assert not register.configured() and await get_state(register.STATE) is None
    assert "🗑 Убрать" in buttons((await screens.card(s))[1])
    assert "Списываются сами" not in (await screens.list_screen())[0]


async def test_a_file_from_env_can_be_switched_off_and_taken_back(hub, cfg):
    await integrations.set_value("billing_register", None)
    cfg(billing_register=ADDR)
    await register.sync()
    text, kb = await screens.file_screen()
    assert f"Файл: <code>{ADDR}</code> (из .env)" in text
    call = FakeCall("bill:reg:off")
    await screens.cb_file_off_ask(call)
    assert "Это значение задано и в .env на сервере" in call.message.texts[-1]
    call = FakeCall("bill:reg:offok")
    await screens.cb_file_off(call)
    assert not register.configured() and integrations.source("billing_register") == "off"
    assert "Отключено здесь — значение из .env не использую." in call.message.texts[-1]
    assert buttons(call.message.markups[-1]) == ["📄 Указать файл", "↩️ Брать из .env", "← Оплаты"]
    assert (await billing.services())[0].source == ""
    call = FakeCall("bill:reg:env")
    await screens.cb_file_env(call)
    assert register.address() == ADDR and (await billing.services())[0].source == "file"       # adopted back
    assert len(await billing.services()) == 1


async def test_another_file_starts_from_its_own_copy(hub):
    await register.sync()
    await integrations.set_value("billing_register", "someone/notes:other.toml")
    hub.status = 500
    state = await register.sync()
    assert state == {"addr": "someone/notes:other.toml", "fail": state["fail"]}     # not the old file's list
    assert [s.name for s in await billing.services()] == ["Example VPS"]            # until the new one is read
    hub.status, hub.text = 200, _block("Other", next_charge=date(2027, 1, 6))
    await register.sync()
    assert [s.name for s in await billing.services()] == ["Other"]


async def test_a_stale_tap_does_not_touch_the_file(hub):
    await register.sync()
    for data, handler in (("bill:reg:offok", screens.cb_file_off), ("bill:reg:sync", screens.cb_file_sync),
                          ("bill:reg:env", screens.cb_file_env)):
        asked = len(hub.asked)
        call = StaleCall(data)
        await handler(call)
        assert register.configured() and len(hub.asked) == asked and "ничего не сделал" in call.message.texts[-1]


# ── The copies ───────────────────────────────────────────────────────────────

async def test_the_sunday_copy_keeps_the_address_and_the_entries_not_the_file(hub, tmp_path):
    await integrations.set_value("github_token", TOKEN)
    await register.sync()
    (s,) = await billing.services()
    assert await get_state(register.STATE)
    dest = str(tmp_path / "share.db")
    await shareable_copy(dest)
    con = sqlite3.connect(dest)
    try:
        kept = dict(con.execute("SELECT key, value FROM bot_state WHERE key LIKE 'int:%' OR key LIKE 'billing%'"))
    finally:
        con.close()
    assert set(kept) == {"int:billing_register", f"billing:{s.id}"} and kept["int:billing_register"] == ADDR
    assert billing._load(kept[f"billing:{s.id}"]) == s          # source, file_due and note travel with the entry
    assert b"Example Cloud" not in open(dest, "rb").read()      # what is charged by itself is read again from GitHub


async def test_a_broken_copy_reads_as_no_copy(db):
    for raw in ("{not json", "[1, 2]"):
        await set_state(register.STATE, raw)
        assert await register.cache() == {}


async def test_an_entry_saved_before_this_version_still_loads(db):
    await set_state("billing:1", json.dumps({"id": 1, "name": "justhost VPN", "amount": "¥62.60", "due": "2027-01-06",
                                             "day": 6, "months": 1, "panel": None, "checks": VPN, "said": None}))
    (s,) = await billing.services()
    assert (s.source, s.file_due, s.note, s.checks) == ("", None, None, VPN)
