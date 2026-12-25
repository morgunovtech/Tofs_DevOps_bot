# TofsDevOps — website monitoring for people who have never heard of DNS or a 502

> If your site goes down, its certificate is about to expire or search engines **and AI assistants** stop seeing it, the bot writes to you and explains in plain words what to do. It fixes what it can and stays quiet while all is well.

🇷🇺 [По-русски](README.ru.md) · [Why](docs/WHY.en.md) · [Everything it does](docs/FEATURES.en.md) · [Setup click by click](docs/SETUP.en.md) · [Running it: updates, rollback, own server](docs/HOSTING.en.md)

A Telegram bot that answers one question, «does anything need me?», on its main screen. Behind it are five sections: **🌐 Sites**, **🤖 Bots** (and scheduled jobs), **🖥 Machines**, **💾 Copies** (backups) and **📅 Deadlines** (payments, domains, certificates, tokens). What waits for you is one list, **📋 To do**. Every alert says what happened, what it means for visitors and what to do, with a button per step, written for your hosting (Cloudflare, Vercel, Netlify, GitHub Pages or a plain server). «🏠 Home» and «📖 How I work» are in Telegram's ☰ menu.

<p align="center">
  <img src="docs/images/home.png" width="31%" alt="Main screen: what needs you first, then a line per section — sites, bots, machines, backups, dates">
  <img src="docs/images/alert.png" width="31%" alt="A problem card: what happened, what it means, what it usually is, what to do — with buttons">
  <img src="docs/images/machine.png" width="31%" alt="A server's card: does it work, is it closed from the internet, is it backed up, what ends and when">
</p>

The sites and numbers in the pictures are made up.

**Speaks Russian or English.** The language comes from your Telegram at the first `/start`: Russian stays Russian, any other becomes English. `BOT_LANG=ru` or `BOT_LANG=en` sets it beforehand, «⚙️ Settings → 🛠 Fine settings» changes it later. The status page your visitors see has its own switch (`STATUS_PAGE_LANG=en`). The screenshots show the Russian bot.

## What you get

- **An alert when your site is down.** A check every 5 minutes, a second opinion from outside before waking you, and optionally a check from your audience's countries.
- **Certificate, domain, DNS, mail.** Renewal that silently broke, a domain about to expire, changed nameservers, missing SPF / DKIM / DMARC with the record to paste.
- **Search and AI visibility.** noindex, robots.txt, pages that are empty without JavaScript, AI crawlers turned away; the index itself through Google Search Console, Yandex.Webmaster and Bing Webmaster.
- **What breaks deep inside.** Inner pages answering 500, broken links, `/.git` or `/.env` open to anyone, missing protective headers.
- **Your Cloudflare account.** A ringing alert about a deleted DNS record, a new API token or a login from a new address, and a list of what is published but not watched.
- **Fixes what it can.** Rebuilds a fallen Cloudflare Pages site, purges the cache in one tap, restarts containers on your own server.
- **Everything around the site.** API, port and ping checks, scheduled jobs that went silent, backups, server payments, real visitors' speed, GitHub hygiene.
- **Respects your attention.** 🔴 act now (rings), 🟠 act but not today (silent); what is fine is never an alarm. A morning message only when something new needs you, one short report on Sundays, quiet hours when you set them.
- **Helpers and a public status page**, a weekly copy of the database and restore right from the chat.

How each of these works, with every threshold and limit: [docs/FEATURES.en.md](docs/FEATURES.en.md).

## Good to know before you start

- **It needs a computer that runs around the clock**, your own or a paid one at a hosting. The bot itself is free.
- **An alert takes minutes, not seconds.** Sites are checked every 5 minutes, and a failure is checked again before the bot wakes you.
- **It cannot write when its own machine is off.** A free outside check, such as healthchecks.io, tells you about that; the bot helps you connect it.
- **It repairs only what you connect**: a Cloudflare Pages rebuild and cache, containers on your own server. For the rest it gives you the steps.

**What was checked** on 2026-12-25 with version 4.2.0, installed from this README into a clean container, with a stand-in for Telegram and made-up data: the first site, an alert on error 500 and the all-clear, a restart without losing data, and restoring a copy into an empty installation. Not tested in that check: the real Telegram and the Railway button.

## Install — two ways

Either way, first create a bot at [@BotFather](https://t.me/BotFather) and copy the token. Never done it? [Setup click by click](docs/SETUP.en.md) shows every step.

### Free: your own server with Docker

Any machine that runs around the clock will do: a VPS, a home server, a NAS, a Raspberry Pi. A ready image for amd64 and arm64 is published after every change that passed the tests.

**One command**, when Docker is already installed:

```bash
curl -fsSL https://raw.githubusercontent.com/morgunovtech/Tofs_DevOps_bot/main/scripts/install.sh | sh
```

It asks for the token, writes the two files below into `~/tofs-devops` and starts the bot; run it again to update. Read it first if you like: [scripts/install.sh](scripts/install.sh).

**Or by hand.** Make a folder with two files. `.env` — one line:

```
TELEGRAM_BOT_TOKEN=token-from-BotFather
```

`docker-compose.yml`:

```yaml
services:
  bot:
    image: ghcr.io/morgunovtech/tofs_devops_bot:latest
    restart: always
    init: true
    stop_grace_period: 20s
    env_file: .env
    volumes:
      - bot_data:/app/data
    sysctls:
      - net.ipv4.ping_group_range=10001 10001   # ping:// monitors
volumes:
  bot_data:
```

Run `docker compose up -d` and send `/start` in a private chat with the bot: the first `/start` becomes the owner and adds the first site right in the chat. To pin the seat, add `TELEGRAM_ADMIN_USER_ID=<your id>` to `.env` (see [Security](#security)).

A server in Russia needs a proxy to reach Telegram (`TELEGRAM_PROXY`). That, the other settings, the time zone, building from source and your own Bot API server are in [docs/HOSTING.en.md](docs/HOSTING.en.md).

#### Public address on your own server

Links for scheduled jobs and the status page need an address reachable over HTTPS: a reverse proxy with TLS in front of port 8080, and `PUBLIC_BASE_URL` in `.env`. Never publish the port itself. Step by step: [docs/HOSTING.en.md](docs/HOSTING.en.md#public-address-on-your-own-server).

### Easier: Railway in one click — 5 minutes

[![Deploy on Railway](https://railway.com/button.svg)](https://railway.com/deploy/tofsdevops?referralCode=7hTMqE)

The button carries my Railway referral code: Railway shares with me a part of what it bills an account created through it; your price stays the same. The same template without the code: <https://railway.com/deploy/tofsdevops>.

1. Press **Deploy on Railway**, then **Configure** (the Deploy button stays grey until you do) and paste the token, the only field. The database volume and the public domain are already in the template.
2. Send `/start` in a private chat with the bot. It takes you through the first site, a test alert and the external watchdog; «⚙️ Settings → 🔌 Connections» covers the rest.

**What it costs.** For the first 30 days Railway gives $5 and asks for no card. After that the account drops to the Free plan with $1 a month, and the bot needs about $2: without the Hobby plan it stops and nobody is told, and 30 days later Railway deletes the database volume. Hobby is $5 a month and includes $5 of usage, enough for the bot. Paying needs a card; Russian cards are not accepted abroad. The bot reminds you after the first site and around day 25. Railway's terms: [its docs](https://docs.railway.com/pricing/free-trial).

Prefer your own fork? The variables and the port: [docs/HOSTING.en.md](docs/HOSTING.en.md#your-own-fork-on-railway).

### Rolling back a version

Every image is also published as `:sha-<7 chars>`, and the bot copies its database before a version changes the schema, so you can go back. An old version refuses to start on a newer database. The steps for Docker and Railway, and how updates arrive: [docs/HOSTING.en.md](docs/HOSTING.en.md#rolling-back-a-version).

## Security

- **Who owns the bot.** Set `TELEGRAM_ADMIN_USER_ID` (your numeric id; @userinfobot shows it) before the first start, and only this person owns the bot. Without it the seat goes to the first `/start` in a private chat. [Someone else took it?](docs/HOSTING.en.md#who-owns-the-bot)
- **The database copy.** On Sundays the bot sends a copy to the owner's private chat, never to a group, without connection tokens, secrets, API-check headers and bodies and visitors' IPs; «⚙️ Settings → 💾 Database copy» switches it off. The nightly copies in `data/backups/` are complete and stay on the server (mode 0600): keep the volume like a password store.
- **docker.sock is root on the host.** Mount it only on a machine where everything is yours. With it the bot restarts the containers listed in `AUTORESTART_CONTAINERS` and, only with `AUTO_CLEANUP=1` (off by default), removes dangling images and build cache unused for a day on the whole host; stopped containers and tagged images are never touched. A filtered socket instead: [«Your own server: access to Docker»](docs/SETUP.en.md#your-own-server-access-to-docker-optional).
- **Updates.** The Railway template and `:latest` follow `main`; [what merges by itself and what waits for a human](docs/HOSTING.en.md#updates).

Reporting a vulnerability, and how keys and logs are treated: [SECURITY.md](SECURITY.md).

## What leaves your server

Addresses of your sites go to a few free public services. Most lines can be switched off (the last column says how); the domain registry and the host's DNS resolver cannot. Internal addresses — 10.x, 192.168.x, 127.x, CGNAT, `.local`, `.lan`, `.home`, `.internal`, `.corp`, single-label names, and a public-looking name that resolves to an internal address on the bot's host — never go to any of them (`utils/net.py`, `is_private_target`): such a site gets no second opinion, no picture, no CrUX data and no registration date.

| Where | What | When | Off |
|---|---|---|---|
| check-host.net | the address of a site that stopped answering (never one with a query, a password or a key-shaped path segment such as `/bot123…:AAF…/`; only GET/HEAD monitors without headers of their own; `tcp://host:port` and `ping://host` as they are); port 25 of your MX hosts; with `AUDIENCE_COUNTRIES` set or countries picked in the chat, the origin of every site every 30 minutes; with `REGION_SPEED=1` the origin (`scheme://host/`) of every site | once per incident, when the fail threshold is reached; mail hourly; the timing every 6 h | `SECOND_OPINION=0` or «⚙️ Settings → 🔌 Connections → 🌐 Second point» (the chat wins); the timing is off by default |
| the screenshot service — `SCREENSHOT_TEMPLATE`, microlink.io by default | the URL of the page | the card picture: daily, 70 min before the morning digest, and 2 min after a start — only while the bot has a public address (`PUBLIC_BASE_URL` or Railway); «📸 How the site looks» whenever you press it | `SCREENSHOT_TEMPLATE=off` |
| Google Chrome UX Report | the origin of every site | daily, only with a key | «🗑 Disconnect» in «⚡ Speed for Chrome visitors» |
| data.iana.org, the zone's RDAP registry, rdap.org (when the IANA list could not be fetched or the zone's registry did not answer), whois.tcinet.ru:43 for .ru/.su/.рф | the registrable domain of every site | daily | no switch |
| api.osv.dev | the names and versions of every installed Python package | Sundays | `DEPENDENCY_WATCH=0` |
| api.github.com (the bot's token when there is one) | the repository slug: the newest `main` commit and its statuses, the open PRs | hourly and on Sundays, only with `GITHUB_REPOSITORY` (Railway and GitHub Actions set it) | `DEPENDENCY_WATCH=0`, or leave `GITHUB_REPOSITORY` empty on your own server |
| api.github.com (the bot's token when there is one) | the address of your payments file — `owner/repo` and the path; the file is read, nothing is written | hourly and on «🔄 Read again», only when a file is set («📄 List from GitHub» or `BILLING_REGISTER`) | «🗑 Disconnect» on that screen, or never set a file |
| api.github.com (the bot's token) | on «🤖 Fix with Claude»: the site's address and the bot's own words about the finding (code, headline, what the audit saw, the steps; a page's path percent-encoded, never text from the page) as inputs of `claude-fix.yml` in the site's repository; then the run, its branch and the PR the bot opens. Claude Code runs on GitHub with that repository's own key | only when you press it; the watch every 3 min, at most an hour per tap | don't press it; take Actions write off the token |
| GitHub GraphQL, Google Search Console, Yandex.Webmaster, Bing Webmaster, Cloudflare | your repositories (two paginated queries, Sundays); the sites of the property; the deploy hook and the cache purge, the account's audit log (every 15 min), the Pages projects and deployments (when a site goes down), the zone's DNS records, the Worker routes and scripts, the repositories' `homepage` and latest release, the newest commit in the Worker's folder (daily — «merged but not deployed») | only when connected | disconnect in «🔌 Connections» |
| the external watchdog (`SELF_HEARTBEAT_URL`, e.g. healthchecks.io) | an empty GET | every 5 min, while the checks run and Telegram answers | remove the link |
| Telegram (or your `TELEGRAM_API_URL` server) | every message; the pictures; the Sunday copy of the database | | the copy: «💾 Database copy» |
| your sites, and every link on their home pages | the bot's address and User-Agent (`… TofsDevOps/3.0`); the home page asked again with the GPTBot, ClaudeBot and PerplexityBot signatures; probes of `/.git/HEAD`, `/.env` and `/__devopsbot-404-probe` | every check; the signatures and the 404 probe daily; `.git`/`.env` every 6 h; the links every 6 h | `LINKS_CHECK_INTERVAL_HOURS=0` stops the crawl |
| s.morgunov.tech (the fonts of the status page) | nothing from the bot; a status-page visitor's browser fetches the fonts there, so the host sees the visitor's IP and User-Agent | when someone opens `/status` | keep the status page off (`STATUS_PAGE=0`, the default) |
| 1.1.1.1, 8.8.8.8, 9.9.9.9 and the IPv6 addresses of the first two (Cloudflare, Google, Quad9) | nothing about your sites: a TCP connect on :443, plus a DNS lookup of `one.one.one.one`, `dns.google` and `dns.quad9.net` at the host's resolver | when a site gives no answer at all and no other site has answered in the last 2 min; then every minute until the network is back; once 2 min after a start | `NET_CANARIES=` (empty), or your own list there |
| the host's DNS resolver | the names of your hosts, NS and MX of your domains, `_dmarc` and the DKIM selectors of known mail providers | hourly | — |

## Where to keep the database

In a Docker volume on a local disk, never on a network share (NFS, SMB). Copy `data/backups/`, not the live `bot.db`. Btrfs, Raspberry Pi, a NAS and moving to another server: [docs/HOSTING.en.md](docs/HOSTING.en.md#where-to-keep-the-database).

## What it creates outside the repo

Without this list the project cannot be removed completely.

| Resource | Where | How to remove |
|---|---|---|
| The bot; the About and description of the author's own instance, @mrgdvpbot: [docs/bot-profile.json](docs/bot-profile.json) (English, Russian for a Russian Telegram) | [@BotFather](https://t.me/BotFather) | `/deletebot` |
| The Railway service with its `/app/data` volume; the template `tofsdevops`, published in Railway's marketplace (the Deploy button carries the referral code) | railway.com | Settings → Delete service, the volume goes with it; the template: Workspace → Templates → TofsDevOps |
| The image `ghcr.io/morgunovtech/tofs_devops_bot` | GitHub → Packages | delete the package |
| The external watchdog check (`SELF_HEARTBEAT_URL`) | healthchecks.io, or a heartbeat job of another bot | delete the check or the job |
| Integration tokens: Google Search Console, Yandex.Webmaster (`YANDEX_WEBMASTER_TOKEN`), Bing Webmaster (`BING_WEBMASTER_KEY`), Cloudflare (`CLOUDFLARE_API_TOKEN`), the CrUX key, a GitHub token; [the rights each one needs](docs/HOSTING.en.md#rights-of-the-tokens) | the consoles of those services | revoke each token; «🔌 Connections» disconnects them in the bot |
| Deploy hooks (`DEPLOY_HOOKS`) | Cloudflare Pages | delete the hook |
| The SonarQube Cloud project `morgunovtech_Tofs_DevOps_bot`, its GitHub App (the «SonarCloud Code Analysis» check) and the repository secret `SONAR_TOKEN` CI uses | sonarcloud.io; GitHub → Settings → Applications; repo → Settings → Secrets | delete the project; uninstall the app; revoke the token (sonarcloud.io → My Account → Security) and delete the secret |
| The CodeRabbit GitHub App, which reviews pull requests (a release waits for it and stops on an unresolved thread); no key or secret in the repository | GitHub → Settings → Applications; app.coderabbit.ai | uninstall the app, or take the repository out of its access |
| The GitHub Sponsors listing behind the «Sponsor» button (`.github/FUNDING.yml`) | github.com/sponsors/morgunovtech | unpublish the listing; delete the file |
| The optional secret `DS_SYNC_TOKEN` (a fine-grained PAT: contents and pull requests write) for the weekly design-system sync PR | GitHub → Settings → Secrets | delete the secret; without it the workflow needs «Allow GitHub Actions to create and approve pull requests» |
| In each site repository with «🤖 Fix with Claude»: `.github/workflows/claude-fix.yml` (a caller of morgunovtech/ci), the secret `ANTHROPIC_API_KEY`, the branches `claude-fix/…`; the GitHub token's Actions and Pull requests write | the site's repository; console.anthropic.com | delete the workflow and the secret, revoke the key in the Anthropic console, delete leftover branches; take the two rights off the token |

## Further reading

- The guides are linked at the top. Running the tests: [docs/FEATURES.en.md, «Development»](docs/FEATURES.en.md#development); the architecture is in the same file.
- [CHANGELOG.md](CHANGELOG.md) — what changed in each version (RU); English notes are on the [Releases](https://github.com/morgunovtech/Tofs_DevOps_bot/releases) page.
- [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [CLAUDE.md](CLAUDE.md).

## Status

Personal project, shared as-is: Python 3.12–3.14 (the upper bound comes from the locked pydantic-core, which has no Python 3.15 wheels yet, see `pyproject.toml`), aiogram 3, aiohttp, APScheduler, SQLite. Named after Tofs — an Irish Terrier who takes uptime personally. [MIT](LICENSE) © Semyon Morgunov.

---
Built by [Semyon Morgunov](https://s.morgunov.tech) with Claude Code as pair programmer.
