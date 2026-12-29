"""🖥 A machine must be closed from the internet: whose address is tried,
what counts as open, what is said once, and that no address leaks."""

import errno
import json
import sqlite3
from datetime import timedelta
from types import SimpleNamespace

import pytest
from conftest import FakeCall, buttons

from db.database import get_state, set_state, shareable_copy
from handlers import blocks, overview, todo
from services import heartbeats, outside, settings, sitestatus
from utils.clock import utcnow

IP, VPS = "8.8.4.4", "8.8.8.8"          # any public addresses: nothing is ever connected to


@pytest.fixture
def ports(monkeypatch):
    """{ip: open ports} instead of the network; "off" — the addresses that are silent."""
    found: dict = {}

    async def is_open(ip, port):
        if ip in found.get("off", ()):
            return None
        return port in found.get(ip, ()) or (ip, port) in outside._CONTROL[:found.get("control", 1)]
    monkeypatch.setattr(outside, "_is_open", is_open)
    monkeypatch.setattr(outside, "_AGAIN", 0)
    return found


async def machine(job: str = "nas", server: bool = True, address: str | None = IP):
    await settings.add_heartbeat_job(job, 1440)
    await heartbeats.save_status(job, heartbeats.parse_status({"title": job.upper(), "kind": "server" if server else "bot", "items": [{"name": "Память", "level": "ok", "text": "ок"}]}))
    if address:
        await outside.note_address(job, address)


async def test_only_the_owners_servers_are_tried(bot, db, ports):
    await machine("nas")
    await machine("laptop", server=False)
    await db.activate_or_create_site("https://ex.test")
    await db.activate_or_create_site(f"tcp://{VPS}:443")
    assert {x.key: (x.address, set(x.watched)) for x in await outside.targets()} == {
        "job:nas": (IP, set()), f"host:{VPS}": (VPS, {443})}


async def test_a_refusal_for_a_host_is_believed_when_its_check_passes(bot, db, ports, monkeypatch):
    await db.activate_or_create_site(f"tcp://{VPS}:443")
    await db.activate_or_create_site(f"ping://{VPS}")
    live = {"status": "down"}

    async def check(url, manage=True):              # the router answers a ping for a machine that is off
        return SimpleNamespace(**live) if url.startswith("tcp") else SimpleNamespace(status="ok")
    monkeypatch.setattr(outside, "check_availability", check)
    ports[VPS] = {445}
    await outside.run()
    ports[VPS] = set()
    await outside.run()
    assert (await outside.verdicts())[f"host:{VPS}"].bad == [445] and len(bot.sent) == 1
    live["status"] = "ok"
    await outside.run()
    assert (await outside.verdicts())[f"host:{VPS}"].bad == [] and len(bot.sent) == len(bot.over) == 1


async def test_a_host_moved_to_a_home_address_has_no_open_ports(bot, db, ports, monkeypatch):
    await db.activate_or_create_site("tcp://nas.example.com:443")
    at = {"ip": VPS}

    async def where(address):
        return at["ip"]

    async def down(url, manage=True):
        return SimpleNamespace(status="down")
    monkeypatch.setattr(outside, "_resolve", where)
    monkeypatch.setattr(outside, "check_availability", down)
    ports[VPS] = {445}
    await outside.run()
    assert (await outside.verdicts())["host:nas.example.com"].bad == [445]
    at["ip"] = "192.168.1.5"
    await outside.run()
    assert (await outside.verdicts())["host:nas.example.com"].bad == []


@pytest.mark.parametrize("junk", [None, "", "x", "192.168.1.5", "127.0.0.1", "10.0.0.1", "100.64.0.1", "::1"])
async def test_only_a_public_address_is_remembered(db, junk):
    await outside.note_address("nas", junk)
    assert await get_state("hb_from:nas") is None
    await outside.note_address("nas", f"::ffff:{IP}")
    assert await outside._address("nas") == IP
    await set_state("hb_from:nas", f"{IP} {(utcnow() - timedelta(days=2)).isoformat()}")
    assert await outside._address("nas") is None            # the provider may have given it to somebody else


async def test_an_open_port_is_said_once_and_waits_in_the_list(bot, db, ports):
    await machine()
    ports[IP] = {445}
    await outside.run()
    [sent] = bot.sent
    assert sent["text"].startswith("🟠 NAS: из интернета открыт порт 445 (SMB).") and IP not in sent["text"]
    await outside.run()
    assert len(bot.sent) == 1
    [x] = (await todo._now())[0]
    assert x.title == "NAS" and "👌 Так и должно быть" in buttons(todo.card(x)[1])
    ports[IP] = {445, 22}
    await outside.run()
    assert len(bot.sent) == 2 and "22 (SSH)" in bot.sent[-1]["text"] and "445" not in bot.sent[-1]["text"]
    ports[IP] = set()
    await outside.run()
    assert (await todo._now())[0] == [] and (await outside.verdicts())["job:nas"].words.startswith("закрыто — смотрел адрес")
    assert bot.sent[-1]["text"].startswith("✅ NAS: порт 22 (SSH), 445 (SMB) из интернета больше не открыт. Был открыт")
    ports[IP] = {445}
    await outside.run()
    assert len(bot.sent) == 4                       # closed and open again is news again


async def test_open_on_purpose(bot, db, ports):
    await db.activate_or_create_site(f"tcp://{VPS}:443")
    ports[VPS] = {22, 443}
    await outside.run()
    [sent] = bot.sent
    assert "22 (SSH)" in sent["text"] and "443" not in sent["text"]           # watched by a check: meant
    data = sent["reply_markup"].inline_keyboard[0][0].callback_data
    assert len(data.encode()) <= 64 and VPS not in data
    call = FakeCall(data)
    await todo.cb_allow(call)
    assert call.message.texts[-1].startswith("👌 Запомнил")
    await outside.run()
    assert len(bot.sent) == 1 and (await todo._now())[0] == []
    assert (await outside.verdicts())[f"host:{VPS}"].words == "открыто только нужное: 22, 443"
    call = FakeCall("out:ok:0000000000:2:a")
    await todo.cb_allow(call)
    assert call.message.texts[-1] == "Этого сервера уже нет в списке."


async def test_a_message_that_did_not_go_is_owed(bot, db, ports, monkeypatch):
    await machine()
    ports[IP] = {23}
    real = outside.notifier.send

    async def refused(*args, **kwargs):
        return False
    monkeypatch.setattr(outside.notifier, "send", refused)
    await outside.run()
    monkeypatch.setattr(outside.notifier, "send", real)
    await outside.run()
    assert len(bot.sent) == 1


async def test_what_cannot_be_judged_is_never_fine(bot, db, ports):
    """Everything open is a middlebox; the VPN server's address is not the machine's own; no address yet."""
    await machine("nas")
    ports[IP] = set(outside.PORTS)
    await machine("mini", address=VPS)
    await machine("new", address=None)
    await db.activate_or_create_site(f"tcp://{VPS}:443")
    await outside.run()
    v = await outside.verdicts()
    assert {k: v[k].icon for k in ("job:nas", "job:mini", "job:new")} == {"job:nas": "⚠️", "job:mini": "⚠️", "job:new": "⏳"}
    assert bot.sent == []
    state = json.loads(await get_state(outside.STATE))
    state["job:nas"] = {"open": [], "at": (utcnow() - timedelta(days=2)).isoformat()}
    await set_state(outside.STATE, json.dumps(state))
    assert (await outside.verdicts())["job:nas"].icon == "⏳"                  # an old answer is no answer
    assert (await outside._probe("2001:4860:4860::8888", set()))["why"] == "ipv6"
    assert await outside._probe("192.168.1.5", set()) == {"open": [], "private": True}


async def test_a_port_that_answered_once_is_not_open(db, monkeypatch):
    asked = []

    async def once(ip, port):
        asked.append(port)
        return port == 22 and asked.count(22) == 1
    monkeypatch.setattr(outside, "_is_open", once)
    monkeypatch.setattr(outside, "_AGAIN", 0)
    assert await outside._probe(IP, set()) == {"open": []}


async def test_the_card_says_it_and_the_address_stays_inside(bot, db, ports, tmp_path):
    await machine()
    ports[IP] = {445}
    await outside.run()
    call = FakeCall("ent:j:nas")
    await blocks.cb_entity(call)
    card = call.message.texts[-1]
    assert "🟠 <b>Снаружи</b> — открыт порт 445 (SMB) — а должна быть закрыта" in card and IP not in card
    call = FakeCall(next(b.callback_data for row in call.message.markups[-1].inline_keyboard for b in row
                         if b.callback_data.startswith("out:ok:")))
    await todo.cb_allow(call)
    assert "🖥 Машины" in call.message.texts[-1]
    path = tmp_path / "copy.db"
    await shareable_copy(str(path))
    rows = sqlite3.connect(path).execute("SELECT key, value FROM bot_state").fetchall()
    assert not [k for k, value in rows if IP in f"{k}{value}"]


async def test_every_port_shown_is_allowed(bot, db, ports):
    await machine()
    ports[IP] = set(list(outside.PORTS)[:12])
    await outside.run()
    data = bot.sent[0]["reply_markup"].inline_keyboard[0][0].callback_data
    assert len(data.encode()) <= 64
    await todo.cb_allow(FakeCall(data))
    assert (await todo._now())[0] == []
    assert outside.unpack(outside._pack(outside.PORTS)) == list(outside.PORTS) and outside.unpack("x") == []


async def test_nothing_is_judged_while_the_bot_cannot_see_out(bot, db, ports, monkeypatch):
    """Its own network is not «закрыто, как и должно быть»: the last answer stays."""
    await machine()
    ports[IP] = {445}
    await outside.run()
    ports |= {IP: set(), "control": 0}
    await outside.run()
    assert (await outside.verdicts())["job:nas"].bad == [445]

    async def refused(ip, port):
        raise outside.CannotSee
    monkeypatch.setattr(outside, "_is_open", refused)
    await outside.run()
    assert (await outside.verdicts())["job:nas"].bad == [445]


@pytest.mark.parametrize("error, own", [(errno.ENETUNREACH, True), (errno.EMFILE, True), (errno.ECONNREFUSED, False), (None, False)])
async def test_the_bots_own_trouble_is_not_a_closed_port(monkeypatch, error, own):
    async def fail(*args):
        raise OSError(error, "x") if error else TimeoutError
    monkeypatch.setattr(outside.asyncio, "open_connection", fail)
    if own:
        with pytest.raises(outside.CannotSee):
            await outside._is_open(IP, 22)
    else:
        assert await outside._is_open(IP, 22) is (False if error else None)       # refused; silent


async def test_the_silence_of_a_machine_that_is_off_is_not_a_closed_port(bot, db, ports, monkeypatch):
    await machine()
    sid = await db.activate_or_create_site(f"tcp://{VPS}:443")
    await sitestatus.update(sid, "avail", status="ok", ms=5, error=None)       # it passed once: says nothing of now
    live = {"status": "down"}

    async def check(url, manage=True):
        assert url == f"tcp://{VPS}:443" and not manage
        return SimpleNamespace(**live)
    monkeypatch.setattr(outside, "check_availability", check)
    ports |= {IP: {22, 445}, VPS: {22}}
    await outside.run()
    await outside.run_again()                       # nothing in doubt
    assert len(bot.sent) == 2

    async def bad():
        v = await outside.verdicts()
        return v["job:nas"].bad, v[f"host:{VPS}"].bad
    ports["off"] = {IP, VPS}
    await set_state("hb_from:nas", f"{IP} {(utcnow() - timedelta(hours=2)).isoformat()}")
    await outside.run()
    await outside.run_again()                       # marked since the last look, but is it still on?
    assert await bad() == ([22, 445], [22]) and len(bot.sent) == 2
    await set_state("hb_from:nas", f"{IP} {utcnow().isoformat()}")     # it is there: a firewall now
    live["status"] = "ok"
    await outside.run_again()
    assert await bad() == ([], []) and len(bot.sent) == len(bot.over) == 2


async def test_a_refusal_at_a_marks_address_may_be_the_routers(bot, db, ports):
    await machine()
    ports[IP] = {445}
    await outside.run()
    ports[IP] = set()                               # refused, not silent
    await set_state("hb_from:nas", f"{IP} {(utcnow() - timedelta(hours=2)).isoformat()}")
    await outside.run()
    assert (await outside.verdicts())["job:nas"].bad == [445] and len(bot.sent) == 1


async def test_two_machines_behind_one_address_are_not_told_apart(bot, db, ports):
    await machine("nas")
    await machine("vpn")
    ports[IP] = {22}
    await outside.run()
    assert {v.icon for v in (await outside.verdicts()).values()} == {"⚠️"} and bot.sent == []


async def test_one_machine_out_of_reach_does_not_stop_the_rest(bot, db, ports, monkeypatch):
    await machine("nas")
    await machine("mini", address=VPS)
    ports |= {IP: {445}, VPS: set()}
    await outside.run()
    real = outside._is_open

    async def lost(ip, port):
        if ip == IP:
            raise outside.CannotSee
        return await real(ip, port)
    monkeypatch.setattr(outside, "_is_open", lost)
    ports[VPS] = {22}
    await outside.run()
    v = await outside.verdicts()
    assert v["job:mini"].bad == [22] and v["job:nas"].bad == [445] and "проверено" in v["job:nas"].words
    state = json.loads(await get_state(outside.STATE))
    state["job:nas"]["at"] = (utcnow() - timedelta(days=9)).isoformat()
    await set_state(outside.STATE, json.dumps(state))
    assert (await outside.verdicts())["job:nas"].bad == [445]           # an old «open» is not forgotten


async def test_a_server_in_another_section_still_shows_its_ports(bot, db, ports):
    await machine()
    await overview.set_section("nas", "copies")
    ports[IP] = {445}
    await outside.run()
    [x] = (await todo._now())[0]
    assert x.section == "copies" and x.title == "NAS"
    call = FakeCall("ent:j:nas")
    await blocks.cb_entity(call)
    assert "<b>Снаружи</b> — открыт порт 445" in call.message.texts[-1]
    assert "👌 Так и должно быть" in buttons(call.message.markups[-1])


async def test_an_open_port_outlives_an_address_that_cannot_be_judged(bot, db, ports, monkeypatch):
    await machine()
    ports[IP] = {445}
    await outside.run()

    async def shared(ip, skip):
        return {"why": "shared"}
    real = outside._probe
    monkeypatch.setattr(outside, "_probe", shared)
    await outside.run()
    assert (await outside.verdicts())["job:nas"].bad == [445] and len(bot.sent) == 1
    monkeypatch.setattr(outside, "_probe", real)
    ports[IP] = set()
    await outside.run()
    assert (await outside.verdicts())["job:nas"].bad == []


async def test_open_on_purpose_outlives_the_row(bot, db, ports):
    """The machine gets a check of its address, and loses it for a while."""
    await machine()
    ports[IP] = {22}
    await outside.run()
    await outside.allow(outside._tag("job:nas"), [22])
    status = heartbeats.parse_status({"title": "NAS", "kind": "server", "host": IP, "items": [{"name": "Память", "level": "ok", "text": "ок"}]})
    await heartbeats.save_status("nas", status)
    url = f"tcp://{IP}:443"
    sid = await db.activate_or_create_site(url)
    await outside.run()
    assert f"host:{IP}" in await outside.verdicts() and len(bot.sent) == 1
    assert await db.deactivate_site(sid)                    # known by its report alone again
    await outside.run()
    assert [x.key for x in await outside.targets()] == ["job:nas"] and len(bot.sent) == 1
    sid = await db.activate_or_create_site(url)
    await outside.run()
    ports[IP] = {22, 445}
    await outside.allow(outside._tag(f"host:{IP}"), [445])      # allowed under one name, known under the other
    assert await db.deactivate_site(sid)
    await outside.run()
    assert len(bot.sent) == 1
    sid = await db.activate_or_create_site(url)
    await outside.run()
    await settings.remove_heartbeat_job("nas")
    assert await db.deactivate_site(sid)
    await outside.run()
    assert not await outside.targets()
    await db.activate_or_create_site(url)
    await outside.run()
    assert len(bot.sent) == 1


async def test_a_watched_port_is_watched_under_every_name(bot, db, ports, monkeypatch):
    async def resolve(host):
        return VPS
    monkeypatch.setattr(outside, "_resolve", resolve)
    await db.activate_or_create_site("tcp://vpn.example.com:443")
    await db.activate_or_create_site(f"ping://{VPS}")
    ports[VPS] = {443}
    await outside.run()
    assert bot.sent == []


async def test_a_port_meant_to_be_open_is_meant_under_every_name(bot, db, ports, monkeypatch):
    async def resolve(host):
        return VPS
    monkeypatch.setattr(outside, "_resolve", resolve)
    await db.activate_or_create_site("tcp://vpn.example.com:443")
    ports[VPS] = {22, 443}
    await outside.run()
    await outside.allow(outside._tag("host:vpn.example.com"), [22])
    await db.activate_or_create_site(f"ping://{VPS}")               # its second name, added later
    await outside.run()
    assert len(bot.sent) == 1 and (await todo._now())[0] == []
    ports[VPS] |= {23}
    await outside.run()
    await outside.allow(outside._tag(f"host:{VPS}"), [23])          # answered once, under either
    assert (await todo._now())[0] == []


async def _marked(ago: timedelta, ip: str = IP):
    await set_state("hb_from:nas", f"{ip} {(utcnow() - ago).isoformat()}")


async def test_a_new_port_at_an_address_not_heard_from_lately_is_not_the_machines(bot, db, ports):
    """The provider may have given the address to somebody else since the last mark."""
    await machine()
    ports[IP] = {445}
    await outside.run()
    ports[IP] = {445, 22}
    await _marked(timedelta(hours=5))
    await outside.run()
    assert len(bot.sent) == 1 and (await outside.verdicts())["job:nas"].bad == [445]
    await outside.run_again()                           # no mark yet
    assert len(bot.sent) == 1
    await _marked(timedelta(minutes=1))
    await outside.run_again()
    assert len(bot.sent) == 2 and "22 (SSH)" in bot.sent[-1]["text"]


async def test_nothing_known_and_no_fresh_mark_is_waited_for(bot, db, ports):
    await machine()
    ports[IP] = {22}
    await _marked(timedelta(hours=5))
    await outside.run()
    v = (await outside.verdicts())["job:nas"]
    assert v.icon == "⏳" and "сразу после следующего" in v.words and bot.sent == []


async def test_a_look_that_is_owed_outlives_one_without_an_address(bot, db, ports):
    await machine()
    ports[IP] = {22}
    await _marked(timedelta(hours=5))
    await outside.run()
    await _marked(outside.STALE + timedelta(hours=1))
    await outside.run()                                 # the address is too old to ask: no verdict again
    assert bot.sent == []
    await outside.note_mark("nas", IP)
    await outside.run_again()
    assert len(bot.sent) == 1 and (await outside.verdicts())["job:nas"].bad == [22]


async def test_a_look_that_is_owed_outlives_a_short_trouble_and_not_a_lasting_one(bot, db, ports, monkeypatch):
    await machine()
    ports[IP] = {22}
    await _marked(timedelta(hours=5))
    await outside.run()
    await outside.note_mark("nas", IP)
    real, asked = outside._probe, []

    async def no_way(ip, others):
        asked.append(ip)
        raise outside.CannotSee
    monkeypatch.setattr(outside, "_probe", no_way)
    await outside.run_again()
    monkeypatch.setattr(outside, "_probe", real)
    await outside.run_again()                           # the way is back: said now, not in half a day
    assert len(bot.sent) == 1 and (await outside.verdicts())["job:nas"].bad == [22]
    ports[IP] = {22, 445}
    await _marked(timedelta(hours=5))
    await outside.run()
    await outside.note_mark("nas", IP)
    monkeypatch.setattr(outside, "_probe", no_way)
    asked.clear()
    for _ in range(5):
        await outside.run_again()
    assert len(asked) == 2                              # once more, not at every mark


async def test_an_address_that_changed_during_the_look_is_not_judged(bot, db, ports, monkeypatch):
    await machine()
    ports[IP] = {22}
    real = outside._probe

    async def moved(ip, others):
        found = await real(ip, others)
        await outside.note_address("nas", VPS)
        return found
    monkeypatch.setattr(outside, "_probe", moved)
    await outside.run()
    assert bot.sent == [] and (await outside.verdicts())["job:nas"].icon == "⏳"
    monkeypatch.setattr(outside, "_probe", real)
    ports[VPS] = {22}
    await outside.run_again()                           # at the new address, right away
    assert len(bot.sent) == 1 and (await outside.verdicts())["job:nas"].bad == [22]

    async def back(ip, others):
        found = await real(ip, others)
        await outside.note_address("nas", IP)
        return found
    monkeypatch.setattr(outside, "_probe", back)
    ports[VPS] = set()                                  # nobody there any more: not «closed»
    await outside.run()
    assert len(bot.sent) == 1 and (await outside.verdicts())["job:nas"].bad == [22]


async def test_each_port_says_its_own_time(bot, db, ports):
    await machine()
    ports[IP] = {445}
    await outside.run()
    state = json.loads(await get_state(outside.STATE))
    state["job:nas"]["since"] = (utcnow() - timedelta(days=3)).isoformat()      # a row of 4.2.0: one time for all
    await set_state(outside.STATE, json.dumps(state))
    ports[IP] = {445, 22}
    await outside.run()
    ports[IP] = {445}
    await outside.run()
    assert "порт 22 (SSH)" in bot.sent[-1]["text"] and "3 д" not in bot.sent[-1]["text"]
    ports[IP] = {445, 22}
    await outside.run()
    ports[IP] = set()
    await outside.run()
    assert "Были открыты: 22 — " in bot.sent[-1]["text"] and "445 — 3 д" in bot.sent[-1]["text"]


async def test_a_plain_mark_keeps_the_address_and_never_sets_one(db):
    await outside.note_mark("nas", IP)
    assert await get_state("hb_from:nas") is None
    await _marked(timedelta(hours=5))
    await outside.note_mark("nas", VPS)                 # the link opened by hand somewhere else
    assert not await outside._just_marked("job:nas") and await outside._address("nas") == IP
    for junk in (None, "x"):
        await outside.note_mark("nas", junk)
    await outside.note_mark("nas", f"::ffff:{IP}")
    assert await outside._just_marked("job:nas")


async def test_a_mark_does_not_bring_back_an_address_a_report_has_just_changed(db, monkeypatch):
    await _marked(timedelta(hours=5))
    real = outside.get_state

    async def read(key):
        row = await real(key)
        await outside.note_address("nas", VPS)          # the report comes in between
        return row
    monkeypatch.setattr(outside, "get_state", read)
    await outside.note_mark("nas", IP)
    monkeypatch.setattr(outside, "get_state", real)
    assert await outside._address("nas") == VPS
