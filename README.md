# TofsDevOps — website monitoring for people who have never heard of DNS or a 502

> If your site goes down, its certificate is about to expire or search engines **and AI assistants** stop seeing it, the bot tells you first and explains in plain words what to do. It fixes what it can and stays quiet while all is well.

🇷🇺 [По-русски](README.ru.md) · [Everything it does](docs/FEATURES.en.md) · [Why (RU)](docs/WHY.md) · [Setup click by click (RU)](docs/SETUP.md)

**Speaks Russian or English.** The bot takes the language from your Telegram at the first `/start`: Russian stays Russian, any other becomes English — every screen, alert and report. `BOT_LANG=ru` or `BOT_LANG=en` fixes it beforehand, and «⚙️ Настройки → 🛠 Тонкие настройки» changes it at any time. What your visitors see — the status page and its badges — has its own switch (`STATUS_PAGE_LANG=en`). An English bot starts on UTC instead of Moscow time unless `TIMEZONE` says otherwise. The screenshots below show the Russian bot; the English one says the same with **🏠 Home**, **📋 To do**, **📖 How I work**.

The main screen answers «does anything need me?» and leads to five sections: **🌐 Сайты** (sites), **🤖 Боты** (bots and scheduled tasks), **🖥 Машины** (servers and computers), **💾 Копии** (backups), **📅 Сроки** (payments, domains, certificates, tokens). What waits for you is one list, **📋 Дела**. While all is well the bot is silent, and you can look at anything in detail whenever you like. There is no row of buttons under the input field: «🏠 Главная» and «📖 Как я работаю» are in Telegram's ☰ menu, and «🏠 Главная» is under every message the bot sends by itself. Every alert says what happened, what it means for visitors and what to do — with a button per step, written for your hosting (Cloudflare, Vercel, Netlify, GitHub Pages or a plain server).

<p align="center">
  <img src="docs/images/home.png" width="31%" alt="Main screen: what needs you first, then a line per section — sites, bots, machines, backups, dates">
  <img src="docs/images/alert.png" width="31%" alt="A problem card: what happened, what it means, what it usually is, what to do — with buttons">
  <img src="docs/images/machine.png" width="31%" alt="A server's card: does it work, is it closed from the internet, is it backed up, what ends and when">
</p>

The sites and numbers in the pictures are made up.

## What you get

- **Your site is down — you know first.** A check every 5 minutes, anti-flap and a second opinion from outside before waking you, an alert ladder instead of daily nagging, downtime in minutes rather than percent.
- **Does the site open where your visitors are.** A site can answer the bot's server and not open in your audience's country: a blocked address, a hosting or a CDN that country cannot reach. Mark up to five countries in «⚙️ Настройки → 🔌 Подключения → 🌐 Вторая точка → 🌍 Страны аудитории» (or `AUDIENCE_COUNTRIES=ru,kz`), and every 30 minutes the bot asks the check-host.net nodes there to open each site's home page; a 🔴 rings when fewer than half of them could, twice in a row, while the bot itself can. Off until a country is picked. The nodes stand in data centres, so a 🔴 is a fact and silence is not a guarantee.
- **Certificate, domain, DNS.** A warning when the certificate has not been replaced `SSL_RENEW_WARN_DAYS` (10) days before expiry — auto-renewal looks broken; domain expiry reminders, an alert when the NS records change — that is what a hijack looks like.
- **Your Cloudflare account.** A ringing alert when a DNS record or a redirect rule is deleted, DNSSEC, the nameservers or the SSL mode change, an API token is created, or someone logs in from a new address — «✅ Это я» quiets your own address. The list of what changed in a day is on the «🌐 Сайты» page, and an outage alert names the Pages deployment or the change that came right before it. Needs a Cloudflare token: the «🧹 Токен для сброса кэша» step in «⚙️ Настройки → 🔌 Подключения → ☁️ Cloudflare» has a «↗️ Создать токен в Cloudflare» button that opens Cloudflare's form with the eight rights the bot uses already ticked — all read-only except the cache purge.
- **Nothing published goes unwatched.** Once a day the bot compares its list with what is really out there — the zone's DNS records, the Pages domains, the Worker routes and the `homepage` of your GitHub repositories — and on Sunday names what nobody watches, with «➕ Следить». A CNAME to a Pages project, a Worker or a domain that no longer exists rings at once: anyone could take that subdomain over.
- **Broken links and deep 5xx** — the homepage opens while half the pages answer 500 (pages from the sitemap are sampled hourly); a link leads to a dead end (the links are crawled every 6 hours; a 503 or a timeout counts only when it persists for three hours, a bot block never).
- **Search & AI visibility** — noindex, robots.txt, how much text is there without JavaScript, soft-404, sitemap, a refusal to a request signed as GPTBot, ClaudeBot or PerplexityBot, a verification meta tag left as `YOUR_CODE`, dead links in `llms.txt`, a `*.pages.dev` twin open to search engines, and Google choosing another address as the main copy. Each finding is a numbered item with «what it costs you» and steps for your hosting. A site you keep out of search on purpose (a staging copy, a tool that is not ready) takes one button under the alert — «🙈 Закрыт от поиска нарочно» — and its ban stops being a 🔴 until the site opens again. What cannot be seen from outside, the bot says so: Cloudflare recognises the real AI crawlers by their address, so for a site on Cloudflare the bot does not promise «AI can see you» — it shows where to check in the panel.
- **Mail on your domain.** Who receives it (the MX provider), whether port 25 opens from outside (asked of check-host: cloud hosts block it, so a probe from the bot would lie), SPF / DKIM / DMARC — with the exact record to paste when one is missing, so your letters stop landing in spam. Hourly, per site's domain.
- **Basic security from outside.** `/.git/HEAD` or `/.env` open to anyone (🔴), http:// without a redirect to https://, missing protective headers — HSTS, X-Content-Type-Options, frame protection, Referrer-Policy (🟠) — with a ready block for your hosting. Nothing intrusive, every 6 hours.
- **Reports that respect your attention** — a morning message only when something new needs you, one short message on Sundays, quiet hours (off until you set them), «I'm fixing it» silence. One level dictionary everywhere: 🔴 act now (rings), 🟠 act but not today (silent), and what is fine is a caption, never a message. Facts of normal operation do come as messages too: «✅ … снова открывается» (it rings, unless «🔔 Только «сайт лёг»» is on), «⏸ Меня не было», reports of what the bot fixed itself.

### For advanced users

- **API checks** — watch what the site actually does (`POST /api/v1/analyze` must answer with `scoreLabel`): method, headers, body; an API check gets status, phrase and timing only, no SEO noise. When its answer carries a `version`, it is compared with the latest release of the GitHub repository whose homepage is that host — «merged but not deployed» is said once. TCP ports and ping too.
- **Self-healing** — an automatic Cloudflare Pages redeploy through the project's deploy hook when a site goes down (at most once an hour per hook), and a one-tap cache purge; on your own server — only with docker.sock mounted, see [Security](#security) — container restart and optional disk cleanup (`AUTO_CLEANUP=1`: dangling images and build cache unused for a day), with a report of what was already done.
- **Servers, and your own server for the copy** — the port and ping checks of one host, the reports your own servers send to their job's address (a home server's hourly health report, say) and the Railway line sit under «🖥 Машины», a line per server, with a name of your own («VPN», «Домашний сервер»). A site must open from the internet and a server must not: twice a day the bot looks at your servers from outside and says once if a port is open that should not be («👌 Так и должно быть» — if it is meant to be). Every backup, wherever it is made, is in one list, «💾 Копии». Your own server can take a copy of the database without secrets every night from the address in «💾 Копия базы» — the bot says when it stops.
- **Server payments** — a VPS on a hosting without an API is blocked when the monthly charge finds too little on the balance, and from outside that looks like any outage. Write down in the chat («📅 Сроки → 💳 Оплаты») the sum, the next charge date and the panel link: 🟠 7 and 3 days before, 🔴 on the day; once the date has come and every check of that server is down, the alert says «looks like a block for non-payment — check the balance» with the link. The day after the charge, when the server answers, the date moves on by itself. Or keep the whole list as a TOML file in a GitHub repository of your own («💳 Оплаты → 📄 Список из GitHub»): the bot reads it hourly — entries with `remind = true` are reminded like typed ones, the rest are named once, quietly, 3 days before the charge. Any reminder is switched off with «🔕 Не напоминать». The format: [docs/FEATURES.en.md](docs/FEATURES.en.md).
- **Scheduled jobs and other bots** — a dead-man switch: one `curl` line at the end of a cron job, and the bot notices when it goes silent.
- **Google Search Console, Yandex.Webmaster and Bing Webmaster** — whether the site is actually in the index; Bing's index is what ChatGPT and Copilot search; with Search Console, Google's remarks on a page's structured data come as a quiet 🟠 and in the Sunday report.
- **Real visitors' speed** — from Google's Chrome UX Report (one free key, nothing installed on the site): how fast the page appears and how quickly it responds for real Chrome visitors over 28 days, at the 75th percentile; slow by Google's yardstick is a quiet 🟠. Small sites often have no data at Google — the bot says so.
- **GitHub hygiene** in the Sunday digest (read-only token): stale PRs, extra branches, red CI, repositories that vanished.
- **Helpers, status page**, a copy of the database (on Sundays to your private chat, without tokens) and restore right from the chat.

## Install — two ways

Either way, first create a bot at [@BotFather](https://t.me/BotFather) and copy the token.

### Free: your own server with Docker

Any machine that runs around the clock will do: a VPS, a home server, a NAS, a Raspberry Pi. A ready image for amd64 and arm64 is published by itself after every change that passed the tests — nothing to clone or build.

**One command**, when Docker is already installed:

```bash
curl -fsSL https://raw.githubusercontent.com/morgunovtech/Tofs_DevOps_bot/main/scripts/install.sh | sh
```

It asks for the token, writes the two files below into `~/tofs-devops` and starts the bot; run it again to update. Read it first if you like: [scripts/install.sh](scripts/install.sh).

**Or by hand.** Make a folder with two files. `.env` — one line:

```
TELEGRAM_BOT_TOKEN=token-from-BotFather
```

The bot keeps Moscow time (UTC when it speaks English) until you pick yours: «⚙️ Настройки → 🕐 Часовой пояс» or `TIMEZONE=Europe/Berlin` in `.env` — reports and quiet hours follow it.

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

Run `docker compose up -d` and send `/start` in a private chat with the bot — the first `/start` becomes the owner (add `TELEGRAM_ADMIN_USER_ID=<your id>` to `.env` to pin the seat, see [Security](#security)) and adds the first site right in the chat. To update: `docker compose pull && docker compose up -d`; the bot does not tell you that a new image exists, and an update passes silently: the running version and the day it was updated are a line in «⚙️ Настройки». Every other setting is a line in the same `.env` (the full list is in [.env.example](.env.example); the ones changed more often — the check interval, the «slow» threshold, reminders about a down site, the language of the bot and of the status page — are in the chat too, «⚙️ Настройки → 🛠 Тонкие настройки», and a value chosen there wins over `.env`); task links and the status page need a public address — see [Public address on your own server](#public-address-on-your-own-server).

Building from source — your own changes or a fork: `git clone`, `cp .env.example .env`, put your `TELEGRAM_BOT_TOKEN` into `.env`, `APP_COMMIT=$(git rev-parse --short HEAD) docker compose up -d --build`; the repository's `docker-compose.yml` builds the image (the commit is what the «new version did not start» check compares with `main`).

**A server in Russia.** api.telegram.org is often unreachable from there directly, and the bot cannot talk to Telegram. Set a proxy in `.env`: `TELEGRAM_PROXY=socks5://user:password@host:1080` (`socks4://` and `http://host:3128` work too). Only the traffic to Telegram goes through it; the sites are checked directly.

**Your own Bot API server.** `TELEGRAM_API_URL=http://host:8081` sends every call — the token included — to a self-hosted Bot API server instead of api.telegram.org; the bot says so in the log at every start and in «🛠 Тонкие настройки». That server has to be Bot API 10.5 or newer: from aiogram 3.34 the bot reads `getMe` at the start in the format of 10.5 (`BotFullInfo`) and does not start against an older server; api.telegram.org needs nothing.

Every `.env` integration, the architecture and the development loop: [docs/FEATURES.en.md](docs/FEATURES.en.md#quick-start).

#### Public address on your own server

The links for your cron jobs and the status page need the bot's web server to be reachable from the internet over **HTTPS**. The bot itself speaks plain HTTP on port 8080 (`WEBHOOK_PORT`; when it is not set, the `PORT` a hosting platform injects), so put a reverse proxy with TLS in front of it and keep the port closed to everyone else:

1. In `docker-compose.yml` publish the port on this machine only:
   ```yaml
       ports:
         - "127.0.0.1:8080:8080"
   ```
   Not `"8080:8080"`: a port published by Docker bypasses ufw, and the heartbeat secret then travels in clear text.
2. Run a reverse proxy with TLS on the same machine — for example Caddy, which gets the certificate by itself. `/etc/caddy/Caddyfile`:
   ```
   bot.example.com {
       reverse_proxy 127.0.0.1:8080
   }
   ```
   nginx with a certificate or a Cloudflare Tunnel works too.
3. In `.env`: `PUBLIC_BASE_URL=https://bot.example.com`, then `docker compose up -d`.

Without TLS the heartbeat secret (it is in the URL path) and the status page's secret slug travel in clear text. The line for your cron is then `curl -fsS https://bot.example.com/api/heartbeat/<job token>/backup` — the exact one is on the job's card («🔗 Как подключена»).

**The server clock.** The bot lives by the system time. On a home server or a NAS Docker may start before the time is synchronised. The bot notices a clock step and re-arms its schedule by itself, but starting Docker after the sync is safer. On systemd with timesyncd: `sudo systemctl enable systemd-time-wait-sync` and `sudo systemctl edit docker` → in `[Unit]` the line `After=time-sync.target` (with chrony use `chrony-wait.service` instead of time-wait-sync — check your distribution's documentation).

### Easier: Railway in one click — 5 minutes

[![Deploy on Railway](https://railway.com/button.svg)](https://railway.com/deploy/tofsdevops?referralCode=7hTMqE)

The button carries my Railway referral code: Railway shares with me a part of what it bills an account created through it; your price stays the same. The same template without the code: <https://railway.com/deploy/tofsdevops>.

1. Press **Deploy on Railway**, then **Configure** — the Deploy button stays grey until you do — and paste the token, the only field. The volume for the database, the public domain and the rest are already in the template.
2. Send `/start` in a private chat with the bot — the first `/start` becomes the owner and adds the first site right in the chat. The bot then offers a test alert and the external watchdog; «⚙️ Настройки → 🔌 Подключения» covers the rest.

**What it costs.** For the first 30 days Railway gives $5 and asks for no card. After that the account drops to the Free plan with $1 a month, and the bot needs about $2: without the Hobby plan it stops and nobody is told, and 30 days later Railway deletes the database volume. Hobby is $5 a month and includes $5 of usage — enough for the bot. Paying needs a card; Russian cards are not accepted abroad. The bot reminds you itself: after the first site and around day 25. Railway's terms: [its docs](https://docs.railway.com/pricing/free-trial).

Click by click (RU): [docs/SETUP.md](docs/SETUP.md). Prefer your own fork? Railway → **Deploy from GitHub repo** → variables `TELEGRAM_BOT_TOKEN`, `DB_PATH=/app/data/bot.db` and `PORT=8080`, a volume at `/app/data`, Generate Domain on port 8080 and Healthcheck Path `/health` — as in the template; the bot picks the address up itself. The bot listens on `WEBHOOK_PORT`, without it on `PORT`, without both on 8080; Railway sends its deploy healthcheck to `PORT`, so `PORT=8080` keeps the bot, the healthcheck and the domain on one port.

### Rolling back a version

**Updates.** Deployed with the button: Railway notices a new version of the template and offers the update inside your project — accept it and the bot redeploys. Deployed from your own fork: **Sync fork** on GitHub, and Railway redeploys by itself. On your own server run `docker compose pull && docker compose up -d` (or the install command again) — the bot does not announce that a new image exists and does not write that it was updated: the running version and the day of the update are a line in «⚙️ Настройки». If an update moved the digest hours, a threshold or what is on by default while you changed nothing in the chat or in `.env`, the bot says so once («ℹ️ После обновления я работаю иначе») with a button to that setting.

Every image is also published as `:sha-<7 chars>` — the commit it was built from. Before a version changes the database schema the bot copies the database to `data/backups/schema-v<N>-<date>.db` (N is the schema the copy holds; the last 3 are kept). When there is no room for the copy the bot still migrates and says so in Telegram. An old version refuses to start on a newer database and logs «База от более новой версии бота…».

Own server with Docker:
1. `docker compose stop bot`.
2. In `docker-compose.yml` replace `:latest` with the previous tag, e.g. `ghcr.io/morgunovtech/tofs_devops_bot:sha-1a2b3c4` (tags are on the package page on GitHub), and `docker compose up -d`. Building from source: `git checkout <sha> && docker compose up -d --build`.
3. If `docker compose logs bot` shows «База от более новой версии бота», the schema had already changed: `docker compose stop bot`, keep the current database and put back the copy that fits the old version (its schema number is in that log line):
   `docker compose run --rm --no-deps --entrypoint sh bot -c 'cp /app/data/bot.db /app/data/bot.db.before-rollback && cp /app/data/backups/schema-vNNN-DATE.db /app/data/bot.db && rm -f /app/data/bot.db-wal /app/data/bot.db-shm'`, then `docker compose up -d`. Everything the bot wrote after the update is lost.
4. Back to updates: `:latest` again and `docker compose pull && docker compose up -d`.

Railway: roll the deployment back in the Railway panel (Deployments → previous deployment → Redeploy). The copies live on the volume in `/app/data/backups`, reachable through the CLI — `railway volume` (check Railway's volume documentation). Without access to the volume, roll forward only: bring the newer version back.

## Security

- **Who owns the bot.** Set `TELEGRAM_ADMIN_USER_ID` (your numeric id; @userinfobot shows it) before the first start: then only this person owns the bot, whatever the database says. Without it the seat goes to the first `/start` in a private chat with the bot — including one that waited in Telegram's queue while the bot was down. Someone else took it? Set `TELEGRAM_ADMIN_USER_ID` (for a group also `TELEGRAM_ADMIN_CHAT_ID`) and restart: the environment wins over the database. Deleting the database does not help — a fresh one opens the seat to the first `/start` again; a container without a volume for `data/` loses it on every recreate, with the same effect.
- **What the owner gets:** every alert and report, the «🚀 rebuild» and «🧹 purge cache» buttons, container restarts (with the socket), «💾 Скачать копию базы».
- **The database copy.** On Sundays the bot sends a copy to the owner's private chat — never to a group — without connection tokens, secrets, API-check headers and bodies and visitors' IPs; «⚙️ Настройки → 💾 Копия базы» switches it off. The nightly copies in `data/backups/` are complete and stay on the server (mode 0600): keep the volume like a password store. External copies omit API URL query strings. Restore matches full addresses in the local database. On a fresh server these checks stay disabled until you add the full addresses again.
- **docker.sock is root on the host.** Mount it only on a machine where everything is yours. With it the bot restarts the containers listed in `AUTORESTART_CONTAINERS` and, only with `AUTO_CLEANUP=1` (off by default), removes dangling images and build cache unused for a day on the whole host — stopped containers and tagged images are never touched. A filtered socket instead: [docs/SETUP.md, «Свой сервер: доступ к Docker»](docs/SETUP.md#свой-сервер-доступ-к-docker-по-желанию).
- **Secrets.** Every job gets an address of its own, derived from the heartbeat secret; «🔑» in «🔌 Подключения» rotates them all. A `HEARTBEAT_SECRET` equal to `WEBHOOK_SECRET` — the key of the former feedback widget, which every visitor of the sites could see — is ignored and a generated one is used («🔌 Подключения» says so).
- **Updates and the supply chain.** The Railway template and `:latest` follow `main`. Dependabot's weekly PRs merge themselves for patch and minor updates of the Python libraries (after a 7-day cooldown) and for a new build of the same base image (Debian's fixes; only the digest changes), once CI is green; a new Python in the base image, the Actions and major versions wait for a human.

## What leaves your server

Addresses of your sites go to a few free public services; most lines can be switched off — the domain registry and the host's DNS resolver cannot (the last column says how). Internal addresses — 10.x, 192.168.x, 127.x, CGNAT, `.local`, `.lan`, `.home`, `.internal`, `.corp`, single-label names, and a public-looking name that resolves to an internal address on the bot's host — never go to any of them (`utils/net.py`, `is_private_target`): such a site gets no second opinion, no picture, no CrUX data and no registration date.

| Where | What | When | Off |
|---|---|---|---|
| check-host.net | the address of a site that stopped answering (never one with a query, a password or a key-shaped path segment such as `/bot123…:AAF…/` in it; only GET/HEAD monitors without headers of their own; `tcp://host:port` and `ping://host` as they are); port 25 of your MX hosts; with `AUDIENCE_COUNTRIES` set or countries picked in the chat, the origin of every site every 30 minutes; with `REGION_SPEED=1` the origin (`scheme://host/`) of every site | once per incident, when the fail threshold is reached; mail hourly; the timing every 6 h | `SECOND_OPINION=0` or «⚙️ Настройки → 🔌 Подключения → 🌐 Вторая точка» (the chat wins); the timing is off by default |
| the screenshot service — `SCREENSHOT_TEMPLATE`, microlink.io by default | the URL of the page | the card picture: daily, 70 min before the morning digest, and 2 min after a start — only while the bot has a public address (`PUBLIC_BASE_URL` or Railway); «📸 Как выглядит сайт» whenever you press it | `SCREENSHOT_TEMPLATE=off` |
| Google Chrome UX Report | the origin of every site | daily, only with a key | «🗑 Отключить» in «⚡ Скорость у посетителей Chrome» |
| data.iana.org, the zone's RDAP registry, rdap.org (when the IANA list could not be fetched or the zone's registry did not answer), whois.tcinet.ru:43 for .ru/.su/.рф | the registrable domain of every site | daily | no switch |
| api.osv.dev | the names and versions of every installed Python package | Sundays | `DEPENDENCY_WATCH=0` |
| api.github.com (the bot's token when there is one) | the repository slug: the newest `main` commit and its statuses, the open PRs | hourly and on Sundays, only with `GITHUB_REPOSITORY` (Railway and GitHub Actions set it) | `DEPENDENCY_WATCH=0`, or leave `GITHUB_REPOSITORY` empty on your own server |
| api.github.com (the bot's token when there is one) | the address of your payments file — `owner/repo` and the path; the file is read, nothing is written | hourly and on «🔄 Прочитать снова», only when a file is set («📄 Список из GitHub» or `BILLING_REGISTER`) | «🗑 Отключить» on that screen, or never set a file |
| api.github.com (the bot's token) | on «🤖 Починить с Claude»: the site's address and the bot's own words about the finding — its code, headline, what the audit saw (a page's path percent-encoded, never text from the page) and the steps — as the inputs of `claude-fix.yml` in the site's repository; then the run, its branch and the PR the bot opens. The workflow runs Claude Code on GitHub with that repository's own key | only when you press the button; the watch every 3 min, at most an hour per tap | don't press it; take Actions write off the token |
| GitHub GraphQL, Google Search Console, Yandex.Webmaster, Bing Webmaster, Cloudflare | your repositories (two paginated queries, Sundays); the sites of the property; the deploy hook and the cache purge, the account's audit log (every 15 min), the Pages projects and deployments (when a site goes down), the zone's DNS records, the Worker routes and scripts, the repositories' `homepage` and latest release, the newest commit in the Worker's folder (daily — «merged but not deployed») | only when connected | disconnect in «🔌 Подключения» |
| the external watchdog (`SELF_HEARTBEAT_URL`, e.g. healthchecks.io) | an empty GET | every 5 min, while the checks run and Telegram answers | remove the link |
| Telegram (or your `TELEGRAM_API_URL` server) | every message; the pictures; the Sunday copy of the database | | the copy: «💾 Копия базы» |
| your sites, and every link on their home pages | the bot's address and User-Agent (`… TofsDevOps/3.0`); the home page asked again with the GPTBot, ClaudeBot and PerplexityBot signatures; probes of `/.git/HEAD`, `/.env` and `/__devopsbot-404-probe` | every check; the signatures and the 404 probe daily; `.git`/`.env` every 6 h; the links every 6 h | `LINKS_CHECK_INTERVAL_HOURS=0` stops the crawl |
| s.morgunov.tech (the fonts of the status page) | nothing from the bot: the browser of a status-page visitor fetches the font files there, so the visitor's IP and User-Agent reach that host | when someone opens `/status` | keep the status page off (`STATUS_PAGE=0`, the default) |
| 1.1.1.1, 8.8.8.8, 9.9.9.9 and the IPv6 addresses of the first two (Cloudflare, Google, Quad9) | nothing about your sites: a TCP connect on :443, plus a DNS lookup of `one.one.one.one`, `dns.google` and `dns.quad9.net` at the host's resolver | when a site gives no answer at all and no other site has answered in the last 2 min; then every minute until the network is back; once 2 min after a start | `NET_CANARIES=` (empty), or your own list there |
| the host's DNS resolver | the names of your hosts, NS and MX of your domains, `_dmarc` and the DKIM selectors of known mail providers | hourly | — |

## Where to keep the database

- Copy `data/backups/` (the nightly copies) or use «💾 Скачать копию базы». Copy `bot.db` itself only with the bot stopped, and together with `bot.db-wal` and `bot.db-shm`: a copy of the live file can miss the rows still in the WAL. A filesystem snapshot of the volume is fine.
- Not on a network share (NFS, SMB): SQLite's locking does not survive it.
- Btrfs: `chattr +C` on the empty data directory before the first start (no copy-on-write for the database; the price is no checksums and no compression for it).
- Raspberry Pi: a USB SSD rather than an SD card — every check is a synchronous write.
- A home server or a NAS: start Docker after the clock is synchronised — «The server clock» in [Public address on your own server](#public-address-on-your-own-server). The bot notices a clock step and re-arms its schedule, but a bot that started on a wrong clock has already stamped its checks with it.
- `ping://` monitors work only where the container may open an ICMP socket: the `sysctls` line in the compose file above opens `net.ipv4.ping_group_range` for the bot's group. In rootless Docker, Podman or with userns-remap use `tcp://host:port` instead; the bot says «cannot check» once instead of ringing.

## Tests

```bash
python -m venv .venv && . .venv/bin/activate
pip install --require-hashes --no-deps -r requirements-dev.txt   # the dev tools, a hashed lock too
pip install --require-hashes --no-deps -r requirements.txt   # exactly what the image gets
ruff check .
pytest -q             # no network, no Telegram
pip-audit -r requirements.txt --strict
```

CI runs the same on Python 3.12, 3.13 and 3.14, builds and runs the image, and publishes it to ghcr.io from a green `main`. The development loop, the hashed lock and the architecture: [docs/FEATURES.en.md, «Development»](docs/FEATURES.en.md#development) and [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) (RU).

## What it creates outside the repo

The project cannot be removed completely without this list.

| Resource | Where | How to remove |
|---|---|---|
| The bot; the About and description of the author's own instance, @mrgdvpbot, are in [docs/bot-profile.json](docs/bot-profile.json) (English by default, Russian for a Russian Telegram) | [@BotFather](https://t.me/BotFather) | `/deletebot` |
| The Railway service with its `/app/data` volume; the template `tofsdevops`, published in Railway's marketplace (the Deploy button carries the referral code) | railway.com | Settings → Delete service; the volume goes with it. The template: Workspace → Templates → TofsDevOps |
| The image `ghcr.io/morgunovtech/tofs_devops_bot` | GitHub → Packages | delete the package |
| The external watchdog check (`SELF_HEARTBEAT_URL`) | healthchecks.io, or a heartbeat job of another bot | delete the check or the job |
| Integration tokens: Google Search Console, Yandex.Webmaster (`YANDEX_WEBMASTER_TOKEN`: an app with webmaster:hostinfo and webmaster:verify), the Bing Webmaster API key (`BING_WEBMASTER_KEY`), Cloudflare (`CLOUDFLARE_API_TOKEN`: Zone → Zone → Read, Zone → Cache Purge, Account → Account Settings → Read, Account → Cloudflare Pages → Read, Zone → DNS → Read, Zone → Workers Routes → Read, Account → Workers Scripts → Read, Zone → Bot Management → Read), the CrUX key, a GitHub token | the consoles of those services | revoke each token; «🔌 Подключения» disconnects them in the bot |
| Deploy hooks (`DEPLOY_HOOKS`) | Cloudflare Pages | delete the hook |
| The SonarQube Cloud project `morgunovtech_Tofs_DevOps_bot` and its GitHub App installed on the repository (the «SonarCloud Code Analysis» check in pull requests), analysed from CI with the `SONAR_TOKEN` repository secret | sonarcloud.io; GitHub → Settings → Applications; repo → Settings → Secrets; sonarcloud.io → My Account → Security | delete the project; uninstall the app; revoke the token in SonarQube Cloud (My Account → Security) and delete the `SONAR_TOKEN` secret |
| The CodeRabbit GitHub App installed on the repository: it reviews every pull request, and a release waits for that review and stops on an unresolved thread (`land`); it has no key or secret in the repository | GitHub → Settings → Applications; app.coderabbit.ai | uninstall the app, or take the repository out of its access |
| The GitHub Sponsors listing behind the «Sponsor» button (`.github/FUNDING.yml`) | github.com/sponsors/morgunovtech | unpublish the listing; delete the file |
| The optional secret `DS_SYNC_TOKEN` (a fine-grained PAT: contents and pull requests write) for the weekly design-system sync PR | GitHub → Settings → Secrets | delete the secret; without it the workflow needs «Allow GitHub Actions to create and approve pull requests» |
| In each site repository with «🤖 Fix with Claude»: the workflow `.github/workflows/claude-fix.yml` (a caller of morgunovtech/ci), the secret `ANTHROPIC_API_KEY`, the branches `claude-fix/…` it pushes; the GitHub token's Actions and Pull requests write | the site's repository; console.anthropic.com | delete the workflow and the secret, revoke the key in the Anthropic console, delete leftover branches; take the two rights off the token |

## Further reading

- [docs/FEATURES.en.md](docs/FEATURES.en.md) — everything it does, the screens, quick start, architecture.
- [CHANGELOG.md](CHANGELOG.md) — what changed in each version (RU); English notes are on the [Releases](https://github.com/morgunovtech/Tofs_DevOps_bot/releases) page.
- [SECURITY.md](SECURITY.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [CLAUDE.md](CLAUDE.md).

## Status

Personal project, shared as-is: Python 3.12–3.14 (the upper bound comes from the locked pydantic-core, which has no Python 3.15 wheels yet, see `pyproject.toml`), aiogram 3, aiohttp, APScheduler, SQLite. Named after Tofs — an Irish Terrier who takes uptime personally. [MIT](LICENSE) © Semyon Morgunov.

---
Built by [Semyon Morgunov](https://s.morgunov.tech) with Claude Code as pair programmer.
