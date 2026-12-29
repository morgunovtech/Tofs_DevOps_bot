"""BOT_LANG=en: every screen, alert and report renders without a Cyrillic
letter. Russian is the source and the lookup key (utils/i18n.py), so a key
that drifted from its English entry falls back to Russian and shows up here.
Russian itself is covered by every other test: with BOT_LANG=ru t() returns
its argument."""

import ast
import contextlib
import glob
import json
import re
import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from botkit import delivery, schema, watchdog
from conftest import FakeCall, FakeMessage, FakeState, buttons, queue_notification
from test_auto_actions import StaleCall
from test_docs import _config_with

import main
import services.deadlines
from db import database
from db.database import heartbeat_ping, save_incident, set_state
from handlers import (
    about,
    alerts,
    automation,
    blocks,
    commands,
    common,
    incidents,
    menu,
    mute,
    overview,
    site_settings,
    sites,
    speed,
    start,
    todo,
)
from handlers import (
    billing as bill_screens,
)
from handlers import (
    heartbeats as hb_screens,
)
from handlers import (
    mail as mail_screen,
)
from handlers import (
    maintenance as maint_screen,
)
from handlers import (
    security as security_screen,
)
from handlers import (
    seo as seo_screen,
)
from handlers import (
    settings as settings_screen,
)
from handlers import (
    setup as setup_screen,
)
from handlers import (
    tune as tune_screen,
)
from locales.en import PLURALS, STRINGS
from monitors import domain_checker, mail_checker, security_checker, seo_checker
from monitors.base import (
    AvailabilityResult,
    DnsChange,
    DomainInfo,
    DomainResult,
    LinkCheck,
    LinksResult,
    SeoProblem,
    SeoResult,
    SslInfo,
    SslResult,
)
from monitors.mail_checker import Delivery, MailResult
from monitors.security_checker import SecurityResult
from monitors.visitor_checker import VisitorsResult
from reports import formatter, scheduler, weekly
from services import (
    actions,
    billing,
    github,
    heartbeats,
    humanize,
    index_status,
    maintenance,
    notifier,
    outside,
    power,
    railway,
    register,
    screenshots,
    search_closed,
    seo_fixes,
    sitestatus,
    updates,
)
from services import settings as settings_service
from utils import i18n
from utils.clock import now_local, utcnow
from utils.i18n import fmt_duration, plural, t
from utils.text import clip, day_words, fmt_date

CYRILLIC = re.compile("[А-Яа-яЁё]")


@pytest.fixture(autouse=True)
def english():
    i18n.set_language("en")
    yield
    i18n.set_language("ru")


def english_only(text: str | None) -> None:
    assert text is not None
    hit = CYRILLIC.search(text)
    assert hit is None, f"Russian leaked at …{text[max(0, hit.start() - 40):hit.start() + 60]}…"


def screen_english(text: str, kb=None) -> None:
    english_only(text)
    for label in buttons(kb) if kb is not None else []:
        english_only(label)


def test_layer():
    assert t("🏠 Главная") == "🏠 Home"
    assert t("нет такого ключа — остаётся русским") == "нет такого ключа — остаётся русским"
    assert plural(1, "проблема", "проблемы", "проблем") == "problem"
    assert plural(21, "проблема", "проблемы", "проблем") == "problems"
    assert plural(2, "нет такого ключа", "x", "no key: the Russian many form") == "no key: the Russian many form"
    assert fmt_duration(185) == "3 h 5 min" and fmt_duration(2 * 1440 + 180) == "2 d 3 h" and day_words(date(2026, 12, 5)) == "Dec 5" and fmt_date("2026-10-15") == "Oct 15, 2026"
    i18n.set_language("ru")
    assert t("🏠 Главная") == "🏠 Главная"
    assert plural(22, "проблема", "проблемы", "проблем") == "проблемы"
    assert fmt_duration(185) == "3 ч 5 мин" and day_words(date(2026, 12, 5)) == "5 дек" and fmt_date("2026-10-15") == "15 окт 2026"
    with pytest.raises(ValueError):
        i18n.set_language("de")


def test_config_lang_and_the_timezone_default():
    """BOT_LANG=en moves the default TIMEZONE to UTC (BOT_PRINCIPLES §5); an
    explicit TIMEZONE wins; a wrong language falls back to Russian."""
    assert _config_with({})["lang"] == "ru" and _config_with({})["timezone"] == "Europe/Moscow"
    en = _config_with({"BOT_LANG": "EN"})
    assert en["lang"] == "en" and en["timezone"] == "UTC"
    assert _config_with({"BOT_LANG": "en", "TIMEZONE": "Europe/Berlin"})["timezone"] == "Europe/Berlin"
    assert _config_with({"BOT_LANG": "fr"})["lang"] == "ru"


def test_common_texts():
    assert (t(common.HOME), t(common.HOW)) == ("🏠 Home", "📖 How I work")          # the two doors of the ☰ menu
    for text in (common.DENIED, common.HELPER_NOTE, common.ELSEWHERE, common.NO_OWNER, common.HEARTBEAT_SECRET_NOTE,
                 common.NOT_DELETED, common.STALE_BUTTON, common.NOT_UNDERSTOOD, common.STALE_TAP,
                 start.PRIVATE_ONLY, start.TRY_AGAIN, commands.GONE, *start._HELPER_ANSWERS.values()):
        english_only(t(text))
    assert buttons(common.back_button()) == ["🏠 Home"]
    assert buttons(common.back_button("← Как я работаю", "about:main")) == ["← How I work"]
    assert buttons(common.cancel_kb()) == ["✖️ Cancel"]
    assert buttons(start.tz_button()) == ["🕐 Change the time zone"]


async def test_start_and_help(bot, db, cfg):
    msg = FakeMessage("/start")
    msg.from_user, msg.chat = SimpleNamespace(id=777, is_bot=False), SimpleNamespace(id=777, type="private")
    await start.cmd_start(msg, FakeState())
    for text, kb in zip(msg.texts, msg.markups, strict=True):
        screen_english(text, kb if kb is not None and hasattr(kb, "inline_keyboard") else None)
    english_only(start.rules_of_the_game())
    cfg(escalation_repeat_min=0)
    english_only(start._down_line())
    help_msg = FakeMessage("/help")
    help_msg.from_user, help_msg.chat = msg.from_user, msg.chat
    await start.cmd_help(help_msg)
    screen_english(help_msg.texts[-1], help_msg.markups[-1])
    stop_msg = FakeMessage("/stop")
    stop_msg.from_user, stop_msg.chat = msg.from_user, msg.chat
    await start.cmd_stop(stop_msg)
    english_only(stop_msg.texts[-1])


async def test_main_screen(bot, db):
    screen_english(*await menu.build_main_menu())                       # nothing watched yet
    sid = await db.activate_or_create_site("https://ex.test")
    screen_english(*await menu.build_main_menu())                       # before the first check
    await sitestatus.update(sid, "avail", status="ok", ms=90, error=None)
    text, kb = await menu.build_main_menu()
    assert text.startswith("✅ All is well · checked at ") and "✅ Sites · 1 opens\n" in text
    screen_english(text, kb)
    await maintenance.pause_site(sid, 30)
    await notifier.set_mute(timedelta(hours=1))
    text, kb = await menu.build_main_menu()
    assert "🔕 Quiet until " in text
    screen_english(text, kb)
    english_only(overview.headline(["🟠", "🔴"], overview.checked_at(None)))
    english_only(overview._due("сертификат", 5))
    english_only(overview._due("домен", -1))
    for part in await overview.backup_state():
        english_only(part)


async def test_sections_and_cards(bot, db, monkeypatch):
    """The five sections, the card of a machine, of a bot and of a backup job, and «📋 Дела» in every state."""
    for page in (blocks.bots_page, blocks.machines_page, blocks.copies_page, blocks.ends_page, todo.page, todo.aside_page):
        screen_english(*await page())                                   # nothing in them yet
    await db.activate_or_create_site("tcp://203.0.113.5:443")
    for job in ("nas", "copybot"):
        await settings_service.add_heartbeat_job(job, 1440)
    report = {"title": "NAS", "kind": "server", "level": "warning", "items": [
        {"name": "Backup B2", "text": "3 days old", "level": "warning", "todo": "look at the log"},
        {"name": "Disk", "text": "88 %", "level": "warning"},
        {"name": "Key", "text": "signed in", "level": "ok", "until": str(billing.today() + timedelta(days=90))}]}
    for job in ("nas", "copybot"):
        await heartbeat_ping(job)
    await heartbeats.save_status("nas", heartbeats.parse_status(report))
    await overview.set_section("copybot", "copies")
    for i in range(menu.HOME_THINGS + 1):
        await billing.add(f"Bill {i}", "$5", billing.today() + timedelta(days=1 + i % 3), 1, 1, None)
    monkeypatch.setattr(railway, "on_railway", lambda: True, raising=False)
    text, kb = await menu.build_main_menu()
    assert "🟠 Needs you: 8" in text and "… and 3 more" in text
    screen_english(text, kb)
    for page in (blocks.bots_page, blocks.machines_page, blocks.copies_page, blocks.ends_page, todo.page):
        screen_english(*await page())
    screen_english(*await todo.page(1))
    v = await overview.gather()
    for server in v.servers:
        screen_english(*blocks.machine_card(v, server))
    for job in v.jobs:
        screen_english(*blocks.job_card(v, job))
    for thing in await todo.collect(v):
        screen_english(*todo.card(thing))
        screen_english("", todo._later_kb(thing))
        for what in ("later", "d7", "done", "never"):
            call = FakeCall(f"todo:{what}:{thing.tag}")
            await todo.cb_answer(call)
            screen_english(call.message.texts[-1], call.message.markups[-1])
    screen_english(*await todo.aside_page())
    monkeypatch.setattr(todo.github, "available", lambda: True)
    gh = {"owner": "me", "gone": ["me/a"], "vulns": {}, "unpatched": {"me/bot": ["pillow"]}}
    await set_state("gh:last_report", json.dumps(gh))
    [gone] = [x for x in await todo.collect(await overview.gather()) if x.key.startswith(todo.GONE)]
    screen_english(*todo.card(gone))
    screen_english(*await todo.aside_page())
    screen_english("\n".join(todo.github.summary_lines(gh)))
    call = FakeCall(f"todo:gone:{gone.tag}")
    await todo.cb_deleted(call)
    screen_english(call.message.texts[-1], call.message.markups[-1])
    joined = todo.todo.fold([todo.Thing(f"report:x:{i}", "🟠", "bots", f"X: L{i}", "late", None, report=("x", "X", f"L{i}")) for i in range(6)])
    screen_english(todo.todo.line(joined[0]), todo.card(joined[0])[1])
    screen_english("\n".join(services.deadlines._todo(services.deadlines.Deadline(key="k", name="T", until=billing.today(), todo="renew", found="late"))))
    screen_english(*await menu.build_main_menu())
    screen_english(*await bill_screens.bells_screen())


def test_machines_from_outside():
    now = {"at": utcnow().isoformat()}
    rows = [{**now, "why": why} for why in outside.WHY] + [
        {}, {**now, "open": [22, 443]}, {**now, "open": [22], "allowed": [22]}, {**now, "open": []}, {**now, "open": [], "private": True}]
    for row in rows:
        english_only(outside._verdict(row).words)
    screen_english(outside.alert_text("NAS", [22, 8080]), outside.allow_kb("job:nas", [22]))


async def test_about(db):
    screen_english(about.how_text(), about.how_keyboard())
    await settings_service.set_digest_full(True)
    english_only(about.how_text())
    screen_english(*await about.modules_page())


def test_alert_words():
    """services/humanize: the words every alert, card and report is built from."""
    cases = ["HTTP 502", "Site down: HTTP 404", "Site down: HTTP 403", "HTTP 429", "HTTP 418", "Timeout (15s)",
             "Site down", "SSL expires in 5 days!", "SSL expires in 0 days", "SSL expired 3 days ago",
             "SSL certificate has expired", "SSL certificate invalid: hostname mismatch", "SSL check failed: x",
             "Domain expires in 12 days", "Domain expired 1 days ago", "Lookup failed: rdap", "Slow responses: ~5000ms",
             "3 broken link(s) found on https://x", "1 broken link(s)", "5xx на 3 из 10 проверенных страниц",
             "5xx или нет ответа на 1 из 2 проверенных страниц", "Could not fetch page",
             "Cannot connect to host x:443 ssl:default [Name or service not known]",
             "Cannot connect to host x:443 ssl:default [certificate has expired]", "certificate verify failed",
             "Connect call failed ('1.2.3.4', 443) Connection refused", "No route to host", "Cannot connect to host x",
             "Server disconnected", "Response payload is not completed", "Too many redirects", "0, message='', url='x'",
             "хост не отвечает на ping", "Bad content: на странице стоп-фраза «Connection refused»",
             "в ответе нет фразы «ok»", "TimeoutError", None]
    for case in cases:
        english_only(humanize.describe_error(case))
    # A search finding's own title is a monitor's text: it gets its entry together with monitors/.
    assert humanize.describe_error("2 помехи в поиске, напр.: Нет карты сайта") == "2 search obstacles, e.g.: Нет карты сайта"
    assert humanize.describe_error("закрыт от поиска — Сайт закрыт от поисковиков в robots.txt") == \
        "closed to search — The site is closed to search engines in robots.txt"
    assert humanize.describe_error("HTTP 502") == "the hosting answers with error 502"
    assert humanize.describe_error("SSL expires in 5 days!") == "certificate expires in 5 d"
    assert humanize.describe_error("3 broken link(s)") == "3 links do not open"
    for check, message in (("availability", "Site down: HTTP 502"), ("availability", "Bad content: в ответе нет фразы «ok»"),
                           ("availability", "Cannot connect to host x [certificate has expired]"), ("performance", "Slow responses: ~3000ms"),
                           ("performance", "x"), ("ssl", "SSL expires in 3 days!"), ("domain", "Domain expired 2 days ago"),
                           ("links", "2 broken link(s)"), ("deep", "5xx на 3 из 10 проверенных страниц"),
                           ("mail", "x")):
        english_only(humanize.incident_headline(check, message, "ex.test"))
        english_only(humanize.incident_headline(check, message, "ex.test", page=False))
        expl = humanize.explain(check, message)
        english_only(expl.meaning + expl.cause + humanize.steps_block(expl))
    assert humanize.incident_headline("availability", "Site down: HTTP 502", "ex.test") == \
        "ex.test does not open: the hosting answers with error 502"
    assert humanize.incident_headline("seo", "3 помехи в поиске, напр.: Нет карты сайта", "ex.test") == \
        "ex.test: нет карты сайта and 2 more obstacles"     # the finding's own title gets its entry with monitors/
    assert humanize.incident_headline("seo", "закрыт от поиска — Сайт закрыт от поисковиков в robots.txt", "ex.test") == \
        "ex.test: closed to search — The site is closed to search engines in robots.txt"
    for check in ("seo", "mail", "mail_auth", "exposed", "security", "visitors"):
        expl = humanize.explain(check, "закрыт от поиска — x" if check == "seo" else "x")
        english_only(expl.meaning + expl.cause + humanize.steps_block(expl))
    english_only(t("✅ «{job}» снова на связи — без связи было {away}.") + t("В отчёте всё в порядке."))
    for key in humanize.EXPLANATIONS:
        expl = humanize.explanation(key)
        english_only(expl.meaning + expl.cause + humanize.steps_block(expl))
    for words in (humanize.downtime({}), humanize.downtime({"total_checks": 5}), humanize.downtime({"total_checks": 5, "down_min": 90}),
                  humanize.every_minutes(1), humanize.every_minutes(5), humanize.every_minutes(60),
                  humanize.times_in_a_row(1), humanize.times_in_a_row(2), humanize.times_in_a_row(3),
                  humanize.link_reason(404, None, "https://github.com/a/b"), humanize.link_reason(500, None),
                  humanize.link_reason(None, "timeout"), humanize.speed(None), humanize.speed(120, "from the US"),
                  humanize.due_words(0), humanize.due_words(1), humanize.due_words(5),
                  humanize.expires_words("сертификат", 5), humanize.expires_words("домен", 0), humanize.fmt_seconds(12000)):
        english_only(words)


async def test_notifier_texts(bot, db):
    english_only(notifier.what_rings_through_mute())
    await settings_service.set_ring_only_down(True)
    english_only(notifier.what_rings_through_mute())
    await queue_notification("alert one")
    await queue_notification("alert two")
    await db.set_state(delivery.QUIET_DROPPED, "3")
    await notifier.flush_queue()
    english_only(bot.sent[-1]["text"])
    assert bot.sent[-1]["text"].startswith("🌙 Piled up while it was quiet:")
    english_only(await notifier.send_document_to_owner(b"x", "copy") or "")
    english_only(t(notifier.HELPER_FOOTER))


async def test_alert_keyboards_and_actions(db, monkeypatch):
    monkeypatch.setattr(actions.integrations, "deploy_hooks", lambda: {"ex.test": "https://hook.test/x"})
    monkeypatch.setattr(actions.integrations, "cf_purge_configured", lambda: True)
    monkeypatch.setattr(actions.integrations, "cf_zone_name", lambda: "ex.test")
    monkeypatch.setattr(actions.integrations, "auto_enabled", lambda kind: True)
    screen_english("", actions.alert_actions_keyboard("https://ex.test", 1, 5, "cloudflare"))
    screen_english("", actions.alert_actions_keyboard("tcp://ex.test:25", 1, None, None, api=True))
    screen_english("", actions.group_keyboard(7))
    screen_english("", actions.deep_alert_keyboard("https://ex.test", 1, 5))
    screen_english("", actions.heartbeat_keyboard(["backup", "sync"], {"backup"}))
    screen_english("", actions.domain_keyboard("Cloudflare", 5))
    monkeypatch.setattr(actions.integrations, "deploy_hooks", lambda: {})
    english_only((await actions.trigger_redeploy("https://ex.test")).text)
    monkeypatch.setattr(actions.integrations, "cf_purge_configured", lambda: False)
    english_only(await actions.purge_cf_cache("https://ex.test"))


async def test_jobs_watchdog_and_small_services(db, monkeypatch):
    await settings_service.add_heartbeat_job("backup", 1440)
    await settings_service.add_heartbeat_job("sync", 90)
    await settings_service.add_heartbeat_job("silent", 60)
    await heartbeat_ping("backup")
    await db.set_state("hb_alerted:silent", "1")
    for job in await heartbeats.job_states():
        english_only(job.state)
        english_only(heartbeats.digest_line(job)[0])
        english_only(heartbeats.status_title(job, {}))
        for *_, text in heartbeats.status_items(job, {"at": "2000-01-01T00:00:00+00:00", "items": []}):
            english_only(text)
    late = heartbeats.Job("backup", "🟠", "x", 60, 500.0)
    english_only(heartbeats.digest_line(late)[0])
    english_only(heartbeats.digest_line(late._replace(machine=True))[0])
    # The power where a machine stands: every step, the story after it, the silence it explains.
    now = int(datetime.now(UTC).timestamp())


    async def tell(text, **_):
        english_only(text)
        return True

    for n, kinds in enumerate((["lost", "back"] * 25, ["lost", "back", "lost"], ["back"], ["lost"], ["off"], ["on"], ["lost"], ["back"], ["lost", "back", "offline"],
                               ["ups-lost"], ["ups-back"])):
        events = [{"id": now + 100 * n + i, "event": k, "at": now - 900 + i, "until": now, "charge": 58} for i, k in enumerate(kinds)]
        await power.note("silent", events, tell)
    english_only(power.dark_words(power.Power(1, ({"event": "lost", "at": now},))))
    english_only(power.dark_words(power.Power(1, ({"event": "lost", "at": now}, {"event": "off", "at": now}))))
    english_only(power.dark_words(power.Power(1, ({"event": "lost", "at": now}, {"event": "off", "at": now})), True))
    english_only(power.dark_advice())
    english_only(power.dark_advice(True))
    for i, usb in enumerate((True, False)):
        await power.note("silent", [{"id": now + 5000 + 2 * i, "event": "ups-lost", "at": now, "usb": usb}], tell)
        await power.note("silent", [{"id": now + 5001 + 2 * i, "event": "ups-back", "at": now}], tell)
    monkeypatch.setitem(settings_service._o.hb_jobs, "new", 60)
    await power.note("new", [{"id": 1, "event": "lost", "at": now}], tell)
    english_only(heartbeats.digest_line(await heartbeats.job_state("new", 60, None))[0])
    english_only(power.offline_words(power.Power(1, ({"event": "offline", "at": now - 900, "until": now},)),
                                     datetime.now(UTC) - timedelta(hours=1)))
    english_only(heartbeats.digest_line(late._replace(machine=True, dark="x"))[0])
    for interval in (60, 360, 1440, 10080, 45):
        english_only(heartbeats.every(interval))
    english_only(heartbeats.watchdog_digest_line(None)[0])
    for w in (heartbeats.Watchdog("✅", "hc", "x"), heartbeats.Watchdog("🟠", "hc", "x"), heartbeats.Watchdog("⏳", "hc", "x")):
        english_only(heartbeats.watchdog_digest_line(w)[0])
    english_only(maintenance.fix_length())
    for window in ({"days": [], "start_min": 120, "end_min": 240}, {"days": [0, 1, 2, 3, 4], "start_min": 0, "end_min": 60},
                   {"days": [5, 6], "start_min": 0, "end_min": 60}, {"days": [1, 3], "start_min": 0, "end_min": 60}):
        english_only(maintenance.fmt_window(window))
    english_only(index_status.yandex_problems_words({"FATAL": 1, "CRITICAL": 2}))
    rich = [{"type": "Profile page", "message": "Invalid datetime value", "severity": "error"}] + [
        {"type": "FAQ", "message": f"m{i}", "severity": "warning"} for i in range(6)]
    english_only(index_status.rich_count_words(rich))
    for issues in (rich, rich[1:]):
        english_only(scheduler.format_rich_alert("ex.test", issues))
    english_only(t("🟠 Google, замечания к разметке страниц:"))
    english_only("\n".join(seo_screen.index_lines({"google": {"verdict": "PASS", "rich_issues": rich,
                                                       "at": sitestatus.now_iso()}}, True, False)[0]))
    for reason in (screenshots.QUOTA_REASON, screenshots.OFF_REASON, screenshots.PRIVATE_REASON):
        english_only(t(reason))
    english_only(t(main.runtime.NO_VOLUME))


async def test_a_job_in_touch_by_its_report(bot, db):
    """A report without the mark: its 🔴 line named (zima-server keeps back
    the mark while it has one), or the work that stopped finishing — on the
    card, the digest, the main screen, the alerts and their ends."""
    for job in ("zima", "social"):
        await settings_service.add_heartbeat_job(job, 60)
        await db.set_state(f"hb_added:{job}", "2000-01-01T00:00:00+00:00")
    conn = await db.get_db()
    await conn.execute("INSERT INTO heartbeats (job, last_ping) VALUES "
                       "('zima', datetime('now', '-5 hours')), ('social', datetime('now', '-5 hours'))")
    await conn.commit()
    await heartbeats.save_status("zima", heartbeats.parse_status({"title": "Zima", "kind": "server", "items": [
        {"name": "Time Machine", "level": "critical", "text": "no copy for 49 days"},
        {"name": "Disk", "level": "warning", "text": "88 %"}]}))
    await heartbeats.save_status("social", heartbeats.parse_status({"items": [{"name": "Channel", "level": "ok", "text": "12 340"}]}))
    for job in await heartbeats.job_states():
        assert job.reporting
        english_only(job.state)
        english_only(heartbeats.digest_line(job)[0])
        screen_english(*await hb_screens.job_screen(job.name))
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 2
    for m in bot.sent:
        screen_english(m["text"], m["reply_markup"])
    english_only("\n".join(line for line, _ in await scheduler._watch_lines(morning=True)))
    screen_english(*await menu.build_main_menu())
    for job in ("zima", "social"):     # both mark again
        await heartbeat_ping(job)
    await heartbeats.save_status("zima", heartbeats.parse_status({"title": "Zima", "kind": "server", "items": [
        {"name": "Time Machine", "level": "ok", "text": "copy today"}]}))
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 3 and len(bot.over) == 1      # the end of the 🔴; the 🟠 ends in its own message
    english_only(bot.sent[2]["text"])
    english_only(bot.edited[-1]["text"])


async def _no_phrase(url):
    return None


# Monitors' own texts (a finding's title, a search problem's message) get
# their entries together with monitors/; here they are English stand-ins.
_FINDING = {"code": "spf", "title": "Two SPF records", "why": "mail may land in spam", "fix": "Keep one record",
            "record": "v=spf1 include:_spf.google.com ~all", "note": "Wait for DNS"}


def _avail(**kw) -> AvailabilityResult:
    return AvailabilityResult(url="https://ex.test", site_id=1, **kw)


def test_alert_texts():
    """reports/formatter: every alert, recovery and digest line in English."""
    incident = {"started_at": "2026-11-20 10:00:00", "created_at": "2026-11-20 10:05:00",
                "resolved_at": "2026-11-20 10:17:00", "message": "Site down: HTTP 502"}
    down = [
        _avail(status="error", error="HTTP 502", failed_of=(3, 5)),
        _avail(status="error", error="Timeout (15s)", external_ok=False),
        _avail(status="error", error="HTTP 503", external_region="us", external_ups=2, external_total=3),
        _avail(status="error", error="HTTP 503", external_region="de"),
        _avail(status="error", error="HTTP 503", external_ups=1, external_total=3),
        _avail(status="error", error="Cannot connect to host x [certificate has expired]", cert_failed=True),
        _avail(status="error", error="Bad content: на странице нет фразы «Cart»", keyword_failed=True),
        AvailabilityResult(url="tcp://ex.test:25", site_id=2, status="error", error="Connection refused", api=True),
    ]
    for r in down:
        english_only(formatter.format_availability_alert(r, since=scheduler.datetime.now(scheduler.UTC)))
        english_only(formatter.format_availability_alert(r, second_opinion=False))
    up = _avail(status_code=200, response_time_ms=90, resolved_incident=incident)
    english_only(formatter.format_recovery_alert(up))
    english_only(formatter.format_recovery_alert(_avail(resolved_incident={**incident, "message": "Bad content: x",
                                                                            "unseen_until": "2026-11-20 10:20:00"})))
    english_only(formatter.format_recovery_alert(AvailabilityResult(url="tcp://ex.test:25", site_id=2, api=True)))
    assert formatter.incident_duration_line(incident).startswith("17 min (")

    info = SslInfo("ex.test", "Let's Encrypt", "", "", 5, "1")
    english_only(formatter.format_ssl_alert(SslResult(url="https://ex.test", site_id=1, status="warning",
                                                      error="SSL expires in 5 days!", ssl_info=info, renewal_note="x")))
    dom = DomainInfo("ex.test", "Cloudflare", None, None, 12, [])
    english_only(formatter.format_domain_alert(DomainResult(url="https://ex.test", site_id=1, status="warning",
                                                            error="Domain expires in 12 days", domain="ex.test", domain_info=dom)))
    broken = [LinkCheck("https://ex.test/a", 404, False), LinkCheck("https://github.com/a/b", 404, False),
              LinkCheck("https://ex.test/c", None, False, "timeout")]
    english_only(formatter.format_links_report(LinksResult(url="https://ex.test", site_id=1, broken=broken * 4)))
    english_only(formatter.pending_note(broken))
    english_only(formatter.pending_note(broken[:1]))
    deep = SimpleNamespace(url="https://ex.test", error="5xx на 3 из 10 проверенных страниц",
                           errors=[("https://ex.test/p", 502), ("https://ex.test/q", 0)])
    english_only(formatter.format_deep_alert(deep))
    seo = SeoResult(url="https://ex.test", site_id=1, status="critical",
                    problems=[SeoProblem("noindex", "critical", "the homepage carries noindex")])
    english_only(formatter.format_seo_alert(seo).replace(seo.problems[0].message, "")
                 .replace(formatter.seo_fixes.fix("noindex").title, ""))   # the fix title: services/seo_fixes, next PR
    for rtype, old, new in (("A", "1.1.1.1", "2.2.2.2"), ("A", "1.1.1.1", "—"), ("NS", "a", "b"), ("MX", "a", "—"),
                            ("CNAME", "a", "b"), ("TXT", "a", "b")):
        english_only(formatter.format_dns_change(DnsChange(host="ex.test", rtype=rtype, old=old, new=new, critical=False)))
    for rtype in ("A", "NS"):
        english_only(formatter.format_dns_failing(DnsChange(host="ex.test", rtype=rtype, old="1.1.1.1", new="—",
                                                            critical=True, failing=True)))
    for mail in (MailResult(url="https://ex.test", site_id=1, domain="ex.test", delivery=Delivery(ok=False, reason="nowhere")),
                 MailResult(url="https://ex.test", site_id=1, domain="ex.test", provider="Google Workspace",
                            status_page="https://status.example", delivery=Delivery(ok=False, reason="silent")),
                 MailResult(url="https://ex.test", site_id=1, domain="ex.test", kind="mail_auth", findings=[_FINDING]),
                 MailResult(url="https://ex.test", site_id=1, domain="ex.test", kind="mail_auth", findings=[_FINDING, _FINDING])):
        english_only(formatter.format_mail_alert(mail))
        english_only(formatter.format_mail_recovery(MailResult(url="https://ex.test", site_id=1, domain="ex.test",
                                                               kind=mail.kind, resolved_incident=incident)))
    for kind, n in (("exposed", 1), ("security", 2)):
        sec = SecurityResult(url="https://ex.test", site_id=1, kind=kind, findings=[_FINDING] * n)
        english_only(formatter.format_security_alert(sec))
        english_only(formatter.format_security_recovery(sec))
    vis = VisitorsResult(url="https://ex.test", site_id=1, values={"lcp": 5200, "inp": 650, "cls": 0.3})
    english_only(formatter.format_visitors_alert(vis))
    english_only(formatter.format_visitors_recovery(VisitorsResult(url="https://ex.test", site_id=1,
                                                                   values={"lcp": 1800, "inp": 120, "cls": 0.02})))

    avail = [_avail(response_time_ms=95, status_code=200), AvailabilityResult(url="tcp://ex.test:25", site_id=2, api=True,
                                                                                response_time_ms=12),
             AvailabilityResult(url="https://down.test", site_id=3, status="error", error="HTTP 502"),
             AvailabilityResult(url="https://odd.test", site_id=4, status="unknown", error="no socket")]
    ssl = [SslResult(url="https://ex.test", site_id=1, ssl_info=SslInfo("ex.test", "LE", "", "", 3, "1")),
           SslResult(url="https://down.test", site_id=3)]
    doms = [DomainResult(url="https://ex.test", site_id=1, domain="ex.test", domain_info=DomainInfo("ex.test", "R", None, None, -2, []))]
    incidents = [{"id": 1, "url": "https://down.test", "check_type": "availability", "message": "Site down: HTTP 502", "severity": "critical"},
                 {"id": 2, "url": "https://ex.test", "check_type": "links", "message": "2 broken link(s)", "severity": "warning"}]
    for report_type in ("morning", "morning_late", "evening", "status"):
        for short in (False, True):
            english_only(formatter.format_compact_status_report(avail, incidents, ssl, doms, report_type=report_type,
                                                                extras=["x"], watch=[("✅ job", True)], short=short))
    english_only(formatter.format_compact_status_report(avail[:1], [], None, None, watch=[("✅ job", True)]))
    english_only(formatter.format_compact_status_report(avail[:1], incidents[1:], None, None))


async def test_digests_and_the_weekly_report(bot, db, monkeypatch):
    sid = await db.activate_or_create_site("https://ex.test")
    await db.save_check(sid, "availability", "ok", response_time_ms=100)
    await sitestatus.update(sid, "avail", status="ok", ms=100, error=None)
    await save_incident(sid, "links", "2 broken link(s)", "warning")
    old_id, _ = await save_incident(sid, "availability", "Site down: HTTP 502", "critical")
    await db.resolve_incident_by_id(old_id)
    await sitestatus.update(sid, "ssl", days_left=80, issuer="LE", not_after=None, error=None,
                            renewed_at=scheduler.datetime.now(scheduler.UTC).isoformat(timespec="seconds"))

    async def _const(value):
        return value

    monkeypatch.setattr(scheduler, "check_all", lambda urls, manage=True: _const(
        [AvailabilityResult(url=u, site_id=sid, response_time_ms=100, status_code=200) for u in urls]))
    monkeypatch.setattr(scheduler, "check_all_ssl", lambda urls, manage=True: _const([]))
    monkeypatch.setattr(scheduler, "check_all_domains", lambda urls, manage=True: _const([]))
    monkeypatch.setattr(scheduler, "check_disk", lambda auto_cleanup=True: _const({"over_threshold": False, "pct": 41}))
    for report_type in ("morning", "evening"):
        english_only(await scheduler._status_snapshot(report_type, extras=True))
    await settings_service.set_digest_full(True)
    english_only(await scheduler._status_snapshot("morning", extras=True))
    text, speed = await weekly.build_weekly_report()
    english_only(text)
    for line in speed:
        english_only(line)
    english_only("\n".join(weekly.speed_lines({"a": [{"avg_ms": 100}] * 3, "b": [{"avg_ms": 100}, {"avg_ms": 900}, {"avg_ms": 100}]},
                                               {"a": 3000, "b": 3000})))


async def test_scheduler_messages(bot, db):
    now = scheduler.datetime.now(scheduler.UTC)
    inc = {"id": 1, "site_id": 1, "url": "https://ex.test", "check_type": "availability", "message": "Site down: HTTP 502",
           "severity": "critical", "created_at": "2026-11-20 10:05:00", "started_at": "2026-11-20 10:00:00"}
    content = {**inc, "message": "Bad content: на странице нет фразы «x»"}
    api = {**inc, "url": "https://api.ex.test/api/v1", "http_method": "POST"}
    english_only(scheduler._missed_alert_text(inc))
    english_only(scheduler._missed_alert_text(inc, scheduler.helper_label("https://ex.test/secret?token=1")))
    english_only(scheduler.helper_label("tcp://10.0.0.1:25"))
    text, helper = scheduler._group_down_texts([inc, content], ["🤖 redeploy"])
    english_only(text)
    english_only(helper)
    english_only(scheduler._up_text([scheduler._up_line(_avail(resolved_incident={**inc, "resolved_at": "2026-11-20 10:17:00"})),
                                     scheduler._up_line(_avail(resolved_incident=content))]))
    for incident in (inc, content, api):
        english_only(scheduler._escalation_head(incident, 95.0, "every 5 min"))
        english_only(scheduler._still_down(incident, now))
    for error in ("database or disk is full", "database is locked", "disk I/O error"):
        english_only(scheduler._db_failure_text(error))
    english_only(scheduler._down_cause(content))
    await scheduler._report_downtime(now - scheduler.timedelta(hours=3), now)
    english_only(bot.sent[-1]["text"])
    sid = await db.activate_or_create_site("https://ex.test")
    await save_incident(sid, "availability", "Site down: HTTP 502", "critical")
    await scheduler._report_downtime(now - scheduler.timedelta(hours=3), now)
    english_only(bot.sent[-1]["text"])
    await scheduler._tell_job_broken(t(scheduler._JOB_TITLES["morning_report"]), t("прошлый запуск ещё не закончился"))
    english_only(bot.sent[-1]["text"])
    for title in scheduler._JOB_TITLES.values():         # every job, not only the six that had a title before 3.24.3
        english_only(t(title))
    scheduler._failed_jobs[:] = ["visitor_checks", "claude_fix_watch"]
    await scheduler.catch_up_after_restart()
    assert any("Could not schedule: the visitors' speed, the watch over Claude's fixes." in m["text"] for m in bot.sent)
    for msg in bot.sent:
        english_only(msg["text"])
    english_only(scheduler._links_recovered(SimpleNamespace(url="https://ex.test", pending=[])))
    english_only(scheduler._links_recovered(SimpleNamespace(url="https://ex.test", pending=[1])))
    english_only(scheduler._links_recovered(SimpleNamespace(url="https://ex.test", pending=[1, 2])))
    english_only(scheduler._container_steps("web"))
    screen_english("", scheduler._mail_keyboard(SimpleNamespace(kind="mail", status_page="https://s.test", provider="Google",
                                                                site_id=1, incident_id=1)))
    screen_english("", scheduler._security_keyboard(SimpleNamespace(site_id=1, incident_id=1)))
    screen_english("", scheduler._visitors_keyboard(SimpleNamespace(site_id=1, incident_id=1, url="https://ex.test")))
    screen_english("", scheduler._watchdog_kb())
    screen_english("", scheduler._index_keyboard(1, "↗️ Search Console", "https://x.test"))


def _calls_english(call) -> None:
    for text, kb in zip(call.message.texts, call.message.markups, strict=True):
        screen_english(text, kb if kb is not None and hasattr(kb, "inline_keyboard") else None)
    for answer in call.answers:
        english_only(answer or "")


async def test_site_card_settings_and_list(bot, db):
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "avail", status="ok", ms=90, error=None)
    for _ in range(3):
        await db.save_check(sid, "availability", "ok", response_time_ms=120)
    await sitestatus.update(sid, "ssl", days_left=5, issuer="LE", not_after="2026-12-01T00:00:00+00:00", error=None)
    await sitestatus.update(sid, "domain", days_left=12, expiration="2026-12-10", registrar="Cloudflare", error=None)
    await sitestatus.update(sid, "links", status="warning", broken=1, pending=0, total=24,
                            items=[{"url": "https://github.com/x/gone", "code": 404, "error": None}],
                            waiting=[{"url": "https://ex.test/slow", "code": 503, "error": None}])
    await sitestatus.update(sid, "deep", status="warning", total=10, bad=2, silent=True,
                            broken=[("/a", 502), ("/b", 0)])
    await sitestatus.update(sid, "seo", status="ok", critical=0, improve=0, pages=3, no_js_chars=500, problems=[])
    await sitestatus.update(sid, "security", plain_http=False, redirects=True, missing=["X-Frame-Options"],
                            headers_ok=False, exposed=[], findings=[_FINDING], csp=False)
    await save_incident(sid, "performance", "Slow responses: ~3000ms", "warning")
    await maintenance.pause_site(sid, 30)
    call = FakeCall(f"check_site:{sid}")
    await sites.cb_check_single_site(call)
    _calls_english(call)
    await maintenance.pause_site(sid, None)
    await sitestatus.update(sid, "avail", status="error", ms=None, error="HTTP 502")
    call = FakeCall(f"check_site:{sid}")
    await sites.cb_check_single_site(call)
    _calls_english(call)
    api = await db.activate_or_create_site("https://api.ex.test/api/v1/health")
    await sitestatus.update(api, "avail", status="unknown", ms=None, error="no socket")
    call = FakeCall(f"check_site:{api}")
    await sites.cb_check_single_site(call)
    _calls_english(call)
    call = FakeCall("blk:sites")
    await sites.cb_sites_block(call)
    _calls_english(call)
    call = FakeCall(f"delsite:{sid}")
    await sites.cb_site_del_confirm(call)
    _calls_english(call)
    call = FakeCall("site_add")
    await sites.cb_site_add(call, FakeState())
    _calls_english(call)
    call = FakeCall("site_add_adv")
    await sites.cb_site_add_advanced(call, FakeState())
    _calls_english(call)
    for raw in ("not a host!", "tcp://x", "tcp://mail.ex.test", "ping://1.2.3", "https://ex.test/" + "a" * 300):
        _, problem = sites.parse_site_input(raw)
        english_only(problem or "")
    english_only(sites.api_line({"url": "https://api.ex.test/api/v1", "http_method": "POST", "keyword": "ok", "keyword_mode": "present"}))
    english_only(sites._limit_screen()[0])
    english_only(await sites._restore_bytes(b"not json"))
    english_only(sites._short_downtime({"total_checks": 5, "down_min": 12}))
    english_only(sites._short_downtime({}))
    call = FakeCall(f"pause:{sid}:120")
    await sites.cb_pause(call)
    _calls_english(call)

    site = await db.get_site(sid)
    screen_english(*await site_settings.sset_screen(site))
    screen_english(*await site_settings.advanced_screen(site))
    await db.update_site_settings(sid, http_method="HEAD", keyword="shop", keyword_mode="present")
    site = await db.get_site(sid)
    screen_english(*await site_settings.sset_screen(site))
    screen_english(*await site_settings.advanced_screen(site))
    screen_english(*await site_settings.advanced_screen(await db.get_site(api)))
    for kind in ("i", "f", "s", "c", "k", "m", "h", "b"):
        call = FakeCall(f"ssp:{kind}:{sid}:x")
        await site_settings.cb_site_setting_picker(call, FakeState())
        _calls_english(call)
    english_only(site_settings._mismatch_text(site, "shop", "present"))
    english_only(site_settings._mismatch_text(site, "shop", "absent"))
    screen_english("", site_settings._save_anyway_kb(sid))


async def test_problem_screens(bot, db, monkeypatch):
    sid = await db.activate_or_create_site("https://ex.test")
    inc_id, _ = await save_incident(sid, "availability", "Site down: HTTP 502", "critical")
    await save_incident(sid, "links", "2 broken link(s)", "warning")
    call = FakeCall("menu_incidents")
    await incidents.cb_incidents(call)
    _calls_english(call)
    call = FakeCall(f"inc_explain:{inc_id}")
    await incidents.cb_incident_explain(call)
    _calls_english(call)
    call = FakeCall("incidents_clear")
    await incidents.cb_incidents_clear(call)
    _calls_english(call)
    call = FakeCall(f"inc_quiet:{inc_id}")
    await incidents.cb_incident_quiet(call)
    _calls_english(call)
    for action in ("redeploy", "purge"):
        call = FakeCall(f"act:{action}:{sid}")
        await alerts._ask(call, action, await db.get_site(sid))
        _calls_english(call)

    await settings_service.add_heartbeat_job("backup", 1440)
    await settings_service.add_heartbeat_job("sync", 60)
    await heartbeat_ping("sync")
    for name in ("backup", "sync"):
        screen_english(*await hb_screens.job_screen(name))
    for data in ("hb_show:backup", "hb_ask:backup", "hb_bot:backup", "hb_cron:backup", "hb_del:backup", "hb_rm:backup"):
        call = FakeCall(data)
        await getattr(hb_screens, {"hb_show": "cb_hb_show", "hb_ask": "cb_hb_ask", "hb_bot": "cb_hb_bot", "hb_cron": "cb_hb_cron",
                                   "hb_del": "cb_hb_del", "hb_rm": "cb_hb_remove_ask"}[data.split(":")[0]])(call)
        _calls_english(call)
    call = FakeCall("hb_add")
    await hb_screens.cb_hb_add(call, FakeState())
    _calls_english(call)
    for raw in ("кириллица", "backup", "new-job"):
        msg = FakeMessage(raw)
        await hb_screens.msg_hb_name(msg, FakeState())
        for text in msg.texts:
            english_only(text)
    screen_english(*await blocks.bots_page())

    fine = {"mx": ["mx.proton.me"], "provider": "Proton", "accepts": True, "spf": 1, "dkim": True, "dmarc": "reject",
            "findings": [], "domain": "ex.test", "status_page": "https://status.proton.me"}
    for mail in (None, fine, {**fine, "accepts": False, "fails": 3, "reason": "nowhere"}, {**fine, "accepts": False, "fails": 1},
                 {**fine, "dmarc": "none", "dkim": None, "findings": [_FINDING]}, {"mx": [], "locked": True, "findings": []},
                 {"mx": [], "sends_only": True, "locked": False, "findings": [], "spf": 1}):
        for line in mail_screen.mail_lines(mail):
            english_only(line)
        english_only(mail_screen.mail_brief(mail)[1])
    await sitestatus.update(sid, "mail", **{**fine, "findings": [_FINDING]})
    call = FakeCall(f"mail:{sid}")
    await mail_screen.cb_mail(call)
    _calls_english(call)

    for sec in (None, {"plain_http": False, "redirects": True, "missing": [], "exposed": [], "findings": [], "csp": True},
                {"plain_http": True, "redirects": None, "missing": ["X-Frame-Options"], "exposed": [], "findings": [_FINDING],
                 "csp": False, "github_pages": True}):
        for line in security_screen.security_lines(sec):
            english_only(line)
    await sitestatus.update(sid, "security", plain_http=False, redirects=True, missing=["X-Frame-Options"],
                            exposed=[], findings=[_FINDING], csp=False)
    call = FakeCall(f"sec:{sid}")
    await security_screen.cb_security(call)
    _calls_english(call)

    for seo in ({"status": "ok", "problems": [], "pages": 3, "no_js_chars": 500}, {"status": "unknown", "problems": []},
                {"status": "critical", "problems": [], "partial": True}):
        english_only(seo_screen.headline(seo, [], [], ai_checked=True))
        english_only(seo_screen.headline(seo, [], ["Google", t("Яндекс")], ai_checked=False))
    english_only(seo_screen.seo_text("https://ex.test", {"seo": {"status": "ok", "problems": [], "pages": 3, "no_js_chars": 500}}))
    screen_english("", seo_screen.seo_keyboard(sid, {"status": "ok", "problems": []}))

    for values in (None, {"none": True}, {"lcp": 5200, "inp": 650, "cls": 0.3, "ttfb": 900}):
        await sitestatus.update(sid, "visitors", **(values or {}))
        screen_english(*await speed.speed_page(await db.get_site(sid)))
    monkeypatch.setattr(speed.crux, "available", lambda: True)
    screen_english(*await speed.speed_page(await db.get_site(sid)))

    monkeypatch.setattr(automation.integrations, "deploy_hooks", lambda: {"ex.test": "https://hook.test"})
    screen_english(*await automation.auto_screen())
    call = FakeCall("auto:pause:2")
    await automation.cb_auto_pause(call)
    _calls_english(call)
    screen_english(*await automation.auto_screen())

    await maintenance.add_window(None, [0, 1, 2, 3, 4], 120, 240)
    screen_english(*await maint_screen._screen())
    for data, handler in (("mw_add", "cb_mw_add"), ("mw_scope:0", "cb_mw_scope"), ("mw_days:0:w", "cb_mw_days")):
        call = FakeCall(data)
        await getattr(maint_screen, handler)(call)
        _calls_english(call)
    call = FakeCall("mw_custom:0:w")
    await maint_screen.cb_mw_custom(call, FakeState())
    _calls_english(call)
    msg = FakeMessage("garbage")
    await maint_screen.msg_mw_time(msg, FakeState(mw_scope="0", mw_days="w"))
    english_only(msg.texts[-1])

    english_only(await mute._mute("8h") or "")
    english_only(await mute._mute("30d") or "")
    english_only(t(mute._USAGE))
    call = FakeCall("menu_mute")
    await mute.cb_mute_menu(call)
    _calls_english(call)
    call = FakeCall("mute:off")
    await mute.cb_mute_pick(call)
    _calls_english(call)


async def test_settings_connections_and_wizards(bot, db, monkeypatch):
    sid = await db.activate_or_create_site("https://ex.test")
    for data, handler in (("menu_settings", "cb_settings"), ("menu_helpers", "cb_helpers"), ("helper_invite", "cb_helper_invite"),
                          ("menu_reports", "cb_reports"), ("menu_quiet", "cb_quiet"), ("menu_backup", "cb_backup"),
                          ("menu_tz", "cb_tz"), ("menu_visitors", "cb_visitors"),
                          ("menu_statuspage", "cb_status_page"), ("sp_pub:", "cb_status_page_publish")):
        call = FakeCall(data)
        await getattr(settings_screen, handler)(call)
        _calls_english(call)
    call = FakeCall("tz_custom")
    await settings_screen.cb_tz_custom(call, FakeState())
    _calls_english(call)
    for raw in ("Mars/Olympus", "Europe/Prague"):
        msg = FakeMessage(raw)
        await settings_screen.msg_tz(msg, FakeState())
        english_only(msg.texts[-1])
    for data in ("set_full", "set_ring", "set_backup", "set_tz:0"):
        call = FakeCall(data)
        await settings_screen.cb_settings_pick(call)
        _calls_english(call)
    call = FakeCall("menu_tune")                                   # «🛠 Тонкие настройки» and every dial
    await tune_screen.cb_tune(call)
    _calls_english(call)
    for row in tune_screen.ROWS:
        call = FakeCall(f"tune:{row.key}")
        await tune_screen.cb_dial(call)
        _calls_english(call)
    for data in ("tune:status_page", "tune:sp_env"):
        call = FakeCall(data)
        await tune_screen.cb_status_page(call)
        _calls_english(call)
    call = FakeCall("tune:sp_title")
    await tune_screen.cb_status_page_title(call, FakeState())
    _calls_english(call)
    msg = FakeMessage("x" * 80)
    await tune_screen.msg_status_page_title(msg, FakeState())
    english_only(msg.texts[-1])
    call = FakeCall("tune:lang")
    await tune_screen.cb_lang(call)
    _calls_english(call)
    await settings_service.set_timezone("Europe/Moscow")
    screen_english(*await setup_screen.render_checklist())
    call = FakeCall("setup:check")
    await setup_screen.cb_checklist(call, FakeState())
    _calls_english(call)
    call = FakeCall("about:modules:setup")
    await about.cb_modules(call)
    _calls_english(call)
    steps = await setup_screen.last_steps()
    if steps:
        screen_english(*steps)
    english_only(t(setup_screen.RING_TEST))
    english_only(t(setup_screen.NO_RING_HELP))
    for data, handler in (("setup:so", "cb_second_opinion_screen"), ("setup:hb_regen", "cb_regen_heartbeat_ask"),
                          ("setup:url", "cb_guide_url"), ("setup:docker", "cb_guide_docker"), ("setup:railway", "cb_guide_railway"),
                          ("setup:watchdog", "cb_guide_watchdog"), ("setup:yx", "cb_guide_yandex"), ("setup:crux", "cb_guide_crux"),
                          ("setup:gsc", "cb_guide_gsc"), ("setup:cf", "cb_guide_cf"), ("setup:gh", "cb_guide_github"),
                          ("setup:watchdog_off", "cb_off_ask"), ("setup:yx_off", "cb_off_ask"), ("setup:cf_off", "cb_off_ask")):
        call = FakeCall(data)
        await getattr(setup_screen, handler)(call)
        _calls_english(call)
    for data, handler in (("setup:watchdog_url", "cb_watchdog_url"), ("setup:yx_token", "cb_yx_token"), ("setup:crux_key", "cb_crux_key"),
                          ("setup:gsc_prop", "cb_gsc_prop"), ("setup:gsc_key", "cb_gsc_key"), ("setup:cf_hook", "cb_cf_hook"),
                          ("setup:cf_token", "cb_cf_token"), ("setup:cf_zone", "cb_cf_zone"), ("setup:gh_token", "cb_gh_token"),
                          ("setup:gh_owner", "cb_gh_owner")):
        call = FakeCall(data)
        await getattr(setup_screen, handler)(call, FakeState())
        _calls_english(call)
    for handler, raw in (("msg_watchdog_url", "http://x"), ("msg_yx_token", "short"), ("msg_crux_key", "nope"),
                         ("msg_gsc_prop", "nope"), ("msg_cf_hook", "nope"), ("msg_cf_token", "nope"), ("msg_cf_zone", "nope"),
                         ("msg_gh_token", "nope"), ("msg_gh_owner", "bad login!")):
        msg = FakeMessage(raw)
        await getattr(setup_screen, handler)(msg, FakeState())
        for text in msg.texts:
            english_only(text)
    english_only(railway.reminder_text(1))
    english_only(railway.reminder_text(5))
    screen_english("", railway.keyboard("railway:paid"))
    english_only(t(railway.STEP))
    english_only(t(railway.GUIDE))

    # services/seo_fixes through the screen: every finding's steps for every hosting.
    for code in seo_fixes.FIXES:
        english_only(seo_fixes.button_label(code))
        for hosting in (None, *seo_fixes.FIXES[code].by_hosting):
            english_only(seo_screen.fix_text("https://ex.test", code, {"problems": []}, hosting))
            for label, _ in seo_fixes.links(code, hosting, "https://ex.test"):
                english_only(label)
    problems = [{"code": "sitemap_missing", "severity": "warning", "message": "no sitemap.xml"},
                {"code": "no_title", "severity": "warning", "message": "/about: no <title>"}]
    await sitestatus.update(sid, "seo", status="warning", critical=0, improve=2, pages=3, no_js_chars=500, problems=problems)
    call = FakeCall(f"seo_site:{sid}")
    await seo_screen.cb_seo(call)
    _calls_english(call)
    call = FakeCall(f"seo_fix:{sid}:sitemap_missing")
    await seo_screen.cb_seo_fix(call)
    _calls_english(call)

    for line in updates.summary_lines({"at": "2026-11-20T10:00:00+00:00", "vulns": {}, "error": None}):
        english_only(line)
    for line in updates.summary_lines({"at": "2026-11-20T10:00:00+00:00", "vulns": {"aiohttp": ["GHSA-1", "GHSA-2"]}, "error": None}):
        english_only(line)
    for line in updates.summary_lines({"at": "2026-11-20T10:00:00+00:00", "vulns": {}, "error": "timeout"}):
        english_only(line)
    for line in github.summary_lines({"at": "2026-11-20T10:00:00+00:00", "error": "GitHub did not answer", "partial": 0}):
        english_only(line)


_CODE = ("handlers", "services", "reports", "monitors", "web", "db", "utils", ".")    # where the bot's own text lives

# English entries whose Russian key is put together at run time, so it is in
# no file as one literal. Each line says where it is built; the test below
# fails when an entry here is found as a literal after all, or has no entry.
COMPOSED = {
    # services/humanize.py, _RULES: «(на странице|в ответе) (стоп-фраза|нет фразы) «…»» of a stored verdict
    "на странице стоп-фраза «{phrase}»", "на странице нет фразы «{phrase}»",
    "в ответе стоп-фраза «{phrase}»", "в ответе нет фразы «{phrase}»",
    # botkit.text.clip — the shared package's own words, translated here
    "… (обрезано)",
} | ({*delivery.PHRASES, *schema.PHRASES, *watchdog.PHRASES} - {delivery.WAS, "не отвечает"})      # botkit's; the two are in the bot's own code as well


def _literals() -> set[str]:
    """Every string the code holds: a literal as written, and a chain of
    literals joined with «+» as the one string it makes."""
    def joined(node) -> str | None:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left, right = joined(node.left), joined(node.right)
            return left + right if left is not None and right is not None else None
        return None

    found = set()
    for path in sorted(p for folder in _CODE for p in glob.glob(f"{folder}/*.py")):
        for node in ast.walk(ast.parse(Path(path).read_text(encoding="utf-8"))):
            text = joined(node) if isinstance(node, ast.Constant | ast.BinOp) else None
            if text is not None:
                found.add(text)
    return found


def test_every_entry_has_its_key_in_the_code():
    """The other way round: an English entry whose Russian key no line of the
    code holds translates nothing — the screen was reworded or removed and the
    entry stayed (sixteen of them and one plural by 3.24.2). A key renamed in
    the code alone shows up here as well as in the test above."""
    literals = _literals()
    dead = sorted(k for k in STRINGS if k not in literals and k not in COMPOSED)
    dead += sorted(f"plural {k!r}" for k in PLURALS if k not in literals | {one for one, *_ in delivery.PLURALS})
    assert dead == [], "\n".join(dead)
    assert sorted(k for k in COMPOSED if k in literals or k not in STRINGS) == []     # the allow-list holds nothing extra


def test_the_shared_code_speaks_english():
    for phrase in (*delivery.PHRASES, *schema.PHRASES, *watchdog.PHRASES):
        assert phrase in STRINGS and not CYRILLIC.search(STRINGS[phrase]), phrase
        assert set(re.findall(r"{\w+}", phrase)) == set(re.findall(r"{\w+}", STRINGS[phrase])), phrase
    assert all(one in PLURALS for one, *_ in delivery.PLURALS)


def test_every_key_in_the_code_has_an_entry():
    """Static: every t("…") literal and every plural() singular in the code
    has an English entry — a key renamed in one place and not the other is
    caught without rendering the screen."""
    missing = []
    for path in sorted(p for folder in _CODE for p in glob.glob(f"{folder}/*.py")):
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
            if name == "t" and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                if CYRILLIC.search(node.args[0].value) and node.args[0].value not in STRINGS:
                    missing.append(f"{path}:{node.lineno} {node.args[0].value[:60]!r}")
            if name == "plural" and len(node.args) == 4 and isinstance(node.args[1], ast.Constant):
                if node.args[1].value not in PLURALS:
                    missing.append(f"{path}:{node.lineno} plural {node.args[1].value!r}")
    assert missing == [], "\n".join(missing)


def test_no_english_entry_carries_russian_text():
    """An English entry names the English button — «🔑 Enter the key», not
    «🔑 Ввести ключ». Three entries quoted the Russian label until 3.14.1,
    and rendering screens did not catch them: the text sat in a hint."""
    bad = [f"{k[:50]!r} → {v[:80]!r}" for k, v in STRINGS.items() if CYRILLIC.search(v)]
    bad += [f"plural {k!r}" for k, v in PLURALS.items() if any(CYRILLIC.search(x) for x in v)]
    assert bad == [], "\n".join(bad)


def test_monitor_findings_are_written_in_the_chat_language():
    """Findings go into the snapshot as the owner will read them; the
    verdicts humanize's rules know stay Russian keys."""
    for f in mail_checker.assess("ex.test", ["mx.proton.me"], ["v=spf1 +all", "v=spf1 include:x ~all"], 12, set(), None,
                                 ["v=DMARC1; p=none", "v=DMARC1"], "in the DNS at Cloudflare"):
        for part in (f.title, f.why, f.fix, f.note):
            english_only(part)
    for f in mail_checker.assess("ex.test", ["mx.proton.me"], [], 0, set(), None, ["v=DMARC1"]):
        english_only(f.title + f.why + f.fix + f.note)
    english_only(mail_checker.summary([{"title": "No SPF record"}, {"title": "x"}]))
    for f in security_checker.assess("https://ex.test", "cloudflare", True, True, True, ["X-Frame-Options", "Referrer-Policy"]):
        english_only(f.title + f.why + f.fix + f.note)
    for hosting in (None, "vercel", "netlify", "github"):
        for f in security_checker.assess("https://ex.test", hosting, False, False, True, ["X-Frame-Options"]):
            english_only(f.title + f.why + f.fix + f.note)
    english_only(security_checker.summary([{"title": "The .env file is exposed"}, {"title": "x"}]))
    html = ("<html><head><link rel=canonical href='http://other.test/'><script type='application/ld+json'>{bad</script>"
            "</head><body>short</body></html>")
    problems, _ = seo_checker.analyze_page(html, "https://ex.test/about", {"X-Robots-Tag": "noindex"}, is_home=False)
    problems += seo_checker.analyze_page("<html><head><title>x</title><meta name=description content=y></head><body></body></html>",
                                         "https://ex.test/", is_home=True)[0]
    problems += seo_checker.analyze_robots("User-agent: *\nDisallow: /\nUser-agent: GPTBot\nDisallow: /", "https://ex.test")[0]
    assert problems
    for p in problems:
        english_only(p.message)
    message = seo_checker.incident_message(problems)
    assert message.startswith("закрыт от поиска — ")                 # the key the rules and classify() know
    english_only(humanize.describe_error(message))
    for host in ("1.2.3.4", "myapp.vercel.app", "nas.local"):
        english_only(domain_checker.no_domain_reason(host) or "")


async def test_a_stale_tap_is_answered_in_english(bot, db):
    """STALE_TAP is a module constant shown through t(): twenty-two places
    used to send the Russian source as it is."""
    sid = await db.activate_or_create_site("https://shop.example.test")
    await save_incident(sid, "availability", "Site down: HTTP 502", "critical")
    stale = StaleCall(f"act:fix:{sid}")
    await alerts.cb_alert_action(stale)
    english_only(stale.message.texts[-1])
    assert stale.message.texts[-1].startswith("⌛ This tap arrived")
    stale = StaleCall(f"pause:{sid}:60")
    await sites.cb_pause(stale)
    english_only(stale.message.texts[-1])


def test_a_clipped_message_ends_in_english():
    """utils.text cannot import i18n; the mark of a cut is set from set_language."""
    english_only(clip("<b>" + "x" * 5000 + "</b>")[-60:])
    assert clip("x" * 5000).endswith("… (truncated)")
    i18n.set_language("ru")
    assert clip("x" * 5000).endswith("… (обрезано)")


def test_the_guards_refusal_and_the_crux_reasons_are_translated():
    english_only(humanize.describe_error(
        "Cannot connect to host 192.168.1.5:443 ssl:default [адрес во внутренней сети — туда не хожу]"))
    english_only(humanize.technical("адрес во внутренней сети — туда не хожу"))
    english_only(t("Google ответил HTTP {status}").format(status=403))
    english_only(t("Google не ответил ({err_text})").format(err_text="TimeoutError"))


async def test_the_first_owner_gets_the_language_of_their_telegram(bot, db, cfg, monkeypatch):
    """BOT_LANG empty: a non-Russian Telegram makes the bot English at the
    claim — greeting included — and says once how to get Russian back."""
    cfg(lang_from_env=False)
    monkeypatch.setattr(start.runtime, "_chat_id", None)
    monkeypatch.setattr(start.runtime, "_user_id", None)
    monkeypatch.setattr(start, "CLAIM_CLOCK_SLACK_SEC", 10**12)
    try:
        msg = FakeMessage("/start")
        msg.from_user = SimpleNamespace(id=777, is_bot=False, language_code="de")
        msg.chat = SimpleNamespace(id=777, type="private")
        await start.cmd_start(msg, FakeState())
        assert settings_service.lang() == "en", msg.texts
        assert not CYRILLIC.search(" ".join(msg.texts))
        said = msg.texts.index("🗣 I speak English, as your Telegram does. For Russian, use the button below.")
        assert msg.markups[said].inline_keyboard[0][0].callback_data == "tune:lang"
        assert settings_service.timezone() == "Europe/Moscow"      # TIMEZONE is set in the test env: it wins
        await settings_service.load()                               # a restart keeps the choice
        assert i18n.language() == "en"
        assert not settings_service.text_from_env("lang")
    finally:
        await settings_service.set_lang(None)
        i18n.set_language("ru")


@pytest.mark.parametrize(("code", "from_env", "expected"), [
    ("ru", False, "ru"), ("ru-RU", False, "ru"), (None, False, "ru"), ("en", False, "en"), ("pt-br", False, "en"),
    ("en", True, "ru"),                                   # BOT_LANG=ru was written on purpose
])
async def test_which_telegram_language_switches_the_bot(db, cfg, code, from_env, expected):
    cfg(lang_from_env=from_env)
    try:
        assert await start.adopt_owner_language(code) == (expected == "en")
        assert settings_service.lang() == expected
    finally:
        await settings_service.set_lang(None)
        i18n.set_language("ru")


async def test_an_english_owner_without_timezone_gets_utc(db, cfg, monkeypatch):
    cfg(timezone_from_env=False)
    monkeypatch.setattr(start, "reschedule_all", lambda: None)
    try:
        assert await start.adopt_owner_language("en")
        assert settings_service.timezone() == "UTC"
    finally:
        await settings_service.set_timezone(None)
        await settings_service.set_lang(None)
        i18n.set_language("ru")


async def test_closed_from_search_in_english(bot, db):
    """«🙈 Закрыт от поиска нарочно»: the alert's button, the answer under
    it, the screen and the card with the choice, its undo, the refusals
    and the one message when the site is found open again."""
    sid = await db.activate_or_create_site("https://ex.test")
    found = [{"code": "noindex_meta", "severity": "critical", "message": "homepage: meta robots noindex in the code"},
             {"code": "og_image", "severity": "warning", "message": "no picture for messenger previews (og:image)"}]
    await sitestatus.update(sid, "seo", status="critical", critical=1, improve=1, pages=1, no_js_chars=500, problems=found)
    await save_incident(sid, "seo", "закрыт от поиска — x", "critical")
    alert = SeoResult(url="https://ex.test", site_id=sid, status="critical",
                      problems=[SeoProblem("noindex_meta", "critical", "homepage: noindex")])
    screen_english("", scheduler._seo_alert_keyboard(alert))
    call = FakeCall(f"seo_site:{sid}")
    await seo_screen.cb_seo(call)
    _calls_english(call)
    for data in (f"seo_closed:{sid}:1:a", f"seo_site:{sid}", f"seo_closed:{sid}:0", f"seo_closed:{sid}:1"):
        call = FakeCall(data)
        await (seo_screen.cb_seo if data.startswith("seo_site") else seo_screen.cb_seo_closed)(call)
        _calls_english(call)
        for line in sites._seo_lines(await sitestatus.get(sid)):
            english_only(line)
    await sitestatus.update(sid, "seo", status="ok", critical=0, improve=0, pages=1, problems=[],
                            closed="2026-12-01", hidden=found[:1])
    for line in sites._seo_lines(await sitestatus.get(sid)):
        english_only(line)
    english_only(seo_screen.seo_text("https://ex.test", await sitestatus.get(sid)))
    snap = {"google": {"verdict": "FAIL", "coverage": "Excluded by ‘noindex’ tag", "at": sitestatus.now_iso()},
            "yandex": {"searchable_pages": 0, "at": sitestatus.now_iso()}}
    for line in seo_screen.index_lines(snap, True, True, closed=True)[0]:
        english_only(line)
    english_only(search_closed.reopened_text("https://ex.test"))
    await search_closed.unmark(sid)
    for data in (f"seo_closed:{sid}:1:a", f"seo_closed:{sid}:7"):           # open already · an outdated button
        call = FakeCall(data)
        await seo_screen.cb_seo_closed(call)
        _calls_english(call)


async def test_reach_alert_recovery_and_picker(bot, db):
    """«Does not open from Russia»: the alert, the card line, the explanation and the country picker."""
    from handlers import setup as setup_screens  # noqa: PLC0415 — only this test needs them
    from monitors import reach  # noqa: PLC0415
    from monitors.reach import ReachResult  # noqa: PLC0415
    from services import integrations  # noqa: PLC0415

    text = reach.message({"ru": (0, 3), "kz": (0, 1)})
    r = ReachResult(url="https://ex.test", site_id=1, status="critical", error=text)
    alert = formatter.format_reach_alert(r)
    english_only(alert)
    assert alert.startswith("🔴 ex.test does not open from Kazakhstan (0 of 1 node) and from Russia (0 of 3 nodes)")
    await integrations.set_value("audience", "ru,kz")
    screen_english(*setup_screens.audience_screen())
    screen_english(*setup_screens.second_opinion_screen())
    call = FakeCall("setup:au:tr")
    await setup_screens.cb_audience_pick(call)
    _calls_english(call)


async def test_server_payments_in_english(bot, db):
    """💳 Server payments: the screens, the form, the reminders, the renewal
    line and the cause in the outage alert."""
    sid = await db.activate_or_create_site("tcp://194.58.40.90:443")
    state = FakeState()
    call = FakeCall("bill:list")
    await bill_screens.cb_list(call)
    await bill_screens.cb_add(call, state)
    _calls_english(call)
    for handler, raw in ((bill_screens.msg_name, ""), (bill_screens.msg_name, "justhost VPN"),
                         (bill_screens.msg_amount, "?"), (bill_screens.msg_amount, "¥62.60"),
                         (bill_screens.msg_due, "?"), (bill_screens.msg_due, "6"),
                         (bill_screens.msg_panel, "nope")):
        msg = FakeMessage(raw)
        if handler is bill_screens.msg_panel:
            await bill_screens.cb_period(FakeCall("billf:per:3"), state)
        await handler(msg, state)
        for text, kb in zip(msg.texts, msg.markups, strict=True):
            screen_english(text, kb)
    call = FakeCall("billf:skip")
    await bill_screens.cb_skip_panel(call, state)
    (s,) = await billing.services()
    for data, handler in ((f"bill:tog:{s.id}:{sid}", "cb_toggle"), (f"bill:show:{s.id}", "cb_show"),
                          (f"bill:chk:{s.id}", "cb_checks"), (f"bill:paid:{s.id}", "cb_paid"),
                          (f"bill:paid:{s.id}:a", "cb_paid"), (f"bill:del:{s.id}", "cb_del"), ("bill:list", "cb_list")):
        await getattr(bill_screens, handler)(call := FakeCall(data))
        _calls_english(call)
    english_only(await bill_screens.summary())

    s.panel, s.checks = "https://my.justhost.asia/", ["tcp://194.58.40.90:443"]
    for days in (7, 3, 0, -2):
        english_only(billing.reminder_text(s, s.due_date - timedelta(days=days)))
        english_only(billing.when_words(s.due_date, s.due_date - timedelta(days=days)))
    screen_english("", billing.reminder_kb(s))
    english_only(billing.period_words(12))
    s.due = billing.today().isoformat()
    await billing.save(s)
    await save_incident(sid, "availability", "Site down: Connection refused", "critical")
    english_only(await billing.unpaid_line("tcp://194.58.40.90:443", None))
    s.due = (billing.today() - timedelta(days=1)).isoformat()
    await billing.save(s)
    await db.resolve_incident(sid, "availability")
    await db.save_check(sid, "availability", "ok")
    await billing.run(now_local().replace(hour=23))
    english_only(bot.sent[-1]["text"])


async def test_payments_file_in_english(bot, db, monkeypatch, cfg):
    """📄 List from GitHub: the screens with and without a file, every reason
    a read fails and an entry is skipped, both groups of the list, the card
    of an entry of the file and the words of an entry without a sum."""
    today = billing.today()
    text = "".join(f'[[subscription]]\nname = "{name}"\n{more}\n' for name, more in (
        ("Example VPS", f'amount = "€5"\nnext_charge = {today + timedelta(days=3)}\nnote = "a note"'),
        ("No sum", f"next_charge = {today}\npanel = \"https://panel.example.com/\""),
        ("Example Cloud", f'amount = "$3"\nperiod = "year"\nnext_charge = {today}\nremind = false'),
        ("Example Mail", "remind = false"), ("Broken", 'period = "weekly"'), ("No date", "")))

    async def fetch(addr):
        return text
    monkeypatch.setattr(register, "fetch", fetch)
    state = FakeState()
    for data, handler in (("bill:reg", "cb_file"), ("bill:reg:off", "cb_file_off_ask")):
        await getattr(bill_screens, handler)(call := FakeCall(data))
        _calls_english(call)
    await bill_screens.cb_file_set(call := FakeCall("bill:reg:set"), state)
    _calls_english(call)
    for raw in ("nope", "someone/notes:payments.toml"):
        await bill_screens.msg_file_address(msg := FakeMessage(raw), state)
        for shown, kb in zip(msg.texts, msg.markups, strict=True):
            screen_english(shown, kb)
    by_name = {s.name: s for s in await billing.services()}
    assert set(by_name) == {"Example VPS", "No sum"}
    for data, handler in (("bill:list", "cb_list"), ("bill:reg", "cb_file"), ("bill:reg:sync", "cb_file_sync"),
                          (f"bill:show:{by_name['Example VPS'].id}", "cb_show"),
                          (f"bill:show:{by_name['No sum'].id}", "cb_show"),
                          (f"bill:del:{by_name['No sum'].id}", "cb_del"),
                          (f"bill:paid:{by_name['No sum'].id}:a", "cb_paid")):
        await getattr(bill_screens, handler)(call := FakeCall(data))
        _calls_english(call)
    bare = by_name["No sum"]
    for days in (7, 0, -2):
        english_only(billing.reminder_text(bare, bare.due_date - timedelta(days=days)))
    english_only(billing.line(bare, today))

    sid = await db.activate_or_create_site("tcp://194.58.40.90:443")
    bare.checks = ["tcp://194.58.40.90:443"]
    await billing.save(bare)
    await save_incident(sid, "availability", "Site down: Connection refused", "critical")
    english_only(await billing.unpaid_line("tcp://194.58.40.90:443", None))
    bare.due = (today - timedelta(days=1)).isoformat()
    await billing.save(bare)
    await db.resolve_incident(sid, "availability")
    await db.save_check(sid, "availability", "ok")
    before = len(bot.sent)
    await billing.run(now_local().replace(hour=23))
    said = [m["text"] for m in bot.sent[before:]]
    assert any("No sum" in text and "I count it as paid" in text for text in said)     # the renewal without a sum
    for text in said:
        english_only(text)

    for reason in register.SKIPS:
        english_only(register.skip_words(reason))
    for kind in register.FAILS:
        async def refuse(addr, kind=kind):
            raise register.Unreadable(kind, 3 if kind == "toml" else None)
        monkeypatch.setattr(register, "fetch", refuse)
        for data, handler in (("bill:reg:sync", "cb_file_sync"), ("bill:list", "cb_list")):
            await getattr(bill_screens, handler)(call := FakeCall(data))
            _calls_english(call)
    english_only(register.fail_words({"fail": {"kind": "toml"}})[0])

    await bill_screens.cb_file_off(call := FakeCall("bill:reg:offok"))
    _calls_english(call)
    cfg(billing_register="someone/notes:payments.toml")
    for data, handler in (("bill:reg", "cb_file"), ("bill:reg:off", "cb_file_off_ask"), ("bill:reg:offok", "cb_file_off"),
                          ("bill:reg:env", "cb_file_env"), ("bill:list", "cb_list")):
        await getattr(bill_screens, handler)(call := FakeCall(data))
        _calls_english(call)


async def test_restore_warns_about_unmatched_api_parameters_in_english(db):
    info = {"urls": [], "query_refs": ["https://example.test/api#tofs-query-1-unmatched"], "state": {}}
    question = await sites._db_question(info, "bot-copy.db")
    english_only(question)
    assert "Checks missing their parameters: 1." in question
    assert "They will stay disabled. Add the full addresses again." in question


async def test_a_refused_copy_says_why_in_english(db, tmp_path, monkeypatch):
    """The reason is db.database's and stands inside the ❌ line of the chat:
    a foreign SQLite file sent to the bot, and a restore that went wrong."""
    def copy_of(name: str, *statements: str, freelist: int | None = None) -> bytes:
        path = tmp_path / name
        with contextlib.closing(sqlite3.connect(path)) as con:
            for statement in statements:
                con.execute(statement)
            con.commit()
        data = bytearray(path.read_bytes())
        if freelist is not None:
            data[36:40] = freelist.to_bytes(4, "big")       # the header promises free pages the file does not have
        return bytes(data)

    sites_table = "CREATE TABLE sites (url TEXT, active INTEGER)"
    foreign = {
        "the file has no table sites": copy_of("notes.db", "CREATE TABLE notes (text TEXT)"),
        "the file holds a view «v» — I create none of those, this is not my copy":
            copy_of("view.db", sites_table, "CREATE VIEW v AS SELECT 1"),
        "the copy was made by a newer version of the bot — update the bot first":
            copy_of("newer.db", sites_table, "PRAGMA user_version = 100000"),
        "the file is damaged": copy_of("damaged.db", sites_table, freelist=5),
        "the file does not read as a database: ": b"SQLite format 3\x00" + b"\x00" * 200,
    }
    bot = SimpleNamespace(download=None)
    for words, data in foreign.items():
        async def download(file, destination=None, timeout=30, data=data):
            Path(destination).write_bytes(data)
        bot.download = download
        msg = FakeMessage()
        msg.document = SimpleNamespace(file_id="f", file_unique_id="f", file_size=len(data), file_name="copy.db")
        msg.bot = bot
        await sites.msg_backup_file(msg, FakeState())
        english_only(msg.texts[-1])
        assert msg.texts[-1].startswith("❌ That does not look like my database copy: " + words), msg.texts[-1]

    # A table of sites, but not rows this version can take: a site without an address.
    (tmp_path / "odd.db").write_bytes(copy_of("odd-source.db", sites_table, "INSERT INTO sites VALUES (NULL, 1)"))
    monkeypatch.setattr(sites, "pause_jobs", lambda: None)
    monkeypatch.setattr(sites, "resume_jobs", lambda: None)
    said = await sites._restore_db(str(tmp_path / "odd.db"))
    english_only(said)
    assert said.startswith("❌ Not restored: the copy does not fit this version of the bot: ")

    # A good copy, and the database that does not open after the swap.
    await database.backup_db(str(tmp_path / "good.db"))
    real_init, calls = database.init_db, []

    async def init_db_fails_once():
        calls.append(1)
        if len(calls) == 1:
            raise sqlite3.OperationalError("disk I/O error")
        await real_init()
    monkeypatch.setattr(database, "init_db", init_db_fails_once)
    said = await sites._restore_db(str(tmp_path / "good.db"))
    english_only(said)
    assert "could not open the restored database (disk I/O error) — the previous one is back" in said


async def test_the_disconnect_question_of_every_connection_in_english(bot, db, monkeypatch):
    """«🗑 Отключить» asks first, and names what goes: one question per group
    of handlers.setup._OFF, with and without the same value in .env."""
    for in_env in ("", "set-in-env"):
        monkeypatch.setattr(setup_screen.integrations, "env_value", lambda key, value=in_env: value)
        for group in setup_screen._OFF:
            call = FakeCall(f"setup:{group}_off")
            await setup_screen.cb_off_ask(call)
            _calls_english(call)
            assert call.message.texts[-1].startswith("Disconnect the "), call.message.texts[-1]
            assert buttons(call.message.markups[-1]) == ["🗑 Yes, disconnect", "✖️ Cancel"]
