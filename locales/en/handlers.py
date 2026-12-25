"""English for handlers/* and main.py (see utils/i18n.py). Grouped by
module; a key is the Russian source string, byte for byte."""

from __future__ import annotations

STRINGS: dict[str, str] = {
    # ── handlers/setup.py: «🌍 Страны аудитории» ───────────────────────────
    "🌍 Страны аудитории: {now}": "🌍 Audience countries: {now}",
    "не выбраны": "none picked",
    "← Вторая точка": "← Second point",
    "Добавил": "Added",
    "Убрал": "Removed",
    "Не больше {limit} стран — сними одну": "No more than {limit} countries — take one off",
    "страны аудитории": "audience countries",
    "🌍 Страны аудитории\n\nОтметь страны, где живут посетители твоих сайтов. Раз в 30 минут я попрошу серверы check-host.net в этих странах открыть главную каждого сайта. Если у меня сайт открывается, а там — нет два раза подряд, пришлю 🔴: «не открывается из России».\n\nТуда уходит только адрес главной, без пути и параметров; внутренние адреса не уходят никогда. Серверы стоят в дата-центрах: блокировку только у домашних или мобильных провайдеров они могут не увидеть.\n\nСейчас: {now}. Не больше {limit} стран.":
        "🌍 Audience countries\n\nMark the countries your sites' visitors live in. Every 30 minutes I ask the check-host.net servers in these countries to open each site's home page. If the site opens for me but not there twice in a row, I send a 🔴: «does not open from Russia».\n\nOnly the home page's address goes there, without a path or parameters; internal addresses never do. The servers stand in data centres: a block applied only by home or mobile providers may not show there.\n\nNow: {now}. No more than {limit} countries.",
    # ── handlers/common.py ──────────────────────────────────────────────────
    "🏠 Главная": "🏠 Home",
    "🔄 Проверить снова": "🔄 Check again",
    "✖️ Отмена": "✖️ Cancel",
    "⛔ Доступ только для администратора.": "⛔ Only the administrator can do that.",
    "⛔ Доступ запрещён": "⛔ Access denied",
    "👥 Ты помощник: я присылаю тебе только «сайт лёг» и «снова работает», управляет ботом "
    "владелец. Перестать — /stop.":
        "👥 You are a helper: I send you only «site is down» and «up again»; the owner runs the bot. "
        "To stop — /stop.",
    "Здесь я не управляюсь: пиши мне в наш личный чат "
    "(или в группу из TELEGRAM_ADMIN_CHAT_ID).":
        "I cannot be controlled from here: write to me in our private chat "
        "(or in the group from TELEGRAM_ADMIN_CHAT_ID).",
    "Мной сейчас никто не может управлять: в .env задан TELEGRAM_ADMIN_CHAT_ID группы, "
    "но не задан TELEGRAM_ADMIN_USER_ID. Впиши туда свой числовой id (его покажет @userinfobot) "
    "и перезапусти бота.":
        "Nobody can control me right now: .env sets a group in TELEGRAM_ADMIN_CHAT_ID but no "
        "TELEGRAM_ADMIN_USER_ID. Put your numeric id there (@userinfobot shows it) and restart the bot.",
    "🔐 Этот адрес — как пароль: кто его знает, может выходить на связь вместо "
    "задачи. Не публикуй его и не клади в файлы репозитория.":
        "🔐 This address is like a password: whoever knows it can check in instead of the job. "
        "Do not publish it or put it in repository files.",
    "⚠️ Не смог удалить твоё сообщение с ключом — удали его сам. "
    "В группе для этого мне нужно право администратора «Удаление сообщений».":
        "⚠️ I could not delete your message with the key — delete it yourself. "
        "In a group I need the «Delete messages» admin right for that.",
    "⌛ Это нажатие пришло, пока я был выключен или перезапускался, — ничего не сделал. "
    "Если это ещё нужно, нажми кнопку снова.":
        "⌛ This tap arrived while I was off or restarting — I did nothing. "
        "If you still need it, tap the button again.",
    "Telegram просит подождать {sec} с — нажми ещё раз чуть позже":
        "Telegram asks to wait {sec} s — tap again a little later",
    "❌ Действие не удалось. Попробуй ещё раз чуть позже.": "❌ The action failed. Try again a little later.",
    "❌ Что-то пошло не так во время проверки.\nПопробуй ещё раз чуть позже.":
        "❌ Something went wrong during the check.\nTry again a little later.",
    "❌ Не получилось открыть экран. Попробуй ещё раз чуть позже.": "❌ Could not open the screen. Try again a little later.",
    "❌ Что-то пошло не так. Попробуй ещё раз чуть позже.": "❌ Something went wrong. Try again a little later.",
    # ── main.py ─────────────────────────────────────────────────────────────
    "TELEGRAM_BOT_TOKEN не задан — возьми токен у @BotFather и впиши его в .env":
        "TELEGRAM_BOT_TOKEN is not set — get a token from @BotFather and put it in .env",
    "TELEGRAM_BOT_TOKEN не похож на токен бота (цифры, двоеточие, буквы) — скопируй его у @BotFather целиком":
        "TELEGRAM_BOT_TOKEN does not look like a bot token (digits, a colon, letters) — copy it from @BotFather whole",
    "Telegram не принял TELEGRAM_BOT_TOKEN: токен отозван или скопирован не целиком — возьми новый у @BotFather":
        "Telegram rejected TELEGRAM_BOT_TOKEN: the token was revoked or not copied whole — get a new one from @BotFather",
    "🟠 Обновил схему базы без копии перед обновлением: не смог её сохранить ({reason}). Откат на прошлую "
    "версию потребует ночной копии из data/backups. Проверь место на диске с базой.":
        "🟠 I updated the database schema without a copy taken first: I could not save one ({reason}). Rolling back "
        "to the previous version would need a nightly copy from data/backups. Check the disk the database is on.",
    # ── handlers/start.py ───────────────────────────────────────────────────
    "Владельцем можно стать только в личном чате со мной: открой его и нажми Start. "
    "Группа для тревог задаётся переменными TELEGRAM_ADMIN_CHAT_ID и TELEGRAM_ADMIN_USER_ID.":
        "You can become the owner only in a private chat with me: open it and tap Start. "
        "A group for alerts is set with TELEGRAM_ADMIN_CHAT_ID and TELEGRAM_ADMIN_USER_ID.",
    "Я только что запустился — нажми /start ещё раз.": "I have just started — send /start again.",
    "Ночью с {start}:00 до {end}:00 не бужу — некритичное подожду до утра.":
        "From {start}:00 to {end}:00 I don't wake you — anything non-critical waits until morning.",
    "Тихих часов нет — можно включить в ⚙️ Настройках.": "No quiet hours — you can turn them on in ⚙️ Settings.",
    "Как я работаю:": "How I work:",
    "• Проверяю каждый сайт каждые {minutes} мин.": "• I check every site every {minutes} min.",
    "• Пишу только если что-то сломалось, и сразу говорю, что делать.":
        "• I write only when something broke, and say right away what to do.",
    "• Время — по поясу {zone}: у меня сейчас {now}. Если у тебя другое — ⚙️ Настройки → 🕐 Часовой пояс.":
        "• Times are in the {zone} zone: for me it is {now} now. If yours differs — ⚙️ Settings → 🕐 Time zone.",
    "🕐 Сменить часовой пояс": "🕐 Change the time zone",
    "Если сайт лёг, напишу в любое время": "If a site goes down, I write at any hour",
    " и напомню через {repeat} мин, потом всё реже (не чаще раза в 4 ч), пока не поднимется.":
        " and remind you after {repeat} min, then less and less often (at most once in 4 h) until it is back.",
    "✅ Готово: теперь, если сайт ляжет, я позвоню и тебе — и напишу, когда он снова заработает. "
    "Больше ничего присылать не буду, управляет ботом владелец. Перестать — /stop.":
        "✅ Done: from now on, if a site goes down, I ring you too — and write when it works again. "
        "I send nothing else; the owner runs the bot. To stop — /stop.",
    "Ты уже помощник — «сайт лёг» и «снова работает» приходят и тебе. Перестать — /stop.":
        "You are a helper already — «site is down» and «up again» reach you too. To stop — /stop.",
    "У владельца уже три помощника — больше нельзя. Попроси его убрать кого-нибудь.":
        "The owner already has three helpers — no more are allowed. Ask them to remove someone.",
    "Ссылка не сработала: она одноразовая и живёт сутки. Попроси у владельца новую.":
        "The link did not work: it is single-use and lives a day. Ask the owner for a new one.",
    "Это приглашение для помощника — перешли ссылку тому, кто подстрахует тебя.":
        "This invite is for a helper — forward the link to the person who will back you up.",
    "Открой эту ссылку в личном чате со мной.": "Open this link in a private chat with me.",
    "👥 {name} теперь получает «сайт лёг» и «снова работает». Убрать — ⚙️ Настройки → 👥 Помощники.":
        "👥 {name} now receives «site is down» and «up again». To remove — ⚙️ Settings → 👥 Helpers.",
    "Группа стала супергруппой — теперь пишу сюда. В .env замени TELEGRAM_ADMIN_CHAT_ID на <code>{chat_id}</code>.":
        "The group became a supergroup — I write here now. In .env replace TELEGRAM_ADMIN_CHAT_ID with <code>{chat_id}</code>.",
    "Ты владелец. Чтобы я помолчал — /mute 8h.": "You are the owner. To make me quiet — /mute 8h.",
    "Больше не присылаю тревоги. Вернуться можно по новой ссылке от владельца.":
        "I no longer send you alerts. A new link from the owner brings you back.",
    "👥 {name} больше не получает «сайт лёг» и «снова работает».": "👥 {name} no longer receives «site is down» and «up again».",
    "🔑 Ты стал администратором этого бота — все отчёты и тревоги будут приходить сюда.":
        "🔑 You are now the administrator of this bot — every report and alert comes here.",
    # ── handlers/menu.py ────────────────────────────────────────────────────
    "сертификат": "certificate",
    "домен": "domain",
    "{what} истёк": "{what} expired",
    "{what} через {days} дн.": "{what} in {days} d",
    "ждёт первой проверки": "waiting for the first check",
    "не могу проверить: {why}": "cannot check: {why}",
    "закрыт от поиска": "closed to search",
    "{n} {obstacles} в поиске": "{n} search {obstacles}",
    "чинится, ": "being fixed, ",
    "открывается": "opens",
    "почты нет": "no mail",
    " · проверено в {time}": " · checked at {time}",
    "✅ Всё в порядке": "✅ All is well",
    "не запустилась, работаю на прежней": "did not start, running the previous one",
    "➕ Добавить первый сайт": "➕ Add the first site",
    "⚙️ Настройки": "⚙️ Settings",
    "👋 Пока ни за чем не слежу. Добавь первый сайт — и я начну проверять его каждые {minutes} мин и напишу, "
    "только если что-то сломается. Там же можно добавить бота или задачу по расписанию: скажу, если замолчит.":
        "👋 I am not watching anything yet. Add the first site — I will check it every {minutes} min and write "
        "only if something breaks. A bot or a scheduled job can be added there too: I will say if it goes silent.",
    "не работает": "not working",
    "подожди: сервис чужой, ключа у него нет — скажу, когда заработает": "wait: the service is not yours and has no key — I will say when it works again",
    "Docker на сервере бота": "Docker on the bot's server",
    "не отвечает — контейнеры не перезапускаю": "no answer — containers are not restarted",
    "перезапусти контейнер бота: docker compose up -d": "restart the bot's container: docker compose up -d",
    "не найден в Docker": "not found in Docker",
    "проверь имя контейнера: docker ps -a": "check the container's name: docker ps -a",
    "контейнер не работает, перезапуск не помог": "the container is down, a restart did not help",
    "посмотри лог контейнера: docker logs {name}": "look at the container's log: docker logs {name}",
    "Google не показывает сайт в поиске": "Google does not show the site in search",
    "Google считает главной копией другой адрес": "Google takes another address for the main copy",
    "Google нашёл замечания к разметке": "Google has remarks on the markup",
    "не подтверждён в Яндекс.Вебмастере": "not verified in Yandex Webmaster",
    "Яндекс видит проблемы на сайте": "Yandex sees problems on the site",
    "не подтверждён в Bing Webmaster": "not verified in Bing Webmaster",
    "Bing не держит сайт в индексе": "Bing does not keep the site in its index",
    "Bing видит ошибки обхода": "Bing sees crawl errors",
    "Bing не может прочитать sitemap": "Bing cannot read the sitemap",
    "открой «🔍 Подробно»: там написано, что исправить, и есть нужные кнопки": "open “🔍 Details”: it says what to fix and has the buttons for it",
    "подключи сокет Docker к контейнеру бота — «🔍 Подробно» покажет как": "mount the Docker socket into the bot's container — “🔍 Details” shows how",
    "открой доступ к сокету: ALLOW_ROOT_GROUP_SOCKET=1 в .env или socket-proxy": "give access to the socket: ALLOW_ROOT_GROUP_SOCKET=1 in .env, or a socket-proxy",
    "адрес можно захватить: запись ведёт на {target}": "anyone can take this address over: the record points to {target}",
    "удали запись в DNS у Cloudflare или создай у себя то, на что она ведёт": "delete the DNS record in Cloudflare, or create what it points to in your own account",
    "код влит, но не выложен": "the code is merged but not deployed",
    "запусти деплой ещё раз и посмотри, почему упал прошлый": "run the deploy again and see why the last one failed",
    "это ты — нажми «✅ Это я» под моим сообщением; не ты — смени пароль Cloudflare и удали лишние токены": "it was you — press “✅ It was me” under my message; it was not — change the Cloudflare password and delete the extra tokens",
    "Пакеты этого бота": "This bot's packages",
    "есть известные уязвимости": "known vulnerabilities",
    "слей PR от Dependabot, когда он появится: {names}": "merge Dependabot's PR when it appears: {names}",
    "заканчивается пробный период": "the trial is ending",
    "перейди на Hobby; уже на нём — нажми «✅ Уже на Hobby» под моим сообщением": "move to Hobby; already on it — press “✅ Already on Hobby” under my message",
    "{what} и ещё {n}": "{what} and {n} more",
    "запись {rtype} не отвечает": "the {rtype} record does not answer",
    "запись {rtype} пропала": "the {rtype} record is gone",
    "запись {rtype} изменилась": "the {rtype} record has changed",
    "проверь записи у регистратора; дело закроется само, когда DNS ответит": "check the records at the registrar; this closes by itself once DNS answers",
    "менял сам — нажми «Сделал»; не менял — верни прежнее у регистратора: {old}": "your own change — press “Done”; not yours — put the old value back at the registrar: {old}",
    "Еженедельная копия базы": "The weekly database copy",
    "не отправилась": "was not sent",
    "скачай её кнопкой в «💾 Копии»": "download it with the button in “💾 Copies”",
    "Проверки бота": "The bot's own checks",
    "не работает: {names}": "not working: {names}",
    "перезапусти бота; не поможет — причина в его логе": "restart the bot; if that does not help, the reason is in its log",
    "не на постоянном диске: обновление сотрёт настройки": "not on a persistent disk: an update will erase the settings",
    "в Railway: правый клик по сервису → Attach Volume → /app/data": "in Railway: right-click the service → Attach Volume → /app/data",
    "пропущено записей: {n} — о них не напомню": "entries skipped: {n} — no reminders for them",
    "Обновления этого бота": "This bot's updates",
    "не встали сами, тесты не прошли: {names}": "did not install by themselves, the tests failed: {names}",
    "ждут твоего решения: {names}": "wait for your decision: {names}",
    "открой PR и посмотри, что упало": "open the PR and see what failed",
    "открой PR, прочитай, что поменялось, и нажми Merge": "open the PR, read what has changed and press Merge",
    "сверка с GitHub": "the GitHub check",
    "пропали репозитории: {names}": "repositories are gone: {names}",
    "если это не ты — проверь доступы аккаунта": "if it was not you, check who has access to the account",
    "тесты не прошли на основной ветке: {names}": "tests failed on the main branch: {names}",
    "открой последний коммит и посмотри, что красное": "open the last commit and see what is red",
    "уязвимые пакеты: {names}": "vulnerable packages: {names}",
    "открой вкладку Security: обычно лечится обновлением пакета": "open the Security tab: usually a package update fixes it",
    "PR висят дольше недели: {names}": "PRs open for over a week: {names}",
    "влей или закрой": "merge or close them",
    "проверь на машине, почему отчёт не отправляется: сама она на связи": "check on the machine why the report is not sent: the machine itself is in touch",
    "Адреса": "Addresses",
    "адреса без присмотра: {listing}": "addresses nobody watches: {listing}",
    "добавь их через «➕ Добавить сайт» или ответь «🚫 Не надо»": "add them with «➕ Add a site» or answer «🚫 Not needed»",
    "записи ведут в никуда: {listing}": "records that lead nowhere: {listing}",
    "остались записи почтовых сервисов, которыми ты не пользуешься: {listing}": "records of mail services you do not use are still there: {listing}",
    "удали их в настройках DNS": "delete them in the DNS settings",
    "Убрал из дел": "Taken off the list",
    "… и ещё {n}": "… and {n} more",
    "📅 Сроки": "📅 Deadlines",
    "⏳ Первая проверка через минуту": "⏳ First check in a minute",
    "⏳ Жду первой связи": "⏳ Waiting for the first check-in",
    "⏳ Жду первой проверки": "⏳ Waiting for the first check",
    "не молчу, кнопка — на 🏠 Главной": "not muted, the button is on 🏠 Home",
    "пока ни одного — добавь первый на 🏠 Главной": "none yet — add the first one on 🏠 Home",
    "боты и задачи": "bots and jobs",
    "сколько страниц в индексе Bing, ошибки обхода и карта сайта": "how many pages Bing has in its index, crawl errors and the sitemap",
    "если важно, чтобы сайт находили ChatGPT и Copilot: они ищут по индексу Bing": "if it matters that ChatGPT and Copilot find the site: they search Bing's index",
    "скажу, если бэкап, рассылка или другой бот молча перестанет работать": "I tell you when a backup, a newsletter or another bot quietly stops working",
    "если у тебя есть задачи по расписанию или другие боты": "if you have scheduled jobs or other bots",
    "упавшие контейнеры перезапущу сам; очистка диска — по желанию": "I restart crashed containers myself; disk cleanup is optional",
    "если бот стоит на твоём сервере рядом с сайтами": "if the bot runs on your own server next to the sites",
    "⚙️ Настройки сайта: {label}": "⚙️ Site settings: {label}",
    "🔕 Молчу до {time}": "🔕 Quiet until {time}",
    "плановые работы": "planned maintenance",
    "тихие часы": "quiet hours",
    "🌐 Сайты": "🌐 Sites",
    "➕ Сайт": "➕ Site",
    "Нечего отменять — этот шаг уже закрыт": "Nothing to cancel — this step is already closed",
    "Отменено": "Cancelled",
    # ── handlers/blocks.py (the backup line of the main screen) ────────────
    "первая — сегодня ночью": "the first one tonight",
    "⏳ Резервная копия базы — первую сделаю сегодня ночью.": "⏳ Database backup — I make the first one tonight.",
    "последняя {when}": "last one {when}",
    "🟠 Резервная копия базы — последняя {when}: ночные копии не делаются. Чаще всего кончилось место на диске.":
        "🟠 Database backup — the last one {when}: the nightly copies are not being made. Most often the disk is full.",
    "по воскресеньям присылаю тебе в личку — без ключей подключений":
        "on Sundays I send it to you in private — without the connection keys",
    "✅ Резервная копия базы — {when}. Делаю каждую ночь, {weekly}.": "✅ Database backup — {when}. Made every night, {weekly}.",
    # ── handlers/mail.py (the mail line of the main screen) ────────────────
    "почтовый сервер": "mail server",
    "ещё не проверял": "not checked yet",
    "не принимает письма": "does not accept mail",
    " и ещё {n} {obstacles}": " and {n} more {obstacles}",
    # ── handlers/about.py ───────────────────────────────────────────────────
    "🔌 Что можно подключить": "🔌 What can be connected",
    "🔌 <b>Что можно подключить</b> — всё необязательно, я работаю и без этого.":
        "🔌 <b>What can be connected</b> — all optional, I work without it.",
    "<i>Что даёт → кому нужно</i>": "<i>What it gives → who needs it</i>",
    " ⚠️ подключено, но не отвечает": " ⚠️ connected, but not answering",
    " 🟠 подключено, но не работает": " 🟠 connected, but not working",
    " ✅ подключено": " ✅ connected",
    "перед тревогой «сайт лёг» перепроверю с серверов check-host.net в других странах; по желанию — "
    "скорость из страны твоей аудитории":
        "before a «site is down» alert I re-check from check-host.net servers in other countries; optionally — "
        "the speed from your audience's country",
    "почти всем: меньше ложных тревог. Бесплатный сервис check-host.net, ему уходят адреса сайтов":
        "almost everyone: fewer false alarms. The free check-host.net service; it receives the sites' addresses",
    "🌐 Вторая точка": "🌐 Second point",
    "🛡 Внешний сторож": "🛡 External watchdog",
    "healthchecks.io напишет тебе, если перестану работать я сам": "healthchecks.io writes to you if I myself stop working",
    "всем: иначе моё молчание может значить, что я упал. Бесплатно": "everyone: otherwise my silence may mean I am down. Free",
    "🛡 Сторож": "🛡 Watchdog",
    "🔎 Google Search Console": "🔎 Google Search Console",
    "в тот же день скажу, если главная выпала из поиска Google; клики и показы — в отчёте за неделю":
        "the same day I tell you if the homepage dropped out of Google; clicks and impressions in the weekly report",
    "если клиенты приходят из поиска Google": "if customers come from Google search",
    "🔎 Search Console": "🔎 Search Console",
    "🔎 Яндекс.Вебмастер": "🔎 Yandex.Webmaster",
    "сколько страниц в поиске Яндекса, ИКС и проблемы, которые видит Яндекс":
        "how many pages are in Yandex search, the site quality index and the problems Yandex sees",
    "если твоя аудитория ищет через Яндекс": "if your audience searches with Yandex",
    "🔎 Вебмастер": "🔎 Webmaster",
    "⚡ Скорость у посетителей": "⚡ Speed for visitors",
    "сколько реальные посетители в Chrome ждут твой сайт — по данным Google; станет медленно — скажу":
        "how long real Chrome visitors wait for your site — from Google's data; I say when it gets slow",
    "если у сайта заметный трафик: о небольших сайтах Google данных не собирает":
        "if the site has noticeable traffic: Google collects no data on small sites",
    "⚡ Скорость": "⚡ Speed",
    "☁️ Cloudflare и хостинг": "☁️ Cloudflare and hosting",
    "кнопки «передеплой» и «сброс кэша» прямо в тревоге, упавший сайт перезапущу сам; позвоню, если в аккаунте удалили запись DNS, сменили SSL или вошли с нового адреса, и найду опубликованное без присмотра":
        "«redeploy» and «purge cache» buttons right in the alert; a down site I redeploy myself; I ring when a DNS record is deleted, the SSL mode changes or someone logs in from a new address, and I find what is published but not watched",
    "если сайт на Cloudflare или у хостинга есть deploy hook": "if the site is on Cloudflare or the hosting has a deploy hook",
    "☁️ Cloudflare": "☁️ Cloudflare",
    "🐙 GitHub": "🐙 GitHub",
    "по воскресеньям — что прибрать в репозиториях: старые PR, лишние ветки, красный CI":
        "on Sundays — what to tidy in the repositories: old PRs, stray branches, red CI",
    "если код сайтов лежит на GitHub": "if the sites' code lives on GitHub",
    "🌐 Статус-страница": "🌐 Status page",
    "публичная страница «всё работает» с аптаймом и бейджи для README": "a public «all systems go» page with uptime, and badges for the README",
    "если хочешь показывать клиентам или команде, что всё в порядке": "if you want to show customers or the team that all is well",
    # ── handlers/alerts.py ──────────────────────────────────────────────────
    "🚀 Да, пересобрать": "🚀 Yes, rebuild",
    "🚀 Пересобрать {label}? Cloudflare Pages выложит то, что сейчас лежит в ветке сайта, сборка займёт 1–2 минуты.":
        "🚀 Rebuild {label}? Cloudflare Pages will publish what is in the site's branch right now; the build takes 1–2 minutes.",
    "🧹 Да, сбросить кэш": "🧹 Yes, purge the cache",
    "🧹 Сбросить кэш Cloudflare для {host}? Первые посетители после сброса пойдут мимо кэша прямо на сервер сайта.":
        "🧹 Purge the Cloudflare cache for {host}? The first visitors after the purge go past the cache straight to the site's server.",
    "Я уже пересобирал его сам в {done}.": "I already rebuilt it myself at {done}.",
    "Не понял действие": "Unknown action",
    "Запускаю…": "Starting…",
    "Сайт не найден или убран из мониторинга — ничего не делаю.": "The site is not found or no longer monitored — doing nothing.",
    "⌛ Этот вопрос устарел — нажми кнопку под тревогой ещё раз.": "⌛ This question is outdated — tap the button under the alert again.",
    "⏳ Не запускаю второй раз: {why}.": "⏳ Not starting it a second time: {why}.",
    "⏳ Запускаю пересборку…": "⏳ Starting the rebuild…",
    "⏳ Сбрасываю кэш…": "⏳ Purging the cache…",
    "Все сайты из этой тревоги уже открываются": "Every site from this alert opens already",
    "Тревога устарела — открой «📋 Дела»": "The alert is outdated — open «📋 To do»",
    "Понял, молчу {length}": "Got it, quiet for {length}",
    "🔧 Понял, ты чинишь: {items}. {capitalize} не пишу про них, проверки продолжаются. Поднимутся раньше — сразу напишу и сниму тишину.":
        "🔧 Got it, you are fixing: {items}. {capitalize} of silence about them, the checks go on. If they come back sooner — I write at once and lift the silence.",
    "\n\nНомер — что делать с этим сайтом: «🔧 Я чиню», «🔄 Проверить снова», «✓ Закрыть».":
        "\n\nA number — what to do with that site: «🔧 I'm fixing it», «🔄 Check again», «✓ Close».",
    "Сайт не найден или убран из мониторинга": "The site is not found or no longer monitored",
    "Уже проверяю — ответ будет в чате": "Checking already — the answer comes to the chat",
    "Сайт сейчас работает — пауза не нужна. Чинишь что-то другое — поставь паузу на карточке сайта.":
        "The site works right now — no pause needed. Fixing something else — set the pause on the site's card.",
    "🔧 Понял, ты чинишь {label}. {capitalize} не пишу про него, проверки продолжаются. Поднимется раньше — сразу напишу и сниму тишину.":
        "🔧 Got it, you are fixing {label}. {capitalize} of silence about it, the checks go on. If it comes back sooner — I write at once and lift the silence.",
    "✖️ Хорошо, ничего не делаю.": "✖️ All right, doing nothing.",
    "Неизвестное действие": "Unknown action",
    "⏳ Проверяю {label}…": "⏳ Checking {label}…",
    "✅ {label} сейчас открывается{speed}.": "✅ {label} opens right now{speed}.",
    "✅ {label} сейчас отвечает{speed}.": "✅ {label} answers right now{speed}.",
    "⚠️ {label}: проверить сейчас не могу — {why}.": "⚠️ {label}: cannot check right now — {why}.",
    "🔴 {label} всё ещё не открывается: {why}.": "🔴 {label} still does not open: {why}.",
    "Здесь нет страницы, которую можно сфотографировать: это API или порт": "There is no page to photograph here: it is an API or a port",
    "📸 Делаю снимок — до нескольких минут": "📸 Taking a screenshot — up to a few minutes",
    "❌ Не получилось сделать снимок {host}: {reason}.": "❌ Could not take a screenshot of {host}: {reason}.",
    # ── handlers/automation.py ──────────────────────────────────────────────
    "🚀 Пересобираю сайт, когда он падает": "🚀 I rebuild the site when it goes down",
    "🔁 Перезапускаю контейнеры {names}": "🔁 I restart the containers {names}",
    "🧹 Чищу docker, когда диск заполнен": "🧹 I clean docker when the disk is full",
    "🤖 Что делаю сам": "🤖 What I do by myself",
    "вкл": "on",
    "выкл": "off",
    "выключить": "turn off",
    "включить": "turn on",
    "Сейчас ничего: нет deploy hook и нет доступа к Docker.": "Nothing right now: no deploy hook and no access to Docker.",
    "до включения": "until turned on",
    "до {time}": "until {time}",
    "⏸ Сейчас всё остановлено {when}.": "⏸ Everything is paused {when}.",
    "▶️ Включить снова": "▶️ Turn on again",
    "⏸ Остановить на 2 часа": "⏸ Pause for 2 hours",
    "⏹ До включения": "⏹ Until turned on",
    "\nПоследнее:": "\nLatest:",
    "сам": "by myself",
    "по кнопке": "by a button",
    "выполняю…": "running…",
    "← К подключениям": "← Connections",
    "← Что можно подключить": "← What can be connected",
    "Остановил": "Paused",
    "⏸ Ничего не делаю сам {words}: не пересобираю, не перезапускаю, не чищу. Включить: ⚙️ Настройки → 🔌 Подключения → 🤖 Что делаю сам.":
        "⏸ Doing nothing by myself {words}: no rebuilds, no restarts, no cleanup. To turn on: ⚙️ Settings → 🔌 Connections → 🤖 What I do by myself.",
    "2 часа": "for 2 hours",
    "Включил": "Turned on",
    "Готово": "Done",
    # ── handlers/blocks.py ──────────────────────────────────────────────────
    "Сроков пока нет.": "No deadlines yet.",
    "Ботов и задач по расписанию пока нет. Добавь — и я скажу, если они замолчат.": "No bots or scheduled jobs yet. Add one — and I will say if it goes silent.",
    "🟠 Новая версия бота не запустилась — работаю на прежней. Лог сборки — в сообщении «Новая версия бота не запустилась».":
        "🟠 The new bot version did not start — running the previous one. The build log is in the «New bot version did not start» message.",
    "🛡 Подключить сторожа": "🛡 Connect a watchdog",
    "💾 Скачать копию базы": "💾 Download a database copy",
    "➕ Бот или задача": "➕ Bot or job",
    "Делаю копию…": "Making a copy…",
    "💾 Копия базы бота на {time}: сайты, настройки, история. Ключей подключений и секретов в ней нет. Чтобы восстановить — пришли мне этот файл.":
        "💾 A copy of the bot's database as of {time}: sites, settings, history. It holds no connection keys or secrets. To restore — send me this file.",
    "❌ Копию не прислал: {problem}.": "❌ Did not send the copy: {problem}.",
    "💾 Прислал копию тебе в личку.": "💾 Sent the copy to you in private.",
    "Этот бот больше ничего не присылает": "This bot no longer sends anything",
    ", {duration} назад": ", {duration} ago",
    "{status_title} · от {name}{ago}": "{status_title} · from {name}{ago}",
    "Подробности — графики, тревоги, безопасность аккаунтов — в самом {name}.": "The details — charts, alerts, account security — are in {name} itself.",
    "↗️ Открыть {name}": "↗️ Open {name}",
    "← Для посетителей": "← For visitors",
    "🗑 Да, удалить": "🗑 Yes, delete",
    # ── handlers/heartbeats.py ──────────────────────────────────────────────
    "🤖 Это бот или сервис": "🤖 It is a bot or a service",
    "🗓 Это задача по расписанию": "🗓 It is a scheduled job",
    "Выходит на связь {rhythm}. Замолчит — напишу.": "Checks in {rhythm}. If it goes silent — I write.",
    "🔴 На связи, но в отчёте 🔴 — пока он там, «{n}» не говорит, что всё в порядке.":
        "🔴 In touch, but its report has a 🔴 — while it is there, «{n}» does not say all is well.",
    "Выходит на связь {rhythm}. Уйдёт 🔴 — напишу.": "Checks in {rhythm}. When the 🔴 is gone — I write.",
    "🟠 {state} — а должна завершаться {rhythm}.": "🟠 {state} — though it should finish {rhythm}.",
    "Отчёт приходит — значит, «{n}» работает, но сама работа не доходит до конца. Посмотри её лог и запусти вручную.":
        "Its report comes — so «{n}» runs, but the work itself does not get to the end. Look at its log and run it by hand.",
    "🔗 Как подключена": "🔗 How it is connected",
    "🟠 {n}, а выходит на связь {rhythm}.": "🟠 {n}, though it checks in {rhythm}.",
    "Обычно это значит, что задача не запустилась или упала, не дойдя до конца. Проверь её. Если меняли адрес для отметок — подключи заново.":
        "This usually means the job did not run or crashed before the end. Check it. If the check-in address was changed — connect it again.",
    "🔗 Подключить заново": "🔗 Connect again",
    "{icon} Пока не выходит на связь · жду {rhythm}": "{icon} Has not checked in yet · expecting it {rhythm}",
    "Я жду, что «{n}» будет выходить со мной на связь {rhythm} — так я узнаю, что работа запустилась и дошла до конца. Связи ещё не было: похоже, не подключили.":
        "I expect «{n}» to check in with me {rhythm} — that is how I learn the work ran and finished. It has not happened yet: it seems not connected.",
    "Что такое «{n}» у тебя?": "What is «{n}» for you?",
    "⚠️ Выходит на связь по старому адресу, общему для всех задач. Он работает, но лучше заменить его на собственный адрес задачи — он за кнопкой «🔗» ниже: тогда утечка одной строки не откроет остальные.":
        "⚠️ Checks in through the old address shared by every job. It works, but the job's own address is better — it is behind the «🔗» button below: then one leaked line does not expose the rest.",
    "🗑 Такой задачи нет — убрать": "🗑 No such job — remove it",
    "🗑 Убрать": "🗑 Remove",
    "🌍 Как задать адрес": "🌍 How to set the address",
    "Задачи больше нет": "The job is gone",
    "🔑 Адрес мог утечь — сменить": "🔑 The address may have leaked — change it",
    "← Назад": "← Back",
    "🤖 {name}\n\nЧто такое «{name}» у тебя?": "🤖 {name}\n\nWhat is «{name}» for you?",
    "🤖 Подключить «{name}»\n\n{not_public_note}Дай этому боту адрес — нажми на него, он скопируется:\n{url_line}\n\nБот должен открывать его каждый раз, когда удачно поработал. В его настройках такое поле обычно называется <code>HEALTHCHECK_URL</code>, <code>HEARTBEAT_URL</code> или «Ping URL».\n\n{HEARTBEAT_SECRET_NOTE}\n\nКак только связь появится, строка на главном экране станет ✅.":
        "🤖 Connect «{name}»\n\n{not_public_note}Give this bot the address — tap it to copy:\n{url_line}\n\nThe bot must open it every time it has done its work well. In its settings such a field is usually called <code>HEALTHCHECK_URL</code>, <code>HEARTBEAT_URL</code> or «Ping URL».\n\n{HEARTBEAT_SECRET_NOTE}\n\nAs soon as it checks in, its line on the main screen turns ✅.",
    "🗓 Подключить «{name}»\n\n{not_public_note}В самом конце задача должна открыть адрес — нажми на него, он скопируется:\n{url_line}\n{HEARTBEAT_SECRET_NOTE}\n\nГде задача запускается:\n• <b>GitHub Actions</b> — адрес в файл workflow не вставляй: репозиторий читают другие. В репозитории: Settings → Secrets and variables → Actions → New repository secret, имя <code>HEARTBEAT_URL</code>, значение — адрес выше. Последний шаг workflow:\n{GITHUB_STEP}\n• <b>cron на своём сервере</b> — допиши в конец строки задачи:\n<code>&& curl -fsS {url}</code>\n• <b>Планировщик хостинга</b> (Railway Cron, Render…) — положи адрес в переменную окружения сервиса <code>HEARTBEAT_URL</code> и допиши в конец команды <code>&& curl -fsS \"$HEARTBEAT_URL\"</code>; в render.yaml и railway.json адрес не пиши.\n\nЗадача упадёт раньше — адрес не откроется, и я напишу. Как только связь появится, строка на главном экране станет ✅.":
        "🗓 Connect «{name}»\n\n{not_public_note}At its very end the job must open the address — tap it to copy:\n{url_line}\n{HEARTBEAT_SECRET_NOTE}\n\nWhere the job runs:\n• <b>GitHub Actions</b> — do not put the address into the workflow file: others read the repository. In the repository: Settings → Secrets and variables → Actions → New repository secret, name <code>HEARTBEAT_URL</code>, value — the address above. The last step of the workflow:\n{GITHUB_STEP}\n• <b>cron on your own server</b> — append to the end of the job's line:\n<code>&& curl -fsS {url}</code>\n• <b>The hosting's scheduler</b> (Railway Cron, Render…) — put the address into the service's environment variable <code>HEARTBEAT_URL</code> and append <code>&& curl -fsS \"$HEARTBEAT_URL\"</code> to the command; do not write the address in render.yaml or railway.json.\n\nIf the job fails earlier, the address is not opened and I write. As soon as it checks in, its line on the main screen turns ✅.",
    "🤖 Бот или задача по расписанию\n\nСамая коварная поломка бэкапа, выгрузки или другого бота — тишина: он молча перестаёт работать, и никто не замечает. Добавь его сюда — он будет выходить со мной на связь после каждого запуска, а замолчит — я напишу.\n\nКак назвать? Латиницей, коротко: например <code>socialbot</code> или <code>site-backup</code>.":
        "⏰ A bot or a scheduled job\n\nThe sneakiest failure of a backup, an export or another bot is silence: it quietly stops working, and nobody notices. Add it here — it will check in with me after every run, and if it goes silent — I write.\n\nWhat to call it? Latin letters, short: <code>socialbot</code> or <code>site-backup</code>, for example.",
    "Только латиница, цифры и дефис, до 20 символов. Попробуй ещё раз:": "Latin letters, digits and a hyphen only, up to 20 characters. Try again:",
    "Больше {MAX_HB_JOBS} задач добавить нельзя — удали ненужные.": "No more than {MAX_HB_JOBS} jobs can be added — remove the ones you don't need.",
    "«{name}» уже есть — выходит на связь {rhythm}.": "«{name}» exists already — it checks in {rhythm}.",
    "Открыть её": "Open it",
    "Как часто «{name}» будет выходить на связь?": "How often will «{name}» check in?",
    "Не добавил. {again}": "Not added. {again}",
    "Добавил ✅": "Added ✅",
    "✅ «{name}» под присмотром и уже на главном экране.\n\nОсталось подключить. Что такое «{name}»?":
        "✅ «{name}» is under watch and already on the main screen.\n\nIt remains to connect it. What is «{name}»?",
    "🗑 Да, не ждать": "🗑 Yes, stop expecting it",
    "Оставить": "Keep",
    "Перестать ждать «{name}»? Если она сломается, я не узнаю.": "Stop expecting «{name}»? If it breaks, I will not know.",
    "Ок, оставил": "OK, kept",
    "Удалил «{name}» — больше не жду": "Removed «{name}» — no longer expecting it",
    "Её уже нет": "It is gone already",
    "🗑 «{name}» больше не жду.": "🗑 No longer expecting «{name}».",
    "Её уже нет.": "It is gone already.",
    "Удалил": "Removed",
    "\n\nОна была записана в переменной <code>HEARTBEAT_JOBS</code> на сервере бота. Там она может остаться — я её больше не жду.":
        "\n\nIt was written in the <code>HEARTBEAT_JOBS</code> variable on the bot's server. It may stay there — I no longer expect it.",
    "🗑 «{name}» больше не жду.{note}": "🗑 No longer expecting «{name}».{note}",
    # ── handlers/incidents.py ───────────────────────────────────────────────
    "{head}✅ Сейчас всё работает — открытых проблем нет.": "{head}✅ Everything works right now — no open problems.",
    "{head}{icon} Что сейчас не так ({n}):": "{head}{icon} What's wrong right now ({n}):",
    "{n}. {icon} {incident}\n   <i>с {time}</i>": "{n}. {icon} {incident}\n   <i>since {time}</i>",
    "\nНомер — что это значит и что делать; там же «🔧 Я чиню» и «✓ Закрыть». 🔴 — нужно действие сейчас, 🟠 — не сегодня.":
        "\nA number — what it means and what to do; «🔧 I'm fixing it» and «✓ Close» are there too. 🔴 — act now, 🟠 — not today.",
    "🗑 Закрыть все": "🗑 Close all",
    "закрыта {time}": "closed {time}",
    "с {time}": "since {time}",
    "✅ Было: {incident}": "✅ Was: {incident}",
    "<i>Эта проблема уже закрыта — шаги на случай, если повторится.</i>": "<i>This problem is closed already — the steps in case it comes back.</i>",
    "🔗 Ссылки": "🔗 Links",
    "🔧 Я чиню, час тишины": "🔧 I'm fixing it, an hour of silence",
    "🔗 Открыть панель {registrar}": "🔗 Open the {registrar} panel",
    "🌍 К сайту": "🌍 To the site",
    "✓ Закрыть": "✓ Close",
    "← Что не так": "← What's wrong",
    "Этой проблемы уже нет в списке": "This problem is no longer in the list",
    "🗑 Да, закрыть все": "🗑 Yes, close all",
    "Закрыть все открытые проблемы ({n})?\n\nЛежащие сайты я сначала проверю: что всё ещё не открывается, останется в списке. Остальное, если оно настоящее, следующая проверка откроет снова — 🔴 со звонком.":
        "Close all open problems ({n})?\n\nI check the down sites first: what still does not open stays in the list. The rest, if it is real, the next check reopens — 🔴 with a ring.",
    "Подтверждение устарело — открой список и нажми ещё раз": "The confirmation is outdated — open the list and tap again",
    "Проверяю лежащие сайты…": "Checking the down sites…",
    "🗑 Закрыл {closed}.": "🗑 Closed {closed}.",
    " Не закрыл — всё ещё не открываются: ": " Not closed — still down: ",
    "Уже закрыта": "Closed already",
    "Проверяю, открывается ли…": "Checking whether it opens…",
    "Закрыл ✅": "Closed ✅",
    "🔴 Не закрываю: {label} всё ещё не открывается ({why}). Закрою сам, когда поднимется; чинишь — нажми «🔧 Я чиню», и я замолчу.\n\n{explain_text}":
        "🔴 Not closing: {label} still does not open ({why}). I close it myself when it is back; fixing it — tap «🔧 I'm fixing it» and I go quiet.\n\n{explain_text}",
    "✅ Закрыл: {label} открывается.": "✅ Closed: {label} opens.",
    "Эта проблема уже закрыта": "This problem is closed already",
    "Не напоминаю": "Not reminding",
    "👀 Понял: больше не напоминаю про {incident}. Когда поднимется — напишу.": "👀 Got it: no more reminders about {incident}. When it is back — I write.",
    # ── handlers/links.py ───────────────────────────────────────────────────
    "Сайт не найден — список сайтов изменился. Открой меню заново.": "The site is not found — the site list changed. Open the menu again.",
    "🔌 {label} — API-проверка: страниц со ссылками у неё нет.": "🔌 {label} is an API check: it has no pages with links.",
    "← К сайту": "← To the site",
    "Проверяю ссылки на {label}…\n(обычно до 30 секунд)": "Checking the links on {label}…\n(usually up to 30 seconds)",
    "❌ Не смог проверить {label}: {why}": "❌ Could not check {label}: {why}",
    "⚠️ На {label} {n} {words} из {checked} не {words2} с первого раза — похоже на временный сбой, перепроверю при следующем обходе.":
        "⚠️ On {label} {n} of {checked} {words} did not open at the first try — looks like a temporary failure, I will re-check on the next crawl.",
    "✅ На {label} все проверенные ссылки открываются ({checked})": "✅ On {label} every checked link opens ({checked})",
    "На странице {total_links} ссылок — за раз проверяю {checked}, остальные — в следующие обходы.":
        "The page has {total_links} links — I check {checked} at a time, the rest on the next crawls.",
    # ── handlers/mail.py ────────────────────────────────────────────────────
    " · {duration} назад": " · {duration} ago",
    "записи MX ведут на сервер, которого нет": "the MX records point at a server that does not exist",
    "{who} не отвечает": "{who} does not answer",
    "🔴 Почта {domain} не принимает письма — {why}": "🔴 Mail on {domain} does not accept letters — {why}",
    "⏳ Почта: {who} не ответил — перепроверю через {MAIL_RECHECK_MIN} минут": "⏳ Mail: {who} did not answer — I will re-check in {MAIL_RECHECK_MIN} minutes",
    " (основной сервер молчит, принимает запасной)": " (the main server is silent, a backup one accepts)",
    "✅ Почта принимает письма · {who}{backup}": "✅ Mail accepts letters · {who}{backup}",
    "Почта · {who} — принимает ли письма, не проверяю: внешние проверки выключены": "Mail · {who} — whether it accepts letters I don't check: external checks are off",
    "Почта · {who}": "Mail · {who}",
    "⏳ Почта: ещё не проверял": "⏳ Mail: not checked yet",
    "✅ Почты на домене нет, слать письма от его имени запрещено": "✅ The domain has no mail, and sending on its behalf is forbidden",
    "✅ Почты на домене нет": "✅ The domain has no mail",
    "✅ Почта только отправляет письма — входящей на домене нет": "✅ Mail only sends letters — the domain has no inbound mail",
    "🟠 Почта {domain}: {text} — письма могут уходить в спам": "🟠 Mail on {domain}: {text} — letters may land in spam",
    "🟠 Почта {domain}: {n} {words} — письма могут уходить в спам": "🟠 Mail on {domain}: {n} {words} — letters may land in spam",
    "    DMARC только наблюдает: подделки твоего адреса всё ещё доходят. Поменяй p=none на p=quarantine в записи _dmarc — тогда они будут уходить в спам.":
        "    DMARC only observes: forgeries of your address still get through. Change p=none to p=quarantine in the _dmarc record — then they go to spam.",
    "✅ SPF — одна запись, без ошибок": "✅ SPF — one record, no errors",
    "✅ DKIM — письма подписываются": "✅ DKIM — letters are signed",
    "ℹ️ DKIM — у этого почтового сервиса имя подписи выбираешь ты, проверить не могу": "ℹ️ DKIM — with this mail service you choose the selector name, I cannot check it",
    "✅ DMARC — подделки твоего адреса отклоняются": "✅ DMARC — forgeries of your address are rejected",
    "✅ DMARC — подделки твоего адреса уходят в спам": "✅ DMARC — forgeries of your address go to spam",
    "ℹ️ DMARC — только наблюдает: подделки всё ещё доходят. Когда SPF и DKIM в порядке, поменяй p=none на p=quarantine":
        "ℹ️ DMARC — only observes: forgeries still get through. Once SPF and DKIM are fine, change p=none to p=quarantine",
    "✉️ Почта на {domain}": "✉️ Mail on {domain}",
    "Ещё не проверял — проверю в течение часа или по кнопке ниже.": "Not checked yet — I will within an hour, or by the button below.",
    "Почты на этом домене нет: никто не принимает письма на него. Если она появится — начну следить сам.":
        "This domain has no mail: nobody accepts letters to it. If it appears — I start watching by myself.",
    "✅ Слать письма от его имени запрещено записью SPF «v=spf1 -all» — подделать адрес не выйдет.":
        "✅ Sending on its behalf is forbidden by the SPF record «v=spf1 -all» — the address cannot be forged.",
    "Письма принимает: {who} ({items})": "Letters are accepted by: {who} ({items})",
    "Входящей почты на домене нет — проверяю только то, что нужно для отправки.": "The domain has no inbound mail — I check only what sending needs.",
    "Изменения в DNS доходят за 5–30 минут — потом нажми «🔄 Перепроверить почту».": "DNS changes take 5–30 minutes — then tap «🔄 Re-check mail».",
    "Всё в порядке: письма доходят, а подделать твой адрес сложно.": "All is well: letters arrive, and your address is hard to forge.",
    "↗️ Статус {who}": "↗️ {who} status",
    "🔄 Перепроверить почту": "🔄 Re-check mail",
    "Почту этого домена я больше не проверяю": "I no longer check this domain's mail",
    "Почту этого домена я больше не проверяю.": "I no longer check this domain's mail.",
    "Проверяю почту…": "Checking mail…",
    "▰▱▱ Проверяю почту {domain} — это может занять до пары минут…": "▰▱▱ Checking the mail of {domain} — this may take up to a couple of minutes…",
    "⚠️ Сейчас проверить не получилось: DNS или внешняя проверка не ответили — показываю прошлую проверку.\n\n":
        "⚠️ Could not check right now: DNS or the external check did not answer — showing the previous check.\n\n",
    # ── handlers/maintenance.py ─────────────────────────────────────────────
    "➕ Добавить окно": "➕ Add a window",
    "Пока ни одного окна.": "No windows yet.",
    "все сайты": "all sites",
    "сайт #{site_id}": "site #{site_id}",
    " · 🟢 активно сейчас": " · 🟢 active now",
    "Лимит {MAX_MAINT_WINDOWS} окон — удали ненужные.": "The limit is {MAX_MAINT_WINDOWS} windows — remove the ones you don't need.",
    "🌐 Все сайты": "🌐 All sites",
    "🔧 Для чего эти плановые работы?": "🔧 What is this maintenance for?",
    "Не понял": "I did not get that",
    "Каждый день": "Every day",
    "Будни": "Weekdays",
    "Выходные": "Weekends",
    "🔧 В какие дни?": "🔧 On which days?",
    "✏️ Своё время": "✏️ Custom time",
    "🔧 В какое время (по вашей таймзоне)?": "🔧 At what time (in your time zone)?",
    "Сайт не найден.": "The site is not found.",
    "← Плановые работы": "← Planned maintenance",
    "Не добавил: время окна неверное или уже есть {MAX_MAINT_WINDOWS} окон — удали ненужные.":
        "Not added: the window's time is wrong or there are {MAX_MAINT_WINDOWS} windows already — remove the ones you don't need.",
    "✅ Окно добавлено.\n\n": "✅ The window is added.\n\n",
    "🔧 Пришли время окна в формате <code>ЧЧ:ММ-ЧЧ:ММ</code>, например <code>01:30-03:00</code>.\nОкно через полночь тоже можно: <code>23:00-06:00</code>.":
        "🔧 Send the window's time as <code>HH:MM-HH:MM</code>, for example <code>01:30-03:00</code>.\nA window across midnight works too: <code>23:00-06:00</code>.",
    "Не понял. Формат: <code>ЧЧ:ММ-ЧЧ:ММ</code>, и время начала должно отличаться от конца.":
        "I did not get that. The format is <code>HH:MM-HH:MM</code>, and the start must differ from the end.",
    "Начни заново: ⚙️ Настройки → 🔔 Когда писать → 🗓 Плановые работы.": "Start over: ⚙️ Settings → 🔔 When to write → 🗓 Planned maintenance.",
    "Удаляю…": "Deleting…",
    # ── handlers/mute.py ────────────────────────────────────────────────────
    "Использование: /mute &lt;время&gt;\nПримеры: /mute 1h, /mute 8h, /mute 30m, /mute 1d\nПо умолчанию: 8h":
        "Usage: /mute &lt;time&gt;\nExamples: /mute 1h, /mute 8h, /mute 30m, /mute 1d\nDefault: 8h",
    "Максимум — 7 дней: дольше тишина уже не пауза, а выключенный мониторинг.": "7 days at most: a longer silence is not a pause but monitoring switched off.",
    "🔕 Молчу до {time}.\n{what_rings_through_mute}": "🔕 Quiet until {time}.\n{what_rings_through_mute}",
    "🔔 Снова пишу обо всём.": "🔔 Writing about everything again.",
    "1 час": "1 hour",
    "4 часа": "4 hours",
    "8 часов": "8 hours",
    "1 день": "1 day",
    "🔔 Снова писать": "🔔 Write again",
    "{status}На сколько замолчать?\n{what_rings_through_mute}": "{status}How long should I be quiet?\n{what_rings_through_mute}",
    "Не понял длительность.": "I did not get the duration.",
    # ── handlers/security.py ────────────────────────────────────────────────
    "⏳ Безопасность: ещё не проверял": "⏳ Security: not checked yet",
    "только https": "https only",
    "защитные заголовки": "security headers",
    "служебные файлы снаружи не видны": "service files are not exposed",
    "✅ Защита: {items}": "✅ Protection: {items}",
    "{icon} Защита: {text}": "{icon} Protection: {text}",
    "{worst} Защита: {n} {words}": "{worst} Protection: {n} {words}",
    "✅ .git и .env снаружи не видны": "✅ .git and .env are not exposed",
    "ℹ️ Сайт работает по http:// — переход на https и защитные заголовки проверяю только у https-сайтов.":
        "ℹ️ The site runs on http:// — the redirect to https and the security headers I check on https sites only.",
    "✅ По http:// сайт перенаправляет на https://": "✅ On http:// the site redirects to https://",
    "⚠️ Не понял, перенаправляет ли http:// на https://": "⚠️ Could not tell whether http:// redirects to https://",
    "ℹ️ Защитные заголовки: GitHub Pages не даёт ставить свои. Если они нужны — поставь сайт за Cloudflare (бесплатно) и добавь их там.":
        "ℹ️ Security headers: GitHub Pages does not let you set your own. If you need them — put the site behind Cloudflare (free) and add them there.",
    "🟠 Защитные заголовки: нет {n} из {n2} — {items}": "🟠 Security headers: {n} of {n2} missing — {items}",
    "✅ Защитные заголовки: все {n} на месте": "✅ Security headers: all {n} in place",
    "✅ CSP есть: браузер не запустит чужие скрипты": "✅ CSP is set: the browser will not run foreign scripts",
    "ℹ️ CSP нет. Это следующий уровень защиты — запрещает браузеру запускать чужие скрипты. Ставить осторожно: неправильный CSP ломает сайт, поэтому я о нём не напоминаю.":
        "ℹ️ No CSP. It is the next level of protection — it forbids the browser to run foreign scripts. Set it with care: a wrong CSP breaks the site, so I don't nag about it.",
    "🛡 Безопасность {label}": "🛡 Security of {label}",
    "Ещё не проверял — проверю в течение шести часов или по кнопке ниже.": "Not checked yet — I will within six hours, or by the button below.",
    "После выкладки нажми «🔄 Проверить снова».": "After deploying, tap «🔄 Check again».",
    "<i>Проверял {words}.</i>": "<i>Checked {words}.</i>",
    "Безопасность этого адреса я не проверяю": "I don't check the security of this address",
    "Безопасность этого адреса я не проверяю.": "I don't check the security of this address.",
    "Проверяю…": "Checking…",
    "▰▱▱ Смотрю {label} снаружи…": "▰▱▱ Looking at {label} from outside…",
    "⚠️ Сайт сейчас не ответил — показываю прошлую проверку. Попробуй через пару минут.\n\n":
        "⚠️ The site did not answer right now — showing the previous check. Try again in a couple of minutes.\n\n",
    "только что": "just now",
    "{duration} назад": "{duration} ago",
    # ── handlers/seo.py ─────────────────────────────────────────────────────
    "📇 Google: подключён, данные появятся после утренней проверки": "📇 Google: connected, the data comes after the morning check",
    "📇 Google: по данным на {on} главная {words} в индексе": "📇 Google: as of {on} the homepage {words} in the index",
    "была": "was",
    "не была": "was not",
    " — свежих нет": " — nothing fresher",
    "📇 Google: главная в индексе": "📇 Google: the homepage is in the index",
    " (обход {crawl})": " (crawled {crawl})",
    "📇 Google: главной нет в индексе 🔴 ({v})": "📇 Google: the homepage is not in the index 🔴 ({v})",
    "📇 Яндекс: подключён, данные появятся после утренней проверки": "📇 Yandex: connected, the data comes after the morning check",
    "{pages} стр. в поиске": "{pages} pages in search",
    "в поиске 0 страниц 🔴": "0 pages in search 🔴",
    "Яндекс": "Yandex",
    "{icon} {n} {words} в Вебмастере": "{icon} {n} {words} in Webmaster",
    "{n} {words} в Вебмастере": "{n} {words} in Webmaster",
    "по данным на {fmt_day}: ": "as of {fmt_day}: ",
    "📇 Яндекс: ": "📇 Yandex: ",
    "⏳ Аудита ещё не было — нажми «🔄 Проверить снова».": "⏳ No audit yet — tap «🔄 Check again».",
    "⚠️ Часть проверки не удалась (robots.txt или главная не ответили) — вердикта нет; открытые проблемы остаются в «Что сейчас не так».":
        "⚠️ Part of the check failed (robots.txt or the homepage did not answer) — no verdict; the open problems stay in «What's wrong right now».",
    "⚠️ Сайт не открывался, когда я проверял — аудит пропущен. Нажми «🔄 Проверить снова».": "⚠️ The site did not open when I checked — the audit was skipped. Tap «🔄 Check again».",
    "🔴 <b>Сайт закрыт от поиска</b> — Google и Яндекс уберут его при следующем обходе.": "🔴 <b>The site is closed to search</b> — Google and Yandex will drop it at the next crawl.",
    " Есть {hindrances} — начни с {words}.": " There are {hindrances} — start with {words}.",
    "неё": "it",
    "них": "them",
    " С моей стороны помех нет — причину покажет Search Console или Вебмастер.": " I see no obstacles on my side — Search Console or Webmaster will show the reason.",
    "🔴 <b>В {where} сайта нет</b>.{tail}": "🔴 <b>The site is not in {where}</b>.{tail}",
    "🟠 Сайт открыт для поисковиков, но есть {hindrances} — у каждой кнопка «что делать».": "🟠 The site is open to search engines, but there are {hindrances} — each has a «what to do» button.",
    "✅ Сайт открыт для поисковиков, помех нет.": "✅ The site is open to search engines, no obstacles.",
    "✅ Сайт открыт для поисковиков и ИИ-ассистентов, помех нет.": "✅ The site is open to search engines and AI assistants, no obstacles.",
    "🔎 {label} в поиске и у ИИ": "🔎 {label} in search and for AI",
    "🤖 ИИ-ассистенты: сайт для них закрыт.": "🤖 AI assistants: the site is closed to them.",
    "🤖 ИИ-ассистенты: запрос с их подписью получает отказ — скорее всего, сайт для них закрыт.": "🤖 AI assistants: a request with their signature is refused — most likely the site is closed to them.",
    "🤖 ИИ-ассистенты: видят почти пустую страницу — {chars} {words} текста без JavaScript.": "🤖 AI assistants: see an almost empty page — {chars} {words} of text without JavaScript.",
    "<b>Что мешает</b> (номер — кнопка ниже):": "<b>What stands in the way</b> (the number is a button below):",
    "    … и ещё {n} стр.": "    … and {n} more pages",
    "… и ещё {n}: покажу после того, как починишь эти.": "… and {n} more: I show them once you fix these.",
    "проверил {pages} {words}": "checked {pages} {words}",
    "без JavaScript видно {chars} {words} текста": "{chars} {words} of text visible without JavaScript",
    ". ИИ-ассистентов robots.txt пускает, и запрос с их подписью проходит, но настоящих ботов Cloudflare узнаёт по адресу — пускает ли он их, видно только в его панели (кнопка ниже)":
        ". robots.txt lets AI assistants in and a request with their signature passes, but Cloudflare recognises real bots by address — whether it lets them in shows only in its panel (the button below)",
    ". Критичное (🔴) присылаю сразу, как замечу; остальное (🟠) не шлю — оно здесь и в «📋 Дела»":
        ". Critical (🔴) I send as soon as I notice; the rest (🟠) I don't send — it is here and in «📋 To do»",
    ". В индексе ли сайт, знают только Google и Яндекс": ". Whether the site is in the index, only Google and Yandex know",
    "🔌 Подключить Google или Яндекс": "🔌 Connect Google or Yandex",
    "Что я увидел:": "What I saw:",
    "<b>Чем грозит:</b> {why}": "<b>What it risks:</b> {why}",
    "<b>Что делать:</b>": "<b>What to do:</b>",
    "<i>Шаги для {v} — я узнал хостинг по ответам сервера.</i>": "<i>Steps for {v} — I recognised the hosting by the server's answers.</i>",
    "Смотрю на {label} глазами Google, Яндекса и ИИ-ассистентов…\n(это занимает около 30 секунд)": "Looking at {label} through the eyes of Google, Yandex and AI assistants…\n(this takes about 30 seconds)",
    "⚠️ Проверка не удалась — на экране прошлые данные. Попробуй ещё раз позже.": "⚠️ The check failed — the screen shows the previous data. Try again later.",
    "Сайт не найден": "The site is not found",
    "Это API-проверка или порт: поиск и ИИ к ним не относятся": "It is an API check or a port: search and AI do not apply to them",
    # ── handlers/site_settings.py ───────────────────────────────────────────
    "🛠 Для продвинутых: {label}": "🛠 Advanced: {label}",
    "⏱ Интервал проверки: {v} мин": "⏱ Check interval: {v} min",
    " (по умолчанию)": " (default)",
    "🔁 Неудачных проверок подряд до тревоги: {v}": "🔁 Failed checks in a row before an alert: {v}",
    "🐢 Порог «медленно»: {v} мс": "🐢 «Slow» threshold: {v} ms",
    "🔢 Приемлемые коды: ": "🔢 Accepted codes: ",
    "по умолчанию (любой &lt; 400)": "default (any &lt; 400)",
    "⚠️ Фраза «{kw}» не проверяется: метод HEAD не скачивает страницу": "⚠️ The phrase «{kw}» is not checked: the HEAD method does not download the page",
    "не должна появляться (стоп-фраза)": "must not appear (a stop phrase)",
    "должна быть {where}": "must be {where}",
    "🔍 Фраза: «{kw}» — {mode}": "🔍 Phrase: «{kw}» — {mode}",
    "🔍 Фраза: не задана": "🔍 Phrase: not set",
    "📡 Запрос: {method}": "📡 Request: {method}",
    ", заголовков: {n_headers}": ", headers: {n_headers}",
    ", заголовки не распознаны — задай заново": ", the headers could not be read — set them again",
    ", тело {n} симв.": ", body {n} chars",
    "🔌 Это API-проверка: только ответ — без поиска, ссылок и SEO.": "🔌 This is an API check: the answer only — no search, links or SEO.",
    "🏷 Бейдж аптайма:\n<code>{badge_url}</code>": "🏷 Uptime badge:\n<code>{badge_url}</code>",
    "⏱ Интервал": "⏱ Interval",
    "🔁 Сбоев до тревоги": "🔁 Failures before an alert",
    "🐢 Медленно": "🐢 Slow",
    "🔢 Коды ответа": "🔢 Response codes",
    "🔍 Фраза": "🔍 Phrase",
    "📡 Метод": "📡 Method",
    "📡 Заголовки": "📡 Headers",
    "📡 Тело": "📡 Body",
    "← Настройки сайта": "← Site settings",
    "чаще (раз в минуту)": "more often (once a minute)",
    "обычно (раз в 5 минут)": "normally (once in 5 minutes)",
    "реже (раз в 15 минут)": "less often (once in 15 minutes)",
    "раз в {interval} мин": "once in {interval} min",
    "в ответе": "in the answer",
    "на странице": "on the page",
    "⏱ Проверяю {how_often}.": "⏱ I check {how_often}.",
    "⚠️ Фраза «{kw}» не проверяется: метод HEAD не скачивает страницу. Переключи метод на GET в «🛠 Для продвинутых».":
        "⚠️ The phrase «{kw}» is not checked: the HEAD method does not download the page. Switch the method to GET in «🛠 Advanced».",
    "не должно появляться": "must not appear",
    "должно быть {where}": "must be {where}",
    "🔍 Слежу за фразой «{kw}» — {mode}.": "🔍 Watching the phrase «{kw}» — {mode}.",
    "🔍 За фразой в ответе не слежу. Задай слово, без которого ответ неправильный (например, имя поля из JSON), — замечу «HTTP 200, а внутри ошибка».":
        "🔍 Not watching a phrase in the answer. Set a word without which the answer is wrong (a JSON field name, for example) — I will catch «HTTP 200 with an error inside».",
    "🔍 За фразой на странице не слежу. Это ловит случай «сайт открывается, но показывает пустую страницу или ошибку».":
        "🔍 Not watching a phrase on the page. It catches the case «the site opens but shows an empty page or an error».",
    "🔌 Это API-проверка: слежу только за ответом, поиск, ссылки и SEO к ней не относятся.": "🔌 This is an API check: I watch the answer only; search, links and SEO do not apply.",
    "⏱ Чаще": "⏱ More often",
    "⏱ Обычно": "⏱ Normally",
    "⏱ Реже": "⏱ Less often",
    "🔍 Следить за фразой": "🔍 Watch a phrase",
    "🛠 Для продвинутых": "🛠 Advanced",
    "🗑 Убрать из мониторинга": "🗑 Stop monitoring",
    "↩︎ По умолчанию": "↩︎ Default",
    "⏱ Как часто проверять {label}?": "⏱ How often to check {label}?",
    "{m} мин": "{m} min",
    "🔁 Сколько неудачных проверок подряд должно случиться, чтобы {label} считался лежащим?\n(1 — тревога с первой неудачи, больше — меньше ложных тревог)":
        "🔁 How many failed checks in a row before {label} counts as down?\n(1 — an alert at the first failure; more — fewer false alarms)",
    "🐢 С какого времени ответа {label} считать медленным?\n(3 проверки подряд дольше порога → проблема «сайт отвечает медленно»)":
        "🐢 From which response time is {label} slow?\n(3 checks in a row over the threshold → the problem «the site answers slowly»)",
    "{ms} мс": "{ms} ms",
    "🔢 Какие HTTP-коды считать нормой для {label}?\n\nПримеры:\n• <code>200-299</code> — только успешные\n• <code>200-399,401</code> — плюс страница за паролем\n• <code>default</code> — вернуть правило по умолчанию (любой &lt; 400)":
        "🔢 Which HTTP codes count as normal for {label}?\n\nExamples:\n• <code>200-299</code> — successful only\n• <code>200-399,401</code> — plus a page behind a password\n• <code>default</code> — back to the default rule (any &lt; 400)",
    "✅ Фраза должна быть {where}": "✅ The phrase must be {where}",
    "🚫 Стоп-фраза (не должна появляться)": "🚫 Stop phrase (must not appear)",
    "🗑 Убрать фразу": "🗑 Remove the phrase",
    "🔍 Фраза в ответе {label}: API может ответить «200», а внутри — ошибка. Фраза это ловит.\n\n• «должна быть» — например, имя поля из правильного ответа: <code>scoreLabel</code>\n• «стоп-фраза» — например, <code>\"error\"</code>: появилась — значит сломалось\n\nРегистр не важен.":
        "🔍 A phrase in the answer of {label}: an API may answer «200» with an error inside. The phrase catches it.\n\n• «must be» — a field name from a correct answer, for example: <code>scoreLabel</code>\n• «stop phrase» — <code>\"error\"</code>, for example: it appeared, so something broke\n\nCase does not matter.",
    "🔍 Слежка за фразой на {label}: сайт может «открываться», но показывать пустую страницу или ошибку вместо себя. Фраза это ловит.\n\n• «должна быть» — например, название компании из шапки: пропала — значит вместо сайта что-то другое\n• «стоп-фраза» — например, «Fatal error»: появилась — значит сломалось\n\nРегистр не важен.":
        "🔍 Watching a phrase on {label}: a site may «open» but show an empty page or an error instead of itself. The phrase catches it.\n\n• «must be» — the company name from the header, for example: it vanished, so something else is in the site's place\n• «stop phrase» — «Fatal error», for example: it appeared, so something broke\n\nCase does not matter.",
    "📡 Каким методом проверять {label}?\n(HEAD дешевле, но не умеет проверять фразу; POST/PUT отправляют тело, если задано — тело в JSON уходит с Content-Type: application/json)\n\nЛюбой метод, кроме GET и HEAD, делает проверку API-проверкой: слежу только за ответом, поиск, ссылки и SEO для неё не проверяю.":
        "📡 Which method to check {label} with?\n(HEAD is cheaper but cannot check a phrase; POST/PUT send the body if set — a JSON body goes with Content-Type: application/json)\n\nAny method other than GET and HEAD makes it an API check: I watch the answer only; search, links and SEO are not checked for it.",
    "📡 Заголовки запроса для {label}, по одному на строку:\n<code>Authorization: Bearer xxx\nAccept: application/json</code>\n\nПришли <code>-</code>, чтобы убрать все заголовки.":
        "📡 Request headers for {label}, one per line:\n<code>Authorization: Bearer xxx\nAccept: application/json</code>\n\nSend <code>-</code> to remove all headers.",
    "📡 Тело запроса для {label} (отправляется с POST/PUT/PATCH/DELETE), до 4000 символов.\nПришли <code>-</code>, чтобы убрать тело.":
        "📡 Request body for {label} (sent with POST/PUT/PATCH/DELETE), up to 4000 characters.\nSend <code>-</code> to remove the body.",
    "Кнопка устарела — открой настройки заново": "The button is outdated — open the settings again",
    "Сохранено ✅": "Saved ✅",
    "HEAD не скачивает страницу, и фраза «{phrase}» перестанет проверяться. Сначала убери фразу или оставь GET.":
        "HEAD does not download the page, and the phrase «{phrase}» would stop being checked. Remove the phrase first or keep GET.",
    "которая должна быть {where}": "that must be {where}",
    "при появлении которой нужна тревога (стоп-фраза)": "whose appearance needs an alert (a stop phrase)",
    "🔍 Пришли фразу, {what}.\nОт 2 до 100 символов, регистр не важен.": "🔍 Send the phrase {what}.\n2 to 100 characters, case does not matter.",
    "Сайт не найден — начни заново.": "The site is not found — start over.",
    "Не понял. Формат: <code>200-299</code> или <code>200-399,401</code> (коды 100–599). Или <code>default</code> для сброса.":
        "I did not get that. The format is <code>200-299</code> or <code>200-399,401</code> (codes 100–599). Or <code>default</code> to reset.",
    "Нужна фраза от 2 до 100 символов. Попробуй ещё раз:": "The phrase must be 2 to 100 characters. Try again:",
    "📡 Этот сайт проверяется методом HEAD: страница не скачивается, и фразу проверить нельзя. Переключи метод на GET («🛠 Для продвинутых» → «📡 Метод») и задай фразу снова.":
        "📡 This site is checked with HEAD: the page is not downloaded, so a phrase cannot be checked. Switch the method to GET («🛠 Advanced» → «📡 Method») and set the phrase again.",
    "← Для продвинутых": "← Settings",
    "⏳ Проверяю страницу — это до 15 секунд…": "⏳ Checking the page — up to 15 seconds…",
    "✅ Проверил: сейчас всё так, как ты описал.": "✅ Checked: right now it is as you described.",
    "⚠️ Сейчас проверить не удалось — сохранил, проверю при следующей проверке.": "⚠️ Could not check right now — saved, I will check it on the next check.",
    "🔍 Стоп-фраза «{kw}» уже есть {where} — сохрани я её, тревога пришла бы на первых же проверках. Так бывает, если фраза встречается в обычном тексте или в коде страницы. Пришли другую фразу — или сохрани эту, если сайт сейчас действительно сломан.":
        "🔍 The stop phrase «{kw}» is already {where} — had I saved it, the alert would come at the very first checks. This happens when the phrase occurs in ordinary text or in the page's code. Send another phrase — or save this one if the site really is broken right now.",
    "🔍 Сейчас {where} нет фразы «{kw}» — сохрани я её, тревога пришла бы на первых же проверках. Так бывает, если текст рисует JavaScript, в фразе опечатка или она с другой страницы. Пришли другую фразу — или сохрани эту, если сайт сейчас действительно сломан.":
        "🔍 Right now the phrase «{kw}» is not {where} — had I saved it, the alert would come at the very first checks. This happens when JavaScript draws the text, the phrase has a typo or belongs to another page. Send another phrase — or save this one if the site really is broken right now.",
    "💾 Сохранить всё равно": "💾 Save anyway",
    "Устарело — задай фразу заново": "Outdated — set the phrase again",
    "Не понял. Каждая строка: <code>Имя: значение</code>.": "I did not get that. Every line: <code>Name: value</code>.",
    "Слишком длинно (лимит 4000 символов).": "Too long (the limit is 4000 characters).",
    # ── handlers/sites.py ───────────────────────────────────────────────────
    "Внутренние адреса (локальная сеть, 127.0.0.1, 10.x, 192.168.x) выключены на этом сервере: ALLOW_PRIVATE_TARGETS=0.":
        "Internal addresses (the local network, 127.0.0.1, 10.x, 192.168.x) are switched off on this server: ALLOW_PRIVATE_TARGETS=0.",
    "Это не адрес сервера. Пришли домен или IP сайта": "That is not a server address. Send the site's domain or IP",
    "Не понял хост. Примеры: tcp://mail.example.com:25, ping://10.0.0.1, ping://[2001:db8::1]": "Could not read the host. Examples: tcp://mail.example.com:25, ping://10.0.0.1, ping://[2001:db8::1]",
    "Для tcp нужен порт: tcp://host:порт (например, tcp://mail.example.com:25)": "tcp needs a port: tcp://host:port (for example, tcp://mail.example.com:25)",
    "Не похоже на адрес. Пришли что-то вроде example.com": "That does not look like an address. Send something like example.com",
    "Не похоже на домен. Пришли что-то вроде example.com": "That does not look like a domain. Send something like example.com",
    "Адрес API — без пробелов и не длиннее {API_PATH_LIMIT} символов после домена.": "An API address has no spaces and at most {API_PATH_LIMIT} characters after the domain.",
    ", в ответе не должно быть «{kw}»": ", the answer must not contain «{kw}»",
    ", в ответе должно быть «{kw}»": ", the answer must contain «{kw}»",
    "API-проверка: {method}{expect}. Слежу только за ответом — поиск, ссылки и SEO к API не относятся.": "An API check: {method}{expect}. I watch the answer only — search, links and SEO do not apply to an API.",
    "Сертификат и домен": "The certificate and the domain",
    "Домен": "The domain",
    "{what} — на карточке {label}: проверяю их один раз на адрес": "{what} — on the card of {label}: I check them once per address",
    "Почта и защита": "Mail and protection",
    "Почта": "Mail",
    "Защита": "Protection",
    "Поиск": "Search",
    "Сайт": "The site",
    "⏳ Ещё не проверял — первая проверка в течение минуты": "⏳ Not checked yet — the first check within a minute",
    "{UNCHECKED} Не могу проверить: {why}": "{UNCHECKED} Cannot check: {why}",
    "🔴 {words}, но показывает не то: {why}": "🔴 {words}, but shows the wrong thing: {why}",
    "Открывается": "Opens",
    "Отвечает": "Answers",
    "Не открывается": "Does not open",
    "Не отвечает": "Does not answer",
    ", обычно за {seconds}": ", usually in {seconds}",
    "без сбоев ни за неделю, ни за месяц": "no downtime this week or this month",
    "простой: за неделю {week}, за месяц {month}": "downtime: this week {week}, this month {month}",
    "последний сбой {time} — {duration}, {why}": "last outage {time} — {duration}, {why}",
    "⚠️ Фраза «{phrase}» не проверяется: метод HEAD": "⚠️ The phrase «{phrase}» is not checked: the HEAD method",
    "✅ Фразы «{phrase}» на странице нет, как и должно быть": "✅ The phrase «{phrase}» is absent from the page, as it should be",
    "✅ Фраза «{phrase}» на месте": "✅ The phrase «{phrase}» is in place",
    "⏳ Сертификат: ещё не проверял": "⏳ Certificate: not checked yet",
    "🔴 Сертификат: {why}": "🔴 Certificate: {why}",
    "до {date} · ": "until {date} · ",
    "✅ Сертификат {until}ещё {days} дн.": "✅ Certificate {until}{days} d left",
    ", выдан {issuer}": ", issued by {issuer}",
    "{icon} Сертификат {words}{issuer}": "{icon} Certificate {words}{issuer}",
    "истёк": "expired",
    "{until}осталось {days} дн.": "{until}{days} d left",
    "⏳ Домен: ещё не проверял": "⏳ Domain: not checked yet",
    "Домен: {v}": "Domain: {v}",
    "срок регистратура не сообщает": "the registry does not report the expiry",
    "⚠️ Домен: {why}": "⚠️ Domain: {why}",
    "оплачен до {date}": "paid until {date}",
    "✅ Домен {until} · ещё {days} дн.": "✅ Domain {until} · {days} d left",
    ", регистратор {registrar}": ", registrar {registrar}",
    "{icon} Домен {words}{registrar}": "{icon} Domain {words}{registrar}",
    "{until} · осталось {days} дн.": "{until} · {days} d left",
    "🔴 DNS: NS-серверы {domain} не отвечают уже {n} ч": "🔴 DNS: the NS servers of {domain} have not answered for {n} h",
    "✅ DNS не менялись с {time}": "✅ DNS unchanged since {time}",
    "✅ Страницы из карты сайта: {n} из {n} отвечают": "✅ Sitemap pages: {n} of {n} answer",
    "🟠 Страницы из карты сайта: {bad} из {n} отвечают ошибкой сервера": "🟠 Sitemap pages: {bad} of {n} answer with a server error",
    " или не отвечают": " or do not answer",
    "не ответила": "did not answer",
    "ошибка {code}": "error {code}",
    "    … и ещё {n}": "    … and {n} more",
    "✅ Ссылки: {words} открываются": "✅ Links: {words} open",
    "{total} из {total}": "{total} of {total}",
    "все": "all",
    "⚠️ Ссылки: не смог проверить": "⚠️ Links: could not check",
    "⚠️ Ссылки: не знаю, починены ли те, что не открывались, — перепроверю при следующем обходе":
        "⚠️ Links: not sure the ones that did not open are fixed — I will re-check on the next crawl",
    " из {total}": " of {total}",
    "🟠 Ссылки: {n}{of} {words}": "🟠 Links: {n}{of} {words}",
    "    Что сделать: поставь новый адрес, убери ссылку или дай копию из web.archive.org.": "    What to do: put the new address, remove the link or link a copy from web.archive.org.",
    "✅ Поиск и ИИ: помех нет": "✅ Search and AI: no obstacles",
    "🟠 Поиск и ИИ: {n} {words}": "🟠 Search and AI: {n} {words}",
    "🔴 Поиск и ИИ: сайт закрыт от поисковиков": "🔴 Search and AI: the site is closed to search engines",
    "⚠️ Поиск и ИИ: не смог проверить": "⚠️ Search and AI: could not check",
    "    Пускает ли Cloudflare ИИ-ассистентов, снаружи не видно: настоящих ботов он узнаёт по адресу. Где посмотреть — кнопка ниже.":
        "    Whether Cloudflare lets AI assistants in cannot be seen from outside: it recognises real bots by address. Where to look — the button below.",
    "🔧 Режим «я чиню»: про этот сайт не пишу, проверки идут.": "🔧 «I'm fixing it» mode: not writing about this site, the checks go on.",
    "✅ Починил, пиши снова": "✅ Fixed, write again",
    "Сейчас плановые работы — про этот сайт не пишу.": "Planned maintenance right now — not writing about this site.",
    "🤖 Проверить в Cloudflare": "🤖 Check in Cloudflare",
    "⚙️ Настройки сайта": "⚙️ Site settings",
    "🌐 Сайты · {n}/{n2}": "🌐 Sites · {n}/{n2}",
    "➕ Добавить сайт": "➕ Add a site",
    "Сайтов пока нет": "No sites yet",
    "🌐 Сайты ({n})": "🌐 Sites ({n})",
    " · страница {n} из {pages}": " · page {n} of {pages}",
    "{head}\nСначала те, где что-то не так.": "{head}\nThe ones with a problem first.",
    "Сайт не найден — список сайтов изменился.": "The site is not found — the site list changed.",
    "Уже проверяю — подожди": "Checking already — wait",
    "⌛ Проверка {label} не уложилась в {n} мин — сайт или его DNS отвечают очень медленно. Ниже карточка по тому, что успел узнать.":
        "⌛ The check of {label} did not finish within {n} min — the site or its DNS answer very slowly. Below is the card from what I managed to learn.",
    "▱▱▱ Проверяю, открывается ли {label}...": "▱▱▱ Checking whether {label} opens...",
    "сертификат, ": "the certificate, ",
    "Смотрю {cert}срок домена{words} и защиту сайта...": "Looking at {cert}the domain expiry{words} and the site's protection...",
    ", почту": ", the mail",
    "Проверяю ссылки и смотрю на сайт глазами Google, Яндекса и ИИ (около 30 секунд)...": "Checking the links and looking at the site through the eyes of Google, Yandex and AI (about 30 seconds)...",
    "➕ Пришли адрес сайта, например <code>example.com</code>.\n\nНе сайт? Выбери ниже.": "➕ Send the site's address, for example <code>example.com</code>.\n\nNot a site? Choose below.",
    "🤖 Бот или задача по расписанию": "⏰ A bot or a scheduled job",
    "Лимит {MAX_SITES} сайтов — сними что-нибудь с мониторинга. Бота или задачу по расписанию добавить можно.":
        "The limit is {MAX_SITES} sites — stop monitoring something. A bot or a scheduled job can still be added.",
    "🛠 API, порт или ping": "🛠 API, port or ping",
    "🛠 Кроме сайтов я умею следить за сервисами без веб-страницы:\n\n• <code>example.com/api/health</code> — главная функция сайта, его API: код ответа, время и фраза в ответе. Адрес под <code>/api/</code> или на <code>api.</code>-домене я считаю API и не проверяю у него поиск, ссылки и SEO; метод POST, заголовки и тело задаются в настройках после добавления\n• <code>tcp://mail.example.com:25</code> — отвечает ли порт (почта, SSH, база данных)\n• <code>ping://10.0.0.1</code> — отвечает ли хост на ping\n\nПришли адрес в таком виде.":
        "🛠 Besides sites I can watch services without a web page:\n\n• <code>example.com/api/health</code> — the site's main function, its API: the response code, time and a phrase in the answer. An address under <code>/api/</code> or on an <code>api.</code> domain counts as an API, and I don't check search, links or SEO for it; the POST method, headers and body are set in the settings after adding\n• <code>tcp://mail.example.com:25</code> — whether a port answers (mail, SSH, a database)\n• <code>ping://10.0.0.1</code> — whether a host answers ping\n\nSend the address in that form.",
    "▱▱ Добавил {label} — делаю первую проверку...": "▱▱ Added {label} — doing the first check...",
    "✅ {label} под присмотром.": "✅ {label} is under watch.",
    "{UNCHECKED} Проверить не могу: {why}.": "{UNCHECKED} Cannot check: {why}.",
    "🔴 Сейчас {words}, но показывает не то: {why}. Я уже слежу и напишу, когда станет как надо.": "🔴 Right now it {words}, but shows the wrong thing: {why}. I am watching already and will write when it is right.",
    "отвечает": "answers",
    "🔴 Сейчас {words}: {why}. Я уже слежу и напишу, когда поднимется.": "🔴 Right now it {words}: {why}. I am watching already and will write when it is back.",
    "не открывается": "does not open",
    "не отвечает": "does not answer",
    "\n🔌 Это API: слежу только за ответом — код, время и фраза в ответе. Поиск, ссылки и SEO к API не относятся.": "\n🔌 This is an API: I watch the answer only — the code, time and a phrase in the answer. Search, links and SEO do not apply to an API.",
    "Нужен POST, токен или тело запроса — «📡 Настроить запрос»: там метод, заголовки, тело и фраза, которая должна быть в ответе.":
        "Need POST, a token or a request body — «📡 Set up the request»: the method, headers, body and the phrase the answer must contain are there.",
    " Ошибка выше уйдёт, когда запрос станет правильным.": " The error above goes away once the request is right.",
    "🔒 Сертификат безопасности действует ещё {days_left} дн.": "🔒 The security certificate is valid for {days_left} more days.",
    "⚠️ Сертификат: не удалось проверить, попробую при следующей проверке.": "⚠️ Certificate: could not check, I will try at the next check.",
    "утром": "in the morning",
    ", ссылки — в ближайшие {links_check_interval_hours} ч": ", the links — within {links_check_interval_hours} h",
    "Срок домена проверю {domain_at}, поиск и ИИ — {v} (итоги — в утренней сводке){links}.": "I check the domain expiry {domain_at}, search and AI — {v} (the results come in the morning digest){links}.",
    "Срок домена проверю {domain_at}.": "I check the domain expiry {domain_at}.",
    "🌍 Открыть карточку": "🌍 Open the card",
    "📡 Настроить запрос": "📡 Set up the request",
    "💡 На главной есть «{phrase}». Следить, чтобы она не пропадала? Так я замечу пустую страницу или ошибку вместо сайта.":
        "💡 The homepage has «{phrase}». Watch that it does not vanish? That way I notice an empty page or an error in the site's place.",
    "Ок, больше не предложу": "OK, I won't suggest it again",
    "Подсказка устарела — задай фразу в настройках сайта": "The hint is outdated — set the phrase in the site's settings",
    "Слежу ✅": "Watching ✅",
    "✅ Слежу, чтобы на {label} была фраза «{phrase}». Поменять можно в настройках сайта.": "✅ Watching that {label} has the phrase «{phrase}». You can change it in the site's settings.",
    "🗑 Да, убрать": "🗑 Yes, remove",
    "Убрать {label} из мониторинга?\nОткрытые инциденты по нему закроются, история останется. Его настройки (фраза, метод, заголовки, пороги) и пауза «🔧 Я чиню» сбросятся — если добавишь его снова, начнёшь с чистого листа.":
        "Stop monitoring {label}?\nIts open incidents close, the history stays. Its settings (phrase, method, headers, thresholds) and the «🔧 I'm fixing it» pause are reset — if you add it again, you start from scratch.",
    "🗑 {label} больше не под присмотром. История сохранилась, настройки сброшены.": "🗑 {label} is no longer under watch. The history is kept, the settings are reset.",
    "Сайт уже убран.": "The site is removed already.",
    "Кнопка устарела — открой карточку сайта заново": "The button is outdated — open the site's card again",
    "Пауза снята — снова пишу обо всём": "The pause is lifted — writing about everything again",
    "🔧 {duration} не пишу про этот сайт, проверки идут": "🔧 {duration} of silence about this site, the checks go on",
    "список сайтов: в файле не список": "the site list: not a list in the file",
    "{url} (лимит {MAX_SITES})": "{url} (the limit is {MAX_SITES})",
    "{url}: {items} (неверные значения)": "{url}: {items} (invalid values)",
    "ещё {n} записей сверх {IMPORT_CAP}": "{n} more entries over {IMPORT_CAP}",
    "задача {name}": "job {name}",
    "подключение {key} — задай заново в «🔌 Подключения»": "connection {key} — set it again in «🔌 Connections»",
    "настройка {key}": "setting {key}",
    "настройка timezone": "the timezone setting",
    "плановые работы: неверное время или дни, чужой сайт или уже {MAX_MAINT_WINDOWS} окон": "maintenance: wrong time or days, a foreign site, or {MAX_MAINT_WINDOWS} windows already",
    "Не смог разобрать файл. Нужна копия базы (.db), которую я присылаю по воскресеньям.": "Could not read the file. I need the database copy (.db) I send on Sundays.",
    "✅ Из файла: сайтов добавлено {added}, обновлено {updated}.": "✅ From the file: sites added {added}, updated {updated}.",
    "настроек {settings}": "settings {settings}",
    "плановых работ {windows}": "maintenance windows {windows}",
    "задач {jobs}": "jobs {jobs}",
    "подключений {integrations}": "connections {integrations}",
    " Также: ": " Also: ",
    "\nПропущено:\n": "\nSkipped:\n",
    "  … и ещё {n}": "  … and {n} more",
    "❌ Не восстановил: {e}. Текущая база не тронута.": "❌ Not restored: {e}. The current database is untouched.",
    "✅ Восстановил из копии: активных сайтов {n}. Прежняя база сохранена рядом: {basename}. Проверки продолжаются.":
        "✅ Restored from the copy: {n} active sites. The previous database is kept next to it: {basename}. The checks go on.",
    " и ещё {n}": " and {n} more",
    "💾 «{name}» — копия базы бота. Восстановить из неё сайты, настройки и подключения?": "💾 «{name}» is a copy of the bot's database. Restore the sites, settings and connections from it?",
    "Сайтов в копии: {n}, сейчас: {n2}.": "Sites in the copy: {n}, now: {n2}.",
    "Пропадут: {list}.": "Will vanish: {list}.",
    "Появятся: {list}.": "Will appear: {list}.",
    "Подключения станут как в копии: ": "The connections become as in the copy: ",
    "Ключи подключений, заголовки и тела API-проверок, которых в копии нет, останутся текущими (на новом сервере их нужно ввести заново).":
        "Connection keys and the headers and bodies of API checks the copy lacks stay as they are now (on a new server they must be entered again).",
    "В копии окон тишины: {windows}, сайтов на паузе «🔧 Я чиню»: {paused}.": "Maintenance windows in the copy: {windows}, sites paused with «🔧 I'm fixing it»: {paused}.",
    "Владелец и помощники останутся как сейчас, ": "The owner and the helpers stay as they are now, ",
    "⚠️ В копии нет параметров адресов API. Проверок без параметров: {n}. "
    "Они останутся выключенными. Добавь полные адреса заново.":
        "⚠️ The copy omits API query parameters. Checks missing their parameters: {n}. "
        "They will stay disabled. Add the full addresses again.",
    "секреты ссылок — тоже.": "the link secrets too.",
    "секреты ссылок возьму из копии — старые ссылки задач продолжат работать.": "the link secrets come from the copy — the old job links keep working.",
    " Текущая база сохранится рядом.": " The current database is kept next to it.",
    "Чтобы восстановить бота, пришли мне копию базы (.db), которую я присылаю по воскресеньям, — просто файлом, подпись не нужна. Или ответь /restore на сообщение с этим файлом.":
        "To restore the bot, send me the database copy (.db) I send on Sundays — just the file, no caption needed. Or reply /restore to the message with that file.",
    "Не вижу размер файла — пришли его ещё раз как документ (📎 → Файл).": "I can't see the file size — send it again as a document (📎 → File).",
    "Файл слишком большой (лимит 20 МБ — столько отдаёт Telegram).": "The file is too big (the limit is 20 MB — that is what Telegram hands over).",
    "Не смог скачать файл из Telegram ({e}). Пришли его ещё раз.": "Could not download the file from Telegram ({e}). Send it again.",
    "файл": "file",
    "❌ Не похоже на мою копию базы: {e}.": "❌ That does not look like my database copy: {e}.",
    # db/database.py — why a copy is refused: the {e} of the two ❌ lines (restore and its preview)
    "файл повреждён": "the file is damaged",
    "в файле есть {kind} «{name}» — я такого не создаю, это не моя копия": "the file holds a {kind} «{name}» — I create none of those, this is not my copy",
    "копию сделала более новая версия бота — сначала обнови бота": "the copy was made by a newer version of the bot — update the bot first",
    "в файле нет таблицы sites": "the file has no table sites",
    "файл не читается как база: {e}": "the file does not read as a database: {e}",
    "копия не подходит к этой версии бота: {e}": "the copy does not fit this version of the bot: {e}",
    "не смог открыть восстановленную базу ({e}) — вернул прежнюю": "could not open the restored database ({e}) — the previous one is back",
    "📥 «{name}» — файл экспорта из прежней версии. Добавить из него сайты и настройки? Лишнее не удалю.": "📥 «{name}» is an export file from a previous version. Add the sites and settings from it? I delete nothing.",
    "Не знаю, что делать с этим файлом. Чтобы восстановить бота, пришли копию базы (.db), которую я присылаю по воскресеньям.":
        "I don't know what to do with this file. To restore the bot, send the database copy (.db) I send on Sundays.",
    "✅ Восстановить": "✅ Restore",
    "Это старый вопрос": "That is an old question",
    "Это старый вопрос — пришли файл ещё раз.": "That is an old question — send the file again.",
    "Ничего не менял": "Changed nothing",
    "Ничего не менял.": "Changed nothing.",
    "Восстанавливаю…": "Restoring…",
    # ── handlers/speed.py ───────────────────────────────────────────────────
    "    сервер начинает отвечать за {seconds}": "    the server starts answering in {seconds}",
    "⚡ Скорость у посетителей — {label}": "⚡ Speed for visitors — {label}",
    "<i>Посетители Chrome за {WINDOW_DAYS} дней, данные Google</i>": "<i>Chrome visitors over {WINDOW_DAYS} days, Google's data</i>",
    "Не подключено: 🔌 Подключения → ⚡ Скорость у посетителей Chrome. Бесплатно, нужен ключ Google; на сайт ничего ставить не нужно.":
        "Not connected: 🔌 Connections → ⚡ Speed for Chrome visitors. Free, needs a Google key; nothing to install on the site.",
    "Спрошу у Google {v}.": "I will ask Google {v}.",
    "в ближайшее утро": "next morning",
    "У Google мало данных по сайту — так у большинства небольших сайтов: Google считает только сайты, у которых достаточно посетителей в Chrome. Как сайт открывается сейчас, покажет PageSpeed Insights.":
        "Google has little data on the site — as with most small sites: Google counts only sites with enough Chrome visitors. How the site opens right now, PageSpeed Insights will show.",
    "<i>Числа — как у 3 из 4 посетителей, у остальных дольше. Google считает быстрым: страница появляется за 2.5 с или быстрее, кнопки откликаются за 0.2 с, вёрстка почти не прыгает.</i>":
        "<i>The numbers are for 3 of 4 visitors; the rest wait longer. Google calls fast: the page appears in 2.5 s or less, the buttons respond in 0.2 s, the layout barely jumps.</i>",
    "⚡ Подключить данные Google": "⚡ Connect Google's data",
    "Скорость у посетителей знаю только для страниц сайта": "I know the speed for visitors only for the site's pages",
    # ── handlers/settings.py ────────────────────────────────────────────────
    "только «сайт лёг»": "«site is down» only",
    "всё критичное": "everything critical",
    "статус-страница вкл.": "status page on",
    "статус-страница выкл.": "status page off",
    "нет": "none",
    "👥 Помощники": "👥 Helpers",
    "Помощник получает только эти два сообщения (и первое напоминание, пока сайт лежит), текстом без кнопок, и не может управлять ботом. Уйти сам может командой /stop.":
        "A helper gets only these two messages (and the first reminder while a site is down), as text without buttons, and cannot control the bot. They can leave with /stop.",
    "🌐 Публичная статус-страница": "🌐 Public status page",
    "выключена": "off",
    "включена": "on",
    "сторож": "watchdog",
    "«Сайт лёг» и «снова работает» приходят тебе и:": "«Site is down» and «up again» reach you and:",
    "«Сайт лёг» и «снова работает» сейчас приходят только тебе. Если ты в отпуске или сел телефон, о лежащем сайте никто не узнает.":
        "«Site is down» and «up again» reach only you right now. If you are on holiday or your phone dies, nobody learns about a down site.",
    "🕐 Часовой пояс: <b>{timezone}</b>, сейчас у тебя {time}.\nОт него зависят время сводок, тихие часы и все времена в сообщениях.{where}\n\nВыбери город или нажми «✏️ Другой» и пришли ключ вида <code>Europe/Prague</code>:":
        "🕐 Time zone: <b>{timezone}</b>, it is {time} for you now.\nThe digest times, quiet hours and every time in messages depend on it.{where}\n\nPick a city, or tap «✏️ Other» and send a key like <code>Europe/Prague</code>:",
    "Пришли ключ часового пояса из базы IANA, например <code>Europe/Prague</code> или <code>Asia/Tashkent</code>.":
        "Send a time zone key from the IANA database, for example <code>Europe/Prague</code> or <code>Asia/Tashkent</code>.",
    "Показывает, открываются ли сайты, простой за сутки/неделю/месяц и историю проблем без подробностей. Удобно давать клиентам или ставить в README.":
        "Shows whether the sites open, the downtime over a day/week/month and the problem history without details. Handy to give customers or to put in a README.",
    "Выключена. Включи — и по ссылке будет страница «всё ли работает» с аптаймом.": "Off. Turn it on — and the link shows an «is everything working» page with uptime.",
    "\n🔑 Секретная ссылка задана в .env (STATUS_PAGE_SLUG).": "\n🔑 The secret link is set in .env (STATUS_PAGE_SLUG).",
    "🌐 Включить статус-страницу?\n\nЕё увидит любой, кто узнает адрес: {n} {words}{words2} — работают ли, аптайм и история проблем без подробностей. Порты, tcp/ping-проверки, внутренние адреса и пути API на странице не показываются.\n\nОткрытая страница живёт по адресу …/status — его легко угадать. С секретной ссылкой без секретного хвоста страница отвечает «не найдено».":
        "🌐 Turn the status page on?\n\nAnyone who learns the address sees it: {n} {words}{words2} — whether they work, the uptime and the problem history without details. Ports, tcp/ping checks, internal addresses and API paths are not shown.\n\nAn open page lives at …/status — easy to guess. With a secret link the page answers «not found» without the secret tail.",
    "ничего не подключено": "nothing connected",
    "Прежняя ссылка больше не сработает": "The old link no longer works",
    "Владелец убрал тебя из помощников — тревоги больше не приходят.": "The owner removed you from the helpers — the alerts no longer come.",
    "строка на каждый сайт": "a line per site",
    "не присылаю": "not sent",
    "выключены": "off",
    "только когда сайт лёг — остальное, даже критичное, ждёт тихие часы": "only when a site is down — the rest, even critical, waits out the quiet hours",
    "всё критичное: сайт лёг, смена NS-серверов, сайт закрыт от поиска": "everything critical: a site down, changed NS servers, a site closed to search",
    "Сохранено, но расписание не обновилось — подробности в логе": "Saved, but the schedule did not update — details in the log",
    " По нему же выбираю, откуда раз в 6 ч мерить скорость «у посетителей»: {node_name}.": " It also picks where I measure the speed «for visitors» from every 6 h: {node_name}.",
    "Такого пояса не знаю. Формат: <code>Регион/Город</code>, например <code>Europe/Prague</code>.": "I don't know that zone. The format is <code>Region/City</code>, for example <code>Europe/Prague</code>.",
    "\n🔑 Секретная ссылка включена: без секретного хвоста страница отвечает «не найдено».": "\n🔑 The secret link is on: without the secret tail the page answers «not found».",
    "включена: {status_page_url}": "on: {status_page_url}",
    "Выключить секретную ссылку? Страница станет доступна всем по …/status.": "Turn the secret link off? The page becomes open to everyone at …/status.",
    "Выпустить новую секретную ссылку? Прежняя, которую ты уже раздал, перестанет работать.": "Issue a new secret link? The old one you have handed out stops working.",
    " · можно: {items}": " · available: {items}",
    "← Настройки": "← Settings",
    "🔗 Перешли эту ссылку тому, кто подстрахует тебя:\n\n{link}\n\nОн откроет её и нажмёт «Start» — и будет получать «сайт лёг» и «снова работает». Ссылка сработает один раз и живёт сутки — до {time}.":
        "🔗 Forward this link to the person who will back you up:\n\n{link}\n\nThey open it and tap «Start» — and get «site is down» and «up again». The link works once and lives a day — until {time}.",
    "Убрать {name}? «Сайт лёг» и «снова работает» перестанут ему приходить, а ему придёт сообщение, что ты его убрал.":
        "Remove {name}? «Site is down» and «up again» stop reaching them, and they get a message that you removed them.",
    "✏️ Другой": "✏️ Other",
    "✅ Часовой пояс: {key}, сейчас у тебя {time}.": "✅ Time zone: {key}, it is {time} for you now.",
    "Включена: {status_page_url}": "On: {status_page_url}",
    "🔑 Включить с секретной ссылкой": "🔑 Turn on with a secret link",
    "🌐 Включить открытой": "🌐 Turn on open",
    "🔗 Пригласить помощника": "🔗 Invite a helper",
    "Его уже нет": "Already gone",
    "{evening}:00, только если появилось новое после утренней сводки или что-то лежит (🔴)": "{evening}:00, only when something new came after the morning digest or something is down (🔴)",
    "🌐 Выключить": "🌐 Turn off",
    "🌐 Включить": "🌐 Turn on",
    "🔑 Секретная ссылка: выключить": "🔑 Secret link: turn off",
    "🔄 Новая ссылка": "🔄 New link",
    "🌍 Для посетителей\n\n🌐 Статус-страница — {sp}. Публичная страница «всё работает» с историей простоев — её можно дать посетителям.":
        "🌍 For the sites' visitors\n\n🌐 Status page — {sp}. A public «all systems go» page with the downtime history — you can give it to visitors.",
    " · {name} ⚠️ не отвечает": " · {name} ⚠️ not answering",
    " · {name} 🟠 не работает": " · {name} 🟠 not working",
    "🔔 Когда писать": "🔔 When to write",
    "🔌 Подключения": "🔌 Connections",
    "🌍 Для посетителей": "🌍 For visitors",
    "🕐 Часовой пояс": "🕐 Time zone",
    "🗑 Убрать {name}": "🗑 Remove {name}",
    "Убрал: ": "Removed: ",
    "🗓 Плановые работы": "🗓 Planned maintenance",
    "↩︎ Как на сервере ({timezone})": "↩︎ As on the server ({timezone})",
    "🔑 Сделать ссылку секретной": "🔑 Make the link secret",
    "🔔 Будить: всё критичное": "🔔 Wake me: everything critical",
    "🔔 Только «сайт лёг»": "🔔 «Site is down» only",
    "🌅 Коротко": "🌅 Short",
    "🌅 Каждый сайт": "🌅 Every site",
    "🔄 Новая ссылка (прежняя перестанет работать)": "🔄 New link (the old one stops working)",
    "← Помощники": "← Helpers",
    "🌙 выкл": "🌙 off",
    "📊 вс {h}:00": "📊 Sun {h}:00",
    "Да": "Yes",
    "Москва": "Moscow", "Калининград": "Kaliningrad", "Самара": "Samara", "Екатеринбург": "Yekaterinburg",
    "Новосибирск": "Novosibirsk", "Красноярск": "Krasnoyarsk", "Иркутск": "Irkutsk", "Владивосток": "Vladivostok",
    "Киев": "Kyiv", "Минск": "Minsk", "Алматы": "Almaty", "Тбилиси": "Tbilisi", "Ереван": "Yerevan", "Берлин": "Berlin",
    "Лондон": "London", "Нью-Йорк": "New York",
    # ── handlers/setup.py: the checklist ────────────────────────────────────
    "Если я раньше присылал копии базы — токен остался в них: отзови его у провайдера.": "If I sent database copies before, the token is in them: revoke it at the provider.",
    "⚠️ Сохранил, но проверить не смог: {service} не ответил. Проверю при следующем открытии «🔌 Подключения».":
        "⚠️ Saved, but could not check: {service} did not answer. I will check when «🔌 Connections» is opened next.",
    " через прокси {proxy_label}": " through the proxy {proxy_label}",
    "база данных": "database",
    "не на постоянном диске — при каждом обновлении сотрётся. Railway: правый клик по сервису → Attach Volume → /app/data, DB_PATH=/app/data/bot.db":
        "not on a persistent disk — wiped with every update. Railway: right-click the service → Attach Volume → /app/data, DB_PATH=/app/data/bot.db",
    "не пишется — проверь volume /app/data и права на файл": "not writable — check the /app/data volume and the file permissions",
    "тариф Railway": "Railway plan",
    "на пробном периоде через 30 дней с регистрации я остановлюсь молча — нужен Hobby": "on the trial I stop silently 30 days after sign-up — Hobby is needed",
    "💳 Railway: тариф": "💳 Railway: plan",
    "веб-сервер": "web server",
    "не отвечает на localhost:{webhook_port} — перезапусти бота, проверь WEBHOOK_PORT": "does not answer on localhost:{webhook_port} — restart the bot, check WEBHOOK_PORT",
    "публичный адрес без TLS": "public address without TLS",
    "http:// — секрет heartbeat идёт открытым текстом. Нужен reverse proxy с TLS и адрес https://":
        "http:// — the heartbeat secret travels in plain text. A reverse proxy with TLS and an https:// address are needed",
    "из PUBLIC_BASE_URL": "from PUBLIC_BASE_URL",
    "домен Railway": "Railway domain",
    "публичный адрес ({src})": "public address ({src})",
    "публичный адрес": "public address",
    "не задан — ссылки для задач и статус-страницы будут с заглушкой {PLACEHOLDER_HOST}": "not set — the links for jobs and the status page carry the {PLACEHOLDER_HOST} placeholder",
    "сайты": "sites",
    "ключи ссылок": "link keys",
    "в окружении задан {items}, но я его не использую: он совпадает с ключом бывшего виджета обратной связи (тот был виден посетителям) или был заменён кнопкой 🔑. Удали переменную из окружения — ссылки на карточках задач уже новые":
        "{items} is set in the environment, but I don't use it: it equals the key of the former feedback widget (visitors could see that one) or was replaced with the 🔑 button. Remove the variable from the environment — the links on the job cards are new already",
    "ключ ссылок для задач совпадает с ключом бывшего виджета обратной связи — он был виден посетителям сайтов, и любой из них сможет выдавать молчащую задачу за живую":
        "the key of the job links equals the key of the former feedback widget — visitors of the sites could see it, and any of them could pass a silent job off as alive",
    "🔑 Новый ключ ссылок для задач": "🔑 New key for the job links",
    "статус-страница": "status page",
    "вторая точка проверки (check-host.net)": "second vantage point (check-host.net)",
    "check-host.net не отвечает ({v}): тревога «сайт лёг» уходит без перепроверки извне": "check-host.net does not answer ({v}): the «site is down» alert goes out without an external re-check",
    "🌐 Вторая точка: выключить": "🌐 Second point: turn off",
    "настроен, но API отвечает ошибкой: проверь, что email сервис-аккаунта добавлен в пользователи ресурса в Search Console":
        "set up, but the API answers with an error: check that the service account's email is added to the property's users in Search Console",
    "🔎 Google: проверить": "🔎 Google: check",
    "токен есть, но Яндекс его не принял: токен истёк или у приложения нет прав webmaster:hostinfo и webmaster:verify": "there is a token, but Yandex rejected it: it expired or the application lacks the webmaster:hostinfo and webmaster:verify permissions",
    "🔎 Яндекс: проверить": "🔎 Yandex: check",
    "сейчас не ответил — проверю позже, токен не виноват": "did not answer right now — I will check later, the token is not to blame",
    "скорость у посетителей Chrome (Google)": "speed for Chrome visitors (Google)",
    "Google не отвечает на ключ ({v}): строка «у посетителей» не обновляется": "Google does not answer the key ({v}): the «for visitors» line is not updated",
    "⚡ Заменить ключ": "⚡ Replace the key",
    "⚡ Скорость у посетителей Chrome": "⚡ Speed for Chrome visitors",
    "токен есть, но GitHub его не принимает: истёк, отозван или скопирован не целиком": "there is a token, but GitHub rejects it: expired, revoked or not copied whole",
    "🐙 GitHub: проверить": "🐙 GitHub: check",
    "доступ к Docker": "access to Docker",
    "сокет Docker принадлежит группе root: нужна ALLOW_ROOT_GROUP_SOCKET=1 в .env или отфильтрованный доступ через socket-proxy (docs/SETUP.md)":
        "the Docker socket belongs to the root group: ALLOW_ROOT_GROUP_SOCKET=1 in .env or filtered access through socket-proxy (docs/SETUP.md) is needed",
    "🐳 Как подключить": "🐳 How to connect",
    "сокет смонтирован, но Docker не отвечает — автоперезапуск и очистка не работают; обычно помогает docker compose up -d":
        "the socket is mounted, but Docker does not answer — auto-restart and cleanup do not work; docker compose up -d usually helps",
    "🐳 Docker на хосте": "🐳 Docker on the host",
    "Внешний сторож {name}": "External watchdog {name}",
    "{state} — если бот упадёт, никто не узнает": "{state} — if the bot goes down, nobody will know",
    "🛡 Сторож: проверить": "🛡 Watchdog: check",
    "внешний сторож": "external watchdog",
    "🟠 Нужна твоя помощь: {n}": "🟠 Your help is needed: {n}",
    "⚠️ Не ответило: {n}": "⚠️ Did not answer: {n}",
    "✅ Всё подключённое работает": "✅ Everything connected works",
    "🟠 Новая версия ({sha}) не запустилась — работаю на прежней. Лог сборки — в сообщении «Новая версия бота не запустилась».":
        "🟠 The new version ({sha}) did not start — running the previous one. The build log is in the «New bot version did not start» message.",
    "✅ Сам бот: ": "✅ The bot itself: ",
    "➕ Подключить ещё ({n})": "➕ Connect more ({n})",
    "▱▱▱ Проверяю сам себя...": "▱▱▱ Checking myself...",
    "⚙️ Google": "⚙️ Google", "⚙️ Яндекс": "⚙️ Yandex", "⚙️ Скорость Chrome": "⚙️ Chrome speed", "⚙️ Cloudflare": "⚙️ Cloudflare",
    "⚙️ GitHub": "⚙️ GitHub", "⚙️ Сторож": "⚙️ Watchdog", "⚙️ Bing": "⚙️ Bing",
    # ── handlers/setup.py: the test alert and the last steps ────────────────
    "✅ Да, зазвонил": "✅ Yes, it rang",
    "🔕 Нет": "🔕 No",
    "🔴 Пробная тревога\nТак придёт сообщение, если сайт ляжет: со звуком, даже ночью и когда остальное приглушено.\n\nТелефон зазвонил?":
        "🔴 Test alert\nThis is how a message comes when a site goes down: with a sound, even at night and when the rest is muted.\n\nDid your phone ring?",
    "🔕 Тревога пришла без звука. Что обычно мешает:\n\n1. Звук выключен у этого чата: нажми моё имя вверху чата → «Уведомления» → включить.\n2. Уведомления Telegram на телефоне: настройки Telegram → «Уведомления и звуки» → «Личные чаты» включены.\n3. Режим «Не беспокоить» или «Фокусирование» на телефоне глушит всё — добавь Telegram в разрешённые приложения.\n4. Открыт Telegram на компьютере: пока ты там, телефон молчит. Это нормально — уйдёшь, и тревоги снова будут звонить на телефоне.\n\nПоправь и попробуй ещё раз.":
        "🔕 The alert came without a sound. What usually gets in the way:\n\n1. This chat is muted: tap my name at the top of the chat → «Notifications» → turn on.\n2. Telegram notifications on the phone: Telegram settings → «Notifications and Sounds» → «Private Chats» on.\n3. «Do Not Disturb» or a «Focus» mode on the phone silences everything — add Telegram to the allowed apps.\n4. Telegram is open on the computer: while you are there, the phone stays silent. That is normal — leave, and the alerts ring on the phone again.\n\nFix it and try again.",
    "Пробная тревога уже в пути — придёт в течение минуты.": "The test alert is on its way — it comes within a minute.",
    "Через минуту пришлю пробную тревогу. Сверни Telegram везде — на телефоне и на компьютере — и жди звонка.": "In a minute I send a test alert. Close Telegram everywhere — on the phone and on the computer — and wait for the ring.",
    "🔴 Пробная тревога\n✅ Звонит: если сайт ляжет, ты узнаешь сразу.": "🔴 Test alert\n✅ It rings: if a site goes down, you learn at once.",
    "🔔 Ещё раз через минуту": "🔔 Again in a minute",
    "🔔 Пробная тревога — проверим, что телефон зазвонит, если сайт ляжет. Чаще всего тревогу пропускают из-за выключенного звука у чата.":
        "🔔 Test alert — let's check that the phone rings if a site goes down. Most often an alert is missed because the chat is muted.",
    "🔔 Пробная тревога": "🔔 Test alert",
    "🛡 Сторож — если я остановлюсь, зависну или потеряю связь с Telegram, тебе напишет healthchecks.io. Бесплатно, 2 минуты.":
        "🛡 Watchdog — if I stop, hang or lose touch with Telegram, healthchecks.io writes to you. Free, 2 minutes.",
    "Ещё один шаг": "One more step",
    "Ещё два шага": "Two more steps",
    "Ещё три шага": "Three more steps",
    "{count}, чтобы моё молчание точно значило «всё в порядке»:": "{count}, so that my silence surely means «all is well»:",
    "⌛ Мастер прервался после перезапуска — начни заново: ⚙️ Настройки → 🔌 Подключения.": "⌛ The wizard was interrupted by a restart — start over: ⚙️ Settings → 🔌 Connections.",
    # ── handlers/setup.py: wizards ──────────────────────────────────────────
    "задано здесь, в чате (в .env {env})": "set here, in the chat (in .env {env})",
    "из .env ({env})": "from .env ({env})",
    "🌐 Вторая точка — бесплатный сервис check-host.net\n\n• Перепроверка перед тревогой «сайт лёг»: адрес сайта уходит на check-host.net, его серверы в других странах пробуют открыть сайт. Открывается у них — значит, сбой у меня, и я тебя не бужу. Туда же уходят почтовые серверы домена — проверить порт 25.\n• Скорость из региона: раз в 6 часов адрес главной каждого сайта уходит туда же — для строки «из России, 0.8 с» в карточке.\n\nВнутренние адреса (192.168.x, 10.x, .local, .lan) туда не уходят никогда.\n\nПерепроверка: {words} — {switch_source}.\nСкорость из региона: {words2} — {switch_source2}.":
        "🌐 Second vantage point — the free check-host.net service\n\n• A re-check before a «site is down» alert: the site's address goes to check-host.net, and its servers in other countries try to open the site. If it opens for them, the failure is mine and I don't wake you. The domain's mail servers go there too — to test port 25.\n• Speed from the region: every 6 hours the homepage address of every site goes there too — for the «from Russia, 0.8 s» line on the card.\n\nInternal addresses (192.168.x, 10.x, .local, .lan) never go there.\n\nRe-check: {words} — {switch_source}.\nSpeed from the region: {words2} — {switch_source2}.",
    "🌐 Перепроверку выключить": "🌐 Turn the re-check off",
    "🌐 Перепроверку включить": "🌐 Turn the re-check on",
    "⏱ Скорость из региона выключить": "⏱ Turn the regional speed off",
    "⏱ Скорость из региона включить": "⏱ Turn the regional speed on",
    "Включено": "On",
    "Выключено": "Off",
    "Перестанут выходить на связь: {items} — пока не вставишь им новые ссылки (покажу их сразу).": "These stop checking in: {items} — until you give them the new links (I show them right away).",
    "Задач и ботов пока нет — ссылки для новых будут с новым ключом.": "No jobs or bots yet — the links for new ones carry the new key.",
    "🔑 Выпустить новый ключ ссылок для задач?\n\n{who} Делай это, если ссылка могла попасть в чужие руки — например, лежала в файле репозитория.":
        "🔑 Issue a new key for the job links?\n\n{who} Do this if a link may have fallen into the wrong hands — it sat in a repository file, for example.",
    "🔑 Да, выпустить": "🔑 Yes, issue",
    "\n\nHEARTBEAT_SECRET в окружении больше не используется — удали переменную.": "\n\nHEARTBEAT_SECRET in the environment is no longer used — remove the variable.",
    "🔑 Новый ключ выпущен. Вставь каждой задаче и боту её новую ссылку (они есть и в карточке задачи, «🔗 Как подключена»):\n{links}\n\n{HEARTBEAT_SECRET_NOTE}{note}":
        "🔑 The new key is issued. Give every job and bot its new link (they are on the job's card too, «🔗 How it is connected»):\n{links}\n\n{HEARTBEAT_SECRET_NOTE}{note}",
    "🗑 Отключить": "🗑 Disconnect",
    "↩️ Брать из .env": "↩️ Take from .env",
    "Отключить {what}?": "Disconnect {what}?",
    "ссылку внешнего сторожа": "the external watchdog's link", "токен Яндекса": "the Yandex token", "ключ Bing": "the Bing key", "ключ Google о скорости": "the Google speed key",
    "ключ и ресурс Search Console": "the Search Console key and property", "хуки, токен и Zone ID Cloudflare": "the Cloudflare hooks, token and Zone ID",
    "токен GitHub": "the GitHub token",
    "\n\nЭто значение задано и в .env на сервере — его я тоже перестану использовать, пока не введёшь новое здесь или не нажмёшь «↩️ Брать из .env».":
        "\n\nThis value is also set in .env on the server — I stop using that too, until you enter a new one here or tap «↩️ Take from .env».",
    " Вернуть можно только новым значением.": " It can only be brought back with a new value.",
    "\n\nПоставь check на паузу в healthchecks.io — иначе он пришлёт письмо «бот упал».": "\n\nPause the check in healthchecks.io — otherwise it sends a «the bot is down» email.",
    "🗑 Да, отключить": "🗑 Yes, disconnect",
    "Снова беру из .env": "Taking from .env again",
    "Отключено здесь — значение из .env не использую.": "Disconnected here — the value from .env is not used.",
    "🌍 Публичный адрес на Railway\n\n1. Открой сервис → <b>Settings → Networking → Generate Domain</b>, порт <b>{webhook_port}</b>.\n2. Railway передеплоит бота, и адрес подхватится сам — переменная PUBLIC_BASE_URL не нужна.\n3. Нажми «🔄 Проверить снова».":
        "🌍 Public address on Railway\n\n1. Open the service → <b>Settings → Networking → Generate Domain</b>, port <b>{webhook_port}</b>.\n2. Railway redeploys the bot and the address is picked up by itself — no PUBLIC_BASE_URL variable needed.\n3. Tap «🔄 Check again».",
    "🌍 Публичный адрес\n\n1. Поставь перед ботом reverse proxy с TLS (Caddy, nginx или Cloudflare Tunnel) на 127.0.0.1:{webhook_port}. Голый проброс порта не подходит: секрет heartbeat пойдёт открытым текстом.\n2. Пропиши в .env: <code>PUBLIC_BASE_URL=https://bot.example.com</code>.\n3. Перезапусти бота и нажми «🔄 Проверить снова».\n\nПошагово — README.ru.md, раздел «Публичный адрес на своём сервере».":
        "🌍 Public address\n\n1. Put a reverse proxy with TLS (Caddy, nginx or Cloudflare Tunnel) in front of the bot on 127.0.0.1:{webhook_port}. A bare port forward will not do: the heartbeat secret would travel in plain text.\n2. In .env set <code>PUBLIC_BASE_URL=https://bot.example.com</code>.\n3. Restart the bot and tap «🔄 Check again».\n\nStep by step — README.md, the section «Public address on your own server».",
    "🐳 Docker на хосте бота\n\nДаёт автоперезапуск упавших контейнеров из списка. Очистка диска — отдельно и по желанию: с <code>AUTO_CLEANUP=1</code> при переполнении удаляю только висячие образы и кэш сборки старше суток, не чаще раза в 12 ч, и пишу, что удалил. Остановленные контейнеры и образы с тегами не трогаю.\n\n1. В docker-compose.yml раскомментируй строку\n<code>- /var/run/docker.sock:/var/run/docker.sock</code>\n2. В .env перечисли контейнеры: <code>AUTORESTART_CONTAINERS=app,db</code> — кроме контейнера самого бота: его я не перезапускаю\n3. <code>docker compose up -d</code> и «🔄 Проверить снова».\n\nСокет даёт root-доступ к хосту: через него можно сделать с сервером что угодно. Включай только на сервере, который полностью твой. Безопаснее — отфильтрованный доступ через socket-proxy: docs/SETUP.md, «Свой сервер: доступ к Docker».":
        "🐳 Docker on the bot's host\n\nGives auto-restart of the listed containers when they go down. Disk cleanup is separate and optional: with <code>AUTO_CLEANUP=1</code>, when the disk is full I remove only dangling images and build cache older than a day, at most once in 12 h, and say what I removed. Stopped containers and tagged images I leave alone.\n\n1. In docker-compose.yml uncomment the line\n<code>- /var/run/docker.sock:/var/run/docker.sock</code>\n2. In .env list the containers: <code>AUTORESTART_CONTAINERS=app,db</code> — except the bot's own container: I don't restart it\n3. <code>docker compose up -d</code> and «🔄 Check again».\n\nThe socket gives root access to the host: anything can be done to the server through it. Turn it on only on a server that is entirely yours. Safer — filtered access through socket-proxy: docs/SETUP.md, «Own server: access to Docker».",
    "🔗 Вставить ссылку": "🔗 Paste the link",
    "Понял, больше не напоминаю": "Got it, no more reminders",
    "✅ Понял: аккаунт Railway на Hobby — больше не напоминаю.": "✅ Got it: the Railway account is on Hobby — no more reminders.",
    "Подключён, ссылка введена в боте.": "Connected, the link was entered in the bot.",
    "Подключён через .env.": "Connected through .env.",
    "🛡 Внешний сторож\n\n{state_line}\n\nБот следит за сайтами, а кто следит за ботом? healthchecks.io (бесплатно).\n\n1. Зарегистрируйся на <a href=\"https://healthchecks.io\">healthchecks.io</a>, создай check с периодом 5 минут.\n2. Скопируй ссылку вида <code>https://hc-ping.com/…</code> и нажми «🔗 Вставить ссылку».\n3. Бот будет выходить с ним на связь каждые 5 минут; замолчит — healthchecks пришлёт письмо.":
        "🛡 External watchdog\n\n{state_line}\n\nThe bot watches the sites, but who watches the bot? healthchecks.io (free).\n\n1. Sign up at <a href=\"https://healthchecks.io\">healthchecks.io</a> and create a check with a 5-minute period.\n2. Copy the link like <code>https://hc-ping.com/…</code> and tap «🔗 Paste the link».\n3. The bot checks in with it every 5 minutes; if it goes silent — healthchecks sends an email.",
    "🔗 Пришли ссылку check-а из healthchecks.io (начинается с https://hc-ping.com/).": "🔗 Send the check's link from healthchecks.io (it starts with https://hc-ping.com/).",
    "Нужна https-ссылка. Попробуй ещё раз:": "An https link is needed. Try again:",
    "❌ Сторож не на связи: {error}. Проверь, что скопировал ссылку целиком и check не удалён, — и пришли её ещё раз, или «✖️ Отмена».":
        "❌ The watchdog is out of touch: {error}. Check that you copied the whole link and the check is not deleted — and send it again, or «✖️ Cancel».",
    "✅ Сторож подключён и на связи. Дальше выхожу с ним на связь каждые 5 минут.": "✅ The watchdog is connected and in touch. From now on I check in with it every 5 minutes.",
    "Отключено. Если я раньше присылал копии базы — ссылка сторожа осталась в них: пересоздай check на healthchecks.io.":
        "Disconnected. If I sent database copies before, the watchdog's link is in them: recreate the check on healthchecks.io.",
    "🔑 Ввести токен": "🔑 Enter the token",
    "Токен введён в боте.": "The token was entered in the bot.",
    "Токен взят из .env.": "The token comes from .env.",
    "Пока не подключён.": "Not connected yet.",
    "Пока не подключено.": "Not connected yet.",
    "🔎 Яндекс.Вебмастер\n\n{state_line}\n\nДаёт число страниц в поиске, ИКС и тревоги о фатальных проблемах сайта.\n\n1. Открой <a href=\"https://oauth.yandex.ru/\">oauth.yandex.ru</a> → «Создать» → «Для авторизации пользователей». Название и иконка — любые, платформа «Веб-сервисы», Redirect URI <code>https://oauth.yandex.ru/verification_code</code>, в дополнительных правах — <b>webmaster:hostinfo</b> и <b>webmaster:verify</b>.\n2. Открой <code>https://oauth.yandex.ru/authorize?response_type=token&amp;client_id=</code> и допиши ClientID со страницы приложения — Яндекс покажет токен. Надпись «Сервис не верифицирован» не мешает: приложение твоё.\n3. Нажми «🔑 Ввести токен» и пришли его сюда — я сразу проверю живым запросом.\n\nПриложение уже есть, но без <b>webmaster:verify</b>? На oauth.yandex.ru открой его → «Редактировать», добавь это право, сохрани и получи токен заново (шаг 2): старый токен нового права не получит.":
        "🔎 Yandex.Webmaster\n\n{state_line}\n\nGives the number of pages in search, the site quality index and alerts about fatal site problems.\n\n1. Open <a href=\"https://oauth.yandex.ru/\">oauth.yandex.ru</a> → Create → an application for user authorization. Any name and icon, platform Web services, Redirect URI <code>https://oauth.yandex.ru/verification_code</code>, and among the additional permissions <b>webmaster:hostinfo</b> and <b>webmaster:verify</b>.\n2. Open <code>https://oauth.yandex.ru/authorize?response_type=token&amp;client_id=</code> followed by the ClientID from the application's page — Yandex shows the token. The «service not verified» label does no harm: the application is yours.\n3. Tap «🔑 Enter the token» and send it here — I check it with a live request at once.\n\nThe application already exists but without <b>webmaster:verify</b>? Open it on oauth.yandex.ru → Edit, add this permission, save and get the token again (step 2): the old token will not gain the new permission.",
    "🔑 Пришли OAuth-токен Яндекса одним сообщением.": "🔑 Send the Yandex OAuth token in one message.",
    "Не похоже на токен. Попробуй ещё раз:": "That does not look like a token. Try again:",
    "❌ Яндекс не принял токен (401/403): проверь, что у приложения есть права webmaster:hostinfo и webmaster:verify и токен получен после того, как их выдали, — и пришли другой, или «✖️ Отмена».":
        "❌ Yandex rejected the token (401/403): check that the application has the webmaster:hostinfo and webmaster:verify permissions and the token was issued after they were granted — and send another, or «✖️ Cancel».",
    ": верифицированных хостов {hosts}": ": verified hosts {hosts}",
    "✅ Яндекс.Вебмастер подключён{counted}.": "✅ Yandex.Webmaster is connected{counted}.",
    "Отключено. ": "Disconnected. ",
    "🔑 Ввести ключ": "🔑 Enter the key",
    "Ключ введён в боте.": "The key was entered in the bot.",
    "Ключ взят из .env.": "The key comes from .env.",
    "⚡ Скорость у посетителей Chrome\n\n{state_line}\n\nGoogle собирает, сколько реальные посетители в Chrome ждут каждый сайт, и отдаёт эти числа бесплатно. На сайты ничего ставить не нужно. У небольших сайтов данных часто нет: Google считает только сайты, у которых достаточно посетителей в Chrome.\n\n1. Открой <a href=\"https://console.cloud.google.com/apis/library/chromeuxreport.googleapis.com\">Chrome UX Report API</a> в Google Cloud (войди, создай проект, если спросит) и нажми <b>Enable</b>.\n2. Там же: <b>Credentials → Create credentials → API key</b>. Скопируй ключ.\n3. Нажми «🔑 Ввести ключ» и пришли его сюда — я сразу проверю живым запросом.\n\nКлюч бесплатный и даёт доступ только к этим общедоступным числам.":
        "⚡ Speed for Chrome visitors\n\n{state_line}\n\nGoogle collects how long real Chrome visitors wait for every site and gives these numbers away for free. Nothing to install on the sites. Small sites often have no data: Google counts only sites with enough Chrome visitors.\n\n1. Open the <a href=\"https://console.cloud.google.com/apis/library/chromeuxreport.googleapis.com\">Chrome UX Report API</a> in Google Cloud (sign in, create a project if asked) and tap <b>Enable</b>.\n2. There: <b>Credentials → Create credentials → API key</b>. Copy the key.\n3. Tap «🔑 Enter the key» and send it here — I check it with a live request at once.\n\nThe key is free and gives access only to these public numbers.",
    "🔑 Пришли ключ Google API одним сообщением.": "🔑 Send the Google API key in one message.",
    "Не похоже на ключ Google API (он вида AIza…). Попробуй ещё раз:": "That does not look like a Google API key (they look like AIza…). Try again:",
    "❌ Google не принял ключ. Проверь, что Chrome UX Report API включён в том же проекте, где создан ключ, и что ключ скопирован целиком, — и пришли другой, или «✖️ Отмена».":
        "❌ Google rejected the key. Check that the Chrome UX Report API is enabled in the same project where the key was created, and that the key is copied whole — and send another, or «✖️ Cancel».",
    "✅ Данные Google о скорости подключены. Спрошу про твои сайты в ближайшие минуты, дальше — каждое утро; числа появятся на карточках.":
        "✅ Google's speed data is connected. I ask about your sites in the next minutes, then every morning; the numbers appear on the cards.",
    "1️⃣ Указать ресурс": "1️⃣ Set the property",
    "2️⃣ Прислать JSON-ключ": "2️⃣ Send the JSON key",
    "Ресурс: <code>{prop}</code>": "Property: <code>{prop}</code>",
    "Ресурс не указан": "No property set",
    "ключ: {client_email}": "key: {client_email}",
    "ключ не загружен: {problem}": "no key loaded: {problem}",
    "ключ не загружен": "no key loaded",
    "🔎 Google Search Console\n\n{gsc_state_line}\n\nДаёт тревогу «главная выпала из индекса» тем же днём и клики/показы неделя к неделе в воскресном отчёте.\n\n1. <a href=\"https://console.cloud.google.com/iam-admin/serviceaccounts\">Google Cloud → Service Accounts</a>: создай аккаунт, вкладка Keys → Add key → JSON. Файл скачается.\n2. <a href=\"https://console.cloud.google.com/apis/library/searchconsole.googleapis.com\">Включи Google Search Console API</a> в том же проекте.\n3. В Search Console → настройки ресурса → Пользователи → добавь email сервис-аккаунта (он есть в JSON, поле client_email).\n4. Здесь: «1️⃣ Указать ресурс» (например <code>sc-domain:example.com</code>) и «2️⃣ Прислать JSON-ключ» файлом.":
        "🔎 Google Search Console\n\n{gsc_state_line}\n\nGives the «homepage dropped out of the index» alert the same day and week-over-week clicks/impressions in the Sunday report.\n\n1. <a href=\"https://console.cloud.google.com/iam-admin/serviceaccounts\">Google Cloud → Service Accounts</a>: create an account, the Keys tab → Add key → JSON. The file downloads.\n2. <a href=\"https://console.cloud.google.com/apis/library/searchconsole.googleapis.com\">Enable the Google Search Console API</a> in the same project.\n3. In Search Console → property settings → Users → add the service account's email (it is in the JSON, the client_email field).\n4. Here: «1️⃣ Set the property» (for example <code>sc-domain:example.com</code>) and «2️⃣ Send the JSON key» as a file.",
    "1️⃣ Пришли ресурс Search Console: <code>sc-domain:example.com</code> (доменный, покрывает поддомены) или <code>https://example.com/</code>.":
        "1️⃣ Send the Search Console property: <code>sc-domain:example.com</code> (a domain one, covers subdomains) or <code>https://example.com/</code>.",
    "Формат: <code>sc-domain:example.com</code> или <code>https://example.com/</code>": "The format is <code>sc-domain:example.com</code> or <code>https://example.com/</code>",
    "✅ Ресурс сохранён: <code>{prop}</code>\n{gsc_state_line}": "✅ Property saved: <code>{prop}</code>\n{gsc_state_line}",
    "2️⃣ Пришли JSON-ключ сервис-аккаунта файлом (или вставь его текст).": "2️⃣ Send the service account's JSON key as a file (or paste its text).",
    "Файл слишком большой для ключа сервис-аккаунта.": "The file is too big for a service account key.",
    "Это не JSON-ключ сервис-аккаунта (нужны поля client_email и private_key).": "That is not a service account JSON key (the client_email and private_key fields are needed).",
    "✅ Ключ сохранён. Теперь укажи ресурс: «1️⃣ Указать ресурс».": "✅ The key is saved. Now set the property: «1️⃣ Set the property».",
    "✅ Google Search Console подключён, API отвечает.": "✅ Google Search Console is connected, the API answers.",
    "Ключ сохранён, но API пока отвечает ошибкой. Чаще всего не сделан шаг 3: добавь <code>{client_email}</code> в пользователи ресурса в Search Console и нажми «{back}».":
        "The key is saved, but the API still answers with an error. Most often step 3 is missing: add <code>{client_email}</code> to the property's users in Search Console and tap «{back}».",
    "🚀 Добавить deploy hook": "🚀 Add a deploy hook",
    "🧹 Токен для сброса кэша": "🧹 Token for purging the cache",
    "deploy hooks: нет": "deploy hooks: none",
    "сброс кэша: настроен": "cache purge: set up",
    "сброс кэша: нет": "cache purge: none",
    "пересобираю сам: ": "rebuilding by myself: ",
    "да, ": "yes, ",
    "☁️ Cloudflare\n\n{cf_state_line}\n\n<b>Deploy hook</b> даёт кнопку «🚀 Пересобрать сайт» в тревогах. ⚠️ Пока пересборка не выключена, я и сам вызываю хук, когда сайт падает, — не чаще раза в час на хук и никогда на паузе; выключить — «🤖 Что делаю сам». Где взять: Cloudflare Pages → проект → Settings → Builds → Deploy hooks → Add. Пришли сюда «хост URL».\n\n<b>Сброс кэша</b> даёт кнопку «🧹»: API-токен с правами Zone → Read и Zone → Cache Purge — без первого Cloudflare не даст боту зону; «🧹 Токен для сброса кэша» откроет форму Cloudflare, где все нужные права уже отмечены, — и Zone ID со страницы Overview домена.\n\n<b>Журнал и деплои</b>: добавь тому же токену Account → Account Settings → Read и Account → Cloudflare Pages → Read — тогда я звоню об опасных изменениях в аккаунте (удалили запись DNS или правило переадресации, сменили DNSSEC, NS или режим SSL, создали API-токен, вошли с нового адреса), пишу в утренней сводке, сколько изменилось за сутки, и называю причину короткого простоя («деплой Pages … в 14:02»). С Zone → DNS → Read, Zone → Workers Routes → Read и Account → Workers Scripts → Read раз в сутки сверяю, что опубликовано, но не под присмотром, и звоню о записях DNS, через которые можно захватить поддомен. С Zone → Bot Management → Read вижу, пускает ли Cloudflare ИИ-ассистентов.":
        "☁️ Cloudflare\n\n{cf_state_line}\n\nA <b>deploy hook</b> gives the «🚀 Rebuild the site» button in alerts. ⚠️ Until rebuilding is switched off, I call the hook myself when the site goes down — at most once an hour per hook and never while paused; to switch off — «🤖 What I do by myself». Where to get it: Cloudflare Pages → project → Settings → Builds → Deploy hooks → Add. Send «host URL» here.\n\n<b>Cache purge</b> gives the «🧹» button: an API token with the Zone → Read and Zone → Cache Purge permissions — without the first Cloudflare does not give the bot the zone; «🧹 Token for purging the cache» opens Cloudflare's form with every permission it needs already ticked — and the Zone ID from the domain's Overview page.\n\n<b>Audit log and deployments</b>: add Account → Account Settings → Read and Account → Cloudflare Pages → Read to the same token — then I ring about dangerous changes in the account (a DNS record or a redirect rule deleted, DNSSEC, the nameservers or the SSL mode changed, an API token created, a login from a new address), say in the morning digest how much changed in a day, and name the cause of a short outage («Pages deployment … at 14:02»). With Zone → DNS → Read, Zone → Workers Routes → Read and Account → Workers Scripts → Read I compare daily what is published with what is watched, and ring about DNS records a subdomain can be taken over through. With Zone → Bot Management → Read I see whether Cloudflare lets AI assistants in.",
    "🚀 Пришли хост и URL deploy hook через пробел:\n<code>example.com https://api.cloudflare.com/client/v4/pages/webhooks/deploy_hooks/…</code>":
        "🚀 Send the host and the deploy hook URL separated by a space:\n<code>example.com https://api.cloudflare.com/client/v4/pages/webhooks/deploy_hooks/…</code>",
    "Формат: <code>example.com https://api.cloudflare.com/…</code>": "The format is <code>example.com https://api.cloudflare.com/…</code>",
    " У тебя есть {items}: пришли «{like} URL».": " You have {items}: send «{like} URL».",
    " Сначала добавь сайт, потом хук.": " Add the site first, then the hook.",
    "Ни один сайт не открывается по {host} — хук не сработал бы.{hint}": "No site opens at {host} — the hook would never fire.{hint}",
    "✅ Deploy hook для {host} сохранён.\n{cf_state_line}": "✅ The deploy hook for {host} is saved.\n{cf_state_line}",
    "🧹 Пришли API-токен Cloudflare.\n\n«↗️ Создать токен в Cloudflare» открывает форму, где все права уже отмечены: нажми «Continue to summary» → «Create Token» и скопируй токен — Cloudflare показывает его один раз. Форма даёт доступ ко всем твоим доменам; сузить до одного можно в «Zone policy».\n\nПрава, если создаёшь сам: на зону — Zone → Read, Cache Purge → Purge, DNS → Read, Workers Routes → Read, Bot Management → Read; на аккаунт — Account Settings → Read, Cloudflare Pages → Read, Workers Scripts → Read. Без первых двух токен не подойдёт; остальные дают журнал изменений, причину простоя, опубликованное без присмотра и проверку ИИ-ботов.":
        "🧹 Send a Cloudflare API token.\n\n«↗️ Create the token in Cloudflare» opens the form with every permission already ticked: press «Continue to summary» → «Create Token» and copy the token — Cloudflare shows it only once. The form covers all your domains; you can narrow it to one under «Zone policy».\n\nThe permissions, if you make it yourself: for the zone — Zone → Read, Cache Purge → Purge, DNS → Read, Workers Routes → Read, Bot Management → Read; for the account — Account Settings → Read, Cloudflare Pages → Read, Workers Scripts → Read. Without the first two the token will not do; the rest give the change log, the cause of an outage, what is published but unwatched and the AI-bot check.",
    "↗️ Создать токен в Cloudflare": "↗️ Create the token in Cloudflare",
    "Не похоже на API-токен Cloudflare.": "That does not look like a Cloudflare API token.",
    "❌ Cloudflare не принял токен: нужен API-токен с правами Zone → Zone → Read и Zone → Cache Purge на зону сайта, скопированный целиком. Пришли другой, или «✖️ Отмена».":
        "❌ Cloudflare rejected the token: an API token with Zone → Zone → Read and Zone → Cache Purge on the site's zone is needed, copied whole. Send another, or «✖️ Cancel».",
    "✅ Токен сохранён, Cloudflare его принял.": "✅ The token is saved, Cloudflare accepted it.",
    "⚠️ Токен сохранил, но подтвердить не смог: Cloudflare не ответил (или это токен аккаунта) — проверю при первом сбросе кэша.":
        "⚠️ Saved the token, but could not confirm it: Cloudflare did not answer (or it is an account token) — I check at the first cache purge.",
    "🆔 Пришли Zone ID (32 hex-символа со страницы Overview домена в Cloudflare).": "🆔 Send the Zone ID (32 hex characters from the domain's Overview page in Cloudflare).",
    "Zone ID — это 32 hex-символа. Попробуй ещё раз:": "A Zone ID is 32 hex characters. Try again:",
    "✅ Zone ID сохранён — проверю при первом сбросе кэша.\n{cf_state_line}": "✅ The Zone ID is saved — I check it at the first cache purge.\n{cf_state_line}",
    "👤 Чьи репозитории": "👤 Whose repositories",
    "токен введён в боте": "token entered in the bot",
    "токен из .env": "token from .env",
    "токен из .env отключён здесь": "token from .env disconnected here",
    "токена нет": "no token",
    "владельца токена": "the token's owner",
    "{token} · репозитории: {words}": "{token} · repositories: {words}",
    "🐙 GitHub\n\n{gh_state_line}\n\nРаз в неделю, в воскресном отчёте — что прибрать в репозиториях: PR старше недели, лишние ветки, выключенное удаление веток после мержа, красный CI на основной ветке, репозитории, которые пропали, уязвимости от Dependabot. Только чтение; когда всё в порядке, раздела нет.\n\n1. <a href=\"https://github.com/settings/personal-access-tokens/new\">GitHub → Settings → Developer settings → Fine-grained tokens → Generate new token</a>.\n2. Repository access: <b>All repositories</b>. Permissions → Repository, всё <b>Read-only</b>: Metadata, Contents, Pull requests, Commit statuses; по желанию Dependabot alerts.\n3. «🔑 Ввести токен» — пришли его сюда, я проверю живым запросом и удалю сообщение.\n\nРепозитории организации: выбери её в Resource owner при создании токена и укажи её в «👤 Чьи репозитории».":
        "🐙 GitHub\n\n{gh_state_line}\n\nOnce a week, in the Sunday report — what to tidy in the repositories: PRs older than a week, stray branches, branch deletion after merge switched off, red CI on the main branch, vanished repositories, Dependabot vulnerabilities. Read-only; when all is well, there is no section.\n\n1. <a href=\"https://github.com/settings/personal-access-tokens/new\">GitHub → Settings → Developer settings → Fine-grained tokens → Generate new token</a>.\n2. Repository access: <b>All repositories</b>. Permissions → Repository, all <b>Read-only</b>: Metadata, Contents, Pull requests, Commit statuses; optionally Dependabot alerts.\n3. «🔑 Enter the token» — send it here, I check it with a live request and delete the message.\n\nAn organisation's repositories: pick it as the Resource owner when creating the token and set it in «👤 Whose repositories».",
    "🔑 Пришли токен GitHub одним сообщением (начинается с <code>github_pat_</code>).": "🔑 Send the GitHub token in one message (it starts with <code>github_pat_</code>).",
    "Не похоже на токен GitHub. Попробуй ещё раз:": "That does not look like a GitHub token. Try again:",
    "❌ GitHub не принял токен. Проверь, что он скопирован целиком и не истёк, — и пришли другой, или «✖️ Отмена».":
        "❌ GitHub rejected the token. Check that it is copied whole and has not expired — and send another, or «✖️ Cancel».",
    "✅ GitHub подключён: аккаунт {login}. Первый раздел придёт в воскресном отчёте — если будет что прибрать.":
        "✅ GitHub is connected: account {login}. The first section comes in the Sunday report — if there is anything to tidy.",
    "👤 Пришли логин пользователя или организации, чьи репозитории смотреть. <code>-</code> — репозитории владельца токена.":
        "👤 Send the login of the user or organisation whose repositories to watch. <code>-</code> — the token owner's repositories.",
    "Логин GitHub — латиница, цифры и дефис, до 39 символов.": "A GitHub login is Latin letters, digits and a hyphen, up to 39 characters.",
    "✅ Сохранено: {gh_state_line}": "✅ Saved: {gh_state_line}",
    "нет ответа": "no answer",
    # ── handlers/billing.py: «💳 Оплаты» ───────────────────────────
    "💳 Оплаты": "💳 Payments",
    "← Оплаты": "← Payments",
    "➕ Сервер или подписка": "➕ Server or subscription",
    "Хостинг без API не скажет, что на балансе кончаются деньги, — сервер просто перестанет отвечать. "
    "Запиши сюда, сколько и когда списывается: напомню 🟠 за 7 и 3 дня и 🔴 в день списания.":
        "A hosting without an API will not say the balance is running out — the server simply stops answering. "
        "Write down here how much is charged and when: I remind 🟠 7 and 3 days before and 🔴 on the day of the charge.",
    "{icon} Следующее списание — {date} ({when}), {amount}, {period}.":
        "{icon} Next charge — {date} ({when}), {amount}, {period}.",
    "Панель: {host}": "Panel: {host}",
    "Панель не задана.": "No panel set.",
    "Проверки этого сервера: {labels}.": "Checks of this server: {labels}.",
    "Если после даты списания перестанут отвечать все — назову в тревоге причину: похоже на неоплату. "
    "Отвечают на следующий день после списания — сам сдвину дату на период вперёд.":
        "If all of them stop answering after the charge date, the alert names the cause: looks like non-payment. "
        "They answer the day after the charge — I move the date one period on myself.",
    "Проверки сервера не выбраны: я не узнаю, что его заблокировали, и сам дату не сдвину — "
    "после оплаты нажми «✅ Оплачено».":
        "No checks of the server picked: I will not know it was blocked and will not move the date myself — "
        "after paying, tap «✅ Paid».",
    "✅ Оплачено — следующее {date}": "✅ Paid — next {date}",
    "🔗 Проверки сервера": "🔗 Server checks",
    "Такой записи больше нет": "That entry is gone",
    "Такого сайта больше нет": "That site is gone",
    "✅ {name}: записал оплату. Следующее списание — {date}, {amount}.":
        "✅ {name}: payment noted. Next charge — {date}, {amount}.",
    "🗑 Убрать «{name}»? Напоминаний об оплате больше не будет.":
        "🗑 Remove «{name}»? There will be no more payment reminders.",
    "🔗 Проверки сервера «{name}»\n\nВыбери, что работает на этом сервере, — например, его порты tcp://. Если "
    "после даты списания перестанут отвечать все, в тревоге будет причина: похоже на неоплату. Отвечают на "
    "следующий день после списания — сам сдвину дату на период вперёд.":
        "🔗 Checks of the server «{name}»\n\nPick what runs on this server — its tcp:// ports, for example. If all "
        "of them stop answering after the charge date, the alert will name the cause: looks like non-payment. They "
        "answer the day after the charge — I move the date one period on myself.",
    "Пока выбирать не из чего: добавь сервер в сайты — например, tcp://адрес:порт.":
        "Nothing to pick yet: add the server to the sites — tcp://address:port, for example.",
    "💳 Сервер или подписка\n\n{intro}\n\nКак назвать? Например: <code>justhost VPN</code>.":
        "💳 Server or subscription\n\n{intro}\n\nWhat to call it? For example: <code>justhost VPN</code>.",
    "Нужно название до {n} символов. Попробуй ещё раз:": "A name of up to {n} characters is needed. Try again:",
    "Сколько списывается? С валютой, как в счёте: <code>¥62.60</code>, <code>$5</code>, <code>450 ₽</code>.":
        "How much is charged? With the currency, as on the invoice: <code>¥62.60</code>, <code>$5</code>, "
        "<code>450 ₽</code>.",
    "Нужна сумма с цифрами, до {n} символов. Например: <code>¥62.60</code>.":
        "A sum with digits, up to {n} characters, is needed. For example: <code>¥62.60</code>.",
    "Когда следующее списание? Дата — <code>06.01.2027</code> — или день месяца — <code>6</code>.":
        "When is the next charge? A date — <code>06.01.2027</code> (day.month.year) — or a day of the month — "
        "<code>6</code>.",
    "Не понял дату. Нужна дата не в прошлом и не дальше года: <code>06.01.2027</code> или день месяца — <code>6</code>.":
        "I did not get the date. It must not be in the past or more than a year away: <code>06.01.2027</code> "
        "(day.month.year) or a day of the month — <code>6</code>.",
    "Как часто списывается?": "How often is it charged?",
    "Где пополняется баланс? Пришли адрес панели хостинга — <code>https://…</code> — я поставлю на него кнопку в "
    "напоминаниях.":
        "Where is the balance topped up? Send the address of the hosting panel — <code>https://…</code> — I will put "
        "a button to it in the reminders.",
    "Без ссылки": "No link",
    "Нужен адрес, который начинается с https://. Или нажми «Без ссылки».":
        "An address starting with https:// is needed. Or tap «No link».",
    "Шаги прервались — начни заново.": "The steps were interrupted — start over.",
    "✅ Записал «{name}».": "✅ Saved «{name}».",
    "{icon} Следующее списание — {date} ({when}), {period}.": "{icon} Next charge — {date} ({when}), {period}.",
    "✅ {name}: записал оплату. Следующее списание — {date}.": "✅ {name}: payment noted. Next charge — {date}.",
    # ── handlers/billing.py: «📄 Список из GitHub» ──────────────────────────
    "📄 Список из GitHub": "📄 List from GitHub",
    "Не записал «{name}» ({date}, {amount}): оплат с напоминанием уже {n} — больше не веду. "
    "Убери одну из них — здесь или в файле — и добавь снова.":
        "«{name}» ({date}, {amount}) is not saved: there are {n} payments with reminders already — I keep no more. "
        "Remove one of them — here or in the file — and add it again.",
    "<b>С напоминанием</b>": "<b>With reminders</b>",
    "… и ещё {n} — весь список в файле": "… and {n} more — the whole list is in the file",
    "Записей с напоминанием нет.": "No entries with reminders.",
    "📄 Из файла <code>{addr}</code>, прочитан {when}.": "📄 From the file <code>{addr}</code>, read {when}.",
    "📄 Из файла <code>{addr}</code> — ещё не прочитан.": "📄 From the file <code>{addr}</code> — not read yet.",
    "📄 Запись из файла{file} — название, сумма, период и ссылка меняются там. Дату веду сам; из файла беру её, "
    "когда она там изменилась.":
        "📄 An entry of the file{file} — its name, sum, period and link are changed there. I keep the date myself "
        "and take it from the file when it changes there.",
    "↗️ Файл на GitHub": "↗️ File on GitHub",
    "Эта запись из файла — убери её там, и она исчезнет здесь.":
        "This entry comes from the file — remove it there and it will go from here.",
    "Обязательно только <code>name</code>; для напоминаний нужна и дата <code>next_charge</code>. "
    "Закрытый репозиторий читаю токеном GitHub из «🔌 Подключения» — ему нужен доступ на чтение "
    "Contents этого репозитория; открытый читается без токена.":
        "Only <code>name</code> is required; reminders also need the date <code>next_charge</code>. "
        "A private repository is read with the GitHub token from «🔌 Connections» — it needs read access to "
        "Contents of that repository; a public one is read without a token.",
    "📄 Пришли адрес файла: <code>владелец/репозиторий:путь/к/файлу.toml</code> — или ссылку на файл на "
    "GitHub. Читаю основную ветку репозитория. Ветку из ссылки отбрасываю — если в её названии есть «/», "
    "пришли адрес в первом виде.":
        "📄 Send the address of the file: <code>owner/repository:path/to/file.toml</code> — or a link to the file "
        "on GitHub. I read the default branch of the repository. The branch of a link is dropped — if its name "
        "has a «/» in it, send the address in the first form.",
    "📄 Указать файл": "📄 Set the file",
    "Файл: <code>{addr}</code>": "File: <code>{addr}</code>",
    " (из .env)": " (from .env)",
    "с напоминанием — {reminded}, списываются сами — {silent}":
        "with reminders — {reminded}, charged by themselves — {silent}",
    "Показываю то, что прочитал {when}: {counts}.": "Showing what I read {when}: {counts}.",
    "✅ Прочитан {when}: {counts}.": "✅ Read {when}: {counts}.",
    "Ещё не прочитан — нажми «🔄 Прочитать снова».": "Not read yet — tap «🔄 Read again».",
    "Читаю раз в час. Название, сумма, период, ссылка и заметка записи — всегда из файла. Дату "
    "двигаю сам — по «✅ Оплачено» и когда сервер отвечает после списания; из файла беру её, "
    "когда она там изменилась.":
        "I read it once an hour. An entry's name, sum, period, link and note always come from the file. I move "
        "the date myself — on «✅ Paid» and when the server answers after the charge; I take it from the file "
        "when it changes there.",
    "🔄 Прочитать снова": "🔄 Read again",
    "✏️ Другой файл": "✏️ Another file",
    "Не похоже на адрес файла. Нужно <code>владелец/репозиторий:путь/к/файлу.toml</code> "
    "или ссылка вида <code>https://github.com/…/blob/…</code>. Попробуй ещё раз:":
        "That does not look like a file address. It must be <code>owner/repository:path/to/file.toml</code> "
        "or a link like <code>https://github.com/…/blob/…</code>. Try again:",
    "Читаю файл…": "Reading the file…",
    "Отключить список из файла? Записи с напоминанием останутся — дальше они меняются здесь, в чате. "
    "Список «Списываются сами» исчезнет.":
        "Disconnect the list from the file? The entries with reminders stay — from now on they are changed here, "
        "in the chat. The «Charged by themselves» list will go.",
    "Отключено": "Disconnected",
    # ── handlers/settings.py: the hub, «🔕 Тишина», «💾 Копия базы» ───────────
    "молчу до {mute}": "muted until {mute}",
    "тихие часы {hours}": "quiet hours {hours}",
    "тихих часов нет": "no quiet hours",
    "{n} {windows} плановых работ": "{n} maintenance {windows}",
    "чинится: {sites}": "being fixed: {sites}",
    "автодействия остановлены": "auto-actions are stopped",
    "сводка {morning_hour}:00 · будить: {ring}": "digest at {morning_hour}:00 · ring for: {ring}",
    " · по воскресеньям в личку": " · on Sundays in a private message",
    "🔕 Тишина": "🔕 Silence",
    "💾 Копия базы": "💾 Database copy",
    "🔕 Помолчать: {state} — всё, кроме звонящего, ждёт; снять можно в любой момент.": "🔕 Mute: {state} — everything but what rings waits; lift it at any time.",
    "🌙 Тихие часы: {state} — некритичное ждёт до утра, «сайт лежит» приходит всегда.": "🌙 Quiet hours: {state} — the non-critical waits for the morning, «site down» always comes through.",
    "🗓 Плановые работы: {state} — в это время не пишу о падениях и не напоминаю.": "🗓 Maintenance windows: {state} — no down alerts and no reminders during them.",
    "{n} {windows}": "{n} {windows}",
    "нет окон": "no windows",
    "🔧 Я чиню: {state} — про такой сайт не пишу, проверки идут; ставится на карточке сайта и в тревоге.": "🔧 I'm fixing: {state} — nothing about such a site, the checks go on; set on the site card and in an alert.",
    "сейчас никто": "nobody right now",
    "⏸ Автодействия остановлены: не пересобираю и не перезапускаю сам.": "⏸ Auto-actions are stopped: no rebuilds or restarts by myself.",
    "✅ Починил {label}, пиши снова": "✅ Fixed {label}, write again",
    "▶️ Автодействия снова": "▶️ Auto-actions again",
    "В копии — сайты, настройки, история проверок, задачи и боты; ключей подключений и секретов ссылок в ней нет.": "The copy holds the sites, settings, check history, tasks and bots; no connection keys and no link secrets.",
    "Восстановить из копии — пришли мне файл .db прямо в этот чат: скажу, что изменится, и заменю базу только после твоего «да». Прежняя база сохранится рядом.": "To restore from a copy, send me the .db file right here in this chat: I will say what changes and replace the database only after your «yes». The previous database is kept next to it.",
    "🗄 По воскресеньям в личку: {state}.": "🗄 On Sundays in a private message: {state}.",
    "присылаю": "sent",
    "🗄 По воскресеньям: присылать": "🗄 On Sundays: send",
    "🗄 не присылать": "🗄 do not send",
    # ── handlers/blocks.py ──────────────────────────────────────────────────
    "в Telegram не присылаю (включить — «⚙️ Настройки → 💾 Копия базы»)": "not sent to Telegram (switch on in «⚙️ Settings → 💾 Database copy»)",
    # ── handlers/mute.py ────────────────────────────────────────────────────
    "3 дня": "3 days",
    "7 дней": "7 days",
    "← Тишина": "← Silence",
    # ── handlers/maintenance.py ─────────────────────────────────────────────
    "🗓 Плановые работы — в это время я не пишу о падениях и не напоминаю, проверки и статистика продолжаются.\n": "🗓 Maintenance windows — during them I do not write about downtime and do not remind, checks and statistics go on.\n",
    "Удалить окно {window}?": "Delete the window {window}?",
    "✅ Окно удалено.\n\n": "✅ Window deleted.\n\n",
    "Уже удалено.\n\n": "Already deleted.\n\n",

    # ── handlers/sites.py: the card's screens and actions ──────────────────
    "🔧 Я чиню, {length} тишины": "🔧 I'm fixing it, {length} of silence",
    "✉️ Почта": "✉️ Mail",
    "🛡 Безопасность": "🛡 Security",
    "🚀 Пересобрать сайт": "🚀 Rebuild the site",
    "🧹 Сбросить кэш": "🧹 Purge the cache",
    # ── handlers/settings.py: badges on the status-page screen ─────────────
    "🏷 Бейдж аптайма для README — картинка shields-стиля со своим адресом у каждого сайта:": "🏷 Uptime badge for a README — a shields-style picture with an address of its own per site:",
    "… остальные — в «⚙️ Настройки сайта → 🛠 Для продвинутых».": "… the rest are in «⚙️ Site settings → 🛠 Advanced».",
    # ── reports/scheduler.py: the digests' way into the problems ───────────
    "Что не так ({n})": "What's wrong ({n})",
    # ── handlers/alerts.py: the group list and the pause after «🔧» ────────
    "\n\nПо номеру: ℹ️ что это и что делать, 🔄 проверить снова, 📸 как выглядит сайт, 🔧 я чиню — {length} тишины.": "\n\nBy number: ℹ️ what it is and what to do, 🔄 check again, 📸 how the site looks, 🔧 I'm fixing it — {length} of silence.",
    "🔧 2 часа": "🔧 2 hours",
    "🔧 До утра": "🔧 Until morning",
    "✅ Починил": "✅ Fixed",

    # ── handlers/sites.py: a typed path, the phrase row, the restore question ─
    "ℹ️ Путь «{path}» не сохранил: сайт проверяю по главной, а его страницы — по карте сайта и ссылкам с главной. Отдельную страницу как главную функцию можно добавить API-проверкой: адрес под /api/ или на api.-домене («🛠 API, порт или ping»).":
        "ℹ️ I did not keep the path «{path}»: a site is checked by its home page, its pages through the sitemap and the links from the home page. A separate page as the site's main function can be added as an API check: an address under /api/ or on an api. domain («🛠 API, port or ping»).",
    "секрета ссылок задач в этой копии нет (в присланную в Telegram копию он не кладётся) — ссылки задач станут новыми, они будут в карточках задач; оставить прежние можно, задав HEARTBEAT_SECRET в .env до восстановления.":
        "this copy holds no task-link secret (a copy sent through Telegram never does) — the task links will be new, each in its task card; to keep the old ones, set HEARTBEAT_SECRET in .env before restoring.",
    # ── handlers/about.py: where things are ────────────────────────────────
    "<b>Где что</b>": "<b>Where things are</b>",
    # ── handlers/heartbeats.py: the status JSON ────────────────────────────
    "Бот умеет не только выходить на связь, но и рассказывать, что видит: POST на тот же адрес с JSON вида <code>{\"items\": [{\"name\": \"…\", \"level\": \"ok\", \"text\": \"…\"}]}</code> — строки появятся блоком на главном экране. Формат целиком — в docs/DEVELOPMENT.md, раздел «Статус от другого бота».":
        "A bot can do more than mark in — it can tell what it sees: a POST to the same address with JSON like <code>{\"items\": [{\"name\": \"…\", \"level\": \"ok\", \"text\": \"…\"}]}</code> — the lines appear as a block on the main screen. The full format is in docs/DEVELOPMENT.md, the section on a status from another bot.",

    # ── 🛠 Тонкие настройки (handlers.tune) ──────────────────────────────────
    "🛠 Тонкие настройки": "🛠 Fine settings",
    "← Тонкие настройки": "← Fine settings",
    "из .env": "from .env",
    "задано здесь": "set here",
    "задано здесь (в .env {env})": "set here (in .env {env})",
    "пусто": "empty",
    "по-русски": "in Russian",
    "по-английски": "in English",
    "русский": "Russian",
    "английский": "English",
    "{v} мин": "{v} min",
    "{v} с": "{v} s",
    "за {v} дн.": "{v} days ahead",
    "{v} стр.": "{v} pages",
    "от {v} зн.": "from {v} chars",
    "раз в {v}": "every {v}",
    "от {v}": "from {v}",
    "от {v} %": "from {v} %",
    "через {v}": "after {v}",
    "Что раньше менялось только в .env на сервере. Значение, выбранное здесь, главнее .env и переживает перезапуск; «↩︎ Как в .env» возвращает серверное.":
        "What used to change only in .env on the server. A value chosen here wins over .env and survives a restart; «↩︎ As in .env» brings the server's value back.",
    "Только на сервере (.env):": "On the server only (.env):",
    "• внутренние адреса: {v} — ALLOW_PRIVATE_TARGETS": "• internal addresses: {v} — ALLOW_PRIVATE_TARGETS",
    "разрешены": "allowed",
    "только публичные": "public only",
    "• перезапуск контейнеров: {v} — AUTORESTART_CONTAINERS": "• container restarts: {v} — AUTORESTART_CONTAINERS",
    "• история проверок: {days} дн., ночных копий: {keep} — RETENTION_DAYS, DB_BACKUP_KEEP":
        "• check history: {days} days, nightly copies: {keep} — RETENTION_DAYS, DB_BACKUP_KEEP",
    "• снимки страниц: {v} — SCREENSHOT_TEMPLATE": "• page screenshots: {v} — SCREENSHOT_TEMPLATE",
    "• проверка уязвимостей и деплоя: {v} — DEPENDENCY_WATCH": "• vulnerability and deploy watch: {v} — DEPENDENCY_WATCH",
    "• прокси для Telegram: {v} — TELEGRAM_PROXY": "• proxy for Telegram: {v} — TELEGRAM_PROXY",
    "• сервер Bot API: {v} вместо api.telegram.org — TELEGRAM_API_URL": "• Bot API server: {v} instead of api.telegram.org — TELEGRAM_API_URL",
    "проверка раз в {m} мин · «медленно» от {s} · напоминание {r}": "checks every {m} min · «slow» from {s} · reminder {r}",
    " · задано здесь: {n}": " · set here: {n}",
    "🌐 Статус-страница: {words} — {where}": "🌐 Status page: {words} — {where}",
    "🌐 Статус-страница: {words}.": "🌐 Status page: {words}.",
    ", название «{title}»": ", titled «{title}»",
    ", без своего названия": ", no title of its own",
    "🗣 Язык бота: {lang} — {where}": "🗣 Bot language: {lang} — {where}",
    "🗣 Язык бота": "🗣 Bot language",
    "🗣 Говорю по-английски, как твой Telegram. Русский — кнопка ниже.": "🗣 I speak English, as your Telegram does. For Russian, use the button below.",
    "🗣 Русский": "🗣 Russian",
    "🗣 Язык бота: <b>{lang}</b> — {src}.": "🗣 Bot language: <b>{lang}</b> — {src}.",
    "Проверка сайтов": "Site checks",
    "Для сайтов, у которых интервал не задан в их настройках. Чаще — раньше узнаю о падении, но больше запросов к сайту.":
        "For sites with no interval of their own in their settings. More often — I learn of an outage sooner, but the site gets more requests.",
    "Порог «медленно»": "«Slow» threshold",
    "Ответ дольше — заметка «медленно отвечает» в сводке и на карточке. У сайта может быть свой порог в его настройках.":
        "A longer answer earns a «slow to answer» note in the digest and on the card. A site may have its own threshold in its settings.",
    "Напоминание о лежащем сайте": "Reminder about a down site",
    "Первое напоминание, пока сайт лежит; дальше каждый раз вдвое реже, не чаще раза в 4 ч. «Выкл» — одна тревога и одно «снова работает».":
        "The first reminder while the site is down; then half as often each time, never more than once in 4 h. «Off» — one alert and one «up again».",
    "Автопродление сертификата": "Certificate auto-renewal",
    "Тревога, если так близко к сроку сертификат ещё не заменился — автопродление, похоже, сломалось.":
        "An alert when the certificate has still not been replaced this close to expiry — auto-renewal looks broken.",
    "Тревога о диске": "Disk alert",
    "Диск сервера, где я работаю, заполнен сильнее — 🟠 (от 95 % — 🔴); на том же пороге чищу docker, если очистка включена.":
        "The disk of the server I run on is fuller than this — 🟠 (from 95 % — 🔴); at the same threshold I clean docker, if cleanup is on.",
    "Обход ссылок": "Link crawl",
    "Как часто обходить ссылки с главной и страницы из карты сайта. «Выкл» — не обходить.":
        "How often to crawl the links on the home page and the pages of the sitemap. «Off» — never.",
    "Глубокая проверка 5xx": "Deep 5xx probe",
    "Сколько страниц из карты сайта открывать раз в час в поисках ошибок сервера глубже главной.":
        "How many pages of the sitemap to open every hour looking for server errors deeper than the home page.",
    "Поиск и ИИ: страниц": "Search and AI: pages",
    "Сколько страниц кроме главной смотреть в ежедневной проверке поиска и ИИ-ассистентов.":
        "How many pages besides the home page the daily search and AI check looks at.",
    "Поиск и ИИ: мало текста": "Search and AI: thin text",
    "Страница с текстом короче — находка «мало текста» в проверке поиска. «Выкл» — не проверять.":
        "A page with less text gets a «thin text» finding in the search check. «Off» — do not check.",
    "↩︎ Как в .env ({v})": "↩︎ As in .env ({v})",
    "↩︎ Как в .env": "↩︎ As in .env",
    "Язык — {src}; название — {src2}.": "Language — {src}; title — {src2}.",
    "Язык страницы, её JSON-текстов и бейджей — для посетителей; язык самого бота — «🗣 Язык бота». Название показывается над баннером и во вкладке браузера.":
        "The language of the page, its JSON texts and badges — for visitors; the bot's own language is «🗣 Bot language». The title shows above the banner and in the browser tab.",
    "🌐 По-русски": "🌐 Russian",
    "🌐 По-английски": "🌐 English",
    "✏️ Название: «{title}»": "✏️ Title: «{title}»",
    "✏️ Задать название": "✏️ Set a title",
    "Пришли название статус-страницы одним сообщением — до {n} знаков, например «Acme — статус сервисов». Прислать <code>-</code> — без своего названия.":
        "Send the status page's title in one message — up to {n} characters, e.g. «Acme — service status». Send <code>-</code> for no title of its own.",
    "Нужна одна строка до {n} знаков. Попробуй ещё раз:": "One line up to {n} characters, please. Try again:",
    "✅ Сохранил.": "✅ Saved.",
    "Каждый экран, тревога и отчёт. Язык статус-страницы для посетителей — отдельно, «🌐 Статус-страница».":
        "Every screen, alert and report. The language of the status page for visitors is separate — «🌐 Status page».",
    # ── handlers/behavior.py: «после обновления я работаю иначе» ───────────
    "ℹ️ После обновления я работаю иначе, хотя в чате и в .env ничего не менялось:":
        "ℹ️ Since the update I work differently, though nothing changed in the chat or in .env:",
    "• {what}: {now} (было {was})": "• {what}: {now} (was {was})",
    "Если прежнее было лучше — верни его кнопкой ниже.": "If the old way was better, set it back with the button below.",
    "вечерняя сводка": "the evening digest",
    "воскресный отчёт": "the Sunday report",
    "часовой пояс": "time zone",
    "будить только когда сайт лёг": "ring only when a site is down",
    "язык бота": "the bot's language",
    "пересборка упавшего сайта": "rebuilding a site that went down",
    "перезапуск контейнеров": "restarting containers",
    "очистка диска": "disk cleanup",
    "скорость из региона": "speed from the region",
    "копия базы по воскресеньям": "database copy on Sundays",
    # ── handlers/setup.py: Cloudflare's audit log in «🔌 Подключения» ──────
    "журнал изменений не читается ({v}): об опасных изменениях в аккаунте не узнаю":
        "the audit log cannot be read ({v}): I will not learn about dangerous changes in the account",
    # ── handlers/cloudflare.py ──────────────────────────────────────────────
    "✅ Понял, это ты: {ips} запомнил — изменения оттуда дальше только в списке за сутки.":
        "✅ Got it, that was you: I remember {ips} — changes from there now only go to the day's list.",
    "Эту тревогу уже разобрали — адрес запомнен.": "This alert was already handled — the address is remembered.",
    # ── handlers/published.py ───────────────────────────────────────────────
    "Этот адрес уже под присмотром, или от него уже отказались.": "This address is already watched, or it was declined already.",
    "Понял: {key} не предлагаю. Передумаешь — добавь его через «➕ Добавить сайт».":
        "Got it: I will not suggest {key}. If you change your mind, add it with «➕ Add a site».",
    "🔌 {key} — это Worker без страницы: следить можно за его API. Пришли адрес, который отвечает, например <code>{example}</code>.":
        "🔌 {key} is a Worker without a page: what can be watched is its API. Send an address that answers, for example <code>{example}</code>.",
    # ── handlers/seo.py: Cloudflare's AI-bot setting ────────────────────────
    "🤖 ИИ-ассистенты: Cloudflare их не пускает — в зоне включено «Block AI bots».":
        "🤖 AI assistants: Cloudflare turns them away — «Block AI bots» is on in the zone.",
    "📇 Google: главной копией считает {google}, а страница называет {user} 🟠": "📇 Google: takes {google} for the main copy, while the page names {user} 🟠",
    "📇 Google: в разметке страницы {words} ({types}) 🟠": "📇 Google: {words} in the page's structured data ({types}) 🟠",
    # ── Bing Webmaster ──────────────────────────────────────────────────────
    "сайт не подтверждён 🟠": "the site is not verified 🟠",
    "🟠 sitemap не читается": "🟠 the sitemap cannot be read",
    "🟠 ошибок обхода: {n}": "🟠 crawl issues: {n}",
    "{n} стр. в индексе": "{n} pages in the index",
    "🔑 Пришли ключ API Bing Webmaster одним сообщением.": "🔑 Send the Bing Webmaster API key in one message.",
    "Не похоже на ключ API Bing. Попробуй ещё раз:": "That does not look like a Bing API key. Try again:",
    "❌ Bing не принял ключ: проверь, что он скопирован целиком и не перевыпущен, — и пришли другой, или «✖️ Отмена».": "❌ Bing rejected the key: check that it was copied whole and not regenerated — and send another one, or «✖️ Cancel».",
    "🔎 Bing Webmaster\n\n{state_line}\n\nДаёт: подтверждён ли сайт в Bing, сколько страниц в его индексе, ошибки обхода и sitemap — и клики с показами в воскресном отчёте. По индексу Bing ищут ChatGPT и Copilot.\n\n1. Открой <a href=\"https://www.bing.com/webmasters\">Bing Webmaster Tools</a> и добавь сайт (можно импортом из Search Console).\n2. Settings (шестерёнка справа вверху) → API Access → прими условия → Generate API Key.\n3. Нажми «🔑 Ввести ключ» и пришли его сюда — я сразу проверю живым запросом.": "🔎 Bing Webmaster\n\n{state_line}\n\nGives: whether the site is verified in Bing, how many pages are in its index, crawl issues and sitemaps — and clicks and impressions in the Sunday report. ChatGPT and Copilot search Bing's index.\n\n1. Open <a href=\"https://www.bing.com/webmasters\">Bing Webmaster Tools</a> and add the site (an import from Search Console works).\n2. Settings (the gear at the top right) → API Access → accept the terms → Generate API Key.\n3. Tap «🔑 Enter the key» and send it here — I will check it with a live request right away.",
    "✅ Bing Webmaster подключён: сайтов в аккаунте {sites}.": "✅ Bing Webmaster is connected: {sites} sites in the account.",
    "🔎 Bing: проверить": "🔎 Bing: check",
    "Bing не отвечает на ключ ({v}): индекс и ошибки обхода не проверяются": "Bing does not answer the key ({v}): the index and crawl issues are not checked",
    # ── handlers/seo.py, handlers/sites.py: closed from search on purpose ───
    "ℹ️ <b>Сайт закрыт от поисковиков нарочно</b> — ты так решил{when}. Запрет не считаю проблемой "
    "и не напоминаю о нём; если сайт снова откроется поиску, скажу один раз.":
        "ℹ️ <b>The site is closed to search engines on purpose</b> — you decided so{when}. I do not count the ban "
        "as a problem and do not remind you of it; if the site opens to search again, I will say so once.",
    " Ещё есть {hindrances} — у каждой кнопка «что делать».": " There are {hindrances} more — each has a «what to do» button.",
    "🙈 Что закрывает: {what}": "🙈 What closes it: {what}",
    "📇 Google: главной нет в индексе ({v})": "📇 Google: the homepage is not in the index ({v})",
    "в поиске 0 страниц": "0 pages in search",
    "Кнопка устарела — открой «🔎 Поиск и ИИ» заново": "The button is outdated — open «🔎 Search and AI» again",
    "Последняя проверка видит сайт открытым для поиска — запрета нет.":
        "The last check sees the site open to search — there is no ban.",
    "Последняя проверка не дошла до сайта, запрета я не видел. Открой «🔎 Поиск и ИИ» и нажми «🔄 Проверить снова».":
        "The last check did not reach the site, and I saw no ban. Open «🔎 Search and AI» and press «🔄 Check again».",
    "Понял: закрыт нарочно": "Got it: closed on purpose",
    "Снова слежу, чтобы сайт был в поиске": "Watching again that the site is in search",
    "🙈 Понял: {label} закрыт от поиска нарочно. Больше не напоминаю — ни тревогой, ни в утренней сводке; "
    "если запрет снимут, скажу один раз. Передумаешь — «🔎 Поиск и ИИ» → «{undo}».":
        "🙈 Got it: {label} is closed to search on purpose. No more reminders — neither an alert nor a line in the "
        "morning report; if the ban goes, I will say so once. If you change your mind — «🔎 Search and AI» → «{undo}».",
    "ℹ️ Поиск и ИИ: закрыт от поисковиков нарочно": "ℹ️ Search and AI: closed to search engines on purpose",
    "    От поисковиков закрыт нарочно — ты так решил": "    Closed to search engines on purpose — your decision",
    "открыт": "open",
    "➕ Проверка порта": "➕ Port check",
    "📋 Отчёт {name}": "📋 {name} report",
    "✏️ Название «{name}» — вместо адреса {host} на всех экранах.": "✏️ Name «{name}» — instead of the address {host} on every screen.",
    "✏️ Как назвать {host}? Например, «VPN» или «Домашний сервер» — до {n} символов. Название увидишь вместо адреса везде, где он есть: в списках, тревогах и отчётах.\n\nПришли <code>-</code>, чтобы вернуть адрес.": "✏️ What should I call {host}? For example «VPN» or «Home server» — up to {n} characters. You will see the name instead of the address everywhere it appears: in lists, alerts and reports.\n\nSend <code>-</code> to bring the address back.",
    "✏️ Название": "✏️ Name",
    "Нужно название до {n} символов, без &lt;, &gt; и &amp;. Попробуй ещё раз:": "The name must be up to {n} characters, without &lt;, &gt; and &amp;. Try again:",
    "сервер не забирает с {when}": "the server has not taken it since {when}",
    "🟠 Резервная копия базы — {when}, но сервер, который забирал её по адресу из «💾 Копия базы», не приходил с {took}: копии вне Railway нет. Проверь ночную задачу на нём (на Zima — backup.sh).": "🟠 Database backup — {when}, but the server that took it from the address in «💾 Database copy» has not come since {took}: there is no copy off Railway. Check the nightly job on it (on Zima — backup.sh).",
    "{when}, сервер забрал {took}": "{when}, the server took it {took}",
    "✅ Резервная копия базы — {when}. Делаю каждую ночь; сервер забрал её {took} — в Telegram по воскресеньям не присылаю, пока он забирает.": "✅ Database backup — {when}. I make one every night; the server took it {took} — no Sunday copy in Telegram while it does.",
    "🔗 Адрес для своего сервера — по нему он забирает копию без секретов, например, ночью на Zima и дальше в B2:\n<code>{url}</code>\nОн меняется вместе с адресами задач — кнопкой «🔑 Адрес мог утечь — сменить» в карточке задачи.": "🔗 The address for your own server — it takes the copy without secrets from here, for example every night to Zima and on to B2:\n<code>{url}</code>\nIt changes together with the task addresses — the «🔑 The address may have leaked — change it» button on a task card.",
    "🔗 Адрес, по которому свой сервер забирает копию, показываю только в личке со мной.": "🔗 The address your own server takes the copy from is shown only in a private chat with me.",
    "Подробностей уже нет: храню их для последних {n} тревог.": "The details are gone: I keep them for the last {n} alerts.",
    # handlers/seo.py — «🤖 Починить с Claude»
    "🤖 Починить с Claude": "🤖 Fix with Claude",
    # ── handlers/common.py, handlers/commands.py: the ☰ menu ──────────────────────
    "📖 Как я работаю": "📖 How I work",
    "Кнопка устарела — открой «🏠 Главная» в ☰ Меню": "This button is outdated — open «🏠 Home» in the ☰ Menu",
    "Не понял. Всё — кнопками на главном экране.": "I did not get that. Everything is on the buttons of the main screen.",
    "Кнопок под полем ввода больше нет: всё — на главном экране. Открыть его можно из ☰ Меню слева от поля ввода или кнопкой «🏠 Главная» под любым моим сообщением.":
        "The buttons under the input field are gone: everything is on the main screen. Open it from the ☰ Menu to the left of the input field or with «🏠 Home» under any message of mine.",
    # ── handlers/start.py: the greeting ───────────────────────────────────────────
    "👋 Привет! Я TofsDevOps — слежу за твоими сайтами, чтобы тебе не пришлось.\nВсё — кнопками на главном экране; открыть его можно из ☰ Меню слева от поля ввода.\n\nНазван в честь Тофса — ирландского терьера, который принимает аптайм близко к сердцу.":
        "👋 Hi! I am TofsDevOps — I watch your sites so you don't have to.\nEverything is on the buttons of the main screen; open it from the ☰ Menu to the left of the input field.\n\nNamed after Tofs, an Irish terrier who takes uptime to heart.",
    "• Каждое утро в {hour}:00 — сводка по сайтам.": "• Every morning at {hour}:00 — a digest of the sites.",
    "• Утром в {hour}:00 — сообщение, только если появилось новое.": "• In the morning, at {hour}:00 — a message only if there is something new.",
    # ── handlers/about.py: «📖 Как я работаю» ──────────────────────────────────────
    "🌅 Каждое утро — сводка по всем сайтам.": "🌅 Every morning — a digest of all sites.",
    "🌅 Утром — только если появилось новое, о чём я ещё не писал.":
        "🌅 In the morning — only if there is something new I have not written about yet.",
    "<b>📖 Как я работаю</b>": "<b>📖 How I work</b>",
    "Пока всё в порядке — молчу. Посмотреть можно в любой момент: 🏠 Главная.": "While all is well I am silent. You can look at any moment: 🏠 Home.",
    "<b>Когда пишу сам</b>": "<b>When I write first</b>",
    "🔴 Сломалось — сразу и со звуком, даже ночью: сайт не открывается, сменили настройки домена, сайт закрыт от поиска.":
        "🔴 Something broke — at once and with a sound, even at night: a site does not open, the domain settings were changed, a site is closed to search.",
    "🔴 Сломалось — сразу. Со звуком, даже ночью, — только когда сайт не открывается: так ты выбрал в настройках.":
        "🔴 Something broke — at once. With a sound, even at night, only when a site does not open: that is your choice in the settings.",
    "🟠 Нужно твоё действие — один раз и без звука. Дальше оно ждёт в «📋 Дела»; о сроках напомню ещё раз ближе к дате.":
        "🟠 You need to act — once and without a sound. Then it waits in «📋 To do»; a deadline is said again nearer the date.",
    "✅ Заработало — если писал, что сломалось.": "✅ It works again — if I wrote that it broke.",
    "📊 По воскресеньям — итоги недели одним сообщением.": "📊 On Sundays — the week in one message.",
    "📋 Дела — всё, что ждёт тебя. У каждого — «Сделал», «Напомнить позже», «Не надо».":
        "📋 To do — everything that waits for you. Each has «Done», «Remind me later», «Not needed».",
    "🌐 Сайты — открываются ли, видны ли в поиске, сертификат, домен, почта, защита.":
        "🌐 Sites — do they open, are they visible in search, the certificate, the domain, mail, protection.",
    "🤖 Боты — на связи ли боты и задачи по расписанию; «➕ Бот или задача» добавит ещё.":
        "🤖 Bots — are the bots and scheduled jobs in touch; «➕ Bot or job» adds one more.",
    "🖥 Машины — серверы и компьютеры: работают ли и закрыты ли снаружи.":
        "🖥 Machines — servers and computers: do they work and are they closed from outside.",
    "💾 Копии — каждая резервная копия: где и когда сделана.": "💾 Copies — every backup: where and when it was made.",
    "📅 Сроки — оплаты, подписки, домены, сертификаты, токены, ближайшие сверху. «🔔 О чём напоминать» — выключить напоминания об оплате.":
        "📅 Deadlines — payments, subscriptions, domains, certificates, tokens, the nearest on top. «🔔 What to remind about» turns the reminders of a payment off.",
    "⚙️ Настройки — когда писать, тишина, помощники, подключения, язык.": "⚙️ Settings — when to write, silence, helpers, connections, language.",
    "<b>Как меня приглушить</b>": "<b>How to quieten me</b>",
    "🔕 Помолчать — на время, кроме того, что звонит. 🔧 Я чиню — один сайт на час. 🗓 Плановые работы — по расписанию. 👀 Не напоминать — об одной поломке. ⏸ Не пересобирать сам — ничего не чиню сам.":
        "🔕 Be quiet — for a while, all but what rings. 🔧 I'm fixing it — one site for an hour. 🗓 Maintenance windows — on a schedule. 👀 Don't remind — about one breakage. ⏸ Don't rebuild by myself — I repair nothing on my own.",
    "Звонить, только когда сайт лёг, — ⚙️ Настройки → 🔔 Когда писать.": "To ring only when a site is down — ⚙️ Settings → 🔔 When to write.",
    "<b>Значки</b>": "<b>Icons</b>",
    "🔴 действуй сейчас · 🟠 действуй, но не срочно · ✅ в порядке · ⚠️ не смог проверить, попробую ещё · ⏳ жду первой проверки · 🔧 ты чинишь, молчу · 🔕 напоминания выключены · 💤 отложено · ℹ️ к сведению":
        "🔴 act now · 🟠 act, no hurry · ✅ fine · ⚠️ could not check, I will try again · ⏳ waiting for the first check · 🔧 you are fixing it, I am silent · 🔕 reminders are off · 💤 put aside · ℹ️ for your information",
    "← Как я работаю": "← How I work",
    # ── handlers/menu.py: the main screen ─────────────────────────────────────────
    "Сайты": "Sites",
    "Боты": "Bots",
    "Машины": "Machines",
    "Копии": "Copies",
    "Сроки": "Deadlines",
    "пока нет": "none yet",
    "все свежие": "all fresh",
    "на связи {fine} из {n}": "{fine} of {n} in touch",
    "открываются {fine} из {n}": "{fine} of {n} open",
    "отложено: {n}": "put aside: {n}",
    "ближайший {date}": "the nearest {date}",
    "{n} на связи": "{n} in touch",
    "жду первой проверки": "waiting for the first check",
    "{icon} Нужно от тебя: {n}": "{icon} Needs you: {n}",
    "✅ Новых дел нет · отложено: {n}": "✅ Nothing new to do · put aside: {n}",
    "требует внимания: {n}": "needs attention: {n}",
    "🔕 Помолчать": "🔕 Be quiet",
    "{icon} Разобрать дела ({n})": "{icon} Go through the list ({n})",
    "💤 Отложено: {n}": "💤 Put aside: {n}",
    # ── handlers/overview.py, handlers/blocks.py: the sections and the cards ──────
    "срок": "deadline",
    "База этого бота": "This bot's database",
    "не на связи — не знаю, свежие ли копии": "out of touch — I do not know if the copies are fresh",
    "🤖 Боты": "🤖 Bots",
    "🖥 Машины": "🖥 Machines",
    "💾 Копии": "💾 Copies",
    "← Боты": "← Bots",
    "← Машины": "← Machines",
    "← Копии": "← Copies",
    "Работает": "Works",
    "Снаружи": "From outside",
    "Копия": "Copy",
    "в отчёте о ней ничего нет": "the report says nothing about it",
    "ничего не заканчивается": "nothing is running out",
    "адрес держит Railway, лишнего он не открывает": "Railway holds the address, it opens nothing extra",
    "не проверяю — это не сервер": "I do not check it — this is not a server",
    "Дважды в день смотрю снаружи, не открыт ли у серверов лишний порт.":
        "Twice a day I look from outside whether a server has a port open that should not be.",
    "Собираю — до минуты…": "Putting it together — up to a minute…",
    "Машин пока нет. Машина — это проверка порта (tcp://адрес:порт) или ping, либо бот или задача, чей отчёт помечен как сервер.":
        "No machines yet. A machine is a port check (tcp://address:port) or a ping, or a bot or job whose report is marked as a server.",
    "Здесь появятся и другие копии: строки о них я беру из отчётов машин и ботов. Задачу, которая делает копию, можно перенести сюда на её карточке: «⚙️ Связь и раздел».":
        "Other copies will appear here too: I take the lines about them from the reports of machines and bots. A job that makes a copy can be moved here on its card: «⚙️ Contact and section».",
    "Этого в списке уже нет": "This is no longer in the list",
    "Напомню заранее. Продлишь — дата сдвинется сама; ту, что из файла оплат, поправь в файле.":
        "I will remind you in advance. Renew it and the date moves by itself; one from the payments file is changed in the file.",
    "⚙️ Связь и раздел": "⚙️ Contact and section",
    "📋 Все проверки: {n}": "📋 All checks: {n}",
    # ── handlers/heartbeats.py: the section of a job ──────────────────────────────
    "Начни заново: 🏠 Главная → «🤖 Боты» → «➕ Бот или задача»": "Start over: 🏠 Home → «🤖 Bots» → «➕ Bot or job»",
    "📂 Где показывать «{name}»?\n\nНа проверки это не влияет — только на то, в каком разделе искать.":
        "📂 Where to show «{name}»?\n\nThe checks stay the same — this only says which section it is in.",
    "📂 Раздел: {name}": "📂 Section: {name}",
    # ── handlers/todo.py: «📋 Дела» ────────────────────────────────────────────────
    "📋 Дела": "📋 To do",
    "💤 Отложено": "💤 Put aside",
    "← Дела": "← To do",
    "Нажми на дело — скажу, что с ним сделать. Там же его можно отложить.":
        "Tap an item and I say what to do about it. It can be put aside there too.",
    "✅ Делать ничего не нужно.": "✅ Nothing to do.",
    "молчу, пока не станет хуже": "silent until it gets worse",
    "исправления пока нет — появится, верну в дела": "no fix yet — once there is one, it is back in the list",
    "🗑 Удалил сам": "🗑 I deleted it",
    "🗑 Запомнил: удалены нарочно, больше о них не напомню.": "🗑 Noted: deleted on purpose, no more reminders about them.",
    "Ничего не отложено.": "Nothing is put aside.",
    "вернётся {when}": "comes back {when}",
    "↩️ Вернуть все в дела": "↩️ Put them all back",
    "✅ Сделал": "✅ Done",
    "🕘 Напомнить позже": "🕘 Remind me later",
    "🚫 Не надо": "🚫 Not needed",
    "🔕 Не напоминать": "🔕 Don't remind",
    "↗️ Открыть сайт": "↗️ Open the site",
    "🔍 Подробно": "🔍 Details",
    "Когда напомнить?": "When to remind you?",
    "🕘 Завтра утром": "🕘 Tomorrow morning",
    "🗓 Через неделю": "🗓 In a week",
    "📆 Через месяц": "📆 In a month",
    "Хорошо. Если завтра не изменится — верну в дела": "Good. If nothing changes by tomorrow, it comes back to the list",
    "Убрал. Станет хуже — скажу": "Removed. If it gets worse, I will say so",
    "Больше не напоминаю. Вернуть — «📅 Сроки»": "No more reminders. To turn them back on — «📅 Deadlines»",
    "Отложил до {date}": "Put aside until {date}",
    "Записал": "Noted",
    "Записал. Следующее списание — {date}": "Noted. The next charge is on {date}",
    "Записываю…": "Writing it down…",
    "Дело изменилось — вот что сейчас": "It has changed — here is what it is now",
    "Этого дела уже нет — всё в порядке": "This is no longer on the list — all is well",
    "👌 Запомнил: этот порт открыт нарочно, больше о нём не напомню.": "👌 Noted: this port is open on purpose, I will not mention it again.",
    "Этого сервера уже нет в списке.": "This server is no longer in the list.",
    "Новая версия бота": "The bot's new version",
    "Диск этого бота": "This bot's disk",
    "почти заполнен": "almost full",
    "Файл оплат": "The payments file",
    "Почта {domain}": "Mail of {domain}",
    "Сторож {name}": "Watchdog {name}",
    "проверь, что денег хватит": "check that there is enough money",
    "спишется само; не нужна — отмени подписку": "charged by itself; if you do not need it, cancel the subscription",
    "закрой порт на сервере или в роутере": "close the port on the server or in the router",
    # ── handlers/billing.py: «🔔 О чём напоминать» ─────────────────────────────────
    "🔔 О чём напоминать\n\nНажми на оплату, чтобы включить или выключить напоминания о ней. В «📅 Сроки» она останется в любом случае.":
        "🔔 What to remind about\n\nTap a payment to turn its reminders on or off. It stays in «📅 Deadlines» either way.",
    "🔔 О чём напоминать\n\nОплат с датой пока нет.": "🔔 What to remind about\n\nNo payments with a date yet.",
    "🔕 Об этой оплате не напоминаю.": "🔕 I do not remind you about this payment.",
    "<b>Списываются сами</b> — скажу один раз, за {n} дня": "<b>Charged by themselves</b> — said once, {n} days before",
    "🔔 Напоминать": "🔔 Remind",
    "← Сроки": "← Deadlines",
    "🔔 О чём напоминать": "🔔 What to remind about",
    "🔕 {name}: больше не напоминаю. Вернуть — «📅 Сроки → 🔔 О чём напоминать».":
        "🔕 {name}: no more reminders. To turn them back on — «📅 Deadlines → 🔔 What to remind about».",
    "Список оплат можно вести файлом в своём репозитории GitHub — я читаю его раз в час. Записи с <code>remind = true</code> становятся обычными: 🟠 за 7 и 3 дня, 🔴 в день списания, «✅ Оплачено» и проверки сервера. Записи с <code>remind = false</code> списываются сами — они идут отдельным списком, о каждой скажу один раз, за 3 дня.":
        "The list of payments can be a file in your own GitHub repository — I read it once an hour. Entries with <code>remind = true</code> become ordinary ones: 🟠 7 and 3 days before, 🔴 on the day of the charge, «✅ Paid» and the server's checks. Entries with <code>remind = false</code> are charged by themselves — they make a list of their own, and I mention each once, 3 days before.",
    # ── handlers/settings.py, handlers/tune.py, handlers/sites.py ─────────────────
    "⚙️ Настройки\n\n🔔 Когда писать — {write}\n🔕 Тишина — {silence}\n👥 Помощники — {helpers_now}\n🔌 Подключения — {connections}\n🌍 Для посетителей — {visitors}\n💾 Копия базы — {backup}\n🕐 Часовой пояс — {timezone}, сейчас {time}\n🛠 Тонкие настройки — {tune}\n💳 Оплаты — {billing}\n🔄 Версия — {version}":
        "⚙️ Settings\n\n🔔 When to write — {write}\n🔕 Silence — {silence}\n👥 Helpers — {helpers_now}\n🔌 Connections — {connections}\n🌍 For visitors — {visitors}\n💾 Database copy — {backup}\n🕐 Time zone — {timezone}, now {time}\n🛠 Fine settings — {tune}\n💳 Payments — {billing}\n🔄 Version — {version}",
    "🔔 Когда писать\n\n🌅 Утренняя сводка: {morning_hour}:00 — {words}.\n🌙 Вечерняя: {words2}.\n📊 Недельная: воскресенье {weekly_hour}:00 — одно сообщение, подробности — по кнопке.\n🔔 Будить: {words5}.":
        "🔔 When to write\n\n🌅 Morning digest: {morning_hour}:00 — {words}.\n🌙 Evening: {words2}.\n📊 Weekly: Sunday {weekly_hour}:00 — one message, the details behind a button.\n🔔 Ring: {words5}.",
    "только если появилось новое": "only if there is something new",
    "Язык бота: {lang}.": "Bot language: {lang}.",
    "📋 Что менялось в Cloudflare": "📋 What changed in Cloudflare",
}

# Russian singular → (English singular, English plural).
PLURALS: dict[str, tuple[str, str]] = {
    "проблема": ("problem", "problems"),
    "символ": ("character", "characters"),
    "страницу": ("page", "pages"),
    "открывается": ("opens", "open"),
    "не открывается": ("does not open", "do not open"),
    "ссылка": ("link", "links"),
    "открылась": ("", ""),
    "помеха": ("obstacle", "obstacles"),
    "ссылка не открывается": ("link does not open", "links do not open"),
    "окно": ("window", "windows"),
}
