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
Every job ends within GIVE_UP_AFTER of its tap: a GitHub that stops saying
what became of the run (a token that lost «Actions», a 5xx that does not
pass) closes the job with «не знаю, чем закончилось» and the run's link.
The advice about «Pull requests: write» is given only when GitHub refused
the PR for want of it (403, 404); no answer is asked again at the next
watch, and a PR that already exists (422) is found and linked.
Which run is ours GitHub says itself: the start asks for the run's id
(return_run_details) and the job keeps it — two taps a few seconds apart
never share a run. The message about how a job ended is kept in the job
until the notifier takes it: a paused site gets it when the pause ends.
The key is the repository's secret ANTHROPIC_API_KEY. The bot's GitHub
token needs «Actions: write» and «Pull requests: write» on the site
repositories (docs/SETUP.md).

Only findings whose fix is a file of the site (FIXABLE) get the button: a
setting of the hosting or of Cloudflare is not something a PR can change.
What goes to the workflow is the bot's own words — the finding's code,
headline, steps and what the audit saw (SeoProblem.own: the sentence with
the page's path percent-encoded) — never text taken from the page: not the
address in a canonical, not a host of the sitemap. The caller passes `own`,
never `message`. Nothing is merged here.
"""

import asyncio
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

# A tap and the watcher both read, change and write the pending jobs; a tap
# also waits for GitHub in between. One lock around each read-modify-write
# (a start holds it across its dispatch — one request, at most _TIMEOUT).
_lock = asyncio.Lock()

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
    async with _lock:
        pending = await _pending()
        if key in pending:
            return t("Claude уже чинит это — пришлю ссылку на PR, как только он будет готов.")
        at = datetime.now(UTC).isoformat(timespec="seconds")
        status, run_id = await _dispatch(repo, _inputs(url, code, found, hosting))
        if status in (200, 204):
            pending[key] = {"repo": repo["name"], "code": code, "site_id": site_id, "url": url, "at": at}
            if run_id is not None:
                pending[key]["run_id"] = run_id
            await _save(pending)
    if status in (200, 204):
        logger.info("claude-fix started: %s %s (run %s)", repo["name"], code, run_id)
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


async def _dispatch(repo: dict, inputs: dict[str, str]) -> tuple[int | None, int | None]:
    """(HTTP status, the id of the run it started). GitHub answers 200 with
    the run's id when asked for it (return_run_details); a server that does
    not know the option answers 204 and the run is then found by its time."""
    target = f"{API}/repos/{repo['name']}/actions/workflows/{WORKFLOW}/dispatches"
    body = {"ref": repo.get("branch") or "main", "inputs": inputs, "return_run_details": True}
    try:
        async with aiohttp.ClientSession(timeout=_TIMEOUT) as session, \
                session.post(target, json=body, headers=_headers()) as resp:
            if resp.status not in (200, 204):
                logger.warning("claude-fix dispatch to %s: HTTP %s", repo["name"], resp.status)
                return resp.status, None
            run_id = None
            if resp.status == 200:
                # GitHub has accepted the start: a body that breaks off or is
                # not JSON costs the id, not the job — its run is found by time.
                try:
                    details = await resp.json(content_type=None)
                except (aiohttp.ClientError, TimeoutError, ValueError) as e:
                    logger.warning("claude-fix dispatch to %s: started, the run's id unread: %s",
                                   repo["name"], err_text(e))
                    details = None
                run_id = details.get("workflow_run_id") if isinstance(details, dict) else None
            return resp.status, run_id if isinstance(run_id, int) and not isinstance(run_id, bool) else None
    except (aiohttp.ClientError, TimeoutError) as e:
        logger.warning("claude-fix dispatch to %s failed: %s", repo["name"], err_text(e))
        return None, None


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


_NO_RIGHT = frozenset({403, 404})     # GitHub's two answers to a token without «Pull requests: write»


def _again(status: int | None) -> bool:
    """GitHub did not answer the question: silence, its own failure or «not so fast»."""
    return status is None or status >= 500 or status == 429


def _pr_ready(label: str, title: str, pr: dict) -> tuple[str, InlineKeyboardMarkup]:
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text=t("🔗 PR #{n}").format(n=pr.get("number")), url=str(pr.get("html_url")))]])
    return (t("🤖 Claude подготовил правку для {label}: {title}.\nОна ждёт тебя в PR — проверь и слей, "
              "если всё верно; после выкладки нажми «🔄 Проверить снова» в «🔎 Поиск и ИИ».").format(
                label=label, title=title), kb)


def _pr_by_hand(job: dict, branch: str, base: str, status: int | None) -> tuple[str, InlineKeyboardMarkup]:
    """The change is on its branch and the PR is the owner's to open: why the
    bot did not — the token's right only when GitHub said so."""
    repo, label = job["repo"], esc(site_label(job["url"]))
    title = esc(seo_fixes.fix(job["code"]).title)
    compare = f"https://github.com/{repo}/compare/{base}...{branch}?expand=1"
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t("🔗 Открыть PR"), url=compare)]])
    if status in _NO_RIGHT:
        return (t("🤖 Claude подготовил правку для {label}: {title}. Открыть PR сам я не смог — токену бота нужно "
                  "право Pull requests: write; правка лежит в ветке, PR открывается по кнопке.").format(
                    label=label, title=title), kb)
    why = (t("GitHub не отвечает") if _again(status)
           else t("GitHub не принял запрос (HTTP {status})").format(status=status))
    return (t("🤖 Claude подготовил правку для {label}: {title}. Открыть PR сам я не смог — {why}; "
              "правка лежит в ветке, PR открывается по кнопке.").format(label=label, title=title, why=why), kb)


async def _open_pr(session: aiohttp.ClientSession, job: dict, run: dict, branch: str,
                   base: str) -> tuple[str, InlineKeyboardMarkup | None] | None:
    """The message about the PR, or None — GitHub did not answer, ask again
    at the next watch (the caller stops asking after GIVE_UP_AFTER).
    A 422 is most often «a pull request already exists»: the answer to an
    earlier POST was lost on the way, or the owner opened it by the link —
    that PR is found by its branch and linked, never announced as a failure."""
    repo, label = job["repo"], esc(site_label(job["url"]))
    title = esc(seo_fixes.fix(job["code"]).title)
    _, commit = await _call(session, "GET", f"/repos/{repo}/commits/{branch}")
    message = str(((commit or {}).get("commit") or {}).get("message") or "") if isinstance(commit, dict) else ""
    pr_title, body = _pr_text(message, job, str(run.get("html_url") or ""))
    status, pr = await _call(session, "POST", f"/repos/{repo}/pulls",
                             json_body={"title": pr_title, "head": branch, "base": base, "body": body})
    if status == 201 and isinstance(pr, dict):
        return _pr_ready(label, title, pr)
    if _again(status):
        return None
    if status == 422:
        found, pulls = await _call(session, "GET", f"/repos/{repo}/pulls",
                                   head=f"{repo.split('/')[0]}:{branch}", state="all", per_page="1")
        if _again(found):
            return None
        if found == 200 and isinstance(pulls, list) and pulls and isinstance(pulls[0], dict):
            return _pr_ready(label, title, pulls[0])
    return _pr_by_hand(job, branch, base, status)


async def _run_of(session: aiohttp.ClientSession, job: dict, since: datetime,
                  taken: frozenset[int]) -> dict | None:
    """The job's run; {} — GitHub has none; None — GitHub did not say.

    A job that knows its run asks for exactly that one. A job without the id
    (GitHub answered the start with 204, or it was started by 3.24.0) takes
    the first run after its tap that no other pending job has named — and
    names it: watch() keeps job["run_id"], so the choice does not move when
    the other job is done and gone."""
    repo = job["repo"]
    if job.get("run_id") is not None:
        status, run = await _call(session, "GET", f"/repos/{repo}/actions/runs/{job['run_id']}")
        if status == 404:
            return {}
        return run if status == 200 and isinstance(run, dict) else None
    status, runs = await _call(session, "GET", f"/repos/{repo}/actions/workflows/{WORKFLOW}/runs",
                               event="workflow_dispatch", per_page="10")
    if status is None or not isinstance(runs, dict):
        return None
    mine = [r for r in _after(runs.get("workflow_runs"), since)
            if isinstance(r.get("id"), int) and r["id"] not in taken]
    if not mine:
        return {}
    run = min(mine, key=lambda r: str(r.get("created_at")))
    job["run_id"] = run["id"]
    return run


def _unknown(job: dict, label: str, title: str) -> tuple[str, InlineKeyboardMarkup]:
    """GIVE_UP_AFTER has passed and GitHub still does not say what became of
    the job: it is closed as unknown, never left pending for good. The link
    is the job's run when GitHub named one, otherwise the workflow's runs."""
    repo, run_id = job["repo"], job.get("run_id")
    if run_id is not None:
        text, url = t("🔗 Запуск на GitHub"), f"https://github.com/{repo}/actions/runs/{run_id}"
    else:
        text, url = t("🔗 Запуски на GitHub"), f"https://github.com/{repo}/actions/workflows/{WORKFLOW}"
    return (t("⚠️ Не знаю, чем закончилась починка {label} ({title}): GitHub больше часа не говорит мне, что с "
              "запуском. Дальше не жду — что вышло, смотри по ссылке.").format(label=label, title=title),
            InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=text, url=url)]]))


async def _outcome(session: aiohttp.ClientSession, job: dict, now: datetime,
                   taken: frozenset[int] = frozenset()) -> tuple[str, InlineKeyboardMarkup | None] | None:
    """The message for a finished job, or None while it is still going.
    taken — the runs other pending jobs have named as theirs.
    Past GIVE_UP_AFTER no path answers None: an answer GitHub does not give
    (the run's state, the branch, the PR) closes the job with what is known."""
    since = parse_iso_utc(job.get("at") or "") or now
    label, repo, code = esc(site_label(job["url"])), job["repo"], job["code"]
    title = esc(seo_fixes.fix(code).title)
    late = now - since > GIVE_UP_AFTER
    run = await _run_of(session, job, since, taken)
    if run is None:
        return _unknown(job, label, title) if late else None
    if not run:
        if now - since > NO_RUN_AFTER:
            return (t("⚠️ Claude не начал чинить {label}: рабочий процесс в {repo} не запустился.").format(
                label=label, repo=esc(repo)), None)
        return None
    link = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text=t("🔗 Запуск на GitHub"), url=str(run.get("html_url")))]])
    if run.get("status") != "completed":
        if late:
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
        return _unknown(job, label, title) if late else None
    base = str(run.get("head_branch") or "main")
    said = await _open_pr(session, job, run, branch, base)
    if said is None and late:
        return _pr_by_hand(job, branch, base, None)
    return said


def _pack(text: str, kb: InlineKeyboardMarkup | None) -> dict:
    """A finished job's message as the pending state keeps it: the text and
    its one link button."""
    button = kb.inline_keyboard[0][0] if kb is not None and kb.inline_keyboard else None
    return {"text": text, "button": [button.text, button.url] if button is not None and button.url else None}


def _unpack(say: dict) -> tuple[str, InlineKeyboardMarkup | None]:
    button = say.get("button")
    if not (isinstance(button, list) and len(button) == 2):
        return str(say.get("text") or ""), None
    return str(say.get("text") or ""), InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text=str(button[0]), url=str(button[1]))]])


async def _keep(key: str, at: str | None, **fields):
    """What the watcher learnt about a job, into the stored job: its run
    (run_id), so the next watch asks for the same one, and its finished
    message (say), so a notifier that does not take it now (a paused site)
    gets the same words later and no second PR."""
    async with _lock:
        pending = await _pending()
        if key in pending and pending[key].get("at") == at:
            pending[key].update(fields)
            await _save(pending)


async def watch():
    """Every few minutes while something is pending: tell how each job ended.
    A job leaves the list only when the notifier took its message (sent,
    queued or kept for a retry)."""
    pending = await _pending()
    if not pending:
        return
    now = datetime.now(UTC)
    done = {}
    async with aiohttp.ClientSession(timeout=_TIMEOUT) as session:
        for key, job in pending.items():
            try:
                say = job.get("say") if isinstance(job.get("say"), dict) else None
                if say is None:
                    if not github.available():   # a kept message needs no GitHub, an unfinished job does
                        continue
                    taken = frozenset(j["run_id"] for k, j in pending.items()
                                      if k != key and j.get("run_id") is not None)
                    named = job.get("run_id")
                    outcome = await _outcome(session, job, now, taken)
                    if job.get("run_id") != named:
                        await _keep(key, job.get("at"), run_id=job["run_id"])
                    if outcome is None:
                        continue
                    say = _pack(*outcome)
                    await _keep(key, job.get("at"), say=say)
                text, kb = _unpack(say)
                if await notifier.send(text, reply_markup=kb, site_id=job.get("site_id")):
                    done[key] = job.get("at")
            except Exception:
                logger.exception("claude-fix watch failed for %s", key)
    if done:
        async with _lock:
            fresh = await _pending()   # a tap may have added a job meanwhile
            await _save({k: v for k, v in fresh.items() if not (k in done and v.get("at") == done[k])})
