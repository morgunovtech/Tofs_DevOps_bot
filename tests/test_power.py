"""⚡ The power where a machine stands (services.power): told at once, told
once, told as one story after an outage nobody could hear of — and the
reason a silent machine is silent, instead of «go and check»."""

import json
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
from aiohttp.test_utils import TestClient, TestServer
from conftest import FakeCall

from db.database import get_heartbeats, get_state, set_state
from handlers import heartbeats as hb_screens
from reports import scheduler
from services import heartbeats, power, secrets, settings, todo
from utils.clock import set_timezone
from web.webhook import create_app

ITEM = {"name": "RAID", "level": "ok", "text": "оба диска на месте"}


@pytest.fixture(autouse=True)
def _utc(bot, db):
    set_timezone("UTC")
    yield
    set_timezone(None)


def _day():
    """Yesterday, 10:47 UTC: every time in a message carries its day."""
    return (datetime.now(UTC) - timedelta(days=1)).replace(hour=10, minute=47, second=0, microsecond=0)


def _ev(event: str, at: datetime, **more) -> dict:
    return {"id": int(at.timestamp()), "event": event, "at": int(at.timestamp()), **more}


async def _post(body, job="zima"):
    async with TestClient(TestServer(create_app())) as c:
        r = await c.post(f"/api/heartbeat/{secrets.heartbeat_token(job)}/{job}", json=body)
        return r.status, await r.text()


async def test_each_step_is_told_at_once_and_once(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    d = _day()
    lost = _ev("lost", d, charge=98)
    assert await _post({"power": [lost]}) == (200, "ok")
    assert "там нет света с" in bot.sent[0]["text"] and "10:47" in bot.sent[0]["text"] and "заряд 98 %" in bot.sent[0]["text"]
    assert bot.sent[0]["silent"]
    await _post({"power": [lost]})                                      # the answer got lost: sent again
    await _post({"power": [_ev("lost", d + timedelta(minutes=1))]})     # said again after a restart
    assert len(bot.sent) == 1
    await _post({"power": [_ev("off", d + timedelta(minutes=20), charge=58)]})
    assert len(bot.sent) == 2 and "выключается" in bot.sent[1]["text"] and "10:47" in bot.sent[1]["text"]
    await _post({"power": [_ev("on", d + timedelta(minutes=26))]})
    assert len(bot.sent) == 2
    lines = bot.over[0].split("\n")            # the day before: the battery is full again, nothing to add
    assert lines[0] == "✅ «zima» снова работает, свет есть. Как это было:"
    assert [line.split(" — ")[1] for line in lines[1:]] == [
        "пропал свет, заряд 98 %", "выключилась: садилась батарея, заряд 58 %", "включилась сама"]
    # The next one starts a story of its own.
    await _post({"power": [_ev("lost", d + timedelta(hours=3))]})
    await _post({"power": [_ev("back", d + timedelta(hours=3, minutes=12))]})
    assert bot.over[1].startswith("✅ «zima»: свет вернулся — не было 12 мин, с ") and "\n" not in bot.over[1]
    assert "zima" not in await get_heartbeats()                         # none of it is a mark


async def test_an_outage_without_internet_arrives_as_one_story(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    d = _day()
    events = [_ev("lost", d, charge=98), _ev("off", d + timedelta(minutes=20), charge=58), _ev("on", d + timedelta(minutes=26)),
              {"id": int((d + timedelta(minutes=45)).timestamp()), "event": "offline",
               "at": int((d + timedelta(minutes=1)).timestamp()), "until": int((d + timedelta(minutes=44)).timestamp())}]
    await _post({"power": events})
    assert len(bot.sent) == 1
    lines = bot.sent[0]["text"].split("\n")
    assert len(lines) == 5 and "11:31 — вернулся интернет, не было с" in lines[4] and lines[4].endswith("10:48")
    # The report right after it: nothing is said twice.
    await set_state("hb_alerted:zima", "1")
    await heartbeats.save_status("zima", heartbeats.parse_status({"kind": "server", "items": [ITEM]}))
    await _post({"kind": "server", "items": [ITEM]})
    assert "снова на связи" in bot.sent[1]["text"] and "интернета" not in bot.sent[1]["text"]


async def test_internet_alone_explains_the_silence_and_is_no_message_itself(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    now = datetime.now(UTC)
    heard = now - timedelta(hours=3)
    await heartbeats.save_status("zima", heartbeats.parse_status({"kind": "server", "items": [ITEM]}))
    status = json.loads(await get_state("hb_status:zima"))
    await set_state("hb_status:zima", json.dumps({**status, "at": heard.isoformat()}))
    await set_state("hb_alerted:zima", "1")
    await _post({"power": [{"id": int(now.timestamp()), "event": "offline", "at": int((heard + timedelta(minutes=5)).timestamp()),
                            "until": int(now.timestamp())}]})
    assert bot.sent == []
    await _post({"kind": "server", "items": [ITEM]})
    [m] = bot.sent
    assert "без связи было 3 ч. Не было интернета: с " in m["text"] and m["text"].endswith(" В отчёте всё в порядке.")
    # An old gap does not explain a new silence.
    assert power.offline_words(await power.of("zima"), datetime.now(UTC) + timedelta(hours=1)) is None


async def test_a_silent_machine_that_said_the_power_was_gone(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    await set_state("hb_added:zima", "2000-01-01T00:00:00+00:00")
    now = datetime.now(UTC)
    status = heartbeats.parse_status({"kind": "server", "items": [ITEM]})
    await set_state("hb_status:zima", json.dumps({**status, "at": (now - timedelta(hours=3)).isoformat()}))
    await _post({"power": [_ev("lost", now - timedelta(hours=2, minutes=50)), _ev("off", now - timedelta(hours=2, minutes=30))]})
    bot.sent.clear()
    await scheduler.run_heartbeat_watch()
    [m] = bot.sent
    assert "«zima» молчит 3 ч: там нет света с" in m["text"] and "выключилась в" in m["text"]
    assert "Делать ничего не нужно" in m["text"] and "провер" not in m["text"].lower()
    [job] = await heartbeats.job_states()
    assert "нет света" in heartbeats.digest_line(job)[0]
    card, _ = await hb_screens.job_screen("zima")
    assert "нет света" in card and "Делать ничего не нужно" in card
    # A report from after the shutdown: it did come up, the old power cut explains nothing.
    await set_state("hb_status:zima", json.dumps({**status, "at": (now - timedelta(hours=2)).isoformat()}))
    job = await heartbeats.job_state("zima", 60, None, now + timedelta(hours=1, minutes=30))
    assert job.dark is None and job.machine
    await settings.remove_heartbeat_job("zima")
    assert await get_state("hb_power:zima") is None


async def test_the_end_of_a_cut_nobody_heard_of_is_not_news(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    await _post({"power": [_ev("back", _day())]})
    assert bot.sent == [] and not (await power.of("zima")).dark


async def test_two_cuts_in_one_batch_are_both_told(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    d = _day()
    await _post({"power": [_ev(e, d + timedelta(minutes=m)) for e, m in (("lost", 0), ("back", 5), ("lost", 9), ("back", 30))]})
    [m] = bot.sent
    assert m["text"].count("пропал свет") == 2 and m["text"].count("свет вернулся") == 2 + m["text"].split("\n")[0].count("свет вернулся")


async def test_what_is_not_power_events_is_refused(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    good = _ev("lost", _day())
    for bad in ("x", [], [1], [{**good, "at": "now"}], [{**good, "at": 5}], [{**good, "id": True}], [{**good, "id": 0}], [{**good, "charge": 101}],
                [{**good, "event": "offline"}], [good] * (power.MAX_EVENTS + 1)):
        status, text = await _post({"power": bad})
        assert status == 400 and "power" in text, bad
    assert (await _post({"power": [{"event": "surge"}]}))[0] == 200     # a newer sender's kind: skipped
    assert (await _post([1]))[0] == 400 and (await _post({}))[0] == 400
    assert bot.sent == []


async def test_a_clock_that_runs_ahead_is_not_shown_as_the_future(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    ahead = datetime.now(UTC) + timedelta(days=2)
    await _post({"power": [_ev("lost", ahead)]})
    assert f"{ahead:%-d} " not in bot.sent[0]["text"].split("света с")[1][:4]


async def test_what_reached_nobody_is_told_by_the_repeat(bot, db, monkeypatch):
    await settings.add_heartbeat_job("zima", 60)
    lost = _ev("lost", _day())
    taken = iter((False, True))
    said = []

    async def send(text, priority, **_):
        said.append(text)
        return next(taken)

    monkeypatch.setattr("web.webhook.notifier.send", send)
    assert (await _post({"power": [lost]}))[0] == 503 and not (await power.of("zima")).dark
    assert (await _post({"power": [lost]}))[0] == 200 and (await power.of("zima")).dark
    assert (await _post({"power": [lost]}))[0] == 200 and len(said) == 2


async def test_a_long_power_cut_keeps_its_beginning(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    d = _day()
    off = [{"id": int((d + timedelta(minutes=i)).timestamp()), "event": "offline", "at": int(d.timestamp()),
            "until": int((d + timedelta(minutes=i)).timestamp())} for i in range(1, 60)]
    await _post({"power": [_ev("lost", d), *off]})
    for e in off:
        e["id"] += 3600
    await _post({"power": off[:30]})
    await _post({"power": [_ev("back", d + timedelta(hours=9))]})
    lines = bot.over[-1].split("\n")
    assert "свет вернулся. Как это было" in lines[0] and "10:47 — пропал свет" in lines[1] and "свет вернулся" in lines[-1]
    assert any("и ещё событий" in line for line in lines) and len(lines) == power.LINES + 2
    # Twenty blinks in one batch: the first is told too.
    n = d + timedelta(hours=10)
    await _post({"power": [_ev("back" if i % 2 else "lost", n + timedelta(minutes=i)) for i in range(40)]})
    assert "20:47 — пропал свет" in bot.sent[-1]["text"].split("\n")[1]


async def test_every_gap_of_one_batch_is_named(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    d = _day()

    def gap(a, b):
        return {"id": int((d + timedelta(minutes=b)).timestamp()), "event": "offline",
                "at": int((d + timedelta(minutes=a)).timestamp()), "until": int((d + timedelta(minutes=b)).timestamp())}

    await _post({"power": [gap(0, 10), gap(20, 30)]})
    words = power.offline_words(await power.of("zima"), d - timedelta(minutes=5))
    assert "10:47 до" in words and "11:17." in words and words.count("с ") == 2
    # Before a power cut in the same batch: a line of its story. «until» is the internet's alone.
    await _post({"power": [gap(60, 70), {**_ev("lost", d + timedelta(minutes=71)), "until": "x"}, _ev("back", d + timedelta(minutes=90))]})
    [m] = bot.sent
    assert "11:57 — вернулся интернет" in m["text"] and "11:58 — пропал свет" in m["text"]


async def test_gaps_of_two_requests_are_both_named(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    d = _day()
    for n, (a, b) in enumerate(((0, 10), (20, 30)), 1):          # a counter is as good an id as a time
        await _post({"power": [{"id": n, "event": "offline", "at": int((d + timedelta(minutes=a)).timestamp()),
                                "until": int((d + timedelta(minutes=b)).timestamp())}]})
    assert power.offline_words(await power.of("zima"), d).count("с ") == 2
    # Set right in between, the clock ran backwards: taken, not refused forever.
    assert (await _post({"power": [{"id": 3, "event": "offline", "at": int(d.timestamp()) + 99, "until": int(d.timestamp())}]}))[0] == 200


async def test_a_cut_that_ended_before_the_present_one_is_told_too(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    d = _day()
    await _post({"power": [_ev(e, d + timedelta(minutes=m)) for e, m in (("lost", 0), ("back", 5), ("lost", 30))]})
    lines = bot.sent[0]["text"].split("\n")
    assert "11:17" in lines[0] and "Работает от батареи" in lines[0] and "10:47 — пропал свет" in lines[3] and len(lines) == 6
    await _post({"power": [_ev("off", d + timedelta(minutes=40))]})
    assert "\n" not in bot.sent[1]["text"]                        # told already


async def test_no_report_yet_but_the_power_is_known_to_be_gone(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    await set_state("hb_added:zima", "2000-01-01T00:00:00+00:00")
    await _post({"power": [_ev("lost", _day())]})
    bot.sent.clear()
    await scheduler.run_heartbeat_watch()
    assert "ещё не присылала отчёт: там нет света" in bot.sent[0]["text"] and "не подключили" not in bot.sent[0]["text"]
    card, _ = await hb_screens.job_screen("zima")
    assert "нет света" in card and "не подключили" not in card


async def test_a_database_that_refuses_the_write_does_not_repeat_the_message(bot, db, monkeypatch):
    await settings.add_heartbeat_job("zima", 60)
    real = power.set_state

    async def full(key, value):
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(power, "set_state", full)
    lost = _ev("lost", _day())
    assert [(await _post({"power": [lost]}))[0] for _ in range(2)] == [503, 503]
    assert len(bot.sent) == 1 and (await power.of("zima")).dark
    monkeypatch.setattr(power, "set_state", real)
    assert (await _post({"power": [lost]}))[0] == 200 and len(bot.sent) == 1 and not power._unsaved
    await _post({"power": [_ev("back", _day() + timedelta(minutes=9))]})
    assert len(bot.over) == 1 and "back" in await get_state("hb_power:zima") and not power._unsaved


async def test_a_job_removed_while_its_message_was_on_the_way_leaves_nothing(bot, db, monkeypatch):
    await settings.add_heartbeat_job("zima", 60)

    async def send(text, priority, **_):
        await settings.remove_heartbeat_job("zima")
        return True

    monkeypatch.setattr("web.webhook.notifier.send", send)
    assert (await _post({"power": [_ev("lost", _day())], "kind": "server", "items": [ITEM]}))[0] == 404
    assert await get_state("hb_power:zima") is None and await get_state("hb_status:zima") is None
    assert "zima" not in await get_heartbeats()


async def test_a_removed_job_is_forgotten_in_memory_too(bot, db):
    power._unsaved["zima"] = power.Power(9, ({"event": "lost", "at": 1798177660},))
    power.forget("zima")
    assert not (await power.of("zima")).dark


async def test_a_shutdown_told_by_a_clock_that_runs_ahead_does_not_explain_a_later_silence(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    now = datetime.now(UTC)
    await _post({"power": [_ev("lost", now + timedelta(hours=5)), _ev("off", now + timedelta(hours=6))]})
    assert (await power.of("zima")).last["at"] <= datetime.now(UTC).timestamp()
    assert await heartbeats._dark("zima", now + timedelta(hours=1)) == (None, None)      # it came up and reported


async def test_a_job_whose_removal_the_database_refused_is_forgotten_in_memory(bot, db, monkeypatch):
    await settings.add_heartbeat_job("zima", 60)
    power._unsaved["zima"] = power.Power(9, ({"event": "lost", "at": 1798177660},))

    async def refuse(name):
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(settings, "remove_heartbeat_job", refuse)
    with pytest.raises(sqlite3.OperationalError):
        await hb_screens.cb_hb_del_ok(FakeCall("hb_del_ok:zima"))
    assert not (await power.of("zima")).dark


async def test_a_clock_hours_ahead_keeps_the_length_of_the_cut(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    n = datetime.now(UTC) + timedelta(hours=5)
    await _post({"power": [_ev("lost", n - timedelta(hours=2)), _ev("back", n)]})
    assert "не было 2 ч, с " in bot.sent[0]["text"]
    lost, back = (await power.of("zima")).events
    assert back["at"] - lost["at"] == 7200 and back["at"] <= datetime.now(UTC).timestamp()
    # With a gap in the internet in the batch, and a clock that is right: nothing is moved.
    now = datetime.now(UTC)
    gap = {"id": int(now.timestamp()) + 90000, "event": "offline", "at": int(now.timestamp()) - 3000, "until": int(now.timestamp()) - 60}
    await _post({"power": [{**_ev("lost", now - timedelta(hours=1)), "id": gap["id"] - 1}, gap]})
    assert [e["at"] for e in (await power.of("zima")).events] == [int((now - timedelta(hours=1)).timestamp()), gap["at"]]


async def test_what_the_battery_has_left_is_said_when_the_mains_is_back(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    now, low = datetime.now(UTC), "свет пропадёт снова"
    n = 0

    async def cut(*events, ago=0):
        nonlocal n
        for i, (kind, more) in enumerate(events):
            n += 1
            at = int((now - timedelta(hours=ago, minutes=10 * (len(events) - 1 - i))).timestamp())
            await _post({"power": [{"id": n, "event": kind, "at": at, **more}]})
        return bot.over[-1]

    text = await cut(("lost", {"charge": 99}), ("back", {"charge": 49}))
    assert text.endswith("выключиться раньше обычного.") and "Батареи осталось 49 %. " in text and low in text and "\n" not in text
    text = await cut(("lost", {"charge": 99}), ("back", {"charge": 50}))
    assert text.endswith("Батареи осталось 50 %.")
    # An older sender does not say what is left: what was there at the start is not it.
    assert "Батаре" not in await cut(("lost", {"charge": 50}), ("back", {}))
    # After a shutdown its own line says how much, and it is said once.
    text = await cut(("lost", {}), ("off", {"charge": 42}), ("on", {}))
    assert text.count("42 %") == 1 and low in text
    # Told half a day later: charged long since.
    assert low not in await cut(("lost", {}), ("off", {"charge": 42}), ("on", {}), ago=12)


async def test_off_for_hours_the_ups_may_need_its_button_said_once(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    await set_state("hb_added:zima", "2000-01-01T00:00:00+00:00")
    now = datetime.now(UTC)
    status = heartbeats.parse_status({"kind": "server", "items": [ITEM]})
    await set_state("hb_status:zima", json.dumps({**status, "at": (now - timedelta(hours=3, minutes=10)).isoformat()}))
    await _post({"power": [_ev("lost", now - timedelta(hours=2, minutes=30)), _ev("off", now - timedelta(hours=2))]})
    bot.sent.clear()
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 1 and "кнопку" not in bot.sent[0]["text"]
    since = await get_state("hb_alerted:zima")

    async def watch(hours):
        [job] = [await heartbeats.job_state("zima", 60, None, now + timedelta(hours=hours))]
        await scheduler._watch_silence(job, now + timedelta(hours=hours))
        return job

    await watch(0.5)
    assert len(bot.sent) == 1
    job = await watch(1.1)
    text = bot.sent[1]["text"]
    assert len(bot.sent) == 2 and "нажать кнопку на ИБП" in text and "отсюда не видно" in text and "нет света с" not in text
    assert "нет света с" not in heartbeats.digest_line(job)[0] and await get_state("hb_alerted:zima") == since
    await watch(9)
    assert len(bot.sent) == 2
    await settings.remove_heartbeat_job("zima")
    assert await get_state("hb_stuck:zima") is None


async def test_a_machine_back_while_the_button_is_being_said_stays_back(bot, db, monkeypatch):
    await settings.add_heartbeat_job("zima", 60)
    await set_state("hb_added:zima", "2000-01-01T00:00:00+00:00")
    now = datetime.now(UTC)
    await _post({"power": [_ev("lost", now - timedelta(hours=5)), _ev("off", now - timedelta(hours=4))]})
    await set_state("hb_alerted:zima", (now - timedelta(hours=3)).isoformat())
    said = []

    async def send(text, *args, **kwargs):
        said.append(text)
        await set_state("hb_alerted:zima", None)            # what the webhook does when the job is in touch again
        return True

    monkeypatch.setattr(scheduler.notifier, "send", send)
    await scheduler._watch_silence(await heartbeats.job_state("zima", 60, None, now), now)
    assert len(said) == 1 and "нажать кнопку на ИБП" in said[0]
    assert await get_state("hb_alerted:zima") is None


async def test_first_noticed_hours_later_the_button_is_in_the_only_message(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    await set_state("hb_added:zima", "2000-01-01T00:00:00+00:00")
    d = _day()
    await _post({"power": [_ev("lost", d), _ev("off", d + timedelta(minutes=20))]})
    bot.sent.clear()
    await scheduler.run_heartbeat_watch()
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 1 and "нажать кнопку на ИБП" in bot.sent[0]["text"]
    card, _ = await hb_screens.job_screen("zima")
    assert "нажать кнопку на ИБП" in card


async def test_a_machine_silent_on_the_battery_says_nothing_of_the_button(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    await set_state("hb_added:zima", "2000-01-01T00:00:00+00:00")
    await _post({"power": [_ev("lost", _day())]})
    bot.sent.clear()
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 1 and "кнопку" not in bot.sent[0]["text"]


async def test_a_ups_out_of_reach_is_said_once_and_so_is_its_return(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    d = _day()
    assert (await _post({"power": [_ev("ups-lost", d, usb=False, line="ИБП")]}))[0] == 200
    assert "не видит свой ИБП с" in bot.sent[0]["text"] and "попроси того, кто дома" in bot.sent[0]["text"] and bot.sent[0]["silent"]
    # The report's line about the same is no news in the morning, though a morning came before the report.
    await scheduler._morning_news()
    items = [{"name": n, "level": "warning", "text": "x"} for n in ("ИБП", "RAID")]
    await _post({"kind": "server", "items": items, "heartbeat": False})
    said = {x.key: x.said for x in (await todo.waiting())[0]}
    assert said["report:zima:ИБП"] and not said["report:zima:RAID"]
    bot.sent[1:] = []
    await _post({"power": [_ev("ups-lost", d + timedelta(minutes=5))]})
    assert len(bot.sent) == 1 and not (await power.of("zima")).dark
    await _post({"power": [_ev("ups-back", d + timedelta(minutes=43))]})
    assert len(bot.sent) == 1 and "снова видит свой ИБП — не видела 43 мин" in bot.over[0]
    await _post({"power": [_ev("ups-back", d + timedelta(minutes=44))]})
    assert len(bot.sent) == len(bot.over) == 1
    # Both in one batch, no internet in between: one message, no alarm.
    await _post({"power": [_ev("ups-lost", d + timedelta(hours=2)), _ev("ups-back", d + timedelta(hours=3))]})
    assert len(bot.sent) == 2 and bot.sent[1]["text"].startswith("✅") and "🟠" not in bot.sent[1]["text"]


async def test_a_ups_out_of_reach_does_not_touch_the_story_of_a_cut(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    d = _day()
    await _post({"power": [_ev("lost", d), _ev("ups-lost", d + timedelta(minutes=3), usb=True)]})
    mains, ups = [m["text"] for m in bot.sent]                   # two stories, each with its own end
    assert "там нет света" in mains and "не видит свой ИБП" in ups and "USB-кабель ИБП и через 10 секунд" in ups
    await _post({"power": [_ev("back", d + timedelta(minutes=12))]})
    assert "не было 12 мин" in bot.over[0] and "ИБП" not in bot.edited[0]["text"]
    assert (await power.of("zima")).ups
    await _post({"power": [_ev("ups-back", d + timedelta(minutes=30))]})
    assert "не видела 27 мин" in bot.over[1] and len(bot.sent) == 2 and not (await power.of("zima")).ups


async def test_a_state_of_the_version_before_is_read(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    d = _day()
    await set_state("hb_power:zima", json.dumps({"seen": 5, "events": [_ev("lost", d)]}))
    assert (await power.of("zima")).dark and (await power.of("zima")).ups is None


def test_only_what_the_wrong_clock_timed_is_moved(monkeypatch):
    moment = datetime.now(UTC)
    now = int(moment.timestamp())

    class Frozen(datetime):         # the offsets are exact: a second passing in between would change them
        @classmethod
        def now(cls, tz=None):
            return moment

    monkeypatch.setattr(power, "datetime", Frozen)

    def steps(*events):
        return list(power._ahead([{"id": i, "event": e, "at": now + at} for i, (e, at) in enumerate(events)]).values())

    assert steps(("lost", -3000), ("off", -1800), ("on", 9000)) == [0, 0, 9000]             # wrong only after the boot
    assert steps(("lost", 6000), ("off", 7200), ("on", 9000)) == [9000] * 3                 # wrong all along
    assert steps(("lost", 10800), ("back", 0)) == [10800, 0]                                # set right in between
    assert steps(("back", 9000), ("ups-lost", 8880)) == [9000, 9000]                        # written a little late


async def test_a_ups_away_for_less_than_an_hour_is_not_said(bot, db):
    """Six minutes and half an hour without its UPS are no news — a machine finds it again by itself."""
    await settings.add_heartbeat_job("zima", 60)
    now = datetime.now(UTC)
    report = {"kind": "server", "items": [ITEM]}
    await _post({**report, "power": [_ev("ups-lost", now - timedelta(minutes=30), usb=False, line="ИБП")]})
    await scheduler.run_heartbeat_watch()
    assert bot.sent == [] and (await power.of("zima")).ups
    await _post({**report, "power": [_ev("ups-back", now - timedelta(minutes=1))]})
    assert bot.sent == [] and not (await power.of("zima")).ups
    # Both in one batch, 28 minutes apart: the same.
    d = _day()
    await settings.add_heartbeat_job("nas", 60)
    await _post({"power": [_ev("ups-lost", d), _ev("ups-back", d + timedelta(minutes=28))]}, "nas")
    assert bot.sent == []


async def test_the_end_of_a_told_ups_loss_is_told_whatever_came_with_it(bot, db):
    """No internet there: the return comes in one batch with another loss."""
    d = _day()
    for job, after in (("zima", []), ("nas", [_ev("ups-back", d + timedelta(hours=2, minutes=5))])):
        await settings.add_heartbeat_job(job, 60)
        await _post({"power": [_ev("ups-lost", d, usb=False)]}, job)
        n = len(bot.over)
        await _post({"power": [_ev("ups-back", d + timedelta(hours=1, minutes=59)),
                               _ev("ups-lost", datetime.now(UTC) if not after else d + timedelta(hours=2)), *after]}, job)
        assert len(bot.over) == n + 1, job
        assert bot.over[-1].startswith(f"✅ «{job}» снова видит свой ИБП — не видела 1 ч 59 мин")
        assert bool((await power.of(job)).ups) == (not after)
    assert not (await power.of("zima")).ups["told"]                     # the new loss is a story of its own


async def test_a_ups_away_for_an_hour_is_said_by_the_watch_once(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    now = datetime.now(UTC)
    report = {"kind": "server", "items": [{"name": "ИБП", "level": "warning", "text": "нет данных"}]}
    await _post({**report, "power": [_ev("ups-lost", now - timedelta(minutes=50), usb=False, line="ИБП")]})
    assert bot.sent == []
    async def said():
        return {x.key: x.said for x in (await todo.waiting())[0]}["report:zima:ИБП"]
    assert not await said()                                              # nobody was told yet
    state = json.loads(await get_state("hb_power:zima"))
    state["ups"]["at"] -= 900                                            # a quarter of an hour later
    await set_state("hb_power:zima", json.dumps(state))
    await scheduler.run_heartbeat_watch()
    await scheduler.run_heartbeat_watch()
    [m] = bot.sent
    assert "не видит свой ИБП с" in m["text"] and "попроси того, кто дома" in m["text"] and await said()
    await _post({**report, "power": [_ev("ups-back", now)]})
    assert len(bot.sent) == 1 and bot.over[0].startswith("✅ «zima» снова видит свой ИБП — не видела 1 ч 5 мин")


async def test_the_end_of_a_told_ups_loss_goes_into_its_own_message(bot, db):
    """The return, then a whole new loss of two hours, in one batch: two stories, each with its own length."""
    await settings.add_heartbeat_job("zima", 60)
    d = _day()
    await _post({"power": [_ev("ups-lost", d, usb=False)]})
    await _post({"power": [_ev("ups-back", d + timedelta(hours=1, minutes=30)), _ev("ups-lost", d + timedelta(hours=3), usb=False),
                           _ev("ups-back", d + timedelta(hours=5))]})
    assert len(bot.over) == 1 and "не видела 1 ч 30 мин" in bot.over[0]
    assert len(bot.sent) == 2 and "не видела 2 ч" in bot.sent[1]["text"]
    assert not (await power.of("zima")).ups


async def test_a_ups_return_that_reached_nobody_is_repeated_without_the_mains(bot, db, monkeypatch):
    await settings.add_heartbeat_job("zima", 60)
    d, said = _day(), []
    await _post({"power": [_ev("ups-lost", d, usb=False)]})
    refused = [True]

    async def send(text, priority, **_):
        said.append(text)
        return not ("ИБП" in text and refused and refused.pop())

    monkeypatch.setattr("web.webhook.notifier.send", send)
    batch = {"power": [_ev("lost", d + timedelta(hours=2)), _ev("ups-back", d + timedelta(hours=3))]}
    assert (await _post(batch))[0] == 503
    assert (await _post(batch))[0] == 200
    assert len(said) == 3 and said[1] == said[2] and "снова видит свой ИБП" in said[2]
    assert (await power.of("zima")).dark and not (await power.of("zima")).ups


async def test_what_the_watch_told_is_saved_once_the_database_is_back(bot, db, monkeypatch):
    await settings.add_heartbeat_job("zima", 60)
    await _post({"power": [_ev("ups-lost", datetime.now(UTC) - timedelta(minutes=50), usb=False)]})
    state = json.loads(await get_state("hb_power:zima"))
    state["ups"]["at"] -= 900
    await set_state("hb_power:zima", json.dumps(state))
    real = power.set_state

    async def full(key, value):
        raise sqlite3.OperationalError("database or disk is full")

    monkeypatch.setattr(power, "set_state", full)
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 1 and power._unsaved
    monkeypatch.setattr(power, "set_state", real)
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 1 and not power._unsaved
    assert json.loads(await get_state("hb_power:zima"))["ups"]["told"]
