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
  back     the mains is back, it never went off        charge — the last one read on the battery, optional
  offline  there was no internet: "at" … "until"
  ups-lost  the machine cannot ask its UPS any more    usb — is the UPS on the USB bus, line — the name of the
                                                       report's line about the same, both optional
  ups-back  it can again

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

UPS = ("ups-lost", "ups-back")              # not about the mains: no part of a power cut's story
EVENTS = ("lost", "off", "on", "back", "offline", *UPS)
DARK = ("lost", "off")
# 2026-12-25: 20 min on the battery left 58 %; 2026-12-26: a full one shows 77 % seconds after the mains is
# gone. So 20 min take about 19 %, and the machine shuts down at 30 %: another cut as long needs about 50 %.
# The charge is the UPS's guess from the voltage, so no finer than tens.
ENOUGH = 50
RECHARGE = timedelta(hours=8)               # a lead-acid battery: what was left says nothing after that
UPS_AWAY = timedelta(hours=1)               # shorter, a machine loses its UPS by itself and finds it again
STUCK = timedelta(hours=3)                  # off for so long: maybe it is not the mains any more
SET_BACK = 600                              # s; less is events written a little out of order
MAX_EVENTS = 60
KEEP = 60                                   # events of one power cut, remembered
LINES = 40                                  # and told: a message has room for so many
_turn = asyncio.Lock()
_unsaved: dict[str, "Power"] = {}            # told, but the database refused the write: not told again
_told: dict[str, set[int]] = {}              # ids told of a request that was not told whole: its repeat skips them
EPOCHS = range(10**9, 4 * 10**9)            # 2001 … 2096: what a time can be


class Power(NamedTuple):
    """What is known of the last power cut: its events, oldest first."""
    seen: int = 0
    events: tuple[dict, ...] = ()
    ups: dict | None = None         # the «ups-lost» not over yet; "told": false — nobody was told of it so far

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
        more = {"usb": e["usb"]} if isinstance(e.get("usb"), bool) else {}
        if isinstance(e.get("line"), str) and e["line"].strip():
            more["line"] = e["line"].strip()[:40].rstrip()
        out.append({k: e[k] for k in ("id", "event", "at", "charge") if e.get(k) is not None}
                   | (more if kind in UPS else {})
                   # A clock set right in between: refused, it would come back forever and hold up the rest.
                   | ({"until": e["until"], "at": min(e["at"], e["until"])} if kind == "offline" else {}))
    return sorted(out, key=lambda e: e["id"])


async def of(job: str) -> Power:
    if job in _unsaved:
        return _unsaved[job]
    try:
        raw = json.loads(await get_state(f"hb_power:{job}") or "null")
        return Power(raw["seen"], tuple(raw["events"]), raw.get("ups"))
    except (ValueError, TypeError, KeyError):
        return Power()


async def note(job: str, events: list[dict], send: Callable[..., Awaitable], heard: datetime | None = None) -> bool:
    """Tell the new events of a request and remember them — in this order: what
    `send` did not take is not «told», and the sender's repeat tells it. False then.
    `heard` — when the job was last in touch: a gap in the internet since then is still to be named."""
    async with _turn:                       # a repeat may come while the first is still being sent
        was = await of(job)
        now, fresh = _hear(was, events, heard)
        if now.seen == was.seen:
            return job not in _unsaved or await _save(job, was)
        # The mains and the UPS are two stories: the end of each is written into the
        # message about its own beginning (services.notifier). Nothing to do about the
        # mains — it comes back by itself. What one refused, the repeat tells without the rest.
        told = _told.setdefault(job, set())
        cut = [e for e in fresh if e["id"] not in told]
        if words := _cut_part(job, now, cut):
            if not await send(words, **_story(f"power:{job}", now.dark), asks=False):
                return False
            told.update(e["id"] for e in cut if e["event"] not in UPS)
        for last, words, lost in _ups_parts(job, was, fresh):
            if last["id"] not in told:
                if not await send(words, **_story(f"ups:{job}", lost), asks=lost):
                    return False
                told.add(last["id"])
            if lost:
                now = now._replace(ups=now.ups | {"told": True})
        _told.pop(job, None)
        if job not in settings.heartbeat_jobs():
            return True                     # removed meanwhile: nothing of it stays
        return await _save(job, now._replace(events=tuple(_kept(now.events))))


def _story(key: str, goes_on: bool) -> dict:
    return {"opens" if goes_on else "closes": key}


async def ups_overdue(job: str, send: Callable[..., Awaitable]):
    """The machine has not seen its UPS for UPS_AWAY and nobody was told: now."""
    async with _turn:
        power = await of(job)
        if job in _unsaved:                 # told, and no sender repeats it: the watch saves it itself
            await _save(job, power)
        if not power.ups or power.ups.get("told", True) or not _long_away(power.ups):
            return
        if await send(_ups_lost_words(job, power.ups), opens=f"ups:{job}", asks=True) \
                and job in settings.heartbeat_jobs():
            await _save(job, power._replace(ups=power.ups | {"told": True}))


def _long_away(lost: dict, until: float | None = None) -> bool:
    return (until or datetime.now(UTC).timestamp()) - lost["at"] >= UPS_AWAY.total_seconds()


async def _save(job: str, power: Power) -> bool:
    """False — the database refused: known in memory, so not told again; the sender's repeat saves it."""
    try:
        await set_state(f"hb_power:{job}", json.dumps({"seen": power.seen, "events": power.events, "ups": power.ups}))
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
    _told.pop(job, None)


def _gap_since(e: dict, heard: datetime | None) -> bool:
    return heard is None or datetime.fromtimestamp(e["until"], UTC) >= heard + timedelta(minutes=1)


def _ahead(events: list[dict]) -> dict[int, int]:
    """By how much the sender's clock ran ahead at each event, by its id: what it tells of has happened
    already. All that one clock timed moves by one step — cut to «now» one by one, a power cut of two hours
    would last a minute. A boot, or a time that jumps back, may be where the clock changed: what was
    timed right before it stays."""
    now, stretches, end = int(datetime.now(UTC).timestamp()), [], 0
    for e in events:
        at = e.get("until", e["at"])
        if not stretches or e["event"] == "on" or at < end - SET_BACK:
            stretches.append([])
        stretches[-1].append(e)
        end = at
    steps = [max(0, max(e.get("until", e["at"]) for e in s) - now) for s in stretches]
    for i in range(len(steps) - 1, 0, -1):          # ahead before the boot and after it: the same clock
        if steps[i] and steps[i - 1] and stretches[i][0]["event"] == "on":
            steps[i - 1] = max(steps[i - 1:i + 1])
    return {e["id"]: step for s, step in zip(stretches, steps, strict=True) for e in s}


def _hear(was: Power, events: list[dict], heard: datetime | None) -> tuple[Power, list[dict]]:
    """What is known with the new events, and which of them are news."""
    seen, fresh, ups = was.seen, [], was.ups
    ahead = _ahead([e for e in events if e["id"] > seen])
    # A power cut told to its end is over: what comes now is another story. Gaps in the internet nobody named yet stay.
    known = (list(was.events) if was.dark else
             [e for e in was.events if _gap_since(e, heard)] if was.last is None else [])
    for e in events:
        if e["id"] <= seen:
            continue
        seen = e["id"]
        e = e | {k: e[k] - ahead[seen] for k in ("at", "until") if k in e}
        kind, last = e["event"], Power(seen, tuple(known)).last
        if kind in UPS:
            if (kind == "ups-lost") != bool(ups):       # else: said again, or the end of what nobody heard of
                ups = e | {"told": False} if kind == "ups-lost" else None
                fresh.append(e)
            continue
        if kind != "offline":
            dark = bool(last) and last["event"] in DARK
            if dark and kind in ("lost", last["event"]):
                continue                    # the same power cut, said again after a restart
            if not dark and kind in ("on", "back"):
                continue                    # the end of a power cut nobody heard of
        known.append(e)
        fresh.append(e)
    if not known:
        known = list(was.events)            # nothing but repeats: the last story stays as it was
    return Power(seen, tuple(known), ups), fresh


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


def _cut_part(job: str, power: Power, fresh: list[dict]) -> str | None:
    cut = [e for e in fresh if e["event"] not in UPS]
    return message(job, power, cut) if any(e["event"] != "offline" for e in cut) else None


def _ups_parts(job: str, was: Power, fresh: list[dict]) -> list[tuple[dict, str, bool]]:
    """What to say of the UPS: (the event it ends with, the words, is it that the UPS is lost). First the end of the
    loss known before — always, if it was told — and then what came after it, a story of its own: lost for long, or
    lost and back between two requests, told as one by its end. A loss that is young yet waits for ups_overdue;
    one that was short is told to nobody."""
    mine, out = [e for e in fresh if e["event"] in UPS], []
    if was.ups and mine and mine[0]["event"] == "ups-back":
        back, *rest = mine
        if was.ups.get("told", True) or not rest and _long_away(was.ups, back["at"]):
            out.append((back, _ups_back_words(job, was.ups, back), False))
        mine = rest
    if mine and mine[-1]["event"] == "ups-lost" and _long_away(mine[-1]):
        out.append((mine[-1], _ups_lost_words(job, mine[-1]), True))
    elif len(mine) > 1 and mine[-1]["event"] == "ups-back" and _long_away(mine[-2], mine[-1]["at"]):
        out.append((mine[-1], _ups_back_words(job, mine[-2], mine[-1]), False))
    return out


def _ups_back_words(job: str, lost: dict, back: dict) -> str:
    return t("✅ «{job}» снова видит свой ИБП — не видела {gone}, с {since}.").format(
        job=esc(job), gone=fmt_duration(max(back["at"] - lost["at"], 60) / 60), since=_at(lost["at"]))


def _ups_lost_words(job: str, lost: dict) -> str:
    head = t("🟠 «{job}» не видит свой ИБП с {since}. Пропадёт свет — она об этом не узнает и не выключится как "
             "следует, когда сядет батарея.").format(job=esc(job), since=_at(lost["at"]))
    todo_ = {False: t("По USB его тоже не видно: попроси того, кто дома, проверить, включён ли ИБП и вставлен ли "
                      "USB-кабель от него."),
             True: t("По USB ИБП виден, но данных от него нет. Перезапусти на машине его программу (NUT). Не поможет — "
                     "попроси того, кто дома, вынуть из машины USB-кабель ИБП и через 10 секунд вставить обратно.")}.get(
        lost.get("usb"), t("Либо отошёл USB-кабель — его может проверить тот, кто дома, — либо не отвечает программа "
                           "на самой машине (NUT)."))
    return f"{head}\n\n{todo_}"


def battery_words(power: Power) -> str:
    """«Батареи осталось 58 %. …» once the mains is back: what the last seconds on the battery showed.
    The charge a UPS shows on the mains is no answer: guessed from the voltage, it is near 100 % at once."""
    last, words = power.last, []
    cut = [e for e in power.events if e["event"] != "offline"]
    left = last.get("charge")
    if left is not None:
        words.append(t("Батареи осталось {charge} %.").format(charge=left))
    elif len(cut) > 1 and cut[-2]["event"] == "off":
        left = cut[-2].get("charge")            # the story's line about the shutdown has said it
    if left is not None and left < ENOUGH and datetime.now(UTC) - datetime.fromtimestamp(last["at"], UTC) < RECHARGE:
        words.append(t("Батарея заряжается несколько часов: если за это время свет пропадёт снова, машина может "
                       "выключиться раньше обычного."))
    return " ".join(words)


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
            job=name, gone=gone, since=since) + f" {battery_words(power)}".rstrip()
    head = (t("✅ «{job}» снова работает, свет есть. Как это было:") if "off" in kinds or "on" in kinds
            else t("✅ «{job}»: свет вернулся. Как это было:")).format(job=name)
    left = battery_words(power)
    return "\n".join([head, *story(power), *(["", left] if left else [])])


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


def stuck(power: Power, now: datetime | None = None) -> int | None:
    """The «off» after which it has been away for STUCK, by its id: the mains may be back by now, and
    the UPS not. Nobody can tell from here."""
    last = power.last
    long = last and last["event"] == "off" and (now or datetime.now(UTC)) - datetime.fromtimestamp(last["at"], UTC) >= STUCK
    return last["id"] if long else None


def dark_words(power: Power, long: bool = False) -> str:
    """«там нет света с 10:47, выключилась в 11:07» — for a machine that said so before it went silent.
    `long` — so long ago that whether there is power now is anybody's guess."""
    since, last = _at(_since(power)["at"]), power.last
    if long:
        return t("там пропал свет ({since}), и она выключилась ({at})").format(since=since, at=_at(last["at"]))
    if last["event"] == "off":
        return t("там нет света с {since}, выключилась в {at}").format(since=since, at=_at(last["at"]))
    return t("там нет света с {since}, работала от батареи").format(since=since)


def dark_advice(long: bool = False) -> str:
    if long:
        return t("Вернулся ли свет, отсюда не видно. Если дома он уже есть, ИБП мог остаться выключенным: попроси "
                 "того, кто дома, нажать кнопку на ИБП. Если света ещё нет, делать ничего не нужно.")
    return t("Делать ничего не нужно: вернётся свет — вернётся и она, и я расскажу, как это было.")


def offline_words(power: Power, heard: datetime | None) -> str | None:
    """«Не было интернета: с 12:00 до 15:00.» when that is what the silence since `heard` was
    and no story of a power cut has said so already."""
    if power.last is not None or heard is None:
        return None
    gaps = [t("с {since} до {until}").format(since=_at(e["at"]), until=_at(e["until"])) for e in power.events
            if _gap_since(e, heard)]
    return t("Не было интернета: {gaps}.").format(gaps=", ".join(gaps[-LINES:])) if gaps else None
