"""«🤖 Починить с Claude»: the bot starts the site repository's claude-fix
workflow with its own words, then opens the PR from the branch the run
pushed — or says that the run found nothing to change or failed. GitHub is
a local server; the repositories are a stub."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from test_i18n import buttons, screen_english

from handlers.seo import fix_keyboard
from services import claude_fix, github, integrations, maintenance
from utils import i18n

REPO = {"name": "me/fp", "url": "https://github.com/me/fp", "homepage": "https://fp.ex.test",
        "branch": "main", "release": None, "released_at": None}


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds").replace("+00:00", "Z")


@pytest.fixture
async def gh(db, monkeypatch):
    """A GitHub with one repository; `state` says how it answers and records what it was asked.
    A start is answered as GitHub answers it — 200 with the run's id, 42 and up."""
    state = {"dispatch": 200, "next_run": 42, "runs": [], "branch": True, "pull": 201, "calls": [], "repos": [REPO]}

    async def repos():
        return state["repos"]

    async def dispatch(request):
        state["calls"].append(("dispatch", await request.json(), request.headers.get("Authorization")))
        await asyncio.sleep(0)                       # a real GitHub takes a while: a second tap gets its turn
        if state["dispatch"] == "cut":               # accepted, and the answer breaks off
            resp = web.StreamResponse(status=200, headers={"Content-Type": "application/json", "Content-Length": "64"})
            await resp.prepare(request)
            await resp.write(b'{"workflow_run')
            request.transport.close()
            return resp
        if state["dispatch"] != 200:
            return web.Response(status=state["dispatch"])
        state["next_run"] += 1
        return web.json_response({"workflow_run_id": state["next_run"] - 1})

    async def one_run(request):
        state["calls"].append(("run", request.match_info["id"]))
        found = [r for r in state["runs"] if str(r["id"]) == request.match_info["id"]]
        return web.json_response(found[0]) if found else web.Response(status=404)

    async def runs(request):
        state["calls"].append(("runs", dict(request.query)))
        return web.json_response({"workflow_runs": state["runs"]})

    async def ref(request):
        state["calls"].append(("ref", request.match_info["ref"]))
        return web.json_response({"ref": "x"}) if state["branch"] else web.Response(status=404)

    async def commit(request):
        return web.json_response({"commit": {"message": "Shorten the Uzbek description\n\nIt was 194 characters."}})

    async def pulls(request):
        body = await request.json()
        state["calls"].append(("pull", body))
        if state["pull"] != 201:
            return web.Response(status=state["pull"])
        return web.json_response({"number": 7, "html_url": "https://github.com/me/fp/pull/7"}, status=201)

    app = web.Application()
    app.router.add_post("/repos/me/fp/actions/workflows/claude-fix.yml/dispatches", dispatch)
    app.router.add_get("/repos/me/fp/actions/workflows/claude-fix.yml/runs", runs)
    app.router.add_get("/repos/me/fp/actions/runs/{id}", one_run)
    app.router.add_get("/repos/me/fp/git/ref/heads/{ref:.+}", ref)
    app.router.add_get("/repos/me/fp/commits/{ref:.+}", commit)
    app.router.add_post("/repos/me/fp/pulls", pulls)
    async with TestServer(app) as server:
        monkeypatch.setattr(claude_fix, "API", str(server.make_url("")).rstrip("/"))
        monkeypatch.setattr(github, "published_repos", repos)
        await integrations.set_value("github_token", "ghp_" + "x" * 36)
        yield state


def run(run_id=42, status="completed", conclusion="success", minutes_ago=0):
    return {"id": run_id, "status": status, "conclusion": conclusion, "head_branch": "main",
            "html_url": f"https://github.com/me/fp/actions/runs/{run_id}",
            "created_at": iso(datetime.now(UTC) + timedelta(minutes=1) - timedelta(minutes=minutes_ago))}


async def tap(code="desc_len"):
    return await claude_fix.start(1, "https://fp.ex.test", code, ["/uz/: описание 194 символа (лучше 50–170)"], None)


def test_only_file_fixes_get_the_button(db):
    assert not claude_fix.offered("desc_len")        # no GitHub token yet


async def test_the_button_on_the_fix_screen(gh):
    assert claude_fix.offered("desc_len") and claude_fix.offered("robots_ai")
    assert not claude_fix.offered("ai_cloudflare") and not claude_fix.offered("https_redirect")
    assert "🤖 Починить с Claude" in buttons(fix_keyboard(1, "https://fp.ex.test", "desc_len", None))
    assert "🤖 Починить с Claude" not in buttons(fix_keyboard(1, "https://fp.ex.test", "ai_cloudflare", None))


async def test_a_tap_starts_the_workflow_with_the_bots_own_words(gh):
    answer = await tap()
    assert answer.startswith("🤖 Claude взялся за fp.ex.test в me/fp.")
    [(kind, body, auth)] = gh["calls"]
    assert kind == "dispatch" and auth == "Bearer ghp_" + "x" * 36
    assert body["ref"] == "main" and body["return_run_details"] is True
    assert (await claude_fix._pending())["me/fp:desc_len"]["run_id"] == 42
    assert set(body["inputs"]) == {"url", "code", "title", "found", "steps"}
    assert body["inputs"]["code"] == "desc_len" and body["inputs"]["url"] == "https://fp.ex.test"
    assert "194 символа" in body["inputs"]["found"] and body["inputs"]["steps"].startswith("1. ")
    assert await tap() == "Claude уже чинит это — пришлю ссылку на PR, как только он будет готов."
    assert len(gh["calls"]) == 1                     # a second tap starts nothing


@pytest.mark.parametrize(("status", "words"), [
    (404, "нет рабочего процесса claude-fix.yml"),
    (403, "нужно право Actions: write"),
    (422, "не принимает запуск от бота"),
    (500, "ошибкой 500"),
])
async def test_a_refused_start_says_why_and_keeps_nothing(gh, status, words):
    gh["dispatch"] = status
    assert words in await tap()
    assert await claude_fix._pending() == {}


async def test_a_site_without_a_repository_and_a_finding_a_pr_cannot_fix(gh):
    gh["repos"] = []
    assert "Не знаю, из какого репозитория fp.ex.test" in await tap()
    assert "правкой в репозитории не исправить" in await tap("ai_cloudflare")
    assert gh["calls"] == []


async def test_a_pushed_branch_becomes_the_owners_pr(bot, gh):
    await tap()
    gh["runs"] = [run(status="in_progress")]
    await claude_fix.watch()
    assert bot.sent == []                            # still going
    gh["runs"] = [run()]
    await claude_fix.watch()
    [msg] = bot.sent
    assert msg["text"].startswith("🤖 Claude подготовил правку для fp.ex.test: Описание")
    assert buttons(msg["reply_markup"]) == ["🔗 PR #7"]
    pull = next(c[1] for c in gh["calls"] if c[0] == "pull")
    assert pull["head"] == "claude-fix/desc_len-42" and pull["base"] == "main"
    assert pull["title"] == "Shorten the Uzbek description"
    assert "It was 194 characters." in pull["body"] and "actions/runs/42" in pull["body"]
    assert await claude_fix._pending() == {}
    await claude_fix.watch()
    assert len(bot.sent) == 1                        # said once


async def test_no_branch_means_nothing_to_change(bot, gh):
    await tap()
    gh["runs"], gh["branch"] = [run()], False
    await claude_fix.watch()
    assert "не нашёл, что поменять в репозитории" in bot.sent[0]["text"]
    assert not any(c[0] == "pull" for c in gh["calls"])


async def test_a_failed_run_and_a_pr_the_token_may_not_open(bot, gh):
    await tap()
    gh["runs"] = [run(conclusion="failure")]
    await claude_fix.watch()
    assert "запуск закончился ошибкой" in bot.sent[-1]["text"]
    assert buttons(bot.sent[-1]["reply_markup"]) == ["🔗 Запуск на GitHub"]
    await tap()
    gh["runs"], gh["pull"] = [run(run_id=43)], 403
    await claude_fix.watch()
    assert "Открыть PR сам я не смог" in bot.sent[-1]["text"]
    assert bot.sent[-1]["reply_markup"].inline_keyboard[0][0].url.endswith("compare/main...claude-fix/desc_len-43?expand=1")


async def test_a_run_that_never_started(bot, gh, monkeypatch):
    await tap()
    await claude_fix.watch()
    assert bot.sent == []
    monkeypatch.setattr(claude_fix, "NO_RUN_AFTER", timedelta(0))
    await claude_fix.watch()
    assert "рабочий процесс в me/fp не запустился" in bot.sent[0]["text"]


async def test_two_taps_seconds_apart_keep_their_own_runs(bot, gh):
    await tap("desc_len")                            # run 42
    await tap("no_title")                            # run 43, the same minute
    gh["runs"] = [run(run_id=42, status="in_progress"), run(run_id=43)]
    await claude_fix.watch()
    [msg] = bot.sent                                 # the second finding's own run, not the first after the tap
    assert next(c[1] for c in gh["calls"] if c[0] == "pull")["head"] == "claude-fix/no_title-43"
    assert buttons(msg["reply_markup"]) == ["🔗 PR #7"]
    assert list(await claude_fix._pending()) == ["me/fp:desc_len"]      # the first one is still going
    assert not any(c[0] == "runs" for c in gh["calls"])                 # nobody guessed by the time


async def test_a_github_that_names_no_run_is_matched_by_time(bot, gh):
    gh["dispatch"] = 204
    assert (await tap()).startswith("🤖 Claude взялся")
    assert "run_id" not in (await claude_fix._pending())["me/fp:desc_len"]
    gh["runs"] = [run(run_id=7, minutes_ago=30), run(run_id=8)]       # 7 was there before the tap
    await claude_fix.watch()
    assert next(c[1] for c in gh["calls"] if c[0] == "pull")["head"] == "claude-fix/desc_len-8"


async def test_a_start_whose_answer_breaks_off_is_still_a_job(bot, gh):
    gh["dispatch"] = "cut"
    assert (await tap()).startswith("🤖 Claude взялся")              # GitHub took it: not «попробуй позже»
    assert "run_id" not in (await claude_fix._pending())["me/fp:desc_len"]
    gh["runs"] = [run(run_id=9)]
    await claude_fix.watch()
    assert next(c[1] for c in gh["calls"] if c[0] == "pull")["head"] == "claude-fix/desc_len-9"


async def test_a_run_found_by_time_stays_the_jobs_run(bot, gh):
    await tap("no_title")                            # run 42, named by GitHub
    gh["dispatch"] = 204
    await tap("desc_len")                            # no id: its run is 43, found by time
    gh["runs"] = [run(run_id=42, status="in_progress"), run(run_id=43, status="in_progress")]
    await claude_fix.watch()
    assert (await claude_fix._pending())["me/fp:desc_len"]["run_id"] == 43      # kept, not chosen again
    gh["runs"] = [run(run_id=42), run(run_id=43, status="in_progress")]
    await claude_fix.watch()                         # the neighbour is done and leaves the list
    assert list(await claude_fix._pending()) == ["me/fp:desc_len"] and len(bot.sent) == 1
    await claude_fix.watch()
    assert len(bot.sent) == 1                        # still waiting for 43 — not «nothing to change» from 42
    gh["runs"] = [run(run_id=42), run(run_id=43)]
    await claude_fix.watch()
    assert [c[1]["head"] for c in gh["calls"] if c[0] == "pull"] == ["claude-fix/no_title-42", "claude-fix/desc_len-43"]


async def test_taps_at_the_same_moment(gh):
    same = await asyncio.gather(tap(), tap())
    assert sum(a.startswith("🤖 Claude взялся") for a in same) == 1 and sum("уже чинит" in a for a in same) == 1
    await asyncio.gather(tap("no_title"), tap("og_image"))
    assert sum(c[0] == "dispatch" for c in gh["calls"]) == 3            # one start per finding
    assert set(await claude_fix._pending()) == {"me/fp:desc_len", "me/fp:no_title", "me/fp:og_image"}


async def test_a_paused_site_hears_the_result_when_the_pause_ends(bot, gh, db):
    sid = await db.activate_or_create_site("https://fp.ex.test")
    await claude_fix.start(sid, "https://fp.ex.test", "desc_len", [], None)
    await maintenance.pause_site(sid, 60)
    gh["runs"] = [run()]
    await claude_fix.watch()
    await claude_fix.watch()
    assert bot.sent == []                            # silence, as asked
    assert "say" in (await claude_fix._pending())["me/fp:desc_len"]     # owed, not dropped
    await maintenance.pause_site(sid, None)
    await claude_fix.watch()
    [msg] = bot.sent
    assert msg["text"].startswith("🤖 Claude подготовил правку") and buttons(msg["reply_markup"]) == ["🔗 PR #7"]
    assert sum(c[0] == "pull" for c in gh["calls"]) == 1                # one PR, however many times it was asked
    assert await claude_fix._pending() == {}


async def test_a_kept_result_is_told_without_the_github_token(bot, gh, db, monkeypatch):
    sid = await db.activate_or_create_site("https://fp.ex.test")
    await claude_fix.start(sid, "https://fp.ex.test", "desc_len", [], None)
    await tap("no_title")                            # a second job, still going
    await maintenance.pause_site(sid, 60)
    gh["runs"] = [run()]
    await claude_fix.watch()
    await maintenance.pause_site(sid, None)
    monkeypatch.setattr(github, "available", lambda: False)             # «🗑 Отключить» in the meantime
    calls = len(gh["calls"])
    await claude_fix.watch()
    assert len(bot.sent) == 1 and bot.sent[0]["text"].startswith("🤖 Claude подготовил правку")
    assert len(gh["calls"]) == calls                 # the kept words went out; GitHub was not asked
    assert list(await claude_fix._pending()) == ["me/fp:no_title"]      # the unfinished job waits for the token


async def test_in_english(bot, gh):
    i18n.set_language("en")
    try:
        screen_english(await tap())
        gh["runs"] = [run()]
        await claude_fix.watch()
        gh["dispatch"] = 404
        screen_english(await tap("title_len"))
        screen_english("", fix_keyboard(1, "https://fp.ex.test", "desc_len", None))
    finally:
        i18n.set_language("ru")
    screen_english(bot.sent[0]["text"], bot.sent[0]["reply_markup"])
