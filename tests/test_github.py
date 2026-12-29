"""Weekly GitHub hygiene against a fake GraphQL endpoint: only problems are
reported, a missing permission or a dead network never breaks the report."""

import json

from aiohttp import web
from aiohttp.test_utils import TestServer
from conftest import FakeMessage, FakeState

from db.database import get_state, set_state
from handlers import setup
from reports import scheduler
from reports.weekly import build_weekly_report
from services import github, integrations
from services.integrations import Probe


def repo(name, *, archived=False, fork=False):
    full = f"me/{name}"
    return {"nameWithOwner": full, "url": f"https://github.com/{full}", "isArchived": archived, "isFork": fork}


TIDY = [repo("bot"), repo("site")]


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
    state["unpatched"] of it have no fix yet."""
    async def graphql(request: web.Request):
        state.setdefault("auth", []).append(request.headers.get("Authorization"))
        if state.get("status", 200) != 200:
            return web.json_response({"message": "Bad credentials"}, status=state["status"])
        body = await request.json()
        query = body["query"]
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


async def test_weekly_watch_end_to_end(bot, db, monkeypatch):
    state = {"repos": [*TIDY, repo("old-project"), repo("taken", fork=True)], "alerts": None}
    async with await _github(state) as server:
        monkeypatch.setattr(github, "GRAPHQL", f"http://127.0.0.1:{server.port}/graphql")
        await integrations.set_value("github_token", "github_pat_" + "a" * 40)

        await github.run_watch()                       # first run: remembers the list, all tidy
        assert github.summary_lines(await github.last_report()) == []      # silent when healthy
        assert json.loads(await get_state("gh:repos:me")) == ["me/bot", "me/old-project", "me/site"]
        assert state["auth"][-1] == "bearer github_pat_" + "a" * 40

        # The archive has a hole nobody patches; the fork is gone, its work is done.
        state.update(repos=[*TIDY, repo("archive", archived=True)], alerts={"me/site": 2, "me/archive": 1})
        await github.run_watch()
        lines = github.summary_lines(await github.last_report())
        assert lines[0] == "🐙 GitHub · me:" and len(lines) == 3
        assert lines[1].startswith("🟠 Пропали с прошлой недели: old-project")
        assert lines[2].startswith("🟠 Dependabot видит уязвимости") and "site (2)</a>" in lines[2]

        weekly, _ = await build_weekly_report()
        assert "🐙 GitHub · me:" in weekly

        state["alerts"] = None                         # no Dependabot permission: the line just goes
        await github.run_watch()
        assert "Dependabot" not in "\n".join(github.summary_lines(await github.last_report()))


async def test_the_work_of_the_agents_is_not_told(bot, db, monkeypatch):
    """Red tests, old pull requests and branches are read every week by the
    agents' own check: the owner has nothing to do about them."""
    messy = {**repo("bot"), "deleteBranchOnMerge": False,
             "defaultBranchRef": {"name": "main", "target": {"oid": "abc", "statusCheckRollup": {"state": "FAILURE"}}},
             "refs": {"totalCount": 2, "nodes": [{"name": "main"}, {"name": "stale-1"}]}}
    state = {"repos": [messy], "alerts": {}}
    async with await _github(state) as server:
        monkeypatch.setattr(github, "GRAPHQL", f"http://127.0.0.1:{server.port}/graphql")
        await integrations.set_value("github_token", "github_pat_" + "a" * 40)
        await github.run_watch()
    report = await github.last_report()
    assert github.summary_lines(report) == [] and github.waiting(report) == []


async def test_what_could_not_be_read_is_not_mended(bot, db, monkeypatch):
    state = {"repos": [repo("bot"), repo("site")], "alerts": {"me/site": 2}}

    async def waits():
        report = await github.last_report()
        assert "unread" not in report
        return [kind for kind, _ in github.waiting(report)]
    async with await _github(state) as server:
        monkeypatch.setattr(github, "GRAPHQL", f"http://127.0.0.1:{server.port}/graphql")
        await integrations.set_value("github_token", "github_pat_" + "d" * 40)
        await github.run_watch()
        assert await waits() == ["vulns"]
        state["status"] = 502
        await github.run_watch()                       # a silent Sunday: said, and nothing is forgotten
        assert await waits() == ["vulns"] and (await github.last_report())["error"]
        state.update(status=200, repos=[repo("bot"), None])
        await github.refresh()                         # asked again; one repository was not read
        assert await waits() == ["vulns"] and "error" not in await github.last_report()
        state.update(repos=[repo("bot"), repo("site")], alerts=None)       # the token may not read them any more
        await github.refresh()
        assert await waits() == ["vulns"]
        state.update(alerts={})
        await github.refresh()
        assert await waits() == []


async def test_gone_midweek_is_still_named_on_sunday(bot, db, monkeypatch):
    state = {"repos": [repo("bot"), repo("site")], "alerts": {"me/bot": 1}}       # what the hourly look is kept for

    async def gone():
        return (await github.last_report())["gone"]
    async with await _github(state) as server:
        monkeypatch.setattr(github, "GRAPHQL", f"http://127.0.0.1:{server.port}/graphql")
        await integrations.set_value("github_token", "github_pat_" + "e" * 40)
        await github.run_watch()
        state["repos"] = [repo("bot")]
        for look in (github.refresh, github.refresh, github.run_watch, github.refresh):
            await look()
            assert await gone() == ["me/site"]
        state["repos"] = [repo("bot"), None]
        await github.run_watch()                       # a Sunday read in part says nothing about it
        assert await gone() == ["me/site"]
        state["repos"] = [repo("bot"), repo("site")]
        await github.refresh()                         # back
        assert await gone() == []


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


async def test_a_fork_the_version_before_remembered_is_not_missed(bot, db, monkeypatch):
    """4.3 kept the forks among the repositories, and named one as gone."""
    await set_state("gh:repos:me", json.dumps(["me/bot", "me/fork", "me/lost", "me/site"]))
    await set_state("gh:parents:me", json.dumps({"me/fork": "them/fork", "me/older": "them/older"}))
    await set_state("gh:last_report", json.dumps({"owner": "me", "gone": ["me/older"], "vulns": {}, "unpatched": {}}))
    async with await _github({"repos": [*TIDY], "alerts": None}) as server:
        monkeypatch.setattr(github, "GRAPHQL", f"http://127.0.0.1:{server.port}/graphql")
        await integrations.set_value("github_token", "github_pat_" + "a" * 40)
        await github.refresh()
        assert (await github.last_report())["gone"] == ["me/lost"]
        await github.run_watch()
        assert (await github.last_report())["gone"] == ["me/lost"]
    assert await get_state("gh:parents:me") is None                     # the new list knows no forks
