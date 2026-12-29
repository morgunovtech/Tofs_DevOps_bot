"""Weekly GitHub hygiene (optional) — a section of the Sunday report.

Off until a token is set (GITHUB_TOKEN or «⚙️ Настройки → 🔌 Подключения → 🐙 GitHub»).
One GraphQL query reads the owner's repositories (GITHUB_OWNER, by default
the token's own account) and the report names only what needs a hand —
silent when healthy:

  * repositories that were there last week and are gone now (the list is
    kept in bot_state per owner; the first run only remembers it) — less
    the forks, deleted once their work is done, and what the owner says he
    deleted himself («🗑 Удалил сам» in «📋 Дела»);
  * open Dependabot alerts — when the token may read them; without that
    permission the line is simply absent. Alerts with no patched version yet
    are told apart: there is nothing to do but wait for one.

Red tests, old pull requests and extra branches are not told here: they are
work for whoever develops the code, not for the reader of this chat. The
alerts of an archive or a fork are nobody's to patch. A failed request never
breaks the weekly report — the section turns into one «⚠️ не смог проверить».

Token: a fine-grained personal access token, read-only — Metadata, Contents,
Pull requests, Commit statuses, optionally Dependabot alerts (docs/SETUP.md).
"""

import asyncio
import base64
import json
import logging
import sqlite3
from datetime import UTC, datetime

import aiohttp

from db.database import get_state, set_state
from services import integrations, updates
from services.integrations import Probe
from utils.clock import parse_until
from utils.i18n import plural, t
from utils.text import err_text, esc, esc_attr
from utils.urls import host_of

logger = logging.getLogger(__name__)

# Module-level so tests can point it at a fake server.
GRAPHQL = "https://api.github.com/graphql"
_TIMEOUT = aiohttp.ClientTimeout(total=40)
_PROBE_TIMEOUT = aiohttp.ClientTimeout(total=15)   # the diagnostics screen waits for it
MAX_PAGES = 5          # 500 repositories — far beyond a personal account
MAX_ALERT_PAGES = 20   # 2,000 alerts of one repository
LIST_LIMIT = 5         # items per report line before «и ещё N»

_REPO_FIELDS = "nameWithOwner isArchived isFork"
_ALERTS = ("totalCount pageInfo { hasNextPage endCursor } "
           "nodes { securityVulnerability { firstPatchedVersion { identifier } package { name } } }")
_ALERT_FIELDS = f"nameWithOwner vulnerabilityAlerts(states: OPEN, first: 100) {{ {_ALERTS} }}"
_MORE_ALERTS = ("query($owner: String!, $name: String!, $after: String) { repository(owner: $owner, name: $name) { "
                f"vulnerabilityAlerts(states: OPEN, first: 100, after: $after) {{ {_ALERTS} }} }} }}")
TOKEN_END = "github-authentication-token-expiration"
_VIEWER = "query { viewer { login } }"


class GitHubError(Exception):
    """GitHub could not be asked; the message is a short human reason.
    refused — the token itself was turned down (401); forbidden — it is good,
    but may not read this."""

    def __init__(self, message: str, refused: bool = False, forbidden: bool = False):
        super().__init__(message)
        self.refused, self.forbidden = refused, forbidden


def available() -> bool:
    return bool(integrations.github_token())


def _query(fields: str, owner: str) -> str:
    root = "repositoryOwner(login: $login)" if owner else "viewer"
    params = "$login: String!, $after: String" if owner else "$after: String"
    return (f"query({params}) {{ {root} {{ login repositories(first: 100, after: $after, "
            f"ownerAffiliations: OWNER, orderBy: {{field: NAME, direction: ASC}}) "
            f"{{ pageInfo {{ hasNextPage endCursor }} nodes {{ {fields} }} }} }} }}")


async def _note_token_end(raw: str | None, token: str):
    """«2027-01-17 09:30:00 UTC» (or «… +0300») that GitHub names with every
    answer to a token that ends; no header — it never does."""
    try:
        await integrations.set_token_end("github", parse_until(raw.replace(" UTC", "+00:00").replace(" +", "+")
                                                               .replace(" -", "-")) if raw else None, token)
    except (ValueError, sqlite3.OperationalError) as e:    # a side note of the call: never its failure
        logger.warning("GitHub token end not noted: %s", type(e).__name__)


async def _graphql(session: aiohttp.ClientSession, query: str, variables: dict | None = None,
                   token: str | None = None) -> dict:
    """data of a GraphQL answer (possibly partial: a field the token may not
    read comes back null). Raises GitHubError when there is no data at all."""
    asked = token or integrations.github_token()
    headers = {"Authorization": f"bearer {asked}",
               "User-Agent": "TofsDevOps", "Accept": "application/json"}
    try:
        async with session.post(GRAPHQL, json={"query": query, "variables": variables or {}},
                                headers=headers) as resp:
            if resp.status == 401:
                raise GitHubError(t("токен не принят: истёк, отозван или скопирован не целиком"), refused=True)
            if resp.status == 403:
                raise GitHubError(t("GitHub отказал в доступе или лимит запросов исчерпан"))
            if token is None and resp.status == 200:
                await _note_token_end(resp.headers.get(TOKEN_END), asked)
            if resp.status != 200:
                raise GitHubError(t("GitHub ответил ошибкой {status}").format(status=resp.status))
            body = await resp.json(content_type=None)
    except GitHubError:
        raise
    except (aiohttp.ClientError, TimeoutError, ValueError) as e:
        logger.warning("GitHub GraphQL failed: %s", err_text(e))
        raise GitHubError(t("GitHub не ответил")) from e
    data = body.get("data") if isinstance(body, dict) else None
    errors = body.get("errors") if isinstance(body, dict) else None
    first = errors[0].get("message") if errors and isinstance(errors[0], dict) else None
    if not data:
        raise GitHubError(t("GitHub вернул ошибку: {first}").format(first=first) if first else t("пустой ответ GitHub"),
                          forbidden=bool(first) and errors[0].get("type") == "FORBIDDEN")
    if errors:
        logger.warning("GitHub GraphQL answered partially: %s", first or errors)
    return data


async def check_token(token: str | None = None) -> tuple[Probe, str | None]:
    """The three-way probe for the wizard and «🔌 Подключения»: (OK, the
    token's account), (REJECTED, None) when GitHub turned the token down,
    (UNREACHABLE, None) when GitHub could not be asked."""
    try:
        async with aiohttp.ClientSession(timeout=_PROBE_TIMEOUT) as session:
            data = await _graphql(session, _VIEWER, token=token)
    except GitHubError as e:
        return (Probe.REJECTED if e.refused else Probe.UNREACHABLE), None
    login = (data.get("viewer") or {}).get("login")
    return (Probe.OK, login) if login else (Probe.REJECTED, None)


async def _repositories(session: aiohttp.ClientSession, fields: str,
                        owner: str) -> tuple[str, list[dict], bool, int]:
    """(owner login, repository nodes, complete?, holes) across pages. A page
    with a hole (a repository node GitHub could not return — usually one the
    token may not read) is not complete: a repository missing from it must
    not read as «gone»; holes counts them for the report."""
    nodes: list[dict] = []
    after, login, complete, holes = None, owner, True, 0
    for _ in range(MAX_PAGES):
        variables = {"after": after, **({"login": owner} if owner else {})}
        data = await _graphql(session, _query(fields, owner), variables)
        root = data.get("repositoryOwner" if owner else "viewer")
        if not root:
            raise GitHubError(t("владелец «{owner}» не найден или токену не виден").format(owner=owner))
        login = root.get("login") or login
        conn = root.get("repositories") or {}
        raw = conn.get("nodes") or []
        good = [n for n in raw if isinstance(n, dict) and n.get("nameWithOwner")]
        holes += len(raw) - len(good)
        complete &= len(good) == len(raw)
        nodes += good
        page = conn.get("pageInfo") or {}
        if not page.get("hasNextPage"):
            return login, nodes, complete, holes
        after = page.get("endCursor")
    return login, nodes, False, holes


def _by_patch(alerts: dict) -> tuple[int, list[str]]:
    """(how many can be fixed now, the packages that wait for a patched
    version). An alert that was not read in full counts as one to look at."""
    waits = []
    for a in alerts.get("nodes") or []:
        hole = a.get("securityVulnerability") if isinstance(a, dict) else None
        if isinstance(hole, dict) and "firstPatchedVersion" in hole and not hole["firstPatchedVersion"]:
            waits.append(str((hole.get("package") or {}).get("name") or "?"))
    return max((alerts.get("totalCount") or 0) - len(waits), 0), waits


async def _all_alerts(session: aiohttp.ClientSession, repo: str, alerts: dict) -> tuple[int, list[str], bool]:
    """_by_patch of all the alerts of a repository, past the first hundred
    too, and whether they were read to the end."""
    owner, _, name = repo.partition("/")
    nodes, page = [*(alerts.get("nodes") or [])], alerts.get("pageInfo") or {}
    for _ in range(MAX_ALERT_PAGES - 1):
        if not page.get("hasNextPage"):
            break
        try:
            data = await _graphql(session, _MORE_ALERTS, {"owner": owner, "name": name, "after": page.get("endCursor")})
        except GitHubError as e:
            logger.info("The rest of the alerts of %s unavailable: %s", repo, err_text(e))
            break
        more = (data.get("repository") or {}).get("vulnerabilityAlerts")
        if more is None:
            break
        nodes += more.get("nodes") or []
        page = more.get("pageInfo") or {}
    whole = not page.get("hasNextPage")
    if not whole:
        logger.warning("Alerts of %s: %d of %s read", repo, len(nodes), alerts.get("totalCount"))
    return *_by_patch({**alerts, "nodes": nodes}), whole


async def _alerts(session: aiohttp.ClientSession, owner: str) -> dict[str, tuple[int, list[str], bool]] | None:
    """{repo: its open Dependabot alerts by _all_alerts, none included} of what
    was read — {} when GitHub did not answer; None when the token may not
    read them (neither is «zero»)."""
    try:
        _, nodes, _, _ = await _repositories(session, _ALERT_FIELDS, owner)
    except GitHubError as e:
        logger.info("Dependabot alerts unavailable: %s", err_text(e))
        return None if e.forbidden else {}
    readable = [n for n in nodes if n.get("vulnerabilityAlerts") is not None]
    if not readable:
        return None
    return {(name := n["nameWithOwner"]): await _all_alerts(session, name, n["vulnerabilityAlerts"]) for n in readable}


def _known_key(login: str) -> str:
    return f"gh:repos:{login.lower()}"


async def _known(login: str) -> list[str] | None:
    """The repositories «gone» is told from; None — never read."""
    try:
        return json.loads(await get_state(_known_key(login)) or "null")
    except ValueError:
        return None


def _old_forks_key(login: str) -> str:
    return f"gh:parents:{login.lower()}"


async def _old_forks(login: str) -> set[str]:
    """The forks 4.3 and earlier kept in the list «gone» is told from; the first whole list without them ends it."""
    try:
        return set(json.loads(await get_state(_old_forks_key(login)) or "{}"))
    except (ValueError, TypeError):
        return set()


async def check(weekly: bool = True) -> dict:
    """One look; the list «gone» is told from moves on only on Sunday. Raises GitHubError when the repositories could not
    be read; the stored list of repositories moves on only after a complete
    read."""
    owner = integrations.github_owner()
    async with aiohttp.ClientSession(timeout=_TIMEOUT) as session:
        login, nodes, complete, holes = await _repositories(session, _REPO_FIELDS, owner)
        alerts = await _alerts(session, owner)
    names = {n["nameWithOwner"] for n in nodes}
    forks = {n["nameWithOwner"] for n in nodes if n.get("isFork")}
    readonly = forks | {n["nameWithOwner"] for n in nodes if n.get("isArchived")}
    mine = {name: found for name, found in (alerts or {}).items() if name not in readonly}
    previous, old_forks = await _known(login), await _old_forks(login)
    report = {"repos": len(nodes), "owner": login, "partial": holes,
              "gone": sorted(set(previous) - names - old_forks) if complete and previous is not None else [],
              "vulns": {name: n for name, (n, *_) in mine.items() if n},
              "unpatched": {name: sorted(set(waits)) for name, (_, waits, _) in mine.items() if waits},
              "checked_at": datetime.now(UTC).isoformat(timespec="minutes")}
    report["unread"] = {        # what this look could not tell: _carry()
        "complete": complete, "read": sorted(names), "old_forks": sorted(old_forks),
        "alerts": sorted(names - readonly - set(alerts or {})), "refused": alerts is None,
        "alerts_part": [name for name, (*_, whole) in mine.items() if not whole]}
    if complete and (weekly or previous is None):
        await set_state(_known_key(login), json.dumps(sorted(names - forks)))
        if old_forks:
            await set_state(_old_forks_key(login), None)
    return report


COMMITS = "https://api.github.com/repos/{name}/commits"   # module-level: tests point it at a local server


async def last_commit_at(name: str, path: str) -> datetime | None:
    """When the newest commit that touched path landed on the default
    branch; None when there is none or GitHub did not answer."""
    async with aiohttp.ClientSession(timeout=_PROBE_TIMEOUT) as session:
        data = await updates.gh_json(session, COMMITS.format(name=name), path=path, per_page="1")
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        return None
    raw = ((data[0].get("commit") or {}).get("committer") or {}).get("date")
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None


COMPARE = "https://api.github.com/repos/{name}/compare/{base}...HEAD"
CONTENTS = "https://api.github.com/repos/{name}/contents/{file}"
_COMPARE_FILES = 300      # GitHub lists no more files of a comparison than this


# Never inside a Worker. Any other package may be imported by its code, even one listed in devDependencies.
_TOOLS = {"wrangler", "typescript", "vitest", "c8", "eslint", "prettier", "@biomejs/biome",
          "@cloudflare/workers-types", "@cloudflare/vitest-pool-workers"}


def _without_tools(package: dict) -> dict:
    return {**package, "devDependencies": {k: v for k, v in (package.get("devDependencies") or {}).items() if k not in _TOOLS}}


def _runtime(file: str, text: str) -> dict:
    """An npm manifest or lock file without the tools of development. With
    another package in devDependencies the lock file keeps everything: it
    does not say whose dependency an entry is. The tree «dependencies» of a
    version 2 lock file only repeats «packages» for an old npm."""
    data = json.loads(text)
    if not file.endswith("package-lock.json"):
        return _without_tools(data)
    root = _without_tools(data["packages"][""])
    rest = {k: v for k, v in data["packages"].items() if k and (root["devDependencies"] or not v.get("dev"))}
    return {**{k: v for k, v in data.items() if k != "dependencies"}, "packages": {"": root, **rest}}


async def only_dev_packages_since(name: str, path: str, deployed_at: datetime) -> bool | None:
    """Is all that changed under path since deployed_at the tools of
    development (a new wrangler), which a deployment does not carry? In doubt
    it is not: a merge commit brings commits older than the deployment, so
    what was deployed cannot be told. (A commit made before the deployment
    and pushed as it was after it is not seen: GitHub dates it by the commit;
    squash and rebase merges get the date of the merge.) None when GitHub did
    not answer."""
    async with aiohttp.ClientSession(timeout=_PROBE_TIMEOUT) as session:
        until = deployed_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        commits = await updates.gh_json(session, COMMITS.format(name=name), path=path, until=until, per_page="1")
        if not isinstance(commits, list):
            return None
        if not commits:
            return False                                   # all of path is newer than the deployment
        base = commits[0]["sha"]
        diff = await updates.gh_json(session, COMPARE.format(name=name, base=base))
        if not isinstance(diff, dict) or not isinstance(diff.get("files"), list):
            return None
        commits = diff.get("commits") or []
        if diff.get("total_commits") != len(commits) or any(len(c.get("parents") or []) != 1 for c in commits):
            return False
        changed = [f for f in diff["files"]                # a file moved out of path changed it too
                   if any(str(f.get(k) or "").startswith(f"{path}/") for k in ("filename", "previous_filename"))]
        manifests = {f"{path}/package.json", f"{path}/package-lock.json"}
        if len(diff["files"]) >= _COMPARE_FILES or any(
                f["filename"] not in manifests or f.get("status") != "modified" for f in changed):
            return False
        for file in (f["filename"] for f in changed):
            versions = []
            for ref in (base, commits[-1]["sha"]):              # not HEAD: main may move meanwhile
                answer = await updates.gh_json(session, CONTENTS.format(name=name, file=file), ref=ref)
                if not isinstance(answer, dict):
                    return None
                try:
                    versions.append(_runtime(file, base64.b64decode(answer.get("content") or "").decode()))
                except (ValueError, KeyError, AttributeError, TypeError):
                    return False                           # unreadable: say it rather than hide it
            if versions[0] != versions[1]:
                return False
    return True


_PUBLISHED_FIELDS = ("nameWithOwner url homepageUrl isArchived isFork defaultBranchRef { name } "
                     "latestRelease { tagName publishedAt }")


async def published_repos() -> list[dict]:
    """published_read() for whoever needs only what was read."""
    return (await published_read())[0]


async def published_read() -> tuple[list[dict], bool]:
    """(the owner's repositories that say where they live (the «homepage»
    field), with their latest release: {name, url, homepage, branch,
    release, released_at, fork}; were all of them read?). Archived ones are
    left out. Raises GitHubError."""
    async with aiohttp.ClientSession(timeout=_TIMEOUT) as session:
        _, nodes, complete, _ = await _repositories(session, _PUBLISHED_FIELDS, integrations.github_owner())
    out = []
    for n in nodes:
        home = str(n.get("homepageUrl") or "").strip()
        if n.get("isArchived") or not home.startswith(("https://", "http://")):
            continue
        release = n.get("latestRelease") if isinstance(n.get("latestRelease"), dict) else {}
        branch = n.get("defaultBranchRef") if isinstance(n.get("defaultBranchRef"), dict) else {}
        out.append({"name": n["nameWithOwner"], "url": n.get("url") or f"https://github.com/{n['nameWithOwner']}",
                    "homepage": home, "fork": bool(n.get("isFork")), "branch": branch.get("name") or "main",
                    "release": release.get("tagName"), "released_at": release.get("publishedAt")})
    return out, complete


def repo_by_host(repos: list[dict]) -> dict[str, dict]:
    """host → the repository whose homepage it is; a host two repositories
    claim is nobody's (no guessing)."""
    out: dict[str, dict | None] = {}
    for r in repos:
        host = host_of(r["homepage"])
        out[host] = None if host in out else r
    return {h: r for h, r in out.items() if r}


def _carry(report: dict, last: dict, weekly: bool) -> dict:
    """«Not read» is not «mended»: what the last look found there stays. So
    do the alerts of a token that may not read them: it says nothing of them."""
    unread = report.pop("unread", None)
    if unread is None:
        return report
    guessed = {*unread.get("alerts_part", ())}
    report["guessed"] = sorted(guessed)      # their alerts were counted by a part of them
    if last.get("owner") != report["owner"]:      # another account was connected
        return report

    def kept(repo: str) -> bool:
        return (not unread["complete"] and repo not in unread["read"]) or repo in unread["alerts"]
    if not (weekly and unread["complete"]):      # a full Sunday look has compared with the last one itself
        report["gone"] = sorted({*report["gone"], *(last.get("gone") or [])} - set(unread["read"]) - set(unread.get("old_forks", ())))
    # Read in part, what is left counts as ones to look at — unless an earlier look has read them all and found some.
    said = {repo for kind in ("vulns", "unpatched") for repo in last.get(kind) or {}}
    part = guessed & said - {*(last.get("guessed") or [])}
    stay = part | {repo for repo in said if kept(repo) and not (weekly and unread["refused"])}
    for kind in ("vulns", "unpatched"):
        report[kind] = {**{repo: found for repo, found in (last.get(kind) or {}).items() if repo in stay},
                        **{repo: found for repo, found in (report.get(kind) or {}).items() if repo not in part}}
    report["guessed"] = sorted(guessed - part | stay & {*(last.get("guessed") or [])})
    return report


_turn = asyncio.Lock()      # the last report is read, asked about and written back: one at a time


async def _drop(report: dict, names: list[str]):
    """These are not missed any more: neither now nor by the next look."""
    if not names:
        return
    report["gone"] = [x for x in report.get("gone") or [] if x not in names]
    login = report.get("owner") or ""
    known = await _known(login)
    if known:
        await set_state(_known_key(login), json.dumps([x for x in known if x not in names]))


async def forget(names: list[str]):
    """The owner deleted these repositories himself."""
    async with _turn:
        report = await last_report()
        if report and names:
            await _drop(report, names)
            await set_state("gh:last_report", json.dumps(report, ensure_ascii=False))


async def run_watch():
    """Weekly job, right before the Sunday report is built: the result is
    stored for summary_lines(); nothing is sent from here."""
    if not available():
        await set_state("gh:last_report", None)
        return
    async with _turn:
        last = await last_report() or {}
        try:
            report = _carry(await check(), last, weekly=True)
            await integrations.record_result("github", True)
        except GitHubError as e:
            report = {**last, "error": str(e), "checked_at": datetime.now(UTC).isoformat(timespec="minutes")}
            await integrations.record_result("github", False, str(e), refused=e.refused)
        await set_state("gh:last_report", json.dumps(report, ensure_ascii=False))


# What «📋 Дела» knows of; «unpatched» waits for a patched version, not for the owner.
ACTIONS = ("gone", "vulns", "unpatched")


async def refresh():
    """Hourly, and only while something of the last look is in «📋 Дела»:
    what is mended on GitHub leaves it without waiting for Sunday, and a
    patched version that has come out is told within the hour. A repository
    that is gone stays named until then, until it is back, or until the
    owner says he deleted it."""
    async with _turn:
        last = await last_report() or {}
        if not available() or not (last.get("error") or any(last.get(kind) for kind in ACTIONS)):
            return
        try:
            report = _carry(await check(weekly=False), last, weekly=False)
            await integrations.record_result("github", True)
        except GitHubError as e:
            logger.info("GitHub was not asked again: %s", err_text(e))
            return
        await set_state("gh:last_report", json.dumps(report, ensure_ascii=False))


def waiting(report: dict | None) -> list[tuple[str, list[tuple[str, str, str]]]]:
    """[(one of ACTIONS, [(id, name, link)])] — only what there is."""
    report = report or {}
    owner = report.get("owner") or ""

    def security(name: str) -> str:
        return f"https://github.com/{name}/security/dependabot"
    found = {"gone": [(name, _short(name, owner), "") for name in report.get("gone") or []],
             "vulns": [(name, _short(name, owner), security(name)) for name in sorted(report.get("vulns") or {})],
             "unpatched": [(name, f"{_short(name, owner)} ({', '.join(packages)})", security(name))
                           for name, packages in sorted((report.get("unpatched") or {}).items())]}
    return [(kind, found[kind]) for kind in ACTIONS if found[kind]]


async def last_report() -> dict | None:
    raw = await get_state("gh:last_report")
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


# ── Weekly report lines ──────────────────────────────────────────────────────

def _short(full: str, owner: str) -> str:
    """morgunovtech/SocialBot → SocialBot when it is the owner's own."""
    prefix = f"{owner}/" if owner else ""
    return full[len(prefix):] if prefix and full.lower().startswith(prefix.lower()) else full


def _link(url: str, text: str) -> str:
    return f'<a href="{esc_attr(url)}">{esc(text)}</a>' if url.startswith("https://") else esc(text)


def _listing(items: list[str]) -> str:
    more = t(" и ещё {n}").format(n=len(items) - LIST_LIMIT) if len(items) > LIST_LIMIT else ""
    return ", ".join(items[:LIST_LIMIT]) + more


def summary_lines(report: dict | None) -> list[str]:
    """The GitHub section of the weekly report: one 🟠 line per kind of
    problem, each saying what to do. Nothing at all when all is tidy."""
    if not report:
        return []
    if report.get("error"):
        return [t("⚠️ GitHub: не смог проверить — {error}").format(error=esc(report['error']))]
    owner = report.get("owner") or ""
    lines: list[str] = []
    partial = int(report.get("partial") or 0)
    if partial:
        lines.append(t("⚠️ GitHub: {partial} {words} не прочитано — токену не хватает прав (нужны Metadata, Contents, Pull requests, Commit statuses).").format(partial=partial, words=plural(partial, 'репозиторий', 'репозитория', 'репозиториев')))
    gone = report.get("gone") or []
    if gone:
        lines.append(t("🟠 Пропали с прошлой недели: {listing} — удалены, переименованы или токен их больше не видит. Если это не ты — проверь доступы аккаунта.").format(listing=_listing([esc(_short(g, owner)) for g in gone])))
    vulns = report.get("vulns") or {}
    if vulns:
        items = [_link(f"https://github.com/{repo}/security/dependabot", f"{_short(repo, owner)} ({n})")
                 for repo, n in sorted(vulns.items())]
        lines.append(t("🟠 Dependabot видит уязвимости: {listing} — вкладка Security, обычно лечится обновлением пакета.").format(listing=_listing(items)))
    unpatched = report.get("unpatched") or {}
    if unpatched:
        items = [_link(f"https://github.com/{repo}/security/dependabot", f"{_short(repo, owner)} ({', '.join(packages)})")
                 for repo, packages in sorted(unpatched.items())]
        lines.append(t("⚠️ Уязвимости, для которых исправления пока нет: {listing} — появится, скажу в «📋 Дела».").format(listing=_listing(items)))
    if lines:
        lines.insert(0, f"🐙 GitHub{f' · {esc(owner)}' if owner else ''}:")
    return lines
