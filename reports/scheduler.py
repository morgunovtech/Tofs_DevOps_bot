"""APScheduler jobs: monitors, watchers, reports and self-maintenance.
Every outgoing message goes through services.notifier, which owns the
mute / quiet-hours / pause rules."""

import asyncio
import contextlib
import copy
import functools
import json
import logging
import os
import re
import sqlite3
import time
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

from aiogram.types import FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message
from apscheduler.events import EVENT_JOB_ERROR, EVENT_JOB_EXECUTED, EVENT_JOB_MAX_INSTANCES
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from apscheduler.triggers.interval import IntervalTrigger
from botkit.delivery import Brief

from config import config
from db.database import (
    backup_db,
    clear_incident_alerted,
    get_active_host_urls,
    get_active_incidents,
    get_active_page_urls,
    get_active_site_urls,
    get_all_sites,
    get_heartbeats,
    get_incident,
    get_last_check,
    get_recent_check_statuses,
    get_site,
    get_state,
    get_unalerted_incidents,
    get_uptime_over_days,
    mark_incident_alerted,
    purge_old_rows,
    resolve_incident,
    rollup_old_checks,
    save_incident,
    set_dns_state,
    set_state,
    shareable_copy,
)
from monitors import dns_checker, netcheck, reach, region
from monitors.availability import CONSECUTIVE_FAILURE_THRESHOLD, check_all, check_availability
from monitors.base import CheckResult
from monitors.deep_checker import check_all_deep
from monitors.dns_checker import check_all_dns
from monitors.domain_checker import check_all_domains, domain_groups
from monitors.host_checker import (
    DISK_CRITICAL_PCT,
    HEALTHY_RESET,
    RESTART_BUDGET,
    check_disk,
    watch_containers,
)
from monitors.links_checker import check_all_links
from monitors.mail_checker import MAIL_CHECKS, carriers, check_all_mail
from monitors.second_opinion import repeatable
from monitors.security_checker import SECURITY_CHECKS, check_all_security
from monitors.seo_checker import check_all_seo
from monitors.ssl_checker import check_all_ssl
from monitors.visitor_checker import check_all_visitors
from reports.formatter import (
    digest_incidents,
    format_availability_alert,
    format_compact_status_report,
    format_deep_alert,
    format_dns_change,
    format_domain_alert,
    format_links_report,
    format_mail_alert,
    format_mail_recovery,
    format_reach_alert,
    format_recovery_alert,
    format_security_alert,
    format_security_recovery,
    format_seo_alert,
    format_ssl_alert,
    format_visitors_alert,
    format_visitors_recovery,
    incident_duration_line,
    incident_line,
    problem_site_urls,
)
from reports.weekly import build_weekly_summary
from services import (
    automation,
    billing,
    bing,
    causes,
    cf_audit,
    claude_fix,
    cloudflare,
    crux,
    deadlines,
    findings,
    github,
    gsc,
    health,
    heartbeats,
    humanize,
    index_status,
    integrations,
    lag,
    maintenance,
    notifier,
    outside,
    power,
    published,
    railway,
    register,
    runtime,
    screenshots,
    search_closed,
    servers,
    settings,
    sitestatus,
    todo,
    updates,
    yandex_webmaster,
)
from services.actions import (
    RECHECK,
    alert_actions_keyboard,
    closed_on_purpose_button,
    deep_alert_keyboard,
    deploy_hook_for,
    domain_keyboard,
    explain_keyboard,
    group_keyboard,
    heartbeat_keyboard,
    seo_fix_keyboard,
    without_explain,
)
from services.notifier import Priority
from utils import validate
from utils.clock import day_words, local_tz, now_local, stamp, to_local
from utils.geo import region_words
from utils.i18n import fmt_duration, plural, t
from utils.net import is_private_target
from utils.text import (
    chunks,
    clip,
    esc,
    incident_start,
    parse_iso_utc,
    parse_sqlite_utc,
)
from utils.urls import (
    host_of,
    is_api_check,
    is_http_url,
    is_web_page,
    registrable_domain,
    short_host,
    site_label,
)
from web.status_page import public_label

logger = logging.getLogger(__name__)

_scheduler: AsyncIOScheduler | None = None

SLOW_RESPONSE_STREAK = 3
_slow_streak: dict[int, int] = {}
# «Медленно» closes after SLOW_RESPONSE_STREAK clearly fast answers (below
# this share of the threshold); an answer in between resets both streaks —
# a site around the threshold must not open three incidents an hour.
FAST_AGAIN_SHARE = 0.8
_fast_streak: dict[int, int] = {}
# Sites already told about «down from here, up from outside» — said once per
# episode, forgotten as soon as the site opens from the bot's network again.
_ext_ok_noted: set[int] = set()
_cannot_check_noted: set[int] = set()   # sites already told «не могу проверить» this episode
OUTAGE_REMIND_AFTER = timedelta(hours=1)
OUTAGE_REMIND_EVERY = timedelta(hours=24)
# Per-site schedule (site_id → next due, UTC). The job ticks every minute
# and checks only the sites whose time has come. In-memory on purpose:
# after a restart everything is due immediately — a "check everything on
# boot" sweep.
_next_avail_check: dict[int, datetime] = {}


def _tech_line(text: str | None) -> str:
    return f"\n<i>{esc(humanize.technical(text))}</i>" if text else ""


def reset_site_schedule(site_id: int):
    """Forget the site's next-due time — the next tick re-checks it."""
    _next_avail_check.pop(site_id, None)


def forget_slow_streak(site_id: int):
    """A «медленно» finding closed by hand: count slow answers anew, so a site
    that is still slow is reported again after SLOW_RESPONSE_STREAK checks
    (the streak is compared with ==, it would never come back otherwise)."""
    _slow_streak.pop(site_id, None)
    fast = globals().get("_fast_streak")     # the fast-answer counter, where the module keeps one
    if isinstance(fast, dict):
        fast.pop(site_id, None)


@contextlib.contextmanager
def _isolated(what: str):
    """One site's failure — a malformed stored address, a database error
    inside notifier.send, a keyboard that cannot be built — is logged with
    its traceback and does not cost the sites after it their alerts.
    Cancellation (a BaseException, not an Exception) still goes through."""
    try:
        yield
    except Exception:
        logger.exception("%s failed", what)


DEFAULT_SLOW_MS = 3000


def _interval_min(site: dict) -> int:
    """Minutes between checks of one site, always 1..1440 (the chat's own
    rule, utils.validate): a 0, a negative or an absurd value from an old
    import or a restored DB must not break the tick for every site
    (OverflowError in the date arithmetic)."""
    minutes = validate.int_in(site.get("check_interval_min"), *validate.CHECK_INTERVAL_MIN)
    if minutes is None:
        minutes = validate.int_in(settings.check_interval_minutes(), *validate.CHECK_INTERVAL_MIN)
    return minutes if minutes is not None else 5


def _slow_ms(site: dict) -> int:
    """«Slow» threshold of one site, within utils.validate.SLOW_MS; 0 or
    negative would call every answer slow."""
    ms = validate.int_in(site.get("slow_ms"), *validate.SLOW_MS)
    if ms is None:
        ms = validate.int_in(settings.slow_response_ms(), *validate.SLOW_MS)
    return ms if ms is not None else DEFAULT_SLOW_MS


# ── Availability ─────────────────────────────────────────────────────────────

async def run_availability_checks():
    await _availability_tick()
    health.tick_done()          # only a tick that finished counts: /health and both watchdogs read it


async def _availability_tick():
    now = datetime.now(UTC)
    back_since = await _own_network_back()
    if back_since:
        _next_avail_check.clear()           # the network is back: look at every site in this very tick
    await _remind_long_outage(now)
    sites = await get_all_sites()
    by_url = {s["url"]: s for s in sites}
    for sid in [sid for sid in _next_avail_check if sid not in {s["id"] for s in sites}]:
        del _next_avail_check[sid]
    # 30s tolerance: fire times sit on a minute grid while next_due carries
    # dispatch jitter — a strict comparison would stretch every interval.
    due_cutoff = now + timedelta(seconds=30)
    due = []
    for s in sites:
        if due_cutoff >= _next_avail_check.get(s["id"], now):
            _next_avail_check[s["id"]] = now + _spread_interval(s)
            due.append(s["url"])
    results = await check_all(due, sites=by_url) if due else []
    # The tick only checks; every message goes to the alert worker, so a
    # silent Telegram or a slow deploy hook never holds up the next check.
    # The sites that fell in this tick go to the worker together, and so
    # do the ones that came back: several at once are ONE message
    # (_alert_down, _alert_up), one site is the usual alert.
    kinds = [(r, _tick_kind(r)) for r in results]
    down = [r for r, kind in kinds if kind == "down"]
    if down:
        _enqueue(_alert_down, down, by_url, incident_ids=[r.incident_id for r in down])
    up = [r for r, kind in kinds if kind == "up"]
    if up:
        _enqueue(_alert_up, up)
    for r, kind in kinds:
        site = by_url.get(r.url, {})
        if kind == "flap":
            _enqueue(_note_flapping, r)
        elif kind == "ext":
            _enqueue(_note_local_network_problem, r.url, r.site_id, r.external_ups, r.external_total)
        elif kind == "cannot":
            _enqueue(_note_cannot_check, r.url, r.site_id, r.error)
        if r.ok:
            _cannot_check_noted.discard(r.site_id)
            _enqueue(_site_is_up, r, _slow_ms(site))
    if back_since:
        _enqueue(_report_own_outage, back_since, now, results)


# Sites of one interval used to be checked in the same tick from the first
# tick after a start on: a shared hosting going down was one burst of probes
# and one burst of alerts. The next check after the first one is moved once
# by a fixed share of the interval (never into the tick's 30 s tolerance,
# never below a minute), then every site keeps its own step.
SPREAD_STEP_SEC = 37


def _spread_interval(site: dict) -> timedelta:
    """How long after this tick the site is due again: the full interval,
    minus a share of it that is this site's own — on the first check after
    a start or a reset only (reset_site_schedule, a network that came back)."""
    interval = _interval_min(site)
    if site["id"] in _next_avail_check or interval < 2:
        return timedelta(minutes=interval)
    spread = (site["id"] * SPREAD_STEP_SEC) % ((interval - 1) * 60)
    return timedelta(minutes=interval) - timedelta(seconds=spread)


def _tick_kind(r) -> str | None:
    """What a tick's result is worth saying — the first that applies, in
    the order the alerts were always chosen; None — nothing to say."""
    if r.incident_new:
        return "down"
    if r.flapping:
        return "flap"
    if r.external_ok is True:
        return "ext"
    if r.transient and not r.own_outage:
        return "cannot"
    if r.recovered:
        return "up"
    return None


async def _own_network_back() -> datetime | None:
    """When the bot's own network has just come back: since when it was gone."""
    since = await netcheck.outage_since()
    if since is None or not await netcheck.own_network_ok():
        return None
    await netcheck.end_outage()
    await set_state("net_outage_reminded", None)
    return since


async def _remind_long_outage(now: datetime):
    """A «no network» episode that lasts for hours is more likely canaries a
    firewall blocks than a real outage: said once a day while it lasts."""
    since = await netcheck.outage_since()
    if since is None or now - since < OUTAGE_REMIND_AFTER:
        return
    reminded = parse_iso_utc(await get_state("net_outage_reminded"))
    if reminded and now - reminded < OUTAGE_REMIND_EVERY:
        return
    await set_state("net_outage_reminded", now.isoformat())
    _enqueue(notifier.send,
             t("⚠️ Уже {duration} сервер бота считает, что у него нет сети: "
               "не отвечают адреса из NET_CANARIES. Всё это время сайт без ответа я считаю сбоем своей сети и "
               "тревогу не поднимаю. Если сеть на самом деле есть — впиши в NET_CANARIES адреса, которые сервер "
               "пропускает, или оставь переменную пустой.").format(duration=fmt_duration((now - since).total_seconds() / 60)),
             Priority.NORMAL)


async def _report_own_outage(since: datetime, until: datetime, results: list):
    """ONE message for the whole episode instead of an alert per site."""
    minutes = (until - since).total_seconds() / 60
    lines = [t("⚠️ С {start} до {end} у сервера бота не было сети или не работал DNS: проверить сайты было нельзя, "
               "тревоги о них я не поднимал.").format(start=stamp(since, minutes >= 20 * 60), end=stamp(until, minutes >= 20 * 60))]
    down = [esc(site_label(r.url)) for r in results if not r.ok and not r.transient]
    if down:
        lines.append(t("Сейчас не открываются: {sites}. Если не поднимутся — пришлю обычную тревогу.").format(sites=", ".join(down)))
    elif results:
        lines.append(t("Сейчас всё открывается."))
    await notifier.send("\n".join(lines), Priority.NORMAL)


async def check_own_network_at_start():
    """Once, soon after a start. Canaries that never answer (a firewall that
    lets out only the monitored sites) would make every unanswered check look
    like «no network on the bot's server» — and silence real alerts. When the
    sites answer while the canaries do not, the self-check switches itself off."""
    if not netcheck.enabled() or await netcheck.probe():
        return
    if netcheck.recently_answered():
        netcheck.disable()
        await _say_fail_open()
        return
    await notifier.send(
        t("⚠️ Не проходит проверка сети сервера бота: не отвечают адреса из NET_CANARIES "
          "(по умолчанию 1.1.1.1, 8.8.8.8, 9.9.9.9 и имена DNS-сервисов). Пока так, сайт без ответа я "
          "посчитаю сбоем своей сети и тревогу не подниму. Если сервер за файрволом — впиши в NET_CANARIES "
          "адреса, которые он пропускает, или оставь переменную пустой, чтобы выключить проверку."),
        Priority.NORMAL)


async def _say_fail_open():
    await notifier.send(
        t("⚠️ Адреса из NET_CANARIES не отвечают, а сайты отвечают — похоже, сервер за файрволом. Самопроверку "
          "сети я выключил до перезапуска: сайт без ответа снова считается сбоем сайта. Чтобы она работала, "
          "впиши в NET_CANARIES адреса, которые сервер пропускает."), Priority.NORMAL)


async def _note_cannot_check(url: str, site_id: int, reason: str | None):
    """The check itself cannot run (no ICMP socket, request settings
    rejected): said once per episode — this is not «the site is down»."""
    if site_id in _cannot_check_noted:
        return
    sent = await notifier.send(
        t("⚠️ {label}: не могу проверить — {why}. Тревоги по нему не будет, пока это не исправить.").format(
            label=esc(site_label(url)), why=esc(reason or t("неизвестная причина"))), Priority.NORMAL, site_id=site_id)
    if sent:
        _cannot_check_noted.add(site_id)
        await todo.remember([(f"site:{site_id}:blind", "⚠️")])


# ── Alert delivery: at least once ────────────────────────────────────────────
#
# A check writes its incident BEFORE the alert goes out. An exception, a
# stopped job or a killed process in between used to lose the alert for
# good: the next check sees the incident as old. incidents.alerted_at is set
# only once the alert went out; deliver_missed_alerts() sends what is owed.
# A pause or a maintenance window holds the full alert in bot_state (held:…,
# services.notifier.release_held says it after) — the re-send leaves those alone.

MISSED_ALERT_MIN = 2            # a fresh incident gets this long to be alerted by its own job
# Telegram refused the alert for good (the owner blocked the bot, no admin
# chat yet, a text it will never take): the incident stays owed, but the
# next try waits this long — a refusal every minute would only fill the log.
REFUSED_RETRY_SEC = 30 * 60
_in_flight: set[int] = set()    # incidents whose alert is queued or being sent right now
_busy: Counter[str] = Counter()  # check types whose job is running: it alerts on its own incidents
_sent_unrecorded: set[int] = set()  # alert went out, but the DB refused the mark (no re-send storm)
_refused: dict[int, float] = {}  # incident → monotonic time Telegram last refused its alert
_queue: asyncio.Queue | None = None
_worker: asyncio.Task | None = None


def _enqueue(fn, *args, incident_id: int | None = None, incident_ids: list[int] | None = None):
    """Run fn(*args) in the alert worker: one at a time, in order, never
    inside the tick. incident_id / incident_ids — the incidents the item
    alerts on: deliver_missed_alerts leaves them to it while it waits."""
    global _queue, _worker
    loop = asyncio.get_running_loop()
    if _worker is None or _worker.done() or _worker.get_loop() is not loop:
        _queue = asyncio.Queue()
        _worker = loop.create_task(_work(_queue), name="alert-worker")
    ids = [i for i in [incident_id, *(incident_ids or [])] if i is not None]
    _in_flight.update(ids)
    _queue.put_nowait((fn, args, ids))


async def _work(queue: asyncio.Queue):
    while True:
        fn, args, ids = await queue.get()
        try:
            await fn(*args)
        except Exception:
            logger.exception("Alert worker: %s failed", fn.__name__)
        finally:
            _in_flight.difference_update(ids)
            queue.task_done()


async def drain_alert_worker():
    """Wait until everything queued for the alert worker is done (tests, shutdown)."""
    if _queue is not None and _worker is not None and not _worker.done():
        await _queue.join()


def cancel_alert_worker():
    """Shutdown: the worker waits for work forever — it is not a task to wait for."""
    if _worker is not None and not _worker.done():
        _worker.cancel()


_running: set[str] = set()


def _once(name: str, *, mark: bool = False):
    """One copy of a job at a time, whichever id started it — the cron run,
    its «soon» twin, a re-check or a catch-up: APScheduler's max_instances
    counts per id, and two ids of one check used to run it twice in
    parallel. mark=True: a daily job — when it last finished goes to
    bot_state, and the start catches up a run that a restart or a clock step
    skipped (catch_up_missed). A set, not an asyncio.Lock: a lock binds to
    one event loop, and the tests start a new loop per test."""
    def wrap(fn):
        @functools.wraps(fn)
        async def run(*args, **kwargs):
            if name in _running:
                logger.info("%s is already running — this start is skipped", name)
                return None
            _running.add(name)
            try:
                result = await fn(*args, **kwargs)
            finally:
                _running.discard(name)
            if mark:
                # The job is done; a mark the database refuses (a full disk)
                # must not turn a delivered report into «сломалась».
                try:
                    await set_state(f"last_run:{name}", datetime.now(UTC).isoformat())
                except sqlite3.OperationalError as e:
                    health.db_write_failed(e)
                    logger.warning("Could not mark the run of %s: %s", name, e)
            return result
        return run
    return wrap


def _alerts_on(*check_types: str):
    """For a job that opens incidents and alerts on them itself: while it
    runs, deliver_missed_alerts() leaves those incidents to it."""
    def wrap(fn):
        @functools.wraps(fn)
        async def run(*args, **kwargs):
            _busy.update(check_types)
            try:
                return await fn(*args, **kwargs)
            finally:
                _busy.subtract(check_types)
        return run
    return wrap


async def _alert_once(incident_id: int | None, site_id: int, text: str, priority: Priority, kb,
                      *, always_ring: bool = False, to_helpers: bool = False,
                      helper_text: str | None = None) -> Message | bool | None:
    """Send an incident's alert and record that it went out. None — the site
    is paused or inside a maintenance window: the full alert is held by the
    notifier (held:<id>) and said once the pause is over; the incident stays
    owed until then. to_helpers is the caller's call and only «сайт лёг»
    makes it: security, SSL, NS and the rest never reach a helper."""
    if incident_id is not None:
        _in_flight.add(incident_id)
    try:
        if incident_id is not None:
            await _record_alert(incident_id, False)
        paused, about = await maintenance.is_paused(site_id), None
        if incident_id is not None:
            with _isolated("What the alert is about"):      # as the text has it: a check may come while it is being sent
                about = await findings.about(incident_id)
        sent = await notifier.send(text, priority, site_id=site_id, reply_markup=kb, always_ring=always_ring,
                                   to_helpers=to_helpers, helper_text=helper_text, announces=incident_id)
        if paused:
            if incident_id is not None:
                with _isolated("What the held alert is about"):
                    await notifier.note_held(incident_id, about)
            return None
        if incident_id is not None:
            # Only a message that is out (delivered, queued or in the outbox)
            # settles the debt: send() answers False when nothing of the kind
            # happened — no admin yet, the bot blocked, a text Telegram will
            # never take — and the incident stays for deliver_missed_alerts.
            if sent:
                await _record_alert(incident_id, True, about)
                _refused.pop(incident_id, None)
            else:
                _refused[incident_id] = time.monotonic()
        return sent
    finally:
        if incident_id is not None:
            _in_flight.discard(incident_id)


async def _record_alert(incident_id: int, alerted: bool, about: tuple[str, str] | None = None):
    """The mark must never cost the alert itself: a DB that refuses writes
    is logged, and a sent alert is remembered in memory instead."""
    try:
        await (mark_incident_alerted if alerted else clear_incident_alerted)(incident_id)
        _sent_unrecorded.discard(incident_id)
    except Exception as e:
        logger.warning("Could not record the alert of incident %s: %s", incident_id, e)
        if alerted:
            _sent_unrecorded.add(incident_id)
        return
    if alerted:
        with _isolated("What the alert was about"):
            await (todo.remember([about]) if about else findings.alerted(incident_id))


def _missed_alert_text(inc: dict, label: str | None = None) -> str:
    since = parse_sqlite_utc(inc.get("created_at"))
    when = t(" с {time}").format(time=stamp(since)) if since else ""
    return (f"{humanize.level_icon(inc['severity'])} {esc(incident_line(inc, label))}\n"
            + t("⏳ Тревога об этом не ушла вовремя — проблема открыта{when}. Проверки продолжаются.").format(when=when))


def helper_label(url: str, method: str | None = None, *, api: bool = False) -> str:
    """How a helper's copy names a site: what the status page would show
    (the host, «· API» for an API check — never the path, a token may live
    there); a tcp/ping monitor or an internal address is not named at all —
    a helper is an outsider, the owner's network map is not for him. api —
    the check is known to be an API one (AvailabilityResult.api) when the
    method is not at hand."""
    label = public_label(url, method)
    if label is None:
        return t("Один из сайтов") if is_http_url(url) else t("Один из серверов")
    return f"{label} · API" if api and not label.endswith(" · API") else label


async def deliver_missed_alerts():
    """Every minute: alerts still owed — their sending failed or was cut
    off (an exception, a stop, a crash), or the site was paused. A short
    line per incident, marked as late."""
    for inc in await get_unalerted_incidents(MISSED_ALERT_MIN):
        if inc["id"] in _in_flight or inc["id"] in _sent_unrecorded or _busy[inc["check_type"]] > 0:
            continue
        if time.monotonic() - _refused.get(inc["id"], -REFUSED_RETRY_SEC) < REFUSED_RETRY_SEC:
            continue        # Telegram refused it a moment ago: the next try waits REFUSED_RETRY_SEC
        if await get_state(f"{notifier.HELD}{inc['id']}"):
            continue        # the full alert waits for the end of the pause: release_held says it
        try:
            if inc["check_type"] == "seo" and inc["severity"] != "critical":
                await _record_alert(inc["id"], True)   # 🟠 search findings are never alerted (format_seo_alert)
                continue
            availability = inc["check_type"] == "availability"
            kb = (alert_actions_keyboard(inc["url"], inc["site_id"], inc["id"],
                                         hosting=await get_state(f"hosting:{inc['site_id']}"),
                                         api=is_api_check(inc["url"], inc.get("http_method")))
                  if availability else explain_keyboard(inc["id"]))
            text = _missed_alert_text(inc)
            helper_text = (_missed_alert_text(inc, helper_label(inc["url"], inc.get("http_method")))
                           if availability else None)
            sent = await _alert_once(inc["id"], inc["site_id"], text, notifier.priority_for(inc["severity"]), kb,
                                     always_ring=availability, to_helpers=availability, helper_text=helper_text)
            if availability:
                await _remember_alert(inc["id"], sent, text)
            if availability and sent is not None:
                _after_availability_alert(inc["url"], inc["site_id"], inc["id"],
                                          getattr(sent, "message_id", None), text, kb)
        except Exception:
            logger.exception("Re-sending the alert of incident %s failed", inc["id"])


async def _send_availability_alert(r, site: dict):
    # Since when: the first failed check of the series (the incident's
    # started_at). No row while the database refuses writes — no «с ЧЧ:ММ»;
    # the alert itself must never wait for that detail.
    since = None
    if r.incident_id:
        try:
            since = incident_start(await get_incident(r.incident_id))
        except sqlite3.OperationalError as e:
            logger.warning("Alert of incident %s goes without its start: %s", r.incident_id, e)
    dials = dict(threshold=site.get("fail_threshold") or CONSECUTIVE_FAILURE_THRESHOLD,
                 interval_min=_interval_min(site), since=since)
    second = integrations.second_opinion_enabled() and repeatable(site)
    # The owner's text only: what changed on Cloudflare is not the helpers' business.
    msg = format_availability_alert(r, second, **dials, nearby=await causes.likely(r.url, since))
    kb = alert_actions_keyboard(r.url, r.site_id, r.incident_id, hosting=r.hosting, api=r.api)
    # The helpers' copy names the site the public way: no path (a token may
    # live there), no port, no internal address.
    sent = await _alert_once(r.incident_id, r.site_id, msg, Priority.CRITICAL, kb, always_ring=True,
                             to_helpers=True, helper_text=format_availability_alert(
                                 r, second, label=helper_label(r.url, site.get("http_method")), **dials))
    await _remember_alert(r.incident_id, sent, msg)
    if sent is not None:
        _after_availability_alert(r.url, r.site_id, r.incident_id, getattr(sent, "message_id", None), msg, kb)


async def _send_recovery(r):
    # Rings by default; with «будить только когда сайт лёг» only the fall
    # does; after a flap — silently, it was said in the hourly 🟠.
    text = format_recovery_alert(r, nearby=await causes.near(r.url, incident_start(r.resolved_incident)))
    # The helpers' copy: the public name of the site, and nothing about the
    # owner's pause — that silence was his.
    helper_text = format_recovery_alert(r, label=helper_label(r.url, api=r.api))
    inc_id = (r.resolved_incident or {}).get("id")
    if inc_id and await notifier.announced_at(inc_id) and await maintenance.paused_until(r.site_id):
        # «🔧 Я чиню» promised «напишу, когда поднимется»: the fix ends the silence.
        # A pause set before an unannounced fall stays — send() drops the ✅ then.
        await maintenance.pause_site(r.site_id, None)
        text += "\n\n" + t("🔧 Тишину снял — снова пишу обо всём.")
    flapped = inc_id is not None and await _flapped_recently(inc_id, datetime.now(UTC))
    await notifier.send(text, Priority.NORMAL if flapped else Priority.CRITICAL, site_id=r.site_id,
                        resolves=inc_id, to_helpers=True, helper_text=helper_text)


# ── Several sites at once: one message ───────────────────────────────────────
#
# This many sites going down (or coming back, or still down at an escalation)
# at the same time are said in ONE message: Telegram slows a chat down after
# a short burst (429), and the alerts of the last sites, the helpers' copies
# and the re-check edits are what gets lost. Usually it is one cause anyway.
GROUP_FROM = 3
# The checks of one interval are spread over its minutes, so one outage
# reaches its sites over several ticks: a group message sent less than this
# ago takes the sites that fall after it — by an edit, without a new ring.
GROUP_WINDOW_MIN = 10
GROUP_OPEN = "alert_group:open"         # the open «не открываются сразу N» message
GROUP_UP = "alert_group:up"             # the open «снова открываются N» message
GROUP_UP_SAID = "alert_group:up_said"   # ✅ said one by one lately: the next ones may join them


async def _group_state(key: str) -> dict:
    try:
        value = json.loads(await get_state(key) or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _within_window(group: dict, now: datetime) -> bool:
    at = parse_iso_utc(group.get("at")) if group else None
    return bool(at) and now - at < timedelta(minutes=GROUP_WINDOW_MIN)


async def _not_paused(results: list) -> list:
    """A group message has no single site_id for notifier to hold it by:
    a site on «🔧 Я чиню» or in planned work is left out and goes on its
    own — its alert is held the usual way (_alert_once) and said when the
    silence ends, its ✅ passes the pause by notifier's rule."""
    return [r for r in results if not await maintenance.is_paused(r.site_id)]


def _sites_n(n: int) -> str:
    return f"{n} {plural(n, 'сайт', 'сайта', 'сайтов')}"


def _down_cause(inc: dict) -> str:
    message = inc.get("message") or ""
    if message.startswith("Bad content: "):
        return t("открывается, но на странице не то")
    return humanize.describe_error(message.removeprefix("Site down: "))


async def _alert_down(results: list, by_url: dict):
    """New «сайт лёг» of a tick: one by one while they are few; one message
    for an outage of several sites, which then takes the sites falling
    within GROUP_WINDOW_MIN after it. A paused site always goes on its own:
    its alert is held until the silence ends."""
    now = datetime.now(UTC)
    for r in results:
        # One problem, not two: a site that is down is not also «медленно» —
        # whether it is said on its own or in a group message.
        forget_slow_streak(r.site_id)
        try:
            await resolve_incident(r.site_id, "performance")
        except sqlite3.OperationalError as e:
            logger.warning("Could not close the «медленно» of site %s: %s", r.site_id, e)
    fresh = await _not_paused(results)
    for r in results:
        if r not in fresh:
            await _alert_one_down(r, by_url)
    if not fresh:
        return
    group = await _group_state(GROUP_OPEN)
    if _within_window(group, now):
        if not await _group_down(list(group.get("ids", [])), fresh, group):
            for r in fresh:         # the edit did not go through: the usual way
                await _alert_one_down(r, by_url)
        return
    # Sites said one by one a few minutes ago belong to the same outage
    # (those of a group message whose window is over are not listed again;
    # an alert still owed or held is deliver_missed_alerts' and the pause's).
    skip = set(group.get("ids", [])) | {r.incident_id for r in fresh}
    earlier = sorted([inc["id"] for inc in await get_active_incidents()
                      if inc["check_type"] == "availability" and inc["id"] not in skip and inc.get("alerted_at")
                      and now - (parse_sqlite_utc(inc["created_at"]) or now) < timedelta(minutes=GROUP_WINDOW_MIN)
                      and not await maintenance.is_paused(inc["site_id"])])
    if len(fresh) + len(earlier) >= GROUP_FROM and await _group_down(earlier, fresh, None):
        return
    for r in fresh:
        await _alert_one_down(r, by_url)


async def _alert_one_down(r, by_url: dict):
    with _isolated(f"Alert worker: down alert of {site_label(r.url)}"):
        await _send_availability_alert(r, by_url.get(r.url, {}))


def _group_down_texts(down: list[dict], redeploys: list[str]) -> tuple[str, str]:
    """The owner's text and the helpers' copy: the same lines with the
    public names of the sites, and nothing about the deploy hooks."""
    def body(label) -> str:
        lines = []
        for inc in down:
            since = incident_start(inc)
            when = t(", с {time}").format(time=to_local(since).strftime("%H:%M")) if since else ""
            lines.append(f"• {esc(label(inc))} — {esc(_down_cause(inc))}{when}")
        return (t("🔴 Не открываются сразу {sites} — похоже на общий сбой хостинга или сети:").format(sites=_sites_n(len(down)))
                + "\n" + "\n".join(lines) + "\n" + t("Продолжаю проверять и напишу, когда поднимутся."))
    text = body(lambda inc: site_label(inc["url"]))
    if redeploys:
        text += "\n\n" + "\n".join(redeploys)
    return clip(text), clip(body(lambda inc: helper_label(inc["url"], inc.get("http_method"))))


async def _group_down(known: list[int], fresh: list, group: dict | None) -> bool:
    """Send (group=None) or update by an edit the message about an outage
    of several sites, mark every incident of it as alerted and remember it
    as the open group of this outage. False — nothing went out."""
    ids = known + [r.incident_id for r in fresh]
    by_id = {inc["id"]: inc for inc in await get_active_incidents()}
    down = [by_id[i] for i in ids if i in by_id]
    if not down:
        return False
    redeploys = [line for line in group.get("redeploys", []) if isinstance(line, str)] if group else []
    text, helper_text = _group_down_texts(down, redeploys)
    # The server of some of them was due for payment: the owner's text says
    # so — in every version of it, the rebuild with the hooks' lines too.
    unpaid = set()
    with _isolated("Alert worker: payment of the servers of a group"):
        unpaid = {await billing.unpaid_line(inc["url"], incident_start(inc)) for inc in down} - {None}
    paid_tail = "\n\n" + "\n".join(sorted(unpaid)) if unpaid else ""
    text = clip(text + paid_tail)
    gid = group["gid"] if group else ids[0]
    kb = group_keyboard(gid)
    if group:
        if not await notifier.edit(group["message_id"], text, reply_markup=kb):
            return False
        message_id, at = group["message_id"], group["at"]
        # An edit has no copy for the helpers: they hear about the sites
        # that joined the same way they heard of the first ones — the whole
        # list as it stands, silently (the owner's phone did not ring either).
        if fresh:
            await notifier.tell_helpers(helper_text, ring=False)
    else:
        sent = await notifier.send(text, Priority.CRITICAL, reply_markup=kb, always_ring=True,
                                   to_helpers=True, helper_text=helper_text)
        if not sent:
            return False
        message_id, at = getattr(sent, "message_id", None), datetime.now(UTC).isoformat()
    # Said — every incident of the group at once: deliver_missed_alerts
    # would otherwise re-send them one by one, and the mark is also «о
    # падении сказано», which lets the ✅ through a «🔧» pause later.
    for r in fresh:
        await _record_alert(r.incident_id, True)
    await set_state(f"alert_group:{gid}", json.dumps(ids))
    # The deploy hooks: whether to fire one is services.automation's call
    # (the «🚀» switch, the pause, the hook's budget), site by site.
    new_lines = []
    for r in fresh:
        if deploy_hook_for(r.url):
            with _isolated(f"Alert worker: rebuild of {site_label(r.url)}"):
                line = await automation.auto_redeploy(r.url, r.site_id, r.incident_id)
                if line:
                    new_lines.append(f"🤖 {esc(site_label(r.url))}: {line.removeprefix('🤖 ')}")
    if message_id is None:
        # Queued or kept in the outbox: there is no message to edit later —
        # the sites falling next come the usual way, the hooks' results apart.
        for line in new_lines:
            await notifier.send(line, Priority.NORMAL)
        return True
    if new_lines:
        redeploys += new_lines
        text = clip(_group_down_texts(down, redeploys)[0] + paid_tail)
        await notifier.edit(message_id, text, reply_markup=kb)
    await set_state(GROUP_OPEN, json.dumps(
        {"gid": gid, "message_id": message_id, "at": at, "ids": ids, "redeploys": redeploys}))
    _schedule_group_followups([inc["url"] for inc in down], message_id, text, kb)
    return True


def _up_line(r, label: str | None = None) -> str:
    inc = r.resolved_incident or {}
    duration = incident_duration_line(inc)
    was = t("было не так") if (inc.get("message") or "").startswith("Bad content: ") else t("лежал")
    return f"• {esc(label or site_label(r.url))}" + (f" — {was} {duration}" if duration else "")


def _up_text(lines: list[str]) -> str:
    return clip(t("✅ Снова открываются {sites}:").format(sites=_sites_n(len(lines))) + "\n" + "\n".join(lines)
                + "\n" + t("Ничего делать не нужно."))


async def _recover_one(r):
    with _isolated(f"Alert worker: recovery message of {site_label(r.url)}"):
        await _send_recovery(r)


async def _alert_up(results: list):
    """«Снова открывается» (_say_up), then the single alerts and reminders
    of every incident that is over are settled: they say «✅ Поднялся» and
    lose their «🔧» (_settle_alerts). A group message is edited by _say_up
    itself and is not touched here."""
    await _say_up(results)
    for r in results:
        with _isolated(f"Settling the alerts of {site_label(r.url)}"):
            await _settle_alerts(r.resolved_incident)


async def _say_up(results: list):
    """One by one while they are few; one message when several come back,
    which then takes the sites coming back within GROUP_WINDOW_MIN after
    it. A paused site goes on its own: whether its ✅ passes the pause is
    notifier's rule (the fall was announced), and the «🔧» pause it ends is
    lifted there (_send_recovery)."""
    now = datetime.now(UTC)
    fresh = await _not_paused(results)
    for r in results:
        if r not in fresh:
            await _recover_one(r)
    if not fresh:
        return
    lines = [_up_line(r) for r in fresh]
    helper_lines = [_up_line(r, helper_label(r.url, api=r.api)) for r in fresh]
    group = await _group_state(GROUP_UP)
    if _within_window(group, now):
        all_lines = [line for line in group.get("lines", []) if isinstance(line, str)] + lines
        # The helpers' lines of the message so far (a message from before
        # this version kept the owner's lines only: those stand in).
        all_helper = ([line for line in group.get("helper", group.get("lines", [])) if isinstance(line, str)]
                      + helper_lines)
        if await notifier.edit(group["message_id"], _up_text(all_lines)):
            await set_state(GROUP_UP, json.dumps({**group, "lines": all_lines, "helper": all_helper}))
            await notifier.tell_helpers(_up_text(all_helper), ring=False)   # an edit has no copy of its own
            return
    # Sites said to be back one by one a few minutes ago: the same outage.
    window = timedelta(minutes=GROUP_WINDOW_MIN)
    said = [e for e in (await _group_state(GROUP_UP_SAID)).get("said", [])
            if isinstance(e, dict) and (at := parse_iso_utc(e.get("at"))) and now - at < window]
    if len(said) + len(fresh) < GROUP_FROM:
        for r in fresh:
            await _recover_one(r)
        said += [{"at": now.isoformat(), "line": line, "helper": helper}
                 for line, helper in zip(lines, helper_lines, strict=True)]
        await set_state(GROUP_UP_SAID, json.dumps({"said": said}))
        return
    all_lines = [str(e.get("line", "")) for e in said] + lines
    all_helper = [str(e.get("helper") or e.get("line", "")) for e in said] + helper_lines
    # After a flap the ✅ goes without a ring (it was said in the hourly 🟠):
    # the group rings when any of its sites earned a ring.
    ring = False
    for r in fresh:
        inc_id = (r.resolved_incident or {}).get("id")
        if not (inc_id and await _flapped_recently(inc_id, now)):
            ring = True
    sent = await notifier.send(_up_text(all_lines), Priority.CRITICAL if ring else Priority.NORMAL,
                               to_helpers=True, helper_text=_up_text(all_helper))
    if not sent:
        return
    await set_state(GROUP_UP_SAID, None)
    message_id = getattr(sent, "message_id", None)
    if message_id is not None:
        await set_state(GROUP_UP, json.dumps({"message_id": message_id, "at": now.isoformat(),
                                              "lines": all_lines, "helper": all_helper}))


FLAP_WINDOW = timedelta(hours=1)


async def _flap_times(incident_id: int) -> list[str]:
    """When the incident was reopened (ISO, oldest first) — flap:<id>."""
    try:
        times = json.loads(await get_state(f"flap:{incident_id}") or "[]")
    except ValueError:
        return []
    return [t for t in times if isinstance(t, str)] if isinstance(times, list) else []


async def _flapped_recently(incident_id: int, now: datetime) -> bool:
    """The incident is flapping: it was reopened less than an hour ago. One
    reopen followed by hours of solid downtime is not a flap any more — the
    escalation and the ringing ✅ come back."""
    times = await _flap_times(incident_id)
    last = parse_iso_utc(times[-1]) if times else None
    return bool(last) and now - last < FLAP_WINDOW


async def _note_flapping(r):
    """The incident closed minutes ago was reopened: no ring, no rebuild —
    one 🟠 an hour with how often it fell."""
    now = datetime.now(UTC)
    key = f"flap:{r.incident_id}"
    times = [t for t in await _flap_times(r.incident_id)
             if (p := parse_iso_utc(t)) and now - p < FLAP_WINDOW] + [now.isoformat()]
    await set_state(key, json.dumps(times))
    noted = parse_iso_utc(await get_state(f"flap_noted:{r.incident_id}"))
    if noted and now - noted < FLAP_WINDOW:
        return
    n = len(times) + 1          # the first fall opened the incident itself
    sent = await notifier.send(
        t("🟠 {label} мигает: {n} {falls} за час, последнее в {time}. На каждое не звоню; когда успокоится — напишу.").format(
            label=esc(site_label(r.url)), n=n, falls=plural(n, "падение", "падения", "падений"), time=to_local(now).strftime("%H:%M")),
        Priority.NORMAL, site_id=r.site_id, reply_markup=explain_keyboard(r.incident_id, _recheck_button(r.site_id)),
        asks=False)
    if sent:
        await set_state(f"flap_noted:{r.incident_id}", now.isoformat())


async def _site_is_up(r, slow_ms: int):
    if r.site_id in _ext_ok_noted:
        _ext_ok_noted.discard(r.site_id)
        await notifier.send(t("✅ {label} снова открывается и с моего сервера.").format(label=esc(site_label(r.url))),
                            Priority.NORMAL, site_id=r.site_id, closes=f"ext:{r.site_id}")
    await _track_slow(r, slow_ms)


def _after_availability_alert(url: str, site_id: int, incident_id: int | None, message_id: int | None,
                              text: str, kb):
    """Once the alert is out: the deploy hook — whether to fire it is
    services.automation's call (the «🚀» switch, the pause, the hook's
    budget); it reports into the same message — and the 2- and 5-minute
    re-checks."""
    if deploy_hook_for(url):
        _enqueue(_redeploy_after_alert, url, site_id, incident_id, message_id, text, kb)
    elif message_id is not None:
        _schedule_followups(url, site_id, message_id, text, kb)


async def _redeploy_after_alert(url: str, site_id: int, incident_id: int | None, message_id: int | None,
                                text: str, kb):
    line = await automation.auto_redeploy(url, site_id, incident_id)
    if line is None:            # switched off: nothing to say, only the re-checks
        if message_id is not None:
            _schedule_followups(url, site_id, message_id, text, kb)
        return
    if message_id is None:      # the alert sits in the outbox or the quiet queue — say it separately
        await notifier.send(f"{esc(site_label(url))}: {line}", Priority.NORMAL, site_id=site_id)
        return
    text = clip(f"{text}\n\n{line}")
    await notifier.edit(message_id, text, reply_markup=kb)
    _schedule_followups(url, site_id, message_id, text, kb)


FOLLOWUP_MINUTES = (2, 5)
ALERT_MSGS = "alert_msgs:"      # <incident id> → [[message_id, text], …] of its single alerts and reminders
REMEMBERED_ALERTS = 5


def _known_alerts(raw: str | None) -> list[tuple[int, str]]:
    try:
        items = json.loads(raw or "[]")
    except ValueError:
        return []
    return [(int(m), str(t)) for m, t in items if isinstance(m, int) and isinstance(t, str)] \
        if isinstance(items, list) else []


async def _remember_alert(incident_id: int | None, sent, text: str):
    """The message of a single alert or reminder, to settle after the ✅
    (ALERT_MSGS, the last REMEMBERED_ALERTS). True — queued or kept for a
    retry: nothing to edit. A group message is _alert_up's to edit and is
    never remembered here."""
    message_id = getattr(sent, "message_id", None)
    if not incident_id or not message_id:
        return
    key = f"{ALERT_MSGS}{incident_id}"
    try:
        known = _known_alerts(await get_state(key))
        await set_state(key, json.dumps([*known, [message_id, text]][-REMEMBERED_ALERTS:]))
    except sqlite3.OperationalError as e:
        logger.warning("Could not remember the alert of incident %s: %s", incident_id, e)


async def _settle_alerts(incident: dict | None):
    """After the ✅ the alert and the reminders of the incident say
    «✅ Поднялся» and keep only «ℹ️ Что делать»: «🔧» on an old alert would
    pause a working site for an hour. The 2- and 5-minute re-checks of
    those messages are cancelled."""
    if not incident:
        return
    key = f"{ALERT_MSGS}{incident['id']}"
    known = _known_alerts(await get_state(key))
    if not known:
        return
    duration = incident_duration_line(incident)
    when = f"{now_local():%H:%M}"
    if (incident.get("message") or "").startswith("Bad content: "):
        head = t("✅ Снова как надо в {time}").format(time=when) + (t(", было не так {duration}").format(duration=duration) if duration else "")
    else:
        head = t("✅ Поднялся в {time}").format(time=when) + (t(", лежал {duration}").format(duration=duration) if duration else "")
    for message_id, text in known:
        if _scheduler is not None:
            for minutes in FOLLOWUP_MINUTES:
                job = _scheduler.get_job(f"followup:{message_id}:{minutes}")
                if job:
                    job.remove()
        await notifier.edit(message_id, clip(f"{head}. " + t("Было:") + f"\n{text}"), reply_markup=explain_keyboard(incident["id"]))
    await set_state(key, None)


def _schedule_followups(url: str, site_id: int, message_id: int, text: str, kb):
    """Re-check 2 and 5 minutes after an alert and append the verdict to the
    same message — the person should not have to press «Проверить»."""
    if _scheduler is None:
        return
    for minutes in FOLLOWUP_MINUTES:
        _scheduler.add_job(_followup, "date",
                           run_date=datetime.now(UTC) + timedelta(minutes=minutes),
                           args=[url, site_id, message_id, text, kb, minutes],
                           id=f"followup:{message_id}:{minutes}", replace_existing=True)


async def _site_still_watched(site_id: int) -> bool:
    """A follow-up edits an alert minutes later; the site may be gone by then."""
    site = await get_site(site_id)
    return bool(site and site["active"])


async def _followup(url: str, site_id: int, message_id: int, text: str, kb, minutes: int):
    if not await _site_still_watched(site_id):
        return
    r = await check_availability(url, manage=False)
    if r.ok:
        line = "\n\n" + t("🔁 Через {minutes} мин: уже открывается. Подтвержу отдельным сообщением.").format(minutes=minutes)
        for other in FOLLOWUP_MINUTES:
            if other > minutes and _scheduler is not None:
                job = _scheduler.get_job(f"followup:{message_id}:{other}")
                if job:
                    job.remove()
    elif r.transient:
        line = "\n\n" + t("🔁 Через {minutes} мин: проверить не смог — {why}.").format(minutes=minutes, why=esc(r.error))
    else:
        line = "\n\n" + t("🔁 Через {minutes} мин: всё ещё не открывается ({why}).").format(
            minutes=minutes, why=esc(humanize.describe_error(r.error)))
    await notifier.edit(message_id, clip(text + line), reply_markup=kb)


def _schedule_group_followups(urls: list[str], message_id: int, text: str, kb):
    """The same re-checks 2 and 5 minutes later for a group message — one
    edit of it each time, not one per site."""
    if _scheduler is None:
        return
    for minutes in FOLLOWUP_MINUTES:
        _scheduler.add_job(_group_followup, "date",
                           run_date=datetime.now(UTC) + timedelta(minutes=minutes),
                           args=[urls, message_id, text, kb, minutes],
                           id=f"followup:{message_id}:{minutes}", replace_existing=True)


async def _group_followup(urls: list[str], message_id: int, text: str, kb, minutes: int):
    # A site removed in the meantime is not re-checked; none left — the
    # alert stays as it was.
    watched = set(await get_active_site_urls())
    urls = [u for u in urls if u in watched]
    if not urls:
        return
    results = await check_all(urls, manage=False)
    up = [esc(site_label(r.url)) for r in results if r.ok]
    down = [esc(site_label(r.url)) for r in results if not r.ok and not r.transient]
    unknown = [esc(site_label(r.url)) for r in results if not r.ok and r.transient]
    if not down and not unknown:
        line = "\n\n" + t("🔁 Через {minutes} мин: все уже открываются. Подтвержу отдельным сообщением.").format(minutes=minutes)
        for other in FOLLOWUP_MINUTES:
            if other > minutes and _scheduler is not None and (job := _scheduler.get_job(f"followup:{message_id}:{other}")):
                job.remove()
    else:
        parts = ([t("уже открываются: {sites}").format(sites=", ".join(up))] if up else []) \
            + ([t("всё ещё не открываются: {sites}").format(sites=", ".join(down))] if down else []) \
            + ([t("проверить не смог: {sites}").format(sites=", ".join(unknown))] if unknown else [])
        line = "\n\n" + t("🔁 Через {minutes} мин: ").format(minutes=minutes) + "; ".join(parts) + "."
    await notifier.edit(message_id, clip(text + line), reply_markup=kb)


async def _followup_slow(url: str, site_id: int, message_id: int, text: str, kb, slow_ms: int):
    if not await _site_still_watched(site_id):
        return
    async def over() -> bool:           # the message says so itself: its old words must not come back
        return not any(i["site_id"] == site_id and i["check_type"] == "performance" for i in await get_active_incidents())

    if await over():
        return
    r = await check_availability(url, manage=False)
    if await over():                    # it ended while the page was being measured
        return
    ms = r.response_time_ms or 0
    if r.ok and ms < slow_ms:
        line = "\n\n" + t("🔁 Через 5 мин: {seconds}, уже нормально.").format(seconds=humanize.fmt_seconds(ms))
    elif r.ok:
        line = "\n\n" + t("🔁 Через 5 мин: всё ещё медленно ({seconds}).").format(seconds=humanize.fmt_seconds(ms))
    else:
        line = "\n\n" + t("🔁 Через 5 мин: теперь вообще не открывается — напишу отдельно.")
    await notifier.edit(message_id, clip(text + line), reply_markup=kb)


async def _note_local_network_problem(url: str, site_id: int, ups: int = 0, total: int = 0):
    """Down from the bot's server but open from most external nodes — said
    once per episode, without a ring. Either the bot's network or the bot's
    region (a block, a provider, a CDN node): the owner knows which."""
    if site_id in _ext_ok_noted:
        return
    where = t("с {ups} из {total} внешних серверов").format(ups=ups, total=total) if total else t("с внешних серверов")
    sent = await notifier.send(
        t("🟠 {label} не открылся с моего сервера, но открывается {where}. Если посетители "
          "сайта в том же регионе, что и мой сервер, у них он, скорее всего, тоже не открывается "
          "(блокировка, сбой у провайдера или CDN); если нет — дело в сети моего сервера. Тревогу со звонком "
          "не поднимаю; напишу, когда снова откроется.").format(label=esc(site_label(url)), where=where),
        Priority.NORMAL, site_id=site_id, reply_markup=InlineKeyboardMarkup(inline_keyboard=[_recheck_button(site_id)]),
        opens=f"ext:{site_id}", asks=False)
    if sent:
        _ext_ok_noted.add(site_id)


async def _track_slow(r, slow_ms: int):
    """The site is up, but consistently slow → a 'performance' incident
    after a streak; resolved after the same streak of clearly fast replies
    (below FAST_AGAIN_SHARE of the threshold) — a reply in between resets
    both streaks."""
    ms = r.response_time_ms or 0
    if ms >= slow_ms:
        _fast_streak[r.site_id] = 0
        _slow_streak[r.site_id] = _slow_streak.get(r.site_id, 0) + 1
        if _slow_streak[r.site_id] == SLOW_RESPONSE_STREAK:
            inc_id, is_new = await save_incident(r.site_id, "performance",
                                                 f"Slow responses: ~{ms}ms", severity="warning")
            if is_new:
                expl = humanize.explanation("slow")
                text = (t("🟠 {label} открывается медленно: {seconds} вместо обычных долей секунды, {n} {checks} подряд.").format(
                            label=esc(site_label(r.url)), seconds=humanize.fmt_seconds(ms), n=SLOW_RESPONSE_STREAK,
                            checks=plural(SLOW_RESPONSE_STREAK, "проверка", "проверки", "проверок"))
                        + f"\n{expl.meaning}")
                kb = explain_keyboard(inc_id, _recheck_button(r.site_id))
                sent = await _alert_once(inc_id, r.site_id, text, Priority.NORMAL, kb)
                if isinstance(sent, Message) and _scheduler is not None:
                    _scheduler.add_job(_followup_slow, "date",
                                       run_date=datetime.now(UTC) + timedelta(minutes=5),
                                       args=[r.url, r.site_id, sent.message_id, text, kb, slow_ms],
                                       id=f"followup-slow:{sent.message_id}", replace_existing=True)
        return
    _slow_streak[r.site_id] = 0
    if ms >= slow_ms * FAST_AGAIN_SHARE:       # not slow, not clearly fast either
        _fast_streak[r.site_id] = 0
        return
    _fast_streak[r.site_id] = _fast_streak.get(r.site_id, 0) + 1
    if _fast_streak[r.site_id] < SLOW_RESPONSE_STREAK:
        return
    resolved = await resolve_incident(r.site_id, "performance")
    if resolved:
        await notifier.send(t("✅ {label} снова открывается за {seconds}. Ничего делать не нужно.").format(
                                label=esc(site_label(r.url)), seconds=humanize.fmt_seconds(ms)),
                            Priority.NORMAL, site_id=r.site_id, resolves=resolved["id"])


# ── Generic "alert on transition" for the daily/hourly monitors ──────────────

async def _notify_transitions(results: list[CheckResult], alert, recovery,
                              priority=lambda r: Priority.NORMAL, keyboard=None):
    """Alert on incident_new (with «ℹ️ Что делать» for the incident; a
    short 🟠 — botkit.delivery.Brief — has its steps in the text and «ℹ️ Подробнее»
    instead), a one-liner on recovery."""
    for r in results:
        with _isolated(f"Alert for {site_label(r.url)} ({type(r).__name__})"):
            if r.incident_new:
                msg = alert(r)
                if msg:
                    kb = keyboard(r) if keyboard else explain_keyboard(r.incident_id)
                    if isinstance(msg, Brief):
                        kb = without_explain(kb)      # the notifier clips both forms
                    else:
                        msg = clip(msg)
                    await _alert_once(r.incident_id, r.site_id, msg, priority(r), kb)
                elif r.incident_id:
                    await _record_alert(r.incident_id, True)   # silent by design: nothing is owed
            elif r.recovered:
                await notifier.send(recovery(r), Priority.NORMAL, site_id=r.site_id,
                                    resolves=(r.resolved_incident or {}).get("id"))


def _by_level(r: CheckResult) -> Priority:
    """🔴 in the text means it rings; 🟠 arrives silently."""
    return notifier.priority_for(r.severity)


PAGE_CHECKS = ("links", "deep", "seo")


async def close_inapplicable(check_types: tuple[str, ...], urls: list[str]):
    """A monitor that left a check's input — it became an API check (POST,
    an /api/ address), or its host is now covered by a site — keeps no open
    finding of that check: nothing would ever close it. Silently: nothing
    was fixed, the question stopped applying."""
    keep = set(urls)
    for inc in await get_active_incidents():
        if inc["check_type"] in check_types and inc["url"] not in keep:
            await resolve_incident(inc["site_id"], inc["check_type"])


@_once("ssl_checks", mark=True)
@_alerts_on("ssl")
async def run_ssl_checks():
    """Expiry ladder alerts only. A certificate that renewed by itself is
    normal operation: no message — the date goes into the snapshot and the
    weekly report mentions it."""
    urls = await get_active_host_urls()
    await close_inapplicable(("ssl",), urls)
    await _notify_transitions(
        await check_all_ssl(urls), format_ssl_alert,
        lambda r: t("✅ Сертификат {label} обновлён, всё в порядке. Ничего делать не нужно.").format(label=esc(site_label(r.url))),
        priority=_by_level)


@_once("domain_checks", mark=True)
@_alerts_on("domain")
async def run_domain_checks():
    """The ladder and the incident of a domain live on its carrier site: a
    finding left on a former carrier, or on an address that has no domain
    of the owner's (an IP, user.github.io), would never close by itself."""
    urls = await get_active_host_urls()
    await close_inapplicable(("domain",), [g[0] for g in domain_groups(urls).values()])
    await _notify_transitions(
        await check_all_domains(urls), format_domain_alert,
        lambda r: t("✅ Домен {domain} продлён, всё в порядке. Ничего делать не нужно.").format(domain=esc(r.domain or r.url)),
        priority=_by_level,
        keyboard=lambda r: domain_keyboard(r.domain_info.registrar if r.domain_info else None, r.incident_id))


@_alerts_on("links")
async def run_links_checks():
    urls = await get_active_page_urls()
    await close_inapplicable(("links",), urls)
    await _notify_transitions(await check_all_links(urls), format_links_report, _links_recovered)


def _links_recovered(r) -> str:
    """Closed while some link still fails once in a while: say so, rather
    than «всё работает» next to a link that does not open right now."""
    label = esc(site_label(r.url))
    if not r.pending:
        return t("✅ На {label} все ссылки снова работают.").format(label=label)
    n = len(r.pending)
    return (t("✅ На {label} снимаю тревогу по ссылкам: {n} {links} сейчас {open}, но это похоже на временный сбой на той "
              "стороне. Перепроверю через несколько часов и напишу, только если {still} и тогда.").format(
        label=label, n=n, links=plural(n, "ссылка", "ссылки", "ссылок"),
        open=t("не открывается") if n == 1 else t("не открываются"),
        still=t("она не откроется") if n == 1 else t("они не откроются")))


@_alerts_on("deep")
async def run_deep_checks():
    urls = await get_active_page_urls()
    await close_inapplicable(("deep",), urls)
    await _notify_transitions(
        await check_all_deep(urls), format_deep_alert,
        lambda r: t("✅ На {label} все страницы снова отвечают без ошибок.").format(label=esc(site_label(r.url))),
        keyboard=lambda r: deep_alert_keyboard(r.url, r.site_id, r.incident_id))


SEO_GRACE_HOURS = 24


async def _recently_added() -> set[str]:
    """URLs of sites added less than SEO_GRACE_HOURS ago."""
    cutoff = datetime.now(UTC) - timedelta(hours=SEO_GRACE_HOURS)
    out = set()
    for s in await get_all_sites():
        added = parse_sqlite_utc(s.get("added_at"))
        if added and added > cutoff:
            out.add(s["url"])
    return out


@_once("seo_checks", mark=True)
@_alerts_on("seo")
async def run_seo_checks():
    """Daily SEO/GEO audit. Only critical findings (noindex, search bots
    blocked) become alerts — the site is disappearing from search right
    now, so they bypass mute. Improvements wait for the weekly report.
    A site added today is audited quietly: its first findings arrive in
    the next morning digest, not as ten separate alerts."""
    urls = await get_active_page_urls()
    await close_inapplicable(("seo",), urls)
    fresh = await _recently_added()
    first: list = []
    if fresh:
        # Audited quietly: the next morning digest says it (seo_first_audit:<id>), once.
        first = await check_all_seo([u for u in urls if u in fresh], manage=False)
        for r in first:
            await set_state(f"seo_first_audit:{r.site_id}", "1")
    results = await check_all_seo([u for u in urls if u not in fresh])
    await _notify_transitions(
        results, format_seo_alert,
        # The closed incident may have been a 🟠 «нет sitemap», not a closed
        # site — the recovery line must be true for both levels.
        lambda r: t("✅ {label}: поисковикам больше ничего не мешает. Ничего делать не нужно.").format(label=esc(site_label(r.url))),
        priority=lambda r: Priority.CRITICAL,
        keyboard=_seo_alert_keyboard)
    # 🔴 → 🟠: the ban is lifted, lesser findings remain. Not a recovery (the
    # incident is open) and not an alert (nothing new is wrong) — one quiet
    # line to the owner. Like the SEO alert above, not for the helpers.
    for r in results:
        if r.downgraded:
            with _isolated(f"Search ban lifted for {site_label(r.url)}"):
                await notifier.send(
                    t("✅ {label}: запрет для поисковиков снят — сайт снова открыт для поиска. "
                      "Мелкие помехи остались, они в «🔎 Поиск и ИИ».").format(label=esc(site_label(r.url))),
                    Priority.NORMAL, site_id=r.site_id)
    # Closed from search on purpose, and found open: the choice ended — once.
    for r in [*first, *results]:
        if r.reopened:
            with _isolated(f"Search reopened for {site_label(r.url)}"):
                await tell_search_reopened(r.site_id, r.url)


async def tell_search_reopened(site_id: int, url: str):
    """A site closed from search on purpose was found open: said once,
    quietly — by the daily audit or a live one, whichever saw it first."""
    await notifier.send(search_closed.reopened_text(url), Priority.NORMAL, site_id=site_id,
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                            InlineKeyboardButton(text=t("🔎 Поиск и ИИ"), callback_data=f"seo_site:{site_id}")]]))


def _seo_alert_keyboard(r) -> InlineKeyboardMarkup:
    """«💡 …» per kind of 🔴 finding, and the way out for a site closed on
    purpose: «🙈 Закрыт от поиска нарочно» (services.search_closed)."""
    codes = list(dict.fromkeys(p.code for p in r.problems if p.severity == "critical"))
    choice = [closed_on_purpose_button(r.site_id, on_alert=True)] if set(codes) & search_closed.BLOCKS else []
    return seo_fix_keyboard(r.site_id, codes, on_alert=True, extra_rows=(choice,))


@_once("card_pictures", mark=True)
async def run_card_pictures():
    """Once a day, after the search audit: a fresh picture of every page
    for its card (services.screenshots). One at a time — the free
    screenshot service has a small daily quota, so only pages whose card
    can show the picture, and never an internal address (is_due)."""
    sites = await get_all_sites()
    with _isolated("Pruning pictures of removed sites"):
        screenshots.prune({s["id"] for s in sites})     # left by versions before forget() existed
    for site in sites:
        with _isolated(f"Card picture of {site_label(site['url'])}"):
            if is_web_page(site["url"], site.get("http_method")) \
                    and await screenshots.is_due(site["id"], site["url"]):
                await screenshots.refresh(site["id"], site["url"])


def rerun_seo_after_update(minutes: int = 3):
    """A new build may have fixed a check. Yesterday's findings — maybe
    false ones — must not wait for 07:30: audit again a few minutes after
    the start, with incidents, so stale ones close and say so."""
    if _scheduler is not None:
        _scheduler.add_job(run_seo_checks, DateTrigger(run_date=datetime.now(UTC) + timedelta(minutes=minutes), timezone=UTC),
                           id="seo_after_update", replace_existing=True, misfire_grace_time=600)


def rerun_visitors_soon(minutes: int = 1):
    """The CrUX key just answered a live request: ask about the sites now,
    not tomorrow morning."""
    if _scheduler is not None:
        _scheduler.add_job(run_visitor_checks, DateTrigger(run_date=datetime.now(UTC) + timedelta(minutes=minutes), timezone=UTC),
                           id="visitor_checks_now", replace_existing=True, misfire_grace_time=600)


def next_run_words(job_id: str) -> str | None:
    """«завтра в 08:10» · «12.11 в 08:10» (or «сегодня в …») — when the job
    really runs next, in the owner's time; None without a scheduler, so the
    text falls back to a promise it can keep."""
    job = _scheduler.get_job(job_id) if _scheduler is not None else None
    when = getattr(job, "next_run_time", None)
    if when is None:
        return None
    local, today = to_local(when), now_local().date()
    day = (t("сегодня") if local.date() == today else t("завтра") if local.date() == today + timedelta(days=1)
           else day_words(local))
    return t("{day} в {time}").format(day=day, time=f"{local:%H:%M}")


REGION_PAUSE = 2.0   # seconds between sites: be polite to check-host.net


async def run_region_checks():
    """Every 6 hours: how fast each site opens from the audience's region —
    a check-host node picked by the owner's timezone. Its own opt-in
    (REGION_SPEED / «⏱ Скорость из региона»), off by default: the address
    of every site goes to the external service. Sites that are down right
    now are skipped: a timing of a broken site is noise."""
    if not integrations.region_speed_enabled():
        return
    country = region.country_for_timezone(settings.timezone())
    for site in await get_all_sites():
        with _isolated(f"Region timing of {site_label(site['url'])}"):
            if not is_web_page(site["url"], site.get("http_method")):
                continue
            snap = await sitestatus.get(site["id"])
            if (snap.get("avail") or {}).get("status") not in (None, "ok"):
                continue
            measured = await region.measure(site["url"], country)
            if measured:
                await sitestatus.update(site["id"], "region", ms=measured[0], name=measured[1])
            await asyncio.sleep(REGION_PAUSE)


@_alerts_on("reach")
async def run_reach_checks():
    """Every 30 minutes: does each site open in the countries the owner's
    visitors live in (monitors/reach.py). Off until a country is picked —
    «🌍 Страны аудитории» or AUDIENCE_COUNTRIES; with none, findings left
    from when it was on are closed quietly. 🔴: it rings."""
    countries = integrations.audience_countries()
    urls = await get_active_page_urls() if countries else []
    await close_inapplicable(("reach",), urls)
    if not urls:
        return
    await _notify_transitions(
        await reach.check_all_reach(urls, countries), format_reach_alert,
        lambda r: t("✅ {label} снова открывается {where}.").format(
            label=esc(site_label(r.url)),
            where=t(" и ").join(region_words(c) for c, _, _ in reach.countries_in(
                (r.resolved_incident or {}).get("message")))),
        priority=_by_level)


async def _registrar_of(host: str) -> str | None:
    """The registrar from the domain snapshot of a site on this host — that
    is where DNS is fixed."""
    for s in await get_all_sites():
        h = host_of(s["url"])
        if h and host in (h, registrable_domain(h)):
            registrar = ((await sitestatus.get(s["id"])).get("domain") or {}).get("registrar")
            if registrar:
                return registrar
    return None


async def run_dns_checks():
    """The new baseline is committed only after the alert is delivered or
    queued — otherwise a failed send would swallow the change forever.
    The registrar's panel (when known) is a tap away: DNS is fixed there."""
    for change in await check_all_dns(await get_active_host_urls()):
        with _isolated(f"DNS alert for {change['host']} {change['rtype']}"):
            sent = await notifier.send(format_dns_change(change),
                                       Priority.CRITICAL if change["critical"] else Priority.NORMAL,
                                       reply_markup=domain_keyboard(await _registrar_of(change["host"])))
            # A name that stopped answering keeps its baseline: «не отвечает»
            # is not an answer, and the last known one is what the owner compares with.
            if sent:
                await _dns_waits(change)
            if sent and not change.get("failing"):
                await set_dns_state(change["host"], change["rtype"], change["new"])
    await _dns_back()


async def _dns_waits(change: dict):
    """The new value becomes the baseline, so no check will say it again: it waits in «📋 Дела»."""
    host, rtype, failing = change["host"], change["rtype"], bool(change.get("failing"))
    key = f"dns:{host}:{rtype}{':down' if failing else ''}"
    before = (await todo.events()).get(key) or {}
    words = (t("запись {rtype} не отвечает") if failing else t("запись {rtype} пропала") if change["new"] == "—"
             else t("запись {rtype} изменилась")).format(rtype=rtype)
    await todo.happened(
        key, icon="🔴" if change["critical"] or before.get("icon") == "🔴" else "🟠", section="sites", title=host, words=words,
        callback=None, host=host, rtype=rtype, failing=failing, was=before.get("was", change["old"]),
        todo=t("проверь записи у регистратора; дело закроется само, когда DNS ответит") if failing else
        t("менял сам — нажми «Сделал»; не менял — верни прежнее у регистратора: {old}").format(old=before.get("was", change["old"])))
    if not failing:
        await todo.show([f"own:event:{key}"])       # changed once more: not behind the answer to the change before


async def _dns_back():
    """The old value is back, the name answers again, or it is not watched any more."""
    hosts = {host_of(u) for u in await get_active_host_urls()}
    hosts |= {registrable_domain(h) for h in hosts if h}
    over = [key for key, e in (await todo.events()).items() if key.startswith("dns:") and (
        e["host"] not in hosts or (not dns_checker.failing(e["host"], e["rtype"]) if e["failing"]
                                   else await dns_checker.came_back(e["host"], e["rtype"], e["was"])))]
    await todo.close(over)
    await todo.show([f"own:event:{key}" for key in over])       # the same once more is another trouble


MAIL_RECHECK_MIN = 10


@_once("mail_checks")
@_alerts_on(*MAIL_CHECKS)
async def run_mail_checks():
    """Hourly: mail on the sites' domains (monitors.mail_checker). A domain
    whose mail did not answer once is asked again in ten minutes — a dead
    mailbox is said within the quarter hour, not in two."""
    urls = await get_active_host_urls()
    await close_inapplicable(MAIL_CHECKS, list(carriers(urls).values()))
    results = await check_all_mail(urls)
    await _notify_transitions(results, format_mail_alert, format_mail_recovery, priority=_by_level,
                              keyboard=_mail_keyboard)
    if any(r.kind == "mail" and r.ok and r.delivery.ok is False for r in results):
        schedule_mail_recheck()


def schedule_mail_recheck():
    """The recheck the «⏳ … перепроверю через 10 минут» line promises —
    from the hourly job and from the ✉️ screen alike: a dead mailbox is
    said within the quarter hour."""
    if _scheduler is not None:
        _scheduler.add_job(run_mail_checks, DateTrigger(run_date=datetime.now(UTC) + timedelta(minutes=MAIL_RECHECK_MIN), timezone=UTC),
                           id="mail_recheck", replace_existing=True, misfire_grace_time=300)


def _mail_keyboard(r):
    status = ([InlineKeyboardButton(text=t("↗️ Статус {provider}").format(provider=r.provider), url=r.status_page)]
              if r.kind == "mail" and r.status_page else [])
    mail = [InlineKeyboardButton(text=t("✉️ Почта"), callback_data=f"mail:{r.site_id}:a")]
    return explain_keyboard(r.incident_id, status, mail)


@_once("security_checks")
@_alerts_on(*SECURITY_CHECKS)
async def run_security_checks():
    """Every six hours: service files open to anyone (🔴, rings), plain
    http and protective headers (🟠, quiet) — monitors.security_checker.
    One check per host, web pages only."""
    hosts = set(await get_active_host_urls())
    urls = [u for u in await get_active_page_urls() if u in hosts]
    await close_inapplicable(SECURITY_CHECKS, urls)
    await _notify_transitions(await check_all_security(urls), format_security_alert, format_security_recovery,
                              priority=_by_level, keyboard=_security_keyboard)


def _security_keyboard(r):
    return explain_keyboard(r.incident_id, [InlineKeyboardButton(text=t("🛡 Безопасность"),
                                                                 callback_data=f"sec:{r.site_id}:a")])


@_once("visitor_checks", mark=True)
@_alerts_on("visitors")
async def run_visitor_checks():
    """Daily: real visitors' speed from Google's Chrome data, when a key is
    set. An internal address is not asked about — Google would only learn
    it — and its old finding closes as inapplicable."""
    urls = [u for u in await get_active_page_urls() if not is_private_target(u)]
    await close_inapplicable(("visitors",), urls)
    await _notify_transitions(await check_all_visitors(urls), format_visitors_alert, format_visitors_recovery,
                              keyboard=_visitors_keyboard)


def _visitors_keyboard(r):
    return explain_keyboard(r.incident_id,
                            [InlineKeyboardButton(text="↗️ PageSpeed Insights", url=crux.pagespeed_url(r.url))],
                            [InlineKeyboardButton(text=t("⚡ Скорость у посетителей"), callback_data=f"spd:{r.site_id}:a")])


@_once("index_checks", mark=True)
async def run_index_checks():
    """Daily indexing watch via GSC / Yandex.Webmaster (when tokens are set):
    the answers go into the site snapshot for the «🔎 Поиск и ИИ» screen,
    and a change of state becomes a message — nothing else does. Yandex is
    asked once for all sites; «did not answer» stays «did not answer»."""
    if not gsc.available() and not yandex_webmaster.available() and not bing.available():
        return
    sites = await get_all_sites()
    pages = [s["url"] for s in sites if is_web_page(s["url"], s.get("http_method"))]
    bing_states = await bing.site_states(pages) if bing.available() else None
    for site in sites:
        state = (bing_states or {}).get(host_of(site["url"]))
        if state and is_web_page(site["url"], site.get("http_method")):
            with _isolated(f"Bing state of {site_label(site['url'])}"):
                await sitestatus.update(site["id"], "bing", **state)
                await _bing_change(site, state)
    if not gsc.available() and not yandex_webmaster.available():
        return
    yandex_webmaster.last_hosts.clear()
    yx = await yandex_webmaster.get_summaries() if yandex_webmaster.available() else None
    for site in await get_all_sites():
        if is_web_page(site["url"], site.get("http_method")):
            with _isolated(f"Yandex rights of {site_label(site['url'])}"):
                await _yandex_rights(site)
        with _isolated(f"Index check of {site_label(site['url'])}"):
            url = site["url"]
            if not is_web_page(url, site.get("http_method")):
                continue
            google, yandex = await index_status.refresh(site["id"], url, yx)
            if google:
                await _google_change(site, google)
                await _google_canonical(site, google)
                await _google_rich(site, google)
            if yandex:
                await _yandex_change(site, yandex)


def _google_state(raw: str | None) -> dict | None:
    """The stored Google state: JSON {verdict, coverage, told}; the format
    before PLAN-36 was «PASS|coverage», where anything but PASS had been
    said as 🔴."""
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        verdict, _, coverage = raw.partition("|")
        return {"verdict": verdict, "coverage": coverage, "told": verdict != "PASS"}
    return data if isinstance(data, dict) and data.get("verdict") else None


def _index_keyboard(site_id: int, label: str, url: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=t("🔎 Поиск и ИИ"), callback_data=f"seo_site:{site_id}"),
        InlineKeyboardButton(text=label, url=url)]])


async def _google_change(site: dict, google: dict):
    """One site's Google verdict against what was seen before — per site,
    not per host: two monitors of one host (the site and a page of it) kept
    overwriting each other's state and rang «убрал / снова показывает»
    every day. The first observation is a quiet baseline, unless it is
    FAIL; «убрал» is a PASS that stopped being one; «снова показывает»
    only after a 🔴 was said. A site closed from search on purpose
    (services.search_closed) is out of the index as asked: no 🔴 — and
    the state stays as it was, so a site still out of the index when the
    choice ends is said then (stored as FAIL, it never was: 3.14.2)."""
    url, site_id = site["url"], site["id"]
    closed = bool(await search_closed.since(site_id))
    key = f"gsc_idx:{site_id}"
    raw = await get_state(key)
    if raw is None:
        raw = await get_state(f"gsc_idx:{short_host(url)}")      # the key before PLAN-36: by host, once
    prev = _google_state(raw)
    verdict = google["verdict"]
    state = {"verdict": verdict, "coverage": google["coverage"], "told": bool(prev and prev.get("told"))}
    label = esc(site_label(url))
    kb = _index_keyboard(site_id, "↗️ Search Console", "https://search.google.com/search-console")
    advice = (t("Люди больше не найдут сайт через Google.\n\n"
                "Что делать:\n• Открыть Google Search Console → Проверка URL для главной: там будет "
                "написана причина.\n• Чаще всего это noindex на странице или запрет в robots.txt — "
                "проверь «🔎 Поиск и ИИ» в боте.") + _tech_line(google["coverage"]))
    sent = True
    if prev is None:
        if verdict == "FAIL":
            if closed:
                return
            sent = await notifier.send(t("🔴 Google не показывает {label} в поиске").format(label=label) + f"\n{advice}",
                                       Priority.CRITICAL, reply_markup=kb, site_id=site_id)
            state["told"] = True
    elif verdict == "PASS":
        if prev.get("told"):
            sent = await notifier.send(
                t("✅ Google снова показывает {label} в поиске. Ничего делать не нужно.").format(label=label)
                + _tech_line(google["coverage"]), site_id=site_id)
            state["told"] = False
    elif prev.get("verdict") == "PASS":
        if closed:
            return
        sent = await notifier.send(t("🔴 Google убрал {label} из поиска").format(label=label) + f"\n{advice}", Priority.CRITICAL,
                                   reply_markup=kb, site_id=site_id)
        state["told"] = True
    if sent and state != prev:
        await set_state(key, json.dumps(state, ensure_ascii=False))


async def _google_canonical(site: dict, google: dict):
    """Google chose another page as the main copy of the homepage than the
    page names (googleCanonical ≠ userCanonical): once per chosen address,
    ✅ when they agree again. Both unknown — no word."""
    key = f"gsc_canon:{site['id']}"
    told = await get_state(key)
    label = esc(site_label(site["url"]))
    if index_status.canonical_differs(google):
        chosen = str(google["google_canonical"])
        if told == chosen:
            return
        sent = await notifier.send(
            t("🟠 Google считает главной копией {label} другой адрес: {chosen}").format(label=label, chosen=esc(chosen))
            + "\n" + t("Страница называет главной {user}. В поиске Google показывает свой выбор — бывает, что "
                        "технический адрес или старый домен.").format(user=esc(str(google["user_canonical"])))
            + "\n\n" + t("Что делать: закрой копию noindex или переадресацией на основной адрес (для *.pages.dev — "
                         "«🔎 Поиск и ИИ» подскажет как), проверь, что canonical и sitemap ведут на основной адрес, и "
                         "запроси индексирование главной в Search Console."),
            Priority.NORMAL, site_id=site["id"],
            reply_markup=_index_keyboard(site["id"], "↗️ Search Console", "https://search.google.com/search-console"),
            opens=key)
        if sent:
            await set_state(key, chosen)
    elif told and google.get("google_canonical") and google.get("user_canonical"):
        if await notifier.send(t("✅ Google снова считает главной копией {label} адрес, который называет страница.").format(
                label=label), Priority.NORMAL, site_id=site["id"], closes=key):
            await set_state(key, None)


RICH_TEST = "https://search.google.com/test/rich-results"
RICH_SHOWN = 5          # remarks quoted in one message; the rest is a count


def _rich_state(raw: str | None) -> dict:
    """{told: [«severity|type|message»], since: ISO} — what was said and when."""
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        data = {}
    return data if isinstance(data, dict) and isinstance(data.get("told"), list) else {"told": []}


def format_rich_alert(label: str, issues: list[dict]) -> Brief:
    """Google's remarks on the page's structured data, by the alert anatomy:
    headline → what it means → what it usually is → what to do → Google's
    own words last. An ERROR stops the rich result, a WARNING trims it —
    neither touches the index, so both are 🟠."""
    error = index_status.rich_level(issues) == "error"
    types = esc(index_status.rich_types(issues))
    head = (t("🟠 Google нашёл ошибку в разметке {label}: {types}") if error
            else t("🟠 Google нашёл недочёт в разметке {label}: {types}")).format(label=label, types=types)
    meaning = (t("Это структурированные данные страницы (JSON-LD). Пока ошибка есть, Google не покажет страницу в "
                 "поиске расширенным результатом этого типа. На индексацию и обычную выдачу это не влияет.") if error
               else t("Это структурированные данные страницы (JSON-LD). Расширенный результат Google показать может, "
                      "но без этих данных. На индексацию и обычную выдачу это не влияет."))
    usual = t("Обычно это поле с неверным форматом (дата, адрес, число) или пропавшее после правки шаблона.")
    steps = t("Что делать:\n• Исправь поле в разметке страницы — какое, Google пишет в последних строках («ℹ️ Подробнее»).\n"
              "• Проверь страницу в Rich Results Test, потом в Search Console нажми «Проверить исправление».\n"
              "Google обновит данные после переобхода — я скажу, когда замечаний не станет.")
    words = {"error": t("ошибка"), "warning": t("предупреждение")}
    tech = [f"{esc(i['type'])} · {words.get(i['severity'], words['warning'])}: {esc(i['message'])}"
            for i in issues[:RICH_SHOWN]]
    if len(issues) > RICH_SHOWN:
        tech.append(t("и ещё {n}").format(n=len(issues) - RICH_SHOWN))
    return Brief(f"{head}\n{meaning}\n{usual}\n\n{steps}\n\n<i>" + "\n".join(tech) + "</i>", f"{head}\n\n{steps}")


async def _google_rich(site: dict, google: dict):
    """Google's remarks on the structured data of the page (rich results),
    from the same URL Inspection answer as the index verdict. One quiet 🟠
    when a remark appears that was not said yet — the first look included;
    nothing while the set only shrinks; one ✅ with how long it lasted when
    Google has none left."""
    site_id = site["id"]
    key = f"gsc_rich:{site_id}"
    prev = _rich_state(await get_state(key))
    issues = [i for i in google.get("rich_issues") or [] if isinstance(i, dict) and i.get("message")]
    current = sorted(f"{i['severity']}|{i['type']}|{i['message']}" for i in issues)
    label = esc(site_label(site["url"]))
    if not current:
        if not prev["told"]:
            return
        since = _parse_iso(prev.get("since"))
        lasted = (t(" Замечания висели {duration} (с {day}).").format(
            duration=fmt_duration((datetime.now(UTC) - since).total_seconds() / 60),
            day=index_status.fmt_day(prev.get("since"))) if since else "")
        if await notifier.send(t("✅ Google больше не видит замечаний к разметке {label}.").format(label=label) + lasted
                               + " " + t("Ничего делать не нужно."), Priority.NORMAL, site_id=site_id, closes=key):
            await set_state(key, None)
        return
    if set(current) <= set(prev["told"]):
        if current != prev["told"]:                         # some are gone: one that returns is news again
            await set_state(key, json.dumps({**prev, "told": current}, ensure_ascii=False))
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("🔎 Поиск и ИИ"), callback_data=f"seo_site:{site_id}"),
         InlineKeyboardButton(text="↗️ Search Console", url="https://search.google.com/search-console")],
        [InlineKeyboardButton(text="↗️ Rich Results Test", url=RICH_TEST)]])
    if await notifier.send(format_rich_alert(label, issues), Priority.NORMAL, site_id=site_id, reply_markup=kb, opens=key):
        await set_state(key, json.dumps({"told": current, "since": prev.get("since") if prev["told"] else
                                         datetime.now(UTC).isoformat(timespec="seconds")}, ensure_ascii=False))


def _parse_iso(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value) if value else None
    except ValueError:
        return None


BING_PANEL = "https://www.bing.com/webmasters"


async def _bing_change(site: dict, state: dict):
    """Bing's view of a site against the previous day: lost verification,
    pages gone from the index, crawl issues appearing, a sitemap Bing cannot
    read — each said once, ✅ when it is over. A value Bing did not give
    (None) changes nothing. An empty index of a site closed from
    search on purpose is what was asked for: not said, and the last
    count stays — if the index is still empty when the choice ends, it
    is said then."""
    host = host_of(site["url"])
    key = f"bing:{host}"
    try:
        prev = json.loads(await get_state(key) or "{}")
    except ValueError:
        prev = {}
    prev = prev if isinstance(prev, dict) else {}
    now = dict(prev)
    kb = _index_keyboard(site["id"], "↗️ Bing Webmaster", BING_PANEL)
    says: list[tuple[str, str]] = []                       # (what changed, its words)
    verified = state.get("verified")
    if verified is False and not prev.get("unverified"):
        says.append(("unverified", t("🟠 Bing Webmaster: {host} не подтверждён — Bing не показывает по нему индекс, "
                                     "ошибки и не даёт отправить sitemap.").format(host=esc(host)) + "\n"
                     + t("Что делать: Bing Webmaster → сайт → подтвердить (метатег msvalidate.01, файл, DNS или импорт "
                         "из Search Console).")))
        now["unverified"] = True
    elif verified and prev.get("unverified"):
        says.append(("unverified", t("✅ Bing Webmaster: {host} снова подтверждён.").format(host=esc(host))))
        now["unverified"] = False
    in_index = state.get("in_index")
    if isinstance(in_index, int):
        if in_index == 0 and (prev.get("in_index") or 0) > 0 and await search_closed.since(site["id"]):
            in_index = prev["in_index"]
        elif in_index == 0 and (prev.get("in_index") or 0) > 0:
            says.append(("index", t("🟠 Bing больше не держит в индексе ни одной страницы {host} (было {was}) — по нему "
                                    "ищут ChatGPT и Copilot.").format(host=esc(host), was=prev["in_index"]) + "\n"
                         + t("Что делать: Bing Webmaster → URL Inspection для главной покажет причину; чаще всего это "
                             "noindex или запрет в robots.txt — проверь «🔎 Поиск и ИИ».")))
            now["index_told"] = True
        elif in_index > 0 and prev.get("index_told"):
            says.append(("index", t("✅ Bing снова держит страницы {host} в индексе: {n}.").format(host=esc(host), n=in_index)))
            now["index_told"] = False
        now["in_index"] = in_index
    issues = state.get("issues")
    if isinstance(issues, int):
        if issues and not prev.get("issues"):
            says.append(("issues", t("🟠 Bing: {n} {urls} {host} с ошибками обхода.").format(
                n=issues, urls=plural(issues, "адрес", "адреса", "адресов"), host=esc(host)) + "\n"
                + t("Что делать: Bing Webmaster → Site Explorer или Crawl errors — там каждый адрес с причиной.")))
        elif not issues and prev.get("issues"):
            says.append(("issues", t("✅ Bing больше не видит ошибок обхода на {host}.").format(host=esc(host))))
        now["issues"] = issues
    feeds = state.get("bad_feeds")
    if isinstance(feeds, list):
        if new := [f for f in feeds if f not in (prev.get("bad_feeds") or [])]:       # one more is news too
            says.append(("feeds", t("🟠 Bing не может прочитать sitemap {host}: {feeds}").format(
                host=esc(host), feeds=esc(", ".join(new[:3]) + (t(" и ещё {n}").format(n=len(new) - 3) if len(new) > 3 else ""))) + "\n"
                + t("Что делать: открой sitemap по ссылке — он должен открываться и быть XML; потом Bing Webmaster → "
                    "Sitemaps → Resubmit.")))
        elif not feeds and prev.get("bad_feeds"):
            says.append(("feeds", t("✅ Bing снова читает sitemap {host}.").format(host=esc(host))))
        now["bad_feeds"] = feeds
    for kind, text in says:
        over, about = text.startswith("✅"), f"{key}:{kind}"
        if not await notifier.send(text, Priority.NORMAL, site_id=site["id"], reply_markup=None if over else kb,
                                   opens=None if over else about, closes=about if over else None):
            return                                          # not said: the state stays, tomorrow says it again
    if now != prev:
        await set_state(key, json.dumps(now, ensure_ascii=False))


async def _yandex_rights(site: dict):
    """A site in Webmaster that Yandex does not confirm as the owner's: once,
    and once more when it is confirmed again. No read of the list — no word."""
    hosts = yandex_webmaster.last_hosts
    host = short_host(site["url"])
    if not hosts or (host not in hosts["unverified"] and host not in hosts["verified"]):
        return
    key = f"yx_unverified:{host}"
    told = bool(await get_state(key))
    if host in hosts["unverified"] and not told:
        sent = await notifier.send(
            t("🟠 Яндекс.Вебмастер: {host} не подтверждён — Яндекс не показывает по нему статистику и ошибки и не "
              "даёт запросить переобход.").format(host=esc(host)) + "\n\n"
            + t("Что делать: Вебмастер → сайт → «Права доступа» → подтвердить метатегом, файлом или записью DNS. "
                "Если метатег был и пропал после редизайна — верни его в код главной."),
            Priority.NORMAL, site_id=site["id"],
            reply_markup=_index_keyboard(site["id"], t("↗️ Вебмастер"), "https://webmaster.yandex.ru/"), opens=key)
        if sent:
            await set_state(key, "1")
    elif host in hosts["verified"] and told:
        if await notifier.send(t("✅ Яндекс.Вебмастер: {host} снова подтверждён.").format(host=esc(host)),
                               Priority.NORMAL, site_id=site["id"], closes=key):
            await set_state(key, None)


async def _yandex_change(site: dict, yandex: dict):
    """Problems Yandex.Webmaster sees on the host, said once per set of
    severities, in words («1 критическая проблема»), not in API codes.
    A site closed from search on purpose (services.search_closed): Yandex
    counts «closed to the robot» as a fatal problem — what was asked for.
    The summary gives counts, not kinds, so nothing new is said while the
    choice stands, and the state stays: what is still there when it ends
    is said then. (Until 3.14.2 this 🔴 rang about a closed site.)"""
    url, site_id = site["url"], site["id"]
    host = short_host(url)
    key = f"yx_problems:{host}"
    prev = await get_state(key) or ""
    problems = yandex["alert_problems"]
    current = ",".join(sorted(problems))
    if current == prev:
        return
    if current and await search_closed.since(site_id):
        return
    sent = True
    if current:
        level = index_status.yandex_problem_level(problems)
        fatal = ("\n" + t("Критическая — по классификации Яндекса сайт недоступен для робота или под санкциями.")
                 if level == "critical" else "")
        sent = await notifier.send(
            t("{icon} Яндекс.Вебмастер: {problems} на {host}").format(
                icon=humanize.level_icon(level), problems=esc(index_status.yandex_problems_words(problems)), host=esc(host))
            + f"{fatal}\n\n"
            + t("Что делать: открыть Яндекс.Вебмастер → Диагностика сайта, там каждая проблема с инструкцией."),
            notifier.priority_for(level), site_id=site_id,
            reply_markup=_index_keyboard(site_id, t("↗️ Вебмастер"), "https://webmaster.yandex.ru/"), opens=key)
    elif prev:
        sent = await notifier.send(t("✅ Яндекс больше не видит проблем на {host}. Ничего делать не нужно.").format(host=esc(host)),
                                   site_id=site_id, closes=key)
    if sent:
        await set_state(key, current)


# ── Health of the external services ─────────────────────────────────────────

async def run_integration_health():
    """Hourly: one 🟠 when an external service stopped working for the bot —
    its key refused, or a day without a single success — and one ✅ when it
    works again (services.integrations.record_result keeps the record)."""
    used = {"gsc": gsc.available(), "yandex": yandex_webmaster.available(), "crux": crux.available(),
            "github": github.available(), "checkhost": integrations.second_opinion_enabled(),
            "osv": config.dependency_watch, "rdap": True, "cf_audit": cloudflare.configured(), "bing": bing.available(),
            "cf_zone": cloudflare.configured()}
    for name, (title, loss, setup) in integrations.HEALTH.items():
        h = await integrations.health(name)
        if not used.get(name):
            if h.get("told"):
                await integrations.set_told(name, False)     # switched off: nothing to say any more
            continue
        if integrations.is_broken(h) and not h.get("told"):
            kb = (InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t("🔌 Проверить подключение"),
                                                                              callback_data=setup)]])
                  if setup else None)
            why = f" — {esc(t(h['reason']))}" if h.get("reason") else ""
            sent = await notifier.send(t("🟠 {title}: не работает{why}.\nПока это не починить, {loss}.").format(
                                           title=esc(t(title)), why=why, loss=esc(t(loss))),
                                       Priority.NORMAL, reply_markup=kb, opens=f"service:{name}")
            if sent:
                await integrations.set_told(name, True)
        elif h.get("told") and not h.get("fail_since"):
            if await notifier.send(t("✅ {title}: снова работает.").format(title=esc(t(title))), Priority.NORMAL,
                                   closes=f"service:{name}"):
                await integrations.set_told(name, False)


# ── Dead-man switch ──────────────────────────────────────────────────────────

async def run_heartbeat_watch():
    jobs = settings.heartbeat_jobs()
    if not jobs:
        return
    beats = await get_heartbeats()
    now = datetime.now(UTC)
    for name, interval_min in jobs.items():
        with _isolated(f"Heartbeat check of {name}"):
            # One verdict with the screens (services.heartbeats.job_state): in
            # touch is a mark or a report, so a sender that keeps back its mark
            # but reports its 🔴 is not «молчит».
            job = await heartbeats.job_state(name, interval_min, beats.get(name), now)
            await _watch_silence(job, now)
            if job.reporting or job.icon != "🟠":       # silent: its UPS is not the news
                await power.ups_overdue(name, functools.partial(notifier.send, priority=Priority.NORMAL))
            await _watch_report(job, parse_sqlite_utc(beats.get(name)), now)


async def _watch_silence(job: heartbeats.Job, now: datetime):
    """Nothing heard — neither a mark nor a report — past the interval: once,
    until the job is in touch again (web.webhook says «снова на связи»)."""
    name, interval_min = job.name, job.interval
    # From the last contact or the job's addition, less the bot's own downtime
    # (services.heartbeats): neither a new job nor a redeploy is silence.
    silence_min = await heartbeats.silent_minutes(name, job.heard, now)
    if job.heard:
        overdue = heartbeats.is_silent(interval_min, silence_min, await heartbeats.job_status(name))
        detail = t("последний раз на связи {duration} назад").format(duration=fmt_duration(job.ago or 0))
    else:
        overdue, detail = silence_min > interval_min, t("на связь так и не выходит")
    alerted = await get_state(f"hb_alerted:{name}")
    # Off for hours after a power cut, the UPS may have stayed off with the mains back: said once per shutdown.
    hint = job.stuck is not None and await get_state(f"hb_stuck:{name}") != str(job.stuck)
    if overdue and (not alerted or hint):
        expl = heartbeats.silence_explained(job)
        if job.heard:
            head = t("🟠 «{job}» молчит: {detail}, а выходит на связь {rhythm}.").format(
                job=esc(name), detail=detail, rhythm=heartbeats.every(interval_min))
            steps = esc(humanize.steps_block(expl))
            text = Brief(f"{head}\n{expl.meaning}\n\n"
                         + t("Что это обычно значит: {cause}.").format(cause=esc(expl.cause)) + f"\n\n{steps}",
                         f"{head}\n\n{steps}")
        else:
            # Never in touch at all: the task was added but not connected —
            # nothing failed, so no «крон упал»; the fix is one tap.
            text = t("⚠️ «{job}» так и не выходит на связь — похоже, не подключили.\n"
                     "Жду связи {rhythm}, но её ещё не было, и я не могу сказать, работает ли «{job}».\n\n"
                     "Такой бот или задача есть — нажми «Подключить», там всё по шагам. "
                     "Нет — «Удалить».").format(job=esc(name), rhythm=heartbeats.every(interval_min))
        if job.dark:          # it said why before it went silent: nothing to guess and nothing to do
            text = f"🟠 «{esc(name)}» {job.state}.\n\n{power.dark_advice(job.stuck is not None)}"
        sent = await notifier.send(text, reply_markup=heartbeat_keyboard([name], seen={name} if job.heard else set()),
                                   opens=f"silent:{name}", asks=not job.dark or hint)
        if sent:
            if not alerted:       # else it stands, or the job came back while this was sent and has cleared it
                await set_state(f"hb_alerted:{name}", now.isoformat())
            if hint:
                await set_state(f"hb_stuck:{name}", str(job.stuck))
    elif not overdue and alerted:
        await set_state(f"hb_alerted:{name}", None)  # clear a stale flag


def _said_report(raw: str | None) -> dict | None:
    try:
        said = json.loads(raw or "null")
    except ValueError:
        return None
    return said if isinstance(said, dict) and isinstance(said.get("line"), str) else None


def _lasted(since: datetime | None, now: datetime) -> str:
    return (t(" — длилось {duration}, с {since}").format(duration=fmt_duration((now - since).total_seconds() / 60),
                                                         since=stamp(since)) if since else "")


def _red_gone(title: str, said: dict, status: dict | None, now: datetime) -> str | None:
    """«✅ Zima · Time Machine Nastya: снова не 🔴 …» for the 🔴 line said
    before; None while the report still has it 🔴."""
    item = next((i for i in (status or {}).get("items", []) if i["name"] == said["line"]), None)
    if item and item["level"] == "critical":
        return None
    return t("✅ {title} · {line}: снова не 🔴{now}. Было: {was}{lasted}.").format(
        title=esc(title), line=esc(said["line"]), lasted=_lasted(parse_iso_utc(said.get("since")), now),
        now=f" — {esc(item['text'])}" if item and item["text"] else "",
        was=esc(said.get("text") or said["line"]))


async def _watch_report(job: heartbeats.Job, last: datetime | None, now: datetime):
    """A report that comes without its mark says why: its 🔴 line — the
    headline names it and rings, like any 🔴 — or, with no 🔴, that the
    work stopped finishing (🟠). Once per line; a 🔴 line that goes —
    whether the mark is back or another alert takes its place (then in
    that alert) — gets its «✅ … снова не 🔴» with how long it lasted, the work its «✅ … снова
    доводит». A job that goes silent meanwhile keeps the flag: back with
    the same line, it is not said again."""
    key = f"hb_report:{job.name}"
    said = _said_report(await get_state(key))
    status = await heartbeats.job_status(job.name) if (job.reporting or said) else None
    title = servers.plain_title(heartbeats.status_title(job, status)).split(" · ")[0] if status else job.name
    if job.reporting:
        red = heartbeats.red_item(status)
        line, words = (red["name"], red["text"]) if red else ("", job.state)
        if said and said["line"] == line:
            if said.get("text") != words:    # 49 → 50 days: the recovery says the last words
                await set_state(key, json.dumps({**said, "text": words}, ensure_ascii=False))
            return
        # The 🔴 said before is closed in the same message as what replaced it: two
        # messages would part under mute — the next 🔴 rings at once, the ✅ waits.
        gone = _red_gone(title, said, status, now) if said and said["line"] else None
        closed = ["", gone] if gone else []
        # The work has not finished since the last mark; a 🔴 line is new from the first word about it.
        since = (last or now) if not line or not said else now
        if red:
            others = [i for i in status["items"] if i["level"] != "ok" and i is not red][:3]
            text = "\n".join([
                t("🔴 {title} · {state}").format(title=esc(title), state=esc(job.state)),
                t("«{job}» на связи, но пока в его отчёте 🔴, он не говорит, что всё в порядке — нужно сделать то, о чём строка.").format(job=esc(job.name)),
                *closed,    # above the rest of the report: clip() cuts from the end, and this is said once
                *([""] + [t("Ещё в отчёте:")] + [f"{heartbeats.STATUS_ICONS[i['level']]} {esc(i['name'])} — {esc(i['text'])}" for i in others]
                  if others else []),
                "", t("Починишь — следующий отчёт придёт без 🔴, и я напишу.")])
            priority = Priority.CRITICAL
            kb = (InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
                      text=t("📋 Отчёт {name}").format(name=title), callback_data=f"blk:seen:{job.name}")]])
                  if len(f"blk:seen:{job.name}".encode()) <= 64 else None)
        else:
            head = t("🟠 «{job}» {state}, а должна завершаться {rhythm}.").format(
                job=esc(job.name), state=job.state, rhythm=heartbeats.every(job.interval))
            # What the report itself complains of is the reason, when it names one.
            named = [f"🟠 {esc(i['name'])} — {esc(i['text'])}" for i in (status or {}).get("items", [])
                     if i["level"] == "warning"][:3]
            todo = "\n".join([t("В её отчёте:"), *named]) if named else t("Посмотри её лог и запусти вручную.")
            text = Brief("\n".join([
                head, t("Отчёт приходит — значит, «{job}» работает, но сама работа не доходит до конца.").format(job=esc(job.name)),
                "", todo, *closed]), "\n".join([head, "", todo, *closed]))
            priority, kb = Priority.NORMAL, heartbeat_keyboard([job.name], seen={job.name})
        if await notifier.send(text, priority, reply_markup=kb, opens=key):
            await set_state(key, json.dumps({"line": line, "text": words,
                                             "since": since.isoformat(timespec="seconds")}, ensure_ascii=False))
    elif said and job.icon == "✅":
        if said["line"]:
            text = _red_gone(title, said, status, now)
            if text is None:
                await set_state(key, None)   # marks again with the 🔴: the sender says it itself
                return
        else:
            text = t("✅ «{job}» снова доводит работу до конца{lasted}.").format(
                job=esc(job.name), lasted=_lasted(parse_iso_utc(said.get("since")), now))
        if await notifier.send(text, Priority.NORMAL, closes=key):
            await set_state(key, None)


# ── Bot-host monitoring ──────────────────────────────────────────────────────

_DISK_RANK = {"warning": 1, "critical": 2, "1": 1}     # "1" — the flag older versions wrote
_disk_level_unsaved: str | None = None                 # the level said when the flag could not be written
# «✅ снова в норме» only this far below the threshold: 84 % ↔ 86 % would
# otherwise be a pair of messages every 30 minutes.
DISK_CLEAR_MARGIN = 5


async def run_host_checks():
    global _disk_level_unsaved
    result = await check_disk()
    already = await get_state("disk_alerted") or _disk_level_unsaved
    cleaned = result["cleaned"]
    if cleaned and cleaned["bytes"]:
        # Every prune is said, with what it removed — never a silent deletion.
        await notifier.send(
            t("💾 Диск был заполнен на {pct}% — удалил в docker висячие слои образов ({layers}) и кэш сборки старше "
              "суток ({caches}): −{gb} GB, сейчас {after}%. Остановленные контейнеры и образы с тегами не трогаю; "
              "следующая очистка — не раньше чем через 12 ч.").format(
                pct=result["pct"], layers=cleaned["layers"], caches=cleaned["caches"],
                gb=f"{cleaned['bytes'] / 1e9:.1f}", after=result["pct_after"]))
        if result["pct_after"] < settings.disk_alert_pct():
            _disk_level_unsaved = None
            await set_state("disk_alerted", None)
            return
    if result["over_threshold"]:
        # 🟠 at the threshold, 🔴 when writes are about to fail: a rise is a new message.
        level = "critical" if result["pct_after"] >= DISK_CRITICAL_PCT else "warning"
        if _DISK_RANK[level] > _DISK_RANK.get(already or "", 0):
            expl = humanize.explanation("disk")
            useless = ("\n\n" + t("Почистить docker было нечего: место занимают не образы — смотри тома и логи "
                                   "(docker system df).") if cleaned is not None and not cleaned["bytes"] else "")
            # Percent and gigabytes are both measured after the prune, so they agree.
            head = (t("{icon} {disk} заполнен на {pct}% ({used} из {total} GB).").format(
                        icon=humanize.level_icon(level), disk=t(result["label"]), pct=result["pct_after"],
                        used=result["used_gb_after"], total=result["total_gb"])
                    + (t(" Почистить docker сам не смог: Docker не отвечает.") if result.get("cleanup_failed") else ""))
            steps = esc(humanize.steps_block(expl)) + useless
            full = (f"{head}\n{expl.meaning}\n\n"
                    + t("Что это обычно значит: {cause}.").format(cause=esc(expl.cause)) + f"\n\n{steps}")
            sent = await notifier.send(full if level == "critical" else Brief(full, f"{head}\n\n{steps}"),
                                       notifier.priority_for(level), opens="disk")
            if sent:
                try:
                    await set_state("disk_alerted", level)
                    _disk_level_unsaved = None
                except sqlite3.OperationalError as e:
                    # The flag lives on the full volume: remember it here, or 🔴 rings every 30 min.
                    health.db_write_failed(e)
                    _disk_level_unsaved = level
    elif already and result["pct"] <= settings.disk_alert_pct() - DISK_CLEAR_MARGIN:
        _disk_level_unsaved = None
        await set_state("disk_alerted", None)
        await notifier.send(t("✅ {disk} снова в норме: {pct}%. Ничего делать не нужно.").format(
            disk=t(result["label"]), pct=result["pct"]), closes="disk")


async def run_container_watch():
    """One message per change, never one per tick (the watch runs every 10
    minutes): broken — 🔴 once, it rings through mute; back to work — ✅ only
    after HEALTHY_RESET of health in a row, so a flapping container is not a
    page every 20 minutes; a missing container and a silent Docker — 🟠 once.
    A restart whose verdict the run could not wait for is said as that (🟠),
    and the verdict comes with the next look."""
    for e in await watch_containers():
        with _isolated(f"Container alert for {e.get('name', 'docker')}"):
            if e.get("api_down"):
                await _container_note("docker_api_down", True, t(
                    "🟠 Не могу достучаться до Docker на сервере бота — автоперезапуск контейнеров и очистка "
                    "диска сейчас не работают: сокет Docker принадлежит группе root: нужна "
                    "<code>ALLOW_ROOT_GROUP_SOCKET=1</code> в .env или отфильтрованный доступ через "
                    "socket-proxy (docs/SETUP.md).")
                    if e["mounted"] and config.docker_socket_root_group else t(
                    "🟠 Не могу достучаться до Docker на сервере бота — автоперезапуск контейнеров и очистка "
                    "диска сейчас не работают. Обычно помогает перезапуск контейнера бота: "
                    "<code>docker compose up -d</code> (сокет смонтируется заново).")
                    if e["mounted"] else t(
                    "🟠 AUTORESTART_CONTAINERS задан, но сокет Docker в контейнер бота не смонтирован — "
                    "автоперезапуск не работает. Как подключить: «🔌 Подключения» → «🐳 Docker на хосте»."))
                return
            await _container_note("docker_api_down", False, t("✅ Docker на сервере бота снова отвечает."))
            name = e["name"]
            label = esc(name)
            if e.get("missing"):
                await _container_note(f"container_missing:{name}", True, t(
                    "🟠 Сервис «{label}» из AUTORESTART_CONTAINERS не найден в Docker: проверь имя "
                    "(<code>docker ps -a</code>) — контейнер могли переименовать или удалить.").format(label=label))
                continue
            await _container_note(f"container_missing:{name}", False, None)
            key = f"container_alerted:{name}"
            unverified_key = f"container_unverified:{name}"
            if e.get("healthy"):
                # The verdict the last run could not wait for: the container came up.
                await _container_note(unverified_key, False,
                                      t("✅ Сервис «{label}» на сервере бота заработал после перезапуска. "
                                        "Ничего делать не нужно.").format(label=label))
                if e["healthy_for"] >= HEALTHY_RESET:
                    await set_state(f"container_gave_up:{name}", None)
                    if await get_state(key):
                        await set_state(key, None)
                        await notifier.send(t("✅ Сервис «{label}» на сервере бота снова работает. "
                                              "Ничего делать не нужно.").format(label=label))
                continue
            if e.get("waiting"):
                continue
            if e.get("gave_up"):
                await _container_note(unverified_key, False, None)
                if not await get_state(f"container_gave_up:{name}"):
                    # Rings only if this episode has not rung yet (every restart «helped» for a while).
                    paged = await get_state(key)
                    sent = await notifier.send(
                        t("{icon} Сервис «{label}» на сервере бота {problem}. Перезапускал его {n} раза — не помогает, "
                          "больше сам не трогаю: нужен человек.").format(
                            icon="🟠" if paged else "🔴", label=label, problem=esc(t(e["problem"])), n=RESTART_BUDGET)
                        + f"\n\n{_container_steps(name)}",
                        Priority.NORMAL if paged else Priority.CRITICAL)
                    if sent:
                        await set_state(f"container_gave_up:{name}", "1")
                        await set_state(key, "1")
                continue
            if e.get("unverified"):
                # Restarted, but the run's budget ran out while the container was still
                # starting: not «still broken» — «no verdict yet», the next look tells.
                await _container_note(unverified_key, True, t(
                    "🟠 Сервис «{label}» на сервере бота {problem}. Перезапустил его, но дождаться, "
                    "заработал ли он, в этот раз не успел — он ещё запускается. Посмотрю через 10 минут "
                    "и скажу, чем кончилось.").format(label=label, problem=esc(t(e["problem"]))))
                continue
            await _container_note(unverified_key, False, None)
            if e["restarted"] and e["ok_after"]:
                await set_state(key, None)
                await notifier.send(t("✅ Сервис «{label}» на сервере бота снова работает — перезапустил его сам "
                                      "(было: {problem}). Ничего делать не нужно.").format(label=label, problem=esc(t(e["problem"]))))
            elif not await get_state(key):
                expl = humanize.explanation("container")
                # Not restarted because the owner said so (the «🔁» switch, the pause): the
                # container is still down, and the owner hears that — and why nothing was done.
                verdict = (t("Перезапустил, но он всё ещё нездоров.") if e["restarted"]
                           else t("Сам больше не перезапускаю: {why}. Нужен человек.").format(why=esc(t(e["skipped"])))
                           if e.get("skipped") else t("Перезапустить не удалось."))
                sent = await notifier.send(
                    t("🔴 Сервис «{label}» на сервере бота {problem}. {verdict}").format(
                        label=label, problem=esc(t(e["problem"])), verdict=verdict)
                    + f"\n{expl.meaning}\n\n{_container_steps(name)}",
                    Priority.CRITICAL)
                if sent:
                    await set_state(key, "1")


async def _container_note(key: str, on: bool, text: str | None):
    """A state said once: when it starts (text) — and, if a text is given for
    the way back, when it ends."""
    was = await get_state(key)
    if on and not was:
        if await notifier.send(text, opens=key):
            await set_state(key, "1")
    elif not on and was:
        await set_state(key, None)
        if text:
            await notifier.send(text, closes=key)


def _container_steps(name: str) -> str:
    """«Что делать» with commands ready to copy: the real name instead of «<имя>»."""
    steps = (re.sub(r"docker (\w+) &lt;(?:имя|name)&gt;",
                    lambda m: f"<code>docker {m.group(1)} {esc(name)}</code>", esc(s))
             for s in humanize.explanation("container").steps)
    return t("Что делать:") + "\n" + "\n".join(f"• {s}" for s in steps)


# ── Escalation ───────────────────────────────────────────────────────────────

ACK_UNTIL_UP = "until_up"          # ack:<incident> — «👀 Не напоминать», until the site is up
ESCALATION_MAX_MIN = 240           # 30 → 60 → 120 → 240, then every 4 h
ESCALATION_QUIET_MIN = 120         # in quiet hours not more often than every 2 h


def escalation_step(sent: int, repeat_min: int) -> int:
    """Minutes to wait after the `sent`-th escalation of an incident."""
    step = min(repeat_min * 2 ** sent, ESCALATION_MAX_MIN)
    return max(step, ESCALATION_QUIET_MIN) if notifier.in_quiet_hours() else step


def _quiet_button(incident_id: int) -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton(text=t("👀 Знаю, не напоминать"), callback_data=f"inc_quiet:{incident_id}:a")]


def _escalation_head(inc: dict, age_min: float, every: str, label: str | None = None) -> str:
    """The first lines of a reminder: how long and why. label — a name for
    the site instead of site_label (the helpers' copy)."""
    if (inc.get("message") or "").startswith("Bad content: "):
        # The site opens; its text is wrong — not «лежит», not «поднимется».
        api = is_api_check(inc["url"], inc.get("http_method"))
        return (f"🔴 {esc(incident_line(inc, label))}\n"
                + (t("Так уже {duration}. Проверяю {every} и напишу, когда в ответе снова будет как надо.") if api
                   else t("Так уже {duration}. Проверяю {every} и напишу, когда на странице снова будет как надо.")).format(
                    duration=fmt_duration(age_min), every=every))
    cause = humanize.describe_error((inc.get("message") or "").removeprefix("Site down: "))
    return (t("🔴 {label} лежит уже {duration}: {cause}").format(
                label=esc(label or site_label(inc["url"])), duration=fmt_duration(age_min), cause=esc(cause))
            + "\n" + t("Проверяю {every} и напишу, как только поднимется.").format(every=every))


async def run_escalation_watch():
    """Re-alert about an unresolved DOWN site with a growing pause (30 → 60
    → 120 → 240 min, in quiet hours not more often than every 2 h) —
    bypasses mute: a dead site must not be forgettable, but neither must it
    page every 30 minutes all night. Availability only: paging about an
    expiring cert would train the user to ignore alerts. «🔧 Я чиню» snoozes
    it for maintenance.FIX_MINUTES, «👀 Знаю, не напоминать» until the site
    is up; a flapping site gets the hourly 🟠 instead; the helpers get the
    first reminder only; a site whose last planned check opened is not
    «лежит» — its ✅ is a check away."""
    repeat_min = settings.escalation_repeat_min()
    if repeat_min <= 0:     # 0 = off, as .env.example promises; a negative one is not «every 5 minutes»
        return
    if await netcheck.outage_since():
        return              # «лежит уже …» without a network is a guess; it would only pile up in the outbox
    now = datetime.now(UTC)
    due: list[tuple[dict, int]] = []     # (incident, reminders sent so far) — all the filters passed
    for inc in await get_active_incidents():
        with _isolated(f"Escalation of incident #{inc['id']}"):
            if inc["severity"] != "critical" or inc["check_type"] != "availability":
                continue
            created = parse_sqlite_utc(inc["created_at"])
            if not created or (now - created) < timedelta(minutes=repeat_min):
                continue
            acked = await get_state(f"ack:{inc['id']}")
            if acked == ACK_UNTIL_UP or ((until := parse_iso_utc(acked)) and until > now):
                continue
            if await _flapped_recently(inc["id"], now):
                continue        # the hourly 🟠 «мигает» covers it
            sent_n = int((await get_state(f"escalated_n:{inc['id']}") or "0").strip() or 0)
            last = parse_iso_utc(await get_state(f"escalated:{inc['id']}"))
            if last and (now - last) < timedelta(minutes=escalation_step(sent_n, repeat_min)):
                continue
            if await get_state(f"{notifier.HELD}{inc['id']}"):
                continue        # held by a pause or a window: release_held says it first, once
            announced = await notifier.announced_at(inc["id"])
            if announced and (now - announced) < timedelta(minutes=repeat_min):
                continue        # the held alert was just said — no repeat on its heels
            if await get_recent_check_statuses(inc["site_id"], "availability", limit=1,
                                               scheduled_only=True) == ["ok"]:
                continue        # it answered: the next good answer closes the incident
            due.append((inc, sent_n))
    # Several sites still down at once: one reminder (GROUP_FROM) — a site
    # on «🔧» or in planned work is left out, as notifier would drop it.
    if len(due) >= GROUP_FROM:
        due = [(inc, n) for inc, n in due if not await maintenance.is_paused(inc["site_id"])]
    if len(due) >= GROUP_FROM:
        with _isolated("Escalation of several incidents"):
            await _escalate_group(due, now)
        return
    for inc, sent_n in due:
        with _isolated(f"Escalation of incident #{inc['id']}"):
            await _escalate_one(inc, sent_n, now)


async def _escalate_one(inc: dict, sent_n: int, now: datetime):
    site = await get_site(inc["site_id"]) or {}
    every = humanize.every_minutes(_interval_min(site))
    # «лежит уже …» counts from the first failed check; whether it is
    # time to remind is still measured from the alert (created_at).
    age_min = (now - (incident_start(inc) or parse_sqlite_utc(inc["created_at"]) or now)).total_seconds() / 60
    api = is_api_check(inc["url"], inc.get("http_method"))
    content = (inc.get("message") or "").startswith("Bad content: ")
    back = ((t("«✅ в ответе снова как надо»") if api else t("«✅ на странице снова как надо»")) if content
            else t("«✅ поднялся»"))
    kb = alert_actions_keyboard(inc["url"], inc["site_id"], inc["id"],
                                hosting=await get_state(f"hosting:{inc['site_id']}"), api=api)
    kb = InlineKeyboardMarkup(inline_keyboard=[*kb.inline_keyboard, _quiet_button(inc["id"])])
    # The helpers get the first reminder only (it is still «сайт лёг»):
    # the public name of the site and no talk of buttons they do not have.
    text = (f"{_escalation_head(inc, age_min, every)}\n\n"
            + t("Чинишь — «🔧 Я чиню», замолчу на {length}. "
                "Знаешь и ждёшь — «👀 Знаю, не напоминать»: следующее сообщение будет {back}.").format(
                length=maintenance.fix_length(), back=back))
    sent = await notifier.send(
        text, Priority.CRITICAL, site_id=inc["site_id"], always_ring=True, reply_markup=kb,
        to_helpers=sent_n == 0,
        helper_text=_escalation_head(inc, age_min, every, helper_label(inc["url"], inc.get("http_method"))))
    await _remember_alert(inc["id"], sent, text)
    if sent:
        await set_state(f"escalated:{inc['id']}", now.isoformat())
        await set_state(f"escalated_n:{inc['id']}", str(sent_n + 1))


def _still_down(inc: dict, now: datetime) -> str:
    age = fmt_duration((now - (incident_start(inc) or now)).total_seconds() / 60)
    content = (inc.get("message") or "").startswith("Bad content: ")
    return (t("так уже {duration}") if content else t("лежит уже {duration}")).format(duration=age)


async def _escalate_group(due: list[tuple[dict, int]], now: datetime):
    """One reminder about several sites still down: the sites with how long,
    «🔧 Я чиню все» for all of them. The helpers get it like a first
    reminder — when it is the first for any of the sites — by the public
    names, without the talk of buttons."""
    incs = [inc for inc, _ in due]
    gid = incs[0]["id"]
    await set_state(f"alert_group:{gid}", json.dumps([inc["id"] for inc in incs]))

    def body(label) -> str:
        lines = [f"• {esc(label(inc))} — {_still_down(inc, now)}" for inc in incs]
        return (t("🔴 Всё ещё не открываются {sites}:").format(sites=_sites_n(len(incs))) + "\n" + "\n".join(lines)
                + "\n" + t("Продолжаю проверять и напишу, как только поднимутся."))
    sent = await notifier.send(
        clip(body(lambda inc: site_label(inc["url"])) + "\n\n" + t("Если ты уже чинишь — нажми «🔧 Я чиню все».")),
        Priority.CRITICAL, always_ring=True, reply_markup=group_keyboard(gid),
        to_helpers=any(n == 0 for _, n in due),
        helper_text=clip(body(lambda inc: helper_label(inc["url"], inc.get("http_method")))))
    if sent:
        for inc, sent_n in due:
            await set_state(f"escalated:{inc['id']}", now.isoformat())
            await set_state(f"escalated_n:{inc['id']}", str(sent_n + 1))


# ── The bot's own downtime ───────────────────────────────────────────────────

DOWNTIME_NOTE_MIN = 10      # a redeploy takes a minute or two; longer is worth a word
LATE_MORNING_UNTIL = 21     # a missed morning report still comes, but not at night


async def run_alive():
    """A mark every minute: after a restart, the gap since the last one is
    how long nobody was watching. The same write probes the database: when
    writes fail, the owner hears it straight from Telegram."""
    try:
        await set_state("alive_at", datetime.now(UTC).isoformat())
    except sqlite3.OperationalError as e:
        health.db_write_failed(e)
    await report_db_health()


def _db_failure_text(error: str) -> str:
    low = error.lower()
    if "full" in low:
        why, fix = (t("на диске с базой кончилось место"),
                    t("освободи место на этом диске (например, старые копии в data/backups) или увеличь его"))
    elif "locked" in low:
        why, fix = (t("базу держит другая программа"),
                    t("закрой программу, которая открыла файл базы (sqlite3, второй экземпляр бота), "
                      "или перезапусти бота"))
    else:
        why, fix = t("база не принимает запись"), t("посмотри логи бота и место на диске")
    return (t("🔴 Не могу записать в базу: {why}.\n"
              "Проверки идут и тревоги приходят, но история не сохраняется, а то, что Telegram "
              "не принял, держу только в памяти до перезапуска.\n\n"
              "Что сделать: {fix}.").format(why=why, fix=fix) + _tech_line(error))


async def report_db_health():
    """«Не могу записать в базу» — past the outbox (it lives in that very
    database), at most once an hour while it lasts; one «✅» after."""
    if health.db_alert_due():
        if await notifier.send_direct(_db_failure_text(health.db_error())):
            health.mark_db_alerted()
    elif health.db_recovery_due() and await notifier.send(
            t("✅ База снова записывается: история проверок и очередь сообщений работают. "
              "Ничего делать не нужно.")):
        health.mark_db_recovery_said()


# Daily jobs worth running late rather than not at all: a restart (an image
# update, a Dependabot merge — those land at 08:04–08:13 Moscow time) or a
# clock step across their time used to skip them for the day.
CATCH_UP = ("retention", "db_backup", "seo_checks", "index_checks", "card_pictures", "ssl_checks",
            "domain_checks", "visitor_checks", "morning_report", "evening_report", "weekly_report")
# After a restart these run anyway, from their «soon» twins in setup_scheduler.
_SOON_AFTER_START = frozenset({"card_pictures", "visitor_checks"})
CATCH_UP_WITHIN = timedelta(hours=12)
_catch_up_tasks: set[asyncio.Task] = set()


def _last_due(trigger, now: datetime, within: timedelta) -> datetime | None:
    """The latest time the trigger fired (or should have) in (now - within, now].
    Read without the trigger's jitter: a random 0–120 s must not make a run
    that just finished look older than its planned time (a second run)."""
    if getattr(trigger, "jitter", None):
        trigger = copy.copy(trigger)
        trigger.jitter = None
    t = trigger.get_next_fire_time(None, now - within)
    last = None
    while t is not None and t <= now:
        last = t
        t = trigger.get_next_fire_time(t, t + timedelta(seconds=1))
    return last


async def _run_catch_up(job_id: str, fn, due: datetime, **kwargs):
    """The late run itself — unless the job ran since it was planned (its own
    cron fired within misfire_grace_time, a «soon» twin): one run, not two."""
    ran = parse_iso_utc(await get_state(f"last_run:{job_id}"))
    if ran is not None and ran >= due:
        logger.info("Catch-up of %s skipped: it ran at %s", job_id, ran)
        return
    await fn(**kwargs)


async def catch_up_missed(now: datetime, last_alive: datetime | None = None, *,
                          skip: frozenset[str] = frozenset(), min_late: timedelta = timedelta(0)):
    """Run late the daily jobs whose time passed without a run — judged by
    when each one last finished (last_run:<job>), not by how long the bot
    was away. A job never marked yet (the first start of this version) is
    judged by when the bot was last alive; the very first start catches up
    nothing. min_late: a run due less than this ago is APScheduler's own to
    make up (misfire_grace_time) — not planned twice."""
    if _scheduler is None:
        return
    specs = _cron_specs()
    for i, job_id in enumerate(CATCH_UP):
        if job_id in skip:
            continue
        fn = getattr(_scheduler.get_job(job_id), "func", None)
        due = _last_due(_cron(**specs[job_id]), now, CATCH_UP_WITHIN)
        ran = parse_iso_utc(await get_state(f"last_run:{job_id}")) or last_alive
        if fn is None or due is None or ran is None or ran >= due or now - due < min_late:
            continue
        if job_id == "morning_report" and to_local(now).hour >= LATE_MORNING_UNTIL:
            continue                                   # a missed morning report still comes, but not at night
        late = job_id == "morning_report" and now - due > timedelta(minutes=DOWNTIME_NOTE_MIN)
        logger.info("Catching up %s: due at %s, last ran %s", job_id, due, ran)
        _scheduler.add_job(_run_catch_up, DateTrigger(run_date=now + timedelta(seconds=60 + 30 * i), timezone=UTC),
                           args=[job_id, fn, due], kwargs={"late": True} if late else {},
                           id=f"catchup:{job_id}", replace_existing=True, misfire_grace_time=600)


def clock_stepped(seconds: float):
    """The wall clock stepped (NTP right after a boot, a resumed VM, a hand
    edit). Interval jobs count their next run on the wall clock: after a step
    back every one of them would wait out the whole step — move them back by
    it. After a step forward the daily jobs whose time was jumped over run
    late; what fell inside misfire_grace_time APScheduler makes up itself."""
    if _scheduler is None:
        return
    now = datetime.now(UTC)
    if seconds < 0:
        for job in _scheduler.get_jobs():
            if isinstance(job.trigger, IntervalTrigger) and job.next_run_time:
                job.modify(next_run_time=max(now, job.next_run_time + timedelta(seconds=seconds)))
        _next_avail_check.clear()       # per-site due times are on the wall clock too
        return
    task = asyncio.get_running_loop().create_task(
        catch_up_missed(now, now - timedelta(seconds=seconds), min_late=timedelta(seconds=600)))
    _catch_up_tasks.add(task)
    task.add_done_callback(_catch_up_tasks.discard)


async def catch_up_after_restart():
    """Once at startup. While the bot was gone its silence did not mean
    «всё в порядке» — a pause longer than a redeploy is said out loud, and
    the daily jobs that fell into it run late rather than not at all."""
    if _failed_jobs:
        await notifier.send(t("⚠️ Не смог запустить по расписанию: {jobs}. Остальное работает. Подробности — в логе бота.").format(
            jobs=esc(", ".join(t(_JOB_TITLES.get(job_id, job_id)) for job_id in _failed_jobs))))
    last = parse_iso_utc(await get_state("alive_at"))
    now = datetime.now(UTC)
    # The gap is taken out of the tasks' silence: the bot heard nothing in it.
    await heartbeats.note_downtime(last, now)
    await run_alive()
    await catch_up_missed(now, last, skip=_SOON_AFTER_START)
    if not last or now - last < timedelta(minutes=DOWNTIME_NOTE_MIN) or _scheduler is None:
        return
    # After the scheduler's first look at the sites (the tick comes at +60 s),
    # so the line repeats the monitor's verdict instead of guessing.
    _scheduler.add_job(_report_downtime, DateTrigger(run_date=now + timedelta(seconds=90), timezone=UTC),
                       args=[last, now], id="downtime_note", replace_existing=True)


async def _report_downtime(start: datetime, end: datetime):
    minutes = (end - start).total_seconds() / 60
    lines = [t("⏸ Меня не было {duration} ({start}–{end}): всё это время я не следил за сайтами и не смог бы "
               "ничего сообщить. Сейчас снова на посту.").format(
        duration=fmt_duration(minutes), start=stamp(start, minutes >= 20 * 60), end=stamp(end, minutes >= 20 * 60))]
    sites = await get_all_sites()
    if sites:
        # The monitor's own verdict (threshold, second opinion), not one more
        # probe of a network that may not be up yet after a reboot.
        down_ids = {i["site_id"] for i in await get_active_incidents() if i["check_type"] == "availability"}
        down = [esc(site_label(s["url"])) for s in sites if s["id"] in down_ids]
        unsure = [esc(site_label(s["url"])) for s in sites if s["id"] not in down_ids
                  and ((await get_last_check(s["id"], "availability")) or {}).get("status") not in (None, "ok")]
        if down:
            lines.append(t("🔴 Сейчас недоступно: {sites}.").format(sites=", ".join(down)))
        if unsure:
            lines.append(t("⚠️ С первой попытки не открылись: {sites} — перепроверяю, напишу, если не поднимутся.").format(
                sites=", ".join(unsure)))
        if not down and not unsure:
            lines.append(t("✅ Сейчас всё работает: {n} из {total}.").format(n=len(sites), total=len(sites)))
    await notifier.send("\n".join(lines), Priority.NORMAL)


# ── Self-maintenance ─────────────────────────────────────────────────────────

async def run_self_heartbeat():
    """Mark in with the external watchdog (healthchecks.io etc.) and keep
    its answer: the morning report and the main screen say whether it is
    on watch. Half an hour of refused marks is said once — a watchdog that
    does not take them would stay silent when the bot dies."""
    url = integrations.self_heartbeat_url()
    if not url:
        return
    problems = health.problems()
    if problems:
        # While the bot cannot do its job the watchdog must see it as down:
        # no mark this time — it raises the alarm on its own schedule.
        logger.error("Not marking in with the watchdog: %s", ", ".join(problems))
        return
    rec = await heartbeats.record_watchdog(await heartbeats.ping_watchdog(url))
    name = esc(heartbeats.watchdog_name(url))
    failing = heartbeats.failing_minutes(rec)
    alerted = await get_state("watchdog_alerted")
    if failing >= heartbeats.WATCHDOG_ALERT_MIN and not alerted:
        sent = await notifier.send(
            t("🟠 Сторож {name} не на связи уже {duration}: {why}. Пока так, если я упаду, тебе никто не напишет.\n\n"
              "Что делать: открой {name} и проверь, что check на месте. Удалил его или ссылка поменялась — "
              "вставь новую: кнопка ниже.").format(name=name, duration=fmt_duration(failing), why=esc(rec.get("error"))),
            reply_markup=_watchdog_kb(), opens="watchdog")
        if sent:
            await set_state("watchdog_alerted", "1")
    elif not failing and alerted:
        await set_state("watchdog_alerted", None)
        await notifier.send(t("✅ Сторож {name} снова на связи. Ничего делать не нужно.").format(name=name),
                            closes="watchdog")


def _watchdog_kb() -> InlineKeyboardMarkup:
    """«onb:watchdog» answers below the message (handlers.setup): the alert
    and the digest stay as they were."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t("🛡 Подключить сторожа"), callback_data="onb:watchdog")]])


@_once("retention", mark=True)
async def run_retention():
    # No try/except: a failure reaches the job listener (one message to the
    # owner) and the log keeps its traceback.
    n = await rollup_old_checks(config.retention_days)
    if n:
        logger.info("Retention: rolled up %d old check rows", n)
    # Separate from the rollup, which returns early when there are no old
    # checks: visitors' messages, resolved incidents and old rollups go too.
    purged = {table: count for table, count in (await purge_old_rows()).items() if count}
    if purged:
        logger.info("Retention: deleted %s", ", ".join(f"{count} {table}" for table, count in purged.items()))


def _backups_dir() -> str:
    return os.path.join(os.path.dirname(config.db_path) or ".", "backups")


def _backup_files() -> list[str]:
    d = _backups_dir()
    if not os.path.isdir(d):
        return []
    return sorted(f for f in os.listdir(d) if f.startswith("bot-") and f.endswith(".db"))


def backup_info() -> tuple[str, datetime] | None:
    """(path, when) of the freshest local backup, or None before the first."""
    files = _backup_files()
    if not files:
        return None
    path = os.path.join(_backups_dir(), files[-1])
    return path, datetime.fromtimestamp(os.path.getmtime(path), UTC)


@_once("db_backup", mark=True)
async def run_db_backup() -> bool:
    """Nightly local DB backup with rotation. True when the copy was written."""
    try:
        os.makedirs(_backups_dir(), mode=0o700, exist_ok=True)
        path = os.path.join(_backups_dir(), f"bot-{datetime.now(UTC):%Y%m%d}.db")
        await backup_db(path)
        for stale in _backup_files()[:-max(1, config.db_backup_keep)]:
            with contextlib.suppress(FileNotFoundError):
                os.remove(os.path.join(_backups_dir(), stale))
        logger.info("DB backup written: %s", path)
        return True
    except Exception as e:
        logger.exception("DB backup failed")
        await notifier.send(t("🟠 Не удалось сохранить резервную копию базы бота. Проверь место на диске.")
                            + _tech_line(str(e)))
        return False


# What the Bot API lets a bot send, and what it lets a bot download (a copy
# sent back to restore from) — taken as decimal megabytes, to be safe.
# Source: the aiogram 3 docstrings, which quote the Bot API — «Bots can
# currently send files of any type of up to 50 MB in size»
# (aiogram/methods/send_document.py) and «bots can download files of up to
# 20MB in size» (aiogram/methods/get_file.py).
TG_SEND_LIMIT = 50_000_000
TG_DOWNLOAD_LIMIT = 20_000_000
_share_lock = asyncio.Lock()


async def send_copy_to_owner(caption: str) -> str | None:
    """A fresh copy without tokens and secrets (db.database.shareable_copy)
    for the owner's private chat. None when sent; otherwise why not.
    Its own file: the nightly copies stay as they were, and the rotation
    and the screens (`_backup_files`, bot-*.db) never see it."""
    async with _share_lock:
        os.makedirs(_backups_dir(), mode=0o700, exist_ok=True)
        path = os.path.join(_backups_dir(), f"share-{datetime.now(UTC):%Y%m%d-%H%M%S}.db")
        try:
            await shareable_copy(path)
            size = os.path.getsize(path)
            if size > TG_SEND_LIMIT:
                return t("копия весит {mb} МБ, а Telegram принимает от бота файлы до 50 МБ. "
                         "Полные ночные копии лежат на сервере: {dir}").format(mb=f"{size / 1e6:.0f}", dir=_backups_dir())
            if size > TG_DOWNLOAD_LIMIT:
                caption += "\n\n" + t("Файл {mb} МБ — больше 20 МБ, которые я могу скачать: прислать "
                                       "его мне обратно не получится. Восстановить можно на сервере: останови бота и "
                                       "положи файл на место bot.db.").format(mb=f"{size / 1e6:.0f}")
            return await notifier.send_document_to_owner(FSInputFile(path), caption)
        except Exception as e:
            logger.exception("Copy for the owner failed")
            return t("не получилось сделать копию ({error}) — чаще всего кончилось место на диске").format(error=type(e).__name__)
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.remove(path)


async def shareable_bytes() -> bytes:
    """The same copy as send_copy_to_owner, as bytes: for the server that
    takes it by its address (web.webhook handle_backup)."""
    async with _share_lock:
        os.makedirs(_backups_dir(), mode=0o700, exist_ok=True)
        path = os.path.join(_backups_dir(), f"pull-{datetime.now(UTC):%Y%m%d-%H%M%S}.db")
        try:
            await shareable_copy(path)
            return await asyncio.to_thread(Path(path).read_bytes)
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.remove(path)


# A server that took the copy this recently keeps it off the bot's host:
# the Sunday file in the chat is not needed then.
PULLED_FRESH_HOURS = 36


async def pulled_at() -> datetime | None:
    """When a server last took the copy by its address (handle_backup)."""
    return parse_iso_utc(await get_state("backup_pulled_at"))


async def send_db_backup_to_telegram():
    """Weekly: a copy of the database for the owner's private chat — the
    off-host copy with zero extra infrastructure. Without tokens and
    secrets, never into a group; it can be switched off in «🔔 Когда писать».
    Skipped while a server takes the copy every night (handle_backup)."""
    await todo.close(["weekly_copy"])        # last week's; said anew below if it fails again
    if not settings.weekly_backup():
        return
    pulled = await pulled_at()
    if pulled and datetime.now(UTC) - pulled < timedelta(hours=PULLED_FRESH_HOURS):
        return
    problem = await send_copy_to_owner(
        t("🗄 Еженедельная копия базы бота: сайты, настройки, история. Ключей подключений и секретов в ней "
          "нет — после восстановления на новом сервере подключения нужно будет ввести заново. Чтобы "
          "восстановить — пришли мне этот файл."))
    if problem:
        await todo.happened("weekly_copy", icon="🟠", section="copies", title=t("Еженедельная копия базы"),
                            words=t("не отправилась"), callback="blk:copies", todo=t("скачай её кнопкой в «💾 Копии»"))
        await notifier.send(t("🟠 Еженедельную копию базы не прислал: {why}.\n"
                              "Ночные копии на сервере целы. Попробовать ещё раз — 🏠 Главная → «💾 Копии» → "
                              "«💾 Скачать копию базы».").format(why=esc(problem)))


# ── Reports ──────────────────────────────────────────────────────────────────

async def _morning_extras(domain_results, incidents: list[dict]) -> list[str]:
    extras: list[str] = []
    sites = await get_all_sites()
    # One phrase for a clean week; a list only of the sites that went down.
    down, clean = [], 0
    for s in sites:
        stats = await get_uptime_over_days(s["id"], 7)
        if not stats["total_checks"]:
            continue
        if not stats["down_min"]:
            clean += 1
            continue
        down.append(f"• {esc(site_label(s['url']))} — {humanize.downtime(stats)}")
    if down:
        extras.append(t("📈 За неделю:") + "\n" + "\n".join(down) + ("\n" + t("• остальные — без сбоев") if clean else ""))

    # A certificate within 14 days and a domain within 30 are already on the
    # site line above; this line is only the early heads-up for domains.
    expiring = [t("домен {domain} через {days} дн.").format(domain=esc(r.domain), days=r.domain_info.days_left)
                for r in domain_results
                if r.domain_info and r.domain_info.days_left is not None
                and 30 < r.domain_info.days_left <= 60]
    if expiring:
        extras.append(t("🔜 Истекает: ") + "; ".join(expiring))

    # Search findings are open incidents and already listed above. This line
    # says only what that list cannot: all clear, or which audits failed.
    # API checks are not audited — a stale audit from before must not speak.
    pages = [s for s in sites if is_web_page(s["url"], s.get("http_method"))]
    first_audit = [s for s in pages if await get_state(f"seo_first_audit:{s['id']}")]
    listed = {i["site_id"] for i in incidents if i["check_type"] == "seo"} | {s["id"] for s in first_audit}
    seo_chips = []
    for s in pages:
        last = await get_last_check(s["id"], "seo")
        if not last:
            continue
        snap = await sitestatus.get(s["id"])
        status = last["status"]
        if (snap.get("seo") or {}).get("closed") and (snap["seo"].get("status") or "error") != "error":
            status = snap["seo"]["status"]   # closed on purpose after the audit: the snapshot already says so
        if status == "ok":
            continue
        if s["id"] not in listed:
            seo_chips.append(f"{esc(short_host(s['url']))} {_seo_chip(status, snap)}")
    if seo_chips:
        extras.append(t("🔎 Поиск и ИИ: ") + " · ".join(seo_chips))
    for s in first_audit:
        last = await get_last_check(s["id"], "seo")
        if last:
            n = ((await sitestatus.get(s["id"])).get("seo") or {}).get("improve") or 0
            verdict = (t("помех нет") if last["status"] == "ok" else
                       f"🟠 {n} {plural(n, 'помеха', 'помехи', 'помех')}" if last["status"] == "warning" else
                       t("🔴 сайт закрыт от поиска") if last["status"] == "critical" else t("⚠️ не смог проверить"))
            extras.append(t("🔎 Первый аудит {label} для поиска и ИИ: {verdict} — подробности в «🔎 Поиск и ИИ»").format(
                label=esc(site_label(s["url"])), verdict=verdict))
            await set_state(f"seo_first_audit:{s['id']}", None)      # said once

    try:
        line = await cf_audit.morning_line()
        if line:
            extras.append(line)
    except Exception:
        logger.exception("Cloudflare line of the morning report failed")

    try:
        disk = await check_disk(auto_cleanup=False)
        if disk["over_threshold"]:
            icon = humanize.level_icon("critical" if disk["pct"] >= DISK_CRITICAL_PCT else "warning")
            extras.append(t("{icon} Диск сервера: занято {pct}%").format(icon=icon, pct=disk["pct"]))
    except Exception as e:
        logger.warning("Disk stat for morning report failed: %s", e)
    return extras


def _seo_chip(status: str, snap: dict) -> str:
    """'🔴' · '🟠 3' · '⚠️' for the morning line."""
    if status == "critical":
        return "🔴"
    if status == "warning":
        return f"🟠 {(snap.get('seo') or {}).get('improve') or ''}".rstrip()
    return "⚠️"


async def _status_snapshot(report_type: str, extras: bool):
    """manage=False: a report is a read-only observer — it must never
    consume incident transitions that belong to the scheduled monitors."""
    urls = await get_active_site_urls()
    host_urls = await get_active_host_urls()
    availability = await check_all(urls, manage=False)
    ssl_results = await check_all_ssl(host_urls, manage=False)
    domain_results = await check_all_domains(host_urls, manage=False)
    incidents = await get_active_incidents()
    # The evening is always the short view; the morning — unless the owner
    # asked for «🌅 Каждый сайт». One set of «already said by a site line»
    # for the list of problems and for the «🔎 Поиск и ИИ» line: a 🟠 that
    # takes the slot of a down site's own incident must not come back there.
    short = report_type == "evening" or not settings.digest_full()
    said = problem_site_urls(availability, ssl_results, domain_results)
    listed, _ = digest_incidents(incidents, said)
    return format_compact_status_report(
        availability=availability, incidents=incidents,
        ssl_results=ssl_results, domain_results=domain_results, report_type=report_type,
        extras=await _morning_extras(domain_results, listed) if extras else None,
        watch=await _watch_lines(morning=extras, short=short), short=short)


def _watchdog_nag(short: bool) -> bool:
    """The full digest says «Внешнего сторожа нет» every morning; the short
    one once a week, on Mondays. The «🛡 Внешний сторож» button under the
    digest comes with that line, never without it."""
    return not short or now_local().weekday() == 0


async def _watch_lines(morning: bool, short: bool = False) -> list[tuple[str, bool]]:
    """Bots and tasks under the sites, a line each like a site's, and last
    the watchdog — the answer to «and if the bot itself goes down?». A
    silent task gets its «🔗 Подключить / 🗑 Удалить» buttons under the
    digest; a missing watchdog is mentioned in the morning only. short:
    only what needs the owner (and the Monday watchdog reminder)."""
    jobs = await heartbeats.job_states()
    lines: list[tuple[str, bool]] = []
    for j in jobs:   # what bots report comes first, a block of its own
        status = await heartbeats.job_status(j.name)
        if status:
            items = [(f"{icon} {esc(name)} — {esc(text)}", icon == "✅")
                     for icon, name, text in heartbeats.status_items(j, status)]
            # The title stays in a short digest whenever a line under it does.
            lines += [(f"{esc(heartbeats.status_title(j, status))}:", all(fine for _, fine in items)),
                      *items, ("", True)]
    # A 🔴 the report names is said once — in its block above.
    lines += [heartbeats.digest_line(j) for j in jobs if not (j.reporting and j.icon == "🔴")]
    w = await heartbeats.watchdog()
    if w or morning:
        lines.append(heartbeats.watchdog_digest_line(w))
    if short:
        nag = w is None and morning and _watchdog_nag(short)
        lines = [(line, fine) for line, fine in lines if not fine or (nag and line.startswith("🛡"))]
    return lines


def _recheck_button(site_id: int) -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton(text=t(RECHECK), callback_data=f"act:recheck:{site_id}")]


async def _problems_row() -> list[list[InlineKeyboardButton]]:
    """«🔴 Что не так (N)» for a digest: the list answers below it, the
    digest stays. A navigation sentence («🏠 Главная → …») is no button."""
    open_now = await get_active_incidents()
    if not open_now:
        return []
    icon = humanize.level_icon(humanize.worst_severity(i["severity"] for i in open_now))
    return [[InlineKeyboardButton(text=f"{icon} " + t("Что не так ({n})").format(n=len(open_now)),
                                  callback_data="menu_incidents:a")]]


def _with_rows(kb: InlineKeyboardMarkup | None, first: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup | None:
    rows = [*first, *(kb.inline_keyboard if kb else [])]
    return InlineKeyboardMarkup(inline_keyboard=rows) if rows else None


@_once("morning_report", mark=True)
async def send_morning_report(late: bool = False):
    full = settings.digest_full()
    if full:
        await _full_digest(late)
    else:
        await _morning_news()
    # The evening compares against this: it comes only for what is new since.
    # The report is out: a mark the disk refuses is a database problem
    # (health says so), not a broken report.
    try:
        if full:
            await _morning_news(after_digest=True)
        await set_state("morning_sent_at", datetime.now(UTC).isoformat(timespec="seconds"))
    except sqlite3.OperationalError as e:
        health.db_write_failed(e)


MORNING_THINGS = 8
MORNING_CHARS = 3400    # of one message, for its things: what is cut off has not been seen
_IN_DIGEST = ("site:", "mail:", "report:", "stale:", "job:")      # what the full digest has a line for


def _todo_button(icon: str, n: int) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=t("{icon} Разобрать дела ({n})").format(icon=icon, n=n), callback_data="todo:a")


async def _morning_news(after_digest: bool = False):
    """Only what is new in «📋 Дела» and has had no message of its own, and
    what the owner put off until today; nothing of the kind — nothing is
    sent. after_digest: less what the full digest has just said."""
    things, aside = await todo.waiting()
    back = await todo.tidy([x.key for x in (*things, *aside)])
    for s in await get_all_sites():     # its first audit is among the things now
        await set_state(f"seo_first_audit:{s['id']}", None)
    new = await todo.new(todo.seen(things))
    owed = {x.key for x in things if any(todo.concerns(b, x.key) for b in back)}
    await todo.remember((x.key, x.icon) for x in things if x.said and x.key not in owed)   # a message of its own has said it
    news = [x for x in things if x.key in new and (x.key in owed or not (x.said or after_digest and x.key.startswith(_IN_DIGEST)))]
    if not news:
        await todo.show(back)       # seen on a screen since
        return
    news = todo.fold(news)
    lines = [f"{i}. {todo.line(x)}" for i, x in enumerate(news[:MORNING_THINGS], 1)]
    while len(lines) > 1 and len("\n".join(lines)) > MORNING_CHARS:
        lines.pop()
    said, rest = news[:len(lines)], len(news) - len(lines)       # the rest is news still, until seen
    lines = [t("🌅 Новое к утру: {n}").format(n=len(news)), "", *lines]
    if rest:
        lines.append(t("… и ещё {n}").format(n=rest))
    kb = InlineKeyboardMarkup(inline_keyboard=[[_todo_button(things[0].icon, len(todo.fold(things)))]])
    if await notifier.send("\n".join(lines), Priority.DIGEST, reply_markup=kb):
        await todo.remember(named := todo.seen(said))
        unsaid = {x.key for thing in news for x in thing.each} - {key for key, _ in named}
        await todo.show(b for b in back if not any(todo.concerns(b, key) for key in unsaid))


async def _full_digest(late: bool):
    """«🌅 Каждый сайт»: a line per site, every morning."""
    # The morning report IS the daily digest — it must arrive even when its
    # hour falls inside quiet hours (still deferred by an explicit mute).
    # Split, not clipped: sixty down sites are sixty lines the owner needs.
    text = await _status_snapshot("morning_late" if late else "morning", extras=True)
    silent = [j for j in await heartbeats.job_states() if j.needs_you]
    kb = heartbeat_keyboard([j.name for j in silent], seen={j.name for j in silent if j.ago is not None})
    if await heartbeats.watchdog() is None and _watchdog_nag(not settings.digest_full()):
        # The digest says there is no watchdog: the way to one is a tap away.
        kb = InlineKeyboardMarkup(inline_keyboard=[*(kb.inline_keyboard if kb else []),
                                                  *_watchdog_kb().inline_keyboard])
    parts = chunks(text)
    for part in parts[:-1]:
        await notifier.send(part, Priority.DIGEST)
    rows = await _problems_row()
    if await cf_audit.recent():
        rows.append([InlineKeyboardButton(text=t("📋 Что изменилось"), callback_data="cfa:list")])
    await notifier.send(parts[-1], Priority.DIGEST, reply_markup=_with_rows(kb, rows))


@_once("evening_report", mark=True)
async def send_evening_report():
    """Evening report — only for a 🔴 or for a problem opened since the
    morning digest: an old 🟠 that the morning already said must not bring
    the same screen back every evening. Compared by the second: SQLite's
    created_at has no fractions."""
    if settings.evening_hour() is None:
        return
    since = parse_iso_utc(await get_state("morning_sent_at"))
    news = [i for i in await get_active_incidents()
            if i["severity"] == "critical" or since is None
            or (parse_sqlite_utc(i["created_at"]) or since) >= since.replace(microsecond=0)]
    things, aside = await todo.waiting()

    def subjects(found) -> set[tuple[str, str]]:      # («site» / «mail», the site it belongs to)
        return {(kind, str(x.callback if kind == "mail" else x.key).split(":")[1])
                for x in found if (kind := x.key.split(":")[0]) in ("site", "mail")}
    put_off = subjects(aside) - subjects(things)
    if all(("mail" if i["check_type"] in MAIL_CHECKS else "site", str(i["site_id"])) in put_off for i in news):
        # «молчу, пока не станет хуже»
        return
    parts = chunks(await _status_snapshot("evening", extras=False))
    for part in parts[:-1]:
        await notifier.send(part, Priority.DIGEST)
    await notifier.send(parts[-1], Priority.DIGEST, reply_markup=_with_rows(None, await _problems_row()))


WEEK_CHARS = 2500       # the rest of the message is for what waits under the summary


def _fit(lines: list[str], limit: int) -> list[str]:
    """Whole lines within the limit; the count of the rest instead of them."""
    out, size = [], 0
    for i, line in enumerate(lines):
        size += len(line) + 1
        if size > limit:
            return [*out, t("… и ещё {n}").format(n=len(lines) - i)]
        out.append(line)
    return out


async def _send_week():
    """One message: how the sites did and how much waits for the owner; the
    whole report — search, incidents, speed, GitHub — is behind a button."""
    things = todo.fold((await todo.waiting())[0])
    lines = _fit((await build_weekly_summary()).split("\n"), WEEK_CHARS)
    rows = [[InlineKeyboardButton(text=t("📊 Подробно"), callback_data="weekly:full:a")]]
    if things:
        lines += ["", t("{icon} В «📋 Дела» ждёт: {n}").format(icon=things[0].icon, n=len(things))]
        rows.append([_todo_button(things[0].icon, len(things))])
    if await heartbeats.watchdog() is None:
        lines += ["", heartbeats.watchdog_digest_line(None)[0]]
        rows += _watchdog_kb().inline_keyboard
    unwatched = await published.sunday_message()
    if unwatched:
        lines += ["", unwatched[0]]
        rows += unwatched[1].inline_keyboard if unwatched[1] else []
    await notifier.send("\n".join(lines), Priority.DIGEST, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))


@_once("weekly_report", mark=True)
async def send_weekly_report():
    """Sunday: dependency check, GitHub hygiene, the week in one message,
    off-host DB copy. A failed side check never
    stops the digest."""
    try:
        await updates.run_dependency_watch()
    except Exception:
        logger.exception("Dependency watch failed")
    try:
        await github.run_watch()
    except Exception:
        logger.exception("GitHub hygiene check failed")
    try:
        await published.run()
    except Exception:
        logger.exception("What is published but not watched: the read failed")
    failed = None
    try:
        await _send_week()
    except Exception as e:
        logger.exception("Weekly report failed")
        failed = e
    try:
        await send_db_backup_to_telegram()
    except Exception:
        logger.exception("Weekly copy of the database failed")
    if failed:
        raise failed            # the off-host copy went out; now the job listener tells the owner


# ── The scheduler's own account of every run ────────────────────────────────

# Jobs that run every minute: one failure is a blip, three in a row is broken.
_EVERY_MINUTE = frozenset({"availability_checks", "alive", "outbox_flush", "missed_alerts", "held_release"})
# What a job is called when the owner hears about it: one title for every id
# setup_scheduler() registers and for the one-off runs added on the way
# (tests/test_scheduler.py reads both lists off this file). A job without a
# title would be told by its id — «visitor_checks» says nothing to the owner.
_JOB_TITLES = {
    "availability_checks": "проверка сайтов",
    "net_canaries_soon": "проверка своей сети после старта",
    "ssl_checks": "проверка сертификатов",
    "domain_checks": "проверка сроков доменов",
    "seo_checks": "проверка поиска и ИИ", "seo_after_update": "проверка поиска и ИИ",
    "index_checks": "проверка индексации",
    "card_pictures": "снимки страниц для карточек", "card_pictures_soon": "снимки страниц для карточек",
    "links_checks": "обход ссылок",
    "github_refresh": "сверка с GitHub",
    "dns_checks": "проверка DNS",
    "mail_checks": "проверка почты", "mail_checks_soon": "проверка почты", "mail_recheck": "проверка почты",
    "security_checks": "проверка безопасности", "security_checks_soon": "проверка безопасности",
    "visitor_checks": "скорость у посетителей", "visitor_checks_soon": "скорость у посетителей",
    "visitor_checks_now": "скорость у посетителей",
    "region_checks": "замер скорости из региона",
    "deep_checks": "проверка страниц на ошибки 5xx",
    "heartbeat_watch": "присмотр за ботами и задачами",
    "claude_fix_watch": "присмотр за правками Claude",
    "host_checks": "проверка диска сервера",
    "reach_checks": "проверка в странах аудитории",
    "container_watch": "присмотр за контейнерами",
    "escalation_watch": "напоминания о лежащем сайте",
    "self_heartbeat": "сигнал «на связи» внешнему сторожу",
    "seat_free_warning": "проверка, что у бота есть владелец",
    "alive": "сигнал «бот на связи»",
    "outbox_flush": "досылка сообщений",
    "held_release": "тревоги, отложенные паузой",
    "missed_alerts": "досылка пропущенных тревог",
    "deploy_watch": "проверка выкладки обновлений бота",
    "integration_health": "проверка подключений",
    "cf_audit": "журнал аудита Cloudflare",
    "published": "поиск опубликованного без присмотра",
    "deploy_lag": "проверка «влито, но не выложено»",
    "quiet_flush": "сводка отложенных сообщений",
    "billing": "оплаты серверов",
    "deadlines": "напоминания о сроках",
    "outside": "проверка, что серверы закрыты снаружи", "outside_again": "проверка, что серверы закрыты снаружи", "outside_soon": "проверка, что серверы закрыты снаружи",
    "railway_trial": "напоминание о пробном периоде Railway",
    "retention": "ночная очистка базы",
    "db_backup": "ночная копия базы",
    "downtime_note": "сообщение о том, сколько меня не было",
    "morning_report": "утренняя сводка", "evening_report": "вечерняя сводка", "weekly_report": "недельный отчёт",
}
_job_fails: dict[str, int] = {}
_job_told: set[str] = set()
_listener_tasks: set[asyncio.Task] = set()


def _on_job_event(event):
    """APScheduler's own account of every run. A job that keeps failing, or
    keeps being skipped because its last run still hangs, is told to the
    owner once per streak — the container log alone is read by nobody."""
    job_id = event.job_id
    if job_id.startswith("catchup:"):
        job_id = job_id.removeprefix("catchup:")    # a late daily run answers for the job it catches up
    elif ":" in job_id:                # one-off follow-ups (followup:…): their failure is in the log
        return
    if event.code == EVENT_JOB_EXECUTED:
        _job_fails.pop(job_id, None)
        _job_told.discard(job_id)
        return
    n = _job_fails[job_id] = _job_fails.get(job_id, 0) + 1
    if job_id in _job_told or n < (3 if job_id in _EVERY_MINUTE else 1):
        return
    _job_told.add(job_id)
    exc = getattr(event, "exception", None)
    why = type(exc).__name__ if exc else t("прошлый запуск ещё не закончился")
    task = asyncio.get_running_loop().create_task(_tell_job_broken(t(_JOB_TITLES.get(job_id, job_id)), why))
    _listener_tasks.add(task)
    task.add_done_callback(_listener_tasks.discard)


def broken_jobs() -> dict[str, str]:
    """{id: the owner's words} of what the bot itself fails to run now."""
    return {job_id: t(_JOB_TITLES.get(job_id, job_id)) for job_id in sorted({*_job_told, *_failed_jobs})}


async def _tell_job_broken(title: str, why: str):
    try:
        await notifier.send(t("⚠️ У меня не работает «{title}»: {why}. Остальное идёт как обычно; "
                              "подробности — в логе бота.").format(title=esc(title), why=esc(why)))
    except Exception:
        logger.exception("Could not tell the owner about the broken job %s", title)


# ── Setup ────────────────────────────────────────────────────────────────────

def _cron(**kwargs) -> CronTrigger:
    return CronTrigger(timezone=local_tz(), **kwargs)


# The jobs that call free outside services (check-host, the screenshot
# service, GSC and Yandex, RDAP, CrUX) start up to this many seconds after
# their minute: every installation of one timezone used to knock at the
# same second. The digests, retention and the backup keep their minute —
# it is promised to the owner.
OUTSIDE_JITTER_SEC = 120


def _hour(value, default: int) -> int:
    """A broken hour (an old .env, a restored DB) falls back to the default
    instead of stopping the whole scheduler at every start."""
    h = validate.hour(value)
    return default if h is None else h


def _before_morning(minutes: int) -> dict:
    """The daily audits run so many minutes before the morning report, so the
    digest shows today's results whatever hour the owner picked (at 9:00 —
    the old fixed 07:30–08:10)."""
    t = (_hour(settings.morning_hour(), 9) * 60 - minutes) % (24 * 60)
    return dict(hour=t // 60, minute=t % 60)


def _cron_specs() -> dict[str, dict]:
    """Every cron-based job with its local-time schedule, resolved now —
    so a changed report hour or timezone can re-create all triggers."""
    evening = settings.evening_hour()
    return {
        "ssl_checks": _before_morning(60),
        "domain_checks": dict(_before_morning(55), jitter=OUTSIDE_JITTER_SEC),
        "seo_checks": _before_morning(90),
        "index_checks": dict(_before_morning(75), jitter=OUTSIDE_JITTER_SEC),
        "card_pictures": dict(_before_morning(70), jitter=OUTSIDE_JITTER_SEC),
        "dns_checks": dict(minute=20),
        "mail_checks": dict(minute=25),
        "security_checks": dict(hour="*/6", minute=35),
        "visitor_checks": dict(_before_morning(50), jitter=OUTSIDE_JITTER_SEC),
        "region_checks": dict(hour="*/6", minute=17, jitter=OUTSIDE_JITTER_SEC),
        "deep_checks": dict(minute=40),
        "outside": dict(hour="5,17", minute=10, jitter=OUTSIDE_JITTER_SEC),
        "retention": dict(hour=3, minute=30),
        "db_backup": dict(hour=3, minute=45),
        "morning_report": dict(hour=_hour(settings.morning_hour(), 9), minute=0),
        "evening_report": dict(hour=_hour(evening if evening is not None else config.evening_report_hour, 21),
                               minute=0),
        "weekly_report": dict(day_of_week="sun", hour=_hour(settings.weekly_hour(), 11), minute=0),
    }


def pause_jobs():
    """Hold every job while the database file is swapped (handlers/sites.py):
    a job started in that window would write into a closed connection."""
    if _scheduler is not None and _scheduler.running:
        _scheduler.pause()


def resume_jobs():
    if _scheduler is not None and _scheduler.running:
        _scheduler.resume()


# Jobs setup_scheduler could not register: named to the owner once the bot
# is up (catch_up_after_restart). Every other job runs.
_failed_jobs: list[str] = []


def _links_trigger(start: datetime) -> IntervalTrigger:
    return IntervalTrigger(hours=settings.links_check_interval_hours(), start_date=start, timezone=UTC)


def reschedule_links() -> bool:
    """Apply the interval chosen in «🛠 Тонкие настройки» to the running
    scheduler: 0 removes the crawl, a number adds it (first run in two
    minutes) or moves it. False when the scheduler refused."""
    if _scheduler is None:
        return True
    try:
        hours, job = settings.links_check_interval_hours(), _scheduler.get_job("links_checks")
        if not hours:
            if job:
                _scheduler.remove_job("links_checks")
        elif job:
            _scheduler.reschedule_job("links_checks", trigger=_links_trigger(datetime.now(UTC) + timedelta(minutes=2)))
        else:
            _scheduler.add_job(run_links_checks, trigger=_links_trigger(datetime.now(UTC) + timedelta(minutes=2)),
                               id="links_checks", replace_existing=True, max_instances=1, misfire_grace_time=300)
        return True
    except Exception:
        logger.exception("Could not reschedule links_checks — its old schedule stays")
        return False


def reschedule_all() -> list[str]:
    """Apply UI-changed hours or timezone to the running scheduler. A job
    whose new trigger cannot be built keeps its old schedule and is
    returned by id, so the caller can say that the hours did not apply."""
    failed: list[str] = []
    if _scheduler is None:
        return failed
    for job_id, spec in _cron_specs().items():
        if not _scheduler.get_job(job_id):
            continue
        try:
            _scheduler.reschedule_job(job_id, trigger=_cron(**spec))
        except Exception:
            logger.exception("Could not reschedule %s — its old schedule stays", job_id)
            failed.append(job_id)
    return failed


def setup_scheduler() -> AsyncIOScheduler:
    global _scheduler
    # APScheduler's default grace is 1 s: an event loop busy parsing a page at
    # 09:00:00 would silently skip that day's morning report.
    scheduler = AsyncIOScheduler(timezone=local_tz(), job_defaults={"misfire_grace_time": 600})
    scheduler.add_listener(_on_job_event, EVENT_JOB_ERROR | EVENT_JOB_EXECUTED | EVENT_JOB_MAX_INSTANCES)
    _scheduler = scheduler
    _failed_jobs.clear()

    def job(fn, make_trigger, job_id, **kwargs):
        """One broken schedule costs only its own job: logged, named to the
        owner after the start (catch_up_after_restart), the rest registered.
        The trigger is built here, inside the try — a bad hour or an absurd
        interval raises while the trigger is made, not in add_job."""
        try:
            scheduler.add_job(fn, trigger=make_trigger(), id=job_id, replace_existing=True,
                              max_instances=1, **kwargs)
        except Exception:
            logger.exception("Could not schedule %s — the other jobs still run", job_id)
            _failed_jobs.append(job_id)

    soon = datetime.now(UTC) + timedelta(minutes=2)
    specs = _cron_specs()
    # Ticks every minute; the job decides which sites are due.
    job(run_availability_checks, lambda: IntervalTrigger(minutes=1, timezone=UTC), "availability_checks",
        misfire_grace_time=60)
    job(check_own_network_at_start, lambda: DateTrigger(run_date=soon, timezone=UTC), "net_canaries_soon")
    # SSL + domain once a day — the alert ladder prevents repeat noise.
    job(run_ssl_checks, lambda: _cron(**specs["ssl_checks"]), "ssl_checks")
    job(run_domain_checks, lambda: _cron(**specs["domain_checks"]), "domain_checks")
    # SEO/GEO audit before the morning report, so the digest shows fresh results.
    job(run_seo_checks, lambda: _cron(**specs["seo_checks"]), "seo_checks", misfire_grace_time=600)
    job(run_index_checks, lambda: _cron(**specs["index_checks"]), "index_checks", misfire_grace_time=600)
    job(run_card_pictures, lambda: _cron(**specs["card_pictures"]), "card_pictures", misfire_grace_time=3600)
    job(run_card_pictures, lambda: DateTrigger(run_date=soon, timezone=UTC), "card_pictures_soon")
    # Links: first run shortly after boot, then every N hours; 0 = never.
    if settings.links_check_interval_hours():
        job(run_links_checks, lambda: _links_trigger(soon), "links_checks", misfire_grace_time=300)
    # DNS + deep 5xx probe hourly (offset so they don't pile up).
    job(run_dns_checks, lambda: _cron(**specs["dns_checks"]), "dns_checks", misfire_grace_time=300)
    # Mail hourly, and soon after a start — so the cards show it right away.
    job(run_mail_checks, lambda: _cron(**specs["mail_checks"]), "mail_checks", misfire_grace_time=600)
    job(run_mail_checks, lambda: DateTrigger(run_date=soon, timezone=UTC), "mail_checks_soon")
    job(run_security_checks, lambda: _cron(**specs["security_checks"]), "security_checks", misfire_grace_time=600)
    job(run_security_checks, lambda: DateTrigger(run_date=soon + timedelta(minutes=1), timezone=UTC),
        "security_checks_soon")
    job(run_visitor_checks, lambda: _cron(**specs["visitor_checks"]), "visitor_checks", misfire_grace_time=3600)
    job(run_visitor_checks, lambda: DateTrigger(run_date=soon + timedelta(minutes=2), timezone=UTC),
        "visitor_checks_soon")
    job(run_region_checks, lambda: _cron(**specs["region_checks"]), "region_checks", misfire_grace_time=600)
    job(run_deep_checks, lambda: _cron(**specs["deep_checks"]), "deep_checks", misfire_grace_time=300)
    # Watchers.
    job(run_heartbeat_watch, lambda: IntervalTrigger(minutes=10, timezone=UTC), "heartbeat_watch")
    job(claude_fix.watch, lambda: IntervalTrigger(minutes=3, timezone=UTC), "claude_fix_watch")
    job(run_host_checks, lambda: IntervalTrigger(minutes=30, timezone=UTC), "host_checks")
    job(run_reach_checks, lambda: IntervalTrigger(minutes=30, timezone=UTC), "reach_checks")
    job(run_container_watch, lambda: IntervalTrigger(minutes=10, timezone=UTC), "container_watch")
    job(run_escalation_watch, lambda: IntervalTrigger(minutes=5, timezone=UTC), "escalation_watch")
    job(run_self_heartbeat, lambda: IntervalTrigger(minutes=5, timezone=UTC), "self_heartbeat")
    job(runtime.warn_if_seat_free, lambda: IntervalTrigger(minutes=30, timezone=UTC), "seat_free_warning")
    job(run_alive, lambda: IntervalTrigger(minutes=1, timezone=UTC), "alive", misfire_grace_time=60)
    job(notifier.flush_outbox, lambda: IntervalTrigger(minutes=1, timezone=UTC), "outbox_flush",
        misfire_grace_time=60)
    job(notifier.release_held, lambda: IntervalTrigger(minutes=1, timezone=UTC), "held_release",
        misfire_grace_time=60)
    job(deliver_missed_alerts, lambda: IntervalTrigger(minutes=1, timezone=UTC), "missed_alerts",
        misfire_grace_time=60)
    job(updates.run_deploy_watch, lambda: IntervalTrigger(hours=1, start_date=soon, timezone=UTC), "deploy_watch")
    # The Sunday look at GitHub, asked again while something in it waits in «📋 Дела».
    job(github.refresh, lambda: IntervalTrigger(hours=1, start_date=soon + timedelta(minutes=7), timezone=UTC), "github_refresh")
    job(run_integration_health, lambda: IntervalTrigger(hours=1, start_date=soon, timezone=UTC),
        "integration_health")
    # The Cloudflare account's audit log: a dangerous change rings within a quarter hour.
    job(cf_audit.run, lambda: IntervalTrigger(minutes=15, start_date=soon, timezone=UTC), "cf_audit",
        misfire_grace_time=300)
    # What is published but not watched, and the zone's records anyone could take over.
    job(published.run, lambda: IntervalTrigger(hours=24, start_date=soon + timedelta(minutes=5), timezone=UTC),
        "published", misfire_grace_time=3600)
    # An API or a Worker whose release is merged but not deployed.
    job(lag.run, lambda: IntervalTrigger(hours=24, start_date=soon + timedelta(minutes=9), timezone=UTC),
        "deploy_lag", misfire_grace_time=3600)
    job(notifier.flush_queue, lambda: IntervalTrigger(minutes=10, timezone=UTC), "quiet_flush")
    # Paid servers: the payments file first (services.register), then 🟠 7 and 3 days before the
    # charge, 🔴 on the day and the renewal (services.billing).
    job(register.run, lambda: IntervalTrigger(hours=1, start_date=soon, timezone=UTC), "billing")
    # Sign-ins, tokens and keys that end (services.deadlines): after the file they may come from.
    job(deadlines.run, lambda: IntervalTrigger(hours=1, start_date=soon + timedelta(minutes=2), timezone=UTC),
        "deadlines")
    # Servers must be closed from the internet (services.outside).
    job(outside.run, lambda: _cron(**specs["outside"]), "outside", misfire_grace_time=3600)
    job(outside.run, lambda: DateTrigger(run_date=soon + timedelta(minutes=30), timezone=UTC), "outside_soon")
    job(outside.run_again, lambda: IntervalTrigger(minutes=5, timezone=UTC), "outside_again")
    if config.on_railway:
        # One reminder around day 25 of Railway's 30-day trial (services.railway).
        job(railway.remind_if_due, lambda: IntervalTrigger(hours=6, start_date=soon, timezone=UTC),
            "railway_trial")
    # Nightly maintenance.
    job(run_retention, lambda: _cron(**specs["retention"]), "retention")
    job(run_db_backup, lambda: _cron(**specs["db_backup"]), "db_backup")
    # Reports.
    job(send_morning_report, lambda: _cron(**specs["morning_report"]), "morning_report")
    job(send_evening_report, lambda: _cron(**specs["evening_report"]), "evening_report")
    job(send_weekly_report, lambda: _cron(**specs["weekly_report"]), "weekly_report", misfire_grace_time=3600)
    return scheduler
