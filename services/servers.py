"""🖥 Servers on the main screen: the machines everything runs on, a line
each. A server is
- a bot or task whose report says "kind": "server" or names its "host"
  (Zima, the VPN box — services/heartbeats.py parse_status);
- the tcp:// and ping:// checks of one host, as one line;
- both at once, when the report's host is the host of the checks;
- the bot's own host on Railway (own_host).
Pure: the callers bring the states, so the main screen and the servers
page say the same thing."""

import re
from typing import NamedTuple

from services import humanize
from services.heartbeats import Job
from utils.i18n import plural, t
from utils.urls import NAMES, display_host, host_of, is_server_check, port_of

RANK = {"🔴": 0, "🟠": 1, "⚠️": 2, "🔧": 3, "⏳": 4, "✅": 5}
PROBLEM_ICONS = ("🔴", "🟠", "⚠️")
Item = tuple[str, str, str]      # (icon, name, text) of a report line


def worst(icons) -> str:
    return min(icons, key=lambda i: RANK.get(i, 9), default="✅")


def plain_title(title: str) -> str:
    """A block title as words: «📣 Соцсети · 6 227» → «Соцсети · 6 227»."""
    return re.sub(r"^\W+", "", title) or title


class Report(NamedTuple):
    job: Job
    title: str
    items: list[Item]      # heartbeats.status_items: a silent job's is one ⚠️ line
    host: str | None
    server: bool


class Server(NamedTuple):
    icon: str
    name: str
    words: str             # the line on the main screen after the name
    problems: list[Item]   # the report's lines shown under it: not ✅ and not named on the line
    job: str | None        # its report's card: blk:seen:<job>
    sites: list[dict]      # its port and ping checks: check_site:<id>
    items: list[Item] = []   # every line of the report, for the servers page
    count: list[str] = []    # what the headline counts for it: report_problems and failing checks


def in_touch(job: Job) -> bool:
    return job.icon == "✅" or job.reporting


def report_line(r: Report) -> tuple[str, str, list[Item]]:
    """(icon, words, the lines under it) of a report for one line: «13
    проверок в порядке», «11 из 13 в порядке» with the two that are not.
    A 🔴 line is named on the line itself, the rest of what is not ✅ goes
    under it. A job out of touch is its own words («молчит 3 ч»); one in
    touch by its report alone, with no 🔴 in it, says the work stopped
    finishing, its lines under it."""
    if not in_touch(r.job):
        return r.job.icon, r.job.state, []
    if not r.items:         # a job without a report, moved among the machines
        return r.job.icon, r.job.state, []
    bad = [i for i in r.items if i[0] != "✅"]
    red = next((i for i in bad if i[0] == "🔴"), None)
    if red:
        return "🔴", f"{red[1]}: {red[2]}" if red[2] else red[1], [i for i in bad if i is not red]
    if r.job.reporting:
        return r.job.icon, r.job.state, bad
    n = len(r.items)
    if not bad:
        return "✅", t("{n} {checks} в порядке").format(n=n, checks=plural(n, "проверка", "проверки", "проверок")), []
    return worst(i[0] for i in bad), t("{ok} из {n} в порядке").format(ok=n - len(bad), n=n), bad


def report_problems(r: Report) -> list[str]:
    """What a report adds to the headline's count: each of its lines that
    is not ✅, and the job itself when it is out of touch or its work stopped
    finishing — a 🔴 line already says why the mark is missing."""
    own = [r.job.icon] if r.job.icon in PROBLEM_ICONS and r.job.icon != "🔴" else []
    lines = [i for i, _, _ in r.items if i in PROBLEM_ICONS] if in_touch(r.job) else []
    return own + lines


def checks_words(checks: list[tuple[dict, str, str]]) -> str:
    """«порты 443, 2053 открыты» · «отвечает на ping» · «2053: не отвечает» —
    what is wrong first."""
    parts = []
    for s, icon, state in checks:
        if icon != "✅":
            port = port_of(s["url"])
            parts.append(f"{port if port else 'ping'}: {state}")
    ports = sorted({p for s, icon, _ in checks if icon == "✅" and (p := port_of(s["url"]))})
    if any(icon == "✅" and s["url"].startswith("ping://") for s, icon, _ in checks):
        parts.append(t("отвечает на ping"))
    if len(ports) == 1:
        parts.append(t("порт {port} открыт").format(port=ports[0]))
    elif ports:
        parts.append(t("порты {ports} открыты").format(ports=", ".join(map(str, ports))))
    return ", ".join(parts)


def servers(states: list[tuple[dict, str, str]], reports: list[Report]) -> list[Server]:
    """Every server, the worst first. states: (site, icon, state) of the
    checks — only the tcp:// and ping:// ones are taken."""
    by_host: dict[str, list[tuple[dict, str, str]]] = {}
    for s, icon, state in states:
        if is_server_check(s["url"]):
            by_host.setdefault(host_of(s["url"]), []).append((s, icon, state))
    out = []
    for r in reports:
        if not r.server:
            continue
        icon, words, bad = report_line(r)
        mine = by_host.pop(r.host, []) if r.host else []
        if mine:
            icon = worst([icon, *(i for _, i, _ in mine)])
            words = f"{checks_words(mine)} · {words}"
        name = NAMES.get(r.host or "") or plain_title(r.title).split(" · ")[0]
        # The headline counts the report and its host's checks that fail.
        count = report_problems(r) + [i for _, i, _ in mine if i in PROBLEM_ICONS]
        out.append(Server(icon, name, words, bad, r.job.name, [s for s, _, _ in mine], r.items, count))
    for host, mine in by_host.items():
        out.append(Server(worst(i for _, i, _ in mine), NAMES.get(host) or display_host(host),
                          checks_words(mine), [], None, [s for s, _, _ in mine]))
    return sorted(out, key=lambda s: RANK.get(s.icon, 9))


def own_host(backup: tuple[str, str, str], deploy: bool, disk: str | None) -> Server:
    """The bot's own host on Railway: a new version that did not start, the
    disk, the nightly copy of the database (handlers.blocks.backup_state)."""
    notes = []
    if deploy:
        notes.append(("🟠", t("новая версия бота не запустилась, работаю на прежней")))
    if disk:
        notes.append((humanize.level_icon(disk), t("диск почти заполнен")))
    if backup[0] != "✅":
        notes.append((backup[0], t("копия базы: {words}").format(words=backup[1])))
    if notes:
        return Server(worst(i for i, _ in notes), "Railway", ", ".join(w for _, w in notes), [], None, [])
    return Server("✅", "Railway", t("здесь работает бот · копия базы {when}").format(when=backup[1]), [], None, [])
