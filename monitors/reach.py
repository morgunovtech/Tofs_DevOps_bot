"""Does the site open where its visitors are — every 30 minutes, via check-host.net.

The bot checks from wherever it is hosted. A site can answer there and be
unreachable in the country the owner's visitors live in: a blocked address,
a hosting or a CDN that country cannot reach. For each country the owner
picked, every check-host node there (up to three) is asked for the site's
origin. A country where fewer than half of the answering nodes opened it is
«down» for that round, and the incident opens on the second round in a row —
one silent node or a hiccup is not a block.

Its own opt-in: no country picked — nothing is sent. Only the origin goes
out, never a path or a query, and never an internal address (the same gate
as the second opinion).

The nodes stand in data centres: a block applied only by home or mobile
providers may not show there. A 🔴 here is a fact; a quiet check is not a
promise.
"""

import asyncio
import logging
import re
from dataclasses import dataclass, field

import aiohttp

from db.database import (
    get_active_incidents,
    get_or_create_site,
    get_recent_check_statuses,
    resolve_incident,
    save_check,
    save_incident,
)
from monitors.base import CheckResult
from monitors.region import origin
from monitors.second_opinion import API, TIMEOUT, endpoint_for, node_up
from services import integrations, sitestatus
from utils.net import resolves_private
from utils.text import err_text
from utils.urls import site_label

logger = logging.getLogger(__name__)

NODES_PER_COUNTRY = 3
POLL_PAUSES = (3, 3, 4, 5, 5)   # 20 seconds for the nodes to report
PAUSE_BETWEEN_SITES = 2.0       # be polite to check-host.net
# The incident's text: a key for humanize's rules, not a sentence.
PREFIX = "не открывается из: "
_SEEN = re.compile(r"([a-z]{2}) (\d+)/(\d+)")


@dataclass
class ReachResult(CheckResult):
    # country code → (nodes that opened the site, nodes that answered)
    seen: dict[str, tuple[int, int]] = field(default_factory=dict)


def nodes_for(countries: tuple[str, ...]) -> list[str]:
    """ru → ru1…ru3.node.check-host.net; a node that does not exist is
    simply absent from the service's answer."""
    return [f"{c}{n}.node.check-host.net" for c in countries for n in range(1, NODES_PER_COUNTRY + 1)]


def is_down(opened: int, answered: int) -> bool:
    """Fewer than half of the nodes that answered opened the site; a country
    whose nodes said nothing has no verdict."""
    return answered > 0 and opened * 2 < answered


def message(down: dict[str, tuple[int, int]]) -> str:
    return PREFIX + ", ".join(f"{c} {opened}/{answered}" for c, (opened, answered) in sorted(down.items()))


def countries_in(text: str | None) -> list[tuple[str, int, int]]:
    """[(country, opened, answered)] of an incident's text."""
    return [(c, int(a), int(b)) for c, a, b in _SEEN.findall((text or "").removeprefix(PREFIX))]


async def ask(url: str, countries: tuple[str, ...]) -> dict[str, tuple[int, int]]:
    """{country: (opened, answered)} for the countries whose nodes answered;
    {} — nothing may be asked about this address, or the service gave no answer."""
    page = origin(url)
    target = endpoint_for(page)
    if not target or target[0] != "check-http" or await resolves_private(page):
        return {}
    results: dict = {}
    try:
        async with aiohttp.ClientSession(timeout=TIMEOUT, headers={"Accept": "application/json"}) as session:
            params = [("host", page)] + [("node", node) for node in nodes_for(countries)]
            async with session.get(f"{API}/check-http", params=params) as resp:
                if resp.status != 200:
                    await integrations.record_result("checkhost", False, f"HTTP {resp.status}")
                    return {}
                started = await resp.json()
            request_id = started.get("request_id") if isinstance(started, dict) else None
            if not request_id:
                return {}
            for pause in POLL_PAUSES:
                await asyncio.sleep(pause)
                async with session.get(f"{API}/check-result/{request_id}") as resp:
                    if resp.status != 200:
                        continue
                    got = await resp.json()
                if isinstance(got, dict) and got:
                    results = got
                    if all(v is not None for v in got.values()):
                        break
        if results:
            await integrations.record_result("checkhost", True)
    except Exception as e:
        logger.warning("Reach check via check-host failed for %s: %s", site_label(url), err_text(e))
        await integrations.record_result("checkhost", False, err_text(e))
        return {}
    seen: dict[str, tuple[int, int]] = {}
    for node, node_result in results.items():
        verdict = None if node_result is None else node_up("check-http", node_result)
        if verdict is not None:
            opened, answered = seen.get(node[:2].lower(), (0, 0))
            seen[node[:2].lower()] = (opened + verdict, answered + 1)
    return seen


async def check_reach(url: str, countries: tuple[str, ...]) -> ReachResult:
    site_id = await get_or_create_site(url)
    r = ReachResult(url=url, site_id=site_id)
    snap = await sitestatus.get(site_id)
    if (snap.get("avail") or {}).get("status") not in (None, "ok"):
        return r      # down for the bot too: that is the availability monitor's alert
    r.seen = await ask(url, countries)
    if not r.seen:
        return r      # no verdict: nothing opens, nothing closes
    down = {c: v for c, v in r.seen.items() if is_down(*v)}
    old = snap.get("reach") or {}
    was = old["down"] if "down" in old else [c for c, v in (old.get("seen") or {}).items() if is_down(*v)]     # 3.x
    silent = {c for c in was if c in countries and c not in r.seen}
    await sitestatus.update(site_id, "reach", seen={c: list(v) for c, v in r.seen.items()},
                            down=sorted(silent | set(down)))      # a country that did not answer is as it was
    if down:
        r.status, r.error = "critical", message(down)
        previous = await get_recent_check_statuses(site_id, "reach", 1)
        await save_check(site_id, "reach", "error", details=r.error)
        if previous[:1] == ["error"]:
            r.incident_id, r.incident_new = await save_incident(site_id, "reach", r.error, severity="critical")
        return r
    await save_check(site_id, "reach", "ok", details=", ".join(
        f"{c} {opened}/{answered}" for c, (opened, answered) in sorted(r.seen.items())))
    # The incident closes only when every country it named answered this
    # round — a country whose nodes stayed silent has not recovered.
    named = next((countries_in(i["message"]) for i in await get_active_incidents()
                  if i["site_id"] == site_id and i["check_type"] == "reach"), [])
    if all(c in r.seen for c, _, _ in named):
        closed = await resolve_incident(site_id, "reach")
        r.recovered, r.resolved_incident = closed is not None, closed
    return r


async def check_all_reach(urls: list[str], countries: tuple[str, ...]) -> list[ReachResult]:
    """One site after another: each round is a request to a free service."""
    out = []
    for url in urls:
        try:
            out.append(await check_reach(url, countries))
        except Exception:
            logger.exception("Reach check of %s failed", site_label(url))
        await asyncio.sleep(PAUSE_BETWEEN_SITES)
    return out
