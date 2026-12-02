import json
import time

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestServer

from db.database import get_state, set_state
from services import updates
from services.updates import installed_versions, is_major_bump, short_bump, summary_lines

# What GitHub returns as the author of a Dependabot PR (pulls API, user.login and user.type).
BOT = {"login": "dependabot[bot]", "type": "Bot"}


def test_installed_versions_and_summary():
    """A newer version on PyPI is not news — Dependabot installs it on
    Saturday by itself. Only what needs a human is a line."""
    versions = installed_versions()
    assert "aiohttp" in versions and "aiogram" in versions
    assert summary_lines(None) == []
    lines = summary_lines({"outdated": [["aiohttp", "3.10", "3.14"]], "vulns": {"cryptography": ["X"]}})
    assert any("Уязвимые" in line for line in lines) and not any("aiohttp" in line for line in lines)
    assert summary_lines({"vulns": {}, "waiting_prs": []}) == []


async def test_startup_report_only_on_change(bot, cfg):
    cfg(dependency_watch=True)                      # the packages are for the one who owns the code
    await updates.report_startup_changes()          # first boot: snapshot only
    assert bot.sent == []
    await updates.report_startup_changes()          # nothing changed
    assert bot.sent == []
    snap = json.loads(await get_state("deps:snapshot"))
    snap["packages"]["aiohttp"] = "3.10.11"
    await set_state("deps:snapshot", json.dumps(snap))
    await updates.report_startup_changes()
    assert bot.sent and "aiohttp 3.10.11 →" in bot.sent[-1]["text"]


async def test_a_new_version_is_one_line_and_the_packages_are_for_the_developer(bot, cfg):
    cfg(app_version="3.16.0", dependency_watch=False)
    await updates.report_startup_changes()
    snap = json.loads(await get_state("deps:snapshot"))
    snap["packages"]["aiohttp"] = "3.10.11"
    await set_state("deps:snapshot", json.dumps(snap))
    assert await updates.report_startup_changes() is True and bot.sent == []     # packages alone: not for everyone
    await set_state("deps:snapshot", json.dumps(snap))
    cfg(app_version="3.17.0")
    await updates.report_startup_changes()
    assert bot.sent[-1]["text"] == "🔄 Бот обновился: 3.16.0 → 3.17.0"
    await set_state("deps:snapshot", json.dumps(snap | {"version": "3.16.0"}))
    cfg(dependency_watch=True)
    await updates.report_startup_changes()
    assert bot.sent[-1]["text"].startswith("🔄 Бот обновился: 3.16.0 → 3.17.0\n  • aiohttp 3.10.11 → ")


def test_major_bump_detection_and_reminder(monkeypatch):
    assert updates.is_major_bump("Bump aiogram from 3.31.0 to 4.0.0")
    assert not updates.is_major_bump("Bump aiohttp from 3.14.2 to 3.14.3")
    assert not updates.is_major_bump("Bump the pip group with 3 updates")
    assert updates.short_bump("Bump aiogram from 3.31.0 to 4.0.0") == "aiogram 3.31.0→4.0.0"
    # A new build of the same base image: not a major, a digest pair.
    assert updates.is_digest_bump("Bump python from `9aaa474` to `22eafb3`")
    assert not updates.is_major_bump("Bump python from `9aaa474` to `22eafb3`")
    assert not updates.is_digest_bump("Bump python from 3.14-slim-trixie to 3.15-slim-trixie")
    assert not updates.is_digest_bump("Bump python from `9aaa474` to `22eafb3` and something else")
    assert updates.short_bump("Bump python from `9aaa474` to `22eafb3`") == "python 9aaa474→22eafb3"
    lines = summary_lines({"vulns": {}, "waiting_prs": [
        {"number": 57, "title": "Bump aiogram from 3.31.0 to 4.0.0", "url": "https://github.com/x/y/pull/57", "major": True},
        {"number": 58, "title": "Bump aiohttp from 3.14.2 to 3.14.3", "url": "https://github.com/x/y/pull/58", "major": False}]})
    assert any("pull/57" in line and "aiogram 3.31.0→4.0.0" in line and "1 PR" in line for line in lines)
    assert any(line.startswith("🟠 Обновление не встало само") and "pull/58" in line for line in lines)
    # A stored result from before the rename still reads.
    old = summary_lines({"major_prs": [{"number": 57, "title": "Bump aiogram from 3.31.0 to 4.0.0", "url": "u"}]})
    assert any("Ждут твоего решения" in line for line in old)
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    monkeypatch.delenv("RAILWAY_GIT_REPO_OWNER", raising=False)
    assert updates.repo_slug() is None
    monkeypatch.setenv("RAILWAY_GIT_REPO_OWNER", "me")
    monkeypatch.setenv("RAILWAY_GIT_REPO_NAME", "bot")
    assert updates.repo_slug() == "me/bot"
    monkeypatch.setenv("GITHUB_REPOSITORY", "a/b")
    assert updates.repo_slug() == "a/b"


async def test_waiting_prs_are_majors_and_stuck_minors(monkeypatch):
    fresh, old = "2099-01-01T00:00:00Z", "2020-01-01T00:00:00Z"

    async def pulls(_):
        return web.json_response([
            {"number": 1, "title": "Bump aiogram from 3.31.0 to 4.0.0", "html_url": "u1", "created_at": fresh,
             "user": BOT},
            {"number": 2, "title": "Bump aiohttp from 3.14.2 to 3.14.3", "html_url": "u2", "created_at": fresh,
             "user": BOT},
            {"number": 4, "title": "Bump python from 3.14-slim to 3.15-slim", "html_url": "u4", "created_at": fresh,
             "user": BOT, "head": {"ref": "dependabot/docker/python-3.15-slim"}},
            {"number": 3, "title": "Bump y from 1.0 to 2.0", "html_url": "u3", "created_at": old, "user": {"login": "human"}},
            {"number": 5, "title": "Bump the python-deps group with 2 updates", "html_url": "u5", "created_at": old,
             "user": BOT, "head": {"ref": "dependabot/pip/python-deps-1a2b3c"}},
            {"number": 6, "title": "Bump python from `9aaa474` to `22eafb3`", "html_url": "u6", "created_at": fresh,
             "user": BOT, "head": {"ref": "dependabot/docker/python-22eafb3"}},
            {"number": 7, "title": "Bump python from `22eafb3` to `5e2bdb1`", "html_url": "u7", "created_at": old,
             "user": BOT, "head": {"ref": "dependabot/docker/python-5e2bdb1"}},
        ])
    app = web.Application()
    app.router.add_get("/repos/me/bot/pulls", pulls)
    async with TestServer(app) as server:
        monkeypatch.setenv("GITHUB_REPOSITORY", "me/bot")
        monkeypatch.setattr(updates, "GITHUB_PULLS", f"http://127.0.0.1:{server.port}/repos/{{slug}}/pulls")
        async with aiohttp.ClientSession() as session:
            prs = await updates.waiting_prs(session)
    # 2 is fresh and will auto-merge; 4 is a new Python in the base image — a
    # human merges it even when fresh; 5 has been open for years: its CI is
    # red. 6 is a new build of the same image: it merges itself like 2; 7 is
    # one that has been open for years — its CI is red, like 5.
    assert [(p["number"], p["major"]) for p in prs] == [(1, True), (4, True), (5, False), (7, False)]
    assert prs[0]["url"] == "u1" and prs[3]["label"] == "python 22eafb3→5e2bdb1"
    monkeypatch.delenv("GITHUB_REPOSITORY")
    async with aiohttp.ClientSession() as session:
        assert await updates.waiting_prs(session) == []


async def test_a_lookalike_account_is_not_dependabot(monkeypatch):
    """The repository is public: anyone can open a PR from an account named
    «dependabot-preview» or «dependabotx» with a title that looks like a major
    bump. Only GitHub's own app — login «dependabot[bot]», type «Bot» — is
    read; the rest never reach the chat or the title parser."""
    old = "2020-01-01T00:00:00Z"
    bump = "Bump aiogram from 3.31.0 to 4.0.0"

    def pr(number, user):
        return {"number": number, "title": bump, "body": "from " + "1" * 60_000, "html_url": f"u{number}",
                "created_at": old, "user": user, "head": {"ref": "dependabot/docker/python-3.15-slim"}}

    async def pulls(_):
        return web.json_response([
            pr(1, {"login": "dependabotx", "type": "User"}),
            pr(2, {"login": "dependabot-preview", "type": "User"}),
            pr(3, {"login": "dependabot", "type": "User"}),
            pr(4, {"login": "dependabot-preview[bot]", "type": "Bot"}),
            pr(5, {"login": "Dependabot[bot]", "type": "Bot"}),
            pr(6, {"login": "dependabot[bot]", "type": "User"}),
            pr(7, {"login": "dependabot[bot]"}),
            pr(8, None),
            pr(9, "dependabot[bot]"),
            pr(10, BOT),
        ])
    app = web.Application()
    app.router.add_get("/repos/me/bot/pulls", pulls)
    async with TestServer(app) as server:
        monkeypatch.setenv("GITHUB_REPOSITORY", "me/bot")
        monkeypatch.setattr(updates, "GITHUB_PULLS", f"http://127.0.0.1:{server.port}/repos/{{slug}}/pulls")
        parsed = []
        real = updates.is_major_bump
        monkeypatch.setattr(updates, "is_major_bump", lambda title, body="": parsed.append(body) or real(title, body))
        async with aiohttp.ClientSession() as session:
            prs = await updates.waiting_prs(session)
    assert [p["number"] for p in prs] == [10]
    assert len(parsed) == 1          # a stranger's text is not even parsed


async def test_a_failed_deploy_is_said_once(bot, db, cfg, monkeypatch):
    """1 Nov 2026: the Python 3.15 image was auto-merged, did not build, and
    the bot kept running the old version without a word for days."""
    deploy = {"state": "failure"}

    async def head(_):
        return web.json_response({"sha": "db167bc206bd", "html_url": "https://github.com/me/bot/commit/db167bc",
                                  "commit": {"message": "Bump python from 3.14-slim to 3.15-slim (#14)\n\nbody"}})

    async def status(_):
        return web.json_response({"statuses": [{"state": deploy["state"], "description": "Deployment failed",
                                                "target_url": "https://railway.com/project/x"}]})

    app = web.Application()
    app.router.add_get("/repos/me/bot/commits/main", head)
    app.router.add_get("/repos/me/bot/commits/db167bc206bd/status", status)
    cfg(app_commit="c370117c0c25", dependency_watch=True)
    async with TestServer(app) as server:
        base = f"http://127.0.0.1:{server.port}/repos/{{slug}}/commits/{{ref}}"
        monkeypatch.setenv("GITHUB_REPOSITORY", "me/bot")
        monkeypatch.setattr(updates, "GITHUB_COMMIT", base)
        monkeypatch.setattr(updates, "GITHUB_STATUS", base + "/status")
        await updates.run_deploy_watch()
        text = bot.sent[-1]["text"]
        assert text.startswith("🟠 Новая версия бота не запустилась") and "3.15-slim" in text and "c370117" in text
        assert bot.sent[-1]["silent"] is True and (await updates.deploy_problem())["sha"] == "db167bc"
        n = len(bot.sent)
        await updates.run_deploy_watch()                          # same commit → said once
        assert len(bot.sent) == n
        deploy["state"] = "success"
        await updates.run_deploy_watch()
        assert await updates.deploy_problem() is None and len(bot.sent) == n
        cfg(app_commit="db167bc206bd")                            # running the newest build → nothing to say
        deploy["state"] = "failure"
        await updates.run_deploy_watch()
        assert await updates.deploy_problem() is None


def test_a_long_run_of_digits_in_a_pr_text_does_not_stall_the_parser():
    """The body of a pull request is a stranger's text of up to 65 536
    characters: «from 111…» with no « to » after it must be given up on at
    once, not after trying every split of the digits (seconds of a blocked
    event loop)."""
    digits = "1" * 60_000
    started = time.perf_counter()
    assert not is_major_bump("Bump x from " + digits, "Updates `x` from " + digits)
    assert time.perf_counter() - started < 2
    # …and what it reads from a real title and text is what it always was.
    assert is_major_bump("Bump aiogram from 3.31.0 to 4.0.0")
    assert short_bump("Bump the python-deps group with 2 updates",
                      "Updates `aiohttp` from 3.13.5 to 3.13.6\nUpdates `aiogram` from 3.31.0 to 4.0.0-rc1") \
        == "aiogram 3.31.0→4.0.0-rc1, aiohttp 3.13.5→3.13.6"
