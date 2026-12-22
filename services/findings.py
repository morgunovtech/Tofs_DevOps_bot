"""What a site suffers from, finding by finding — «seo.sitemap_missing»,
«links.3f…», «reach5.ru!» («!» — critical). «📋 Дела» compares these sets
with what the owner has answered and has been told (services.todo).

A finding that stays the same between two looks keeps its name whether or
not an incident is open yet (the first day of a site has none), and a look
that failed changes nothing: the snapshot carries the last known findings on
(sitestatus.known_marks, «down» of reach). Two marks are not findings:
«?links» — mended, the incident waits for a full round; «~deep7» — the pages
are a sample, fewer of them repairs nothing."""

import json

from db.database import get_active_incidents, get_all_sites, get_state, set_state
from monitors import domain_checker, links_checker, ssl_checker
from monitors.mail_checker import MAIL_CHECKS
from monitors.reach import countries_in, is_down
from services import humanize, sitestatus, todo
from utils.urls import ssl_applies

LOOKS = ("seo", "links")
PAGES = (1, 2, 4, 8, 16, 32)
ALERTS_READ = "todo_alerts_read"


def seo_marks(problems: list[dict]) -> list[str]:
    return sorted({f"{p.get('code') or '?'}{_red(p.get('severity') == 'critical')}" for p in problems})


def _red(critical: bool) -> str:
    return "!" if critical else ""


def _name(incident: dict) -> str:
    """The number tells this trouble from the next one of its kind."""
    return f"{incident['check_type']}{incident['id']}{_red(incident['severity'] == 'critical')}"


def _of_look(kind: str, status: dict, incident: dict | None) -> set[str]:
    look = status.get(kind) or {}
    if look.get("marks"):
        return {f"{kind}.{x}" for x in look["marks"]}
    if incident is None:
        return set()
    return {f"?{kind}" if "marks" in look else _name(incident)}


def _of_incident(i: dict, status: dict) -> set[str]:
    kind, name, red = i["check_type"], f"{i['check_type']}{i['id']}", _red(i["severity"] == "critical")
    if kind == "reach":
        look = status.get("reach") or {}
        down = look["down"] if "down" in look else [c for c, x in (look.get("seen") or {}).items() if is_down(*x)]
        return {f"{name}.{c}{red}" for c in down} or {name + red}
    if kind == "deep":      # other pages at every look: twice as many is news, not another page
        n = (status.get("deep") or {}).get("errors") or 0
        return {name + red, f"~{name}", *(f"{name}.{p}{red}" for p in PAGES if p <= n)}
    if kind in ("security", "exposed"):
        codes = [f["code"] for f in (status.get("security") or {}).get("findings") or []]
        return {name + red, *(f"{name}.{c}{red}" for c in codes if c.startswith("exposed_") == (kind == "exposed"))}
    return {name + red}


def _days(kind: str, url: str, status: dict, incident: dict | None) -> set[str]:
    """A certificate or a domain that ends: the look or the incident, one name."""
    checker, look = (ssl_checker, status.get("ssl")) if kind == "ssl" else (domain_checker, status.get("domain"))
    days = (look or {}).get("days_left")
    if (look or {}).get("unsupported") or (kind == "ssl" and not ssl_applies(url)):
        days = None
    near = days is not None and days <= checker.WARN_DAYS
    red = (near and days <= checker.CRITICAL_DAYS) or (incident is not None and incident["severity"] == "critical")
    return {kind + _red(red)} if near or incident is not None else set()


def of_site(url: str, status: dict, incidents: list[dict]) -> set[str]:
    """incidents — the site's open ones."""
    by_kind = {i["check_type"]: i for i in incidents if i["check_type"] not in MAIL_CHECKS}
    out = {"blind"} if (status.get("avail") or {}).get("status") == "unknown" else set()
    for kind in LOOKS:
        out |= _of_look(kind, status, by_kind.pop(kind, None))
    for kind in ("ssl", "domain"):
        out |= _days(kind, url, status, by_kind.pop(kind, None))
    for i in by_kind.values():
        out |= _of_incident(i, status)
    return out


async def about(incident_id: int) -> tuple[str, str] | None:
    """(key, icon) of what an alert about the incident says now, for the
    morning message to tell a finding that joins it later. A 🟠 of search
    has no alert; mail says each of its findings itself."""
    inc = next((i for i in await get_active_incidents() if i["id"] == incident_id), None)
    if inc is None or inc["check_type"] in MAIL_CHECKS:
        return None
    kind, status = inc["check_type"], await sitestatus.get(inc["site_id"])
    if kind == "reach" and (named := [c for c, *_ in countries_in(inc["message"])]):
        status["reach"] = {"down": named}       # a country silent just then was not in the message
    found = {k for k in of_site(inc["url"], status, [inc])
             if k[0] not in "?~" and todo.group(k) in (kind, f"{kind}{incident_id}") and (kind != "seo" or k.endswith("!"))}
    return (f"site:{inc['site_id']}:{'+'.join(sorted(found))}", humanize.level_icon(inc["severity"])) if found else None


async def alerted(incident_id: int):
    if said := await about(incident_id):
        await todo.remember([said])


async def read_alerts():
    """Once, after the update to 4.0: what was announced before it is not news."""
    if await get_state(ALERTS_READ):
        return
    for site in await get_all_sites():      # the snapshots of 3.x have no marks
        status = await sitestatus.get(site["id"])
        if "problems" in (seo := status.get("seo") or {}) and "marks" not in seo:
            await sitestatus.patch(site["id"], "seo", marks=seo_marks(seo["problems"]))
        broken = await get_state(f"links_broken:{site['id']}")
        if broken and "marks" not in (status.get("links") or {}):
            await sitestatus.patch(site["id"], "links", marks=links_checker.marks(json.loads(broken)))
    for i in await get_active_incidents():
        if i["alerted_at"]:
            await alerted(i["id"])
    await set_state(ALERTS_READ, "1")
