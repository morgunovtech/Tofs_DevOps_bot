# Setup click by click: TofsDevOps on Railway

🇷🇺 [По-русски](SETUP.md) · [README](../README.md) · [Why](WHY.en.md) · [Everything it does](FEATURES.en.md) · [Running it: updates, rollback, own server](HOSTING.en.md)

By the end of this page you will have a bot of your own in Telegram that watches your websites around the clock and writes when something breaks. No terminal, no SSH, no Docker commands: everything is done with a mouse in the browser. It takes about 10 minutes.

If a site doesn't open for two checks in a row (usually 5–10 minutes), the bot first checks it again from other servers, and only then wakes you. In the morning it writes if something new needs you. Good news, such as a site that opens again, arrives too.

**The path:** 1. A bot in Telegram → 2. Railway → 3. The first `/start` and the first site → 4. The last steps.

## Before you start

**You need:**

1. Telegram, on a phone or a computer.
2. An account on [Railway](https://railway.com), the hosting that builds and runs the bot for you. You can sign in with Google, GitHub or an email.

**You don't need:** a server, programming, or any idea of what DNS is.

**What it costs.** The bot is free; the hosting is not, after the first month.

- For the first 30 days Railway gives $5 and asks for no card.
- After that you need the Hobby plan: $5 a month, with $5 of usage included. That is enough for the bot.
- Without Hobby the account moves to the Free plan with $1 a month, and the bot needs about $2. It will stop, nobody will tell you, and 30 days later Railway deletes the disk with the database.
- Paying needs a card that works for payments abroad. Cards of Russian banks don't.

No card? The bot runs for free on your own machine with Docker, installed with one command: [README](../README.md#free-your-own-server-with-docker).

---

## Step 1. Create a bot in Telegram (2 minutes)

Every Telegram bot has a token: a key that lets a program speak as that bot. You will paste it into Railway in the next step.

1. Open Telegram and search for **@BotFather**, the official bot with a blue check mark.
2. Press **Start** (or send `/start`).
3. Send it the command:
   ```
   /newbot
   ```
4. BotFather asks for a name. Anything will do, for example `My DevOps`.
5. Then it asks for a username, which has to end in `bot`, for example `my_devops_bot`. If it is taken, try another one.
6. Copy the token from the answer.

**You should see:** a message with the **token**, a long line like `123456789:AAH…`: digits, a colon and about 35 letters and digits.

Keep the token to yourself: whoever has it controls the bot.

---

## Step 2. Start the bot with one button (3 minutes)

[![Deploy on Railway](https://railway.com/button.svg)](https://railway.com/deploy/tofsdevops?referralCode=7hTMqE)

The button carries my Railway referral code: Railway shares with me a part of what it bills an account created through it; your price stays the same. The same template without the code: <https://railway.com/deploy/tofsdevops>.

1. Press the button above and sign in to Railway (with Google, GitHub or an email).
2. Press **Configure**; the Deploy button stays grey until you do. Railway shows one field, **TELEGRAM_BOT_TOKEN**. Paste the token from step 1 into it.
3. Press **Deploy**. Everything else is already set up in the template: the disk for the database (`/app/data`), an address on the internet, the variables.

**You should see:** after a couple of minutes the service's status becomes **Online**.

There is no need to set the secret (`HEARTBEAT_SECRET`): the bot generates it at the first start and shows the addresses for your jobs on the jobs' cards.

<details>
<summary>Want your own copy of the code on GitHub, with everything set up by hand? That works too</summary>

**1. Your own copy of the code on GitHub.**

1. Sign up at [github.com](https://github.com) if you have no account yet.
2. Open the bot's page: **github.com/morgunovtech/Tofs_DevOps_bot**.
3. Press **Fork** (top right) → **Create fork**.

Now you have a copy of the code of your own. Railway will run exactly that copy, and you can update it in one click (see [Updating the bot](#updating-the-bot) below).

**2. Deploy it on Railway.**

1. Go to [railway.com](https://railway.com) and sign in with GitHub (**Login → GitHub**).
2. Press **New Project → Deploy from GitHub repo** and choose your fork, `Tofs_DevOps_bot`. If Railway asks for access to your repositories, allow it (Configure GitHub App).
3. Railway finds the `Dockerfile` by itself and starts building. Set the variables while it does.
4. Open the new service → the **Variables** tab → **New Variable**, and add these one by one:

   | Variable | Value |
   |---|---|
   | `TELEGRAM_BOT_TOKEN` | the token from step 1 |
   | `DB_PATH` | `/app/data/bot.db` |
   | `TIMEZONE` | your time zone, for example `Europe/Berlin` (optional: without it an English bot starts on UTC, and you can change the zone in the bot) |

   There is no need to set the secret (`HEARTBEAT_SECRET`): the bot generates it at the first start and shows the addresses for your jobs on the jobs' cards.

5. **Attach a disk for the database.** This one is a must: without it the bot forgets the sites, the settings and you as the owner with every update. (If you forget, the bot says so itself after /start and in ⚙️ Settings → 🔌 Connections.) Right-click the service (or open the ⋮ menu) → **Attach Volume** → in the Mount Path field enter:
   ```
   /app/data
   ```
6. **Open the bot to the internet.** Scheduled jobs that report to the bot and the status page need this: **Settings → Networking → Generate Domain**. Railway asks for a port: enter **8080**. (If Railway offers another port in the list, choose that one: the bot listens on the port from the `PORT` variable Railway sets, and on 8080 without it.) You get an address like `https://your-name.up.railway.app`. The bot picks it up by itself; the `PUBLIC_BASE_URL` variable is not needed.
7. In **Variables** also add `RAILWAY_DEPLOYMENT_DRAINING_SECONDS=20`. By default Railway kills the old container at once during a deploy; with this variable the bot gets 20 seconds to finish a check and send an alert that was on its way. (The variable's name comes from Railway's documentation and was not tested live.)
8. Railway redeploys the service after the variables change (or press **Deploy** if it offers to).

**You should see:** the status **Active**, and in **Deployments → View Logs** the line `Bot started: @your_bot_name`.

</details>

---

## Step 3. Meet the bot

1. In Telegram, find your bot by the username from step 1 (for example `@my_devops_bot`).
2. Press **Start**.
3. The bot answers «🔑 You are now the administrator of this bot». From now on it obeys only you.
4. Press **«➕ Add the first site»** and send your site's address, for example:
   ```
   mysite.com
   ```

**You should see:** the bot checks the site at once and answers something like «✅ mysite.com is under watch», with how fast it opens and «🔒 The security certificate is valid for 77 more days.»

**If you see something else:** no answer to Start usually means a token pasted with a space or cut short. See [If something went wrong](#if-something-went-wrong).

The bot takes its language from your Telegram: Russian stays Russian, any other becomes English. To change it later: ⚙️ Settings → 🛠 Fine settings.

---

## Step 4. The last steps, don't skip them (3 minutes)

The bot is silent when all is well. For its silence to really mean «all is well», it offers a few last steps after the first site:

1. **🔔 Test alert.** In a minute the bot sends an alert just like «the site is down». Close Telegram everywhere, on the phone and on the computer, and wait for the ring. If it didn't ring, the bot tells you what to fix; most often the chat's sound is off. Otherwise a real alert would arrive without a sound too.
2. **🛡 Watchdog.** If the bot itself breaks, it goes silent as well, and that looks exactly like «all is well». A watchdog watches the bot from outside.
   - Sign up at [healthchecks.io](https://healthchecks.io) (free), create a «check» with a period of 5 minutes and copy its link, `https://hc-ping.com/long-code`.
   - In the bot press **🛡 Connect a watchdog** → **🔗 Paste the link**. The bot makes sure the check exists and saves it.
   - From then on the bot checks in every 5 minutes, as long as it is checking the sites and can reach Telegram. If it stops, hangs, loses Telegram's servers or cannot write to you (blocked, removed from the group), healthchecks emails you.
   - The watchdog's state is on the «🤖 Bots» page. (The `SELF_HEARTBEAT_URL` variable in Railway still works as a fallback.)
3. **💳 Railway plan.** The bot cannot see which plan you are on, so it asks: the trial lasts 30 days, and without Hobby the bot stops after it. Moved to Hobby, or were on it already? Press **✅ Already on Hobby**, and the bot won't ask again. If you don't, it reminds you once more around day 25.

Skipped them? No harm done. The test alert is in ⚙️ Settings → 🔔 When to write, the watchdog and the Railway plan are in ⚙️ Settings → 🔌 Connections, and the Sunday report mentions the watchdog until there is one.

**That's it, the setup is done.** From here the bot works by itself:

- it checks the sites every 5 minutes;
- it is silent while all is well (facts of normal life, such as «⏸ I was away» or «✅ … opens again», do arrive);
- at 9:00 in the morning it writes only if something new needs you (a digest every morning can be turned on in ⚙️ Settings → 🔔 When to write), and on Sundays it sends the week's results in one message;
- if a site doesn't open for two checks in a row (usually 5–10 minutes), it writes, after checking from other servers so as not to alarm you for nothing;
- if it was switched off for more than 10 minutes, it tells you when it was away, and sends the missed morning message late;
- if Telegram did not accept a message, it repeats it as soon as it can, with a note of when it was meant to arrive.

---

## Other things worth setting up (optional)

Everything below can wait. The bot does its job without any of it.

### Digest time, quiet hours, time zone

🏠 Home → ⚙️ Settings → 🔔 When to write (digests and ringing), 🔕 Silence (quiet hours, «🔕 Be quiet», planned maintenance) and 🕐 Time zone. A couple of taps, no files to edit. An English bot starts on UTC, so pick your time zone first.

In «🔔 When to write» there is a pair of buttons, «🔔 Wake me: everything critical» and «🔔 «Site is down» only». The second one is for those who want to be woken at night only when a site is really down.

### Someone else should know when a site goes down

⚙️ Settings → 👥 Helpers → 🔗 Invite a helper, and forward the link to a colleague or a friend. Useful when you are on holiday.

- A helper receives only «the site is down», the first reminder while it stays down, and «it works again»: plain text, no buttons, no way to change anything. The site is named as on the status page (the host, without a path or ports).
- Your mute and quiet hours don't hold back a helper's copy. With «🔔 «Site is down» only» on, «it works again» reaches a helper without a sound.
- The link works once and for one day. Open the screen again and you see the same link; a separate button makes a new one. Removing a helper asks you to confirm.

### Backups and other bots: are they really running?

If you have scheduled jobs somewhere (on another server, in CI), backups for example, or another bot:

1. In the bot: 🏠 Home → «🤖 Bots» → «➕ Bot or job». It asks whether this is a bot or a scheduled job, then shows the address and a ready line for your case (for SocialBot the address goes into the `HEALTHCHECK_URL` variable).
2. The job appears under «🤖 Bots». If it is a backup or a machine, move it to its own section on its card, «⚙️ Contact and section». If it goes silent, the bot notices and tells you.

### How long your visitors really wait

🔌 Connections → ⚡ Speed for Chrome visitors. It needs a free Google key, and the bot takes you through it step by step. Nothing to install on the sites. The site's card then shows how soon the page appears for visitors and how quickly buttons respond, for sites with enough Chrome visitors; for small sites Google often has no data.

### Moving the bot or restoring its database

There is nothing to press: every night the bot copies its database on the server, and on Sundays it sends a copy to your private chat, without connection keys and secrets (switched off in ⚙️ Settings → 💾 Database copy).

- **A fresh copy right now:** 🏠 Home → «💾 Copies» → **💾 Download a database copy**. It too comes to your private chat with the bot, not to a group. If the admin chat is a group, the bot needs your `TELEGRAM_ADMIN_USER_ID` and an open private chat (press /start there).
- **To restore, or to move to a new server,** just send that file to the bot. It recognises its own copy and asks before replacing the database.
- On the same server the connection keys and the headers of API checks stay as they are. On a new server you enter them again; for the addresses of your jobs to survive the move, set `HEARTBEAT_SECRET` in `.env`.

How to store and copy the database on your own server: [Where to keep the database](HOSTING.en.md#where-to-keep-the-database).

If the bot was running before this version and the admin chat is a group or a channel, the old Sunday copies in it contain connection tokens. Delete those messages («🗄 The weekly copy of the bot's database…»), issue new connection tokens at the providers, and change the jobs' addresses with «🔑 New key for the job links» in ⚙️ Settings → 🔌 Connections.

### A public status page

A page that answers «is everything working?», with uptime, that you can send to anyone.

1. In the bot: ⚙️ Settings → 🌍 For visitors → **🌐 Status page** → **🌐 Turn on**. The bot first shows what everyone will see. Only the sites' hosts are shown: ports, tcp/ping checks, internal addresses and API paths never get onto the page.
2. **🌐 Turn on open** puts the page at `https://your-name.up.railway.app/status`.
3. **🔑 Turn on with a secret link** (or later **🔑 Make the link secret**) moves it to `/status/<secret>`, an address nobody can guess; without the secret the page answers «not found». (The `STATUS_PAGE_SLUG` variable works too.)

An uptime badge for a README is in the site's ⚙️ → 🛠 Advanced: `/badge/<id>-<key>.svg`. The page's secret is not in it.

### Watching what the site is for (API)

Knowing that the home page opens is not enough. What matters is that the thing the site was made for works: the password check, the search, the payment. For that, add the API's address as one more site:

1. 🏠 Home → «🌐 Sites» → «➕ Add a site» → send the address with its path, for example `fprint.morgunov.tech/api/whoami` or `api.example.com/v1/search`. An address under `/api/` (or on an `api.…` domain) is kept with its path and treated as an **API check**: the bot watches only the answer, that is the code, the time and a phrase in it. Search, links and SEO are not checked for an API (otherwise a GET to a POST endpoint would look like «the site is down»). The certificate and the domain stay on the card of the site itself, so one alert comes about them, not two.
2. If the API expects POST: in the bot's answer press **📡 Set up the request** → «📡 Method» → POST, «📡 Body» → for example `{"q":"test"}` (JSON is sent with `Content-Type: application/json` by itself), and «📡 Headers» if needed (`Authorization: Bearer …`).
3. «🔍 Phrase» → must be there → a word without which the answer is wrong, for example `results` (for `/api/whoami`, `ip`). This way the bot also notices «HTTP 200 with an error inside».

Any method except GET and HEAD also makes a check an API check, even without `/api/` in the address. An export file from earlier versions (JSON with the fields `http_method`, `http_body`, `http_headers`, `keyword` per site) can still be sent to the bot in the chat: it adds the sites from it.

### GitHub housekeeping, once a week

If your sites live on GitHub, the bot can tell you on Sundays what is due for a tidy-up: PRs open for more than a week, stray branches, branch deletion after merge switched off, red CI on the main branch, repositories that vanished since last week, Dependabot's vulnerabilities. When all is well, not a line.

1. GitHub → Settings → Developer settings → **Fine-grained tokens → [Generate new token](https://github.com/settings/personal-access-tokens/new)**. Any expiry you like (when the token expires, the report says so).
2. **Repository access → All repositories** (or choose the ones you need). For an organization's repositories choose it in **Resource owner**.
3. **Permissions → Repository permissions**, all **Read-only**: **Metadata** (required), **Contents** (branches), **Pull requests**, **Commit statuses** (the CI state); optionally **Dependabot alerts**, without which there is simply no line about vulnerabilities. Such tokens have no separate «Checks» permission: the results of GitHub Actions in public repositories are visible anyway, and if the CI state of a private repository cannot be read, the bot says nothing about it rather than something false.
4. In the bot: ⚙️ Settings → 🔌 Connections → ➕ Connect more → **🐙 GitHub** → «🔑 Enter the token». The bot checks the token with a live request and deletes the message with it. For the repositories of an organization or another account: «👤 Whose repositories».

Instead of the chat you can set the variables `GITHUB_TOKEN` and `GITHUB_OWNER` (optional: the token's owner by default) in Railway → Variables.

The same token reads your list of payments, if you keep it as a file in a repository of your own («⚙️ Settings → 💳 Payments → 📄 List from GitHub»): the token needs access to that repository and **Contents: Read-only**. The file's format is in [FEATURES.en.md](FEATURES.en.md).

### 🤖 Fix with Claude

A button on the screen of a finding in «🔎 Search and AI»: Claude edits the site's repository, the bot opens a PR. It needs three things:

1. The bot's GitHub token (above) needs two more permissions on the sites' repositories: **Actions: Read and write** (to start the workflow) and **Pull requests: Read and write** (the bot opens the PR). The rest stay as they were.
2. In the site's repository, the file `.github/workflows/claude-fix.yml`, which calls the shared workflow from [morgunovtech/ci](https://github.com/morgunovtech/ci#use) (the text is in that repository's README). The repository's **Website** field must hold the site's address: that is how the bot finds where the site comes from.
3. A Claude API key as a secret of the repository: `gh secret set ANTHROPIC_API_KEY -R owner/repository` (or Settings → Secrets and variables → Actions). The bot neither sees nor stores this key; every run spends API tokens and Actions minutes.

If any of the three is missing, the bot says which one when you press the button.

### Google, Yandex, Bing, Cloudflare

These are connected right from the bot: ⚙️ Settings → **🔌 Connections** → the button of the item you need. The bot shows two or three steps, takes the token or JSON key as a message, checks it with a live request and saves it in its database. There are three outcomes:

- **saved**: it works;
- **rejected**: the key is not saved and the bot keeps waiting, so send another one;
- **did not answer**: the key is saved with a warning and checked later (this does not mean «the token expired»).

A connection that works has a «⚙️ …» button that leads to its setup. «🗑 Disconnect» asks first. «🔄 Check again» asks every service anew (the answers are remembered for 5 minutes). Variables in `.env` are no longer needed for this but still work as a fallback; all of them are described in [.env.example](../.env.example).

**The Bing Webmaster key.** [Bing Webmaster Tools](https://www.bing.com/webmasters) → add the site (an import from Search Console works) → Settings (the gear, top right) → API Access → accept the terms → Generate API Key. There is one key per user, and it sees every site of the account. In the bot: «🔌 Connections» → «➕ Connect more» → «🔎 Bing Webmaster», or the `BING_WEBMASTER_KEY` variable.

**The Cloudflare token.** The easiest way is the «↗️ Create the token in Cloudflare» button at the step «🧹 Token for purging the cache». Cloudflare's form opens with every permission from the table already set; all that is left is «Continue to summary» → «Create Token». (The form gives access to all the account's domains; you can narrow it to one in «Zone policy».) By hand: dash.cloudflare.com → My Profile → API Tokens → Create Token → Custom token, with permissions on the site's zone and on the account:

| Permission | What it gives |
|---|---|
| Zone → Zone → Read and Zone → Cache Purge, **both required** | the «🧹 Purge the cache» button in alerts |
| Account → Account Settings → Read | the audit log: a 🔴 about dangerous changes in the account, and the «Cloudflare in the last day» line in the full morning digest |
| Account → Cloudflare Pages → Read | the cause of a short outage, such as a Pages deploy at 14:02, in the alert and in «✅ … opens again»; the projects' domains in the search for what is published but not watched; a technical `*.pages.dev` address open to search engines |
| Zone → DNS → Read | the search for what is published but not watched, and a 🔴 about records through which a subdomain can be taken over |
| Zone → Bot Management → Read | «🔎 Search and AI» reads the zone's «Block AI bots» setting and says whether Cloudflare lets AI assistants in |
| Zone → Workers Routes → Read and Account → Workers Scripts → Read | the Workers' routes in the same search and a CNAME to a Worker that no longer exists; «the Worker is behind the code» (the last deploy against the last commit in `worker/`) |

Without the permissions of the first row the token won't do (the step in the bot says the same). The others are optional, and each gives what is written on the right. The token only reads, apart from purging the cache. If a permission is missing, the bot names it in one 🟠 message: Cloudflare's audit log is not working, the token lacks that permission.

> **What Railway won't have:** the features that need access to Docker on a server of your own, namely restarting *other* containers and cleaning the disk (`AUTORESTART_CONTAINERS`, `AUTO_CLEANUP`). They only make sense when you host the bot yourself; on Railway they don't exist, and everything else works in full. If `AUTORESTART_CONTAINERS` is set but the Docker socket is not mounted (or Docker stopped answering), the bot says so (🟠) rather than keep quiet. How to give the bot access to Docker without handing it the whole server: [the next section](#your-own-server-access-to-docker-optional).

---

## Your own server: access to Docker (optional)

Two features work only with access to Docker: restarting containers (`AUTORESTART_CONTAINERS`) and cleaning the disk (`AUTO_CLEANUP=1`). The full `/var/run/docker.sock` means root on the whole server: code that got into the bot's process could start a privileged container and do anything to the machine. Hence three options, from the safest:

**A. No access to Docker** (the simplest and the safest). Give your own services `restart: unless-stopped` in compose: Docker brings a crashed container back by itself (one that hangs as «unhealthy» it doesn't). Leave the disk cleanup to cron on the host: `17 4 * * * docker image prune -f && docker builder prune -f --filter until=24h`. The bot then only reports problems and fixes nothing.

**B. Filtered access through socket-proxy.** A tiny proxy stands between the bot and Docker and lets through only what the bot really does: listing containers and their state, a restart, pruning dangling images and build cache. Creating a container, running a command in one or pulling an image through it is impossible: such paths get a 403 (according to the README and source of wollomatic/socket-proxy 1.13.2; this project has not tested it by running the proxy). The proxy does not check a request's parameters: the «dangling images only» filter stays in the bot's code.

1. Next to `docker-compose.yml` create a file `docker-compose.override.yml` (Compose picks it up by itself) and leave the socket line in `docker-compose.yml` commented out:
   ```yaml
   # A filtered Docker API for the bot: list, inspect, restart, prune — nothing else.
   services:
     bot:
       volumes:
         - docker_proxy:/run/docker-proxy          # the filtered API, NOT the real docker.sock
       environment:
         - DOCKER_SOCKET=/run/docker-proxy/docker.sock
       depends_on: [docker-proxy]
     docker-proxy:
       image: wollomatic/socket-proxy:1.13.2
       restart: always
       network_mode: none
       read_only: true
       cap_drop: [ALL]
       security_opt: [no-new-privileges]
       mem_limit: 64M
       user: "65534:${DOCKER_GID:?add DOCKER_GID to .env: echo DOCKER_GID=$(stat -c %g /var/run/docker.sock) >> .env}"
       environment:
         SP_PROXYSOCKETENDPOINT: /run/docker-proxy/docker.sock
         SP_PROXYSOCKETENDPOINTFILEMODE: "0666"
         SP_ALLOW_GET: '(/v[0-9.]+)?/(_ping|containers/json|containers/[a-zA-Z0-9][a-zA-Z0-9_.-]*/json)'
         SP_ALLOW_POST: '(/v[0-9.]+)?/(containers/[a-zA-Z0-9][a-zA-Z0-9_.-]*/restart|images/prune|build/prune)'
       volumes:
         - /var/run/docker.sock:/var/run/docker.sock:ro
         - docker_proxy:/run/docker-proxy
   volumes:
     docker_proxy:
       driver_opts: {type: tmpfs, device: tmpfs, o: "size=64k,uid=65534,gid=65534,mode=0755"}
   ```
2. Write the Docker socket's group into `.env` and start the services:
   ```bash
   echo DOCKER_GID=$(stat -c %g /var/run/docker.sock) >> .env
   docker compose up -d
   ```
   The `stat -c` command is for Linux with ordinary Docker. On **Docker Desktop** and **rootless Docker** the socket belongs to root, so write `DOCKER_GID=0`. With rootless Docker the socket lives in `${XDG_RUNTIME_DIR}/docker.sock`: put that path into the volume line (`- ${XDG_RUNTIME_DIR}/docker.sock:/var/run/docker.sock:ro`). This option was not tested on Docker Desktop.
3. Check it: in the bot, ⚙️ Settings → 🔌 Connections → «Access to Docker» with a ✅. After one run of the container check (up to 10 minutes) `docker compose logs docker-proxy | grep -c 403` → `0`. If it isn't zero, the proxy is cutting off a request the bot makes: compare the paths in `SP_ALLOW_GET`/`SP_ALLOW_POST` with `grep -n 'http://localhost' services/docker_api.py`.

In production it is better to pin the proxy's image by digest (`wollomatic/socket-proxy@sha256:…`).

**C. The full socket**, only on a server that has nothing else on it and is entirely yours. In the repository's `docker-compose.yml` uncomment the line `- /var/run/docker.sock:/var/run/docker.sock`. The file from the README or from `scripts/install.sh` has no such line: put a `docker-compose.override.yml` next to it (Compose picks it up by itself, and running `install.sh` again, which overwrites its own `docker-compose.yml`, won't touch it):
```yaml
services:
  bot:
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
```

**The socket belongs to the root group** (Docker Desktop, rootless Docker, some distributions): with option C the bot does not get the root group, the Docker features stay off, and the container's log has the line `entrypoint: … belongs to group root`; «🔌 Connections» and a 🟠 note in the bot say the same. The way out is option B (with the corrections above) or the line `ALLOW_ROOT_GROUP_SOCKET=1` in `.env`, a deliberate choice to give the bot the root group inside the container.

---

## If something went wrong

1. **Start in the bot:** 🏠 Home (in the ☰ menu to the left of the input field) → ⚙️ Settings → **🔌 Connections**. The bot checks its own parts, and every item that isn't green has a button with the fix.
2. Look at the logs: in Railway open the service → **Deployments → View Logs**.
3. Restart the bot: the service's ⋮ menu → **Restart**.
4. The bot doesn't answer /start: check in **Variables** that the token was pasted whole and without spaces, and that the deployment's status is **Active**.

## Updating the bot

**The bot's code.** When a new version is out:

- **Deployed with the button.** Railway checks by itself whether the template was updated and offers the update in your project. Accept it, and the bot redeploys. Want to manage the code yourself? In the service, **Settings → Source → Eject**: Railway makes a copy of the code in your GitHub, and from there it is the same as with a fork.
- **Deployed from your own fork.** Open the fork on GitHub: a bar at the top says «This branch is N commits behind». Press **Sync fork → Update branch**, and Railway redeploys the bot by itself.

All your sites and settings stay: they live in the database on the attached disk, not in the code. Going back to an earlier version: [HOSTING.en.md](HOSTING.en.md#rolling-back-a-version).

**The libraries the bot is built from update themselves** in the original repository and come to you with a new version. In your fork, if you have one, the same thing works. The repository already has the three files that do it:

- `.github/dependabot.yml`: once a week, on Saturdays, GitHub opens a pull request with the updates of all libraries;
- `.github/workflows/ci.yml`: the checks run on that PR automatically, a linter, the tests, `pip-audit` (a search for known vulnerabilities) and a search for secrets in the new commits;
- `.github/workflows/dependabot-automerge.yml`: waits for those checks and merges the PR only if all of them are green (patch and minor updates of the Python libraries and a new build of the same base image; major versions, a new Python in the image and the Actions wait for you). If a check fails, the PR stays open, and the bot's Sunday report says it is hanging there.

Railway sees the new commit in `main` and redeploys the bot; the version and the day of the update are a line in «⚙️ Settings», with no separate message. Once a week the bot also compares its own packages with a vulnerability database and tells you if something is unsafe.

One thing in a fork has to be done by hand: by default GitHub does not run Dependabot version updates in forks. Turn them on in the fork's settings (how exactly is in GitHub's documentation, «Enabling version updates on forks»). Branch rules are not needed: the robot waits for the tests itself and merges only what passed ruff, pytest and pip-audit. That catches breakage and known vulnerabilities, but not every malicious release. Against fresh releases there is a waiting period: Dependabot offers a library's version no sooner than 7 days after its release (a major one, 30), and a new build of the base image after 3 days. GitHub Actions are free in a public repository. (The branch rule «Require status checks to pass» for `main` is still useful: it won't let a red PR be merged by hand either.)

---

*Prefer your own server? If Docker is already installed, one command is enough: `curl -fsSL https://raw.githubusercontent.com/morgunovtech/Tofs_DevOps_bot/main/scripts/install.sh | sh`. It asks for the token, puts `.env` and `docker-compose.yml` into `~/tofs-devops` and starts the bot; run it again to update. By hand: the [README](../README.md#free-your-own-server-with-docker); in detail: [HOSTING.en.md](HOSTING.en.md).*
