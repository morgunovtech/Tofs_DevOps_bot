"""English for services/* (see utils/i18n.py). Grouped by module; a key is
the Russian source string, byte for byte."""

from __future__ import annotations

STRINGS: dict[str, str] = {
    # ── monitors/reach.py: does the site open in the audience's countries ──
    "не открывается {where}": "does not open {where}",
    "{where} ({opened} из {asked} {points})": "{where} ({opened} of {asked} {points})",
    "У меня сайт открывается, а с серверов в этой стране — нет: посетители оттуда, скорее всего, "
    "видят ошибку или бесконечную загрузку.":
        "The site opens for me but not from the servers in this country: visitors there most likely see "
        "an error or a page that never loads.",
    "адрес сайта, его хостинга или CDN в этой стране недоступен — блокировка, сбой маршрута у "
    "хостинга или защита, которая не пускает запросы оттуда":
        "the address of the site, its hosting or its CDN cannot be reached in this country — a block, a "
        "routing failure at the hosting, or a protection that refuses requests from there",
    "Попросить кого-нибудь в этой стране открыть сайт с домашнего и с мобильного интернета: мои "
    "точки проверки стоят в дата-центрах.":
        "Ask someone in this country to open the site on home and on mobile internet: my check nodes "
        "stand in data centres.",
    "Проверить, нет ли домена или IP-адреса хостинга в реестре блокировок этой страны.":
        "Check whether the domain or the hosting's IP address is on this country's blocking register.",
    "Если закрыт адрес хостинга или CDN, а не сам сайт, — сменить IP-адрес, хостинг или CDN.":
        "If the address of the hosting or the CDN is blocked, not the site itself, change the IP address, "
        "the hosting or the CDN.",
    "Если на сайте стоит защита от ботов или фильтр по странам — посмотреть в её журнале, не она "
    "ли отказывает.":
        "If the site has bot protection or a country filter, look in its log whether it is the one refusing.",
    # ── services/humanize.py: words ─────────────────────────────────────────
    "{seconds} с": "{seconds} s",
    "нет данных": "no data",
    "за {seconds}{where}": "in {seconds}{where}",
    "хостинг отвечает ошибкой {code}": "the hosting answers with error {code}",
    "страница не найдена (ошибка 404)": "page not found (error 404)",
    "доступ закрыт (ошибка {code})": "access denied (error {code})",
    "сервер просит подождать (ошибка 429, слишком много запросов)": "the server asks to wait (error 429, too many requests)",
    "сервер отверг запрос (ошибка {code})": "the server rejected the request (error {code})",
    "сегодня": "today",
    "завтра": "tomorrow",
    "через {days} дн.": "in {days} d",
    "сертификат": "certificate",
    "домен": "domain",
    "{what} истекает {when}": "{what} expires {when}",
    "не открывается": "does not open",
    "на странице стоп-фраза «{phrase}»": "the page shows the stop phrase «{phrase}»",
    "на странице нет фразы «{phrase}»": "the page lacks the phrase «{phrase}»",
    "в ответе стоп-фраза «{phrase}»": "the answer has the stop phrase «{phrase}»",
    "в ответе нет фразы «{phrase}»": "the answer lacks the phrase «{phrase}»",
    "не ответил за {seconds} секунд": "did not answer within {seconds} seconds",
    "сертификат истёк {days} дн. назад": "certificate expired {days} d ago",
    "сертификат истёк": "certificate expired",
    "сертификат недействителен: {why}": "certificate invalid: {why}",
    "не удалось проверить сертификат": "could not check the certificate",
    "домен истёк {days} дн. назад": "domain expired {days} d ago",
    "не удалось узнать срок домена": "could not find out the domain's expiry",
    "открывается за {seconds}": "opens in {seconds}",
    "{n} {links}": "{n} {links}",
    "{n} из {total} проверенных страниц отдают ошибку": "{n} of {total} checked pages return an error",
    "{n} из {total} проверенных страниц отдают ошибку или не отвечают": "{n} of {total} checked pages return an error or do not answer",
    "страница не загрузилась": "the page did not load",
    "{n} {obstacles} в поиске, напр.: {example}": "{n} search {obstacles}, e.g.: {example}",
    "закрыт от поиска — {why}": "closed to search — {why}",
    "адрес сайта не находится (проблема с DNS)": "the site's address cannot be found (a DNS problem)",
    "сертификат не прошёл проверку": "the certificate failed verification",
    "не ответил вовремя": "did not answer in time",
    "сервер отказал в соединении": "the server refused the connection",
    "сервер недоступен: до него нет маршрута": "the server is unreachable: no route to it",
    "не удалось соединиться с сервером": "could not connect to the server",
    "сервер оборвал соединение": "the server dropped the connection",
    "ответ оборвался на середине": "the answer broke off halfway",
    "адрес перенаправляет по кругу": "the address redirects in a loop",
    "сервер ответил ошибкой": "the server answered with an error",
    "не отвечает на ping": "does not answer ping",
    "закрытый или удалённый репозиторий (у посетителей ошибка 404)": "a private or deleted repository (visitors get error 404)",
    "каждую минуту": "every minute",
    "каждый час": "every hour",
    "каждые {minutes} мин": "every {minutes} min",
    "один раз": "once",
    "дважды подряд": "twice in a row",
    "{n} {times} подряд": "{n} {times} in a row",
    "неизвестная ошибка": "unknown error",
    "необычная ошибка соединения": "an unusual connection error",
    "Что делать:": "What to do:",
    "без сбоев": "no downtime",
    "недоступен ≈{duration}": "down ≈{duration}",
    "{label} показывает не то: {what}": "{label} shows the wrong thing: {what}",
    "{label} не открывается: {what}": "{label} does not open: {what}",
    "{label} не отвечает: {what}": "{label} does not answer: {what}",
    "{label} медленно отвечает": "{label} answers slowly",
    " и ещё {n} {obstacles}": " and {n} more {obstacles}",
    # ── services/humanize.py: explanations (meaning · cause · steps) ────────
    "Посетители видят страницу с ошибкой вместо сайта.": "Visitors see an error page instead of the site.",
    "хостинг отвечает ошибкой сервера — сбой на стороне хостинга, упавший деплой или закончившиеся лимиты тарифа":
        "the hosting answers with a server error — an outage on its side, a failed deploy or an exhausted plan",
    "Подождать 5 минут: я продолжаю проверять и напишу, как только сайт поднимется.":
        "Wait 5 minutes: I keep checking and will write as soon as the site is back.",
    "Если не поднимется — открыть панель хостинга, посмотреть последний деплой и перезапустить или откатить его.":
        "If it does not come back — open the hosting panel, look at the last deploy and restart or roll it back.",
    "Если панель тоже не открывается — проверить статус хостинга и написать в его поддержку.":
        "If the panel does not open either — check the hosting's status page and write to its support.",
    "Посетители получают «страница не найдена» или «доступ закрыт».": "Visitors get «page not found» or «access denied».",
    "адрес главной страницы изменился, включена защита паролем, или хостинг закрыл сайт":
        "the homepage address changed, password protection is on, or the hosting closed the site",
    "Открыть сайт в браузере и посмотреть, что показывается.": "Open the site in a browser and see what it shows.",
    "Если сайт намеренно закрыт паролем — в настройках сайта в боте разрешить этот код ответа.":
        "If the site is closed with a password on purpose — allow this response code in the site's settings in the bot.",
    "Если адрес изменился — обновить адрес сайта в боте.": "If the address changed — update the site's address in the bot.",
    "Сайт грузится так долго, что браузеры и посетители не дожидаются.": "The site takes so long that browsers and visitors give up.",
    "сервер перегружен, завис или отвечает из-за границы очень медленно":
        "the server is overloaded, hung, or answers from abroad very slowly",
    "Подождать 5 минут — часто это проходит само.": "Wait 5 minutes — this often passes by itself.",
    "Если нет — перезапустить приложение в панели хостинга.": "If not — restart the application in the hosting panel.",
    "Если повторяется каждый день — тариф или сервер не тянут нагрузку.": "If it repeats every day — the plan or the server cannot take the load.",
    "Браузер вообще не находит сайт по адресу — как будто его нет.": "The browser cannot find the site at its address at all — as if it did not exist.",
    "истёк домен, сломались DNS-записи или домен переехал": "the domain expired, the DNS records broke or the domain moved",
    "Проверить в панели регистратора, что домен оплачен и не истёк.": "Check in the registrar's panel that the domain is paid for and not expired.",
    "Проверить DNS-записи у регистратора или в Cloudflare: должна быть запись A или CNAME на хостинг.":
        "Check the DNS records at the registrar or in Cloudflare: there must be an A or CNAME record pointing at the hosting.",
    "Если ты недавно менял хостинг — DNS-изменения доходят до часа.": "If you changed hosting recently — DNS changes take up to an hour.",
    "Сервер не принимает соединения.": "The server does not accept connections.",
    "сервер работает, но на нём ничего не запущено на нужном порту — упало приложение или веб-сервер":
        "the server is up, but nothing listens on the right port — the application or the web server went down",
    "Перезапустить приложение или контейнер в панели хостинга.": "Restart the application or the container in the hosting panel.",
    "Посмотреть логи: обычно причина видна в последних строках.": "Look at the logs: the cause is usually in the last lines.",
    "До сервера не достучаться.": "The server cannot be reached.",
    "сервер выключен, перезагружается или закрыт файрволом": "the server is off, rebooting or closed by a firewall",
    "Проверить в панели хостинга, что сервер запущен.": "Check in the hosting panel that the server is running.",
    "Если только что был деплой — подождать пару минут.": "If there was just a deploy — wait a couple of minutes.",
    "Пока всё работает. Если сертификат не продлится, браузеры покажут посетителям красное предупреждение "
    "«соединение не защищено», и большинство уйдёт.":
        "Everything works for now. If the certificate is not renewed, browsers will show visitors a red "
        "«connection not secure» warning, and most will leave.",
    "обычно сертификат продлевается сам за 2–4 недели до срока; раз этого не случилось, автопродление сломалось или отключено":
        "the certificate usually renews itself 2–4 weeks before expiry; since it did not, auto-renewal is broken or off",
    "Открыть панель хостинга или Cloudflare → SSL/TLS и проверить, включено ли автопродление.":
        "Open the hosting panel or Cloudflare → SSL/TLS and check whether auto-renewal is on.",
    "Если сайт на своём сервере — проверить, что работает certbot (systemctl status certbot.timer).":
        "If the site is on your own server — check that certbot runs (systemctl status certbot.timer).",
    "Я напишу снова за 7, 3 и 1 день до срока.": "I will write again 7, 3 and 1 day before expiry.",
    "Посетители видят красное предупреждение «соединение не защищено» и не могут зайти.":
        "Visitors see a red «connection not secure» warning and cannot get in.",
    "сертификат не продлился в срок": "the certificate was not renewed in time",
    "Продлить или перевыпустить сертификат в панели хостинга или Cloudflare → SSL/TLS.":
        "Renew or reissue the certificate in the hosting panel or Cloudflare → SSL/TLS.",
    "На своём сервере: certbot renew, затем перезапуск веб-сервера.": "On your own server: certbot renew, then restart the web server.",
    "Посетители видят красное предупреждение «соединение не защищено».": "Visitors see a red «connection not secure» warning.",
    "сертификат выдан на другой адрес, повреждён или сайт переехал, а сертификат нет":
        "the certificate was issued for another address, is damaged, or the site moved and the certificate did not",
    "Проверить в панели хостинга, на какой адрес выдан сертификат.": "Check in the hosting panel which address the certificate was issued for.",
    "Перевыпустить сертификат для этого адреса.": "Reissue the certificate for this address.",
    "Пока всё работает. После истечения сайт и почта на домене перестанут работать, а через несколько недель "
    "домен смогут купить другие.":
        "Everything works for now. After expiry the site and the domain's mail stop working, and a few weeks "
        "later someone else can buy the domain.",
    "не продлён домен — письмо регистратора ушло в спам или отвязалась карта":
        "the domain was not renewed — the registrar's email went to spam or the card was unlinked",
    "Продлить домен в панели регистратора (обычно на год, это 5–15 минут).": "Renew the domain in the registrar's panel (usually for a year, 5–15 minutes).",
    "Включить там автопродление, чтобы это не повторилось.": "Turn on auto-renewal there so this does not happen again.",
    "Сайт и почта на домене не работают.": "The site and the domain's mail do not work.",
    "домен не продлён в срок": "the domain was not renewed in time",
    "Срочно продлить домен у регистратора: обычно есть льготный период 30 дней, пока домен ещё можно вернуть.":
        "Renew the domain at the registrar urgently: there is usually a 30-day grace period while the domain can still be recovered.",
    "Сайт отвечает, но показывает не то: обычно пустую страницу или ошибку приложения.":
        "The site answers but shows the wrong thing: usually an empty page or an application error.",
    "упал бэкенд при живом веб-сервере, деплой выкатил пустую версию, или на страницу поставили заглушку":
        "the backend died while the web server lives, a deploy shipped an empty version, or a placeholder was put on the page",
    "Если страница пустая — откатить последний деплой.": "If the page is empty — roll back the last deploy.",
    "Если фразу изменили специально — обновить её в настройках сайта в боте.":
        "If the phrase was changed on purpose — update it in the site's settings in the bot.",
    "Сайт отвечает, но посетители видят текст ошибки.": "The site answers, but visitors see an error text.",
    "приложение или база данных упали, а страница с ошибкой всё равно отдаётся":
        "the application or the database went down, and the error page is served anyway",
    "Открыть сайт и прочитать ошибку.": "Open the site and read the error.",
    "Перезапустить приложение или базу в панели хостинга, откатить деплой.":
        "Restart the application or the database in the hosting panel, roll back the deploy.",
    "Сайт открывается, но посетители ждут по несколько секунд, часть уходит.":
        "The site opens, but visitors wait several seconds, and some leave.",
    "перегружен хостинг, тяжёлая страница или проблемы на пути к серверу":
        "an overloaded hosting, a heavy page or trouble on the way to the server",
    "Подождать: часто это временная нагрузка.": "Wait: this is often a temporary load.",
    "Если продолжится — посмотреть нагрузку в панели хостинга или написать в поддержку.":
        "If it goes on — look at the load in the hosting panel or write to support.",
    "Если так всегда — поставить сайт за Cloudflare или перейти на тариф побольше.":
        "If it is always like this — put the site behind Cloudflare or move to a bigger plan.",
    "Посетитель нажмёт — и упрётся в ошибку. Неважно, ведёт ссылка на твой сайт или на чужой: чинить её на твоей странице.":
        "A visitor clicks — and hits an error. Whether the link leads to your site or someone else's, it is fixed on your page.",
    "страницу переименовали или удалили, чужой сайт закрылся или репозиторий стал закрытым":
        "the page was renamed or deleted, someone else's site closed down or a repository went private",
    "Открыть перечисленные ссылки и исправить их или убрать.": "Open the listed links and fix or remove them.",
    "Если страница пропала насовсем — дать копию из web.archive.org.": "If the page is gone for good — link a copy from web.archive.org.",
    "Если свои страницы переехали — настроить редирект со старого адреса на новый.":
        "If your own pages moved — set up a redirect from the old address to the new one.",
    "Главная работает, но часть страниц отдаёт ошибку.": "The homepage works, but some pages return an error.",
    "сломан раздел сайта, база данных или один из сервисов": "a section of the site, the database or one of the services is broken",
    "Открыть перечисленные страницы в браузере.": "Open the listed pages in a browser.",
    "Посмотреть логи хостинга за последний час.": "Look at the hosting logs for the last hour.",
    "Откатить последний деплой, если ошибки появились после него.": "Roll back the last deploy if the errors appeared after it.",
    "Сайт исчезает из Google и Яндекса: страницы перестанут находиться в поиске.":
        "The site is vanishing from Google and Yandex: its pages will stop showing up in search.",
    "в код попал запрет индексации (noindex) или robots.txt закрыл сайт от поисковиков — обычно из-за настроек "
    "тестовой версии, ушедших в прод":
        "a no-index rule (noindex) got into the code or robots.txt closed the site to search engines — usually "
        "staging settings that went to production",
    "Убрать <meta name=\"robots\" content=\"noindex\"> и заголовок X-Robots-Tag со страниц.":
        "Remove <meta name=\"robots\" content=\"noindex\"> and the X-Robots-Tag header from the pages.",
    "Проверить robots.txt: не должно быть Disallow: / для Googlebot и YandexBot.":
        "Check robots.txt: there must be no Disallow: / for Googlebot and YandexBot.",
    "После исправления переиндексация занимает от нескольких дней.": "After the fix, re-indexing takes from a few days.",
    "Поисковикам ничего не мешает, но часть страниц они поймут хуже, чем могли бы, а ИИ-ассистентам может быть "
    "нечего показать.":
        "Nothing stops search engines, but they will understand some pages worse than they could, and AI "
        "assistants may have nothing to show.",
    "недочёты разметки и настроек, которые накопились незаметно": "markup and settings flaws that piled up unnoticed",
    "Открыть «🔎 Поиск и ИИ» в боте: у каждого пункта кнопка «что делать» с шагами под твой хостинг.":
        "Open «🔎 Search and AI» in the bot: every item has a «what to do» button with steps for your hosting.",
    "Пока ничего не сломалось, но адрес сайта в DNS изменился.": "Nothing is broken yet, but the site's address in DNS changed.",
    "ты или кто-то с доступом поменял DNS: переезд хостинга, настройка почты, или чужие руки":
        "you or someone with access changed the DNS: a hosting move, a mail setup, or someone else's hands",
    "Если это ты менял — ничего делать не нужно, я запомнил новое значение.": "If you changed it — nothing to do, I remembered the new value.",
    "Если нет — зайти в панель регистратора или Cloudflare и проверить, кто и что менял.":
        "If not — open the registrar's panel or Cloudflare and check who changed what.",
    "Запись, по которой браузеры находят сайт, пропала из DNS. Если она не вернётся, сайт перестанет открываться.":
        "The record browsers use to find the site vanished from DNS. If it does not come back, the site will stop opening.",
    "запись удалили при правке DNS, домен переехал к другому DNS-провайдеру или истёк":
        "the record was deleted while editing DNS, the domain moved to another DNS provider or expired",
    "Открыть DNS у регистратора или в Cloudflare и вернуть запись A или CNAME на хостинг.":
        "Open the DNS at the registrar or in Cloudflare and restore the A or CNAME record pointing at the hosting.",
    "Доступность сайта я проверяю отдельно: если он перестанет открываться — сразу напишу.":
        "I check the site's availability separately: if it stops opening, I write at once.",
    "Сменились серверы, которые управляют всем доменом. Так выглядит угон домена или переезд к другому DNS-провайдеру.":
        "The servers that run the whole domain changed. This is what a domain hijack or a move to another DNS provider looks like.",
    "перенос домена к другому провайдеру или взлом аккаунта регистратора": "a domain transfer to another provider or a hacked registrar account",
    "Если это не ты — срочно зайти в аккаунт регистратора, сменить пароль и вернуть NS-серверы.":
        "If it was not you — log in to the registrar account urgently, change the password and restore the NS servers.",
    "Включить двухфакторную защиту у регистратора.": "Turn on two-factor protection at the registrar.",
    "Письма на домен теперь принимает другой сервер.": "Mail to the domain is now received by another server.",
    "ты перешёл на другой почтовый сервис — или кто-то с доступом к DNS перенаправил почту":
        "you switched to another mail service — or someone with DNS access redirected the mail",
    "Если это ты — ничего делать не нужно, я запомнил новое значение.": "If it was you — nothing to do, I remembered the new value.",
    "Если нет — срочно вернуть записи MX в DNS и сменить пароль там, где правят DNS: иначе твою почту читает чужой сервер.":
        "If not — restore the MX records in DNS urgently and change the password where the DNS is managed: otherwise someone else's server reads your mail.",
    "Письма на домен больше не доходят: у него не осталось почтовых серверов.": "Mail to the domain no longer arrives: it has no mail servers left.",
    "записи MX удалили — случайно при правке DNS или при переезде": "the MX records were deleted — by accident while editing DNS or during a move",
    "Если почта на домене больше не нужна — ничего делать не нужно.": "If the domain no longer needs mail — nothing to do.",
    "Если нужна — вернуть записи MX в DNS: точные значения есть в настройках почтового сервиса.":
        "If it does — restore the MX records in DNS: the exact values are in the mail service's settings.",
    "Письма на твой домен сейчас не доходят: серверы отправителей будут пробовать ещё несколько дней, потом вернут "
    "письмо с ошибкой.":
        "Mail to your domain is not arriving right now: the senders' servers will keep trying for a few days, then "
        "bounce the letter.",
    "сбой у почтового сервиса или сломались записи MX в DNS": "an outage at the mail service or broken MX records in DNS",
    "Открыть страницу статуса почтового сервиса: если сбой у них — ждать, я напишу, когда почта заработает.":
        "Open the mail service's status page: if the outage is theirs — wait, I will write when mail works again.",
    "Если у них всё в порядке — проверить записи MX в DNS: они должны вести на твой почтовый сервис.":
        "If they are fine — check the MX records in DNS: they must point at your mail service.",
    "Письма, отправленные во время сбоя, обычно доходят сами, когда почта поднимется.":
        "Letters sent during the outage usually arrive by themselves once mail is back.",
    "Почта работает, но письма с твоего домена могут попадать в спам, а подделать твой адрес проще.":
        "Mail works, but letters from your domain may land in spam, and your address is easier to forge.",
    "запись SPF, DKIM или DMARC в DNS отсутствует или с ошибкой — часто остаётся после смены почтового сервиса":
        "the SPF, DKIM or DMARC record in DNS is missing or wrong — often left over after a change of mail service",
    "Открыть «✉️ Почта» в боте: там готовые записи, которые нужно вставить в DNS.":
        "Open «✉️ Mail» in the bot: it has the ready records to put into DNS.",
    "Изменения в DNS доходят за 5–30 минут — потом нажать «🔄 Проверить снова».":
        "DNS changes take 5–30 minutes — then tap «🔄 Check again».",
    "Любой может скачать служебные файлы сайта: код со всей историей или пароли и ключи.":
        "Anyone can download the site's service files: the code with its whole history, or passwords and keys.",
    "хостинг публикует весь репозиторий, а не только папку сборки, или файл с настройками попал в публикуемую папку":
        "the hosting publishes the whole repository instead of the build folder only, or a settings file got into the published folder",
    "Убрать .git и .env из того, что публикует хостинг: публиковаться должна папка сборки (dist, build или public).":
        "Remove .git and .env from what the hosting publishes: only the build folder (dist, build or public) should be published.",
    "Сменить все пароли и ключи, которые были в этих файлах: считать, что их уже забрали.":
        "Change every password and key those files held: assume they are already taken.",
    "Нажать «🔄 Проверить снова» на карточке сайта.": "Tap «🔄 Check again» on the site's card.",
    "Сайт работает, но посетителей он защищает хуже, чем мог бы: соединение можно перехватить или встроить сайт в "
    "чужую страницу.":
        "The site works, but protects its visitors less than it could: the connection can be intercepted, or the "
        "site embedded in someone else's page.",
    "по умолчанию хостинги не включают перенаправление на https и защитные заголовки — их добавляют руками":
        "by default hostings do not turn on the redirect to https and the security headers — they are added by hand",
    "Открыть «🛡 Безопасность» в боте: там готовый текст под твой хостинг.": "Open «🛡 Security» in the bot: it has the ready text for your hosting.",
    "После выкладки нажать «🔄 Проверить снова».": "After deploying, tap «🔄 Check again».",
    "Часть посетителей уходит, не дождавшись, а Google опускает медленные сайты в поиске.":
        "Some visitors leave without waiting, and Google ranks slow sites lower.",
    "тяжёлые картинки и шрифты, много скриптов (счётчики, чаты, виджеты) или медленный сервер":
        "heavy images and fonts, many scripts (counters, chats, widgets) or a slow server",
    "Открыть PageSpeed Insights (кнопка ниже) — там видно, что именно тормозит.":
        "Open PageSpeed Insights (the button below) — it shows what exactly is slow.",
    "Сжать картинки (WebP или AVIF) и задать им размеры — заодно перестанет прыгать вёрстка.":
        "Compress the images (WebP or AVIF) and give them sizes — the layout will stop jumping too.",
    "Убрать скрипты, без которых можно обойтись.": "Remove the scripts you can do without.",
    "Бот или задача по расписанию вовремя не вышли на связь.": "A bot or a scheduled job did not check in on time.",
    "крон не запустился, скрипт упал или сервер задачи выключен": "cron did not run, the script crashed or the job's server is off",
    "Проверить на сервере, запускается ли задача, и посмотреть её лог.": "Check on the server whether the job runs, and look at its log.",
    "Запустить задачу вручную и убедиться, что она дошла до конца.": "Run the job by hand and make sure it runs to the end.",
    "Скоро закончится место на сервере бота: перестанут писаться логи и база.":
        "The bot's server is about to run out of disk: logs and the database will stop being written.",
    "накопились логи, старые docker-образы или бэкапы": "logs, old docker images or backups piled up",
    "Посмотреть, что занимает место: docker system df и du -sh /var/lib/docker /var/log.":
        "See what takes the space: docker system df and du -sh /var/lib/docker /var/log.",
    "Безопасно удалить висячие образы и кэш сборки: docker image prune и docker builder prune. Остановленные "
    "контейнеры удалять только свои.":
        "Safely remove dangling images and the build cache: docker image prune and docker builder prune. Remove "
        "only your own stopped containers.",
    "Один из сервисов на сервере бота не работает.": "One of the services on the bot's server is not working.",
    "контейнер упал и не смог перезапуститься": "the container crashed and could not restart",
    "Посмотреть логи контейнера: docker logs <имя>.": "Look at the container's logs: docker logs <name>.",
    "Перезапустить руками: docker restart <имя>.": "Restart it by hand: docker restart <name>.",
    "Сайт недоступен для посетителей.": "The site is unavailable to visitors.",
    "необычная ошибка, которую я не смог распознать": "an unusual error I could not recognise",
    "Проверить панель хостинга.": "Check the hosting panel.",
    # ── services/notifier.py ────────────────────────────────────────────────
    "Если сайт ляжет — всё равно позвоню. Остальное пришлю сводкой, когда тишина закончится.":
        "If a site goes down, I ring anyway. The rest comes as a digest when the silence ends.",
    "Все 🔴 — сайт лёг или снова открылся, истекает сертификат, открыт .env — придут сразу, со звуком. "
    "Остальное пришлю сводкой, когда тишина закончится. Будить только когда сайт лёг: "
    "⚙️ Настройки → 🔔 Когда писать.":
        "Everything 🔴 — a site down or up again, an expiring certificate, an exposed .env — comes at once, with "
        "a sound. The rest comes as a digest when the silence ends. To be woken only when a site is down: "
        "⚙️ Settings → 🔔 When to write.",
    "Группа стала супергруппой — теперь пишу сюда. В .env замени TELEGRAM_ADMIN_CHAT_ID на <code>{chat_id}</code>.":
        "The group became a supergroup — I write here now. In .env replace TELEGRAM_ADMIN_CHAT_ID with <code>{chat_id}</code>.",
    "🔕 Это случилось в {time}, пока про сайт было тихо («🔧 Я чиню» или плановые работы), и до сих пор не прошло:":
        "🔕 This happened at {time}, while the site was on mute («🔧 I'm fixing it» or planned maintenance), and has not passed yet:",
    "⚠️ Если это сообщение уже было — это повтор: в {time} Telegram не подтвердил доставку.":
        "⚠️ If you have seen this message already, this is a repeat: at {time} Telegram did not confirm delivery.",
    "⏳ Задержалось с {time}, отправляю сейчас:": "⏳ Delayed since {time}, sending now:",
    "\n\n👥 Это копия для помощника: управляет ботом владелец, кнопки — у него.":
        "\n\n👥 This is a helper's copy: the owner runs the bot and has the buttons.",
    "(кнопки под сообщением Telegram не принял — отправил без них)": "(Telegram did not take the buttons under the message — sent without them)",
    "⚠️ Пока Telegram не принимал сообщения, {n} из них не поместились в очередь и потерялись. Что сейчас не так — на 🏠 Главной.":
        "⚠️ While Telegram was not accepting messages, {n} of them did not fit in the queue and were lost. What is wrong now is on 🏠 Home.",
    "бот ещё не запущен": "the bot is not started yet",
    "не знаю твой личный чат со мной: укажи TELEGRAM_ADMIN_USER_ID в настройках сервера":
        "I don't know your private chat with me: set TELEGRAM_ADMIN_USER_ID in the server settings",
    "ты ещё не открывал личный чат со мной — открой его и нажми /start":
        "you have not opened a private chat with me yet — open it and send /start",
    "Telegram не принял файл (сеть или сбой на его стороне)": "Telegram did not accept the file (the network or an outage on its side)",
    "🌙 Накопилось, пока было тихо:": "🌙 Piled up while it was quiet:",
    "(ещё {n} {messages} не сохранил — очередь держит последние {max})":
        "({n} more {messages} not kept — the queue holds the last {max})",
    "🌙 (продолжение)": "🌙 (continued)",
    "⚠️ Одно отложенное сообщение Telegram так и не принял — я его убрал, чтобы не задерживать остальные.":
        "⚠️ Telegram never accepted one deferred message — I dropped it so as not to hold up the rest.",
    # ── services/actions.py ─────────────────────────────────────────────────
    "🔧 Я чиню, {length} тишины": "🔧 I'm fixing it, {length} of silence",
    "🔧 Я чиню все — {length} тишины": "🔧 I'm fixing all — {length} of silence",
    "📸 Как выглядит сайт": "📸 How the site looks",
    "ℹ️ Что делать": "ℹ️ What to do",
    "🚀 Пересобрать сайт": "🚀 Rebuild the site",
    "🧹 Сбросить кэш": "🧹 Purge the cache",
    "⏸ Не пересобирать сам 2 ч": "⏸ Don't rebuild by myself for 2 h",
    "🔗 Открыть панель {panel}": "🔗 Open the {panel} panel",
    "🔗 Открыть панель {label}": "🔗 Open the {label} panel",
    "📋 Показать по сайтам": "📋 Show per site",
    "🔍 Что с {job}": "🔍 What's up with {job}",
    "🔗 Подключить {job}": "🔗 Connect {job}",
    "🗑 Удалить": "🗑 Delete",
    "Пересборка не настроена для этого сайта (⚙️ Настройки → 🔌 Подключения → ☁️ Cloudflare)":
        "Rebuilding is not set up for this site (⚙️ Settings → 🔌 Connections → ☁️ Cloudflare)",
    "Адрес deploy hook испорчен — задай его заново (⚙️ Настройки → 🔌 Подключения → ☁️ Cloudflare)":
        "The deploy hook address is broken — set it again (⚙️ Settings → 🔌 Connections → ☁️ Cloudflare)",
    "Не удалось связаться с Cloudflare — нажми «🚀 Пересобрать сайт» чуть позже":
        "Could not reach Cloudflare — tap «🚀 Rebuild the site» a little later",
    "Cloudflare не ответил за {sec} с — нажми «🚀 Пересобрать сайт» чуть позже":
        "Cloudflare did not answer within {sec} s — tap «🚀 Rebuild the site» a little later",
    "Не удалось запустить пересборку — подробности в логе бота": "Could not start the rebuild — details in the bot's log",
    "Запустил пересборку сайта — Cloudflare Pages соберёт его за 1–2 минуты":
        "Started rebuilding the site — Cloudflare Pages will build it in 1–2 minutes",
    "Cloudflare не знает этот хук пересборки (ошибка {status}) — похоже, его удалили. Создай новый в Cloudflare Pages "
    "и вставь его: ⚙️ Настройки → 🔌 Подключения → ☁️ Cloudflare":
        "Cloudflare does not know this deploy hook (error {status}) — it seems to have been deleted. Create a new one "
        "in Cloudflare Pages and paste it: ⚙️ Settings → 🔌 Connections → ☁️ Cloudflare",
    "Cloudflare сейчас не принимает команды (ошибка {status}) — нажми «🚀 Пересобрать сайт» чуть позже":
        "Cloudflare is not taking commands right now (error {status}) — tap «🚀 Rebuild the site» a little later",
    "Cloudflare не принял команду пересборки (ошибка {status})": "Cloudflare rejected the rebuild command (error {status})",
    "❌ Cloudflare API token / zone id не настроены (⚙️ Настройки → 🔌 Подключения → Cloudflare)":
        "❌ The Cloudflare API token / zone id are not set (⚙️ Settings → 🔌 Connections → Cloudflare)",
    "❌ Zone ID Cloudflare испорчен — задай его заново (⚙️ Настройки → 🔌 Подключения → Cloudflare)":
        "❌ The Cloudflare Zone ID is broken — set it again (⚙️ Settings → 🔌 Connections → Cloudflare)",
    "❌ Cloudflare не дал прочитать зону: {why}. Проверь токен (права на зону) и Zone ID":
        "❌ Cloudflare would not let me read the zone: {why}. Check the token (zone permissions) and the Zone ID",
    "❌ {host} не в зоне Cloudflare {zone} — кэш не трогаю": "❌ {host} is not in the Cloudflare zone {zone} — leaving the cache alone",
    "🧹 Кэш Cloudflare для {host} сброшен — посетители увидят свежую версию сайта":
        "🧹 The Cloudflare cache for {host} is purged — visitors will see the fresh version of the site",
    "❌ Cloudflare не ответил за {sec} с — попробуй через минуту или сбрось кэш в панели Cloudflare":
        "❌ Cloudflare did not answer within {sec} s — try again in a minute or purge the cache in the Cloudflare panel",
    "❌ Не удалось сбросить кэш — подробности в логе бота; попробуй через минуту":
        "❌ Could not purge the cache — details in the bot's log; try again in a minute",
    # ── services/heartbeats.py ──────────────────────────────────────────────
    "раз в час": "once an hour",
    "раз в 6 часов": "once in 6 hours",
    "раз в сутки": "once a day",
    "раз в неделю": "once a week",
    "каждые {duration}": "every {duration}",
    "молчит {duration}": "silent for {duration}",
    "на связи, только что": "in touch, just now",
    "на связи, последний раз {duration} назад": "in touch, last time {duration} ago",
    "так и не выходит на связь — подключали?": "still has not checked in — was it connected?",
    "пока не выходит на связь": "has not checked in yet",
    "на связи, но работа ещё не завершалась": "in touch, but its work has not finished yet",
    "на связи, но работа не завершалась {duration}": "in touch, but its work has not finished for {duration}",
    "🔴 {name} — на связи, но в отчёте 🔴: {state}": "🔴 {name} — in touch, but its report has a 🔴: {state}",
    "🟠 {name} — {state}, а должна завершаться {rhythm}: посмотри её лог":
        "🟠 {name} — {state}, though it should finish {rhythm}: look at its log",
    "✅ {name} — {state} (выходит на связь {rhythm})": "✅ {name} — {state} (checks in {rhythm})",
    "🟠 {name} — {state}": "🟠 {name} — {state}",
    "🟠 {name} — молчит {duration}, а выходит на связь {rhythm}: у неё нет интернета, света или она зависла — отсюда не различить":
        "🟠 {name} — silent for {duration}, though it checks in {rhythm}: no internet, no power, or it has hung — I can't tell which from here",
    "🟠 {name} — молчит {duration}, а выходит на связь {rhythm}: проверь, запускается ли":
        "🟠 {name} — silent for {duration}, though it checks in {rhythm}: see whether it runs",
    "⏳ {name} — пока не выходит на связь (жду {rhythm})": "⏳ {name} — has not checked in yet (expecting it {rhythm})",
    "{icon} {name} — так и не выходит на связь: подключи или удали, кнопки ниже":
        "{icon} {name} — still has not checked in: connect or delete it, buttons below",
    "⏰ Что видит {name}": "⏰ What {name} sees",
    "молчит — не знаю, что сейчас": "silent — I don't know what is happening now",
    " {duration} назад": " {duration} ago",
    "что видит, присылал последний раз{when} — строки устарели": "last sent what it sees{when} — the lines are stale",
    "не ответил за 10 с": "did not answer within 10 s",
    "не удаётся подключиться (сеть или DNS на моей стороне)": "cannot connect (the network or DNS on my side)",
    "не отвечает": "does not answer",
    "отвечает ошибкой {status}": "answers with error {status}",
    "check не найден": "check not found",
    "не на связи {duration} ({why})": "out of touch for {duration} ({why})",
    "на связи": "in touch",
    "пока не на связи": "not in touch yet",
    "🛡 Внешнего сторожа нет — если я упаду, никто не напишет.":
        "🛡 No external watchdog — if I go down, nobody will write.",
    "{icon} Сторож {name} — {state}": "{icon} Watchdog {name} — {state}",
    "{head}: если я упаду, он сообщит": "{head}: if I go down, it will tell you",
    "{head}: если я упаду, никто не узнает": "{head}: if I go down, nobody will know",
    # ── services/maintenance.py ─────────────────────────────────────────────
    "час": "an hour",
    "ежедневно": "daily",
    "будни": "weekdays",
    "выходные": "weekends",
    "Пн": "Mon", "Вт": "Tue", "Ср": "Wed", "Чт": "Thu", "Пт": "Fri", "Сб": "Sat", "Вс": "Sun",
    # ── services/recommend.py ───────────────────────────────────────────────
    "✅ Да, следить": "✅ Yes, watch it",
    "Не надо": "No need",
    # ── services/screenshots.py ─────────────────────────────────────────────
    "лимит бесплатных снимков на сегодня исчерпан": "today's quota of free screenshots is used up",
    "снимки выключены (SCREENSHOT_TEMPLATE=off или в нём нет {url})": "screenshots are off (SCREENSHOT_TEMPLATE=off or it has no {url})",
    "это внутренний адрес: сервис снимков его не откроет, и наружу я его не отправляю":
        "this is an internal address: the screenshot service cannot open it, and I never send it out",
    "сервис снимков не смог открыть страницу ({why})": "the screenshot service could not open the page ({why})",
    "сервис снимков не ответил, попробуй через минуту": "the screenshot service did not answer, try again in a minute",
    # ── services/index_status.py ────────────────────────────────────────────
    " и ": " and ",
    # ── services/integrations.py: HEALTH titles and losses ─────────────────
    "Яндекс.Вебмастер": "Yandex.Webmaster",
    "данные Google о скорости у посетителей": "Google's data on the speed for visitors",
    "check-host.net — вторая точка проверки": "check-host.net — the second vantage point",
    "база уязвимостей OSV": "the OSV vulnerability database",
    "RDAP — сроки доменов": "RDAP — domain expiry dates",
    "тревога «Google убрал сайт из поиска» и клики в воскресном отчёте не работают":
        "the «Google removed the site from search» alert and the clicks in the Sunday report do not work",
    "тревоги о проблемах в Вебмастере и строки Яндекса в отчёте не работают":
        "the alerts about Webmaster problems and the Yandex lines in the report do not work",
    "строка «у посетителей» и её 🟠 не обновляются": "the «for visitors» line and its 🟠 are not updated",
    "воскресная проверка репозиториев не работает": "the Sunday repository check does not work",
    "тревога «сайт лёг» уходит без перепроверки извне, замер из региона не обновляется":
        "the «site is down» alert goes out without an external re-check, the regional timing is not updated",
    "проверка уязвимостей в пакетах бота не работает": "the vulnerability check of the bot's packages does not work",
    "сроки регистрации доменов не обновляются": "the domain registration dates are not updated",
    # ── services/crux.py ────────────────────────────────────────────────────
    "вёрстка не прыгает": "the layout does not jump",
    "вёрстка заметно прыгает при загрузке": "the layout visibly jumps while loading",
    "вёрстка сильно прыгает при загрузке": "the layout jumps badly while loading",
    "страница появляется за {seconds}": "the page appears in {seconds}",
    "кнопки откликаются за {seconds}": "the buttons respond in {seconds}",
    " — можно быстрее": " — could be faster",
    " — медленно": " — slow",
    "посетители Chrome за {days} дней, данные Google": "Chrome visitors over {days} days, Google's data",
    " (данные на {date})": " (data as of {date})",
    "{icon} У посетителей: {values} · {source}{dated}": "{icon} For visitors: {values} · {source}{dated}",
    "👥 У посетителей: у Google пока мало данных по сайту — так у большинства небольших сайтов":
        "👥 For visitors: Google has little data on the site so far — as with most small sites",
    # ── services/automation.py ──────────────────────────────────────────────
    " на один хук (проект Pages)": " per hook (a Pages project)",
    "не больше 3 рестартов за эпизод, потом зову человека": "at most 3 restarts per episode, then I call a human",
    "раза": "once",
    "{n} раз": "{n} times",
    "не чаще {times} в ": "at most {times} in ",
    "{hours} ч": "{hours} h",
    "все авто-действия остановлены (⚙️ → 🔌 Подключения → 🤖)": "all auto-actions are paused (⚙️ → 🔌 Connections → 🤖)",
    "все авто-действия остановлены до {time}": "all auto-actions are paused until {time}",
    "уже делал это в {hhmm} — {limit_text}": "already did it at {hhmm} — {limit_text}",
    "выключено": "switched off",
    "уже запускал в {hhmm} — подожди пару минут": "already started it at {hhmm} — wait a couple of minutes",
    "🤖 Сам не пересобирал: сайт на паузе или в плановых работах.": "🤖 Did not rebuild by myself: the site is paused or in planned maintenance.",
    "🤖 Сам не пересобирал: {why}.": "🤖 Did not rebuild by myself: {why}.",
    "🤖 Уже сделал сам: 🚀 {text}": "🤖 Already did it myself: 🚀 {text}",
    "🤖 Пробовал пересобрать сайт — не вышло. {text}": "🤖 Tried to rebuild the site — it failed. {text}",
    # ── services/runtime.py ─────────────────────────────────────────────────
    "🟠 Моя база не на постоянном диске Railway: при каждом обновлении я забываю сайты, настройки и тебя как "
    "хозяина. Подключи диск: в Railway правый клик по сервису → Attach Volume → Mount Path <code>/app/data</code>, "
    "и переменная <code>DB_PATH=/app/data/bot.db</code>.":
        "🟠 My database is not on a persistent Railway disk: with every update I forget the sites, the settings and "
        "you as the owner. Attach a disk: in Railway right-click the service → Attach Volume → Mount Path "
        "<code>/app/data</code>, and the variable <code>DB_PATH=/app/data/bot.db</code>.",
    # ── services/public_urls.py ─────────────────────────────────────────────
    "⚠️ У бота нет публичного адреса, поэтому ссылка ниже не заработает: вместо YOUR_SERVER нужен адрес сервера "
    "бота — нажми «🌍 Как задать адрес» (на своём сервере это PUBLIC_BASE_URL в .env).":
        "⚠️ The bot has no public address, so the link below will not work: YOUR_SERVER must be the bot server's "
        "address — tap «🌍 How to set the address» (on your own server that is PUBLIC_BASE_URL in .env).",
    # ── services/github.py ──────────────────────────────────────────────────
    "токен не принят: истёк, отозван или скопирован не целиком": "the token was rejected: expired, revoked or not copied whole",
    "GitHub отказал в доступе или лимит запросов исчерпан": "GitHub refused access or the request limit is used up",
    "GitHub ответил ошибкой {status}": "GitHub answered with error {status}",
    "GitHub не ответил": "GitHub did not answer",
    "GitHub вернул ошибку: {first}": "GitHub returned an error: {first}",
    "пустой ответ GitHub": "an empty answer from GitHub",
    "владелец «{owner}» не найден или токену не виден": "the owner «{owner}» is not found or not visible to the token",
    "⚠️ GitHub: не смог проверить — {error}": "⚠️ GitHub: could not check — {error}",
    "⚠️ GitHub: {partial} {words} не прочитано — токену не хватает прав (нужны Metadata, Contents, Pull requests, Commit statuses).":
        "⚠️ GitHub: {partial} {words} not read — the token lacks permissions (Metadata, Contents, Pull requests, Commit statuses are needed).",
    "🟠 Пропали с прошлой недели: {listing} — удалены, переименованы или токен их больше не видит. Если это не ты — проверь доступы аккаунта.":
        "🟠 Gone since last week: {listing} — deleted, renamed, or no longer visible to the token. If it was not you — check the account's access.",
    "🟠 CI упал на основной ветке: {listing} — последний коммит не прошёл проверки, открой и посмотри, что красное.":
        "🟠 CI failed on the main branch: {listing} — the last commit did not pass the checks, open it and see what is red.",
    " ({days} дн.)": " ({days} d)",
    "🟠 PR висят дольше недели: {listing} — влей или закрой.": "🟠 PRs open for over a week: {listing} — merge or close them.",
    "🟠 {n} {words} (не основная и без открытого PR): {listing}. Смёрженные можно удалить.": "🟠 {n} {words} (not the main one and without an open PR): {listing}. Merged ones can be deleted.",
    "🟠 Ветки не удаляются после мержа: {listing} — Settings → General → «Automatically delete head branches».":
        "🟠 Branches are not deleted after merge: {listing} — Settings → General → «Automatically delete head branches».",
    "🟠 Dependabot видит уязвимости: {listing} — вкладка Security, обычно лечится обновлением пакета.":
        "🟠 Dependabot sees vulnerabilities: {listing} — the Security tab, usually fixed by updating the package.",
    "⚠️ Уязвимости, для которых исправления пока нет: {listing} — появится, скажу в «📋 Дела».":
        "⚠️ Vulnerabilities with no fix yet: {listing} — once there is one, it will be in “📋 To do”.",
    # ── services/updates.py ─────────────────────────────────────────────────
    "📄 Лог сборки": "📄 Build log",
    "🔗 Что в этой версии": "🔗 What is in this version",
    "🟠 Новая версия бота не запустилась\nХостинг не смог собрать «{title}» ({sha}). Я работаю на прежней версии ({app_commit}), но и следующие обновления не встанут, пока сборка падает.\n\nЧто делать: открой лог сборки — обычно там видно, какой пакет не поставился. Быстрый выход — откатить этот коммит в GitHub (Revert).":
        "🟠 The new bot version did not start\nThe hosting could not build «{title}» ({sha}). I run the previous version ({app_commit}), but the next updates will not land either while the build fails.\n\nWhat to do: open the build log — it usually shows which package failed to install. The quick way out is to revert this commit on GitHub (Revert).",
    "🛡 В зависимостях бота нашлись известные уязвимости:\n": "🛡 Known vulnerabilities were found in the bot's dependencies:\n",
    "\n\nDependabot откроет PR с обновлением; после мержа и редеплоя оно встанет само. Когда уязвимостей не останется — напишу.": "\n\nDependabot will open a PR with the update; after the merge and redeploy it is in place. I will write when no vulnerabilities are left.",
    "✅ Уязвимых зависимостей больше нет.": "✅ No vulnerable dependencies any more.",
    ", последняя проверка {date}": ", last check {date}",
    "⚠️ Уязвимости: база OSV не ответила{when} — повторю через неделю": "⚠️ Vulnerabilities: the OSV database did not answer{when} — I will retry in a week",
    "⚠️ PR Dependabot: GitHub не ответил — список прошлой недели": "⚠️ Dependabot PRs: GitHub did not answer — last week's list",
    "🛡 Уязвимые пакеты: {names} — исправление придёт с Dependabot и встанет само": "🛡 Vulnerable packages: {names} — the fix comes with Dependabot and lands by itself",
    "🟠 Обновление не встало само — тесты не прошли: {pr_links}. Открой PR и посмотри, что упало.": "🟠 An update did not land by itself — the tests failed: {pr_links}. Open the PR and see what broke.",
    "🔀 Ждут твоего решения: {n} PR — {pr_links}. Такие сами не вливаются (крупная версия или базовый образ): открой, прочитай «что поменялось» и нажми Merge.":
        "🔀 Waiting for your decision: {n} PR — {pr_links}. These do not merge by themselves (a major version or the base image): open it, read «what changed» and tap Merge.",
    "без имени": "no name",
    "OSV ответил HTTP {status}": "OSV answered HTTP {status}",
    "OSV не ответил ({err_text})": "OSV did not answer ({err_text})",
    # ── services/integrations.py, gsc.py, yandex_webmaster.py ──────────────
    "это не JSON-ключ сервис-аккаунта (нет client_email или private_key)": "not a service account JSON key (no client_email or private_key)",
    "ключ не подходит ({err_text})": "the key does not fit ({err_text})",
    "Google не принял ключ ({v})": "Google rejected the key ({v})",
    "Google не ответил ({err_text})": "Google did not answer ({err_text})",
    "Google ответил HTTP {status}": "Google answered HTTP {status}",
    # ── utils/text.py: the mark of a clipped message (set through utils.i18n) ──
    "… (обрезано)": "… (truncated)",
    "Search Console ответил HTTP {status}": "Search Console answered HTTP {status}",
    "токен не принят (HTTP {status})": "the token was rejected (HTTP {status})",
    "у приложения нет права webmaster:verify (HTTP 403)": "the application lacks the webmaster:verify permission (HTTP 403)",
    "у приложения нет права webmaster:hostinfo (HTTP 403)": "the application lacks the webmaster:hostinfo permission (HTTP 403)",
    "у приложения нет прав webmaster:hostinfo и webmaster:verify (HTTP 403)": "the application lacks the webmaster:hostinfo and webmaster:verify permissions (HTTP 403)",
    "Вебмастер не ответил": "Webmaster did not answer",
    "Вебмастер не ответил ({err_text})": "Webmaster did not answer ({err_text})",
    # ── services/billing.py ─────────────────────────────────────────────────
    "каждый месяц": "every month",
    "раз в 3 месяца": "every 3 months",
    "раз в полгода": "every 6 months",
    "раз в год": "every year",
    "было {date}": "was {date}",
    "✅ Оплачено": "✅ Paid",
    "🟠 {name}: {when}, {date}, спишется {amount}": "🟠 {name}: {amount} will be charged {when}, {date}",
    "🔴 {name}: сегодня спишется {amount}": "🔴 {name}: {amount} will be charged today",
    "🔴 {name}: {date} должно было списаться {amount}": "🔴 {name}: {amount} was due to be charged {date}",
    "Если на балансе не хватит, хостинг заблокирует сервер — и он перестанет отвечать.":
        "If the balance is short, the hosting will block the server — and it will stop answering.",
    "Проверь баланс и пополни, если нужно. Уже оплатил — нажми «✅ Оплачено».":
        "Check the balance and top it up if needed. Already paid — tap «✅ Paid».",
    "💳 Похоже на блокировку за неоплату: {date} за «{name}» должно было списаться {amount}. Проверь баланс{where}.":
        "💳 Looks like a block for non-payment: {amount} for «{name}» was due {date}. Check the balance{where}.",
    " в панели: <a href=\"{panel}\">{host}</a>": " in the panel: <a href=\"{panel}\">{host}</a>",
    "✅ {name}: списание {was} прошло, сервер отвечает — считаю, что оплачено. Следующее — {next}, {amount}.":
        "✅ {name}: the charge of {was} is past and the server answers — I count it as paid. Next — {next}, {amount}.",
    "🟠 {name}: списание {when}, {date}": "🟠 {name}: a charge {when}, {date}",
    "🔴 {name}: списание сегодня": "🔴 {name}: a charge today",
    "🔴 {name}: {date} должно было пройти списание": "🔴 {name}: a charge was due {date}",
    "💳 Похоже на блокировку за неоплату: {date} должно было пройти списание за «{name}». Проверь баланс{where}.":
        "💳 Looks like a block for non-payment: a charge for «{name}» was due {date}. Check the balance{where}.",
    "✅ {name}: списание {was} прошло, сервер отвечает — считаю, что оплачено. Следующее — {next}.":
        "✅ {name}: the charge of {was} is past and the server answers — I count it as paid. Next — {next}.",
    # ── services/register.py: the payments list as a file in GitHub ─────────
    "GitHub не принял токен": "GitHub rejected the token",
    "Проверь, что токен не истёк, и введи новый: «🐙 GitHub» ниже.":
        "Check that the token has not expired and enter a new one: «🐙 GitHub» below.",
    "токен не может читать этот репозиторий": "the token cannot read this repository",
    "Дай токену доступ на чтение Contents этого репозитория — в настройках токена на GitHub.":
        "Give the token read access to Contents of this repository — in the token's settings on GitHub.",
    "токен не видит репозиторий {repo}": "the token does not see the repository {repo}",
    "Проверь адрес. Если он верный — токену нужен доступ на чтение Contents этого репозитория: "
    "в настройках токена на GitHub.":
        "Check the address. If it is right, the token needs read access to Contents of this repository: "
        "in the token's settings on GitHub.",
    "без токена GitHub не показывает репозиторий {repo} — он закрытый, или в адресе опечатка":
        "without a token GitHub does not show the repository {repo} — it is private, or the address has a typo",
    "Подключи токен с доступом на чтение Contents этого репозитория: «🐙 GitHub» ниже.":
        "Connect a token with read access to Contents of this repository: «🐙 GitHub» below.",
    "в основной ветке репозитория нет файла {path}": "the default branch of the repository has no file {path}",
    "Проверь путь и что файл уже в основной ветке. Если всё верно — токену не хватает доступа на "
    "чтение Contents этого репозитория.":
        "Check the path and that the file is already on the default branch. If both are right, the token lacks "
        "read access to Contents of this repository.",
    "по этому адресу папка, а не файл": "this address is a folder, not a file",
    "Укажи путь до самого файла.": "Give the path to the file itself.",
    "файл больше 256 КБ": "the file is larger than 256 KB",
    "Оставь в нём только список оплат.": "Keep only the payments list in it.",
    "Попробую снова через час — или нажми «🔄 Прочитать снова».": "I will try again in an hour — or tap «🔄 Read again».",
    "GitHub ограничил число запросов": "GitHub limited the number of requests",
    "Попробую снова через час. С токеном GitHub лимит выше.":
        "I will try again in an hour. With a GitHub token the limit is higher.",
    "файл не разбирается как TOML": "the file does not parse as TOML",
    "файл не разбирается как TOML — ошибка в строке {line}": "the file does not parse as TOML — an error on line {line}",
    "Поправь файл — и нажми «🔄 Прочитать снова».": "Fix the file — and tap «🔄 Read again».",
    "в файле нет записей [[subscription]]": "the file has no [[subscription]] entries",
    "Каждая оплата — блок, который начинается строкой [[subscription]] в двойных скобках.":
        "Every payment is a block that starts with the line [[subscription]] in double brackets.",
    "адрес файла в .env не разобрать": "the file address in .env cannot be understood",
    "Нужно владелец/репозиторий:путь/к/файлу.toml — поправь BILLING_REGISTER или укажи файл здесь.":
        "It must be owner/repository:path/to/file.toml — fix BILLING_REGISTER or set the file here.",
    "нет названия": "no name",
    "название длиннее {name} символов": "the name is longer than {name} characters",
    "название повторяется": "the name repeats",
    "сумма — не текст в кавычках или длиннее {amount} символов":
        "amount is not text in quotes or is longer than {amount} characters",
    "period — не month, quarter, half-year или year": "period is not month, quarter, half-year or year",
    "next_charge — не дата": "next_charge is not a date",
    "дата дальше года": "the date is more than a year away",
    "panel — не адрес https://": "panel is not an https:// address",
    "remind — не true и не false": "remind is neither true nor false",
    "note — не текст в кавычках": "note is not text in quotes",
    "нет даты next_charge": "no next_charge date",
    "с напоминанием уже {services} — больше не веду": "{services} entries with reminders already — I keep no more",
    "нужны двойные скобки: [[deadline]]": "it needs double brackets: [[deadline]]",
    "until — нет даты": "until — no date",
    "todo — не текст в кавычках": "todo — not text in quotes",
    "url — не адрес https://": "url — not an https:// address",
    "сроков уже {deadlines} — больше не веду": "{deadlines} deadlines already — I keep no more",
    # ── services/deadlines.py ────────────────────────────────────────────────
    "⚠️ {name} — Cloudflare не сказал, когда он закончится. Посмотри сам в списке токенов.":
        "⚠️ {name} — Cloudflare did not say when it ends. Look in your list of tokens.",
    "Токен GitHub этого бота": "This bot's GitHub token",
    "выпусти новый на GitHub и вставь его: «⚙️ Настройки → 🔌 Подключения → 🐙 GitHub»":
        "issue a new one on GitHub and paste it: «⚙️ Settings → 🔌 Connections → 🐙 GitHub»",
    "Токен Cloudflare этого бота": "This bot's Cloudflare token",
    "продли его в Cloudflare: My Profile → API Tokens или Manage Account → Account API Tokens":
        "extend it in Cloudflare: My Profile → API Tokens or Manage Account → Account API Tokens",
    "срок вышел {date}": "ended {date}",
    "закончится сегодня": "ends today",
    "закончится завтра, {date}": "ends tomorrow, {date}",
    "закончится через {days} дн., {date}": "ends in {days} days, {date}",
    "Что сделать: {todo}.": "What to do: {todo}.",
    "В отчёте: {text}.": "In the report: {text}.",
    "{n} {remarks}: {names}": "{n} {remarks}: {names}",
    "🟠 Заканчиваются сроки: {n}": "🟠 Deadlines coming up: {n}",
    "✅ {name}: продлено, теперь до {date}.": "✅ {name}: renewed, now until {date}.",
    "без напоминаний уже {silent} — больше не показываю": "{silent} entries without reminders already — I show no more",
    "⚠️ Файл не читается с {since}: {why}.": "⚠️ The file cannot be read since {since}: {why}.",
    "«{name}» ({reason})": "«{name}» ({reason})",
    "🟠 Пропущено записей из файла: {n} — {items}{more}.": "🟠 Entries of the file skipped: {n} — {items}{more}.",
    # ── services/railway.py ─────────────────────────────────────────────────
    "💳 Тариф Railway — пробный период длится 30 дней с регистрации. Потом Railway переводит аккаунт на бесплатный план с $1 в месяц, а мне нужно около $2: я остановлюсь, и никто не напишет. Ещё через 30 дней Railway удалит диск с базой. Перейди на Hobby — $5 в месяц, нужна карта, которой можно платить за рубежом (российские не подойдут).":
        "💳 Railway plan — the trial lasts 30 days from sign-up. Then Railway moves the account to the free plan with $1 a month, and I need about $2: I will stop, and nobody will write. 30 days later Railway deletes the disk with the database. Move to Hobby — $5 a month; a card that can pay abroad is needed (Russian ones will not do).",
    "💳 Тариф Railway\n\nПробный период — 30 дней и $5 с регистрации, без карты. Потом аккаунт переходит на бесплатный план: $1 в месяц. Мне нужно около $2 — я работаю круглосуточно, — так что на бесплатном плане я остановлюсь, и никто не напишет. Диск с базой Railway удаляет через 30 дней после конца пробного периода.\n\nЧтобы этого не было: тарифы Railway → <b>Hobby</b>, $5 в месяц, в них входит $5 расхода. Нужна карта, которой можно платить за рубежом: российские не подойдут.\n\nНе хочешь платить — меня можно бесплатно поставить на свой сервер или домашний компьютер через Docker: инструкция в README репозитория.":
        "💳 Railway plan\n\nThe trial is 30 days and $5 from sign-up, no card. Then the account moves to the free plan: $1 a month. I need about $2 — I work around the clock — so on the free plan I will stop, and nobody will write. Railway deletes the disk with the database 30 days after the trial ends.\n\nTo avoid that: Railway plans → <b>Hobby</b>, $5 a month, with $5 of usage included. A card that can pay abroad is needed: Russian ones will not do.\n\nDon't want to pay — I can run for free on your own server or home computer through Docker: the instructions are in the repository's README.",
    "💳 Тарифы Railway": "💳 Railway plans",
    "✅ Уже на Hobby": "✅ Already on Hobby",
    "примерно через {days_left} дн.": "in about {days_left} days",
    "💳 Пробный период Railway заканчивается ": "💳 The Railway trial ends ",
    " — он длится 30 дней с регистрации, считаю от дня, когда ты меня запустил. Если аккаунт ещё на пробном, перейди на Hobby ($5 в месяц): на бесплатном плане я остановлюсь, и никто не напишет, а ещё через 30 дней Railway удалит базу с сайтами.\n\nЕсли уже на Hobby — нажми «✅ Уже на Hobby», больше не напомню.":
        " — it lasts 30 days from sign-up, counted from the day you started me. If the account is still on the trial, move to Hobby ($5 a month): on the free plan I will stop, and nobody will write, and 30 days later Railway deletes the database with the sites.\n\nIf you are on Hobby already — tap «✅ Already on Hobby», I will not remind you again.",
    # ── web/webhook.py ──────────────────────────────────────────────────────
    "⚠️ «{job}» выходит на связь по старому адресу — общему для всех задач. Он продолжает работать, но лучше заменить его на собственный адрес задачи: тогда утечка одной строки не откроет остальные. Адрес — в карточке задачи, «🔗 Как подключена».":
        "⚠️ «{job}» checks in through the old address shared by every job. It keeps working, but the job's own address is better: then one leaked line does not expose the rest. The address is on the job's card, «🔗 How it is connected».",
    "Машина не выходит на связь: что с ней сейчас, я не знаю.": "The machine is out of touch: I don't know how it is now.",
    "у неё пропал интернет, возможно, вместе со светом, либо она зависла: отсюда это не различить":
        "its internet is gone, maybe together with the power, or it has hung: I can't tell which from here",
    "Подождать: вернутся свет и интернет — вернётся и она, я сразу напишу.": "Wait: once the power and the internet are back, so is the machine, and I will write at once.",
    "Это сервер у хостинга — посмотреть в его панели, работает ли он.": "It is a server at a hosting company — see in its panel whether it runs.",
    # ── services/power.py ───────────────────────────────────────────────────
    ", заряд {charge} %": ", charge {charge}%",
    "🟠 «{job}»: там нет света с {since}. Работает от батареи{charge}. Вернётся свет — напишу.":
        "🟠 «{job}»: no power there since {since}. Running on the battery{charge}. I will write when the power is back.",
    "🟠 «{job}» выключается: света нет с {since}, батарея садится{charge}. Включится сама, когда свет вернётся, — тогда и напишу.":
        "🟠 «{job}» is shutting down: no power since {since}, the battery is running out{charge}. It will come up by itself when the power is back — I will write then.",
    "✅ «{job}»: свет вернулся — не было {gone}, с {since}. Всё это время работала от батареи.":
        "✅ «{job}»: the power is back — it was gone for {gone}, since {since}. The machine ran on the battery all along.",
    "✅ «{job}» снова работает, свет есть. Как это было:": "✅ «{job}» is running again, the power is on. How it went:",
    "✅ «{job}»: свет вернулся. Как это было:": "✅ «{job}»: the power is back. How it went:",
    "{at} — пропал свет{charge}": "{at} — the power went{charge}",
    "{at} — выключилась: садилась батарея{charge}": "{at} — shut down, the battery was running out{charge}",
    "{at} — включилась сама": "{at} — came up by itself",
    "{at} — свет вернулся": "{at} — the power came back",
    "{at} — вернулся интернет, не было с {since}": "{at} — the internet came back, gone since {since}",
    "там нет света с {since}, выключилась в {at}": "no power there since {since}, it shut down at {at}",
    "там нет света с {since}, работала от батареи": "no power there since {since}, it was running on the battery",
    "Делать ничего не нужно: вернётся свет — вернётся и она, и я расскажу, как это было.":
        "Nothing to do: when the power is back, so is the machine, and I will tell you how it went.",
    "✅ «{job}» снова видит свой ИБП — не видела {gone}, с {since}.":
        "✅ «{job}» sees its UPS again — it did not for {gone}, since {since}.",
    "🟠 «{job}» не видит свой ИБП с {since}. Пропадёт свет — она об этом не узнает и не выключится как следует, когда сядет батарея.":
        "🟠 «{job}» has not seen its UPS since {since}. If the power goes, it will not know, and will not shut down properly when the battery runs out.",
    "По USB его тоже не видно: попроси того, кто дома, проверить, включён ли ИБП и вставлен ли USB-кабель от него.":
        "It is not on USB either: ask someone at home to check that the UPS is on and its USB cable is plugged in.",
    "По USB ИБП виден, но данных от него нет. Перезапусти на машине его программу (NUT). Не поможет — попроси того, кто дома, вынуть из машины USB-кабель ИБП и через 10 секунд вставить обратно.":
        "The UPS is there on USB but sends no data. Restart its program (NUT) on the machine. If that does not help, ask someone at home to unplug the UPS's USB cable from the machine and plug it back in after 10 seconds.",
    "Либо отошёл USB-кабель — его может проверить тот, кто дома, — либо не отвечает программа на самой машине (NUT).":
        "Either the USB cable has come loose — someone at home can check it — or the program on the machine itself (NUT) does not answer.",
    "Батареи осталось {charge} %.": "The battery has {charge}% left.",
    "Батарея заряжается несколько часов: если за это время свет пропадёт снова, машина может выключиться раньше обычного.":
        "The battery takes several hours to charge: if the power goes again before that, the machine may shut down sooner than usual.",
    "там пропал свет ({since}), и она выключилась ({at})": "the power there went ({since}), and it shut down ({at})",
    "Вернулся ли свет, отсюда не видно. Если дома он уже есть, ИБП мог остаться выключенным: попроси того, кто дома, нажать кнопку на ИБП. Если света ещё нет, делать ничего не нужно.":
        "I can't see from here whether the power is back. If it is, the UPS may have stayed off: ask someone at home to press the button on the UPS. If there is no power yet, there is nothing to do.",
    "с {since} до {until}": "from {since} to {until}",
    "Не было интернета: {gaps}.": "There was no internet {gaps}.",
    "Что было до этого и сейчас:": "What came before, and now:",
    "ещё не присылала отчёт: {dark}": "has not sent a report yet: {dark}",
    "… и ещё событий: {n} …": "… and {n} more events …",
    "В отчёте всё в порядке.": "Its report says all is well.",
    "✅ «{job}» снова на связи — без связи было {away}.": "✅ «{job}» is in touch again — it was out of touch for {away}.",
    "✅ «{job}» вышел на связь — теперь слежу за ним.": "✅ «{job}» checked in — I am watching it now.",
    # ── services/cloudflare.py, cf_audit.py, causes.py ──────────────────────
    "Cloudflare не ответил": "Cloudflare did not answer",
    "Cloudflare не назвал аккаунт зоны": "Cloudflare did not name the zone's account",
    "токену не хватает права {permission}": "the token lacks the {permission} permission",
    "Cloudflare ответил ошибкой: {why}": "Cloudflare answered with an error: {why}",
    "удалена запись DNS": "a DNS record was deleted",
    "изменили DNSSEC": "DNSSEC was changed",
    "сменили NS-серверы зоны": "the zone's nameservers were changed",
    "режим SSL переключили на": "the SSL mode was switched to",
    "удалили правило переадресации": "a redirect rule was deleted",
    "создан новый API-токен": "a new API token was created",
    "вход в аккаунт с нового адреса": "a login to the account from a new address",
    "неизвестно": "unknown",
    "с адреса {ip}": "from {ip}",
    "Кто: {who}, {time}.": "Who: {who}, {time}.",
    "🔴 Cloudflare: {n} {changes} в аккаунте": "🔴 Cloudflare: {n} {changes} in the account",
    "Если это не ты, у кого-то есть доступ к аккаунту Cloudflare, а через него — к домену и всем сайтам на нём.":
        "If this was not you, someone has access to the Cloudflare account, and through it to the domain and every site on it.",
    "1. Это ты — нажми «✅ Это я»: изменения с этого адреса дальше будут только в списке за сутки.":
        "1. It was you — tap «✅ It was me»: changes from this address will only go to the day's list from now on.",
    "2. Не ты — смени пароль Cloudflare, включи вход с подтверждением, удали лишние API-токены (кнопка ниже) и верни, что удалили, по журналу.":
        "2. It was not you — change the Cloudflare password, turn on two-factor login, delete the API tokens you do not know (button below) and restore what was deleted, using the audit log.",
    "✅ Это я": "✅ It was me",
    "🔗 Журнал в Cloudflare": "🔗 Audit log in Cloudflare",
    "🔗 API-токены": "🔗 API tokens",
    "☁️ Cloudflare за сутки: {n} {changes} — список под кнопкой «📋 Что изменилось»":
        "☁️ Cloudflare in the last day: {n} {changes} — the list is under «📋 What changed»",
    "☁️ За сутки в Cloudflare ничего не меняли.": "☁️ Nothing was changed in Cloudflare in the last day.",
    "☁️ Что изменилось в Cloudflare за сутки ({n}):": "☁️ What changed in Cloudflare in the last day ({n}):",
    "… и ещё {n} — весь журнал в Cloudflare": "… and {n} more — the whole log is in Cloudflare",
    "деплой Cloudflare Pages {commit} в {time}": "Cloudflare Pages deployment {commit} at {time}",
    "в {time} в Cloudflare: {what}{more}": "at {time} in Cloudflare: {what}{more}",
    "Рядом по времени: {found}.": "Close in time: {found}.",
    "📋 Что изменилось": "📋 What changed",
    "журнал изменений Cloudflare": "Cloudflare's audit log",
    "тревоги об опасных изменениях в аккаунте Cloudflare и строка «Cloudflare за сутки» не работают":
        "the alerts about dangerous changes in the Cloudflare account and the «Cloudflare in the last day» line do not work",
    # ── services/published.py ───────────────────────────────────────────────
    "записи DNS": "the DNS records",
    "проекты Pages": "the Pages projects",
    "маршруты Worker-ов": "the Worker routes",
    "Worker-ы аккаунта": "the account's Workers",
    "репозитории GitHub": "the GitHub repositories",
    "⚠️ Не прочитал {what}.": "⚠️ Could not read {what}.",
    "🟠 {n} {addresses} без присмотра: {listing} — опубликованы, но я за ними не слежу.":
        "🟠 {n} {addresses} not watched: {listing} — published, but I do not watch them.",
    "➕ Следить: {key}": "➕ Watch: {key}",
    "🟠 Записи DNS ведут в никуда: {listing} — можно удалить.": "🟠 DNS records lead nowhere: {listing} — they can be deleted.",
    "🟠 В DNS остались записи почтовых сервисов, которых нет в MX и SPF: {listing} — можно удалить.":
        "🟠 The DNS still has records of mail services that are no longer in MX and SPF: {listing} — they can be deleted.",
    "🔴 {name} можно захватить: запись CNAME ведёт на {target}, а {why}": "🔴 {name} can be taken over: its CNAME leads to {target}, and {why}",
    "такого проекта Cloudflare Pages в аккаунте нет": "the account has no such Cloudflare Pages project",
    "такого Worker-а в аккаунте нет": "the account has no such Worker",
    "такого имени на этой платформе больше нет": "that name no longer exists on the platform",
    "домена, на который она ведёт, не существует — его может купить кто угодно":
        "the domain it leads to does not exist — anyone can buy it",
    "Кто создаст это имя у себя, будет показывать свои страницы на твоём адресе — с твоим доменом и сертификатом.":
        "Whoever creates that name on their side will show their pages at your address — with your domain and certificate.",
    "1. Не нужна — удали запись {name} в DNS у Cloudflare (кнопка ниже).":
        "1. Not needed — delete the {name} record in Cloudflare's DNS (button below).",
    "2. Нужна — создай проект или имя, на которое она ведёт, у себя.":
        "2. Needed — create the project or the name it leads to on your side.",
    "🔗 DNS в Cloudflare": "🔗 DNS in Cloudflare",
    "✅ {name}: запись, которая вела на {target}, больше не опасна.": "✅ {name}: the record that led to {target} is no longer a risk.",
    "записи DNS в Cloudflare": "the DNS records in Cloudflare",
    "сверка «опубликовано, но не под присмотром» и поиск записей DNS, через которые можно захватить поддомен, не работают":
        "the «published but not watched» check and the search for DNS records a subdomain can be taken over through do not work",
    # ── services/lag.py ─────────────────────────────────────────────────────
    "🔗 Релиз {tag}": "🔗 Release {tag}",
    "🟠 API {label} отстаёт от релиза {tag} уже {days} дн.: отвечает версией {deployed}":
        "🟠 API {label} has been behind release {tag} for {days} d: it answers with version {deployed}",
    "Код релиза влит, но не задеплоен: те, кто зовёт API, получают старую версию.":
        "The release's code is merged but not deployed: whoever calls the API gets the old version.",
    "Что делать: посмотри последний деплой (Cloudflare → Workers или Pages → Deployments) и запусти его снова, если он упал.":
        "What to do: look at the last deployment (Cloudflare → Workers or Pages → Deployments) and run it again if it failed.",
    "API {label}": "API {label}",
    "🟠 Worker {script} отстаёт от кода: последний коммит в {dir}/ от {committed}, задеплоен {deployed}":
        "🟠 Worker {script} is behind its code: the last commit in {dir}/ is from {committed}, deployed {deployed}",
    "Изменения в {dir}/ влиты, но на {host} работает прежняя версия.":
        "The changes in {dir}/ are merged, but {host} still runs the previous version.",
    "Что делать: задеплой Worker (wrangler deploy или кнопка в Cloudflare → Workers) или проверь, почему упал автоматический деплой.":
        "What to do: deploy the Worker (wrangler deploy or the button in Cloudflare → Workers), or find out why the automatic deployment failed.",
    "✅ {what}: задеплоено то, что влито, — больше не отстаёт.": "✅ {what}: what was merged is deployed — no longer behind.",
    "✅ {what}: выкладывать нечего — с последнего деплоя менялись только инструменты разработки.": "✅ {what}: nothing to deploy — only development tools have moved since the last deployment.",
    # ── services/index_status.py: coverage in words ─────────────────────────
    "просканирована, но не проиндексирована — Google обошёл страницу и пока не показывает её: помогают уникальный текст, ссылки на неё с других страниц и «Запросить индексирование»":
        "crawled, not indexed — Google visited the page and does not show it yet: unique text, links to it from other pages and «Request indexing» help",
    "обнаружена, но не проиндексирована — Google знает адрес, но ещё не обходил: помогают ссылки на неё и «Запросить индексирование»":
        "discovered, not indexed — Google knows the address but has not crawled it: links to it and «Request indexing» help",
    "Google не знает этот адрес — добавь sitemap в Search Console и запроси индексирование":
        "Google does not know this address — add the sitemap in Search Console and request indexing",
    "Google выбрал главной копией другой адрес": "Google chose another address as the main copy",
    "дубль без canonical — главную копию Google выбрал сам": "a duplicate without canonical — Google chose the main copy itself",
    "закрыта noindex": "closed with noindex",
    "закрыта в robots.txt": "closed in robots.txt",
    "Google считает её пустой страницей («soft 404»)": "Google takes it for an empty page («soft 404»)",
    "страница не найдена (404)": "page not found (404)",
    "при обходе сервер ответил ошибкой": "the server answered with an error during the crawl",
    "страница с переадресацией — в индексе адрес, на который она ведёт": "a page with a redirect — the address it leads to is what gets indexed",
    # ── Bing Webmaster ──────────────────────────────────────────────────────
    "ключ не принят ({why})": "the key was rejected ({why})",
    "Bing не ответил": "Bing did not answer",
    "Bing не ответил ({why})": "Bing did not answer ({why})",
    "проверка индекса Bing, ошибок обхода и sitemap не работает": "the check of Bing's index, crawl issues and sitemaps does not work",
    # ── services/search_closed.py ───────────────────────────────────────────
    "🙈 Закрыт от поиска нарочно": "🙈 Closed to search on purpose",
    "↩︎ Сайт должен быть в поиске": "↩︎ The site must be in search",
    "ℹ️ {label} снова открыт для поисковиков: noindex и запрета в robots.txt больше нет.\n"
    "Ты говорил, что сайт закрыт от поиска нарочно; теперь слежу за поиском, как у других сайтов, "
    "и запрет снова будет 🔴.\n"
    "Так и задумано — ничего делать не нужно. Запрет пропал случайно (например, с деплоем) — верни его "
    "и снова нажми «{button}».":
        "ℹ️ {label} is open to search engines again: there is no noindex and no robots.txt ban any more.\n"
        "You had said the site was closed to search on purpose; from now on I watch its search like the "
        "other sites', and a ban will be 🔴 again.\n"
        "If that was the plan — nothing to do. If the ban went by accident (with a deploy, say) — put it back "
        "and tap «{button}» again.",
    "отвечает на ping": "answers ping",
    "{ok} из {n} в порядке": "{ok} of {n} fine",
    "новая версия бота не запустилась, работаю на прежней": "the new version of the bot did not start, running the previous one",
    "диск почти заполнен": "the disk is almost full",
    "здесь работает бот · копия базы {when}": "the bot runs here · database copy {when}",
    "{n} {checks} в порядке": "{n} {checks} fine",
    "порт {port} открыт": "port {port} open",
    "порты {ports} открыты": "ports {ports} open",
    "копия базы: {words}": "database copy: {words}",
    "ℹ️ Подробнее": "ℹ️ Details",
    # services/claude_fix.py — «🤖 Починить с Claude»
    "Эту помеху правкой в репозитории не исправить — шаги на экране.": "A change in the repository cannot fix this one — the steps are on the screen.",
    "Нужен GitHub: ⚙️ Настройки → 🔌 Подключения → 🐙 GitHub.": "GitHub is needed: ⚙️ Settings → 🔌 Connections → 🐙 GitHub.",
    "Claude уже чинит это — пришлю ссылку на PR, как только он будет готов.": "Claude is already fixing this — I will send the PR link as soon as it is ready.",
    "⚠️ GitHub не ответил — попробуй позже.": "⚠️ GitHub did not answer — try again later.",
    "В репозитории {repo} нет рабочего процесса {workflow} — добавь его (docs/SETUP.md, «🤖 Починить с Claude») и ключ ANTHROPIC_API_KEY в секреты репозитория.": "The repository {repo} has no workflow {workflow} — add it (docs/SETUP.md, «🤖 Fix with Claude») and the key ANTHROPIC_API_KEY to the repository's secrets.",
    "Не знаю, из какого репозитория {label}: у репозитория на GitHub в поле Website должен стоять адрес сайта.": "I do not know which repository {label} comes from: the repository's Website field on GitHub must hold the site's address.",
    "🤖 Claude взялся за {label} в {repo}. Обычно это 5–15 минут; пришлю ссылку на PR — сливать или нет, решаешь ты.": "🤖 Claude took on {label} in {repo}. It usually takes 5–15 minutes; I will send the PR link — whether to merge it is up to you.",
    "GitHub не дал запустить рабочий процесс: токену бота нужно право Actions: write на {repo} (docs/SETUP.md).": "GitHub would not start the workflow: the bot's token needs Actions: write on {repo} (docs/SETUP.md).",
    "Рабочий процесс {workflow} в {repo} не принимает запуск от бота — сверь его с docs/SETUP.md.": "The workflow {workflow} in {repo} does not accept a start from the bot — compare it with docs/SETUP.md.",
    "⚠️ GitHub ответил ошибкой {status} — попробуй позже.": "⚠️ GitHub answered with error {status} — try again later.",
    "🤖 Claude подготовил правку для {label}: {title}. Открыть PR сам я не смог — токену бота нужно право Pull requests: write; правка лежит в ветке, PR открывается по кнопке.": "🤖 Claude prepared a fix for {label}: {title}. I could not open the PR myself — the bot's token needs Pull requests: write; the change is on a branch, the button opens the PR.",
    "⚠️ Не смог спросить GitHub: {why}.": "⚠️ Could not ask GitHub: {why}.",
    "🤖 Claude подготовил правку для {label}: {title}.\nОна ждёт тебя в PR — проверь и слей, если всё верно; после выкладки нажми «🔄 Проверить снова» в «🔎 Поиск и ИИ».": "🤖 Claude prepared a fix for {label}: {title}.\nIt waits for you in a PR — review it and merge if it is right; once it is live, tap «🔄 Check again» in «🔎 Search and AI».",
    "⚠️ Claude не справился с {label} ({title}) — запуск закончился ошибкой. Шаги в «🔎 Поиск и ИИ» остаются в силе.": "⚠️ Claude could not fix {label} ({title}) — the run ended with an error. The steps in «🔎 Search and AI» still hold.",
    "🤖 Claude посмотрел {label} ({title}) и не нашёл, что поменять в репозитории — почему, написано в отчёте запуска. Дальше — шаги в «🔎 Поиск и ИИ».": "🤖 Claude looked at {label} ({title}) and found nothing to change in the repository — the run's report says why. Next — the steps in «🔎 Search and AI».",
    "⚠️ Claude не начал чинить {label}: рабочий процесс в {repo} не запустился.": "⚠️ Claude did not start fixing {label}: the workflow in {repo} did not start.",
    "⚠️ Claude чинит {label} больше часа — дальше не жду. Что с запуском — по ссылке.": "⚠️ Claude has been fixing {label} for over an hour — I stop waiting. The link shows what happened to the run.",
    "🤖 Claude подготовил правку для {label}: {title}. Открыть PR сам я не смог — {why}; правка лежит в ветке, PR открывается по кнопке.": "🤖 Claude prepared a fix for {label}: {title}. I could not open the PR myself — {why}; the change is on a branch, the button opens the PR.",
    "GitHub не отвечает": "GitHub does not answer",
    "GitHub не принял запрос (HTTP {status})": "GitHub did not accept the request (HTTP {status})",
    "⚠️ Не знаю, чем закончилась починка {label} ({title}): GitHub больше часа не говорит мне, что с запуском. Дальше не жду — что вышло, смотри по ссылке.": "⚠️ I do not know how the fix of {label} ({title}) ended: for over an hour GitHub has not told me what became of the run. I stop waiting — the link shows what came of it.",
    "🔗 Запуски на GitHub": "🔗 The runs on GitHub",
    "🔗 Открыть PR": "🔗 Open the PR",
    "🔗 Запуск на GitHub": "🔗 The run on GitHub",
    "🔗 PR #{n}": "🔗 PR #{n}",
    # ── services/outside.py ───────────────────────────────────────────────────────
    "закрыто — смотрел адрес, с которого приходят отчёты": "closed — I looked at the address the reports come from",
    "закрыто, как и должно быть": "closed, as it should be",
    "🟠 {name}: из интернета открыт порт {ports}.\nСервер должен быть закрыт снаружи. Если порт открыт не нарочно — закрой его на сервере или в роутере.":
        "🟠 {name}: port {ports} is open from the internet.\nA server should be closed from outside. If it is not open on purpose, close it on the server or in the router.",
    "👌 Так и должно быть": "👌 As it should be",
    "✅ {name}: порт {ports} из интернета больше не открыт.": "✅ {name}: port {ports} is no longer open from the internet.",
    " Был открыт {duration}.": " It was open for {duration}.",
    " Были открыты: {ports}.": " They were open: {ports}.",
    "адрес домашний, из интернета её не видно": "a home address, not seen from the internet",
    "открыт порт {ports} — а должна быть закрыта": "port {ports} is open — it should be closed",
    "открыто только нужное: {ports}": "only what is needed is open: {ports}",
    "ещё не знаю адреса — узнаю из следующего отчёта": "no address yet — the next report will tell it",
    "выходит в сеть по IPv6 — отсюда такой адрес не проверить": "goes online over IPv6 — such an address cannot be checked from here",
    "у неё один адрес с другой машиной — чьи порты открыты, не различить": "it shares an address with another machine — whose ports are open cannot be told",
    "за неё отвечает сетевое оборудование — порты не различить": "network equipment answers for it — the ports cannot be told apart",
    "отсюда до неё не дойти — не смог проверить": "it cannot be reached from here — could not check",
    " · проверено {date}": " · checked {date}",
    "адрес не определился": "the address did not resolve",
    "адрес мог смениться после последнего отчёта — посмотрю ещё раз сразу после следующего":
        "the address may have changed since the last report — I will look again right after the next one",
    # ── services/billing.py, services/register.py, services/updates.py ────────────
    "списание": "charge",
    "спишется {amount}": "{amount} will be charged",
    "🔕 Не напоминать: {name}": "🔕 Don't remind: {name}",
    "🟠 Скоро спишется само:": "🟠 Soon to be charged by itself:",
    "Ничего делать не нужно. Подписка больше не нужна — отмени её до этого дня.":
        "Nothing to do. If you no longer need the subscription, cancel it before that day.",
    "не знаю": "unknown",
    "{version}, обновился {date}": "{version}, updated {date}",
}

# Russian singular → (English singular, English plural).
PLURALS: dict[str, tuple[str, str]] = {
    "точки": ("node", "nodes"),
    "уязвимость": ("vulnerability", "vulnerabilities"),
    "репозиторий": ("repository", "repositories"),
    "лишняя ветка": ("stray branch", "stray branches"),
    "раз": ("time", "times"),
    "старое сообщение": ("old message", "old messages"),
    "критическая проблема": ("critical problem", "critical problems"),
    "серьёзная проблема": ("serious problem", "serious problems"),
    "изменение": ("change", "changes"),
    "опасное изменение": ("dangerous change", "dangerous changes"),
    "адрес": ("address", "addresses"),
    "замечание": ("remark", "remarks"),
    "ошибка": ("error", "errors"),
    "предупреждение": ("warning", "warnings"),
}
