"""📅 Deadlines: the three sources of a date, the ladder said once per step
and for everything of the day in one message, what is renewed, a message
that did not go, the screens, English, and what was said staying out of
the Sunday copy."""

import json
import re
import sqlite3
from datetime import UTC, date, datetime, timedelta

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from conftest import FakeCall, buttons

from db.database import get_state, set_state, shareable_copy
from handlers import blocks, menu
from reports import scheduler
from services import billing, cloudflare, deadlines, github, heartbeats, integrations, register, settings
from services.heartbeats import StatusError, parse_status
from utils import i18n
from utils.clock import local_tz, parse_until
from utils.text import esc

NOW = date(2027, 1, 3)


def at(day: date, hour: int = 12) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=local_tz())


@pytest.fixture(autouse=True)
def today(monkeypatch):
    monkeypatch.setattr(billing, "today", lambda: NOW)


async def report(*items: dict, job: str = "home", title: str = "🖥 Home"):
    if job not in settings.heartbeat_jobs():
        await settings.add_heartbeat_job(job, 1440)
    await heartbeats.save_status(job, parse_status({"title": title, "items": list(items)}))


def item(until: str | None, name: str = "Claude", **more) -> dict:
    return {"name": name, "level": "ok", "text": "signed in", **({"until": until} if until else {}), **more}


async def entries() -> list[str]:
    """The lines of «📅 Сроки», without its heading and its footer."""
    text, _ = await blocks.ends_page()
    return [x for x in text.split("\n\n")[1].split("\n") if x != "Сроков пока нет."]


# ── The report ───────────────────────────────────────────────────────────────

def test_a_line_may_name_the_day_it_ends_and_what_renews_it():
    [line] = parse_status({"items": [item("2027-01-17", todo="  claude auth login ")]})["items"]
    assert line == {"name": "Claude", "level": "ok", "text": "signed in", "until": "2027-01-17",
                    "todo": "claude auth login"}
    [plain] = parse_status({"items": [item(None, todo="no date, no reminder")]})["items"]
    assert "until" not in plain and "todo" not in plain


@pytest.mark.parametrize("bad", ["soon", "", 20270117, "2027-13-01", ["2027-01-17"]])
def test_a_date_that_is_not_one_is_refused_by_its_place(bad):
    with pytest.raises(StatusError, match=r"items\[0\]\.until"):
        parse_status({"items": [{**item(None), "until": bad}]})


def test_what_renews_it_is_text():
    with pytest.raises(StatusError, match=r"items\[0\]\.todo"):
        parse_status({"items": [item("2027-01-17", todo=["x"])]})


def test_a_moment_is_read_as_the_day_in_the_owners_zone(cfg):
    cfg(timezone="Asia/Tashkent")
    assert parse_until("2027-01-17T20:30:00Z") == date(2027, 1, 18)
    assert parse_until("2027-01-17T20:30:00") == date(2027, 1, 18)      # no zone: UTC
    assert parse_until("2027-01-17") == date(2027, 1, 17)


# ── The ladder ───────────────────────────────────────────────────────────────

async def test_each_step_is_said_once_and_quietly(bot, db):
    await report(item("2027-01-17", todo="claude auth login"))
    said = {}
    for day in range(2, 18):
        for hour in (12, 13):
            before = len(bot.sent)
            await deadlines.run(at(date(2027, 1, day), hour))
            if len(bot.sent) > before:
                said[day, hour] = bot.sent[-1]
    assert list(said) == [(3, 12), (10, 12), (14, 12), (16, 12), (17, 12)]     # 14, 7, 3, 1, 0 days
    assert all(m["silent"] for m in said.values())
    first = said[3, 12]["text"]
    assert first.startswith("🟠 Home · Claude: закончится через 14 дн., 17 янв.")
    assert "Что сделать: claude auth login." in first
    assert "завтра" in said[16, 12]["text"] and "сегодня" in said[17, 12]["text"]


async def test_a_reminder_answers_for_the_trouble_of_its_line_only_when_it_says_it(bot, db):
    await report(item("2027-01-17", level="warning", text="the <key> is refused.", todo="claude auth login"))
    await deadlines.run(at(date(2027, 1, 16)))
    text = bot.sent[-1]["text"]
    assert "В отчёте: the &lt;key&gt; is refused." in text and "Что сделать: claude auth login." in text


async def test_what_a_reminder_said_the_morning_does_not_repeat(bot, db):
    await report(item("2027-01-17", level="warning"))
    await deadlines.run(at(NOW))
    assert len(bot.sent) == 1
    assert (await deadlines.todo._load(deadlines.todo.KNOWN))["report:home:Claude"] == "🟠"


async def test_nothing_is_said_before_the_morning_hour(bot, db):
    await report(item("2027-01-05"))
    await deadlines.run(at(NOW, settings.morning_hour() - 1))
    assert bot.sent == []


async def test_what_ends_together_is_one_message(bot, db):
    await report(item("2027-01-17", "Claude <Zima>"), item("2027-01-17", "Repositories"), item("2027-03-01", "Later"))
    await deadlines.run(at(NOW))
    [message] = bot.sent
    assert "2" in message["text"].splitlines()[0]
    assert "Claude &lt;Zima&gt;" in message["text"] and "Repositories" in message["text"]
    assert "Later" not in message["text"]


async def test_a_renewed_one_says_so_once_and_starts_over(bot, db):
    await report(item("2027-01-10"))
    await deadlines.run(at(NOW))
    await report(item("2027-02-10"))
    await deadlines.run(at(NOW, 13))
    await deadlines.run(at(NOW, 14))
    assert len(bot.sent) == 2 and "продлено, теперь до 10 фев 2027" in bot.sent[-1]["text"]
    await deadlines.run(at(date(2027, 1, 27)))
    assert len(bot.sent) == 3 and "через 14 дн." in bot.sent[-1]["text"]


async def test_a_date_put_off_a_little_is_said_at_its_next_step(bot, db):
    await report(item("2027-01-04"))
    await deadlines.run(at(NOW))
    await report(item("2027-01-13"))           # 10 days: inside the first step, neither renewed nor new
    await deadlines.run(at(NOW, 13))
    assert len(bot.sent) == 1
    await deadlines.run(at(date(2027, 1, 6)))
    assert len(bot.sent) == 2 and "через 7 дн." in bot.sent[-1]["text"]


async def test_a_message_that_did_not_go_is_owed(bot, db, monkeypatch):
    real = deadlines.notifier.send

    async def lost(*a, **k):
        return False
    await report(item("2027-01-10"))
    monkeypatch.setattr(deadlines.notifier, "send", lost)
    await deadlines.run(at(NOW))
    assert await get_state("deadlines_said") is None
    monkeypatch.setattr(deadlines.notifier, "send", real)
    await deadlines.run(at(NOW, 13))
    assert len(bot.sent) == 1
    await report(item("2027-03-10"))
    monkeypatch.setattr(deadlines.notifier, "send", lost)
    await deadlines.run(at(NOW, 14))
    monkeypatch.setattr(deadlines.notifier, "send", real)
    await deadlines.run(at(NOW, 15))
    assert "продлено" in bot.sent[-1]["text"]


async def test_a_machine_that_went_silent_does_not_silence_its_dates(bot, db):
    await report(item("2027-01-17"))
    raw = json.loads(await get_state("hb_status:home"))
    await set_state("hb_status:home", json.dumps({**raw, "at": "2026-12-01T00:00:00+00:00"}))
    await deadlines.run(at(NOW))
    assert "Claude" in bot.sent[-1]["text"]


@pytest.mark.parametrize("later", ["2027-01-17", "2027-07-01"])
async def test_two_lines_of_one_name_keep_their_own_steps(bot, db, later):
    await report(item("2027-01-05", name="Token"), item(later, name="Token"))
    for hour in (12, 13, 14):
        await deadlines.run(at(NOW, hour))
    assert len(bot.sent) == 1 and len(await deadlines.known()) == 2


async def test_a_date_missing_from_the_first_of_two_namesakes_moves_nothing(bot, db):
    lines = item("2027-01-05", name="Token"), item("2027-07-01", name="Token")
    await report(*lines)
    await deadlines.run(at(NOW))
    await report(item(None, name="Token"), lines[1])
    await deadlines.run(at(NOW, 13))
    await report(*lines)
    await deadlines.run(at(NOW, 14))
    assert len(bot.sent) == 1


async def test_a_date_missing_from_one_report_is_not_said_again(bot, db):
    await report(item("2027-01-05"))
    await deadlines.run(at(NOW))
    await report(item(None))                   # the machine could not read the date this time
    await deadlines.run(at(NOW, 13))
    await report(item("2027-01-05"))
    await deadlines.run(at(NOW, 14))
    assert len(bot.sent) == 1


async def test_a_removed_job_takes_its_dates_with_it(bot, db):
    await report(item("2027-01-05"))
    await deadlines.run(at(NOW))
    await settings.remove_heartbeat_job("home")
    assert await deadlines.known() == []
    await deadlines.run(at(NOW + timedelta(days=deadlines.FORGET_DAYS)))
    assert "home" in await get_state("deadlines_said")
    await deadlines.run(at(NOW + timedelta(days=deadlines.FORGET_DAYS + 1)))
    assert await get_state("deadlines_said") == "{}" and len(bot.sent) == 1


@pytest.mark.parametrize("broken", ["", "[]", "{", '{"a": 5}', '{"a": ["x", "2027-01-01"]}'])
async def test_a_broken_memory_is_an_empty_one(bot, db, broken):
    await set_state("deadlines_said", broken)
    await report(item("2027-01-05"))
    await deadlines.run(at(NOW))
    assert len(bot.sent) == 1


# ── The file ─────────────────────────────────────────────────────────────────

FILE = """
[[subscription]]
name = "Example VPS"
remind = false
"""


def test_the_file_names_deadlines_and_a_broken_one_is_skipped_by_reason():
    found = register.parse(FILE + """
[[deadline]]
name = "Mirror   token"
until = 2027-12-20
todo = "issue a new one"
url = "https://example.com/tokens"

[[deadline]]
name = "mirror token"
until = 2027-12-21

[[deadline]]
until = 2027-12-20

[[deadline]]
name = "No date"

[[deadline]]
name = "Bad link"
until = 2027-12-20
url = "http://example.com"

[[deadline]]
name = "Bad words"
until = 2027-12-20
todo = 5
""", NOW)
    assert found.deadlines == [{"name": "Mirror token", "until": "2027-12-20", "todo": "issue a new one",
                                "url": "https://example.com/tokens"}]
    assert found.skipped == [["mirror token", "dup"], ["deadline #3", "noname"], ["No date", "nountil"],
                             ["Bad link", "url"], ["Bad words", "todo"]]
    assert {reason for _, reason in found.skipped} <= register.SKIPS.keys()


def test_too_many_deadlines_of_the_file_are_named():
    text = FILE + "".join(f'[[deadline]]\nname = "D{n}"\nuntil = 2027-12-20\n' for n in range(register.MAX_DEADLINES + 1))
    found = register.parse(text, NOW)
    assert len(found.deadlines) == register.MAX_DEADLINES and found.skipped == [["D30", "manydeadlines"]]


@pytest.mark.parametrize(("value", "skipped"), [
    ('deadline = "x"', [["deadline", "brackets"]]),
    ("deadline = [1, 2]", [["deadline #1", "noname"], ["deadline #2", "noname"]]),
])
def test_a_deadline_that_is_no_table_breaks_nothing_and_is_named(value, skipped):
    found = register.parse(value + FILE, NOW)
    assert found.deadlines == [] and found.skipped == skipped


def test_single_brackets_are_named_not_lost():
    found = register.parse(FILE + '[deadline]\nname = "Mirror token"\nuntil = 2027-01-10\n', NOW)
    assert found.deadlines == [] and found.skipped == [["deadline", "brackets"]]
    assert "[[deadline]]" in register.skip_words("brackets")


async def test_a_deadline_of_the_file_is_reminded_with_its_link(bot, db, monkeypatch):
    async def fetch(*a, **k):
        return FILE + '[[deadline]]\nname = "Mirror token"\nuntil = 2027-01-10\nurl = "https://example.com/tokens"\n'
    monkeypatch.setattr(register, "fetch", fetch)
    await integrations.set_value("billing_register", "someone/notes:payments.toml")
    await register.sync()
    await deadlines.run(at(NOW))
    assert "Mirror token" in bot.sent[-1]["text"]
    assert [b.url for row in bot.sent[-1]["reply_markup"].inline_keyboard for b in row] == ["https://example.com/tokens"]
    # The file is no longer read: its dates go with it.
    await integrations.set_value("billing_register", None)
    assert await deadlines.known() == []


# ── The bot's own tokens ─────────────────────────────────────────────────────

@pytest.mark.parametrize(("header", "day"), [
    ("2027-01-10 09:30:00 UTC", "2027-01-10"), ("2027-01-10 09:30:00 +0300", "2027-01-10"),
    ("2027-01-10 09:30:00 -0500", "2027-01-10"), (None, None)])
async def test_github_names_the_end_of_the_token_with_its_answer(db, monkeypatch, cfg, header, day):
    cfg(timezone="UTC")

    async def answer(request):
        return web.json_response({"data": {"viewer": {"login": "me"}}},
                                 headers={github.TOKEN_END: header} if header else {})
    app = web.Application()
    app.router.add_post("/graphql", answer)
    await integrations.set_value("github_token", "ghp_" + "x" * 20)
    async with TestServer(app) as server:
        monkeypatch.setattr(github, "GRAPHQL", f"http://127.0.0.1:{server.port}/graphql")
        async with github.aiohttp.ClientSession() as session:
            await github._graphql(session, "query { viewer { login } }", token="another, only being tried")
            assert await integrations.token_end("github") is None
            await github._graphql(session, "query { viewer { login } }")
    assert await integrations.token_end("github") == day
    assert [d.key for d in await deadlines.known()] == (["token:github"] if day else [])


async def test_a_header_that_is_no_date_does_not_break_the_call(db, caplog):
    await integrations.set_value("github_token", "ghp_" + "x" * 20)
    await integrations.set_token_end("github", date(2027, 1, 10), integrations.github_token())
    await github._note_token_end("whenever", integrations.github_token())
    assert await integrations.token_end("github") == "2027-01-10"
    assert "whenever" not in caplog.text


async def test_cloudflare_is_asked_once_a_day_about_its_token(bot, db, monkeypatch):
    asked, answer = [], {"status": "active", "expires_on": "2027-01-10T12:00:00Z"}

    async def get(session, path, need, **params):
        asked.append(path)
        if isinstance(answer.get("raise"), Exception):
            raise answer["raise"]
        return answer, {}
    monkeypatch.setattr(cloudflare, "get", get)
    await deadlines.run(at(NOW))
    assert asked == []                                   # no token, nothing to ask about
    await integrations.set_value("cf_api_token", "x" * 40)
    await deadlines.run(at(NOW, 13))
    await deadlines.run(at(NOW, 14))
    assert asked == ["/user/tokens/verify"] and "Cloudflare" in bot.sent[-1]["text"]
    # Another token: asked again at once; one without an end has no date.
    del answer["expires_on"]
    await integrations.set_value("cf_api_token", "y" * 40)
    assert await integrations.token_end("cloudflare") is None
    await deadlines.run(at(NOW, 15))
    assert len(asked) == 2 and await deadlines.known() == []
    # No answer: again in an hour; a refusal: tomorrow.
    for refused, times in ((False, 2), (True, 1)):
        await set_state("deadlines_cf", None)
        answer["raise"] = cloudflare.CloudflareError("no", refused=refused)
        asked.clear()
        await deadlines.run(at(NOW, 16))
        await deadlines.run(at(NOW, 17))
        assert len(asked) == times


async def test_a_token_of_an_account_is_asked_about_at_its_account(bot, db, monkeypatch):
    asked, account_answers = [], True

    async def get(session, path, need, **params):
        asked.append(path)
        if path.startswith("/user") or not account_answers and "/tokens/" in path:
            raise cloudflare.CloudflareError("no", refused=True)
        if path.startswith("/zones/"):
            return {"name": "example.com", "account": {"id": "acc1"}}, {}
        return {"status": "active", "expires_on": "2027-01-10T12:00:00Z"}, {}
    monkeypatch.setattr(cloudflare, "get", get)
    cloudflare.forget()
    await report(item(None))
    await integrations.set_value("cf_api_token", "x" * 40)
    # No Zone ID, no account: the page says the end is not known.
    await deadlines.run(at(NOW))
    assert asked == ["/user/tokens/verify"] and await deadlines.known() == []
    [line] = await entries()
    assert line.startswith("⚠️") and "Cloudflare" in line
    assert "Нужно от тебя" not in (await menu.build_main_menu())[0]       # said on the page, not a thing to do
    await integrations.set_value("cf_zone_id", "a" * 32)
    await set_state("deadlines_cf", None)
    await deadlines.run(at(NOW, 13))
    assert asked[-1] == "/accounts/acc1/tokens/verify"
    line = (await entries())[0]
    assert "10 янв" in line and not any("⚠️" in x for x in await entries())
    # Refused there too: the last answer stays; with none — said again.
    account_answers = False
    await deadlines.run(at(NOW + timedelta(days=1)))
    assert await integrations.token_end("cloudflare") == "2027-01-10"
    await integrations.set_value("cf_api_token", "y" * 40)
    await deadlines.run(at(NOW + timedelta(days=1), 13))
    assert "⚠️" in (await entries())[0]


async def test_what_was_said_about_a_token_is_not_said_of_the_next_one(db, cfg):
    # Replaced while the answer was on its way.
    await integrations.set_value("github_token", "ghp_new")
    await integrations.set_token_end("github", date(2027, 1, 10), "ghp_old")
    assert await integrations.token_end("github") is None
    # Replaced in .env between two starts.
    await integrations.set_value("github_token", None)
    cfg(github_token="ghp_one")
    await integrations.set_token_end("github", date(2027, 1, 10), "ghp_one")
    assert await integrations.token_end("github") == "2027-01-10"
    cfg(github_token="ghp_two")
    assert await integrations.token_end("github") is None and await deadlines.known() == []
    assert "ghp_" not in await get_state("token_end:github")


@pytest.mark.parametrize("refused", [False, True])
async def test_a_cloudflare_token_replaced_while_it_was_asked_about(bot, db, monkeypatch, refused):
    asked = []

    async def get(session, path, need, **params):
        asked.append(integrations.cf_api_token()[0])
        if len(asked) == 1:
            await integrations.set_value("cf_api_token", "y" * 40)
            if refused:
                raise cloudflare.CloudflareError("no", refused=True)
        return {"status": "active", "expires_on": f"2027-01-{9 + len(asked)}T12:00:00Z"}, {}
    monkeypatch.setattr(cloudflare, "get", get)
    await integrations.set_value("cf_api_token", "x" * 40)
    await deadlines.run(at(NOW))
    assert await deadlines.known() == [] and await entries() == []
    await deadlines.run(at(NOW, 13))
    assert asked == ["x", "y"] and await integrations.token_end("cloudflare") == "2027-01-11"


async def test_a_switched_off_connection_has_no_deadline(db):
    await integrations.set_value("github_token", "ghp_" + "x" * 20)
    await integrations.set_token_end("github", date(2027, 1, 10), integrations.github_token())
    assert len(await deadlines.known()) == 1
    await integrations.switch_off("github_token")
    assert await deadlines.known() == []


# ── The screens ──────────────────────────────────────────────────────────────

async def test_the_main_screen_names_what_ends_soon_else_the_nearest(db):
    await settings.add_heartbeat_job("home", 1440)
    text, _ = await menu.build_main_menu()
    assert text.endswith("✅ Сроки · пока нет")
    await report(item("2027-02-20", "Far"), item("2027-06-20", "Farther"))
    text, _ = await menu.build_main_menu()
    assert text.endswith("✅ Сроки · ближайший 20 фев") and "Нужно от тебя" not in text
    await report(item("2027-01-10", "Soon"), item("2027-06-20", "Farther"))
    text, _ = await menu.build_main_menu()
    assert text.startswith("🟠 Нужно от тебя: 1") and "🟠 Home · Soon — закончится через 7 дн., 10 янв" in text
    assert text.endswith("🟠 Сроки · ближайший 10 янв")


async def test_a_date_is_on_the_main_screen_before_the_first_site(db):
    text, kb = await menu.build_main_menu()
    assert "Сроки" not in text
    await integrations.set_value("github_token", "ghp_" + "x" * 20)
    await integrations.set_token_end("github", date(2027, 1, 10), integrations.github_token())
    text, kb = await menu.build_main_menu()
    assert text.startswith("👋") and "📅 Сроки · ближайший 10 янв" in text and "📅 Сроки" in buttons(kb)


async def test_the_main_screen_keeps_to_the_first_things_but_counts_them_all(db):
    await report(*(item("2027-01-10", f"Key {n}") for n in range(8)))
    text, _ = await menu.build_main_menu()
    assert "Key 4" in text and "Key 5" not in text and "… и ещё 3" in text
    assert text.startswith("🟠 Нужно от тебя: 8")


async def test_a_date_on_a_line_that_is_a_problem_already_is_one_thing(db):
    await report({**item("2027-01-01"), "level": "warning"})
    text, _ = await menu.build_main_menu()
    assert text.startswith("🟠 Нужно от тебя: 1")


async def test_what_cloudflare_did_not_say_stands_beside_a_date(db):
    await report(item("2027-01-10"))
    await integrations.set_value("cf_api_token", "x" * 40)
    await set_state("deadlines_cf", f"2027-01-03 {integrations.token_mark('x' * 40)} refused")
    assert [line[0] for line in await entries()] == ["🟠", "⚠"]


async def many(until: str):
    for job in ("one", "two", "three"):
        await report(*(item(until, f"{job} {n:02} " + "&" * 30, todo="x" * 118) for n in range(16)), job=job)


async def test_a_long_list_goes_in_whole_messages_and_only_what_went_is_said(bot, db, monkeypatch):
    await many("2027-01-10")
    names = [d.name for d in await deadlines.known()]
    went, real = [], deadlines.notifier.send

    async def send(text, *args, **kwargs):
        went.append(text)
        return len(went) != 2 and await real(text, *args, **kwargs)     # the second did not go
    monkeypatch.setattr(deadlines.notifier, "send", send)
    await deadlines.run(at(NOW))
    first = len(went)
    assert first > 2 and all(len(text) <= 3996 for text in went)
    assert all(sum(esc(name) in text for text in went) == 1 for name in names)
    await deadlines.run(at(NOW, 13))
    assert len(went) == first + 1 and went[-1] == went[1]
    await deadlines.run(at(NOW, 14))
    assert len(went) == first + 1
    # Renewed: the same.
    went.clear()
    await many("2027-08-10")
    await deadlines.run(at(NOW, 15))
    assert len(went) > 1 and all(len(text) <= 3996 for text in went)
    assert all(sum(esc(name) in text for text in went) == 1 for name in names)


async def test_a_long_list_has_pages(db):
    await many("2027-01-10")
    names, seen, page = [esc(d.name) for d in await deadlines.known()], "", 0
    while True:
        text, kb = await blocks.ends_page(page)
        assert len(text) <= 3996 and f"страница {page + 1} из" in text and ("◀" in buttons(kb)) == (page > 0)
        seen += text
        if "▶" not in buttons(kb):
            break
        page += 1
    assert page and all(seen.count(name) == 1 for name in names)
    assert await blocks.ends_page(99) == await blocks.ends_page(page)       # the list got shorter meanwhile
    for data in ("blk:ends", "blk:ends:1", "blk:ends:x"):
        await blocks.cb_ends(FakeCall(data))


async def test_the_page_lists_every_date_and_what_to_do_about_the_near_ones(db):
    text, _ = await blocks.ends_page()
    assert "Сроков пока нет" in text
    await report(item("2027-06-20", "Far", todo="later"), item("2027-01-02", "Over", todo="log in"))
    call = FakeCall("blk:ends")
    await blocks.cb_ends(call)
    text, _ = await blocks.ends_page()
    assert text.index("🟠 2 янв 2027 · <b>Home · Over</b>") < text.index("✅ 20 июн 2027 · <b>Home · Far</b>")
    assert "Что сделать: log in." in text and "later" not in text


@pytest.fixture
def english():
    i18n.set_language("en")
    yield
    i18n.set_language("ru")


async def test_english(bot, db, english):
    await integrations.set_value("github_token", "ghp_" + "x" * 20)
    texts = []
    for day in ("2027-01-02", "2027-01-03", "2027-01-04", "2027-01-10", "2027-05-10"):
        await integrations.set_token_end("github", date.fromisoformat(day), integrations.github_token())
        await set_state("deadlines_said", None)
        await deadlines.run(at(NOW))
        texts += [(await blocks.ends_page())[0], (await menu.build_main_menu())[0]]
    await report(item("2027-01-05", "A"), item("2027-01-05", "B"))
    await deadlines.run(at(NOW, 13))
    await report(item("2027-05-05", "A"), item("2027-05-05", "B"))
    await deadlines.run(at(NOW, 14))
    texts += [m["text"] for m in bot.sent]
    assert len(bot.sent) == 6
    assert not [t for t in texts if re.search("[А-Яа-яЁё]", t)]


async def test_what_was_said_stays_out_of_the_sunday_copy(bot, db, tmp_path):
    await report(item("2027-01-05"))
    await deadlines.run(at(NOW))
    await integrations.set_value("github_token", "ghp_" + "x" * 20)
    await integrations.set_token_end("github", date(2027, 1, 10), integrations.github_token())
    await set_state("deadlines_cf", "2027-01-03 0123456789ab")
    copy = tmp_path / "copy.db"
    await shareable_copy(str(copy))
    with sqlite3.connect(copy) as conn:
        assert conn.execute("SELECT count(*) FROM bot_state WHERE key LIKE 'deadlines_%' OR key LIKE 'token_end:%'").fetchone() == (0,)


# ── A report whose work does not finish names what it complains of ───────────

async def test_an_unfinished_work_names_the_orange_lines_of_its_report(bot, db):
    await settings.add_heartbeat_job("copies", 1440)
    old = datetime.now(UTC) - timedelta(days=3)
    await set_state("hb_added:copies", (old - timedelta(days=9)).isoformat())
    conn = await db.get_db()
    await conn.execute("INSERT INTO heartbeats (job, last_ping) VALUES (?, ?)", ("copies", f"{old:%Y-%m-%d %H:%M:%S}"))
    await conn.commit()
    await report({"name": "Time <Machine>", "level": "warning", "text": "8 days old"}, item(None), job="copies")
    await scheduler.run_heartbeat_watch()
    text = bot.sent[-1]["text"]
    assert "В её отчёте:" in text and "🟠 Time &lt;Machine&gt; — 8 days old" in text
    assert "Посмотри её лог" not in text
