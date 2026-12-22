"""What the owner said about the things in «📋 Дела» (handlers.todo draws
them), and which of them the owner has already seen.

A thing is known by its key and its level. Three answers:
- «Сделал» hides it for a day: still there tomorrow — it is back;
- «Напомнить позже» hides it until the day chosen;
- «Не надо» hides it while the problem lasts at this level.
A thing that got worse (🟠 → 🔴) is back at once, whatever was said.

An answer is dropped as soon as its thing is seen in order (healed), or
has been gone for GONE_DAYS: a line that missed one report keeps its answer,
the same trouble after a recovery is a new one. The names of things may be the owner's private ones
(subscriptions), so both rows stay out of the copy sent to Telegram
(db.database._PRIVATE_STATE)."""

import hashlib
import json
from collections.abc import Awaitable, Callable, Iterable
from datetime import datetime, timedelta
from typing import NamedTuple

from db.database import get_state, set_state
from services.servers import RANK
from utils.clock import utcnow
from utils.text import esc, parse_iso_utc

MARKS, KNOWN = "todo_marks", "todo_known"
GONE_DAYS = 3
SEVERAL = ("site", "mail", "open")      # one thing, several troubles: covers()


class Thing(NamedTuple):
    key: str                        # stable while the problem is the same one
    icon: str
    section: str                    # sites | bots | machines | copies | ends
    title: str
    words: str
    callback: str | None = None     # its own screen
    todo: str = ""                  # what to do, when its source says so
    url: str | None = None
    bill: int | None = None         # a payment: «Сделал» moves its date
    hush: str | None = None         # a payment: «Не надо» switches its reminders off
    incident: int | None = None     # a site that is down: put aside, its «лежит уже…» goes quiet too
    said: bool = False              # the bot writes about it by itself: the morning message leaves it out
    ports: tuple[str, tuple[int, ...]] | None = None     # a machine's open ports: «Так и должно быть»

    @property
    def tag(self) -> str:
        return hashlib.sha1(self.key.encode()).hexdigest()[:12]


def line(x: Thing) -> str:
    return f"{x.icon} {esc(x.title)} — {esc(x.words)}"


def seen(things: list[Thing]) -> list[tuple[str, str]]:
    return [(x.key, x.icon) for x in things]


_collect: Callable[[], Awaitable[tuple[list[Thing], list[Thing]]]] | None = None


def provide(fn: Callable[[], Awaitable[tuple[list[Thing], list[Thing]]]]):
    """handlers.todo knows how to gather the things; the reports only ask."""
    global _collect
    _collect = fn


async def waiting() -> tuple[list[Thing], list[Thing]]:
    """(what waits for the owner, what the owner has put aside)"""
    return await _collect() if _collect else ([], [])


async def _load(key: str) -> dict:
    try:
        data = json.loads(await get_state(key) or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


async def marks() -> dict[str, dict]:
    return {k: v for k, v in (await _load(MARKS)).items() if isinstance(v, dict)}


async def hide(key: str, icon: str, until: datetime | None):
    """until=None — while the problem lasts."""
    found = await marks()
    found[key] = {"icon": icon, "until": until.isoformat() if until else None, "seen": utcnow().isoformat()}
    await set_state(MARKS, json.dumps(found, ensure_ascii=False))
    known = await _load(KNOWN)      # back in the list one day — then it is news again
    left = {k: v for k, v in known.items() if not covers(k, key)}
    if left != known:
        await set_state(KNOWN, json.dumps(left, ensure_ascii=False))


async def show(keys: Iterable[str]):
    """Take the answers back."""
    found = await marks()
    for key in keys:
        found.pop(key, None)
    await set_state(MARKS, json.dumps(found, ensure_ascii=False) if found else None)


def hidden(mark: dict | None, icon: str) -> bool:
    if not mark or RANK.get(icon, 9) < RANK.get(mark.get("icon"), 9):
        return False
    until = parse_iso_utc(mark.get("until"))
    return mark.get("until") is None or (until is not None and utcnow() < until)


def covers(said: str, key: str) -> bool:
    """An answer about a thing with several troubles in it («site:<id>:<kind+kind!>»,
    «!» — critical) holds while they are the same, fewer or milder; one more,
    or one that got worse, is a new thing."""
    if said == key:
        return True
    (whose, _, before), (head, _, now) = said.rpartition(":"), key.rpartition(":")
    had = set(before.split("+"))
    return whose == head and head.split(":")[0] in SEVERAL and all(k in had or f"{k}!" in had for k in now.split("+"))


async def healed(is_fine: Callable[[str], bool]):
    """These are in order again: what was said about them, and that they were
    seen, is over — broken once more, they are news."""
    if over := [key for key in await marks() if is_fine(key)]:
        await show(over)
    known = await _load(KNOWN)
    left = {k: v for k, v in known.items() if not is_fine(k)}
    if left != known:
        await set_state(KNOWN, json.dumps(left, ensure_ascii=False))


def hiding(found: dict[str, dict], key: str, icon: str) -> str | None:
    """The answer that hides the thing."""
    return next((said for said, mark in found.items() if covers(said, key) and hidden(mark, icon)), None)


async def tidy(present: Iterable[str]) -> set[str]:
    """Once a day (the morning run): drops the answers whose thing is long
    gone and the names of things that are no longer there. Returns the
    answers whose day has come: the owner asked to be reminded of them. Their
    answers stay until show() — a message that did not go is owed."""
    present, now = set(present), utcnow()
    found, kept, back = await marks(), {}, set()

    def there(said: str) -> bool:
        return any(covers(said, key) for key in present)
    for key, mark in found.items():
        seen, until = parse_iso_utc(mark.get("seen")), parse_iso_utc(mark.get("until"))
        if until and until <= now:
            if there(key):
                kept[key] = mark
                back.add(key)
            continue
        if there(key):
            kept[key] = {**mark, "seen": now.isoformat()}
        elif seen and now - seen < timedelta(days=GONE_DAYS):
            kept[key] = mark
    if kept != found:
        await set_state(MARKS, json.dumps(kept, ensure_ascii=False) if kept else None)
    known = await _load(KNOWN)
    left = {k: v for k, v in known.items() if there(k)}
    if left != known:
        await set_state(KNOWN, json.dumps(left, ensure_ascii=False))
    return back


async def new(things: Iterable[tuple[str, str]]) -> set[str]:
    """The keys, of (key, icon), the owner has not seen yet — or has seen milder."""
    known = await _load(KNOWN)
    return {key for key, icon in things
            if RANK.get(icon, 9) < min((RANK.get(was, 9) for k, was in known.items() if covers(k, key)), default=9)}


async def grown(keys: Iterable[str]) -> set[str]:
    """The sites with one more dead link than the owner has seen: it joins
    the incident already announced, and no message says so."""
    seen: dict[str, set[str]] = {}
    for key in await _load(KNOWN):
        head, _, kinds = key.rpartition(":")
        seen.setdefault(head, set()).update(kinds.split("+"))

    def more(key: str) -> bool:
        head, _, kinds = key.rpartition(":")
        had = seen.get(head, set())
        return any(k.startswith("links") and "." in k and k not in had and
                   any(h.startswith(k.split(".")[0] + ".") for h in had) for k in kinds.split("+"))
    return {key for key in keys if more(key)}


async def remember(things: Iterable[tuple[str, str]]):
    """The owner has seen them: a screen or a message showed them."""
    known = await _load(KNOWN)
    now = {**known, **dict(things)}
    if now != known:
        await set_state(KNOWN, json.dumps(now, ensure_ascii=False))
