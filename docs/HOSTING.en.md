# Running the bot: your own server, updates, rollback, the database

🇷🇺 [По-русски](HOSTING.md) · [README](../README.md) · [Setup click by click](SETUP.en.md) · [Everything it does](FEATURES.en.md)

What you need once the bot is installed, or when a plain install is not enough. Installing it takes one command or one button: see the [README](../README.md#install--two-ways).

**On this page:** [Settings in .env](#settings-in-env) · [Building from source](#building-from-source) · [A server in Russia](#a-server-in-russia) · [Your own Bot API server](#your-own-bot-api-server) · [Public address](#public-address-on-your-own-server) · [The server clock](#the-server-clock) · [Your own fork on Railway](#your-own-fork-on-railway) · [Updates](#updates) · [Rolling back a version](#rolling-back-a-version) · [Who owns the bot](#who-owns-the-bot) · [Where to keep the database](#where-to-keep-the-database) · [Rights of the tokens](#rights-of-the-tokens)

## Settings in .env

The token is the only required line. Every other setting is a line in the same `.env`: the full list is in [.env.example](../.env.example), and what each integration unlocks is in [FEATURES.en.md](FEATURES.en.md#self-hosted-docker-compose). The ones changed more often are in the chat too, «⚙️ Settings → 🛠 Fine settings»: the check interval, the «slow» threshold, reminders about a down site, the language of the bot and of the status page. A value chosen there wins over `.env`.

The bot keeps Moscow time (UTC when it speaks English) until you pick yours: «⚙️ Settings → 🕐 Time zone», or `TIMEZONE=Europe/Berlin` in `.env`. Reports and quiet hours follow it.

## Building from source

For your own changes or a fork: `git clone`, `cp .env.example .env`, put your `TELEGRAM_BOT_TOKEN` into `.env`, then `APP_COMMIT=$(git rev-parse --short HEAD) docker compose up -d --build`. The repository's `docker-compose.yml` builds the image; the commit is what the «new version did not start» check compares with `main`.

## A server in Russia

api.telegram.org is often unreachable from there directly, and the bot cannot talk to Telegram. Set a proxy in `.env`: `TELEGRAM_PROXY=socks5://user:password@host:1080` (`socks4://` and `http://host:3128` work too). Only the traffic to Telegram goes through it; the sites are checked directly.

## Your own Bot API server

`TELEGRAM_API_URL=http://host:8081` sends every call — the token included — to a self-hosted Bot API server instead of api.telegram.org; the bot says so in the log at every start and in «🛠 Fine settings». That server has to be Bot API 10.5 or newer: from aiogram 3.34 the bot reads `getMe` at the start in the format of 10.5 (`BotFullInfo`) and does not start against an older server; api.telegram.org needs nothing.

## Public address on your own server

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

Without TLS the heartbeat secret (it is in the URL path) and the status page's secret slug travel in clear text. The line for your cron is then `curl -fsS https://bot.example.com/api/heartbeat/<job token>/backup` — the exact one is on the job's card («🔗 How it is connected»).

## The server clock

The bot lives by the system time. On a home server or a NAS Docker may start before the time is synchronised. The bot notices a clock step and re-arms its schedule by itself, but starting Docker after the sync is safer. On systemd with timesyncd: `sudo systemctl enable systemd-time-wait-sync` and `sudo systemctl edit docker` → in `[Unit]` the line `After=time-sync.target` (with chrony use `chrony-wait.service` instead of time-wait-sync — check your distribution's documentation).

## Your own fork on Railway

Railway → **Deploy from GitHub repo** → variables `TELEGRAM_BOT_TOKEN`, `DB_PATH=/app/data/bot.db` and `PORT=8080`, a volume at `/app/data`, Generate Domain on port 8080 and Healthcheck Path `/health`, as in the template. The bot picks the address up itself. The same with every click is in [SETUP.en.md](SETUP.en.md#step-2-start-the-bot-with-one-button-3-minutes), under the folded «Want your own copy of the code».

The bot listens on `WEBHOOK_PORT`, without it on `PORT`, without both on 8080. Railway sends its deploy healthcheck to `PORT`, so `PORT=8080` keeps the bot, the healthcheck and the domain on one port.

## Updates

Deployed with the button: Railway notices a new version of the template and offers the update inside your project — accept it and the bot redeploys. Deployed from your own fork: **Sync fork** on GitHub, and Railway redeploys by itself. On your own server run `docker compose pull && docker compose up -d` (or the install command again) — the bot does not announce that a new image exists and does not write that it was updated: the running version and the day of the update are a line in «⚙️ Settings». If an update moved the digest hours, a threshold or what is on by default while you changed nothing in the chat or in `.env`, the bot says so once («ℹ️ Since the update I work differently») with a button to that setting.

The Railway template and `:latest` follow `main`. Dependabot's weekly PRs merge themselves for patch and minor updates of the Python libraries (after a 7-day cooldown) and for a new build of the same base image (Debian's fixes; only the digest changes), once CI is green. A new Python in the base image, the Actions and major versions wait for a human.

## Rolling back a version

Every image is also published as `:sha-<7 chars>` — the commit it was built from. Before a version changes the database schema the bot copies the database to `data/backups/schema-v<N>-<date>.db` (N is the schema the copy holds; the last 3 are kept). When there is no room for the copy the bot still migrates and says so in Telegram. An old version refuses to start on a newer database and logs «База от более новой версии бота…» ("the database is from a newer version of the bot"; the log is in Russian).

Own server with Docker:
1. `docker compose stop bot`.
2. In `docker-compose.yml` replace `:latest` with the previous tag, e.g. `ghcr.io/morgunovtech/tofs_devops_bot:sha-1a2b3c4` (tags are on the package page on GitHub), and `docker compose up -d`. Building from source: `git checkout <sha> && docker compose up -d --build`.
3. If `docker compose logs bot` shows «База от более новой версии бота», the schema had already changed: `docker compose stop bot`, keep the current database and put back the copy that fits the old version (its schema number is in that log line):
   `docker compose run --rm --no-deps --entrypoint sh bot -c 'cp /app/data/bot.db /app/data/bot.db.before-rollback && cp /app/data/backups/schema-vNNN-DATE.db /app/data/bot.db && rm -f /app/data/bot.db-wal /app/data/bot.db-shm'`, then `docker compose up -d`. Everything the bot wrote after the update is lost.
4. Back to updates: `:latest` again and `docker compose pull && docker compose up -d`.

Railway: roll the deployment back in the Railway panel (Deployments → previous deployment → Redeploy). The copies live on the volume in `/app/data/backups`, reachable through the CLI — `railway volume` (check Railway's volume documentation). Without access to the volume, roll forward only: bring the newer version back.

## Who owns the bot

Set `TELEGRAM_ADMIN_USER_ID` (your numeric id; [@userinfobot](https://t.me/userinfobot) shows it) before the first start: then only this person owns the bot, whatever the database says. Without it the seat goes to the first `/start` in a private chat with the bot, including one that waited in Telegram's queue while the bot was down.

**Someone else took it?** Set `TELEGRAM_ADMIN_USER_ID` (for a group also `TELEGRAM_ADMIN_CHAT_ID`) and restart: the environment wins over the database. Deleting the database does not help: a fresh one opens the seat to the first `/start` again. A container without a volume for `data/` loses its database on every recreate, with the same effect.

**What the owner gets:** every alert and report, the «🚀 Rebuild the site» and «🧹 Purge the cache» buttons, container restarts (with the Docker socket), «💾 Download a database copy».

**The jobs' addresses.** Every job gets an address of its own, derived from the heartbeat secret; «🔑 New key for the job links» in «🔌 Connections» changes them all. A `HEARTBEAT_SECRET` equal to `WEBHOOK_SECRET` (the key of the former feedback widget, which every visitor of the sites could see) is ignored and a generated one is used; «🔌 Connections» says so.

## Where to keep the database

- Copy `data/backups/` (the nightly copies) or use «💾 Download a database copy». Copy `bot.db` itself only with the bot stopped, and together with `bot.db-wal` and `bot.db-shm`: a copy of the live file can miss the rows still in the WAL. A filesystem snapshot of the volume is fine.
- Not on a network share (NFS, SMB): SQLite's locking does not survive it.
- Btrfs: `chattr +C` on the empty data directory before the first start (no copy-on-write for the database; the price is no checksums and no compression for it).
- Raspberry Pi: a USB SSD rather than an SD card — every check is a synchronous write.
- A home server or a NAS: start Docker after the clock is synchronised — see [The server clock](#the-server-clock). The bot notices a clock step and re-arms its schedule, but a bot that started on a wrong clock has already stamped its checks with it.
- `ping://` monitors work only where the container may open an ICMP socket: the `sysctls` line in the [compose file](../README.md#free-your-own-server-with-docker) opens `net.ipv4.ping_group_range` for the bot's group. In rootless Docker, Podman or with userns-remap use `tcp://host:port` instead; the bot says «cannot check» once instead of ringing.
- The Sunday copy and the one from «💾 Download a database copy» omit API URL query strings. Restore matches full addresses in the local database. On a fresh server these checks stay disabled until you add the full addresses again.
- **Moving to another server.** Send the copy to the bot in the chat: it recognises its own file and asks before replacing the database. On a new server the keys of the connections are entered again; for the jobs' addresses to survive the move, set `HEARTBEAT_SECRET` in `.env`.

## Rights of the tokens

Give each token only what the bot uses. Everything here only reads, apart from the cache purge and «🤖 Fix with Claude».

- **Cloudflare** (`CLOUDFLARE_API_TOKEN`): Zone → Zone → Read, Zone → Cache Purge, Account → Account Settings → Read, Account → Cloudflare Pages → Read, Zone → DNS → Read, Zone → Workers Routes → Read, Account → Workers Scripts → Read, Zone → Bot Management → Read. Only the first two are required; what each of the others adds is in [SETUP.en.md](SETUP.en.md#other-things-worth-setting-up-optional).
- **Yandex.Webmaster** (`YANDEX_WEBMASTER_TOKEN`): an app with `webmaster:hostinfo` and `webmaster:verify`.
- **GitHub**: Metadata, Contents, Pull requests, Commit statuses, and Dependabot alerts if you want them, all read-only. «🤖 Fix with Claude» additionally needs Actions and Pull requests on read and write.
- **Google Search Console, Bing Webmaster, CrUX**: a service account added to the property, and two API keys; they have no rights to choose.
