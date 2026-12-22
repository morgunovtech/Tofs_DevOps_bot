"""The setup checklist: grouping, buttons, one-tap fixes and the wizards."""

import asyncio
import json

from conftest import FakeCall, FakeMessage, FakeState, buttons

from handlers import setup
from services import (
    docker_api,
    gsc,
    heartbeats,
    integrations,
    public_urls,
    runtime,
    secrets,
    settings,
    yandex_webmaster,
)
from services.actions import deploy_hook_for
from services.integrations import Probe


async def _items(monkeypatch, web_ok=True):
    monkeypatch.setattr(setup, "_web_ok", lambda: _const(web_ok))
    return await setup.build_items()


async def _const(v):
    return v


def _by_key(items):
    return {i.key: i for i in items}


async def test_checklist_groups_and_buttons(bot, db, cfg, monkeypatch):
    runtime.set_bot_username("mrgdvpbot")
    cfg(on_railway=True, railway_public_domain="devops.up.railway.app", public_base_url="",
        self_heartbeat_url="")
    items = _by_key(await _items(monkeypatch))
    assert items["telegram"].status == "ok" and "mrgdvpbot" in items["telegram"].title
    assert items["url"].status == "ok" and "Railway" in items["url"].title
    assert items["sites"].status == "warn" and items["sites"].button is None and "🏠 Главной" in items["sites"].detail
    assert items["status_page"].status == "off" and items["status_page"].button is None   # connected from the one list
    assert items["gsc"].status == "off" and items["yandex"].status == "off"
    assert "docker" not in items                       # not applicable on Railway
    assert items["watchdog"].status == "off"

    # «🔌 Подключения» is a full screen: what is broken first, with its fix
    # and a count above the list; every connection a line with its icon;
    # the bot's own parts one line at the end — the details of each
    # optional one wait behind one button.
    call = FakeCall("menu_diag")
    await setup.cb_checklist(call, FakeState())
    text = call.message.texts[-1]
    assert text.startswith("🔌 Подключения\n🟠 Нужна твоя помощь: ") and "\n🟠 Сайты: пока ни одного" in text
    assert "\n➖ Статус-страница\n" in text and "\n➖ Внешний сторож\n" in text and "🌐" not in text
    assert "\n✅ Сам бот: Telegram @mrgdvpbot, " in text and "aiogram" not in text
    labels = buttons(call.message.reply_markup)
    assert "➕ Добавить сайт" not in labels and "🌐 Включить статус-страницу" not in labels
    assert "🔄 Проверить снова" in labels and "← Настройки" in labels   # the test alert: «🔔 Когда писать»
    assert any(label.startswith("➕ Подключить ещё (") for label in labels)
    assert "Python" not in text and "сборка" not in text
    more = next(b for row in call.message.reply_markup.inline_keyboard for b in row if b.text.startswith("➕ Подключить ещё ("))
    assert more.callback_data == "about:modules:setup"          # the one list, «📖 Как я работаю» opens the same


async def test_each_connection_has_its_line_and_icon(bot, db, cfg, monkeypatch):
    """The three states read at a glance: ✅ works, 🟠 the service refused
    the key, ⚠️ it did not answer, ➖ not connected — never one comma line
    where the connected ones get lost among the bot's own parts."""
    cfg(on_railway=True, railway_public_domain="devops.up.railway.app", public_base_url="")
    await db.activate_or_create_site("https://ex.test")
    await integrations.set_value("yandex_token", "y" * 40)
    await integrations.set_value("github_token", "g" * 40)
    await integrations.set_value("bing_key", "b" * 32)
    await integrations.record_result("bing", ok=False, reason="timeout")
    h = await integrations.health("bing")
    h["fail_since"] = "2026-01-01T00:00:00+00:00"   # a day and more without one answer
    await integrations._save_health("bing", h)
    monkeypatch.setattr(runtime, "db_on_persistent_disk", lambda: True)   # the test's base is a temp file
    monkeypatch.setattr(setup, "_probe_all", lambda: _const({"web": True, "yandex": Probe.REJECTED,
                                                              "github": (Probe.OK, "me")}))
    try:
        text, kb = await setup.render_checklist()
        lines = text.split("\n")
        assert lines[1] == "🟠 Нужна твоя помощь: 1 · ⚠️ Не ответило: 1"
        assert any(x.startswith("🟠 Яндекс.Вебмастер: токен есть, но Яндекс его не принял") for x in lines)
        assert any(x.startswith("⚠️ Bing Webmaster: Bing не отвечает на ключ") for x in lines)
        assert "✅ GitHub" in lines and "➖ Google Search Console" in lines
        assert lines.index("✅ GitHub") < lines.index("➖ Google Search Console")   # working first, then the rest
        assert "✅ GitHub" not in lines[-1] and lines[-1].startswith("✅ Сам бот: ")
        assert ("⚙️ GitHub", "setup:gh") in [(b.text, b.callback_data) for row in kb.inline_keyboard for b in row]
    finally:
        for key in ("yandex_token", "github_token", "bing_key"):
            await integrations.set_value(key, None)


async def test_public_url_warning_and_docker_on_self_host(bot, db, cfg, monkeypatch):
    cfg(on_railway=False, railway_public_domain="", public_base_url="")
    # GitHub runners ship a docker socket — pin the probe so the test means the same everywhere.
    monkeypatch.setattr(docker_api, "docker_available", lambda: False)
    items = _by_key(await _items(monkeypatch, web_ok=False))
    assert items["url"].status == "warn" and items["url"].button[1] == "setup:url"
    assert items["web"].status == "warn"
    assert items["docker"].status == "off"
    monkeypatch.setattr(docker_api, "docker_available", lambda: True)

    async def answers():
        return True

    async def silent():
        return False

    monkeypatch.setattr(docker_api, "ping", answers)
    assert _by_key(await _items(monkeypatch))["docker"].status == "ok"
    monkeypatch.setattr(docker_api, "ping", silent)          # the socket is there, Docker is not
    item = _by_key(await _items(monkeypatch))["docker"]
    assert item.status == "warn" and "docker compose up -d" in item.detail
    cfg(docker_socket_root_group=True)                        # entrypoint.sh refused group 0
    item = _by_key(await _items(monkeypatch))["docker"]
    assert item.status == "warn" and "ALLOW_ROOT_GROUP_SOCKET=1" in item.detail
    assert "docker compose up -d" not in item.detail
    assert not public_urls.is_public()
    call = FakeCall("setup:url")
    await setup.cb_guide_url(call)
    assert "PUBLIC_BASE_URL" in call.message.texts[-1]


async def test_one_tap_fixes(bot, db, cfg):
    cfg(heartbeat_secret_env="")
    call = FakeCall("setup:sp_on")
    await setup.cb_status_page_on(call)
    assert not settings.status_page_enabled() and "Её увидит любой" in call.message.texts[-1]
    assert "← Назад" in buttons(call.message.reply_markup)

    call = FakeCall("setup:so:off")
    await setup.cb_second_opinion(call)
    assert not integrations.second_opinion_enabled()
    call = FakeCall("setup:so:on")
    await setup.cb_second_opinion(call)
    assert integrations.second_opinion_enabled()

    before = secrets.heartbeat_secret()
    call = FakeCall("setup:hb_regen")
    await setup.cb_regen_heartbeat(call)
    assert secrets.heartbeat_secret() != before
    # The screen shows a job's new address, never the shared secret itself.
    assert secrets.heartbeat_token("backup") in call.message.texts[-1]
    assert secrets.heartbeat_secret() not in call.message.texts[-1]
    assert "HEARTBEAT_SECRET" not in call.message.texts[-1]   # env var not set → no warning


async def test_yandex_wizard_validates_live(bot, db, monkeypatch):
    calls = []

    async def fake_summaries():
        calls.append(integrations.yandex_token())
        return {"a.example": {}, "b.example": {}} if integrations.yandex_token().startswith("good") else None

    monkeypatch.setattr(yandex_webmaster, "get_summaries", fake_summaries)
    monkeypatch.setattr(yandex_webmaster, "check_token",
                        lambda: _const(Probe.OK if integrations.yandex_token().startswith("good") else Probe.REJECTED))
    msg = FakeMessage("short")
    await setup.msg_yx_token(msg, FakeState())
    assert "Не похоже" in msg.texts[-1]

    msg = FakeMessage("bad-" + "x" * 30)
    await setup.msg_yx_token(msg, FakeState())
    assert "не принял" in msg.texts[-1] and not yandex_webmaster.available()

    msg = FakeMessage("good-" + "y" * 30)
    await setup.msg_yx_token(msg, FakeState())
    assert "хостов 2" in msg.texts[-1] and yandex_webmaster.available()
    assert integrations.source("yandex_token") == "bot"
    await integrations.load()                                   # persisted
    assert integrations.yandex_token().startswith("good")

    call = FakeCall("setup:yx_off")
    monkeypatch.setattr(setup, "_web_ok", lambda: _const(True))
    await setup.cb_yx_off(call)
    assert not yandex_webmaster.available()


async def test_gsc_wizard(bot, db, monkeypatch):
    monkeypatch.setattr(setup, "_web_ok", lambda: _const(True))
    probe = {"ok": False}

    async def fake_totals(start, end, page_prefix=None):
        return {"clicks": 1} if probe["ok"] else None

    monkeypatch.setattr(gsc, "search_totals", fake_totals)
    msg = FakeMessage("example.com")
    await setup.msg_gsc_prop(msg, FakeState())
    assert "Формат" in msg.texts[-1]
    msg = FakeMessage("sc-domain:example.com")
    await setup.msg_gsc_prop(msg, FakeState())
    assert integrations.gsc_property() == "sc-domain:example.com" and not gsc.available()

    msg = FakeMessage('{"type": "service_account"}')
    await setup.msg_gsc_key(msg, FakeState())
    assert "не JSON-ключ" in msg.texts[-1]
    key = json.dumps({"client_email": "svc@proj.iam", "private_key": "-----BEGIN PRIVATE KEY-----"})
    msg = FakeMessage(key)
    await setup.msg_gsc_key(msg, FakeState())
    assert gsc.available() and "svc@proj.iam" in msg.texts[-1] and "шаг 3" in msg.texts[-1]
    probe["ok"] = True
    msg = FakeMessage(key)
    await setup.msg_gsc_key(msg, FakeState())
    assert "API отвечает" in msg.texts[-1]
    items = _by_key(await setup.build_items())
    assert items["gsc"].status == "ok"

    call = FakeCall("setup:gsc_off")
    await setup.cb_gsc_off(call)
    assert not gsc.available()


async def test_cloudflare_wizard(bot, db, monkeypatch):
    monkeypatch.setattr(setup, "cf_token_status", lambda token: _const(Probe.OK))
    await db.activate_or_create_site("https://example.com")
    monkeypatch.setattr(setup, "_web_ok", lambda: _const(True))
    msg = FakeMessage("example.com http://not-https")
    await setup.msg_cf_hook(msg, FakeState())
    assert "Формат" in msg.texts[-1]
    msg = FakeMessage("Example.com https://api.cloudflare.com/client/v4/pages/webhooks/deploy_hooks/abc")
    await setup.msg_cf_hook(msg, FakeState())
    assert deploy_hook_for("https://example.com/") .endswith("/abc")
    assert deploy_hook_for("tcp://example.com:25") is None

    msg = FakeMessage("zone")
    await setup.msg_cf_zone(msg, FakeState())
    assert "32 hex" in msg.texts[-1]
    msg = FakeMessage("0123456789abcdef0123456789abcdef")
    await setup.msg_cf_zone(msg, FakeState())
    msg = FakeMessage("t" * 40)
    await setup.msg_cf_token(msg, FakeState())
    assert integrations.cf_purge_configured()
    items = _by_key(await setup.build_items())
    assert items["cloudflare"].status == "ok"

    call = FakeCall("setup:cf_off")
    await setup.cb_cf_off(call)
    assert not integrations.deploy_hooks() and not integrations.cf_purge_configured()


async def test_env_fallback_and_source(db, cfg):
    cfg(yandex_webmaster_token="env-token", cf_api_token="", cf_zone_id="")
    await integrations.load()
    assert integrations.yandex_token() == "env-token" and integrations.source("yandex_token") == "env"
    await integrations.set_value("yandex_token", "bot-token")
    assert integrations.yandex_token() == "bot-token" and integrations.source("yandex_token") == "bot"
    await integrations.set_value("yandex_token", None)
    assert integrations.yandex_token() == "env-token"
    assert integrations.source("cf_api_token") is None


async def test_watchdog_wizard(bot, db, monkeypatch):
    call = FakeCall("setup:watchdog")
    await setup.cb_guide_watchdog(call)
    assert "Пока не подключён" in call.message.texts[-1]
    assert "🔗 Вставить ссылку" in buttons(call.message.reply_markup)
    state = FakeState()
    await setup.cb_watchdog_url(FakeCall("setup:watchdog_url"), state)
    msg = FakeMessage("hc-ping.com/abc")
    await setup.msg_watchdog_url(msg, state)
    assert "https-ссылка" in msg.texts[-1]

    async def fake_ping(url):
        return None if url.endswith("/good") else "check не найден"
    monkeypatch.setattr(heartbeats, "ping_watchdog", fake_ping)
    msg = FakeMessage("https://hc-ping.com/bad")
    await setup.msg_watchdog_url(msg, state)
    assert "Сторож не на связи: check не найден" in msg.texts[-1] and not integrations.self_heartbeat_url()
    msg = FakeMessage("https://hc-ping.com/good")
    await setup.msg_watchdog_url(msg, state)
    assert "Сторож подключён" in msg.texts[-1] and (await heartbeats.watchdog()).icon == "✅"
    assert integrations.self_heartbeat_url() == "https://hc-ping.com/good" and integrations.source("self_heartbeat_url") == "bot"
    call = FakeCall("setup:watchdog")
    await setup.cb_guide_watchdog(call)
    assert "ссылка введена в боте" in call.message.texts[-1] and "🗑 Отключить" in buttons(call.message.reply_markup)
    await setup.cb_watchdog_off(FakeCall("setup:watchdog_off"))
    assert not integrations.self_heartbeat_url() and await heartbeats.watchdog() is None
    assert await db.get_state("watchdog") is None


async def test_test_alert_rings_a_minute_later_and_helps_when_silent(bot, db, monkeypatch):
    """The bot cannot see a muted chat. The test comes a minute later —
    Telegram keeps the phone quiet while you are in the app — rings through
    «будить только когда сайт лёг», and «🔕 Нет» says what to fix."""
    monkeypatch.setattr(setup, "RING_DELAY_S", 0)
    monkeypatch.setattr(settings, "ring_only_down", lambda: True)
    call = FakeCall("ring:test")
    await setup.cb_test_alert(call)
    assert "Через минуту" in call.answers[-1]
    await asyncio.gather(*setup._ring_tasks)
    assert bot.sent[-1]["text"].startswith("🔴 Пробная тревога") and bot.sent[-1]["silent"] is False
    assert buttons(bot.sent[-1]["reply_markup"]) == ["✅ Да, зазвонил", "🔕 Нет"]
    call = FakeCall("ring:no")
    await setup.cb_ring_no(call)
    assert "Звук выключен у этого чата" in call.message.texts[-1]
    assert buttons(call.message.reply_markup) == ["🔔 Ещё раз через минуту"]
    await setup.cb_ring_yes(FakeCall("ring:yes"))
    assert await db.get_state("ring_ok") == "1"


async def test_first_site_offers_the_last_two_steps(bot, db, monkeypatch):
    assert (await setup.last_steps())[0].startswith("Ещё два шага")
    await db.set_state("ring_ok", "1")
    text, kb = await setup.last_steps()
    assert text.startswith("Ещё один шаг") and "Сторож" in text
    assert [b.callback_data for row in kb.inline_keyboard for b in row] == ["onb:watchdog"]
    call = FakeCall("onb:watchdog")
    await setup.cb_guide_watchdog(call)                             # answered below, the steps stay
    assert "🛡 Внешний сторож" in call.message.texts[-1]
    await integrations.set_value("self_heartbeat_url", "https://hc-ping.com/abc")
    assert await setup.last_steps() is None
    await integrations.set_value("self_heartbeat_url", None)


async def test_public_url_without_tls_is_a_warning(bot, db, cfg, monkeypatch):
    cfg(on_railway=False, railway_public_domain="", public_base_url="http://203.0.113.5:8080")
    items = _by_key(await _items(monkeypatch))
    assert items["url"].status == "warn" and "без TLS" in items["url"].title
    cfg(public_base_url="https://bot.example.com")
    assert _by_key(await _items(monkeypatch))["url"].status == "ok"
    call = FakeCall("setup:url")
    await setup.cb_guide_url(call)
    text = call.message.texts[-1]
    assert "проброс порта не подходит" in text and "PUBLIC_BASE_URL=https://" in text
