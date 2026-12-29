"""Dead-man switch: silence is counted from the right moment (the last mark
or the job's addition, less the bot's own downtime), a re-added job starts
clean, only known jobs with their own token are marked, and what a bot
sends is checked and shown with its age."""

import json
import re
from datetime import UTC, datetime, timedelta

from aiohttp.test_utils import TestClient, TestServer
from conftest import FakeCall, FakeMessage, FakeState, buttons, peek_notifications

from db.database import get_heartbeats, get_state, get_states_like, set_state
from handlers import heartbeats as hb_screens
from reports import scheduler
from services import heartbeats, notifier, public_urls, secrets, settings
from utils.text import parse_iso_utc
from web.webhook import create_app


async def _client():
    return TestClient(TestServer(create_app()))


async def _marked(db, job: str, ago: timedelta):
    conn = await db.get_db()
    await conn.execute("INSERT INTO heartbeats (job, last_ping) VALUES (?, ?)",
                       (job, (datetime.now(UTC) - ago).strftime("%Y-%m-%d %H:%M:%S")))
    await conn.commit()


async def _bot_down(start: timedelta, end: timedelta):
    """The bot's last downtime: from `start` ago until `end` ago."""
    now = datetime.now(UTC)
    await heartbeats.note_downtime(now - start, now - end)


async def test_a_job_added_today_is_not_silent_since_the_bots_start(bot, db):
    await settings.add_heartbeat_job("nightly-backup", 1440)
    await scheduler.run_heartbeat_watch()
    assert bot.sent == []                                            # not «так и не выходит на связь»
    [job] = await heartbeats.job_states()
    assert job.icon == "⏳"
    # Added long ago and never marked: now it is the job's silence.
    await set_state("hb_added:nightly-backup", (datetime.now(UTC) - timedelta(days=2)).isoformat())
    await scheduler.run_heartbeat_watch()
    assert bot.sent and "так и не выходит на связь" in bot.sent[-1]["text"]


async def test_a_job_from_the_server_variable_counts_from_when_the_bot_first_saw_it(bot, db, cfg):
    cfg(heartbeat_jobs={"env-job": 60})
    await scheduler.run_heartbeat_watch()                            # first sight: added now
    assert bot.sent == []
    added = parse_iso_utc(await get_state("hb_added:env-job"))
    assert added and datetime.now(UTC) - added < timedelta(minutes=1)


async def test_the_bots_own_downtime_is_not_the_jobs_silence(bot, db):
    """CR-1012(б): the bot was down 2.5 h, the hourly job last marked 2 h 50 min
    ago — 20 minutes of silence the bot could hear, not 170."""
    await settings.add_heartbeat_job("hourly-sync", 60)
    await set_state("hb_added:hourly-sync", (datetime.now(UTC) - timedelta(days=5)).isoformat())
    await _marked(db, "hourly-sync", timedelta(minutes=170))
    await _bot_down(timedelta(minutes=160), timedelta(minutes=10))   # back after 2.5 h
    await scheduler.run_heartbeat_watch()
    assert bot.sent == []
    [job] = await heartbeats.job_states()
    assert job.icon == "✅" and "2 ч 50 мин назад" in job.state
    await set_state("bot_down", None)                                # it was running all along
    await scheduler.run_heartbeat_watch()
    assert bot.sent and "молчит" in bot.sent[-1]["text"] and "2 ч 50 мин назад" in bot.sent[-1]["text"]
    [job] = await heartbeats.job_states()
    assert job.icon == "🟠" and job.state == "молчит 2 ч 50 мин"


async def test_a_dead_weekly_job_is_announced_despite_a_redeploy(bot, db):
    """A weekly job silent for 9 days; the bot restarted 2 days ago after a
    2-minute redeploy. Only those 2 minutes are forgiven."""
    await settings.add_heartbeat_job("weekly-report", 10080)
    await set_state("hb_added:weekly-report", (datetime.now(UTC) - timedelta(days=30)).isoformat())
    await _marked(db, "weekly-report", timedelta(days=9))
    await _bot_down(timedelta(days=2, minutes=2), timedelta(days=2))
    [job] = await heartbeats.job_states()
    assert job.icon == "🟠" and job.state == "молчит 9 дн"
    await scheduler.run_heartbeat_watch()
    assert bot.sent and bot.sent[-1]["text"].startswith("🟠 «weekly-report» молчит")
    assert await get_state("hb_alerted:weekly-report")


async def test_a_restart_does_not_forgive_a_job_already_known_to_be_silent(bot, db, monkeypatch):
    """A daily job silent 2 days, alerted. A one-minute redeploy: still 🟠,
    the alert flag stays — nothing is counted from the bot's start."""
    await settings.add_heartbeat_job("nightly-backup", 1440)
    await set_state("hb_added:nightly-backup", (datetime.now(UTC) - timedelta(days=30)).isoformat())
    await _marked(db, "nightly-backup", timedelta(days=2))
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 1 and await get_state("hb_alerted:nightly-backup")
    # The redeploy as the bot records it at startup: last alive 2 min ago, starting now.
    monkeypatch.setattr(scheduler, "_scheduler", None)
    await set_state("alive_at", (datetime.now(UTC) - timedelta(minutes=2)).isoformat())
    await scheduler.catch_up_after_restart()
    down = await heartbeats.last_downtime()
    assert down and timedelta(seconds=110) < down[1] - down[0] < timedelta(seconds=130)
    [job] = await heartbeats.job_states()
    assert job.icon == "🟠" and job.state == "молчит 2 дн"
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 1 and await get_state("hb_alerted:nightly-backup")   # not cleared, not repeated
    # A broken record is ignored, not a crash.
    await set_state("bot_down", json.dumps(["garbage", 5]))
    assert await heartbeats.last_downtime() is None
    await set_state("bot_down", "not json")
    assert await heartbeats.last_downtime() is None


async def test_a_job_added_again_does_not_inherit_the_old_mark(bot, db):
    await settings.add_heartbeat_job("backup", 1440)
    await _marked(db, "backup", timedelta(days=3))
    await set_state("hb_legacy:backup", "1")
    await set_state("hb_alerted:backup", "1")
    await settings.remove_heartbeat_job("backup")
    assert "backup" not in await get_heartbeats()
    assert await get_state("hb_legacy:backup") is None and await get_state("hb_alerted:backup") is None
    await settings.add_heartbeat_job("backup", 1440)
    [job] = await heartbeats.job_states()
    assert job.icon == "⏳"
    await scheduler.run_heartbeat_watch()
    assert bot.sent == []


async def test_only_a_known_job_with_its_own_token_is_marked(bot, db):
    await settings.add_heartbeat_job("backup", 1440)
    await settings.add_heartbeat_job("db-dump", 1440)
    backup = secrets.heartbeat_token("backup")
    async with await _client() as c:
        assert (await c.get(f"/api/heartbeat/{backup}/db-dump")).status == 403      # one leaked line ≠ every job
        assert (await c.head(f"/api/heartbeat/{backup}/backup")).status == 405       # a link preview is not a run
        assert "backup" not in await get_heartbeats()
        assert (await c.get(f"/api/heartbeat/{backup}/backup")).status == 200
        assert "backup" in await get_heartbeats()
        shared = secrets.heartbeat_secret()
        assert (await c.get(f"/api/heartbeat/{shared}/typo-bakup")).status == 404    # cron learns about the typo
        assert "typo-bakup" not in await get_heartbeats()
        assert (await c.get(f"/api/heartbeat/{backup}/typo-bakup")).status == 403    # …but only with a secret
        assert (await c.get(f"/api/heartbeat/{shared}/db-dump")).status == 200       # old address: still works…
        assert "старому адресу" in bot.sent[-1]["text"]                              # …and the owner hears it once
        n = len(bot.sent)
        assert (await c.get(f"/api/heartbeat/{shared}/db-dump")).status == 200
        assert len(bot.sent) == n and await get_state("hb_legacy:db-dump")
        screen = await hb_screens.job_screen("db-dump")
        assert screen and "по старому адресу" in screen[0]
        assert (await c.get(f"/api/heartbeat/{secrets.heartbeat_token('db-dump')}/db-dump")).status == 200
        assert await get_state("hb_legacy:db-dump") is None                         # moved to its own address
        screen = await hb_screens.job_screen("db-dump")
        assert screen and "по старому адресу" not in screen[0]
    # Rotating the secret changes every job's token.
    await secrets.regenerate("heartbeat")
    assert secrets.heartbeat_token("backup") != backup
    async with await _client() as c:
        assert (await c.get(f"/api/heartbeat/{backup}/backup")).status == 403


async def test_links_are_percent_encoded(db, monkeypatch):
    monkeypatch.setattr(settings, "heartbeat_jobs", lambda: {"nightly backup": 1440})
    url = public_urls.heartbeat_url("nightly backup")
    assert url.endswith("/nightly%20backup") and " " not in url
    monkeypatch.setattr(public_urls.integrations, "status_page_slug", lambda: "team/ops")
    assert public_urls.status_page_url().endswith("/status/team%2Fops")
    async with await _client() as c:
        assert (await c.get(url.split("bot.example.test", 1)[1])).status == 200
    assert "nightly backup" in await get_heartbeats()


async def test_a_bad_level_or_link_is_a_400_not_a_500(bot, db):
    await settings.add_heartbeat_job("socialbot", 1440)
    token = secrets.heartbeat_token("socialbot")
    async with await _client() as c:
        for level in ([], {}, ["ok"]):
            r = await c.post(f"/api/heartbeat/{token}/socialbot", json={"items": [{"name": "x", "level": level}]})
            assert r.status == 400 and "level" in await r.text()
        for link in ("https://", "https://a b", "javascript:alert(1)", "https://x\n.test"):
            r = await c.post(f"/api/heartbeat/{token}/socialbot",
                             json={"items": [{"name": "x"}], "open_url": link})
            assert r.status == 400 and "open_url" in await r.text()
    assert heartbeats.link_host("https://t.me/some_bot?start=1") == "t.me"


async def test_old_status_lines_are_not_shown_as_current(db):
    await settings.add_heartbeat_job("socialbot", 1440)
    job = heartbeats.Job("socialbot", "✅", "на связи", 1440, 5)
    old = {"items": [{"name": "Канал", "level": "ok", "text": "12 340"}],
           "at": (datetime.now(UTC) - timedelta(days=3)).isoformat()}
    [(icon, _, text)] = heartbeats.status_items(job, old)
    assert icon == "⚠️" and "устарели" in text and "3 дн назад" in text
    fresh = {**old, "at": datetime.now(UTC).isoformat()}
    assert heartbeats.status_items(job, fresh) == [("✅", "Канал", "12 340")]


async def test_adding_an_existing_name_or_a_bad_interval_changes_nothing(bot, db):
    await settings.add_heartbeat_job("backup", 1440)
    state = FakeState()
    await state.set_state(hb_screens.AddHeartbeatForm.name)
    msg = FakeMessage("backup")
    await hb_screens.msg_hb_name(msg, state)
    assert "уже есть" in msg.texts[-1] and settings.heartbeat_jobs() == {"backup": 1440}
    assert state.state is None and "Открыть её" in buttons(msg.reply_markup)
    await state.set_state(hb_screens.AddHeartbeatForm.name)
    await state.update_data(hb_name="nightly")
    call = FakeCall("hbint:0")
    await hb_screens.cb_hb_interval(call, state)
    assert "Не добавил" in call.answers[-1] and "nightly" not in settings.heartbeat_jobs()
    other = FakeState()                                              # an old interval button, another input open
    await other.set_state("SomeOtherForm:url")
    await hb_screens.cb_hb_interval(FakeCall("hbint:60"), other)
    assert other.state == "SomeOtherForm:url" and "nightly" not in settings.heartbeat_jobs()
    await state.set_state(hb_screens.AddHeartbeatForm.name)
    await state.update_data(hb_name="nightly")
    call = FakeCall("hbint:60")
    await hb_screens.cb_hb_interval(call, state)
    assert call.answers[-1] == "Добавил ✅" and settings.heartbeat_jobs()["nightly"] == 60


async def test_buttons_of_a_removed_job_say_so(bot, db):
    for data in ("hb_bot:ghost", "hb_cron:ghost", "hb_show:ghost", "hb_ask:ghost"):
        call = FakeCall(data)
        await {"hb_bot": hb_screens.cb_hb_bot, "hb_cron": hb_screens.cb_hb_cron,
               "hb_show": hb_screens.cb_hb_show, "hb_ask": hb_screens.cb_hb_ask}[data.split(":")[0]](call)
        assert call.answers[-1] == "Задачи больше нет" and call.message.texts == []
    assert await hb_screens.job_screen("ghost") is None


async def test_without_a_public_address_the_screen_says_the_link_will_not_work(bot, db, cfg):
    cfg(public_base_url="", railway_public_domain="")
    await settings.add_heartbeat_job("backup", 1440)
    call = FakeCall("hb_cron:backup")
    await hb_screens.cb_hb_cron(call)
    assert "нет публичного адреса" in call.message.texts[-1]
    assert "🌍 Как задать адрес" in buttons(call.message.reply_markup)
    call = FakeCall("hb_bot:backup")
    await hb_screens.cb_hb_bot(call)
    assert "нет публичного адреса" in call.message.texts[-1]
    assert await get_state("hb_alerted:backup") is None


ZIMA_RED = {"title": "🖥 Zima", "kind": "server", "heartbeat": False, "items": [
    {"name": "RAID", "level": "ok", "text": "оба диска в строю"},
    {"name": "Time Machine Nastya", "level": "critical", "text": "копии нет 49 дн."},
    {"name": "Диск", "level": "warning", "text": "88 %"}]}


async def test_a_report_with_a_red_line_is_in_touch_and_names_that_line(bot, db):
    """zima-server's health.sh keeps back its mark while its report has a 🔴
    (heartbeat: false). The job is in touch: the verdict is that line, the
    alert rings once with it in the headline, and its end is said with how
    long it lasted. «Молчит» only when no report comes either."""
    await settings.add_heartbeat_job("zima", 60)
    await set_state("hb_added:zima", (datetime.now(UTC) - timedelta(days=10)).isoformat())
    await _marked(db, "zima", timedelta(hours=5))
    token = secrets.heartbeat_token("zima")
    async with await _client() as c:
        assert (await c.post(f"/api/heartbeat/{token}/zima", json=ZIMA_RED)).status == 200
    [job] = await heartbeats.job_states()
    assert (job.icon, job.state, job.reporting) == ("🔴", "Time Machine Nastya: копии нет 49 дн.", True)
    assert job.ago is not None and job.ago < 1                       # in touch by its report
    assert heartbeats.status_items(job, await heartbeats.job_status("zima"))[1][0] == "🔴"   # lines are current
    card, _ = await hb_screens.job_screen("zima")
    assert card.startswith("🤖 zima\n🔴 На связи, но в отчёте 🔴") and "🔴 Time Machine Nastya · копии нет 49 дн." in card
    assert "молчит" not in card

    await scheduler.run_heartbeat_watch()
    [alert] = bot.sent
    lines = alert["text"].split("\n")
    assert lines[0] == "🔴 Zima · Time Machine Nastya: копии нет 49 дн." and not alert["silent"]
    assert "🟠 Диск — 88 %" in alert["text"] and "молчит" not in alert["text"] and "RAID" not in alert["text"]
    assert [b.callback_data for row in alert["reply_markup"].inline_keyboard for b in row] == ["blk:seen:zima"]
    # The next hourly report with the same line, its days counted up: said once.
    async with await _client() as c:
        await c.post(f"/api/heartbeat/{token}/zima", json={**ZIMA_RED, "items": [
            {**i, "text": "копии нет 50 дн."} if i["level"] == "critical" else i for i in ZIMA_RED["items"]]})
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 1
    # The digest names it once — in the report's block, not again in the task's line.
    watch = await scheduler._watch_lines(morning=False, short=True)
    assert [line for line, _ in watch] == ["🖥 Zima:", "🔴 Time Machine Nastya — копии нет 50 дн.", "🟠 Диск — 88 %"]

    # Fixed: health.sh marks again.
    async with await _client() as c:
        assert (await c.post(f"/api/heartbeat/{token}/zima", json={**ZIMA_RED, "heartbeat": True, "items": [
            {"name": "Time Machine Nastya", "level": "ok", "text": "последняя копия сегодня"}]})).status == 200
    await scheduler.run_heartbeat_watch()
    assert bot.sent[-1]["text"].startswith(
        "✅ Zima · Time Machine Nastya: снова не 🔴 — последняя копия сегодня. Было: копии нет 50 дн. — длилось 5 ч")
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 2 and await get_state("hb_report:zima") is None


async def test_a_red_line_that_goes_while_the_mark_stays_late_is_closed_first(bot, db):
    """Its 🔴 fixed, the report still comes without the mark: the 🔴 alert
    gets its «✅ … снова не 🔴» inside the 🟠 about the work, and that 🟠
    its own end when the mark is back."""
    await settings.add_heartbeat_job("zima", 60)
    await set_state("hb_added:zima", (datetime.now(UTC) - timedelta(days=10)).isoformat())
    await _marked(db, "zima", timedelta(hours=5))
    token = secrets.heartbeat_token("zima")
    async with await _client() as c:
        await c.post(f"/api/heartbeat/{token}/zima", json=ZIMA_RED)
    await scheduler.run_heartbeat_watch()
    assert bot.sent[0]["text"].startswith("🔴 Zima · Time Machine Nastya: копии нет 49 дн.")
    async with await _client() as c:
        await c.post(f"/api/heartbeat/{token}/zima", json={**ZIMA_RED, "items": [
            {"name": "Time Machine Nastya", "level": "ok", "text": "последняя копия сегодня"}]})
    [job] = await heartbeats.job_states()
    assert (job.icon, job.reporting) == ("🟠", True)
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 2                                      # one message: the order cannot part
    assert bot.sent[1]["text"].startswith("🟠 «zima» на связи, но работа не завершалась 5 ч")
    assert bot.sent[1]["text"].split("\n")[-1].startswith(
        "✅ Zima · Time Machine Nastya: снова не 🔴 — последняя копия сегодня. Было: копии нет 49 дн.")
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 2
    async with await _client() as c:
        await c.get(f"/api/heartbeat/{token}/zima")
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 2 and bot.over[0].startswith("✅ «zima» снова доводит работу до конца — длилось 5 ч")
    assert await get_state("hb_report:zima") is None


async def test_under_mute_another_red_line_rings_with_the_end_of_the_first(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    await set_state("hb_added:zima", (datetime.now(UTC) - timedelta(days=10)).isoformat())
    await _marked(db, "zima", timedelta(hours=5))
    token = secrets.heartbeat_token("zima")
    async with await _client() as c:
        await c.post(f"/api/heartbeat/{token}/zima", json=ZIMA_RED)
    await scheduler.run_heartbeat_watch()
    await notifier.set_mute(timedelta(hours=1))
    async with await _client() as c:
        await c.post(f"/api/heartbeat/{token}/zima", json={**ZIMA_RED, "items": [
            {"name": "Time Machine Nastya", "level": "ok", "text": "последняя копия сегодня"},
            {"name": "RAID", "level": "critical", "text": "один диск выпал"}]})
    await scheduler.run_heartbeat_watch()
    await notifier.set_mute(None)
    assert len(bot.sent) == 2 and not bot.sent[1]["silent"]
    lines = bot.sent[1]["text"].split("\n")
    assert lines[0] == "🔴 Zima · RAID: один диск выпал"
    assert lines[3].startswith("✅ Zima · Time Machine Nastya: снова не 🔴 — последняя копия сегодня.")
    assert await peek_notifications() == []                     # nothing left to arrive after it
    # The longest reports there can be (& is five characters escaped): the end still arrives whole.
    def amp(red):
        return {"title": "&" * 40, "kind": "server", "heartbeat": False, "items": [
            {"name": "&" * 39 + n, "level": "critical" if n == red else "warning", "text": "&" * 120} for n in "abcde"]}
    async with await _client() as c:
        await c.post(f"/api/heartbeat/{token}/zima", json=amp("a"))
    await scheduler.run_heartbeat_watch()
    async with await _client() as c:
        await c.post(f"/api/heartbeat/{token}/zima", json=amp("b"))
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 4 and bot.sent[3]["text"].endswith("(обрезано)")      # it was cut, and
    assert re.search(r"^✅ (&amp;){40} · (&amp;){39}a: снова не 🔴 — (&amp;){120}\. Было: (&amp;){120} — длилось .+, с .+\.$",
                     bot.sent[3]["text"], re.M)                               # not where the end is


async def test_back_in_touch_says_all_is_well_only_when_the_whole_report_does(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    await _marked(db, "zima", timedelta(hours=3))
    url = f"/api/heartbeat/{secrets.heartbeat_token('zima')}/zima"
    ok = {"name": "RAID", "level": "ok", "text": "оба диска на месте"}
    for n, (items, said) in enumerate((([ok], True), ([ok, {"name": "ИБП", "level": "warning", "text": "света нет"}], False), (None, False)), 1):
        await set_state("hb_alerted:zima", "1")
        async with await _client() as c:
            await (c.post(url, json={"kind": "server", "items": items}) if items else c.get(url))
        assert len(bot.sent) == n and "снова на связи" in bot.sent[-1]["text"]
        assert bot.sent[-1]["text"].endswith(" В отчёте всё в порядке.") is said
    # All green, but the mark is kept back: the work did not finish.
    await set_state("hb_alerted:zima", "1")
    async with await _client() as c:
        await c.post(url, json={"kind": "server", "heartbeat": False, "items": [ok]})
    assert len(bot.sent) == 4 and "снова на связи" in bot.sent[-1]["text"] and "всё в порядке" not in bot.sent[-1]["text"]


async def test_silent_task_is_still_told_to_check_its_cron(bot, db):
    await settings.add_heartbeat_job("backup", 60)
    await set_state("hb_added:backup", (datetime.now(UTC) - timedelta(days=10)).isoformat())
    await _marked(db, "backup", timedelta(hours=3))
    await scheduler.run_heartbeat_watch()
    assert "запускается ли задача" in bot.sent[0]["text"] and "свет" not in bot.sent[0]["text"]


async def test_silent_is_neither_a_mark_nor_a_report_and_a_report_ends_it(bot, db):
    await settings.add_heartbeat_job("zima", 60)
    await set_state("hb_added:zima", (datetime.now(UTC) - timedelta(days=10)).isoformat())
    await _marked(db, "zima", timedelta(hours=5))
    await heartbeats.save_status("zima", heartbeats.parse_status(ZIMA_RED))
    status = json.loads(await get_state("hb_status:zima"))
    await set_state("hb_status:zima", json.dumps(
        {**status, "at": (datetime.now(UTC) - timedelta(hours=3)).isoformat()}, ensure_ascii=False))
    [job] = await heartbeats.job_states()
    assert (job.icon, job.state, job.reporting) == ("🟠", "молчит 3 ч", False)   # since the report, not the mark
    assert heartbeats.status_items(job, status)[0][2] == "молчит — не знаю, что сейчас"
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 1 and "«zima» молчит: последний раз на связи 3 ч назад" in bot.sent[0]["text"]
    # A whole machine is silent, not a cron job: what cannot be told from here is said, not sent to be checked.
    assert heartbeats.digest_line(job)[0].endswith("отсюда не различить")
    assert "свет и интернет" in bot.sent[0]["text"] and "запускается ли задача" not in bot.sent[0]["text"]
    assert "Проверить, есть ли там" not in bot.sent[0]["text"]
    card, _ = await hb_screens.job_screen("zima")
    assert "свет и интернет" in card and "задача не запустилась" not in card
    # A report without the mark is contact: the silence is over, its 🔴 is the news.
    async with await _client() as c:
        await c.post(f"/api/heartbeat/{secrets.heartbeat_token('zima')}/zima", json=ZIMA_RED)
    assert bot.over == ["✅ «zima» снова на связи — без связи было 3 ч."] and len(bot.sent) == 1
    await scheduler.run_heartbeat_watch()
    assert bot.sent[1]["text"].startswith("🔴 Zima · Time Machine Nastya:") and len(bot.sent) == 2
    # Removed and added again: the old 🔴 alert does not keep the new one quiet.
    assert await get_state("hb_report:zima")
    await set_state("alert_msg:silent:zima", json.dumps({"id": 5, "text": "🟠 silent"}))
    await settings.remove_heartbeat_job("zima")
    assert await get_state("hb_report:zima") is None
    assert not [k for k in await get_states_like("alert_msg:") if k.endswith(":zima")]     # nor is its old 🟠 waiting for an end


async def _heard(db, job: str, ago: timedelta, status: dict | None):
    """The last contact: the mark, and the report that came with it."""
    await set_state(f"hb_added:{job}", (datetime.now(UTC) - timedelta(days=30)).isoformat())
    conn = await db.get_db()
    await conn.execute("DELETE FROM heartbeats WHERE job = ?", (job,))
    await _marked(db, job, ago)
    if status:
        await set_state(f"hb_status:{job}", json.dumps({**heartbeats.parse_status(status), "at": (
            datetime.now(UTC) - ago).isoformat()}, ensure_ascii=False))


ZIMA_OK = {"title": "Zima", "kind": "server", "items": [{"name": "RAID", "level": "ok", "text": "оба диска на месте"}]}


async def test_a_machine_is_silent_after_three_hours_a_task_after_its_interval(bot, db):
    """A router that restarts or a provider's night work is no news: an hour
    or two of silence is not said, and nothing says «снова на связи» after it."""
    await settings.add_heartbeat_job("zima", 60)
    await _heard(db, "zima", timedelta(hours=2, minutes=50), ZIMA_OK)
    await scheduler.run_heartbeat_watch()
    [job] = await heartbeats.job_states()
    assert bot.sent == [] and job.icon == "✅" and "2 ч 50 мин назад" in job.state
    assert not heartbeats.outdated(job, await heartbeats.job_status("zima"))
    await _heard(db, "zima", timedelta(hours=3, minutes=5), ZIMA_OK)
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 1 and "«zima» молчит" in bot.sent[0]["text"]
    # An hourly task is no machine: it is late as before.
    await settings.add_heartbeat_job("sync", 60)
    await _heard(db, "sync", timedelta(hours=2), None)
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 2 and "«sync» молчит" in bot.sent[1]["text"]


async def test_a_red_line_of_a_machine_does_not_wait_for_its_silence(bot, db):
    """The mark is an hour and a half old, the report with its 🔴 is fresh: said now."""
    await settings.add_heartbeat_job("zima", 60)
    await _heard(db, "zima", timedelta(minutes=90), ZIMA_OK)
    await heartbeats.save_status("zima", heartbeats.parse_status(ZIMA_RED))
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 1 and bot.sent[0]["text"].startswith("🔴 Zima · Time Machine Nastya:")
    # …and a machine that falls silent after it has not «снова не 🔴».
    status = json.loads(await get_state("hb_status:zima"))
    await _heard(db, "zima", timedelta(hours=4), None)
    await set_state("hb_status:zima", json.dumps({**status, "at": (datetime.now(UTC) - timedelta(hours=2)).isoformat()}))
    await scheduler.run_heartbeat_watch()
    [job] = await heartbeats.job_states()
    assert len(bot.sent) == 1 and job.icon == "🔴"


async def _late_mark_and_report(job: str, status: dict, marked: bool | None, after: float = 30):
    """An hourly mark 75 min 15 s old, and a report 30 s after it: the mark is late, the report is not."""
    now = datetime.now(UTC).replace(microsecond=0)
    await set_state(f"hb_added:{job}", (now - timedelta(days=30)).isoformat())
    await heartbeats.save_status(job, heartbeats.parse_status(status), marked=marked)
    stored = json.loads(await get_state(f"hb_status:{job}"))
    await set_state(f"hb_status:{job}", json.dumps({**stored, "at": (now - timedelta(minutes=75, seconds=15 - after)).isoformat()}))
    return await heartbeats.job_state(job, 60, (now - timedelta(minutes=75, seconds=15)).strftime("%Y-%m-%d %H:%M:%S"), now)


async def test_a_red_report_right_after_a_mark_says_why_the_next_one_is_late(bot, db):
    await settings.add_heartbeat_job("sync", 60)
    red = {"title": "Sync", "items": [{"name": "Disk", "level": "critical", "text": "full"}]}
    fine = {"title": "Sync", "items": [{"name": "Disk", "level": "ok", "text": "ok"}]}
    assert (await _late_mark_and_report("sync", red, marked=False)).icon == "🔴"
    assert (await _late_mark_and_report("sync", red, marked=True)).icon == "✅"       # it came with its mark
    assert (await _late_mark_and_report("sync", red, marked=None)).icon == "✅"       # kept by an older version
    # With no 🔴 half a minute after the mark is the same run, not work that stopped finishing.
    assert (await _late_mark_and_report("sync", fine, marked=False)).icon == "✅"
    # A mark is stored to the second: within that second it is not known which came first, and the mark is taken.
    zima = {**red, "kind": "server"}
    assert (await _late_mark_and_report("sync", zima, marked=False, after=0.2)).icon == "✅"
    assert (await _late_mark_and_report("sync", zima, marked=False, after=1)).icon == "🔴"
    # A mark on time is never overruled by a report.
    now = datetime.now(UTC)
    await heartbeats.save_status("sync", heartbeats.parse_status(red), marked=False)
    assert (await heartbeats.job_state("sync", 60, now.strftime("%Y-%m-%d %H:%M:%S"), now)).icon == "✅"


async def test_a_sender_says_how_long_its_silence_is_nothing(bot, db):
    """A laptop is shut for a weekend: its daily task says 3 days are fine."""
    await settings.add_heartbeat_job("mac-update", 1440)
    report = {"title": "Mac", "items": [{"name": "Homebrew", "level": "ok", "text": "ok"}], "patience": 4320}
    await _heard(db, "mac-update", timedelta(hours=70), report)
    await scheduler.run_heartbeat_watch()
    assert bot.sent == [] and (await heartbeats.job_states())[0].icon == "✅"
    await _heard(db, "mac-update", timedelta(hours=73), report)
    await scheduler.run_heartbeat_watch()
    assert len(bot.sent) == 1 and "«mac-update» молчит" in bot.sent[0]["text"]


def test_patience_is_minutes_up_to_two_weeks():
    ok = {"items": [{"name": "a"}]}
    assert heartbeats.parse_status(ok).get("patience") is None
    assert heartbeats.parse_status({**ok, "patience": 4320})["patience"] == 4320
    for bad in (0, -5, 20161, "3 days", True, 1.5):
        try:
            heartbeats.parse_status({**ok, "patience": bad})
        except heartbeats.StatusError as e:
            assert "patience" in str(e)
        else:
            raise AssertionError(bad)
