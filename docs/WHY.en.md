# Why you need this

🇷🇺 [По-русски](WHY.md) · [README](../README.md) · [Setup click by click](SETUP.en.md) · [Everything it does](FEATURES.en.md)

You vibe-coded a service. Maybe over a weekend, maybe in one evening: a landing page, a pet project, a tool for yourself. It is deployed, it works, you are happy with it… and you stopped looking at it. From that moment your project has nobody on duty. **This bot takes that job.**

It doesn't shout, doesn't ask you to study dashboards and doesn't send ten emails a day. It is silent while all is well, writes in the morning only when something new needs you, and when something breaks it fixes what it can. A site that fell on Cloudflare Pages gets a rebuild at once, and the same alert says «🤖 Already did it myself: 🚀 …»; 2 and 5 minutes later it adds whether that helped. A crashed container or a full disk on your own server it fixes first and writes about second.

---

## What breaks silently, and how the bot catches it

Pet projects aren't killed by hackers. They are killed by silence: nobody looked, so nobody noticed.

**1. The site simply went down.** A deploy failed, the hosting limits ran out, the build broke. The classic: you hear about it a week later from a friend.
→ The bot checks every 5 minutes, and before waking you it checks again from outside servers: if the site is alive for the rest of the world, there is no false alarm. If it is really down, you get an alert with buttons to check again, rebuild or purge the cache, and with a deploy hook connected the bot starts the Cloudflare Pages rebuild itself and reports back. When the site returns, you get the outcome: it opens again, it was down for 12 minutes, from 14:03 to 14:15, the hosting answered with error 502, nothing to do.

**2. The SSL certificate was not renewed.** Auto-renewal «always worked», then quietly stopped, and the browser scares your visitors with a red screen.
→ The bot doesn't just count the days left. It watches that the certificate is *actually replaced* (by its serial number), and if that hasn't happened `SSL_RENEW_WARN_DAYS` (10) days before the expiry, the alert says so: auto-renewal looks broken. Long before the red screen.

**3. The domain expired.** Funny until it happens to you: the registrar's email went to spam, the card was no longer linked.
→ An RDAP check (the modern replacement for WHOIS) with reminders 30 / 14 / 7 / 3 / 1 days ahead, once per threshold, no spam.

**4. DNS changed without you.** A slip in the panel, curious hands or, at worst, a hijack.
→ The bot remembers the A/AAAA/CNAME/NS/MX records and tells you when they change. A change of nameservers is a critical alert that gets through mute and quiet hours.

**5. The backup stopped running.** The sneakiest failure of all, because it shows up as *nothing happening*. Cron is silent when all is well and just as silent when everything is broken.
→ A dead-man switch: one `curl` line at the end of the cron job, and the bot notices by itself that the backup did not report on time.

**6. The server's disk filled up.** Logs and Docker images pile up for months, then everything falls at once.
→ The bot watches the disk and writes when space is running out. With `AUTO_CLEANUP=1` and docker.sock mounted (only on your own server) it removes dangling images and build cache itself and reports what it removed and how much space there is now. A crashed container it restarts and says it is fixed, or wakes you if that didn't help.

**7. After a deploy half the site answers with errors.** The home page opens, the monitoring is happy, and the inner pages return 500.
→ An hourly sample of pages from sitemap.xml is checked for 5xx, and links are crawled every 6 hours. A broken link is a problem wherever it leads: your visitor hits a dead end on your page. What decides is certainty, not the domain: a 404 or a domain that no longer exists counts at once, a timeout or a 5xx only if the link still doesn't open three hours later, and a bot block (403/429) doesn't count.

**8. HTTP 200, and a white screen on the page.** The app crashed in such a way that the server politely returns 200 with an error text. The classic blind spot of any uptime monitoring.
→ A key phrase per site: an alert when something that must be on the page is gone, or when a stop phrase such as «Fatal error» appears.

---

## The second trouble: the site works, but nobody can find you

Uptime is half the job. The other half is **whether you can be found**: by search engines and, more and more, by AI agents.

**«I deployed the preview build with noindex.»** One careless deploy carries `<meta name="robots" content="noindex">` to production, and the site quietly starts dropping out of search. People usually notice a month later, from the traffic chart.
→ The bot checks the pages every day. A noindex on the home page is a 🔴 that rings the same day and gets through mute and quiet hours (but not through the «🔧 I'm fixing it» pause or planned maintenance). On inner pages it is a 🟠 in «🔎 Search and AI» and in the digest, without a separate message. Closed the site on purpose (a staging copy, not ready yet)? The button «🙈 Closed to search on purpose» under the alert, and the ban is no longer a 🔴; when you open the site, the bot says so once.

**The site is closed to AI bots, and you don't know it.** One checkbox in the bot protection, and for ChatGPT, Claude and Perplexity your site does not exist. Since July 2025 Cloudflare closes new domains to them by default.
→ The bot checks robots.txt and requests the home page signed as GPTBot, ClaudeBot and PerplexityBot. If such a request is refused while an ordinary one goes through, the block is by signature, and the bot tells you. Cloudflare also recognises the real bots by their address, and that cannot be seen from outside, so for sites on Cloudflare the bot does not promise «AI can see you»; it shows where to check that in the panel.

**Your site is an SPA, and without JavaScript it is empty.** AI crawlers hardly run JS. If the content appears only after the scripts, the page is empty for AI agents, however good it looks in a browser.
→ The bot measures how much text is visible without JavaScript and warns you when the site is invisible to AI. (Check yours: of our three test sites, two turned out to be like that.)

**You dropped out of the index and don't know it.** → With Google Search Console, Yandex.Webmaster and Bing Webmaster connected, the bot checks every day that the home page is in the index (for Bing, that the index has pages at all: its API has no «home page» flag), watches the problems Yandex and Bing see, and once a week shows how clicks and impressions changed.

Plus the routine nobody does by hand: title/description, canonical, h1, the OpenGraph preview, valid JSON-LD, soft-404. And only what needs action: the bot doesn't write «no robots.txt, never mind». When all is well, it is silent.

---

## The philosophy: as little involvement as possible

Everything above follows one principle: **you shouldn't have to think about infrastructure until it needs a decision**.

- **Silence is a signal.** Alerts come only when the *state changes*: broken, fixed, got worse. Nothing repeats until the situation changes, with one exception: a site that is down reminds you of itself.
- **One morning digest, if you want it.** Sites fine, a week without outages, search and AI: no obstacles, the server disk 41% used. Ten seconds, and you are free.
- **Quiet at night, if you decide so.** Quiet hours are off by default; turn them on with a preset in «⚙️ Settings → 🔕 Silence». Then whatever isn't critical waits until morning and comes as one digest: headlines, urgent first, details behind a button. 🔴 gets through mute and quiet hours.
- **It fixes what it can and says what it did.** The bot starts a Cloudflare Pages rebuild as soon as the site goes down and says so in the same alert; a container restart and a disk cleanup (optional, on your own server) it does first and reports afterwards. You get either «it broke, I fixed it, it works» or an alert with buttons when a person has to decide.
- **What matters doesn't get lost.** A site that is down reminds you at growing intervals, after 30, 60, 120 and 240 minutes and then every 4 hours, until it is back up. Nothing muted disappears: it arrives as a digest when the silence ends. An alert that falls into «🔧 I'm fixing it» or a maintenance window waits for its end and arrives if the problem is still there.

## Nice extras

- **Almost everything is run from the chat.** Add a site (or a TCP port, or a host to ping), change the digest time, set the interval and the key phrase of one site, set up a regular maintenance window «weekdays 02:00–04:00», turn on a public status page, add a heartbeat for a backup, pause a site before a big deploy: no SSH, no config files. Only the server's address and what you change once in a lifetime stay in `.env`. All you need to start is the bot's token: the first `/start` in a private chat makes you the admin.
- **The menu is the dashboard.** Open it, and the headline already answers: «✅ All is well». No digging through screens and charts just to be sure.
- **What isn't critical comes without a sound.** What is new in the morning, a renewed certificate, the week's results: they lie there until you open them. Only a 🔴, something that can't wait, and the news that the site opens again ring. To be woken only when a site goes down, press «🔔 «Site is down» only» next to «🔔 Wake me: everything critical». Silence by default is meant literally, down to the notification.
- **Sparklines ▂▃▂▅▂ where a chart would be too much**: the response-time trend in one line, in the details of the weekly report, and only for sites whose speed changed over the week.
- **Long checks don't pretend to have hung**: while an SEO audit or a link scan runs, a segment rolls along the message, ▰▱▱ → ▱▰▱ → ▱▱▰.
- **A picture of the page at a tap**: see the site with your own eyes without opening a browser. (An outside service takes the picture, api.microlink.io by default, so the page's address goes to it; on your own server the card has a picture only if a public address is set.)
- **The week's results** on Sundays, for peace of mind, in one message: how the sites did and how many things are waiting. Downtime over the month, search, and speed where it changed are behind the «📊 Details» button.
- **The bot looks after itself.** It cleans its own database, backs it up (a copy without the connection keys arrives in the owner's private chat once a week) and pings an external watchdog for as long as it keeps checking the sites and reaching Telegram. If the bot stops, hangs or loses Telegram, you will know that too.

---

This is not a replacement for Datadog and not corporate monitoring. It is an ops person for projects that don't have one and never will: personal sites, pet projects, services for friends. One click on Railway or one command on your own server (`scripts/install.sh`), one token, and your project has an employee who never sleeps, asks for nothing and speaks only to the point.

The name is Tofs.

The full list of features is in [FEATURES.en.md](FEATURES.en.md). How to start it is in the [README](../README.md), and if you and the terminal aren't on first-name terms, in the [step-by-step guide](SETUP.en.md).
