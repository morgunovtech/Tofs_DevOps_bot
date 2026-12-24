"""What the owner said about the things in «📋 Дела» (handlers.todo draws
them), and which of them the owner has already seen.

A thing is known by its key and its level. Three answers:
- «Сделал» hides it for a day: still there tomorrow — it is back;
- «Напомнить позже» hides it until the day chosen;
- «Не надо» hides it while the problem lasts at this level.
A thing that got worse (🟠 → 🔴) is back at once, whatever was said.

One site has many troubles at once, so its key is a set of findings
(SEVERAL): an answer holds for the findings it was given to. narrow() takes
out of it what has been repaired — back again, it is a new one.

An answer is dropped as soon as its thing is seen in order (healed), or
has been gone for GONE_DAYS: a line that missed one report keeps its answer,
the same trouble after a recovery is a new one. The names of things may be the owner's private ones
(subscriptions), so both rows stay out of the copy sent to Telegram
(db.database._PRIVATE_STATE)."""

import asyncio
import hashlib
import json
from collections.abc import Awaitable, Callable, Hashable, Iterable
from datetime import datetime, timedelta
from functools import wraps
from typing import NamedTuple

from db.database import get_state, set_state
from services.humanize import RANK
from utils.clock import utcnow
from utils.i18n import plural, t
from utils.text import esc, parse_iso_utc

MARKS, KNOWN, EVENTS = "todo_marks", "todo_known", "todo_events"
GONE_DAYS = 3
SEVERAL = ("site", "mail", "open", "search", "vulns", "skipped", "pr", "gh", "jobs", "pub")      # one thing, several troubles: covers()


_turn = asyncio.Lock()


def _alone(fn):
    """The rows are read, changed and written back: one change at a time."""
    @wraps(fn)
    async def run(*args, **kwargs):
        async with _turn:
            return await fn(*args, **kwargs)
    return run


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
    event: str | None = None        # something that happened (events): «Сделал» closes it
    ports: tuple[str, tuple[int, ...]] | None = None     # a machine's open ports: «Так и должно быть»
    waits: str = ""                 # nothing for the owner to do yet, and why: kept with what is put aside
    report: tuple[str, str, str] | None = None      # a line of a report: (job, its title, the line's name)
    alone: bool = False             # fold() leaves it as it is
    full: str = ""                  # the words of the card, when the list cuts them short
    parts: tuple["Thing", ...] = ()     # several lines of one report, drawn as one thing: each keeps its key

    @property
    def tag(self) -> str:
        """Whose it is and what is wrong: a button of a thing that has
        changed since finds the thing as it is now."""
        whose = f"lines:{self.report[0]}:{self.section}" if self.report else _whose(self.key)
        return "".join(hashlib.sha1(x.encode()).hexdigest()[:6] for x in (whose, self.key))

    @property
    def each(self) -> tuple["Thing", ...]:
        """What is stored, answered and healed: the lines, not their sum."""
        return self.parts or (self,)


NAMED = 4       # lines of a joined thing named in the list; the card has them all


def fold(things: Iterable[Thing], apart: Callable[[Thing], Hashable] = lambda _: None) -> list[Thing]:
    """One report — one thing: its lines about one section are drawn
    together, in the place of the first. For the screen only: answers, what
    has been seen and what has healed stay with each line. apart: lines that
    differ in it are not joined."""
    groups: dict[Hashable, list[Thing]] = {}
    for i, x in enumerate(things):
        groups.setdefault((x.report[0], x.section, apart(x)) if x.report and not x.alone else i, []).append(x)
    return [_joined(mine) if len(mine) > 1 else mine[0] for mine in groups.values()]


def _joined(mine: list[Thing]) -> Thing:
    job, title, _ = mine[0].report
    names = [x.report[2] for x in mine]
    more = t(" и ещё {n}").format(n=len(names) - NAMED) if len(names) > NAMED else ""
    words = t("{n} {remarks}: {names}").format(n=len(mine), remarks=plural(len(mine), "замечание", "замечания", "замечаний"),
                                               names=", ".join(names[:NAMED]) + more)
    return mine[0]._replace(key=f"lines:{job}:{'+'.join(sorted(x.key for x in mine))}", title=title, words=words,
                            report=(job, title, ""), parts=tuple(mine))


def line(x: Thing) -> str:
    return f"{x.icon} {esc(x.title)} — {esc(x.words)}"


def seen(things: Iterable[Thing], *, card: bool = False) -> list[tuple[str, str]]:
    """What a list names — «и ещё N» names nothing — or a card, which has it all."""
    return [(x.key, x.icon) for thing in things for x in (thing.each if card else thing.each[:NAMED])]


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


@_alone
async def hide(key: str, icon: str, until: datetime | None):
    """until=None — while the problem lasts."""
    found = await marks()
    found[key] = {"icon": icon, "until": until.isoformat() if until else None, "seen": utcnow().isoformat()}
    await set_state(MARKS, json.dumps(found, ensure_ascii=False))
    known = await _load(KNOWN)      # back in the list one day — then it is news again
    left = _without(known, key)
    if left != known:
        await set_state(KNOWN, json.dumps(left, ensure_ascii=False))


@_alone
async def show(keys: Iterable[str]):
    """Take the answers back."""
    found = await marks()
    for key in keys:
        found.pop(key, None)
    await set_state(MARKS, json.dumps(found, ensure_ascii=False) if found else None)


async def events() -> dict[str, dict]:
    """What happened once and no check can see again — a login to Cloudflare,
    another NS: waits for the owner's answer, however long it takes."""
    return {k: v for k, v in (await _load(EVENTS)).items() if isinstance(v, dict)}


@_alone
async def happened(key: str, **what):
    """icon, section, title, words, callback, todo — as in Thing; the rest is the caller's."""
    await set_state(EVENTS, json.dumps({**await events(), key: what}, ensure_ascii=False))


@_alone
async def close(keys: Iterable[str]):
    found, keys = await events(), set(keys)
    if keys & set(found):
        left = {k: v for k, v in found.items() if k not in keys}
        await set_state(EVENTS, json.dumps(left, ensure_ascii=False) if left else None)


def hidden(mark: dict | None, icon: str) -> bool:
    if not mark or RANK.get(icon, 9) < RANK.get(mark.get("icon"), 9):
        return False
    until = parse_iso_utc(mark.get("until"))
    return mark.get("until") is None or (until is not None and utcnow() < until)


# «<whose>:<what is wrong with it now>» — another reason is another thing, about the same.
_OF_ONE = ("job:", "own:backup:", "own:deploy:", "own:payments:", "bill:", "charge:")


def _whose(key: str) -> str:
    if key.startswith(("own:conn:", "own:container:")):      # own:conn:<name>, and :<reason> for some of them
        return ":".join(key.split(":")[:3])
    return key.rpartition(":")[0] if key.startswith(_OF_ONE) else _set(key)[0]


def _set(key: str) -> tuple[str, set[str]]:
    """(whose, its findings): «site:<id>:<finding+finding!>», «!» — critical;
    «?seo» and «~seo» are marks, not findings (services.findings)."""
    head, _, kinds = key.rpartition(":")
    return (head, set(kinds.split("+"))) if head.split(":")[0] in SEVERAL else (key, set())


def group(finding: str) -> str:
    return finding.rstrip("!").split(".")[0]


def _in(finding: str, had: set[str]) -> bool:
    """Among them: the same, or a milder one."""
    return finding in had or f"{finding}!" in had or (finding[0] == "?" and finding[1:] in {group(h) for h in had})


def covers(said: str, key: str) -> bool:
    """Said about the same thing, whose findings are now the same, fewer or milder."""
    (whose, had), (head, now) = _set(said), _set(key)
    return whose == head and all(_in(k, had) for k in now if k[0] != "~")


def concerns(said: str, key: str) -> bool:
    """At least one of the findings it was said about is still there."""
    (whose, had), (head, _) = _set(said), _set(key)
    return whose == head and (not had or _narrowed(said, key) is not None)


def _without(known: dict, key: str) -> dict:
    """What has been seen, less this."""
    head, gone = _set(key)
    left = {}
    for k, icon in known.items():
        whose, had = _set(k)
        if whose != head:
            left[k] = icon
        elif rest := {x for x in had if x.rstrip("!") not in {g.rstrip("!") for g in gone}}:
            left[f"{head}:{'+'.join(sorted(rest))}"] = icon
    return left


def _narrowed(said: str, key: str) -> str | None:
    """What is left of an old key; None — nothing."""
    (head, had), (_, now) = _set(said), _set(key)
    unsure = {k[1:] for k in now if k[0] in "?~"}
    left = set()
    for k in had:
        if k[0] != "~" and (k in now or f"{k}!" in now or group(k) in unsure):
            left.add(k)
        elif k.rstrip("!") in now:
            left.add(k.rstrip("!"))
    return f"{head}:{'+'.join(sorted(left))}" if left else None


@_alone
async def narrow(present: Iterable[str]):
    """A finding that is no longer there leaves the answers and the list of
    what has been seen."""
    now = {_set(key)[0]: key for key in present if key.split(":")[0] in SEVERAL}
    for state, found in ((MARKS, await marks()), (KNOWN, await _load(KNOWN))):
        left = {}
        for key, value in found.items():
            whose = _set(key)[0]
            if (new_key := _narrowed(key, now[whose]) if whose in now else key):
                left[new_key] = value
        if left != found:
            await set_state(state, json.dumps(left, ensure_ascii=False) if left else None)


@_alone
async def mended(site_id: int, kind: str, old: Iterable[str], now: Iterable[str]):
    """A check has seen these findings repaired: broken again, they are news,
    even when nobody looked in between. «?kind» keeps the answer for an
    incident that waits for its full round."""
    head, now = f"site:{site_id}", set(now)
    gone = {f"{kind}.{m}": f"{kind}.{m.rstrip('!')}" if m.rstrip("!") in now else f"?{kind}" for m in old if m not in now}
    if not gone:
        return
    for row in (MARKS, KNOWN):
        found = await _load(row)
        left = {}
        for key, value in found.items():
            whose, had = _set(key)
            left[f"{head}:{'+'.join(sorted({gone.get(k, k) for k in had}))}" if whose == head else key] = value
        if left != found:
            await set_state(row, json.dumps(left, ensure_ascii=False))


@_alone
async def healed(is_fine: Callable[[str], bool]):
    """These are in order again: what was said about them, and that they were
    seen, is over — broken once more, they are news."""
    if over := [key for key in await marks() if is_fine(key)]:
        await show.__wrapped__(over)
    known = await _load(KNOWN)
    left = {k: v for k, v in known.items() if not is_fine(k)}
    if left != known:
        await set_state(KNOWN, json.dumps(left, ensure_ascii=False))


def hiding(found: dict[str, dict], key: str, icon: str) -> str | None:
    """The answer that hides the thing."""
    return next((said for said, mark in found.items() if covers(said, key) and hidden(mark, icon)), None)


@_alone
async def tidy(present: Iterable[str]) -> set[str]:
    """Once a day (the morning run): drops the answers whose thing is long
    gone and the names of things that are no longer there. Returns the
    answers whose day has come: the owner asked to be reminded of them. Their
    answers stay until show() — a message that did not go is owed."""
    present, now = set(present), utcnow()
    found, kept, back = await marks(), {}, set()

    def there(said: str) -> bool:
        return any(concerns(said, key) for key in present)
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
    """The keys, of (key, icon), with something the owner has not seen yet,
    or has seen milder. An answer counts as seen until its day comes."""
    known, now = await _load(KNOWN), utcnow()
    told: dict[str, set[str]] = {}
    for key in (*known, *(k for k, m in (await marks()).items() if not m.get("until") or parse_iso_utc(m["until"]) > now)):
        head, had = _set(key)
        told.setdefault(head, set()).update(had)

    def fresh(key: str, icon: str) -> bool:
        head, found = _set(key)
        if found:
            return any(not _in(k, told.get(head, set())) for k in found if k[0] != "~")
        return RANK.get(icon, 9) < RANK.get(known.get(key), 9)
    return {key for key, icon in things if fresh(key, icon)}


@_alone
async def remember(things: Iterable[tuple[str, str]]):
    """The owner has seen them: a screen or a message showed them."""
    known = await _load(KNOWN)
    now = {**known, **dict(things)}
    if now != known:
        await set_state(KNOWN, json.dumps(now, ensure_ascii=False))
