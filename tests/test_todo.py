"""📋 «Дела»: what waits for the owner, the three answers, what comes back
and when, and the reminders of a payment switched off and on again."""

import dataclasses
import json
from datetime import UTC, datetime, timedelta

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from conftest import FakeCall, buttons

from db.database import get_state, set_state
from handlers import about, blocks, heartbeats, menu, overview, seo, todo
from handlers import billing as bill_screens
from monitors import links_checker, reach
from reports import scheduler
from services import (
    billing,
    deadlines,
    findings,
    maintenance,
    notifier,
    register,
    secrets,
    settings,
    sitestatus,
)
from services import heartbeats as jobs
from services import todo as marks
from utils.clock import utcnow
from web import webhook


async def reporting(job: str = "nas", *items: dict, **more):
    await settings.add_heartbeat_job(job, 1440)
    await jobs.save_status(job, jobs.parse_status({"title": "NAS", "items": list(items), **more}))


def line(name: str, level: str = "warning", text: str = "88 %", **more) -> dict:
    return {"name": name, "level": level, "text": text, **more}


async def things():
    return (await todo._now())[0]


async def press(what: str, tag: str) -> FakeCall:
    call = FakeCall(f"todo:{what}:{tag}" if what else f"todo:{tag}")
    await (todo.cb_answer if what else todo.cb_card)(call)
    return call


async def test_the_list_is_worst_first_and_each_thing_has_a_card(bot, db):
    text, kb = await todo.page()
    assert "✅ Делать ничего не нужно." in text and buttons(kb) == ["🏠 Главная"]
    await reporting("nas", line("Диск", until="2099-01-01", todo="удали старое"), line("RAID", "critical", "диск выпал"), line("Память", "ok"))
    text, kb = await todo.page()
    assert "1. 🔴 NAS: RAID — диск выпал\n2. 🟠 NAS: Диск — 88 %" in text and "Память" not in text
    assert buttons(kb) == ["1. 🔴 NAS: RAID", "2. 🟠 NAS: Диск", "🏠 Главная"]
    call = await press("", (await things())[1].tag)
    assert call.message.texts[-1] == "🟠 <b>NAS: Диск</b>\n88 %\n\nЧто сделать: удали старое."
    assert buttons(call.message.markups[-1]) == ["🔍 Подробно", "✅ Сделал", "🕘 Напомнить позже", "🚫 Не надо", "← Дела"]


async def test_done_is_quiet_for_a_day_later_till_the_morning_never_till_it_is_worse(bot, db):
    await reporting("nas", line("A"), line("B"), line("C"))
    a, b, c = await things()
    await press("done", a.tag)
    call = await press("later", b.tag)
    assert "Когда напомнить?" in call.message.texts[-1]
    assert buttons(call.message.markups[-1]) == ["🕘 Завтра утром", "🗓 Через неделю", "📆 Через месяц", "← Назад"]
    await press("d7", b.tag)
    call = await press("never", c.tag)
    assert "✅ Делать ничего не нужно." in call.message.texts[-1] and "💤 Отложено: 3" in buttons(call.message.markups[-1])
    found = await marks.marks()
    assert timedelta(hours=23) < datetime.fromisoformat(found[a.key]["until"]) - utcnow() <= timedelta(days=1)
    back = datetime.fromisoformat(found[b.key]["until"])
    assert (back.date(), back.hour, back.minute) == (billing.today() + timedelta(days=7), 0, 0)
    assert found[c.key]["until"] is None
    header, kb = await menu.build_main_menu()
    assert header.startswith("✅ Новых дел нет · отложено: 3") and "💤 Отложено: 3" in buttons(kb)
    text, _ = await todo.aside_page()
    assert text.count("вернётся ") == 2 and "молчу, пока не станет хуже" in text

    await reporting("nas", line("A"), line("B"), line("C", "critical"))
    assert [x.title for x in await things()] == ["NAS: C"]              # worse than it was: back at once
    call = FakeCall("todo:back")
    await todo.cb_back(call)
    assert len(await things()) == 3


@pytest.mark.parametrize(("mark", "icon", "hidden"), [
    (None, "🟠", False), ({"icon": "🟠", "until": None}, "🟠", True), ({"icon": "🟠", "until": None}, "🔴", False),
    ({"icon": "🔴", "until": None}, "🟠", True), ({"icon": "🟠", "until": "2020-01-01T00:00:00+00:00"}, "🟠", False),
    ({"icon": "🟠", "until": "2999-01-01T00:00:00+00:00"}, "🟠", True)])
def test_what_an_answer_hides(mark, icon, hidden):
    assert marks.hidden(mark, icon) is hidden


async def test_an_answer_to_a_thing_that_is_gone(bot, db):
    call = await press("done", "0" * 12)
    assert call.answers and "✅ Делать ничего не нужно." in call.message.texts[-1] and await marks.marks() == {}


async def test_an_old_button_of_a_thing_with_another_reason(bot, db):
    old = marks.Thing("job:nas:silent", "🟠", "machines", "NAS", "молчит", None, "")
    new = marks.Thing("job:nas:unfinished", "🟠", "machines", "NAS", "молчит", None, "")
    other = marks.Thing("job:mini:silent", "🟠", "machines", "Mini", "молчит", None, "")
    assert old.tag != new.tag and old.tag[:6] == new.tag[:6] != other.tag[:6]
    for kind in ("conn", "container"):
        a, worse, b = (marks.Thing(f"own:{kind}:{x}", "🟠", "bots", "", "").tag for x in ("a", "a:refused", "b"))
        assert a != worse and a[:6] == worse[:6] != b[:6]


async def test_a_vulnerability_nobody_was_told_of_is_news(bot, db, monkeypatch):
    monkeypatch.setattr(todo, "config", dataclasses.replace(todo.config, dependency_watch=True))
    await set_state("deps:vulns_alerted", "CVE-1")
    for ids, said in ((["CVE-1"], True), (["CVE-2"], False), (["CVE-1", "CVE-2"], False)):
        await set_state("deps:last_check", json.dumps({"vulns": {"aiohttp": ids}}))
        assert [x.said for x in await things()] == [said]


async def test_a_site_that_breaks_otherwise_is_a_new_thing(bot, db):
    """«Не надо» is said about one trouble, not about the site for ever; its numbers may change."""
    assert todo._same("2 помехи в поиске") == todo._same("3 помехи в поиске") == todo._same("1 помеха в поиске") != todo._same("сертификат через 5 дн.")
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "avail", status="down", ms=None, error="HTTP 502")
    [x] = await things()
    assert x.key == f"site:{sid}:{todo._same(x.words)}!" and x.section == "sites" and x.callback == f"check_site:{sid}"


async def test_the_answers_are_tidied_once_their_thing_is_long_gone(db):
    await marks.hide("a", "🟠", None)
    await marks.hide("b", "🟠", None)
    await marks.hide("c", "🟠", utcnow() - timedelta(minutes=1))
    await marks.remember([("a", "🟠"), ("x", "🟠")])
    assert await marks.tidy(["a"]) == set()
    assert set(await marks.marks()) == {"a", "b"}                       # «b» may be back in a day or two
    assert await marks.new([("a", "🟠"), ("x", "🟠"), ("a", "🔴")]) == {"a", "x"}
    found = await marks.marks()
    found["b"]["seen"] = (utcnow() - timedelta(days=4)).isoformat()
    await set_state(marks.MARKS, json.dumps(found))
    await marks.tidy(["a"])
    assert set(await marks.marks()) == {"a"}


async def test_a_broken_state_is_an_empty_one(db):
    for junk in ("{", "[]", '{"a": 1}'):
        await set_state(marks.MARKS, junk)
        assert await marks.marks() == {}


async def test_the_lines_of_one_report_are_one_thing(bot, db):
    await reporting("nas", line("A"), line("RAID", "critical", "выпал диск"), line("B"), line("Ключ", until="2099-01-01"),
                    line("C", text="плохо"), line("D"), line("E"), line("Копия", text="старая"))
    text, kb = await todo.page()
    assert text.split("\n")[2:6] == ["1. 🔴 NAS: RAID — выпал диск", "2. 🟠 NAS — 6 замечаний: A, B, C, D и ещё 2",
                                     "3. 🟠 NAS: Ключ — 88 %", ""]
    assert (await menu.build_main_menu())[0].startswith("🔴 Нужно от тебя: 3")
    tag = kb.inline_keyboard[1][0].callback_data.split(":")[1]
    call = await press("", tag)
    assert call.message.texts[-1] == "🟠 <b>NAS</b>\n🟠 A — 88 %\n🟠 B — 88 %\n🟠 C — плохо\n🟠 D — 88 %\n🟠 E — 88 %\n🟠 Копия — старая"
    call = await press("never", tag)
    assert "2. 🟠 NAS: Ключ" in call.message.texts[-1] and "💤 Отложено: 1" in buttons(call.message.markups[-1])
    assert set(await marks.marks()) == {f"report:nas:{x}" for x in (*"ABCDE", "Копия")}     # each line keeps its own answer
    assert (await todo.aside_page())[0].count("молчу") == 1

    await reporting("nas", line("A"), line("B", "critical"), line("F"))         # one is worse, one is new
    assert sorted(x.title for x in await things()) == ["NAS: B", "NAS: F"]
    await todo.cb_back(FakeCall("todo:back"))
    call = await press("", tag)                 # an old button: the lines are others now
    assert "Дело изменилось" in call.answers[-1] and "🔴 <b>NAS: B</b>" in call.message.texts[-1]     # the worst of them
    await reporting("nas", line("F"))
    call = await press("done", tag)
    assert "<b>NAS: F</b>" in call.message.texts[-1]


async def test_a_button_of_a_line_that_became_red_opens_it(bot, db):
    await reporting("nas", line("A"), line("B"))
    _, kb = await todo.page()
    both = kb.inline_keyboard[0][0].callback_data.split(":")[1]
    one = (await things())[1].tag
    await reporting("nas", line("A", "ok"), line("B", "critical"))
    for tag in (both, one):
        call = await press("", tag)
        assert call.message.texts[-1].startswith("🔴 <b>NAS: B</b>")


async def test_a_card_that_has_no_room_has_not_shown_the_rest(bot, db):
    await reporting("nas", *(line(f"{x}{'&' * 38}", text="&" * 120) for x in "ABCDEFGHIJKLMNOP"))
    [x] = (await todo.folded(await overview.gather()))[0]
    call = await press("", x.tag)
    text = call.message.texts[-1]
    left = await marks.new(marks.seen([x], 16))
    assert len(text) < 3900 and 0 < len(left) < 16 and f"… и ещё {len(left)}" in text


async def test_a_line_behind_and_n_more_is_news_until_it_is_named(bot, db):
    await reporting("nas", *(line(x) for x in "ABCDE"))
    await menu.send_main_menu(FakeCall("menu_main"))
    assert await marks.new([("report:nas:D", "🟠"), ("report:nas:E", "🟠")]) == {"report:nas:E"}
    await scheduler._morning_news()
    assert "NAS: E" in bot.sent[-1]["text"]
    await reporting("nas", *(line(x) for x in "ABCDEF"))
    _, kb = await todo.page()
    await press("", kb.inline_keyboard[0][0].callback_data.split(":")[1])
    assert not await marks.new([("report:nas:F", "🟠")])           # the card has them all


async def test_lines_put_off_to_different_days_are_apart(bot, db):
    await reporting("nas", line("A"), line("B"), line("C"))
    a, b, c = await things()
    await press("never", a.tag)
    await press("never", b.tag)
    await press("d7", c.tag)
    text, _ = await todo.aside_page()
    assert "NAS — 2 замечания: A, B\n   ↳ молчу" in text and "NAS: C — 88 %\n   ↳ вернётся" in text


async def test_a_screen_that_did_not_arrive_was_not_seen(bot, db, monkeypatch):
    await reporting("nas", line("A"))

    async def lost(*a, **kw):
        raise RuntimeError("no network")
    for module, open_it in ((todo, lambda: todo.cb_page(FakeCall("todo"))), (menu, lambda: menu.send_main_menu(FakeCall("menu_main")))):
        with monkeypatch.context() as m:
            m.setattr(module, "render", lost)
            m.setattr(todo.open_page, "__defaults__", (0, "", lost))
            with pytest.raises(RuntimeError):
                await open_it()
        assert await marks.new([("report:nas:A", "🟠")])
    await menu.send_main_menu(FakeCall("menu_main"))
    assert not await marks.new([("report:nas:A", "🟠")])


async def test_the_morning_has_seen_only_what_fits(bot, db):
    for i in range(6):
        await reporting(f"nas{i}", *(line(f"{n}" * 40) for n in range(5)), title=f"{i}" * 40)
    sent = len(bot.sent)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(scheduler, "MORNING_CHARS", 500)
        await scheduler._morning_news()
    [message] = bot.sent[sent:]
    assert "🌅 Новое к утру: 6" in message["text"] and "2. " in message["text"] and "3. " not in message["text"]
    assert "… и ещё 4" in message["text"] and "(6)" in buttons(message["reply_markup"])[0]
    assert len(await marks.new(marks.seen(await things()))) == 22


async def test_the_list_turns_its_pages(bot, db):
    for i in range(todo.PER_PAGE + 2):
        await reporting(f"nas{i}", line("L"))
    text, kb = await todo.page()
    assert f"{todo.PER_PAGE}. " in text and "▶" in buttons(kb) and "◀" not in buttons(kb)
    call = FakeCall("todo:p:1")
    await todo.cb_turn(call)
    assert f"\n{todo.PER_PAGE + 1}. " in call.message.texts[-1] and "◀" in buttons(call.message.markups[-1])


# ── Payments ─────────────────────────────────────────────────────────────────

async def test_paid_from_the_list_moves_the_date(bot, db):
    due = billing.today() + timedelta(days=2)
    s = await billing.add("VPN", "$5", due, due.day, 1, None)      # a month on: outside the list whatever today is
    [x] = await things()
    assert x.section == "ends" and "🔕 Не напоминать" in buttons(todo.card(x)[1])
    call = await press("done", x.tag)
    assert "«VPN»: записал. Следующее списание" in call.message.texts[-1]
    assert (await billing.services())[0].due > s.due and await things() == []


async def test_reminders_of_a_payment_go_off_and_on(bot, db):
    await billing.add("VPN", "$5", billing.today() + timedelta(days=2), 1, 1, None)
    [x] = await things()
    await press("never", x.tag)
    assert await things() == [] and await billing.quiet() == {billing.key("VPN")}
    text, _ = await blocks.ends_page()
    assert "🔕 " in text and "<b>VPN</b>" in text                        # still in the dates
    bot.sent.clear()
    await billing.run()
    assert bot.sent == []

    call = FakeCall("bill:bells")
    await bill_screens.cb_bells(call)
    assert buttons(call.message.markups[-1])[0] == "🔕 VPN"
    data = call.message.markups[-1].inline_keyboard[0][0].callback_data
    call = FakeCall(data)
    await bill_screens.cb_bell(call)
    assert buttons(call.message.markups[-1])[0] == "🔔 VPN" and await billing.quiet() == set()
    assert len(await things()) == 1


async def test_a_charge_of_the_file_is_said_once_and_can_be_silenced(bot, db, monkeypatch):
    """remind = false: charged by itself. Three days before it is a thing, unless its bell is off."""
    due = billing.today() + timedelta(days=2)
    state = {"silent": [{"name": "Mail", "amount": "$4", "next": str(due), "months": 1}]}

    async def cache():
        return state
    monkeypatch.setattr(register, "configured", lambda: True)
    monkeypatch.setattr(register, "cache", cache)
    [x] = [x for x in await things() if x.title == "Mail"]
    assert x.todo.startswith("спишется само") and x.said
    await press("never", x.tag)
    assert [x for x in await things() if x.title == "Mail"] == []


# ── Sections ─────────────────────────────────────────────────────────────────

async def test_a_job_moves_to_another_section(bot, db):
    await settings.add_heartbeat_job("archive", 1440)
    assert await overview.section_of("archive") == "bots"
    call = FakeCall("hs::archive")
    await heartbeats.cb_section(call)
    assert [b.split()[-1] for b in buttons(call.message.markups[-1])[:3]] == ["Боты", "Машины", "Копии"]
    await heartbeats.cb_section(FakeCall("hs:c:archive"))
    assert await overview.section_of("archive") == "copies"
    assert "archive" in (await blocks.copies_page())[0] and "archive" not in (await blocks.bots_page())[0]
    await overview.set_section("archive", "junk")
    assert await get_state("hb_section:archive") is None


@pytest.mark.parametrize(("item", "backup"), [
    ({"name": "Копия B2"}, True), ({"name": "Time Machine Nastya"}, True), ({"name": "Backup"}, True),
    ({"name": "Архив"}, True), ({"name": "Диск"}, False), ({"name": "Copyright"}, False),
    ({"name": "Диск", "topic": "backup"}, True), ({}, False)])
def test_which_line_is_a_copy(item, backup):
    assert overview.is_backup(item) is backup


async def test_home_goes_under_every_alert(bot, db):
    await notifier.send("🟠 test", notifier.Priority.NORMAL)
    assert bot.sent[-1]["home"] is True
    call = FakeCall(notifier.HOME_NEW)
    await menu.cb_home_below(call)
    assert call.message.texts                                            # below: the alert itself stays


async def put_off_till_now(key: str):
    found = await marks.marks()
    found[key]["until"] = (utcnow() - timedelta(minutes=1)).isoformat()
    await set_state(marks.MARKS, json.dumps(found))


@pytest.mark.parametrize("full", [False, True])
async def test_what_was_put_off_is_said_in_the_morning(bot, db, monkeypatch, full):
    """Even a thing the bot had written about by itself, in both kinds of morning."""
    monkeypatch.setattr(settings, "digest_full", lambda: full)
    await billing.add("Hetzner", "5 €", billing.today() + timedelta(days=2), 1, 1, None)
    [x] = await things()
    assert x.said
    await press("d1", x.tag)
    await put_off_till_now(x.key)

    async def refused(*args, **kwargs):
        return False
    real = notifier.send
    monkeypatch.setattr(notifier, "send", refused)
    await scheduler._morning_news(after_digest=full)               # did not go: owed
    monkeypatch.setattr(notifier, "send", real)
    await scheduler._morning_news(after_digest=full)
    assert len(bot.sent) == 1 and "Новое к утру: 1" in bot.sent[0]["text"] and "Hetzner" in bot.sent[0]["text"]
    await scheduler._morning_news(after_digest=full)
    assert len(bot.sent) == 1 and await marks.marks() == {}


async def test_what_sunday_says_of_the_addresses_waits_in_the_list(bot, db, monkeypatch):
    monkeypatch.setattr(todo.published.cloudflare, "configured", lambda: True)
    await set_state(todo.published.LAST, json.dumps({
        "unwatched": [{"key": "a.ex.test", "url": "https://a.ex.test", "sources": ["DNS"]}],
        "nowhere": [{"name": "old.ex.test", "target": "gone.test"}], "leftovers": [{"name": "k1.ex.test", "provider": "Zoho"}]}))
    assert [x.key.split(":")[1] for x in await things()] == ["unwatched", "nowhere", "leftovers"]
    await db.activate_or_create_site("https://a.ex.test")
    assert "unwatched" not in [x.key.split(":")[1] for x in await things()]
    await set_state(todo.published.LAST, json.dumps({"unwatched": [{"key": "b.ex.test/api/*", "url": "https://b.ex.test/api/", "sources": ["Worker"]}]}))
    assert [x.key.split(":")[1] for x in await things()] == ["unwatched"]
    await db.activate_or_create_site("https://b.ex.test/api/health")
    assert await things() == []                             # a check under the route covers it
    await set_state(todo.published.LAST, json.dumps({"nowhere": [{"name": "old.ex.test", "target": "gone.test"}]}))
    assert len(await things()) == 1
    monkeypatch.setattr(todo.published.cloudflare, "configured", lambda: False)
    assert await things() == []                             # nobody is left to say that it is mended


async def test_the_full_digest_leaves_nothing_unsaid(bot, db, monkeypatch):
    monkeypatch.setattr(todo.github, "available", lambda: True)
    await set_state("gh:last_report", json.dumps({"owner": "me", "vulns": {"me/bot": 1}}))
    await reporting("nas", line("Диск"))
    await scheduler._morning_news(after_digest=True)
    [sent] = bot.sent
    assert "Новое к утру: 1" in sent["text"] and "уязвимые пакеты" in sent["text"]       # the disk is a line of the digest


async def test_no_answer_outlives_its_trouble_in_the_full_digest(bot, db, monkeypatch):
    monkeypatch.setattr(settings, "digest_full", lambda: True)
    await reporting("nas", line("Диск"))
    await press("never", (await things())[0].tag)
    await reporting("nas", line("Диск", "ok"))
    found = await marks.marks()
    for mark in found.values():
        mark["seen"] = (utcnow() - timedelta(days=4)).isoformat()
    await set_state(marks.MARKS, json.dumps(found))
    await scheduler.send_morning_report()
    assert await marks.marks() == {}


async def down(db, sid: int, kind: str = "availability") -> int:
    await db.save_incident(sid, kind, "HTTP 502", "critical")
    return (await db.get_open_incident(sid, kind))["id"]


async def test_an_answer_about_a_site_that_is_down(bot, db):
    """«Не надо» stops «лежит уже…» too, and hides no other 🔴 of the site."""
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "avail", status="down", ms=None, error="HTTP 502")
    seo = await down(db, sid, "seo")
    [x] = await things()
    assert x.key == f"site:{sid}:seo{seo}!" and x.incident is None
    await press("never", x.tag)
    assert await things() == [] and await get_state(f"ack:{seo}") is None
    inc = await down(db, sid)
    [x] = await things()
    assert x.key == f"site:{sid}:availability{inc}!+seo{seo}!" and x.incident == inc
    await press("never", x.tag)
    assert await get_state(f"ack:{inc}") == scheduler.ACK_UNTIL_UP
    await todo.cb_back(FakeCall("todo:back"))
    assert await get_state(f"ack:{inc}") is None
    await press("d7", x.tag)
    assert datetime.fromisoformat(await get_state(f"ack:{inc}")) > datetime.now(UTC) + timedelta(days=5)
    await db.resolve_incident_by_id(seo)                    # less trouble: the answer holds, and is not tidied away
    assert await things() == [] and "вернётся" in (await todo.aside_page())[0]
    assert await marks.tidy([f"site:{sid}:availability{inc}!"]) == set() and len(await marks.marks()) == 1
    await down(db, sid, "ssl")                        # one more is news
    assert [y.key for y in await things()] == [f"site:{sid}:availability{inc}!+ssl!"]
    await db.resolve_incident(sid, "ssl")
    await db.resolve_incident_by_id(inc)
    again = await down(db, sid)                             # up and down again: another fall
    assert again != inc and [y.incident for y in await things()] == [again]


async def test_a_red_line_already_rung_about_is_not_morning_news(bot, db):
    await reporting("nas", line("RAID", "critical", "выпал диск"))
    await set_state("hb_report:nas", json.dumps({"line": "RAID"}))
    [job] = await jobs.job_states()
    assert (await things())[0].said is job.reporting
    assert await jobs.red_said("nas") == "RAID"
    await set_state("hb_report:nas", "{")
    assert await jobs.red_said("nas") is None


def test_a_line_may_say_it_is_a_copy():
    status = jobs.parse_status({"items": [line("B2", topic="backup"), line("C", topic="cats")]})
    assert [overview.is_backup(i) for i in status["items"]] == [True, False]


async def test_a_deadline_put_aside_as_a_line_of_a_report_is_not_said(bot, db, monkeypatch):
    until = (datetime.now() + timedelta(days=3)).date()
    await reporting("claude", line("Вход", until=until.isoformat()))
    [d] = await deadlines.known()
    assert deadlines._things(d) == [f"end:{d.key}", "report:claude:Вход"]
    await marks.hide("report:claude:Вход", "🟠", None)
    await deadlines.run(datetime.now().replace(hour=23))
    assert bot.sent == []


async def test_home_never_calls_a_stale_copy_fresh(bot, db):
    """A copy a bot reports about, and one the owner has put aside."""
    await reporting("nas", line("Копия B2", text="не было 9 дн"))
    def copies(v, *more):
        return next(x for x in menu.section_lines(v, *more) if "Копии" in x)
    v = await overview.gather()
    shown, aside = await todo.split(v)
    assert "🟠 Копии" in copies(v, shown, aside) and "все свежие" not in copies(v, shown, aside)
    for x in shown:
        await press("never", x.tag)
    shown, aside = await todo.split(v)
    assert "свежие" not in copies(v, shown, aside)


async def test_a_fresh_copy_is_not_its_namesakes_trouble(bot, db):
    """Two lines of one name: only the one that is a copy speaks on «Копии»."""
    items = [{"name": "Диск", "text": "88 %", "level": "warning"}, {"name": "Копия", "text": "9 дн", "level": "warning"},
             {"name": "Копия", "text": "сегодня", "level": "ok"}]
    await reporting("nas", *items)
    found = [(c.icon, c.words) for c in (await overview.gather()).copies if c.name == "NAS: Копия"]
    assert sorted(found) == sorted([("🟠", "9 дн"), ("✅", "сегодня")])


async def test_how_i_work_says_what_really_rings(db):
    assert "сменили настройки домена" in about.how_text()
    await settings.set_ring_only_down(True)
    assert "так ты выбрал" in about.how_text() and "сменили настройки домена" not in about.how_text()
    await settings.set_ring_only_down(False)


def test_an_answer_covers_the_same_fewer_or_milder_troubles():
    said = "site:1:seo4!+ssl5"
    assert all(marks.covers(said, k) for k in (said, "site:1:seo4!", "site:1:seo4", "site:1:ssl5"))
    assert not any(marks.covers(said, k) for k in ("site:1:ssl5!", "site:1:seo4!+ssl5!", "site:1:ssl6", "site:2:ssl5"))
    assert marks.covers("open:job:nas:22+445", "open:job:nas:445") and not marks.covers("report:nas:a+b", "report:nas:a")


async def test_a_quiet_search_finding_is_morning_news_once(bot, db):
    """Its alerted_at means «decided not to write»."""
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "avail", status="up", ms=100, error=None)
    await db.save_incident(sid, "seo", "нет sitemap", "warning")
    await scheduler._record_alert(alerted=True, incident_id=(await db.get_open_incident(sid, "seo"))["id"])
    [x] = await things()
    assert not x.said
    await marks.remember([(f"site:{sid}:seo1+ssl2", "🟠")])
    assert await marks.new([(f"site:{sid}:ssl2", "🟠")]) == set()      # less than was seen: not news
    assert await marks.new([(f"site:{sid}:ssl2!", "🔴")]) != set()


async def test_a_new_finding_in_the_mail_is_not_behind_the_old_answer(bot, db):
    sid = await db.activate_or_create_site("https://ex.test")
    async def findings(*codes):
        await sitestatus.update(sid, "mail", domain="ex.test", mx=["mx.ex.test"], accepts=True, fails=0,
                                findings=[{"code": c, "title": "Нет SPF"} for c in codes])
    async def mail():
        return [x for x in await things() if x.key.startswith("mail:")]
    await findings("spf_none", "dkim_none")
    await press("never", (await mail())[0].tag)
    assert await mail() == []
    await findings("spf_none")
    assert await mail() == []
    await findings("spf_none", "dkim_none", "dmarc_none")
    assert len(await mail()) == 1


async def test_a_line_that_got_well_and_broke_again_is_a_new_thing(bot, db):
    """Through the address the job reports to, as in life."""
    await reporting("nas", line("Диск"))
    app = web.Application()
    app.router.add_route("*", "/api/heartbeat/{token}/{job}", webhook.handle_heartbeat)
    async with TestClient(TestServer(app)) as c:
        async def report(level: str):
            url = f"/api/heartbeat/{secrets.heartbeat_token('nas')}/nas"
            assert (await c.post(url, json={"title": "NAS", "items": [line("Диск", level)]})).status == 200
        await report("warning")
        [x] = [x for x in await things() if x.key == "report:nas:Диск"]
        await press("never", x.tag)
        await report("warning")
        assert not [x for x in await things() if x.key == "report:nas:Диск"]
        await report("ok")
        await report("warning")
        [x] = [x for x in await things() if x.key == "report:nas:Диск"]
        await marks.remember(marks.seen([x]))                       # the morning said it
        await report("warning")
        assert await marks.new(marks.seen([x])) == set()
        await report("ok")
        await report("warning")
        assert await marks.new(marks.seen([x])) == {x.key}          # and says it again


async def test_a_second_finding_joins_the_incident_but_not_the_answer(bot, db):
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "avail", status="up", ms=100, error=None)

    async def audit(*codes):
        await sitestatus.update(sid, "seo", status="warning", critical=0, improve=len(codes),
                                marks=sorted(codes),
                                problems=[{"code": c, "severity": "warning", "message": c} for c in codes])
        await db.save_incident(sid, "seo", ", ".join(codes), "warning")
    await audit("no_sitemap")
    await press("never", (await things())[0].tag)
    assert await things() == []
    await audit("no_sitemap", "no_https")
    [x] = await things()
    assert not x.said and await marks.new(marks.seen([x])) == {x.key}


async def test_a_repaired_finding_leaves_the_answer(bot, db):
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "avail", status="up", ms=100, error=None)

    async def look(*found, status="warning"):
        await sitestatus.update(sid, "seo", status=status, critical=0, improve=len(found), marks=list(found), problems=[])
        return await things()
    [x] = await look("no_https", "no_sitemap")
    await press("never", x.tag)
    await db.save_incident(sid, "seo", "x", "warning")      # the first day is over: the same thing
    assert await look("no_https", "no_sitemap") == [] == await look("no_https")
    assert await look("no_https") == []
    assert len(await look("no_https", "no_sitemap")) == 1   # repaired, then broken again


async def test_one_more_country_is_news(bot, db):
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "avail", status="up", ms=100, error=None)
    await sitestatus.update(sid, "reach", seen={"ru": [0, 3], "kz": [3, 3]})
    await db.save_incident(sid, "reach", "x", "critical")
    await scheduler._record_alert(alerted=True, incident_id=(await db.get_open_incident(sid, "reach"))["id"])
    await scheduler._morning_news()
    assert bot.sent == []                                   # the alert has said it
    await press("never", (await things())[0].tag)
    assert await things() == []
    await scheduler._morning_news()
    await sitestatus.update(sid, "reach", seen={"ru": [0, 3], "kz": [0, 3]})
    assert len(await things()) == 1
    await scheduler._morning_news()
    assert len(bot.sent) == 1


async def test_an_own_trouble_that_is_over_takes_its_answer_along(bot, db):
    await set_state("disk_alerted", "🟠")
    [x] = [x for x in await things() if x.key == "own:disk"]
    await press("never", x.tag)
    assert await things() == []
    await set_state("disk_alerted", None)
    await things()
    await set_state("disk_alerted", "🟠")
    assert [x.key for x in await things()] == ["own:disk"]


async def test_one_more_dead_link_is_morning_news(bot, db):
    """The incident was announced; the link that joined it was not."""
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "avail", status="up", ms=100, error=None)

    async def links(*urls):
        await sitestatus.update(sid, "links", status="broken", broken=len(urls), pending=0,
                                marks=[u[-1] for u in urls], items=[])
        await db.save_incident(sid, "links", str(len(urls)), "warning")
    await links("https://a.test/1")
    await scheduler._record_alert(alerted=True, incident_id=(await db.get_open_incident(sid, "links"))["id"])
    await scheduler._morning_news()
    assert bot.sent == []                                   # the alert has said it
    await links("https://a.test/1", "https://a.test/2")
    await scheduler._morning_news()
    assert len(bot.sent) == 1 and "Новое к утру: 1" in bot.sent[0]["text"]
    await scheduler._morning_news()
    await links("https://a.test/2")
    await scheduler._morning_news()
    assert len(bot.sent) == 1


async def site(db, **avail) -> int:
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "avail", **{"status": "up", "ms": 100, "error": None, **avail})
    return sid


async def test_what_an_answer_does_not_hide(bot, db):
    sid = await site(db)

    async def hides() -> bool:
        return await things() == []
    await sitestatus.update(sid, "links", status="warning", broken=1, marks=["ab"], items=[])
    await db.save_incident(sid, "links", "1", "warning")
    await press("never", (await things())[0].tag)
    assert await hides()
    await sitestatus.update(sid, "links", status="ok", broken=0, marks=[], items=[])
    assert await hides()                                    # mended; the incident waits for the full round
    await sitestatus.update(sid, "links", status="error", broken=0, marks=[])
    assert await hides()
    await sitestatus.update(sid, "seo", status="error", marks=[], problems=[])
    assert await hides()                                    # nothing known, nothing open
    await db.save_incident(sid, "seo", "x", "warning")
    assert not await hides()                                # open, and the owner was never asked
    await db.resolve_incident(sid, "seo")
    assert await hides()
    await sitestatus.update(sid, "avail", status="unknown", ms=None, error="x")
    assert not await hides()                                # nobody watches the site


async def test_an_open_env_is_not_behind_an_open_git(bot, db):
    sid = await site(db)

    async def exposed(*codes):
        await sitestatus.update(sid, "security", findings=[{"code": f"exposed_{c}"} for c in codes])
        await db.save_incident(sid, "exposed", "x", "critical")
    await exposed("git")
    await press("never", (await things())[0].tag)
    assert await things() == []
    await exposed("git", "env")
    assert len(await things()) == 1


async def test_silent_nodes_repair_nothing(bot, db, monkeypatch):
    sid = await site(db)
    answers = {}

    async def ask(url, countries):
        return answers
    monkeypatch.setattr(reach, "ask", ask)
    await sitestatus.update(sid, "avail", status="ok", ms=100, error=None)

    async def look(**seen):
        answers.clear()
        answers.update(seen)
        await reach.check_reach("https://ex.test", ("ru", "kz"))
        return await things()
    await look(ru=(0, 3), kz=(3, 3))
    [x] = await look(ru=(0, 3), kz=(3, 3))
    await press("never", x.tag)
    assert await look(kz=(3, 3)) == [] == await look(ru=(0, 3), kz=(3, 3))
    assert len(await look(ru=(0, 3), kz=(0, 3))) == 1


async def test_a_country_that_joined_between_the_alert_and_the_morning(bot, db):
    sid = await site(db)
    await sitestatus.update(sid, "reach", seen={"ru": [0, 3], "kz": [3, 3]})
    await db.save_incident(sid, "reach", "x", "critical")
    await scheduler._record_alert((await db.get_open_incident(sid, "reach"))["id"], True)
    await sitestatus.update(sid, "reach", seen={"ru": [0, 3], "kz": [0, 3]})
    await scheduler._morning_news()
    assert len(bot.sent) == 1


async def test_an_alert_tells_only_the_countries_it_named(bot, db):
    sid = await site(db)
    await sitestatus.update(sid, "reach", seen={"kz": [0, 3]}, down=["kz", "ru"])         # ru was silent just then
    await db.save_incident(sid, "reach", reach.message({"kz": (0, 3)}), "critical")
    await scheduler._record_alert((await db.get_open_incident(sid, "reach"))["id"], True)
    await scheduler._morning_news()
    assert len(bot.sent) == 1


async def test_what_3x_has_announced_is_not_news(bot, db):
    sid = await site(db)
    await set_state(f"links_broken:{sid}", json.dumps(["https://x.test/a"]))
    await sitestatus.update(sid, "links", status="warning", broken=1, items=[])
    await sitestatus.update(sid, "seo", status="critical", critical=1, improve=0, problems=[{"code": "noindex", "severity": "critical", "message": "x"}])
    for kind, severity in (("links", "warning"), ("seo", "critical")):
        await db.save_incident(sid, kind, "x", severity)
        await db.mark_incident_alerted((await db.get_open_incident(sid, kind))["id"])
    await findings.read_alerts()
    await sitestatus.update(sid, "links", status="warning", broken=1, items=[], marks=links_checker.marks(["https://x.test/a"]))
    await scheduler._morning_news()
    assert bot.sent == []


async def test_closed_on_purpose_leaves_the_key_at_once(bot, db):
    sid = await site(db)
    await sitestatus.update(sid, "links", status="warning", broken=1, marks=["ab"], items=[])
    await press("never", (await things())[0].tag)
    noindex = {"code": "canonical_bad", "severity": "critical", "message": "x"}
    await sitestatus.update(sid, "seo", status="critical", critical=1, improve=0, problems=[noindex], marks=["canonical_bad!"])
    assert len(await things()) == 1
    await seo.apply_choice(sid, True)
    assert await things() == []
    await seo.apply_choice(sid, False)
    assert len(await things()) == 1


async def test_a_button_of_a_thing_that_has_changed(bot, db):
    sid = await site(db)
    await sitestatus.update(sid, "links", status="warning", broken=1, marks=["ab"], items=[])
    tag = (await things())[0].tag
    await sitestatus.update(sid, "links", status="warning", broken=2, marks=["ab", "cd"], items=[])
    call = await press("never", tag)
    assert "ex.test" in call.message.texts[-1] and len(await things()) == 1 and await marks.marks() == {}


async def test_an_audit_that_failed_forgets_nothing(bot, db):
    sid = await site(db)
    assert await sitestatus.known_marks(sid, "seo") == {}
    await sitestatus.update(sid, "seo", status="warning", critical=0, improve=1, marks=["no_sitemap"], problems=[])
    await press("never", (await things())[0].tag)
    await db.save_incident(sid, "seo", "x", "warning")
    await sitestatus.update(sid, "seo", status="warning", critical=0, improve=2, marks=["no_https", "no_sitemap"], problems=[])
    assert len(await things()) == 1
    await sitestatus.update(sid, "seo", status="error", problems=[], **await sitestatus.known_marks(sid, "seo"))
    assert len(await things()) == 1                         # nobody has answered about https


async def test_the_morning_tells_each_finding_once(bot, db):
    sid = await site(db)
    await sitestatus.update(sid, "links", status="warning", broken=1, marks=["ab"], items=[])
    await db.save_incident(sid, "links", "1", "warning")
    await scheduler._record_alert((await db.get_open_incident(sid, "links"))["id"], True)
    await scheduler._morning_news()
    assert bot.sent == []
    await sitestatus.update(sid, "seo", status="warning", critical=0, improve=1, marks=["no_sitemap"], problems=[])
    await scheduler._morning_news()                         # the first day: no incident yet
    assert len(bot.sent) == 1
    await sitestatus.update(sid, "reach", seen={}, down=["ru"])
    await db.save_incident(sid, "reach", "x", "critical")
    await scheduler._record_alert((await db.get_open_incident(sid, "reach"))["id"], True)
    await scheduler._morning_news()                         # said in the morning, and by an alert
    assert len(bot.sent) == 1


async def test_an_answer_outlives_another_trouble(bot, db):
    sid = await site(db)
    await sitestatus.update(sid, "links", status="warning", broken=1, marks=["ab"], items=[])
    [x] = await things()
    await marks.hide(x.key, x.icon, None)
    await sitestatus.update(sid, "seo", status="warning", critical=0, improve=1, marks=["no_sitemap"], problems=[])
    found = await marks.marks()
    await set_state(marks.MARKS, json.dumps({k: {**m, "seen": "2026-01-01T00:00:00+00:00"} for k, m in found.items()}))
    await scheduler._morning_news()
    await sitestatus.update(sid, "seo", status="ok", critical=0, improve=0, marks=[], problems=[])
    assert await things() == []


async def test_a_held_alert_remembers_what_it_was_about(bot, db, monkeypatch):
    sid = await site(db)
    await sitestatus.update(sid, "reach", seen={}, down=["ru"])
    inc = (await db.save_incident(sid, "reach", "x", "critical"))[0]
    quiet = True

    async def paused(site_id):
        return quiet
    monkeypatch.setattr(maintenance, "is_paused", paused)
    await scheduler._alert_once(inc, sid, "🔴 x", notifier.Priority.CRITICAL, None)
    await sitestatus.update(sid, "reach", seen={}, down=["kz", "ru"])
    quiet = False
    await notifier.release_held()
    assert len(bot.sent) == 1
    await scheduler._morning_news()
    assert len(bot.sent) == 2


async def test_broken_again_between_two_looks_is_news(bot, db):
    """Repaired and back while nobody looked at the list."""
    sid = await site(db)
    await sitestatus.update(sid, "links", status="warning", broken=1, marks=["ab"], items=[])
    await press("never", (await things())[0].tag)
    assert await things() == []
    await marks.mended(sid, "links", ["ab"], [])
    assert len(await things()) == 1


async def test_what_did_not_fit_the_morning_waits_for_the_next(bot, db, monkeypatch):
    monkeypatch.setattr(scheduler, "MORNING_THINGS", 1)
    for n in range(2):
        sid = await db.activate_or_create_site(f"https://s{n}.test")
        await sitestatus.update(sid, "avail", status="ok", ms=100, error=None)
        await sitestatus.update(sid, "links", status="warning", broken=1, marks=["ab"], items=[])
    for _ in range(3):
        await scheduler._morning_news()
    assert len(bot.sent) == 2


def test_a_long_week_is_cut_by_lines():
    assert scheduler._fit(["a" * 10] * 5, 25) == ["a" * 10, "a" * 10, "… и ещё 3"]


async def test_what_was_said_once_waits_in_the_list(bot, db, monkeypatch):
    """A refused key, a dead container, a search engine: «Всё в порядке» is not true while they last."""
    monkeypatch.setattr(todo.gsc, "available", lambda: True)
    monkeypatch.setattr(todo, "config", dataclasses.replace(todo.config, autorestart_containers=("web",)))
    sid = await site(db, status="ok")
    await set_state(f"gsc_idx:{sid}", json.dumps({"verdict": "FAIL", "told": True}))
    await set_state("container_gave_up:web", "1")
    await set_state("int_health:github", json.dumps({"fail_since": "2026-01-01T00:00:00+00:00", "refused": True, "told": True}))
    found = await things()
    assert sorted(x.key for x in found) == ["own:conn:github:refused", "own:container:web", f"search:{sid}-google:said"]
    await scheduler._morning_news()
    assert bot.sent == []                   # each has had its own message
    await set_state("container_gave_up:web", None)
    assert len(await things()) == 2


async def test_the_evening_respects_never(bot, db, monkeypatch):
    async def snapshot(*_, **__):
        return "🌙"
    monkeypatch.setattr(scheduler, "_status_snapshot", snapshot)
    monkeypatch.setattr(scheduler.settings, "evening_hour", lambda: 20)
    sid = await site(db, status="error", error="x")
    await db.save_incident(sid, "availability", "x", "critical")
    await scheduler.send_evening_report()
    assert len(bot.sent) == 1
    for x in await things():
        await press("never", x.tag)
    await scheduler.send_evening_report()
    assert len(bot.sent) == 1
    await db.save_incident(sid, "mail", "no server", "critical")       # not what was put aside
    await scheduler.send_evening_report()
    assert len(bot.sent) == 2


async def test_every_open_state_said_once_is_in_the_list(bot, db, monkeypatch):
    """A message of its own is sent once: until it is mended the home screen may not say all is well."""
    monkeypatch.setattr(todo, "config", dataclasses.replace(todo.config, dependency_watch=True))
    monkeypatch.setattr(todo.published.cloudflare, "configured", lambda: True)
    monkeypatch.setattr(todo.lag.github, "available", lambda: True)
    await set_state(todo.published.DANGLING, json.dumps({"shop.ex.test": "gone.pages.dev"}))
    await set_state(todo.lag.TOLD, json.dumps({"worker:api": "Worker a &amp; b"}))
    await set_state("deps:last_check", json.dumps({"vulns": {"aiohttp": ["CVE-1"]}}))
    await set_state("deps:vulns_alerted", "CVE-1")
    await db.activate_or_create_site("https://ex.test")
    await scheduler._dns_waits({"host": "ex.test", "rtype": "NS", "old": "ns1.a", "new": "ns1.evil", "critical": True})
    found = {x.key.split(":")[1]: x for x in await things()}
    assert set(found) == {"dns", "lag", "bot", "event"} and all(x.said for x in found.values())
    assert found["dns"].icon == found["event"].icon == "🔴" and found["lag"].title == "Worker a & b"
    await set_state(todo.published.DANGLING, "{}")
    await set_state(todo.lag.TOLD, "{}")
    assert {x.key.split(":")[1] for x in await things()} == {"bot", "event"}
    await press("done", found["event"].tag)             # it happened once: the answer closes it for good
    await press("never", found["bot"].tag)
    await set_state("deps:last_check", json.dumps({"vulns": {"aiohttp": ["CVE-1", "CVE-2"]}}))
    assert [x.key for x in await things()] == ["vulns:bot:CVE-1+CVE-2"] and await todo.todo.events() == {}
    await press("never", (await things())[0].tag)
    await set_state("deps:last_check", json.dumps({"vulns": {"aiohttp": ["CVE-2"]}}))
    assert await things() == []                         # fewer: the answer holds


async def test_two_troubles_in_bing_are_answered_one_by_one(bot, db, monkeypatch):
    monkeypatch.setattr(todo.bing, "available", lambda: True)
    await site(db, status="ok")
    await set_state("bing:ex.test", json.dumps({"issues": 3, "bad_feeds": ["x"]}))
    one, two = await things()
    await press("never", one.tag)
    assert await things() == [two] and await things() == [two]


async def test_a_name_that_still_fails_is_back_tomorrow(bot, db):
    await db.activate_or_create_site("https://ex.test")
    await scheduler._dns_waits({"host": "ex.test", "rtype": "NS", "old": "ns1.a", "new": "", "critical": True, "failing": True})
    [x] = await things()
    await press("done", x.tag)
    assert await things() == [] and list(await todo.todo.events()) == ["dns:ex.test:NS:down"]
    found = await marks.marks()
    found[x.key]["until"] = (utcnow() - timedelta(minutes=1)).isoformat()
    await set_state(marks.MARKS, json.dumps(found))
    assert await things() == [x]


async def test_a_name_that_fails_once_more_is_not_behind_the_old_answer(bot, db, monkeypatch):
    await db.activate_or_create_site("https://ex.test")
    change = {"host": "ex.test", "rtype": "NS", "old": "ns1.a", "new": "", "critical": True, "failing": True}
    await scheduler._dns_waits(change)
    await press("never", (await things())[0].tag)
    monkeypatch.setattr(scheduler.dns_checker, "failing", lambda host, rtype: False)
    await scheduler._dns_back()                         # it answers again; nobody looks at the list
    await scheduler._dns_waits(change)
    assert len(await things()) == 1


async def test_entries_skipped_in_the_payments_file_are_a_thing(bot, db, monkeypatch):
    state = {"skipped": [["Token", "nodate"], ["VPS", "amount"]], "skipped_n": 2}

    async def cache():
        return state
    monkeypatch.setattr(register, "configured", lambda: True)
    monkeypatch.setattr(register, "cache", cache)
    [x] = await things()
    assert (x.icon, x.section, x.callback, x.said) == ("🟠", "ends", "bill:reg", False) and "2" in x.words
    await press("never", x.tag)
    state = {"skipped": [["VPS", "amount"]], "skipped_n": 1}
    assert await things() == []
    state = {"skipped": [["VPS", "amount"], ["Domain", "nodate"]], "skipped_n": 2}
    assert len(await things()) == 1                     # another mistake is not behind the old answer


async def test_updates_that_wait_for_the_owner_are_things(bot, db, monkeypatch):
    monkeypatch.setattr(todo, "config", dataclasses.replace(todo.config, dependency_watch=True))
    prs = [{"number": 7, "label": "aiohttp 3 → 4", "url": "https://github.com/a/b/pull/7", "major": True},
           {"number": 5, "label": "yarl 1.1 → 1.2", "url": "https://github.com/a/b/pull/5", "major": False}]
    await set_state("deps:last_check", json.dumps({"vulns": {}, "waiting_prs": prs}))
    stuck, major = await things()
    assert (stuck.key, major.key) == ("pr:stuck:5", "pr:major:7") and not stuck.said and not major.said
    assert "yarl 1.1 → 1.2" in stuck.words and major.url.endswith("/7")

    async def left(session):
        return prs[:1]
    monkeypatch.setattr(todo.updates, "waiting_prs", left)
    await todo.updates._refresh_prs(None)               # merged on GitHub: gone within the hour
    assert await things() == [major]


async def test_what_github_wants_of_the_owner_is_a_thing_until_it_is_mended(bot, db, monkeypatch):
    github = todo.github
    monkeypatch.setattr(github, "available", lambda: True)
    red = {"repo": "me/site", "branch": "main", "url": "https://github.com/me/site"}
    report = {"owner": "me", "gone": ["me/old"], "red_ci": [red], "vulns": {"me/bot": 2}, "stale_prs": [], "extra_branches": [{"x": 1}]}
    await set_state("gh:last_report", json.dumps(report))
    assert [(x.key.split(":")[1], x.words.split(": ")[1], x.said) for x in await things()] == \
        [("gone", "old", False), ("red_ci", "site", False), ("vulns", "bot", False)]

    async def check(weekly=True):
        return {**report, "gone": [], "red_ci": [], "vulns": {},
                "unread": {"complete": True, "read": ["me/site", "me/bot"], "ci_runs": [], "ci_none": [], "prs": [], "alerts": []}}
    monkeypatch.setattr(github, "check", check)
    await github.refresh()
    assert [x.key.split(":")[1] for x in await things()] == ["gone"]       # said once by GitHub: kept till Sunday

    async def refused(weekly=True):
        raise github.GitHubError("HTTP 502")
    monkeypatch.setattr(github, "check", refused)
    await github.refresh()
    assert len(await things()) == 1                     # not asked is not mended


async def test_deleted_by_the_owner_and_no_fix_yet(bot, db, monkeypatch):
    monkeypatch.setattr(todo.github, "available", lambda: True)
    await set_state("gh:repos:me", json.dumps(["me/a", "me/b", "me/bot"]))
    report = {"owner": "me", "gone": ["me/a", "me/b"], "vulns": {}, "unpatched": {"me/bot": ["pillow"]}}
    await set_state("gh:last_report", json.dumps(report))
    [gone] = await things()
    call = await press("", gone.tag)
    assert "🗑 Удалил сам" in buttons(call.message.markups[-1])
    text, kb = await todo.aside_page()
    assert "уязвимые пакеты: bot (pillow)\n   ↳ исправления пока нет" in text and buttons(kb) == ["← Дела"]
    call = FakeCall(f"todo:gone:{gone.tag}")
    await todo.cb_deleted(call)
    assert call.message.texts[-1].startswith("🗑 Запомнил") and await things() == []
    assert json.loads(await get_state("gh:repos:me")) == ["me/bot"]
    await set_state("gh:last_report", json.dumps({**report, "gone": [f"me/{x}" for x in "cdefgh"]}))
    [six] = await things()
    assert "ещё 2" in six.words and "c, d, e, f, g, h" in todo.card(six)[0]         # nothing is closed unnamed
    await set_state("gh:last_report", json.dumps({**report, "gone": [f"me/{x}{'x' * 90}{x}" for x in range(60)]}))
    [many] = await things()
    assert "🗑 Удалил сам" not in buttons(todo.card(many)[1]) and len(todo.card(many)[0]) < 4000
    await set_state("gh:last_report", json.dumps({**report, "gone": ["me/c"]}))
    call = FakeCall(f"todo:gone:{gone.tag}")
    await todo.cb_deleted(call)                     # an old button does not speak for another repository
    assert "Дело изменилось" in call.answers[-1] and len(await things()) == 1
    await set_state("gh:last_report", json.dumps({**report, "gone": [], "vulns": {"me/bot": 1}, "unpatched": {}}))
    assert [x.key.split(":")[1] for x in await things()] == ["vulns"]       # the fix is out


async def test_a_package_of_another_version_is_judged_again(bot, db, monkeypatch):
    monkeypatch.setattr(todo, "config", dataclasses.replace(todo.config, dependency_watch=True))
    await set_state("deps:last_check", json.dumps({"vulns": {"aiohttp": ["CVE-1"]}, "versions": {"aiohttp": "0.1"}}))
    await set_state("deps:vulns_alerted", "CVE-1")
    answer = None

    async def osv(session, versions):
        assert list(versions) == ["aiohttp"] and versions["aiohttp"] != "0.1"
        return answer
    monkeypatch.setattr(todo.updates, "_vulnerabilities", osv)
    await todo.updates._recheck_vulns(None)             # OSV is silent: another version is not a fixed one
    assert [x.key for x in await things()] == ["vulns:bot:CVE-1"]
    answer = {"aiohttp": ["CVE-2"]}
    await todo.updates._recheck_vulns(None)
    assert [x.key for x in await things()] == ["vulns:bot:CVE-2"]
    answer = None
    await todo.updates._recheck_vulns(None)             # judged at this version already
    await set_state("deps:last_check", json.dumps({"vulns": {"aiohttp": ["CVE-1"]}, "versions": {"aiohttp": "0.1"}}))
    answer = {}
    await todo.updates._recheck_vulns(None)
    assert await things() == []


async def test_a_second_change_is_not_behind_the_answer_to_the_first(bot, db):
    await db.activate_or_create_site("https://ex.test")
    change = {"host": "ex.test", "rtype": "NS", "old": "ns1.a", "new": "ns1.b", "critical": True}
    await scheduler._dns_waits(change)
    await press("d30", (await things())[0].tag)
    assert await things() == []
    await scheduler._dns_waits({**change, "old": "ns1.b", "new": "ns1.evil"})
    assert len(await things()) == 1


async def test_a_report_gone_stale_is_not_behind_the_answer_to_its_first_line(bot, db):
    await reporting("nas", line("Обновления"), line("Копия", "ok"))
    await db.heartbeat_ping("nas")
    await press("never", (await things())[0].tag)
    fresh = await get_state("hb_status:nas")
    old = {**json.loads(fresh), "at": (utcnow() - timedelta(days=3)).isoformat()}
    await set_state("hb_status:nas", json.dumps(old))
    [x] = await things()                                # the mark comes, the lines do not
    assert (x.key, x.icon, x.said) == ("stale:nas", "⚠️", False) and "устарели" in x.words
    await press("never", x.tag)
    assert await things() == []
    await set_state("hb_status:nas", fresh)
    assert await things() == []
    await set_state("hb_status:nas", json.dumps(old))   # stale once more: news
    assert [x.key for x in await things()] == ["stale:nas"]


async def test_another_reason_is_not_behind_the_answer_to_the_first(bot, db, monkeypatch):
    async def only(prefix):
        return [x for x in await things() if x.key.startswith(prefix)]
    monkeypatch.setattr(todo.register, "configured", lambda: True)

    async def follows(prefix, first, then):
        """«Не надо» to the first trouble says nothing about the second."""
        await first()
        [x] = await only(prefix)
        await press("never", x.tag)
        assert await only(prefix) == []
        await then()
        assert len(await only(prefix)) == 1

    async def unread(kind):
        await set_state(todo.register.STATE, json.dumps({"addr": "me/x:pay.toml", "fail": {"kind": kind}}))
    await follows("own:payments", lambda: unread("net"), lambda: unread("toml"))

    async def copy(hours):
        monkeypatch.setattr(overview, "backup_info", lambda: ("bot.db", utcnow() - timedelta(hours=hours)))
        await set_state("backup_pulled_at", (utcnow() - timedelta(hours=60)).isoformat())
    await follows("own:backup", lambda: copy(2), lambda: copy(48))

    async def fails(*jobs_):
        scheduler._job_told.update(jobs_)
    async def holes(n):
        await set_state("gh:last_report", json.dumps({"owner": "me", "vulns": {"me/bot": n}}))
    monkeypatch.setattr(todo.github, "available", lambda: True)
    await follows("gh:vulns", lambda: holes(2), lambda: holes(3))
    await press("never", (await only("gh:vulns"))[0].tag)
    await holes(1)
    assert await only("gh:vulns") == []                 # fewer: the answer holds

    async def failed(sha):
        await set_state("deploy:failed", json.dumps({"sha": sha}))
    await follows("own:deploy", lambda: failed("aaaaaaa"), lambda: failed("bbbbbbb"))

    async def job(reporting_):
        async def states():
            return [jobs.Job("nas", "🟠", "—", 1440, 5000, reporting_, True)]
        monkeypatch.setattr(overview, "job_states", states)
    await follows("job:", lambda: job(True), lambda: job(False))
    await follows("jobs:", lambda: fails("ssl_checks"), lambda: fails("github_watch"))


async def test_another_ns_waits_until_it_is_back(bot, db):
    await db.activate_or_create_site("https://ex.test")
    await scheduler._dns_waits({"host": "ex.test", "rtype": "NS", "old": "ns1.a", "new": "ns1.evil", "critical": True})
    await db.set_dns_state("ex.test", "NS", "ns1.evil")
    await scheduler._dns_back()
    assert len(await todo.todo.events()) == 1
    await scheduler._dns_waits({"host": "ex.test", "rtype": "NS", "old": "ns1.evil", "new": "ns1.a", "critical": True})
    await db.set_dns_state("ex.test", "NS", "ns1.a")
    await scheduler._dns_back()
    assert await todo.todo.events() == {}


async def test_fewer_remarks_of_a_search_engine_keep_the_answer(bot, db, monkeypatch):
    monkeypatch.setattr(todo.yandex_webmaster, "available", lambda: True)
    await site(db, status="ok")
    await set_state("yx_problems:ex.test", "CRITICAL,FATAL")
    [x] = await things()
    assert x.icon == "🔴"
    await press("never", x.tag)
    assert await things() == []
    await set_state("yx_problems:ex.test", "CRITICAL")
    assert await things() == []
    await set_state("yx_problems:ex.test", "")
    await things()                                      # in order: the answer is over
    await set_state("yx_problems:ex.test", "CRITICAL")
    assert len(await things()) == 1


def test_lines_of_one_name_are_told_apart():
    items = [{"name": "Диск"}, {"name": "RAID"}, {"name": "Диск"}]
    assert todo.heartbeats.line_names(items) == ["Диск", "RAID", f"{'Диск':<40}#2"]
    n = "Daily backup of the production database"
    assert len(set(todo.heartbeats.line_names([{"name": x} for x in (n, n, f"{n} ", f"{n} ")]))) == 4
