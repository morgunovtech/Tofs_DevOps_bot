# CLAUDE.md — TofsDevOps

General rules (branches and PRs, worktrees, no twins, repos in `~`, secrets) live in `~/CLAUDE.md`; the principles shared with the owner's other bots are in `~/BOT_PRINCIPLES.md` and summarised in `docs/DEVELOPMENT.md`. This file holds only what is specific to this repository.

## What it is

A Telegram bot that watches the owner's sites (uptime, SSL, DNS, mail, links, SEO/GEO and AI-crawler visibility), heals what it can on Cloudflare Pages and Docker, and stays silent while everything is fine. The bot speaks Russian or English to its owner — the owner's Telegram language at the first `/start` unless `BOT_LANG` fixes it (`utils/i18n.py`, `locales/en/`); the visitor-facing status page has its own switch (`STATUS_PAGE_LANG`). Python 3.12–3.14, aiogram 3, aiohttp, APScheduler, SQLite.

## Commands

```bash
python -m venv .venv && . .venv/bin/activate
pip install --require-hashes --no-deps -r requirements-dev.txt   # the dev tools, a hashed lock too
pip install --require-hashes --no-deps -r requirements.txt   # exactly what the image gets
ruff check .
pytest -q                                   # no network: tests/conftest.py closes sockets
pip-audit -r requirements.txt --strict
```

Changing a pin: edit `requirements.in` (the bot) or `requirements-dev.in` (the dev tools), regenerate its hashed lock (`docs/DEVELOPMENT.md`, «Зависимости»); `test_the_lock_is_compiled_from_requirements_in` and `test_the_dev_tools_lock_is_compiled_from_requirements_dev_in` fail otherwise.

## Deploy

- `main` is production: Railway redeploys from it (template `tofsdevops`, volume at `/app/data`, one required variable `TELEGRAM_BOT_TOKEN`); a green `main` also publishes `ghcr.io/morgunovtech/tofs_devops_bot` (`:latest`, `:sha-…`, amd64 + arm64).
- Dependabot's weekly PRs auto-merge patch and minor Python updates and a new build of the same base image (only the digest in `FROM` changes) after every «lint · test · audit» check and the «secrets» scan; a new Python (the image tag changes), Actions and majors wait for the owner.
- Live check: `https://devops-bot-production.up.railway.app/health` → `{"status": "ok", "version": "x.y.z"}` — the version is the one in `pyproject.toml` of the deployed commit.
- Releases: `CHANGELOG.md` entry `## x.y.z — YYYY-MM-DD` + `version` in `pyproject.toml` (+ the `TofsDevOps/x.y` User-Agent in `utils/urls.py` for a major) in the PR; the annotated tag `vX.Y.Z` on the squash commit and the GitHub Release with English notes after the merge.
- The tail of a release is one command from the committed branch: `land --title "x.y.z: …" --body-file <pr.md> --notes <release-notes.md>` (`~/.local/bin/land`, the owner's tool shared with SocialTracker and the site; `land --help`, `--dry-run` prints the steps). It runs the commands above — ruff, pytest, both pip-audits — in a venv built from the two locks the way CI installs them (the image builds stay CI's), pushes, opens the PR and waits for the three required checks in one blocking call — CI takes six to seven minutes, so run it in the background and wait for it to exit; never poll CI by hand (`gh pr checks`, `gh run …`, `sleep` loops). A red check comes back with its name and the tail of its log. Then it waits for CodeRabbit and SonarCloud (up to 20 min), stops on an unresolved CodeRabbit thread or a failed quality gate, and squash-merges the checked head itself — no auto-merge. After the merge it pulls `main`, removes the branch and its worktree (`--keep-worktree` when the session lives in it), puts the tag after checking that the number is still free on origin, creates the Release from `--notes`, and proves the deploy: Railway's deployment of the merged commit reaches `success` (Railway reports it to GitHub) and `/health` answers `{"status": "ok", "version": …}`. A PR without a new CHANGELOG entry goes the same way and gets no tag; a rerun of `land` from the branch reuses the open PR or creates it; after a failure past the push, `land --pr <N>` picks up from the wait, and a rerun accepts a tag that already points at the squash commit and goes on to the Release.

## Conventions

- Layout: `monitors/` (checkers) · `services/` (notifier, humanize; Cloudflare: actions, `cf_audit` — the account's audit log, `published` — published but unwatched; `outside` — servers closed from the internet; `todo` — the owner's answers in «📋 Дела»; Docker, screenshots; Search Console, Yandex, Bing, CrUX — visitor speed; GitHub: weekly hygiene, `updates` — dependency watch, `lag` — merged but not deployed; `causes` — why a short outage; hosting, `index_status`, railway, `seo_fixes`, `search_closed` — a site closed from search on purpose) · `reports/` (scheduler, digests) · `web/` (webhooks, status page) · `handlers/` (chat) · `db/` · `utils/` (`net.py`, `urls.py`, `text.py`, `clock.py`, `geo.py`, `i18n.py`, `parse.py`, `validate.py`; secret masking in logs is `botkit.redact`, from the `morgunov-botkit` package).
- User-facing text is Russian in the code and doubles as the lookup key; English lives in `locales/en/` (`BOT_LANG`, `utils/i18n.py`). Wrap a new string in `t()` (`.format()` for placeholders, `plural()` and `fmt_duration()` from `utils.i18n`), add the English entry, and extend `tests/test_i18n.py` so the screen renders with `BOT_LANG=en` — it fails on the first Cyrillic letter. Module-level constants stay Russian and are translated where shown. The status page keeps its own `STATUS_PAGE_LANG`.
- Every proactive message goes through `services/notifier.py`, which hands it to `botkit.delivery` (retries, the queue, the digest, the noise count — shared with SocialTracker: change them there; this repo keeps the rules of silence and `db/letters.py`, the storage) (CRITICAL rings, NORMAL waits for quiet hours and mute, DIGEST waits only for mute); alert words come from `services/humanize.py` with tests. Icons: 🔴 act now, 🟠 act later, ⚠️ could not check — one dictionary.
- Untrusted text (page titles, names) is escaped with `esc`/`esc_attr`; links are never clickable unless the bot built them; query strings are never shown.
- `.env.example` documents every variable with its default, and `cp .env.example .env` must change nothing but the token (`tests/test_docs.py`). The chat wins over `.env` for anything the owner changes more than once a year.
- Docs name screens and buttons exactly as the code does; `tests/test_docs.py` keeps README.md, README.ru.md and `docs/*.md` honest (links, stale screen names, token-shaped strings). `docs/FEATURES.md` is the Russian source of truth, `docs/FEATURES.en.md` its translation by meaning; `docs/SETUP.md`, `docs/HOSTING.md` and `docs/WHY.md` have English twins of the same kind (`*.en.md`): change both. The READMEs are short: details of running the bot go to `docs/HOSTING.md`.

## Outside the repo

The README table «What it creates outside the repo» lists the bot at @BotFather, the Railway service and volume with the published template `tofsdevops`, the ghcr.io package, the external watchdog, the integration tokens, the SonarQube Cloud project with its GitHub App, the CodeRabbit GitHub App, the GitHub Sponsors listing and the optional `DS_SYNC_TOKEN` secret of the design-system sync. Keep it current whenever a new bot, key, server or hosted project appears.
