"""«🤖 Починить с Claude»: the bot starts the site repository's claude-fix
workflow with its own words, then opens the PR from the branch the run
pushed — or says that the run found nothing to change or failed. GitHub is
a local server; the repositories are a stub."""

from datetime import UTC, datetime, timedelta

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from test_i18n import buttons, screen_english

from handlers.seo import fix_keyboard
from services import claude_fix, github, integrations
from utils import i18n

NOW = datetime.now(UTC)
REPO = {"name": "me/fp", "url": "https://github.com/me/fp", "homepage": "https://fp.ex.test",
        "branch": "main", "release": None, "released_at": None}


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds").replace("+00:00", "Z")


@pytest.fixture
async def gh(db, monkeypatch):
    """A GitHub with one repository; `state` says how it answers and records what it was asked."""
    state = {"dispatch": 204, "runs": [], "branch": True, "pull": 201, "calls": [], "repos": [REPO]}

    async def repos():
        return state["repos"]

    async def dispatch(request):
        state["calls"].append(("dispatch", await request.json(), request.headers.get("Authorization")))
        return web.Response(status=state["dispatch"])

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
            "created_at": iso(NOW + timedelta(minutes=1) - timedelta(minutes=minutes_ago))}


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
    assert body["ref"] == "main"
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
