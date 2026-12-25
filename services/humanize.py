"""Human language for everything the bot says about a problem.

Monitors keep short technical strings ("HTTP 502", "Timeout (15s)",
"SSL expires in 5 days"); this module turns them into what a person who
has never heard of DNS needs: what happened, what it means for visitors,
what it usually is, and what to do. Pure functions, unit-tested.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

from utils.geo import region_words
from utils.i18n import fmt_duration, language, plural, t

# ── Levels: the one dictionary behind every icon the bot draws ──────────────
#
#   critical  🔴  act now — rings, bypasses mute and quiet hours
#   warning   🟠  act, but not today — silent, waits out quiet hours and mute
#
# Two more icons are not levels and never open an incident: ⚠️ means «I could
# not measure this» (site unreachable during the audit, RDAP silent) and ℹ️ a
# fact that is not a problem (the domain is an IP address). Facts of normal
# operation carry no icon at all: they live in captions and digests.

LEVEL_ICONS = {"critical": "🔴", "warning": "🟠"}
# The worst first.
RANK = {"🔴": 0, "🟠": 1, "⚠️": 2, "🔧": 3, "⏳": 4, "✅": 5}
UNCHECKED = "⚠️"


def level_icon(severity: str | None) -> str:
    """🔴 for critical, 🟠 for every other problem level."""
    return LEVEL_ICONS.get(severity or "", LEVEL_ICONS["warning"])


def worst_severity(severities) -> str | None:
    """'critical' if any is critical, 'warning' if any is set, else None."""
    found = {s for s in severities if s}
    if "critical" in found:
        return "critical"
    return "warning" if found else None


# ── Short phrases for technical error strings ────────────────────────────────

def fmt_seconds(ms: int | float | None) -> str:
    """«0.12 с» · «1.5 с» · «12 с» — the unit word follows the chat language."""
    if ms is None:
        return "—"
    s = ms / 1000
    number = f"{s:.2f}" if s < 1 else (f"{s:.1f}" if s < 10 else f"{s:.0f}")
    return t("{seconds} с").format(seconds=number)


def speed(ms: int | float | None, region: str | None = None) -> str:
    """«за 0.12 с» · «за 0.8 с из России»: the number, never an adjective —
    «быстро» would be a threshold nobody set. Slow is said only where the
    owner's «медленно» threshold says so (the performance alert)."""
    if ms is None:
        return t("нет данных")
    where = f" {region}" if region else ""
    return t("за {seconds}{where}").format(seconds=fmt_seconds(ms), where=where)


# A phrase before translation: the Russian source string (the lookup key of
# utils.i18n) and its placeholders. The key is what the code reasons about
# («сертификат…», «открывается…»); t() renders it in the chat language.
Phrase = tuple[str, dict]


def _render(phrase: Phrase) -> str:
    key, params = phrase
    return t(key).format(**params) if params else t(key)


def _http_phrase(code: int) -> Phrase:
    if code >= 500:
        return "хостинг отвечает ошибкой {code}", {"code": code}
    if code == 404:
        return "страница не найдена (ошибка 404)", {}
    if code in (401, 403):
        return "доступ закрыт (ошибка {code})", {"code": code}
    if code == 429:
        return "сервер просит подождать (ошибка 429, слишком много запросов)", {}
    return "сервер отверг запрос (ошибка {code})", {"code": code}


def _http(code: int) -> str:
    return _render(_http_phrase(code))


def due_words(days: int) -> str:
    """«сегодня» · «завтра» · «через 5 дн.» — the last days in words, not «через 0 дн.»."""
    return t("сегодня") if days == 0 else t("завтра") if days == 1 else t("через {days} дн.").format(days=days)


def expires_words(what: str, days: int) -> str:
    """«сертификат истекает сегодня» · «… завтра» · «… через 5 дн.»; what — the Russian word."""
    return t("{what} истекает {when}").format(what=t(what), when=due_words(days))


def _expires_phrase(what: str, days: int) -> Phrase:
    return "{what} истекает {when}", {"what": t(what), "when": due_words(days)}


# A string that is an exception's own words (aiohttp, asyncio, the OS):
# never shown as the cause, the grey footer keeps it for the engineer.
_TECHNICAL = re.compile(r"error|errno|exception|failed|disconnected|connection|cannot|timeout|\[|message=", re.I)
_CYRILLIC = re.compile(r"[А-Яа-яЁё]")


def _plain(key: str) -> Callable[[re.Match], Phrase]:
    return lambda m: (key, {})


def _links_phrase(m: re.Match) -> Phrase:
    n = int(m.group(1))
    return "{n} {links}", {"n": n, "links": plural(n, "ссылка не открывается", "ссылки не открываются",
                                                   "ссылок не открываются")}


def _seo_summary_phrase(m: re.Match) -> Phrase:
    n = int(m.group(1))
    return ("{n} {obstacles} в поиске, напр.: {example}",
            {"n": n, "obstacles": plural(n, "помеха", "помехи", "помех"), "example": t(m.group(2))})


def _reach_phrase(m: re.Match) -> Phrase:
    """«не открывается из: ru 0/3, kz 0/1» (monitors.reach) → «не открывается
    из России (0 из 3 точек) и из Казахстана (0 из 1)»."""
    parts = [t("{where} ({opened} из {asked} {points})").format(
        where=region_words(country), opened=opened, asked=asked,
        points=plural(int(asked), "точки", "точек", "точек"))
        for country, opened, asked in re.findall(r"([a-z]{2}) (\d+)/(\d+)", m.group(1))]
    return "не открывается {where}", {"where": t(" и ").join(parts)}


_RULES: list[tuple[re.Pattern, Callable[[re.Match], Phrase]]] = [
    (re.compile(r"^не открывается из: (.+)$"), _reach_phrase),
    # A keyword verdict carries the site's own text («Connection refused» on a
    # PHP error page): with or without «Bad content: » it is never re-read.
    (re.compile(r"^(?:Bad content: )?(на странице|в ответе) (стоп-фраза|нет фразы) «(.*)»$", re.S),
     lambda m: (f"{m.group(1)} {m.group(2)} «{{phrase}}»", {"phrase": m.group(3)})),
    (re.compile(r"^Site down$"), _plain("не открывается")),
    (re.compile(r"^(?:Site down: )?HTTP (\d{3})$"), lambda m: _http_phrase(int(m.group(1)))),
    (re.compile(r"^(?:Site down: )?Timeout \((\d+)s\)$"),
     lambda m: ("не ответил за {seconds} секунд", {"seconds": m.group(1)})),
    (re.compile(r"^Site down: (.+)$", re.S), lambda m: _phrase(m.group(1))),
    # The stop phrase is the site's own text («Connection refused» on a PHP
    # error page) — never re-read it as a network error.
    (re.compile(r"^Bad content: (.+)$", re.S), lambda m: (m.group(1), {})),
    (re.compile(r"^SSL expired (\d+) days ago$"), lambda m: ("сертификат истёк {days} дн. назад", {"days": m.group(1)})),
    (re.compile(r"^SSL expires in (\d+) days!?$"), lambda m: _expires_phrase("сертификат", int(m.group(1)))),
    (re.compile(r"^SSL certificate has expired$"), _plain("сертификат истёк")),
    (re.compile(r"^SSL certificate invalid: (.+)$", re.S),
     lambda m: ("сертификат недействителен: {why}", {"why": m.group(1)})),
    (re.compile(r"^SSL check failed: (.+)$", re.S), _plain("не удалось проверить сертификат")),
    (re.compile(r"^Domain expired (\d+) days ago!?$"), lambda m: ("домен истёк {days} дн. назад", {"days": m.group(1)})),
    (re.compile(r"^Domain expires in (\d+) days!?$"), lambda m: _expires_phrase("домен", int(m.group(1)))),
    (re.compile(r"^Lookup failed: .+$", re.S), _plain("не удалось узнать срок домена")),
    (re.compile(r"^Slow responses: ~(\d+)ms$"),
     lambda m: ("открывается за {seconds}", {"seconds": fmt_seconds(int(m.group(1)))})),
    (re.compile(r"^(\d+) broken (?:internal )?link\(s\)"), _links_phrase),
    (re.compile(r"^5xx( или нет ответа)? на (\d+) из (\d+) проверенных страниц$"),
     lambda m: ("{n} из {total} проверенных страниц отдают ошибку или не отвечают" if m.group(1)
                else "{n} из {total} проверенных страниц отдают ошибку", {"n": m.group(2), "total": m.group(3)})),
    (re.compile(r"^Could not fetch page$"), _plain("страница не загрузилась")),
    # The texts monitors store for search findings (monitors.seo_checker):
    # the level first, the finding's own title after it.
    (re.compile(r"^(\d+) (?:помеха|помехи|помех) в поиске, напр\.: (.+)$", re.S), _seo_summary_phrase),
    (re.compile(r"^закрыт от поиска — (.+)$", re.S), lambda m: ("закрыт от поиска — {why}", {"why": t(m.group(1))})),
    # aiohttp wraps the guard's refusal (utils.net) in «Cannot connect to
    # host …[…]» — it is a policy, not a network error.
    (re.compile(r"адрес во внутренней сети[^\]]*"), lambda m: (m.group(0), {})),
    (re.compile(r"name or service not known|nodename nor servname|does not resolve|"
                r"name resolution|хост не резолвится|Temporary failure in name", re.I),
     _plain("адрес сайта не находится (проблема с DNS)")),
    # aiohttp wraps a bad certificate in «Cannot connect to host …» — the
    # certificate is the cause, so it goes first.
    (re.compile(r"certificate has expired", re.I), _plain("сертификат истёк")),
    (re.compile(r"certificate verify failed|SSL: ", re.I), _plain("сертификат не прошёл проверку")),
    (re.compile(r"timeout", re.I), _plain("не ответил вовремя")),
    # asyncio says «Connect call failed (…)» for every cause; the monitor keeps
    # the errno's words («Connection refused», «No route to host») in the text.
    (re.compile(r"connection refused", re.I), _plain("сервер отказал в соединении")),
    (re.compile(r"no route to host|network is unreachable|host is unreachable", re.I),
     _plain("сервер недоступен: до него нет маршрута")),
    (re.compile(r"connect call failed|cannot connect to host", re.I), _plain("не удалось соединиться с сервером")),
    # The anchor is for the first alternative only: aiohttp's whole message is
    # «Server disconnected», the errno's words come after «[Errno 104] ».
    (re.compile(r"(?:^server disconnected)|connection reset by peer", re.I), _plain("сервер оборвал соединение")),
    (re.compile(r"response payload is not completed", re.I), _plain("ответ оборвался на середине")),
    (re.compile(r"too many redirects", re.I), _plain("адрес перенаправляет по кругу")),
    # aiohttp ClientResponseError / TooManyRedirects: «0, message='', url='…?token=…'»
    (re.compile(r"^\d{1,3}, message="), _plain("сервер ответил ошибкой")),
    (re.compile(r"хост не отвечает на ping"), _plain("не отвечает на ping")),
    (re.compile(r"^адрес записан с ошибкой$"), _plain("адрес записан с ошибкой")),   # monitors.links_checker.MALFORMED
]


def link_reason(status_code: int | None, error: str | None, url: str = "") -> str:
    """Why one link is broken: '404' → 'страница не найдена (ошибка 404)'.
    GitHub answers 404 for a private repository: the owner opens it fine,
    everyone else does not — say that, it is the usual cause."""
    if status_code == 404 and re.match(r"https?://(www\.)?github\.com/[^/]+/[^/]+", url or "", re.I):
        return t("закрытый или удалённый репозиторий (у посетителей ошибка 404)")
    if status_code:
        return _http(status_code)
    return describe_error(error)


def every_minutes(minutes: int) -> str:
    """«каждую минуту», «каждые 5 мин», «каждый час» — how often a site is checked."""
    if minutes <= 1:
        return t("каждую минуту")
    if minutes == 60:
        return t("каждый час")
    return t("каждые {minutes} мин").format(minutes=minutes)


def times_in_a_row(n: int) -> str:
    """«один раз», «дважды подряд», «3 раза подряд»."""
    if n <= 1:
        return t("один раз")
    if n == 2:
        return t("дважды подряд")
    return t("{n} {times} подряд").format(n=n, times=plural(n, "раз", "раза", "раз"))


def _phrase(text: str | None) -> Phrase:
    """Technical error / incident message → the Russian phrase and its
    placeholders. A text that is already human (Russian, from a monitor)
    passes through whole: t() may know it as a key."""
    if not text:
        return "неизвестная ошибка", {}
    text = text.strip()
    for pattern, render in _RULES:
        m = pattern.search(text)
        if m:
            return render(m)
    if not _CYRILLIC.search(text) and _TECHNICAL.search(text):
        return "необычная ошибка соединения", {}     # the raw words stay in the grey footer only
    return text, {}


def describe_error(text: str | None) -> str:
    """Technical error / incident message → short human phrase in the chat
    language (Russian text that is already human passes through unchanged)."""
    return _render(_phrase(text))


def technical(text: str | None) -> str:
    """A monitor's stored verdict for the grey footer: the raw string as it
    is — except that Russian words a monitor wrote («на странице нет фразы
    …») are rendered in English when the chat is English; for a Russian
    chat nothing changes."""
    if not text or language() == "ru" or not _CYRILLIC.search(text):
        return text or ""
    return describe_error(text)


# ── Explanations: meaning, usual cause, steps ────────────────────────────────

@dataclass(frozen=True)
class Explanation:
    key: str
    meaning: str            # what it means for visitors
    cause: str              # what it usually is
    steps: tuple[str, ...]  # what to do


_E = Explanation
EXPLANATIONS: dict[str, Explanation] = {
    "http_5xx": _E("http_5xx",
                   "Посетители видят страницу с ошибкой вместо сайта.",
                   "хостинг отвечает ошибкой сервера — сбой на стороне хостинга, упавший деплой или "
                   "закончившиеся лимиты тарифа",
                   ("Подождать 5 минут: я продолжаю проверять и напишу, как только сайт поднимется.",
                    "Если не поднимется — открыть панель хостинга, посмотреть последний деплой и "
                    "перезапустить или откатить его.",
                    "Если панель тоже не открывается — проверить статус хостинга и написать в его поддержку.")),
    "http_4xx": _E("http_4xx",
                   "Посетители получают «страница не найдена» или «доступ закрыт».",
                   "адрес главной страницы изменился, включена защита паролем, или хостинг закрыл сайт",
                   ("Открыть сайт в браузере и посмотреть, что показывается.",
                    "Если сайт намеренно закрыт паролем — в настройках сайта в боте разрешить этот код ответа.",
                    "Если адрес изменился — обновить адрес сайта в боте.")),
    "timeout": _E("timeout",
                  "Сайт грузится так долго, что браузеры и посетители не дожидаются.",
                  "сервер перегружен, завис или отвечает из-за границы очень медленно",
                  ("Подождать 5 минут — часто это проходит само.",
                   "Если нет — перезапустить приложение в панели хостинга.",
                   "Если повторяется каждый день — тариф или сервер не тянут нагрузку.")),
    "dns": _E("dns",
              "Браузер вообще не находит сайт по адресу — как будто его нет.",
              "истёк домен, сломались DNS-записи или домен переехал",
              ("Проверить в панели регистратора, что домен оплачен и не истёк.",
               "Проверить DNS-записи у регистратора или в Cloudflare: должна быть запись A или CNAME на хостинг.",
               "Если ты недавно менял хостинг — DNS-изменения доходят до часа.")),
    "refused": _E("refused",
                  "Сервер не принимает соединения.",
                  "сервер работает, но на нём ничего не запущено на нужном порту — упало приложение или веб-сервер",
                  ("Перезапустить приложение или контейнер в панели хостинга.",
                   "Посмотреть логи: обычно причина видна в последних строках.")),
    "connect": _E("connect",
                  "До сервера не достучаться.",
                  "сервер выключен, перезагружается или закрыт файрволом",
                  ("Проверить в панели хостинга, что сервер запущен.",
                   "Если только что был деплой — подождать пару минут.")),
    "ssl_expiring": _E("ssl_expiring",
                       "Пока всё работает. Если сертификат не продлится, браузеры покажут посетителям "
                       "красное предупреждение «соединение не защищено», и большинство уйдёт.",
                       "обычно сертификат продлевается сам за 2–4 недели до срока; раз этого не случилось, "
                       "автопродление сломалось или отключено",
                       ("Открыть панель хостинга или Cloudflare → SSL/TLS и проверить, включено ли автопродление.",
                        "Если сайт на своём сервере — проверить, что работает certbot (systemctl status certbot.timer).",
                        "Я напишу снова за 7, 3 и 1 день до срока.")),
    "ssl_expired": _E("ssl_expired",
                      "Посетители видят красное предупреждение «соединение не защищено» и не могут зайти.",
                      "сертификат не продлился в срок",
                      ("Продлить или перевыпустить сертификат в панели хостинга или Cloudflare → SSL/TLS.",
                       "На своём сервере: certbot renew, затем перезапуск веб-сервера.")),
    "ssl_invalid": _E("ssl_invalid",
                      "Посетители видят красное предупреждение «соединение не защищено».",
                      "сертификат выдан на другой адрес, повреждён или сайт переехал, а сертификат нет",
                      ("Проверить в панели хостинга, на какой адрес выдан сертификат.",
                       "Перевыпустить сертификат для этого адреса.")),
    "domain_expiring": _E("domain_expiring",
                          "Пока всё работает. После истечения сайт и почта на домене перестанут работать, "
                          "а через несколько недель домен смогут купить другие.",
                          "не продлён домен — письмо регистратора ушло в спам или отвязалась карта",
                          ("Продлить домен в панели регистратора (обычно на год, это 5–15 минут).",
                           "Включить там автопродление, чтобы это не повторилось.")),
    "domain_expired": _E("domain_expired",
                         "Сайт и почта на домене не работают.",
                         "домен не продлён в срок",
                         ("Срочно продлить домен у регистратора: обычно есть льготный период 30 дней, "
                          "пока домен ещё можно вернуть.",)),
    "keyword_missing": _E("keyword_missing",
                          "Сайт отвечает, но показывает не то: обычно пустую страницу или ошибку приложения.",
                          "упал бэкенд при живом веб-сервере, деплой выкатил пустую версию, или на страницу "
                          "поставили заглушку",
                          ("Открыть сайт в браузере и посмотреть, что показывается.",
                           "Если страница пустая — откатить последний деплой.",
                           "Если фразу изменили специально — обновить её в настройках сайта в боте.")),
    "stop_phrase": _E("stop_phrase",
                      "Сайт отвечает, но посетители видят текст ошибки.",
                      "приложение или база данных упали, а страница с ошибкой всё равно отдаётся",
                      ("Открыть сайт и прочитать ошибку.",
                       "Перезапустить приложение или базу в панели хостинга, откатить деплой.")),
    "slow": _E("slow",
               "Сайт открывается, но посетители ждут по несколько секунд, часть уходит.",
               "перегружен хостинг, тяжёлая страница или проблемы на пути к серверу",
               ("Подождать: часто это временная нагрузка.",
                "Если продолжится — посмотреть нагрузку в панели хостинга или написать в поддержку.",
                "Если так всегда — поставить сайт за Cloudflare или перейти на тариф побольше.")),
    "links": _E("links",
                "Посетитель нажмёт — и упрётся в ошибку. Неважно, ведёт ссылка на твой сайт или на чужой: "
                "чинить её на твоей странице.",
                "страницу переименовали или удалили, чужой сайт закрылся или репозиторий стал закрытым",
                ("Открыть перечисленные ссылки и исправить их или убрать.",
                 "Если страница пропала насовсем — дать копию из web.archive.org.",
                 "Если свои страницы переехали — настроить редирект со старого адреса на новый.")),
    "deep": _E("deep",
               "Главная работает, но часть страниц отдаёт ошибку.",
               "сломан раздел сайта, база данных или один из сервисов",
               ("Открыть перечисленные страницы в браузере.",
                "Посмотреть логи хостинга за последний час.",
                "Откатить последний деплой, если ошибки появились после него.")),
    "reach": _E("reach",
                "У меня сайт открывается, а с серверов в этой стране — нет: посетители оттуда, скорее всего, "
                "видят ошибку или бесконечную загрузку.",
                "адрес сайта, его хостинга или CDN в этой стране недоступен — блокировка, сбой маршрута у "
                "хостинга или защита, которая не пускает запросы оттуда",
                ("Попросить кого-нибудь в этой стране открыть сайт с домашнего и с мобильного интернета: мои "
                 "точки проверки стоят в дата-центрах.",
                 "Проверить, нет ли домена или IP-адреса хостинга в реестре блокировок этой страны.",
                 "Если закрыт адрес хостинга или CDN, а не сам сайт, — сменить IP-адрес, хостинг или CDN.",
                 "Если на сайте стоит защита от ботов или фильтр по странам — посмотреть в её журнале, не она "
                 "ли отказывает.")),
    "seo_critical": _E("seo_critical",
                       "Сайт исчезает из Google и Яндекса: страницы перестанут находиться в поиске.",
                       "в код попал запрет индексации (noindex) или robots.txt закрыл сайт от поисковиков — "
                       "обычно из-за настроек тестовой версии, ушедших в прод",
                       ("Убрать <meta name=\"robots\" content=\"noindex\"> и заголовок X-Robots-Tag со страниц.",
                        "Проверить robots.txt: не должно быть Disallow: / для Googlebot и YandexBot.",
                        "После исправления переиндексация занимает от нескольких дней.")),
    "seo_warning": _E("seo_warning",
                      "Поисковикам ничего не мешает, но часть страниц они поймут хуже, чем могли бы, "
                      "а ИИ-ассистентам может быть нечего показать.",
                      "недочёты разметки и настроек, которые накопились незаметно",
                      ("Открыть «🔎 Поиск и ИИ» в боте: у каждого пункта кнопка «что делать» с шагами "
                       "под твой хостинг.",)),
    "dns_change": _E("dns_change",
                     "Пока ничего не сломалось, но адрес сайта в DNS изменился.",
                     "ты или кто-то с доступом поменял DNS: переезд хостинга, настройка почты, или чужие руки",
                     ("Если это ты менял — ничего делать не нужно, я запомнил новое значение.",
                      "Если нет — зайти в панель регистратора или Cloudflare и проверить, кто и что менял.")),
    "addr_gone": _E("addr_gone",
                    "Запись, по которой браузеры находят сайт, пропала из DNS. Если она не вернётся, сайт "
                    "перестанет открываться.",
                    "запись удалили при правке DNS, домен переехал к другому DNS-провайдеру или истёк",
                    ("Открыть DNS у регистратора или в Cloudflare и вернуть запись A или CNAME на хостинг.",
                     "Доступность сайта я проверяю отдельно: если он перестанет открываться — сразу напишу.")),
    "ns_change": _E("ns_change",
                    "Сменились серверы, которые управляют всем доменом. Так выглядит угон домена или "
                    "переезд к другому DNS-провайдеру.",
                    "перенос домена к другому провайдеру или взлом аккаунта регистратора",
                    ("Если это не ты — срочно зайти в аккаунт регистратора, сменить пароль и вернуть NS-серверы.",
                     "Включить двухфакторную защиту у регистратора.")),
    "mx_change": _E("mx_change",
                    "Письма на домен теперь принимает другой сервер.",
                    "ты перешёл на другой почтовый сервис — или кто-то с доступом к DNS перенаправил почту",
                    ("Если это ты — ничего делать не нужно, я запомнил новое значение.",
                     "Если нет — срочно вернуть записи MX в DNS и сменить пароль там, где правят DNS: "
                     "иначе твою почту читает чужой сервер.")),
    "mx_gone": _E("mx_gone",
                  "Письма на домен больше не доходят: у него не осталось почтовых серверов.",
                  "записи MX удалили — случайно при правке DNS или при переезде",
                  ("Если почта на домене больше не нужна — ничего делать не нужно.",
                   "Если нужна — вернуть записи MX в DNS: точные значения есть в настройках почтового сервиса.")),
    "mail_down": _E("mail_down",
                    "Письма на твой домен сейчас не доходят: серверы отправителей будут пробовать ещё несколько "
                    "дней, потом вернут письмо с ошибкой.",
                    "сбой у почтового сервиса или сломались записи MX в DNS",
                    ("Открыть страницу статуса почтового сервиса: если сбой у них — ждать, я напишу, когда "
                     "почта заработает.",
                     "Если у них всё в порядке — проверить записи MX в DNS: они должны вести на твой почтовый "
                     "сервис.",
                     "Письма, отправленные во время сбоя, обычно доходят сами, когда почта поднимется.")),
    "mail_auth": _E("mail_auth",
                    "Почта работает, но письма с твоего домена могут попадать в спам, а подделать твой адрес "
                    "проще.",
                    "запись SPF, DKIM или DMARC в DNS отсутствует или с ошибкой — часто остаётся после смены "
                    "почтового сервиса",
                    ("Открыть «✉️ Почта» в боте: там готовые записи, которые нужно вставить в DNS.",
                     "Изменения в DNS доходят за 5–30 минут — потом нажать «🔄 Проверить снова».")),
    "exposed": _E("exposed",
                  "Любой может скачать служебные файлы сайта: код со всей историей или пароли и ключи.",
                  "хостинг публикует весь репозиторий, а не только папку сборки, или файл с настройками попал "
                  "в публикуемую папку",
                  ("Убрать .git и .env из того, что публикует хостинг: публиковаться должна папка сборки "
                   "(dist, build или public).",
                   "Сменить все пароли и ключи, которые были в этих файлах: считать, что их уже забрали.",
                   "Нажать «🔄 Проверить снова» на карточке сайта.")),
    "security": _E("security",
                   "Сайт работает, но посетителей он защищает хуже, чем мог бы: соединение можно перехватить или "
                   "встроить сайт в чужую страницу.",
                   "по умолчанию хостинги не включают перенаправление на https и защитные заголовки — их "
                   "добавляют руками",
                   ("Открыть «🛡 Безопасность» в боте: там готовый текст под твой хостинг.",
                    "После выкладки нажать «🔄 Проверить снова».")),
    "visitors": _E("visitors",
                   "Часть посетителей уходит, не дождавшись, а Google опускает медленные сайты в поиске.",
                   "тяжёлые картинки и шрифты, много скриптов (счётчики, чаты, виджеты) или медленный сервер",
                   ("Открыть PageSpeed Insights (кнопка ниже) — там видно, что именно тормозит.",
                    "Сжать картинки (WebP или AVIF) и задать им размеры — заодно перестанет прыгать вёрстка.",
                    "Убрать скрипты, без которых можно обойтись.")),
    "heartbeat": _E("heartbeat",
                    "Бот или задача по расписанию вовремя не вышли на связь.",
                    "крон не запустился, скрипт упал или сервер задачи выключен",
                    ("Проверить на сервере, запускается ли задача, и посмотреть её лог.",
                     "Запустить задачу вручную и убедиться, что она дошла до конца.")),
    "machine_silent": _E("machine_silent",
                         "Машина не выходит на связь: что с ней сейчас, я не знаю.",
                         "там, где она стоит, нет света или интернета, либо она выключена или зависла",
                         ("Проверить, есть ли там, где она стоит, свет и интернет: без них она молчит, даже если "
                          "с ней всё хорошо, и вернётся сама.",
                          "Свет и интернет есть — проверить, включена ли она, и зайти на неё.")),
    "disk": _E("disk",
               "Скоро закончится место на сервере бота: перестанут писаться логи и база.",
               "накопились логи, старые docker-образы или бэкапы",
               ("Посмотреть, что занимает место: docker system df и du -sh /var/lib/docker /var/log.",
                "Безопасно удалить висячие образы и кэш сборки: docker image prune и docker builder prune. "
                "Остановленные контейнеры удалять только свои.")),
    "container": _E("container",
                    "Один из сервисов на сервере бота не работает.",
                    "контейнер упал и не смог перезапуститься",
                    ("Посмотреть логи контейнера: docker logs <имя>.",
                     "Перезапустить руками: docker restart <имя>.")),
    "unknown": _E("unknown",
                  "Сайт недоступен для посетителей.",
                  "необычная ошибка, которую я не смог распознать",
                  ("Открыть сайт в браузере и посмотреть, что показывается.",
                   "Проверить панель хостинга.")),
}


def classify(check_type: str, message: str | None) -> str:
    """Explanation key for an incident / alert."""
    msg = (message or "").lower()
    if check_type == "availability":
        if "стоп-фраза" in msg:
            return "stop_phrase"
        if "нет фразы" in msg:
            return "keyword_missing"
        m = re.search(r"http (\d{3})", msg)
        if m:
            return "http_5xx" if int(m.group(1)) >= 500 else "http_4xx"
        if "timeout" in msg or "не ответил" in msg:
            return "timeout"
        if any(s in msg for s in ("name or service", "nodename", "resolve", "name resolution", "dns")):
            return "dns"
        if "certificate" in msg or "ssl: " in msg:
            return "ssl_expired" if "expired" in msg else "ssl_invalid"
        if "refused" in msg or "отказал" in msg:
            return "refused"
        if "connect" in msg or "соедин" in msg:
            return "connect"
        return "unknown"
    if check_type == "ssl":
        if "expired" in msg or "истёк" in msg:
            return "ssl_expired"
        if "invalid" in msg or "недействит" in msg:
            return "ssl_invalid"
        return "ssl_expiring"
    if check_type == "domain":
        return "domain_expired" if ("expired" in msg or "истёк" in msg) else "domain_expiring"
    if check_type == "seo":
        # The incident text says which level it is: «закрыт от поиска — …»
        # for noindex/robots, «N помех в поиске, напр.: …» for the rest.
        return "seo_critical" if "закрыт от поиска" in msg else "seo_warning"
    return {"performance": "slow", "links": "links", "deep": "deep", "mail": "mail_down",
            "mail_auth": "mail_auth", "exposed": "exposed", "security": "security", "reach": "reach",
            "visitors": "visitors"}.get(check_type, "unknown")


def explanation(key: str) -> Explanation:
    """EXPLANATIONS[key] in the chat language (the dictionary itself is Russian)."""
    e = EXPLANATIONS[key]
    return Explanation(e.key, t(e.meaning), t(e.cause), tuple(t(s) for s in e.steps))


def explain(check_type: str, message: str | None) -> Explanation:
    return explanation(classify(check_type, message))


def steps_block(expl: Explanation) -> str:
    return t("Что делать:") + "\n" + "\n".join(f"• {s}" for s in expl.steps)


class Brief(str):
    """A 🟠 alert (~/BOT_PRINCIPLES.md §3): the string is the full form —
    headline, what it means, what it usually is, what to do, the technical
    line — and .short is what the message shows: the headline and what to
    do. services.notifier sends .short and keeps the full form behind
    «ℹ️ Подробнее»; anywhere else it reads as the full text."""

    short: str

    def __new__(cls, full: str, short: str):
        obj = super().__new__(cls, full)
        obj.short = short
        return obj


# ── Uptime in minutes, not percent ───────────────────────────────────────────

def downtime(stats: dict) -> str:
    """'без сбоев' · 'недоступен ≈12 мин' — from the measured time
    (db.database uptime dicts: total_checks, down_min)."""
    if not stats.get("total_checks"):
        return t("нет данных")
    down = stats.get("down_min") or 0
    if not down:
        return t("без сбоев")
    return t("недоступен ≈{duration}").format(duration=fmt_duration(max(1, down)))


def incident_headline(check_type: str, message: str | None, label: str, page: bool = True) -> str:
    """'example.com не открывается: хостинг отвечает ошибкой 502'. page=False
    (an API check, tcp://, ping://) says «не отвечает»; a phrase verdict says
    «показывает не то» — the site opened the whole time. The branches look
    at the Russian key, the words come out in the chat language."""
    key, _ = phrase = _phrase(message)
    what = _render(phrase)
    if check_type == "availability":
        if (message or "").startswith("Bad content: "):
            return t("{label} показывает не то: {what}").format(label=label, what=what)
        if key.startswith("сертификат") or key.startswith("{what} истекает"):
            return f"{label}: {what}"
        return (t("{label} не открывается: {what}") if page else t("{label} не отвечает: {what}")).format(label=label, what=what)
    if check_type == "performance":
        return f"{label} {what}" if key.startswith("открывается") else t("{label} медленно отвечает").format(label=label)
    if check_type in ("ssl", "domain", "links", "deep"):
        return f"{label}: {what}"
    if check_type == "reach":
        return f"{label} {what}"
    if check_type == "seo":
        # «2 помехи в поиске, напр.: Нет карты сайта» → «нет карты сайта и ещё
        # 1 помеха»: what is wrong first, the count after, no «напр.».
        m = _SEO_SUMMARY.match((message or "").strip())
        if m:
            rest = int(m.group(1)) - 1
            more = (t(" и ещё {n} {obstacles}").format(n=rest, obstacles=plural(rest, "помеха", "помехи", "помех"))
                    if rest > 0 else "")
            return f"{label}: {lower_first(t(m.group(2)))}{more}"
        return f"{label}: {what}"
    return f"{label}: {what}"


_SEO_SUMMARY = re.compile(r"^(\d+) \S+ в поиске, напр\.: (.+)$", re.S)


def lower_first(text: str) -> str:
    """«Нет карты сайта» → «нет карты сайта»; «JSON-LD …» stays as is."""
    return text[0].lower() + text[1:] if len(text) > 1 and not text[1].isupper() else text


# ── Registrar panels (from RDAP registrar names) ─────────────────────────────

_REGISTRARS: list[tuple[str, str]] = [
    ("cloudflare", "https://dash.cloudflare.com/?to=/:account/domains"),
    ("namecheap", "https://ap.www.namecheap.com/domains/list/"),
    ("godaddy", "https://dcc.godaddy.com/control/portfolio"),
    ("regru", "https://www.reg.ru/user/domains"), ("reg.ru", "https://www.reg.ru/user/domains"),
    ("ru-center", "https://www.nic.ru/manager/"), ("nic.ru", "https://www.nic.ru/manager/"),
    ("timeweb", "https://timeweb.cloud/my/domains"),
    ("beget", "https://cp.beget.com/domains"),
    ("gandi", "https://admin.gandi.net/domain"),
    ("ovh", "https://www.ovh.com/manager/"),
    ("hostinger", "https://hpanel.hostinger.com/domains"),
    ("name.com", "https://www.name.com/account/domain"),
    ("porkbun", "https://porkbun.com/account/domainsSpeedy"),
    ("ionos", "https://my.ionos.com/domains"),
    ("squarespace", "https://account.squarespace.com/domains"),
    ("tucows", "https://www.hover.com/domains"), ("hover", "https://www.hover.com/domains"),
    ("dynadot", "https://www.dynadot.com/domain/manage"),
    ("google", "https://domains.squarespace.com/"),
]


def registrar_url(registrar: str | None) -> str | None:
    """Panel link for a registrar name as RDAP/WHOIS reports it."""
    name = (registrar or "").lower()
    if not name or name == "unknown":
        return None
    for needle, url in _REGISTRARS:
        if needle in name:
            return url
    return None
