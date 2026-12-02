"""Does the site open in the audience's countries (monitors/reach.py): the
verdict per country, the incident on the second round, the recovery only when
the named country answered, the alert's words and the country picker."""

from aiohttp import web
from aiohttp.test_utils import TestServer

from handlers import setup
from monitors import reach
from reports import formatter, scheduler
from services import humanize, integrations, sitestatus
from tests.conftest import FakeCall

RU_DOWN = {"ru": (0, 3), "kz": (1, 1)}
ALL_UP = {"ru": (3, 3), "kz": (1, 1)}


def test_a_country_is_down_when_fewer_than_half_of_its_nodes_opened_the_site():
    assert reach.is_down(0, 3) and reach.is_down(1, 3) and reach.is_down(0, 1)
    assert not reach.is_down(2, 3) and not reach.is_down(1, 2) and not reach.is_down(1, 1)
    assert not reach.is_down(0, 0)                               # silent nodes are no verdict
    assert reach.nodes_for(("ru",)) == [f"ru{n}.node.check-host.net" for n in (1, 2, 3)]
    text = reach.message({"ru": (0, 3), "kz": (0, 1)})
    assert text == "не открывается из: kz 0/1, ru 0/3"
    assert reach.countries_in(text) == [("kz", 0, 1), ("ru", 0, 3)]


async def test_ask_counts_nodes_by_country_and_keeps_private_hosts_home(monkeypatch):
    asked = []

    async def start(request):
        asked.append(request.query.getall("node"))
        return web.json_response({"ok": 1, "request_id": "r1"})

    async def result(request):
        return web.json_response({
            "ru1.node.check-host.net": [[0, 3.0, "Connection timed out", None, None]],
            "ru2.node.check-host.net": [[0, 3.0, "Connection timed out", None, None]],
            "ru3.node.check-host.net": None,                               # still silent
            "kz1.node.check-host.net": [[1, 0.2, "OK", "200", "1.2.3.4"]],
        })

    app = web.Application()
    app.router.add_get("/check-http", start)
    app.router.add_get("/check-result/{rid}", result)
    monkeypatch.setattr(reach, "POLL_PAUSES", (0,))

    async def public(url):                                   # no DNS in tests: the name is a public one
        return False
    monkeypatch.setattr(reach, "resolves_private", public)
    async with TestServer(app) as server:
        monkeypatch.setattr(reach, "API", str(server.make_url("")).rstrip("/"))
        assert await reach.ask("http://192.168.1.1/", ("ru",)) == {} and asked == []
        seen = await reach.ask("https://example.com/shop?token=1", ("ru", "kz"))
    assert seen == {"ru": (0, 2), "kz": (1, 1)}
    assert asked == [[f"{c}{n}.node.check-host.net" for c in ("ru", "kz") for n in (1, 2, 3)]]


async def test_the_incident_opens_on_the_second_round_rings_and_closes_when_the_country_answers(
        bot, db, monkeypatch):
    sid = await db.activate_or_create_site("https://r.test")
    await sitestatus.update(sid, "avail", status="ok", ms=300, error=None)
    monkeypatch.setattr(reach, "PAUSE_BETWEEN_SITES", 0)
    rounds = iter([RU_DOWN, RU_DOWN, {"kz": (1, 1)}, ALL_UP])

    async def fake_ask(url, countries):
        return next(rounds)
    monkeypatch.setattr(reach, "ask", fake_ask)

    await scheduler.run_reach_checks()                     # no country picked: nothing is asked
    assert "reach" not in await sitestatus.get(sid)

    await integrations.set_value("audience", "ru,kz")
    await scheduler.run_reach_checks()                     # the first round only remembers
    assert not await db.get_active_incidents() and bot.sent == []
    await scheduler.run_reach_checks()                     # the second in a row: 🔴
    (inc,) = await db.get_active_incidents()
    assert inc["check_type"] == "reach" and inc["severity"] == "critical"
    alert = bot.sent[-1]["text"]
    assert alert.startswith("🔴 r.test не открывается из России (0 из 3 точек)")
    assert "У меня сайт открывается" in alert and "Что делать:" in alert and "Казахстан" not in alert
    assert bot.sent[-1].get("disable_notification") is not True          # it rings

    await scheduler.run_reach_checks()                     # Russia's nodes said nothing: not a recovery
    assert len(await db.get_active_incidents()) == 1
    await scheduler.run_reach_checks()
    assert not await db.get_active_incidents()
    assert bot.sent[-1]["text"] == "✅ r.test снова открывается из России."

    await db.save_incident(sid, "reach", reach.message({"ru": (0, 3)}), "critical")
    await integrations.set_value("audience", "off")        # the check is switched off: its finding goes quietly
    sent = len(bot.sent)
    await scheduler.run_reach_checks()
    assert not await db.get_active_incidents() and len(bot.sent) == sent


async def test_a_site_that_is_down_for_the_bot_is_left_to_the_availability_alert(bot, db, monkeypatch):
    sid = await db.activate_or_create_site("https://down.test")
    await sitestatus.update(sid, "avail", status="error", ms=None, error="HTTP 502")

    async def must_not_ask(url, countries):
        raise AssertionError("asked about a site that is down")
    monkeypatch.setattr(reach, "ask", must_not_ask)
    r = await reach.check_reach("https://down.test", ("ru",))
    assert r.ok and not r.incident_new


def test_the_words_of_the_finding_in_both_languages():
    text = reach.message({"ru": (0, 3), "kz": (0, 1)})
    assert humanize.incident_headline("reach", text, "ex.test") == (
        "ex.test не открывается из Казахстана (0 из 1 точки) и из России (0 из 3 точек)")
    assert humanize.classify("reach", text) == "reach"
    assert len(humanize.explain("reach", text).steps) == 4


async def test_the_picker_switches_the_check_on_and_off(bot, db):
    text, kb = setup.second_opinion_screen()
    assert "🌍 Страны аудитории: не выбраны" in [b.text for row in kb.inline_keyboard for b in row]
    call = FakeCall("setup:au:ru")
    await setup.cb_audience_pick(call)
    await setup.cb_audience_pick(FakeCall("setup:au:kz"))
    assert integrations.audience_countries() == ("ru", "kz") and call.answers == ["Добавил"]
    text, kb = setup.audience_screen()
    labels = [b.text for row in kb.inline_keyboard for b in row]
    assert "✅ из России" in labels and "✅ из Казахстана" in labels and "из Турции" in labels
    assert "Сейчас: из России, из Казахстана." in text and "дата-центрах" in text

    for country in ("tr", "de", "nl"):
        await setup.cb_audience_pick(FakeCall(f"setup:au:{country}"))
    over = FakeCall("setup:au:us")
    await setup.cb_audience_pick(over)                     # a sixth is refused
    assert over.answers == ["Не больше 5 стран — сними одну"] and len(integrations.audience_countries()) == 5
    await setup.cb_audience_pick(FakeCall("setup:au:xx"))  # not on the list: ignored
    for country in ("ru", "kz", "tr", "de", "nl"):
        await setup.cb_audience_pick(FakeCall(f"setup:au:{country}"))
    assert integrations.audience_countries() == ()
    assert formatter.format_reach_alert  # the alert formatter exists for the scheduler
