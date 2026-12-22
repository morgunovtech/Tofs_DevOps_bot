"""What a site suffers from, finding by finding — «seo.sitemap_missing»,
«links.3f…», «reach5.ru!» («!» — critical). «📋 Дела» compares these sets
with what the owner has answered and has been told (services.todo).

A finding that stays the same between two looks keeps its name whether or
not an incident is open yet (the first day of a site has none). Two marks
are not findings: «?seo» — trouble is open, the last look could not say
which; «~seo» — the last look did not see all, so nothing is repaired by it."""

from db.database import get_active_incidents
from monitors import domain_checker, ssl_checker
from monitors.mail_checker import MAIL_CHECKS
from monitors.reach import countries_in, is_down
from services import humanize, sitestatus, todo
from utils.urls import ssl_applies

LOOKS = ("seo", "links")
PAGES = (1, 2, 4, 8, 16, 32)


def _red(critical: bool) -> str:
    return "!" if critical else ""


def _of_look(kind: str, status: dict, incident: dict | None) -> set[str]:
    look = status.get(kind) or {}
    failed = look.get("status") == "error"
    out = {f"~{kind}"} if failed or look.get("incomplete") else set()
    if not failed and look.get("marks"):
        return out | {f"{kind}.{x}" for x in look["marks"]}
    if incident is None:
        return out
    if failed or "marks" in look:
        return out | {f"?{kind}"}
    return out | {f"{kind}{incident['id']}{_red(incident['severity'] == 'critical')}"}


def _of_incident(i: dict, status: dict) -> set[str]:
    """The number tells this trouble from the next one of its kind."""
    kind, name, red = i["check_type"], f"{i['check_type']}{i['id']}", _red(i["severity"] == "critical")
    if kind == "reach":
        seen = (status.get("reach") or {}).get("seen") or {}
        down = {f"{name}.{c}{red}" for c, x in seen.items() if is_down(*x)}
        silent = any(c not in seen for c, *_ in countries_in(i.get("message")))
        return (down | ({f"~{name}"} if silent else set())) or {name + red}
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


async def alerted(incident_id: int):
    """An alert has gone: what it was about, for the morning message to tell
    a finding that joined the incident later. A 🟠 of search has no alert."""
    inc = next((i for i in await get_active_incidents() if i["id"] == incident_id), None)
    if inc is None or inc["check_type"] in MAIL_CHECKS:
        return
    kind = inc["check_type"]
    found = {k for k in of_site(inc["url"], await sitestatus.get(inc["site_id"]), [inc])
             if k[0] not in "?~" and todo.group(k) in (kind, f"{kind}{incident_id}") and (kind != "seo" or k.endswith("!"))}
    if found:
        await todo.remember([(f"site:{inc['site_id']}:{'+'.join(sorted(found))}", humanize.level_icon(inc["severity"]))])
