"""«🤖 Починить с Claude» — Claude fixes a search finding in the site's own
repository; the change comes back as a pull request the owner merges or not.

The bot does not talk to Claude and keeps no Anthropic key. It finds the
site's repository (the GitHub repository whose «Website» is the site's
address) and starts the workflow WORKFLOW there (workflow_dispatch; a
caller of the reusable «claude-fix» of morgunovtech/ci). There Claude Code
reads the repository's CLAUDE.md, makes the change and runs the checks; the
workflow commits it to the branch branch_of(code, run id) and pushes. The
bot watches the run and then opens the PR itself, with its own token: a PR
opened by the workflow's GITHUB_TOKEN would start no CI. A run that pushed
no branch found nothing to change; a failed run is said so, with its link.
The key is the repository's secret ANTHROPIC_API_KEY. The bot's GitHub
token needs «Actions: write» and «Pull requests: write» on the site
repositories (docs/SETUP.md).

Only findings whose fix is a file of the site (FIXABLE) get the button: a
setting of the hosting or of Cloudflare is not something a PR can change.
What goes to the workflow is the bot's own words — the finding's code,
headline, steps and what the audit saw — never text taken from the page.
Nothing is merged here.
"""

import json
import logging
from datetime import UTC, datetime, timedelta

import aiohttp
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from db.database import get_state, set_state
from services import github, integrations, notifier, seo_fixes
from services.github import GitHubError
from utils.i18n import t
from utils.text import err_text, esc, parse_iso_utc
from utils.urls import host_of, site_label

logger = logging.getLogger(__name__)

API = "https://api.github.com"   # module-level: tests point it at a local server
WORKFLOW = "claude-fix.yml"
BRANCH_PREFIX = "claude-fix/"
PENDING_KEY = "claude_fix:pending"
NO_RUN_AFTER = timedelta(minutes=10)   # the workflow never started: say so
GIVE_UP_AFTER = timedelta(hours=1)     # a run that long is not coming back with a PR
_TIMEOUT = aiohttp.ClientTimeout(total=20)
_HEADERS = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "TofsDevOps"}
INPUT_LIMIT = 3000   # characters per workflow input: GitHub caps the whole payload

# A fix that is a file of the site: robots.txt, the sitemap, the <head> of
# a page, its markup. Hosting, Cloudflare and search-console findings stay
# with their steps.
FIXABLE = frozenset({
    "robots_search", "noindex_meta", "noindex_header", "robots_ai", "sitemap_missing", "sitemap_foreign",
    "no_title", "no_description", "canonical_bad", "jsonld_invalid", "title_len", "desc_len", "no_h1",
    "og_title", "og_image", "no_lang",
})


def offered(code: str) -> bool:
    """The button is shown for this finding."""
    return code in FIXABLE and github.available()


def _headers() -> dict:
    return {**_HEADERS, "Authorization": f"Bearer {integrations.github_token()}"}


def _inputs(url: str, code: str, found: list[str], hosting: str | None) -> dict[str, str]:
    f = seo_fixes.fix(code)
    steps = "\n".join(f"{i}. {s}" for i, s in enumerate(seo_fixes.steps(code, hosting, url), 1))
    return {"url": url, "code": code, "title": f.title[:INPUT_LIMIT],
            "found": "\n".join(found)[:INPUT_LIMIT], "steps": steps[:INPUT_LIMIT]}


async def _pending() -> dict[str, dict]:
    raw = await get_state(PENDING_KEY)
    try:
        data = json.loads(raw) if raw else {}
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


async def _save(pending: dict[str, dict]):
    await set_state(PENDING_KEY, json.dumps(pending, ensure_ascii=False) if pending else None)


def _setup_hint(repo: str) -> str:
    return t("В репозитории {repo} нет рабочего процесса {workflow} — добавь его (docs/SETUP.md, «🤖 Починить "
             "с Claude») и ключ ANTHROPIC_API_KEY в секреты репозитория.").format(repo=esc(repo), workflow=WORKFLOW)


async def start(site_id: int, url: str, code: str, found: list[str], hosting: str | None) -> str:
    """Start the workflow; the answer for the owner's screen."""
    if code not in FIXABLE:
        return t("Эту помеху правкой в репозитории не исправить — шаги на экране.")
    if not github.available():
        return t("Нужен GitHub: ⚙️ Настройки → 🔌 Подключения → 🐙 GitHub.")
    try:
        repo = github.repo_by_host(await github.published_repos()).get(host_of(url))
    except GitHubError as e:
        return t("⚠️ Не смог спросить GitHub: {why}.").format(why=esc(str(e)))
    if repo is None:
        return t("Не знаю, из какого репозитория {label}: у репозитория на GitHub в поле Website должен "
                 "стоять адрес сайта.").format(label=esc(site_label(url)))
    key = f"{repo['name']}:{code}"
    pending = await _pending()
    if key in pending:
        return t("Claude уже чинит это — пришлю ссылку на PR, как только он будет готов.")
    status = await _dispatch(repo, _inputs(url, code, found, hosting))
    if status == 204:
        pending[key] = {"repo": repo["name"], "code": code, "site_id": site_id, "url": url,
                        "at": datetime.now(UTC).isoformat(timespec="seconds")}
        await _save(pending)
        logger.info("claude-fix started: %s %s", repo["name"], code)
        return t("🤖 Claude взялся за {label} в {repo}. Обычно это 5–15 минут; пришлю ссылку на PR — "
                 "сливать или нет, решаешь ты.").format(label=esc(site_label(url)), repo=esc(repo["name"]))
    if status == 404:
        return _setup_hint(repo["name"])
    if status in (401, 403):
        return t("GitHub не дал запустить рабочий процесс: токену бота нужно право Actions: write на {repo} "
                 "(docs/SETUP.md).").format(repo=esc(repo["name"]))
    if status == 422:
        return t("Рабочий процесс {workflow} в {repo} не принимает запуск от бота — сверь его с docs/SETUP.md.").format(
            workflow=WORKFLOW, repo=esc(repo["name"]))
    return t("⚠️ GitHub не ответил — попробуй позже.") if status is None else \
        t("⚠️ GitHub ответил ошибкой {status} — попробуй позже.").format(status=status)


async def _dispatch(repo: dict, inputs: dict[str, str]) -> int | None:
    target = f"{API}/repos/{repo['name']}/actions/workflows/{WORKFLOW}/dispatches"
    try:
        async with aiohttp.ClientSession(timeout=_TIMEOUT) as session, \
                session.post(target, json={"ref": repo.get("branch") or "main", "inputs": inputs},
                             headers=_headers()) as resp:
            if resp.status != 204:
                logger.warning("claude-fix dispatch to %s: HTTP %s", repo["name"], resp.status)
            return resp.status
    except (aiohttp.ClientError, TimeoutError) as e:
        logger.warning("claude-fix dispatch to %s failed: %s", repo["name"], err_text(e))
        return None


async def _call(session: aiohttp.ClientSession, method: str, path: str, *, json_body: dict | None = None,
                **params) -> tuple[int | None, object]:
    """(HTTP status, JSON body or None); (None, None) when GitHub did not answer."""
    try:
        async with session.request(method, f"{API}{path}", params=params or None, json=json_body,
                                   headers=_headers()) as resp:
            body = await resp.json(content_type=None) if resp.status in (200, 201) else None
            if resp.status not in (200, 201):
                logger.info("claude-fix GitHub %s %s: HTTP %s", method, path, resp.status)
            return resp.status, body
    except (aiohttp.ClientError, TimeoutError, ValueError) as e:
        logger.warning("claude-fix GitHub %s %s: %s", method, path, err_text(e))
        return None, None


def branch_of(code: str, run_id) -> str:
    """The branch the workflow pushes (kept in words with morgunovtech/ci's claude-fix.yml)."""
    return f"{BRANCH_PREFIX}{code}-{run_id}"


def _after(items, since: datetime) -> list[dict]:
    out = []
    for item in items if isinstance(items, list) else []:
        at = parse_iso_utc(str((item or {}).get("created_at") or ""))
        if at and at >= since - timedelta(minutes=1):
            out.append(item)
    return out


def _pr_text(message: str, job: dict, run_url: str) -> tuple[str, str]:
    """The PR's title and body: Claude's commit message (its first line is
    the title) and where the change came from."""
    title, _, body = (message or "").strip().partition("\n")
    title = title.strip()[:120] or f"fix: {job['code']} on {host_of(job['url'])}"
    tail = (f"Found by TofsDevOps on {job['url']} (`{job['code']}`); the change is Claude's, "
            f"made by [this run]({run_url}). Review it before merging.")
    return title, f"{body.strip()}\n\n---\n{tail}".strip()


async def _open_pr(session: aiohttp.ClientSession, job: dict, run: dict, branch: str,
                   base: str) -> tuple[str, InlineKeyboardMarkup | None]:
    repo, label = job["repo"], esc(site_label(job["url"]))
    title = esc(seo_fixes.fix(job["code"]).title)
    _, commit = await _call(session, "GET", f"/repos/{repo}/commits/{branch}")
    message = str(((commit or {}).get("commit") or {}).get("message") or "") if isinstance(commit, dict) else ""
    pr_title, body = _pr_text(message, job, str(run.get("html_url") or ""))
    status, pr = await _call(session, "POST", f"/repos/{repo}/pulls",
                             json_body={"title": pr_title, "head": branch, "base": base, "body": body})
    if status == 201 and isinstance(pr, dict):
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
            text=t("🔗 PR #{n}").format(n=pr.get("number")), url=str(pr.get("html_url")))]])
        return (t("🤖 Claude подготовил правку для {label}: {title}.\nОна ждёт тебя в PR — проверь и слей, "
                  "если всё верно; после выкладки нажми «🔄 Проверить снова» в «🔎 Поиск и ИИ».").format(
                    label=label, title=title), kb)
    compare = f"https://github.com/{repo}/compare/{base}...{branch}?expand=1"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t("🔗 Открыть PR"), url=compare)]])
    return (t("🤖 Claude подготовил правку для {label}: {title}. Открыть PR сам я не смог — токену бота нужно "
              "право Pull requests: write; правка лежит в ветке, PR открывается по кнопке.").format(
                label=label, title=title), kb)


async def _outcome(session: aiohttp.ClientSession, job: dict,
                   now: datetime) -> tuple[str, InlineKeyboardMarkup | None] | None:
    """The message for a finished job, or None while it is still going."""
    since = parse_iso_utc(job.get("at") or "") or now
    label, repo, code = esc(site_label(job["url"])), job["repo"], job["code"]
    title = esc(seo_fixes.fix(code).title)
    status, runs = await _call(session, "GET", f"/repos/{repo}/actions/workflows/{WORKFLOW}/runs",
                               event="workflow_dispatch", per_page="10")
    if status is None or not isinstance(runs, dict):
        return None
    mine = _after(runs.get("workflow_runs"), since)
    if not mine:
        if now - since > NO_RUN_AFTER:
            return (t("⚠️ Claude не начал чинить {label}: рабочий процесс в {repo} не запустился.").format(
                label=label, repo=esc(repo)), None)
        return None
    run = min(mine, key=lambda r: str(r.get("created_at")))   # the first run after the tap is ours
    link = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text=t("🔗 Запуск на GitHub"), url=str(run.get("html_url")))]])
    if run.get("status") != "completed":
        if now - since > GIVE_UP_AFTER:
            return (t("⚠️ Claude чинит {label} больше часа — дальше не жду. Что с запуском — по ссылке.").format(
                label=label), link)
        return None
    if run.get("conclusion") != "success":
        return (t("⚠️ Claude не справился с {label} ({title}) — запуск закончился ошибкой. Шаги в «🔎 Поиск и ИИ» "
                  "остаются в силе.").format(label=label, title=title), link)
    branch = branch_of(code, run.get("id"))
    status, _ = await _call(session, "GET", f"/repos/{repo}/git/ref/heads/{branch}")
    if status == 404:
        return (t("🤖 Claude посмотрел {label} ({title}) и не нашёл, что поменять в репозитории — "
                  "почему, написано в отчёте запуска. Дальше — шаги в «🔎 Поиск и ИИ».").format(
                    label=label, title=title), link)
    if status != 200:
        return None
    return await _open_pr(session, job, run, branch, str(run.get("head_branch") or "main"))


async def watch():
    """Every few minutes while something is pending: tell how each job ended."""
    pending = await _pending()
    if not pending or not github.available():
        return
    now = datetime.now(UTC)
    done = []
    async with aiohttp.ClientSession(timeout=_TIMEOUT) as session:
        for key, job in pending.items():
            try:
                outcome = await _outcome(session, job, now)
            except Exception:
                logger.exception("claude-fix watch failed for %s", key)
                continue
            if outcome is None:
                continue
            text, kb = outcome
            await notifier.send(text, reply_markup=kb, site_id=job.get("site_id"))
            done.append(key)
    if done:
        fresh = await _pending()   # a tap may have added a job meanwhile
        await _save({k: v for k, v in fresh.items() if k not in done})
