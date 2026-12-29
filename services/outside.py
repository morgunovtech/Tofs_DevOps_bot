"""🖥 Is a machine closed from the internet, as it should be? A site must be
reachable from outside, a server must not: twice a day the bot, which lives
elsewhere, tries the usual service ports of each of the owner's machines.

Whose address: the host of the owner's own tcp:// and ping:// checks, and
of a report marked as a server — the address its marks come from
(note_address: only an authenticated mark, only a public address). Nothing
else is ever tried: a laptop's report travels with it, and the network it
is in today is not the owner's.

A port the owner watches with a tcp:// check is open on purpose; so is one
marked «Так и должно быть». A port counts as open only when it answered
twice. Everything «open» at once is a middlebox answering for the machine,
and a machine that leaves through another server's address (a VPN) would
be judged by that server's ports, so two machines behind one address are not
told apart: all are «не смог проверить», never ✅. A VPN the bot does not
watch cannot be told from a home address: a verdict by the marks' address
says that it is one. Nor is anything judged
while the bot's own way out is closed (_can_see). A port found open stays
open until a look says otherwise: no failed or old look clears it, nor
does the silence of a machine that may be off (_awake).

The address a machine's marks come from is private: it lives in bot_state
(«hb_from:<job>») and never reaches a log, a screen or the copy sent to
Telegram. The host of a check is the owner's own text, shown like any check."""

import asyncio
import contextlib
import errno
import hashlib
import ipaddress
import json
import logging
import socket
from collections import Counter
from collections.abc import Iterable
from datetime import timedelta
from typing import NamedTuple

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from db.database import get_all_sites, get_state, set_state, swap_state
from monitors.availability import check_availability
from services import heartbeats, notifier, servers, settings
from services.notifier import Priority
from utils.clock import stamp, utcnow
from utils.i18n import fmt_duration, t
from utils.text import esc, parse_iso_utc
from utils.urls import NAMES, display_host, host_of, is_server_check, port_of

logger = logging.getLogger(__name__)

STATE = "outside"
_FROM = "hb_from:"
PORTS = {21: "FTP", 22: "SSH", 23: "Telnet", 80: "HTTP", 111: "RPC", 139: "SMB", 443: "HTTPS", 445: "SMB",
         548: "AFP", 1433: "MSSQL", 2049: "NFS", 2375: "Docker", 3306: "MySQL", 3389: "RDP", 5000: "NAS",
         5432: "PostgreSQL", 5900: "VNC", 6379: "Redis", 8080: "HTTP", 8123: "Home Assistant", 8443: "HTTPS",
         9000: "Portainer", 9090: "HTTP", 9200: "Elasticsearch", 27017: "MongoDB", 32400: "Plex"}
_TIMEOUT = 4
_AGAIN = 5                      # seconds before an open port is asked once more
_ALL = len(PORTS) * 3 // 4      # as many open at once is a middlebox, not the machine
STALE = timedelta(hours=36)
JUST = timedelta(minutes=15)     # a mark this fresh: the machine is on
# kind of a check that gave no verdict → words
WHY = {"none": "ещё не знаю адреса — узнаю из следующего отчёта",
       "ipv6": "выходит в сеть по IPv6 — отсюда такой адрес не проверить",
       "shared": "у неё один адрес с другой машиной — чьи порты открыты, не различить",
       "all": "за неё отвечает сетевое оборудование — порты не различить",
       "net": "отсюда до неё не дойти — не смог проверить",
       "dns": "адрес не определился",
       "stale": "адрес мог смениться после последнего отчёта — посмотрю ещё раз сразу после следующего"}


# The bot's own trouble, not an answer of the machine.
_OWN_TROUBLE = {errno.ENETUNREACH, errno.ENETDOWN, errno.EMFILE, errno.ENFILE, errno.EPERM, errno.EACCES,
                errno.EADDRNOTAVAIL}
# Open to everyone, and not a web port: asked before and after the machines.
_CONTROL = (("github.com", 22), ("gitlab.com", 22))


_looking = asyncio.Lock()       # one look at a time: two would say the same twice
_turn = asyncio.Lock()          # the row is read, changed and written back: one at a time


class CannotSee(Exception):
    """The bot could not even ask."""


class Target(NamedTuple):
    key: str
    name: str
    address: str | None
    watched: frozenset[int]         # ports with a tcp:// check: open on purpose


class Verdict(NamedTuple):
    icon: str
    words: str
    bad: list[int] = []             # open and nobody said it should be


def _tag(key: str) -> str:
    return hashlib.sha1(key.encode()).hexdigest()[:10]


def host_key(host: str) -> str:
    return f"host:{host}"


def job_key(job: str) -> str:
    return f"job:{job}"


def key_of(s: servers.Server) -> str | None:
    """Where the verdict of a server is kept; None for the bot's own host."""
    if s.sites:
        return host_key(host_of(s.sites[0]["url"]))
    return job_key(s.job) if s.job else None


async def note_address(job: str, raw: str | None):
    """The address a mark of a server's report came from."""
    try:
        ip = ipaddress.ip_address((raw or "").strip())
    except ValueError:
        return
    ip = getattr(ip, "ipv4_mapped", None) or ip
    if ip.is_global:
        await set_state(f"{_FROM}{job}", f"{ip} {utcnow().isoformat(timespec='seconds')}")


async def note_mark(job: str, raw: str | None):
    """A plain mark keeps the known address fresh and never sets another:
    its link may be opened by hand, from a network that is not the machine's."""
    row = await get_state(f"{_FROM}{job}") or ""
    known = row.partition(" ")[0]
    with contextlib.suppress(ValueError):
        ip = ipaddress.ip_address((raw or "").strip())
        if known and str(getattr(ip, "ipv4_mapped", None) or ip) == known:
            # A report may have brought a new address since it was read: that one stays.
            await swap_state(f"{_FROM}{job}", row, f"{known} {utcnow().isoformat(timespec='seconds')}")


async def _address(job: str) -> str | None:
    """Only a fresh one: a home address changes hands once the machine is off."""
    ip, _, at = (await get_state(f"{_FROM}{job}") or "").partition(" ")
    seen = parse_iso_utc(at)
    return ip if seen and utcnow() - seen <= STALE else None


async def _load() -> dict[str, dict]:
    try:
        data = json.loads(await get_state(STATE) or "{}")
    except ValueError:
        return {}
    return {k: v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}


async def _save(state: dict):
    await set_state(STATE, json.dumps(state, ensure_ascii=False))


async def targets() -> list[Target]:
    hosts: dict[str, set[int]] = {}
    for site in await get_all_sites():
        if is_server_check(site["url"]):
            ports = hosts.setdefault(host_of(site["url"]), set())
            if port := port_of(site["url"]):
                ports.add(port)
    out = [Target(host_key(h), NAMES.get(h) or display_host(h), h, frozenset(ports)) for h, ports in hosts.items()]
    for job in settings.heartbeat_jobs():
        status = await heartbeats.job_status(job) or {}
        if status.get("server") and status.get("host") not in hosts:
            title = servers.plain_title(status.get("title") or job).split(" · ")[0]
            out.append(Target(job_key(job), title, await _address(job), frozenset()))
    return out


async def _resolve(address: str) -> str | None:
    """Its IPv4 address, else IPv6; None when the name gives nothing."""
    with contextlib.suppress(ValueError):
        return str(ipaddress.ip_address(address))
    try:
        found = await asyncio.get_running_loop().getaddrinfo(address, None, type=socket.SOCK_STREAM)
    except OSError:
        return None
    ips = sorted({f[4][0] for f in found}, key=lambda ip: ":" in ip)
    return ips[0] if ips else None


async def _is_open(ip: str, port: int) -> bool | None:
    """False — refused; None — silence: a firewall, or a machine that is off."""
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(ip, port), _TIMEOUT)
    except (OSError, TimeoutError) as e:
        if getattr(e, "errno", None) in _OWN_TROUBLE:
            raise CannotSee from e
        return False if isinstance(e, ConnectionRefusedError) else None
    writer.close()
    with contextlib.suppress(OSError, TimeoutError):
        await asyncio.wait_for(writer.wait_closed(), 1)
    return True


async def _can_see() -> bool:
    """The bot's own way out is open, and not for web ports alone: silence
    of a machine means «closed» only then."""
    try:
        return any([await _is_open(host, port) for host, port in _CONTROL])
    except CannotSee:
        return False


async def _knock(ip: str, ports: Iterable[int]) -> dict[int, bool | None]:
    ports = list(ports)
    return dict(zip(ports, await asyncio.gather(*(_is_open(ip, p) for p in ports)), strict=True))


async def _just_marked(key: str) -> bool:
    at = parse_iso_utc((await get_state(f"{_FROM}{key.removeprefix('job:')}") or "").partition(" ")[2])
    return at is not None and utcnow() - at <= JUST


async def _awake(x: Target) -> bool:
    """The machine is there now, so a port that is not open is closed: a check of
    its host, made this minute, passes — or a mark has just come. One that
    marks in rarely is looked at right after its next mark (run_again).
    A ping is believed when there is no check of a port, though a router may
    answer it for a machine that is off: with nothing but a ping a closed port would stay in «📋 Дела» for
    good, and one that was not closed is said again once the machine is back."""
    if x.key.startswith("job:"):        # …from the very address that was asked: a home one changes hands
        return await _just_marked(x.key) and await _address(x.key.removeprefix("job:")) == x.address
    urls = [s["url"] for s in await get_all_sites() if is_server_check(s["url"]) and host_of(s["url"]) == x.address]
    urls = [u for u in urls if u.startswith("tcp://")] or urls
    return any([(await check_availability(u, manage=False)).status == "ok" for u in urls])


async def _probe(ip: str | None, others: set[str]) -> dict:
    """{"open": […]} or {"why": kind} for one address."""
    if ip is None:
        return {"why": "dns"}
    address = ipaddress.ip_address(ip)
    if not address.is_global:
        return {"open": [], "private": True}
    if address.version == 6:
        return {"why": "ipv6"}
    if ip in others:
        return {"why": "shared"}
    said = await _knock(ip, PORTS)
    if found := [p for p, answer in said.items() if answer]:
        await asyncio.sleep(_AGAIN)
        said |= await _knock(ip, found)
    found = [p for p, answer in said.items() if answer]
    if len(found) >= _ALL:
        return {"why": "all"}
    return {"open": found}


async def run_again():
    """Every few minutes, and nearly always nothing: a port was open and the
    machine is silent. Its mark has just come — it is on, look now."""
    if any([row.get("unsure") and key.startswith("job:") and await _just_marked(key) for key, row in (await _load()).items()]):
        await run()


async def run():
    async with _looking:
        await _look()


async def _look():
    """Twice a day: every machine, one after another; a port that has just
    turned up open is said once — then it waits in «📋 Дела»."""
    if not await _can_see():
        logger.warning("Open ports: my own way out is closed, nothing judged")
        return
    before, now = await _load(), utcnow().isoformat(timespec="seconds")
    known = await targets()
    ips = {x.key: await _resolve(x.address) if x.address else None for x in known}
    hosts = {ip for key, ip in ips.items() if ip and key.startswith("host:")}
    twice = {ip for ip, n in Counter(ip for key, ip in ips.items() if ip and key.startswith("job:")).items() if n > 1}
    # One machine under two names: a port watched under either is watched.
    watched = {ip: frozenset().union(*(x.watched for x in known if ip and ips[x.key] == ip)) for ip in ips.values()}
    after = {}
    for x in known:
        if x.address is None:
            found = {"why": "none"}
        else:
            try:
                found = await _probe(ips[x.key], hosts | twice if x.key.startswith("job:") else set())
            except CannotSee:
                if not await _can_see():
                    logger.warning("Open ports: my own way out has closed, nothing judged")
                    return
                found = {"why": "net"}      # no way to this one alone
        old = await _before(before, known, x.key, ips[x.key])
        # Silent or refused: for a machine that is off the router may be the one who answers.
        lost = [p for p in old.get("open", []) if not found.keys() & {"why", "private"} and p not in found["open"]]
        # …and for one known by its marks a new port may be somebody else's.
        new = x.key.startswith("job:") and not {*found.get("open", [])} <= {*old.get("open", [])}
        if (lost or new) and not await _awake(x):
            found = {"why": "stale", "unsure": True} if new else found | {"open": sorted({*found["open"], *lost}), "unsure": True}
        # The look after its next mark is still owed; what stays in the way (a shared address) is not asked at every mark.
        if old.get("unsure") and "why" in found and (found["why"] == "none" or found["why"] != old.get("why")):
            found["unsure"] = True
        if "why" in found:      # no verdict on this address: what was open is still said
            found |= {"open": old.get("open", []), "looked": old.get("looked")}
        else:
            found["looked"] = now
        # Meant to be open under one name of a host — under every one of them.
        twins = [k for k in ips if k.startswith("host:") and ips[k] == ips[x.key]] if ips[x.key] and x.key.startswith("host:") else []
        allowed = sorted({*old.get("allowed", []), *(p for k in twins for p in before.get(k, {}).get("allowed", []))})
        after[x.key] = {**found, "at": now, "watched": sorted(watched[ips[x.key]] | x.watched), "allowed": allowed,
                        "told": old.get("told", []), "since": old.get("since")}
    if not await _can_see():        # lost on the way: silence was not «closed»
        logger.warning("Open ports: my own way out closed on the way, nothing judged")
        return
    # «Так и должно быть» pressed while the ports were being asked must not be lost.
    async with _turn:
        for key, row in (await _load()).items():
            if key in after:
                after[key]["allowed"] = sorted({*after[key]["allowed"], *row.get("allowed", [])})
            elif row.get("allowed"):        # out of the list for a while: what is open on purpose stays known
                after[key] = {"allowed": row["allowed"]}
        await _save(after)
    for x in known:
        row = after[x.key]
        bad, told, since = _bad(row), row["told"], _since(row)
        fresh, shut = [p for p in bad if p not in told], [p for p in told if p not in row["open"]]
        if fresh and not await notifier.send(alert_text(x.name, fresh), Priority.NORMAL,
                                             reply_markup=allow_kb(x.key, fresh), opens=_about(x.key, fresh)):
            bad = [p for p in bad if p in told]         # not sent: owed at the next run
        if shut and not await notifier.send(shut_text(x.name, shut, since), Priority.NORMAL,
                                            closes=_about(x.key, shut)):
            bad += shut
        if sorted(bad) != told:
            async with _turn:
                state = await _load()
                if x.key in state:
                    state[x.key] |= {"told": sorted(bad), "since": {p: since.get(p, now) for p in bad}}
                    await _save(state)


def _about(key: str, ports: list[int]) -> str:
    """The message about these very ports: a part of them shut is a message of its own."""
    return f"ports:{key}:{','.join(map(str, sorted(ports)))}"


async def _before(before: dict[str, dict], known: list[Target], key: str, ip: str | None) -> dict:
    """What was known of the machine, under its other name too: one known by
    its report got a check of its address, or lost it."""
    rows = [before[key]] if key in before else []
    for other, row in before.items():
        if ip and other not in {x.key for x in known}:
            kind, _, name = other.partition(":")
            address = await _address(name) if kind == "job" else name
            if address and await _resolve(address) == ip:
                rows.append(row)
    whole = next((r for r in rows if "at" in r), {})        # the others hold only what is allowed
    return {**whole, "allowed": sorted({p for r in rows for p in r.get("allowed", [])})}


def _since(row: dict) -> dict[int, str]:
    """{port that was said: since when it is open}; before 4.3.1 a row had one time for all of them."""
    since = row.get("since") or {}
    return {int(p): at for p, at in since.items()} if isinstance(since, dict) else dict.fromkeys(row["told"], since)


def _bad(row: dict) -> list[int]:
    return [p for p in row.get("open", []) if p not in row.get("watched", []) and p not in row.get("allowed", [])]


def port_words(ports: list[int]) -> str:
    return ", ".join(f"{p} ({PORTS[p]})" if p in PORTS else str(p) for p in ports)


def alert_text(name: str, ports: list[int]) -> str:
    return t("🟠 {name}: из интернета открыт порт {ports}.\nСервер должен быть закрыт снаружи. Если порт открыт не "
             "нарочно — закрой его на сервере или в роутере.").format(name=esc(name), ports=port_words(ports))


def shut_text(name: str, ports: list[int], since: dict[int, str]) -> str:
    opened = {p: at for p in ports if (at := parse_iso_utc(since.get(p)))}
    lasted = {p: fmt_duration(int((utcnow() - at).total_seconds() // 60)) for p, at in opened.items()}
    if len({*lasted.values()}) > 1:         # each opened at its own time
        was = t(" Были открыты: {ports}.").format(ports=", ".join(f"{p} — {d}" for p, d in lasted.items()))
    else:
        was = t(" Был открыт {duration}.").format(duration=next(iter(lasted.values()))) if lasted else ""
    return t("✅ {name}: порт {ports} из интернета больше не открыт.").format(name=esc(name), ports=port_words(ports)) + was


def allow_kb(key: str, ports: list[int]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[allow_button(key, ports, ":a")]])


def allow_button(key: str, ports: list[int], tail: str = "") -> InlineKeyboardButton:
    """Names the machine by a short hash and the ports it was shown for."""
    return InlineKeyboardButton(text=t("👌 Так и должно быть"), callback_data=f"out:ok:{_tag(key)}:{_pack(ports)}{tail}")


def _pack(ports: Iterable[int]) -> str:
    """All of them in a few characters: a bit per port of PORTS, in hex —
    a new port goes to the end of PORTS, or the old buttons mean others."""
    return f"{sum(1 << i for i, p in enumerate(PORTS) if p in ports):x}"


def unpack(mask: str) -> list[int]:
    try:
        bits = int(mask, 16)
    except ValueError:
        return []
    return [p for i, p in enumerate(PORTS) if bits >> i & 1]


async def allow(tag: str, ports: list[int]) -> str | None:
    """The key whose ports are now open on purpose; None when the machine is gone."""
    hosts = {k: await _resolve(k.removeprefix("host:")) for k in await _load() if k.startswith("host:")}
    async with _turn:
        state = await _load()
        key = next((k for k in state if _tag(k) == tag), None)
        if key is not None:
            for k in {key, *(k for k, ip in hosts.items() if ip and ip == hosts.get(key) and k in state)}:
                state[k]["allowed"] = sorted({*state[k].get("allowed", []), *(p for p in ports if p in PORTS)})
            await _save(state)
    return key


async def verdicts() -> dict[str, Verdict]:
    return {key: _verdict(row, by_mark=key.startswith("job:")) for key, row in (await _load()).items()}


def _verdict(row: dict, by_mark: bool = False) -> Verdict:
    at, why = parse_iso_utc(row.get("at")), row.get("why")
    old = at is None or utcnow() - at > STALE
    if bad := _bad(row):
        looked = parse_iso_utc(row.get("looked"))
        when = t(" · проверено {date}").format(date=stamp(looked)) if looked and (old or why) else ""
        return Verdict("🟠", t("открыт порт {ports} — а должна быть закрыта").format(ports=port_words(bad)) + when, bad)
    if old:
        return unknown()
    if why:
        return Verdict("⏳" if why in ("none", "stale") else "⚠️", t(WHY.get(why, WHY["dns"])))
    if row.get("private"):
        return Verdict("✅", t("адрес домашний, из интернета её не видно"))
    meant = row.get("open", [])
    if meant or row.get("watched"):
        return Verdict("✅", t("открыто только нужное: {ports}").format(
            ports=", ".join(map(str, sorted({*meant, *row.get("watched", [])})))))
    return Verdict("✅", t("закрыто — смотрел адрес, с которого приходят отчёты") if by_mark else t("закрыто, как и должно быть"))


def unknown() -> Verdict:
    return Verdict("⏳", t("ещё не проверял"))
