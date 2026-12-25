"""Weekly GitHub hygiene against a fake GraphQL endpoint: only problems are
reported, a missing permission or a dead network never breaks the report."""

import json
from datetime import UTC, datetime, timedelta

from aiohttp import web
from aiohttp.test_utils import TestServer
from conftest import FakeMessage, FakeState

from db.database import get_state, set_state
from handlers import setup
from reports import scheduler
from reports.weekly import build_weekly_report
from services import github, integrations
from services.integrations import Probe

OLD =(datetime.now(UTC) - timedelta(days=12)).isoformat().replace("+00:00", "Z")
FRESH = (datetime.now(UTC) - timedelta(days=1)).isoformat().replace("+00:00", "Z")


def repo(name, *, archived=False, fork=False, parent=None, auto_delete=True, ci="SUCCESS", branches=("main",), prs=()):
    full = f"me/{name}"
    return {
        "nameWithOwner": full, "url": f"https://github.com/{full}", "isArchived": archived, "isFork": fork,
        "parent": {"nameWithOwner": parent} if parent else None, "isTemplate": False, "deleteBranchOnMerge": auto_delete,
        "defaultBranchRef": {"name": "main", "target": {"oid": "abc", "statusCheckRollup": {"state": ci} if ci else None}},
        "pullRequests": {"totalCount": len(prs), "nodes": [
            {"number": n, "title": f"PR {n}", "url": f"https://github.com/{full}/pull/{n}", "createdAt": at,
             "isDraft": False, "headRefName": head, "author": {"login": "me"}, "headRepository": {"nameWithOwner": full}}
            for n, at, head in prs]},
        "refs": {"totalCount": len(branches), "nodes": [{"name": b} for b in branches]},
    }


TIDY = [repo("bot"), repo("site", branches=("main", "gh-pages", "feature"), prs=((3, FRESH, "feature"),))]
MESSY = [
    repo("bot", ci="FAILURE", prs=((7, OLD, "old-work"),), branches=("main", "old-work", "stale-1", "stale-2")),
    repo("site", auto_delete=False),
    repo("archive", archived=True, auto_delete=False, ci="FAILURE", branches=("main", "x")),
    repo("someones-fork", fork=True, auto_delete=False, branches=("main", "patch-1")),
]


def _holes(state: dict, name: str) -> list[dict]:
    def hole(package, fixed):
        return {"securityVulnerability": {"firstPatchedVersion": {"identifier": fixed} if fixed else None,
                                          "package": {"name": package}}}
    return [*(hole("lib", "2.0") for _ in range(state["alerts"].get(name, 0))),
            *(hole(p, None) for p in state.get("unpatched", {}).get(name, []))]


def _page(holes: list[dict], start: int) -> dict:
    return {"totalCount": len(holes), "nodes": holes[start:start + 100],
            "pageInfo": {"hasNextPage": len(holes) > start + 100, "endCursor": str(start + 100)}}


async def _github(state: dict):
    """Fake api.github.com/graphql: state["repos"] are the owner's repos,
    state["status"] the HTTP status, state["alerts"] what Dependabot says —
    state["unpatched"] of it have no fix yet; state["sent"] is {parent: (merged, open)}."""
    async def graphql(request: web.Request):
        state.setdefault("auth", []).append(request.headers.get("Authorization"))
        if state.get("status", 200) != 200:
            return web.json_response({"message": "Bad credentials"}, status=state["status"])
        body = await request.json()
        query = body["query"]
        if "search(" in query:
            asked = body["variables"]["merged"].split()
            assert asked[1:] == ["is:pr", "author:me", "is:merged"]
            state.setdefault("asked", []).append(asked[0])
            merged, still_open = state["sent"][asked[0].removeprefix("repo:")]
            return web.json_response({"data": {"merged": {"nodes": [None, *merged]}, "open": {"issueCount": still_open}}})
        if "viewer { login }" in query:
            return web.json_response({"data": {"viewer": {"login": "me"}}})
        if "repository(owner" in query:                 # the alerts past the first hundred
            if state.get("no_more"):
                return web.json_response({"data": None, "errors": [{"message": "Something went wrong"}]})
            v = body["variables"]
            holes = _holes(state, f"{v['owner']}/{v['name']}")
            return web.json_response({"data": {"repository": {"vulnerabilityAlerts": _page(holes, int(v["after"]))}}})
        if "vulnerabilityAlerts" in query:
            if state.get("alerts") is None:
                return web.json_response({"data": None, "errors": [
                    {"type": "FORBIDDEN", "message": "Resource not accessible by personal access token"}]})
            nodes = [{"nameWithOwner": (name := r["nameWithOwner"]), "vulnerabilityAlerts": _page(_holes(state, name), 0)}
                     for r in state["repos"]]
        else:
            nodes = state["repos"]
        root = "repositoryOwner" if "repositoryOwner" in query else "viewer"
        return web.json_response({"data": {root: {"login": "me", "repositories": {
            "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": nodes}}}})
    app = web.Application()
    app.router.add_post("/graphql", graphql)
    return TestServer(app)


async def test_off_without_a_token(db):
    await github.run_watch()
    assert await github.last_report() is None and github.summary_lines(None) == []


def test_analyze_names_only_problems():
    repos = [github._repo(n) for n in MESSY]
    report = github.analyze(repos, ["me/bot", "me/site", "me/gone"],
                            skip_pr_urls=frozenset())
    assert report["gone"] == ["me/gone"]
    assert [r["repo"] for r in report["red_ci"]] == ["me/bot"]                  # archived is skipped
    assert [(p["repo"], p["number"]) for p in report["stale_prs"]] == [("me/bot", 7)]
    # old-work is the head of an open PR, main is the default — two are litter.
    assert report["extra_branches"] == [{"repo": "me/bot", "url": "https://github.com/me/bot", "count": 2,
                                         "names": ["stale-1", "stale-2"]}]
    assert [r["repo"] for r in report["no_auto_delete"]] == ["me/site"]          # forks and archives too
    tidy = github.analyze([github._repo(n) for n in TIDY], None)
    assert not any(tidy[k] for k in ("gone", "red_ci", "stale_prs", "extra_branches", "no_auto_delete"))
    # The bot's own Dependabot PR is already a line of the dependency section.
    skip = github.analyze(repos, None, skip_pr_urls=frozenset({"https://github.com/me/bot/pull/7"}))
    assert skip["stale_prs"] == []


async def test_weekly_watch_end_to_end(bot, db, monkeypatch):
    state = {"repos": TIDY + [repo("old-project")], "alerts": None}
    async with await _github(state) as server:
        monkeypatch.setattr(github, "GRAPHQL", f"http://127.0.0.1:{server.port}/graphql")
        await integrations.set_value("github_token", "github_pat_" + "a" * 40)

        await github.run_watch()                       # first run: remembers the list, all tidy
        assert github.summary_lines(await github.last_report()) == []      # silent when healthy
        assert json.loads(await get_state("gh:repos:me")) == ["me/bot", "me/old-project", "me/site"]
        assert state["auth"][-1] == "bearer github_pat_" + "a" * 40

        state.update(repos=MESSY, alerts={"me/site": 2})
        await github.run_watch()
        lines = github.summary_lines(await github.last_report())
        text = "\n".join(lines)
        assert lines[0] == "🐙 GitHub · me:"
        assert "Пропали с прошлой недели: old-project" in text                # archive/fork are still there
        assert 'CI упал на основной ветке: <a href="https://github.com/me/bot/actions">bot (main)</a>' in text
        assert "PR висят дольше недели" in text and "bot#7</a> (12 дн.)" in text
        assert "2 лишние ветки" in text and "stale-1, stale-2" in text
        assert "Ветки не удаляются после мержа" in text and "Automatically delete head branches" in text
        assert "Dependabot видит уязвимости" in text and "site (2)</a>" in text
        assert all(line.startswith(("🐙", "🟠")) for line in lines)           # one level, one line each

        weekly, _ = await build_weekly_report()
        assert "🐙 GitHub · me:" in weekly

        state["alerts"] = None                         # no Dependabot permission: the line just goes
        await github.run_watch()
        assert "Dependabot" not in "\n".join(github.summary_lines(await github.last_report()))


async def test_what_could_not_be_read_is_not_mended(bot, db, monkeypatch):
    red = [repo("bot", ci="FAILURE", prs=((7, OLD, "old-work"),)), repo("site")]
    state = {"repos": red, "alerts": {"me/site": 2}}

    async def waits():
        report = await github.last_report()
        assert "unread" not in report
        return [kind for kind, _ in github.waiting(report)]
    async with await _github(state) as server:
        monkeypatch.setattr(github, "GRAPHQL", f"http://127.0.0.1:{server.port}/graphql")
        await integrations.set_value("github_token", "github_pat_" + "d" * 40)
        await github.run_watch()
        everything = ["red_ci", "vulns", "stale_prs"]
        assert await waits() == everything
        state["status"] = 502
        await github.run_watch()                       # a silent Sunday: said, and nothing is forgotten
        assert await waits() == everything and (await github.last_report())["error"]
        state.update(status=200, repos=[None, repo("site")])
        await github.refresh()                         # asked again; one repository was not read
        assert await waits() == everything and "error" not in await github.last_report()
        real = github._alerts

        async def silent(session, owner):
            return {}
        monkeypatch.setattr(github, "_alerts", silent)
        for ci in ("PENDING", None):                   # the fix is pushed, its checks still run
            state["repos"] = [repo("bot", ci=ci), repo("site")]
            await github.refresh()
            assert await waits() == ["red_ci", "vulns"]
        monkeypatch.setattr(github, "_alerts", real)
        state["alerts"] = None                         # the token may not read them any more
        await github.refresh()
        assert await waits() == ["red_ci", "vulns"]
        state.update(repos=TIDY, alerts={})
        await github.refresh()
        assert await waits() == []


async def test_gone_midweek_is_still_named_on_sunday(bot, db, monkeypatch):
    state = {"repos": [repo("bot", ci="FAILURE"), repo("site")], "alerts": {}}

    async def gone():
        return (await github.last_report())["gone"]
    async with await _github(state) as server:
        monkeypatch.setattr(github, "GRAPHQL", f"http://127.0.0.1:{server.port}/graphql")
        await integrations.set_value("github_token", "github_pat_" + "e" * 40)
        await github.run_watch()
        state["repos"] = [repo("bot", ci="FAILURE")]
        for look in (github.refresh, github.refresh, github.run_watch, github.refresh):
            await look()
            assert await gone() == ["me/site"]
        state["repos"] = [repo("bot"), None]
        await github.run_watch()                       # a Sunday read in part says nothing about it
        assert await gone() == ["me/site"]
        state["repos"] = [repo("bot"), repo("site")]
        await github.refresh()                         # back
        assert await gone() == []


# A pull request whose fork is gone: GitHub names the owner only.
GONE_HEAD = {"headRepository": None, "headRepositoryOwner": {"login": "me"}}


async def test_a_fork_whose_work_was_taken_is_not_missed(bot, db, monkeypatch):
    forks = [repo(name, fork=True, parent=f"up/{name}") for name in ("taken", "waits", "never")]
    state = {"repos": [repo("bot", ci="FAILURE"), *forks], "alerts": {},
             "sent": {"up/taken": ([GONE_HEAD], 0), "up/waits": ([GONE_HEAD], 1), "up/never": ([
                 {"headRepository": {"nameWithOwner": "up/never"}, "headRepositoryOwner": {"login": "up"}},
                 {"headRepository": None, "headRepositoryOwner": None}], 0)}}
    async with await _github(state) as server:
        monkeypatch.setattr(github, "GRAPHQL", f"http://127.0.0.1:{server.port}/graphql")
        await integrations.set_value("github_token", "github_pat_" + "f" * 40)
        await github.run_watch()
        assert "asked" not in state                     # nothing is gone: nobody is asked
        state["repos"] = [repo("bot", ci="FAILURE")]
        await github.refresh()
        assert (await github.last_report())["gone"] == ["me/never", "me/waits"]
        assert json.loads(await get_state("gh:repos:me")) == ["me/bot", "me/never", "me/waits"]
        await github.forget(["me/never", "me/waits"])       # «🗑 Удалил сам»
        for look in (github.refresh, github.run_watch, github.refresh):
            await look()
            assert (await github.last_report())["gone"] == []
        assert state["asked"].count("repo:up/taken") == 1
        # A repository of the owner's own under the name of a fork that is gone.
        await github.run_watch()
        state["repos"] = [repo("bot", ci="FAILURE"), repo("taken"), repo("waits", fork=True, parent="up/waits")]
        await github.run_watch()
        state["repos"][2] = repo("waits")
        await github.run_watch()
        state.update(repos=[repo("bot", ci="FAILURE")], sent={"up/taken": ([GONE_HEAD], 0), "up/waits": ([GONE_HEAD], 0)})
        await github.run_watch()
        assert (await github.last_report())["gone"] == ["me/taken", "me/waits"]


async def test_a_hole_without_a_patch_waits_for_one(bot, db, monkeypatch):
    state = {"repos": [repo("bot"), repo("site")], "alerts": {}, "unpatched": {"me/site": ["pillow", "pillow"]}}
    async with await _github(state) as server:
        monkeypatch.setattr(github, "GRAPHQL", f"http://127.0.0.1:{server.port}/graphql")
        await integrations.set_value("github_token", "github_pat_" + "a" * 40)
        await github.run_watch()
        report = await github.last_report()
        assert [(kind, [name for _, name, _ in found]) for kind, found in github.waiting(report)] == [("unpatched", ["site (pillow)"])]
        [_, said] = github.summary_lines(report)
        assert said.startswith("⚠️ Уязвимости, для которых исправления пока нет") and "site (pillow)" in said
        state.update(alerts={"me/site": 2}, unpatched={})           # the fix is out: the hourly look sees it
        await github.refresh()
        report = await github.last_report()
        assert report["vulns"] == {"me/site": 2} and report["unpatched"] == {}


async def test_more_than_a_hundred_alerts_are_read_to_the_end(bot, db, monkeypatch):
    state = {"repos": [repo("bot"), repo("site")], "alerts": {"me/site": 120}, "unpatched": {"me/site": ["pillow"] * 130}}
    async with await _github(state) as server:
        monkeypatch.setattr(github, "GRAPHQL", f"http://127.0.0.1:{server.port}/graphql")
        await integrations.set_value("github_token", "github_pat_" + "b" * 40)
        await github.run_watch()
        report = await github.last_report()
        assert report["vulns"] == {"me/site": 120} and report["unpatched"] == {"me/site": ["pillow"]}
        state["no_more"] = True                                     # the rest was not read: the last answer stays
        await github.run_watch()
        report = await github.last_report()
        assert report["vulns"] == {"me/site": 120} and report["unpatched"] == {"me/site": ["pillow"]} and "error" not in report
        await set_state("gh:last_report", None)                     # nothing to keep: ones to look at, never silence
        await github.run_watch()
        assert (await github.last_report())["vulns"] == {"me/site": 250}
        state["alerts"] = {"me/site": 110}                          # that was a guess: a newer one takes its place
        await github.run_watch()
        assert (await github.last_report())["vulns"] == {"me/site": 240}
        state.update(alerts={"me/site": 120}, no_more=False)
        await github.run_watch()                                    # …and an answer read to the end is no guess
        report = await github.last_report()
        assert report["vulns"] == {"me/site": 120} and report["guessed"] == []
        monkeypatch.setattr(github, "MAX_ALERT_PAGES", 2)
        await github.run_watch()
        assert (await github.last_report())["vulns"] == {"me/site": 120}
        await set_state("gh:last_report", None)
        await github.run_watch()                                    # 200 of 250 read, 80 of them without a fix
        report = await github.last_report()
        assert report["vulns"] == {"me/site": 170} and report["guessed"] == ["me/site"]


async def test_every_gone_fork_gets_its_turn(bot, db, monkeypatch):
    """Ten are asked about in one look: the eleventh is not left out for good."""
    names = [f"f{n:02}" for n in range(13)]
    state = {"repos": [repo("bot", ci="FAILURE"), *(repo(n, fork=True, parent=f"up/{n}") for n in names)], "alerts": {},
             "sent": {f"up/{n}": ([GONE_HEAD], int(n != "f12")) for n in names}}
    async with await _github(state) as server:
        monkeypatch.setattr(github, "GRAPHQL", f"http://127.0.0.1:{server.port}/graphql")
        await integrations.set_value("github_token", "github_pat_" + "c" * 40)
        await github.run_watch()
        state["repos"] = [repo("bot", ci="FAILURE")]
        await github.run_watch()
        assert len(state["asked"]) == github.MAX_ASKED and "me/f12" in (await github.last_report())["gone"]
        await github.refresh()
        assert (await github.last_report())["gone"] == [f"me/{n}" for n in names[:-1]]      # f12 was taken
        await github.refresh()
        assert {x.removeprefix("repo:up/") for x in state["asked"]} == {*names}


def test_an_alert_not_read_in_full_is_one_to_look_at():
    assert github._by_patch({"totalCount": 3, "nodes": [None, {"securityVulnerability": None}]}) == (3, [])


async def test_a_hole_in_the_answer_is_not_a_gone_repository(bot, db, monkeypatch):
    state = {"repos": [repo("bot"), repo("site")], "alerts": None}
    async with await _github(state) as server:
        monkeypatch.setattr(github, "GRAPHQL", f"http://127.0.0.1:{server.port}/graphql")
        await integrations.set_value("github_token", "github_pat_" + "c" * 40)
        await github.run_watch()
        state["repos"] = [repo("bot"), None]           # GitHub could not return one node
        await github.run_watch()
    assert (await github.last_report())["gone"] == []
    assert json.loads(await get_state("gh:repos:me")) == ["me/bot", "me/site"]   # baseline kept


async def test_errors_never_break_the_weekly_report(bot, db, monkeypatch, cfg, tmp_path):
    cfg(dependency_watch=False, db_path=str(tmp_path / "bot.db"))   # the weekly DB copy stays out of the repo
    state = {"repos": TIDY, "status": 401}
    async with await _github(state) as server:
        monkeypatch.setattr(github, "GRAPHQL", f"http://127.0.0.1:{server.port}/graphql")
        await integrations.set_value("github_token", "github_pat_" + "b" * 40)
        await github.run_watch()
    assert github.summary_lines(await github.last_report()) == [
        "⚠️ GitHub: не смог проверить — токен не принят: истёк, отозван или скопирован не целиком"]

    monkeypatch.setattr(github, "GRAPHQL", "http://127.0.0.1:9/graphql")      # nothing listens there
    await github.run_watch()
    assert (await github.last_report())["error"] == "GitHub не ответил"

    async def boom():
        raise RuntimeError("unexpected")
    monkeypatch.setattr(github, "run_watch", boom)
    await set_state("gh:last_report", "not json")
    await scheduler.send_weekly_report()
    assert any("Итоги недели" in (m.get("text") or "") for m in bot.sent)


async def test_setup_wizard_checks_the_token_live(bot, db, monkeypatch):
    async def check(token=None):
        good = (token or integrations.github_token()).startswith("github_pat_good")
        return (Probe.OK, "me") if good else (Probe.REJECTED, None)
    monkeypatch.setattr(github, "check_token", check)
    msg = FakeMessage("short")
    await setup.msg_gh_token(msg, FakeState())
    assert "Не похоже" in msg.texts[-1]
    msg = FakeMessage("github_pat_bad" + "x" * 30)
    await setup.msg_gh_token(msg, FakeState())
    assert "не принял" in msg.texts[-1] and not github.available()
    msg = FakeMessage("github_pat_good" + "y" * 30)
    await setup.msg_gh_token(msg, FakeState())
    assert "аккаунт me" in msg.texts[-1] and github.available() and integrations.source("github_token") == "bot"
    msg = FakeMessage("@morgunovtech")
    await setup.msg_gh_owner(msg, FakeState())
    assert integrations.github_owner() == "morgunovtech"
    items = {i.key: i for i in await setup.build_items()}
    assert items["github"].status == "ok"
