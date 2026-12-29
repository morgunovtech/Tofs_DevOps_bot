"""aiohttp web server: heartbeat pings, the public status page (+JSON,
+badges), page screenshots by signed address and /health.

Nothing here accepts text from visitors. A heartbeat address carries the
job's own token in its path; the status page lives behind its secret slug
when the owner wants it private.
"""

import asyncio
import hmac
import logging
from datetime import UTC, datetime
from functools import partial

from aiohttp import web

from config import config
from db.database import get_heartbeats, get_state, heartbeat_ping, set_state
from reports import scheduler
from services import (
    health,
    heartbeats,
    integrations,
    notifier,
    outside,
    power,
    public_urls,
    screenshots,
    secrets,
    settings,
    todo,
)
from services.notifier import Priority
from utils.i18n import fmt_duration, t
from utils.text import esc
from web import status_page

logger = logging.getLogger(__name__)

MAX_BODY_BYTES = 64 * 1024
# The server shares the process — and the container's file-descriptor limit,
# 1024 by default — with every check the bot makes. A real client sends its
# request within milliseconds; a socket that stays silent only holds a slot.
KEEPALIVE_SEC = 15
MAX_CONNECTIONS = 200
MAX_HEADER_BYTES = 4096


def _secret_ok(given: str, expected: str) -> bool:
    # Constant-time comparison on BYTES; surrogateescape: aiohttp turns a raw
    # non-UTF-8 header byte into a lone surrogate, plain .encode() would raise.
    return hmac.compare_digest(given.encode("utf-8", "surrogateescape"),
                               expected.encode("utf-8", "surrogateescape"))


async def read_json(request: web.Request) -> tuple[object, web.Response | None]:
    """(data, None) or (None, the answer to give): 413 for a body over
    client_max_size, 400 for anything that is not JSON — never a 500."""
    try:
        return await request.json(), None
    except web.HTTPRequestEntityTooLarge:
        return None, web.Response(status=413, text="Payload too large")
    except (ValueError, RecursionError, UnicodeDecodeError):
        return None, web.Response(status=400, text="Invalid JSON")


def _caller(request: web.Request) -> str | None:
    """The address a request came from. Railway's edge names it in X-Real-IP
    and overwrites what the client sent; anywhere else a header is only the
    client's word. None behind another proxy (Cloudflare, the owner's nginx):
    the address would be the proxy's, somebody else's machine."""
    proxied = ("CF-Ray", "CF-Connecting-IP") if config.on_railway else (
        "CF-Ray", "CF-Connecting-IP", "Via", "Forwarded", "X-Forwarded-For", "X-Real-IP")
    if any(h in request.headers for h in proxied):
        return None
    return (request.headers.get("X-Real-IP") if config.on_railway else None) or request.remote


async def handle_heartbeat(request: web.Request) -> web.Response:
    """Dead-man switch ping: GET/POST /api/heartbeat/<job's token>/<job>.
    The token lives in the path, healthchecks.io-style, so a plain
    `curl <url>` at the end of a cron line is the whole integration. Each
    job has its own token (services.secrets): a leaked line exposes one job.
    The old address with the shared secret still works — the owner is told
    once per job to move it. Never the webhook secret: until 3.15 it sat in
    the feedback widget's code on every site, and accepting it would let any
    of their visitors keep a dead job «alive». A job the bot does not wait for is 404: a typo in the cron
    line fails there, not as a false «молчит» weeks later."""
    token = request.match_info.get("token", "")
    job = request.match_info.get("job", "")[:64]
    if not job:
        return web.Response(status=400, text="job name required")
    own = _secret_ok(token, secrets.heartbeat_token(job))
    shared = not own and _secret_ok(token, secrets.heartbeat_secret())
    if not (own or shared):
        return web.Response(status=403, text="Forbidden")
    if job not in settings.heartbeat_jobs():
        return web.Response(status=404, text="unknown job: add it in the bot first")
    if shared:
        await set_state(f"hb_legacy:{job}", datetime.now(UTC).isoformat(timespec="seconds"))
        if not await get_state(f"hb_legacy_noted:{job}"):
            await set_state(f"hb_legacy_noted:{job}", "1")
            await notifier.send(
                t("⚠️ «{job}» выходит на связь по старому адресу — общему для всех задач. Он продолжает работать, но лучше заменить его на собственный адрес задачи: тогда утечка одной строки не откроет остальные. Адрес — в карточке задачи, «🔗 Как подключена».").format(job=esc(job)), Priority.NORMAL)
    elif await get_state(f"hb_legacy:{job}"):
        await set_state(f"hb_legacy:{job}", None)      # moved to its own address
    # Before this contact: how long the job was out of touch, if it was.
    before = (await heartbeats.job_state(job, settings.heartbeat_jobs()[job], (await get_heartbeats()).get(job))).heard
    mark, all_well, told = True, False, True
    if request.method == "POST" and request.content_type == "application/json":
        # A bot may send what it sees along with the mark (services.heartbeats).
        data, error = await read_json(request)
        if error is not None:
            return error
        try:
            events = power.parse(data["power"]) if isinstance(data, dict) and "power" in data else None
            # The mains alone (services.power): neither a mark nor a report — the machine sends one after it.
            status = None if events is not None and "items" not in data else heartbeats.parse_status(data)
        except (ValueError, heartbeats.StatusError) as e:
            return web.Response(status=400, text=f"bad status: {e}")
        if events:
            told = await power.note(job, events, partial(notifier.send, priority=Priority.NORMAL), before)
            if job not in settings.heartbeat_jobs():        # removed while the message was on its way
                return web.Response(status=404, text="unknown job: add it in the bot first")
        if status is None:
            return _taken(told)
        # false: the lines only — and zima-server's health.sh keeps back the
        # mark while its report has a 🔴. Either way the job is in touch.
        mark = data.get("heartbeat", True) is not False
        await heartbeats.save_status(job, status, marked=mark)
        lines = zip(heartbeats.line_names(status["items"]), status["items"], strict=True)
        names = [name for name, i in lines if i["level"] == "ok"]
        await todo.healed({f"stale:{job}", *(f"report:{job}:{name}" for name in names)}.__contains__)
        all_well = mark and len(names) == len(status["items"])
        if status.get("server"):
            await outside.note_address(job, _caller(request))
    else:
        await outside.note_mark(job, _caller(request))
    if mark:
        await heartbeat_ping(job)
        await todo.healed((f"job:{job}:silent", f"job:{job}:unfinished").__contains__)
    if await get_state(f"hb_alerted:{job}"):
        await set_state(f"hb_alerted:{job}", None)
        away = fmt_duration((datetime.now(UTC) - before).total_seconds() / 60) if before else None
        text = (t("✅ «{job}» снова на связи — без связи было {away}.").format(job=esc(job), away=away) if away
                else t("✅ «{job}» вышел на связь — теперь слежу за ним.").format(job=esc(job)))
        if why := power.offline_words(await power.of(job), before):
            text += f" {why}"
        # «Did everything survive?» — answered only when the report says so itself.
        await notifier.send(f"{text} {t('В отчёте всё в порядке.')}" if away and all_well else text, Priority.NORMAL,
                            closes=f"silent:{job}")
    return _taken(told)


def _taken(told: bool) -> web.Response:
    """503: the events of the mains reached nobody (no owner yet, the bot is blocked) or were not saved — the sender keeps them."""
    return web.Response(text="ok") if told else web.Response(status=503, text="power: not taken, try later")


def _file_head(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read(12)


async def handle_shot(request: web.Request) -> web.StreamResponse:
    """The site card's picture (services.screenshots), on a signed address.
    Up to 10 MB: sent from disk by aiohttp (sendfile), not read into memory
    and not read in the event loop; the first bytes name the image type."""
    try:
        site_id = int(request.match_info.get("sid", ""))
    except ValueError:
        return web.Response(status=404)
    if not screenshots.sig_ok(site_id, request.match_info.get("sig", "")):
        return web.Response(status=404)
    path = screenshots.shot_path(site_id)
    try:
        head = await asyncio.to_thread(_file_head, path)
    except OSError:
        return web.Response(status=404)
    return web.FileResponse(path, headers={"Content-Type": screenshots.image_type(head),
                                           "Cache-Control": "public, max-age=3600"})


async def handle_health(request: web.Request) -> web.Response:
    """200 only while the bot does its job: the availability tick finishes,
    Telegram answers, the database takes writes (services.health). The list
    of what is wrong goes to the log, not to whoever asks: the page is public.
    The version (pyproject.toml) is there so a deploy can be proven from outside."""
    problems = health.problems()
    if problems:
        logger.warning("/health: stale — %s", ", ".join(problems))
        return web.json_response({"status": "stale", "version": config.app_version}, status=503)
    return web.json_response({"status": "ok", "version": config.app_version})


# ── Public status page ───────────────────────────────────────────────────────

def _status_allowed(request: web.Request) -> bool:
    """Page enabled AND the path matches: bare /status when no slug is set,
    /status/<slug> when it is."""
    if not settings.status_page_enabled():
        return False
    got = request.match_info.get("slug", "")
    slug = integrations.status_page_slug()
    if slug:
        return _secret_ok(got, slug)
    return got == ""


_PRIVATE = {"Cache-Control": "public, max-age=30", "X-Robots-Tag": "noindex, nofollow"}


async def handle_status_page(request: web.Request) -> web.Response:
    if not _status_allowed(request):
        return web.Response(status=404, text="Not Found")
    return web.Response(text=await status_page.status_html(), content_type="text/html",
                        charset="utf-8", headers=_PRIVATE)


async def handle_status_json(request: web.Request) -> web.Response:
    if not _status_allowed(request):
        return web.Response(status=404, text="Not Found")
    return web.json_response(await status_page.status_json(), headers=_PRIVATE)


async def handle_badge(request: web.Request) -> web.Response:
    """/badge/<id>-<token>.svg — the address the bot gives for a README: its
    own key, no page slug in it. Served while the status page is on."""
    if not settings.status_page_enabled():
        return web.Response(status=404, text="Not Found")
    sid = int(request.match_info["sid"])
    if not public_urls.badge_token_ok(sid, request.match_info["tok"]):
        return web.Response(status=404, text="Not Found")
    found, pct = await status_page.badge_pct(sid)
    if not found:
        return web.Response(status=404, text="Not Found")
    return web.Response(text=status_page.badge_svg(pct), content_type="image/svg+xml",
                        charset="utf-8",
                        headers={"Cache-Control": "public, max-age=300",
                                 "X-Robots-Tag": "noindex, nofollow"})



async def _harden(request: web.Request, response: web.StreamResponse) -> None:
    """No versions for scanners; the browser gets the safe defaults. Only the
    application's answers: the 400s aiohttp forms itself at the protocol level
    (a broken request line, a raw byte in the path) never reach this signal and
    still name its version — only a reverse proxy in front hides those."""
    response.headers["Server"] = "TofsDevOps"
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if response.content_type == "text/html":
        # font-src: the status page takes IBM Plex from the design-system origin
        # (web/templates/status.html); everything else on the page is inline.
        response.headers.setdefault("Content-Security-Policy",
                                    "default-src 'none'; style-src 'unsafe-inline'; "
                                    "font-src https://s.morgunov.tech; frame-ancestors 'none'")


async def handle_backup(request: web.Request) -> web.Response:
    """GET /api/backup/<token>: a fresh copy of the database without tokens
    and secrets (db.database.shareable_copy) for the owner's server that
    keeps it — Zima takes it every night and sends it on to B2. The bot
    remembers when, and says so on «💾 Копия базы» and the main screen."""
    if not _secret_ok(request.match_info.get("token", ""), secrets.backup_token()):
        return web.Response(status=403, text="Forbidden")
    try:
        data = await scheduler.shareable_bytes()
    except Exception:
        logger.exception("Copy for the server failed")
        return web.Response(status=503, text="no copy now, try later")
    await set_state("backup_pulled_at", datetime.now(UTC).isoformat(timespec="seconds"))
    return web.Response(body=data, content_type="application/vnd.sqlite3", headers={
        "Content-Disposition": f'attachment; filename="tofsdevops-{datetime.now(UTC):%Y%m%d}.db"',
        "Cache-Control": "no-store"})


def create_app() -> web.Application:
    app = web.Application(client_max_size=MAX_BODY_BYTES)
    app.on_response_prepare.append(_harden)   # runs before aiohttp sets its own Server header
    # No HEAD: link checkers and chat previews send it — a look is not a run.
    app.router.add_get("/api/heartbeat/{token}/{job}", handle_heartbeat, allow_head=False)
    app.router.add_post("/api/heartbeat/{token}/{job}", handle_heartbeat)
    app.router.add_get("/api/backup/{token}", handle_backup, allow_head=False)
    app.router.add_get("/health", handle_health)
    app.router.add_get("/shot/{sig}/{sid}", handle_shot)
    app.router.add_get(r"/badge/{sid:\d{1,9}}-{tok:[0-9a-f]{16}}.svg", handle_badge)
    # Registration order matters: literal segments before the {slug} catch-all.
    app.router.add_get("/status", handle_status_page)
    app.router.add_get("/status.json", handle_status_json)
    app.router.add_get("/status/{slug}.json", handle_status_json)
    app.router.add_get("/status/{slug}", handle_status_page)
    return app


def _cap_connections(server: web.Server, limit: int) -> None:
    """aiohttp has no ceiling on open connections, and middleware never sees a
    socket that sends nothing, so the ceiling sits where aiohttp registers
    every accepted socket. Past it the OLDEST connections are closed: a flood
    of silent sockets cannot eat the process's file descriptors, and a fresh
    request (the newest connection) still gets through."""
    register = server.connection_made

    def connection_made(handler: web.RequestHandler, transport: asyncio.Transport) -> None:
        register(handler, transport)
        open_now = server.connections            # oldest first
        for victim in open_now[:max(0, len(open_now) - limit)]:
            victim.force_close()

    server.connection_made = connection_made


async def start_web_server(host: str = "0.0.0.0", port: int | None = None) -> web.AppRunner:
    # No access log: request lines carry the heartbeat secret and the status
    # page slug in the path, and stdout ends up in the hosting's logs.
    # A request in flight must not stretch a stop past the container's grace period.
    runner = web.AppRunner(create_app(), access_log=None, keepalive_timeout=KEEPALIVE_SEC, shutdown_timeout=5,
                           max_line_size=MAX_HEADER_BYTES, max_field_size=MAX_HEADER_BYTES)
    await runner.setup()
    _cap_connections(runner.server, MAX_CONNECTIONS)
    port = config.webhook_port if port is None else port
    await web.TCPSite(runner, host=host, port=port).start()
    logger.info("Web server running on port %s", port)
    return runner
