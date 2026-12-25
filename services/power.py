"""⚡ The power where a machine stands, as the machine itself tells it.

A machine behind a UPS (zima-server's power.sh) knows what nobody can check
from afar: the mains went, it is shutting down on the battery, it is up
again, the internet was gone from then till then. It keeps what it could not
send and sends it once there is a connection, so an event may be hours old.

  POST /api/heartbeat/<job's token>/<job>   beside "items" or without them
  {"power": [{"id": 1798177660, "event": "lost", "at": 1798177660, "charge": 98}, …]}   ≤ 60 events

  lost     the mains went, running on the battery        charge — %, optional
  off      shutting down on the battery; it will come up by itself when the mains is back
  on       up again after a power cut (so the mains is back)
  back     the mains is back, it never went off
  offline  there was no internet: "at" … "until"

"at" and "until" are epoch seconds. "id" is a number that grows with every event: what was sent
twice (the answer got lost) is told once. An event of a kind the bot does not
know is skipped. This is not a mark: only the report says how the machine is."""

import asyncio
import json
import sqlite3
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

from db.database import get_state, set_state
from services import health, settings
from utils.clock import stamp, to_local
from utils.i18n import fmt_duration, t
from utils.text import esc

EVENTS = ("lost", "off", "on", "back", "offline")
DARK = ("lost", "off")
MAX_EVENTS = 60
KEEP = 60                                   # events of one power cut, remembered
LINES = 40                                  # and told: a message has room for so many
_turn = asyncio.Lock()
_unsaved: dict[str, "Power"] = {}            # told, but the database refused the write: not told again
EPOCHS = range(10**9, 4 * 10**9)            # 2001 … 2096: what a time can be


class Power(NamedTuple):
    """What is known of the last power cut: its events, oldest first."""
    seen: int = 0
    events: tuple[dict, ...] = ()

    @property
    def last(self) -> dict | None:
        """The last word about the mains; «offline» is not about it."""
        return next((e for e in reversed(self.events) if e["event"] != "offline"), None)

    @property
    def dark(self) -> bool:
        return bool(self.last) and self.last["event"] in DARK


def parse(raw) -> list[dict]:
    """The events of a request, by id; ValueError says what is wrong."""
    if not isinstance(raw, list) or not raw:
        raise ValueError("power: a non-empty list is required")
    if len(raw) > MAX_EVENTS:
        raise ValueError(f"power: at most {MAX_EVENTS}")
    out = []
    for i, e in enumerate(raw):
        if not isinstance(e, dict):
            raise ValueError(f"power[{i}]: an object is required")
        kind = e.get("event")
        if kind not in EVENTS:
            continue
        if type(e.get("id")) is not int or not 0 < e["id"] < 2**53:
            raise ValueError(f"power[{i}].id: a number that grows")
        for key in ("at",) + (("until",) if kind == "offline" else ()):
            if type(e.get(key)) is not int or e[key] not in EPOCHS:
                raise ValueError(f"power[{i}].{key}: epoch seconds")
        charge = e.get("charge")
        if charge is not None and (type(charge) is not int or not 0 <= charge <= 100):
            raise ValueError(f"power[{i}].charge: 0 to 100")
        out.append({k: e[k] for k in ("id", "event", "at", "charge") if e.get(k) is not None}
                   # A clock set right in between: refused, it would come back forever and hold up the rest.
                   | ({"until": e["until"], "at": min(e["at"], e["until"])} if kind == "offline" else {}))
    return sorted(out, key=lambda e: e["id"])


async def of(job: str) -> Power:
    if job in _unsaved:
        return _unsaved[job]
    try:
        raw = json.loads(await get_state(f"hb_power:{job}") or "null")
        return Power(raw["seen"], tuple(raw["events"]))
    except (ValueError, TypeError, KeyError):
        return Power()


async def note(job: str, events: list[dict], send: Callable[[str], Awaitable], heard: datetime | None = None) -> bool:
    """Tell the new events of a request and remember them — in this order: what
    `send` did not take is not «told», and the sender's repeat tells it. False then.
    `heard` — when the job was last in touch: a gap in the internet since then is still to be named."""
    async with _turn:                       # a repeat may come while the first is still being sent
        was = await of(job)
        now, fresh = _hear(was, events, heard)
        if now.seen == was.seen:
            return job not in _unsaved or await _save(job, was)
        if any(e["event"] != "offline" for e in fresh) and not await send(message(job, now, fresh)):
            return False
        if job not in settings.heartbeat_jobs():
            return True                     # removed meanwhile: nothing of it stays
        return await _save(job, Power(now.seen, tuple(_kept(now.events))))


async def _save(job: str, power: Power) -> bool:
    """False — the database refused: known in memory, so not told again; the sender's repeat saves it."""
    try:
        await set_state(f"hb_power:{job}", json.dumps({"seen": power.seen, "events": power.events}))
    except sqlite3.OperationalError as e:
        health.db_write_failed(e)
        if job in settings.heartbeat_jobs():
            _unsaved[job] = power
        return False
    _unsaved.pop(job, None)
    return True


def forget(job: str):
    """The job is removed: added again under the same name, it starts clean."""
    _unsaved.pop(job, None)


def _gap_since(e: dict, heard: datetime | None) -> bool:
    return heard is None or datetime.fromtimestamp(e["until"], UTC) >= heard + timedelta(minutes=1)


def _hear(was: Power, events: list[dict], heard: datetime | None) -> tuple[Power, list[dict]]:
    """What is known with the new events, and which of them are news."""
    seen, fresh, now = was.seen, [], int(datetime.now(UTC).timestamp())
    # A power cut told to its end is over: what comes now is another story. Gaps in the internet nobody named yet stay.
    known = (list(was.events) if was.dark else
             [e for e in was.events if _gap_since(e, heard)] if was.last is None else [])
    for e in events:
        if e["id"] <= seen:
            continue
        seen = e["id"]
        kind, last = e["event"], Power(seen, tuple(known)).last
        if kind != "offline":
            dark = bool(last) and last["event"] in DARK
            if dark and kind in ("lost", last["event"]):
                continue                    # the same power cut, said again after a restart
            if not dark and kind in ("on", "back"):
                continue                    # the end of a power cut nobody heard of
        # A sender whose clock runs ahead: what it tells of has happened already.
        e |= {k: min(e[k], now) for k in ("at", "until") if k in e}
        known.append(e)
        fresh.append(e)
    if not known:
        known = list(was.events)            # nothing but repeats: the last story stays as it was
    return Power(seen, tuple(known)), fresh


def _kept(events: tuple[dict, ...]) -> list[dict]:
    """KEEP events at most; the internet goes first: without its «lost» a «back» would not be told."""
    out = list(events)
    while len(out) > KEEP:
        out.pop(next((i for i, e in enumerate(out) if e["event"] == "offline"), 0))
    return out


def _at(epoch: int) -> str:
    """«10:47» today, «24 дек 10:47» before; a clock that runs ahead does not put an event in the future."""
    now = datetime.now(UTC)
    at = min(datetime.fromtimestamp(epoch, UTC), now)
    return stamp(at, day=to_local(at).date() != to_local(now).date())


def _charge(e: dict) -> str:
    return t(", заряд {charge} %").format(charge=e["charge"]) if "charge" in e else ""


def _since(power: Power) -> dict:
    """The event the present (or the last) dark spell began with."""
    first = power.last
    for e in reversed(power.events):
        if e["event"] in DARK:
            first = e
        elif e["event"] != "offline" and first["event"] in DARK:
            break
    return first


def message(job: str, power: Power, fresh: list[dict] | tuple = ()) -> str:
    """`fresh` — the events nobody was told of yet: a power cut that came and went among them is told
    under the present one."""
    last, name = power.last, esc(job)
    since = _at(_since(power)["at"])
    earlier = ("\n".join(["", "", t("Что было до этого и сейчас:"), *story(Power(0, tuple(fresh)))])
               if any(e["event"] in ("on", "back") for e in fresh) else "")
    if last["event"] == "lost":
        return t("🟠 «{job}»: там нет света с {since}. Работает от батареи{charge}. Вернётся свет — напишу.").format(
            job=name, since=since, charge=_charge(last)) + earlier
    if last["event"] == "off":
        return t("🟠 «{job}» выключается: света нет с {since}, батарея садится{charge}. Включится сама, когда свет "
                 "вернётся, — тогда и напишу.").format(job=name, since=since, charge=_charge(last)) + earlier
    kinds = [e["event"] for e in power.events]
    if kinds == ["lost", "back"]:
        gone = fmt_duration(max(power.events[1]["at"] - power.events[0]["at"], 60) / 60)
        return t("✅ «{job}»: свет вернулся — не было {gone}, с {since}. Всё это время работала от батареи.").format(
            job=name, gone=gone, since=since)
    head = (t("✅ «{job}» снова работает, свет есть. Как это было:") if "off" in kinds or "on" in kinds
            else t("✅ «{job}»: свет вернулся. Как это было:")).format(job=name)
    return "\n".join([head, *story(power)])


def story(power: Power) -> list[str]:
    """The power cut, a line per event, in the order it happened: a clock just after a boot may be off."""
    lines = []
    for e in power.events:
        words = {
            "lost": t("{at} — пропал свет{charge}"),
            "off": t("{at} — выключилась: садилась батарея{charge}"),
            "on": t("{at} — включилась сама"),
            "back": t("{at} — свет вернулся"),
            "offline": t("{at} — вернулся интернет, не было с {since}"),
        }[e["event"]]
        at = e.get("until", e["at"])
        lines.append("• " + words.format(at=_at(at), charge=_charge(e), since=_at(e["at"])))
    if len(lines) > LINES:
        half = LINES // 2
        lines[half:-half] = [t("… и ещё событий: {n} …").format(n=len(lines) - 2 * half)]
    return lines


def dark_words(power: Power) -> str:
    """«там нет света с 10:47, выключилась в 11:07» — for a machine that said so before it went silent."""
    since, last = _at(_since(power)["at"]), power.last
    if last["event"] == "off":
        return t("там нет света с {since}, выключилась в {at}").format(since=since, at=_at(last["at"]))
    return t("там нет света с {since}, работала от батареи").format(since=since)


def dark_advice() -> str:
    return t("Делать ничего не нужно: вернётся свет — вернётся и она, и я расскажу, как это было.")


def offline_words(power: Power, heard: datetime | None) -> str | None:
    """«Не было интернета: с 12:00 до 15:00.» when that is what the silence since `heard` was
    and no story of a power cut has said so already."""
    if power.last is not None or heard is None:
        return None
    gaps = [t("с {since} до {until}").format(since=_at(e["at"]), until=_at(e["until"])) for e in power.events
            if _gap_since(e, heard)]
    return t("Не было интернета: {gaps}.").format(gaps=", ".join(gaps[-LINES:])) if gaps else None
