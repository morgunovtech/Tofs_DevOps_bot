"""A site closed from search on purpose — the owner said so with «🙈 Закрыт
от поиска нарочно» (under the 🔴 alert or on the «🔎 Поиск и ИИ» screen).

A staging copy, a tool that is not ready, a private page: noindex and a
robots.txt ban are the owner's choice there, and a 🔴 that never goes away
teaches the owner to ignore 🔴. With the choice set, the search audit keeps
the block and the advice that only matters for being found in search out
of its findings (they stay in the snapshot as «hidden», for the screen and
for undoing the choice): no alert, no line in the morning report, a plain
note on the card. What still matters is still said: the technical twin
open to search (the closed site leaking out), http without https, the
previews in messengers, the access of AI assistants by signature or by
Cloudflare's setting.

The choice ends by itself when a full audit finds the site open to search
again (monitors.seo_checker → SeoResult.reopened, said once), or by
«↩︎ Сайт должен быть в поиске».

Pure helpers take a finding as a monitors.base.SeoProblem or as its dict
from the snapshot. Light on purpose: monitors.seo_checker imports it, and
the HTML parser's child process imports monitors — no notifier, no
aiogram here (the scheduler sends the one message, tell_search_reopened)."""

from datetime import date

from db.database import get_state, set_state
from utils.clock import day_words, now_local
from utils.i18n import t
from utils.text import esc
from utils.urls import site_label

KEY = "seo_closed:{}"     # bot_state, by site id: the day the owner marked it (YYYY-MM-DD, local)
MARK = "🙈 Закрыт от поиска нарочно"         # the buttons, one label each everywhere
UNMARK = "↩︎ Сайт должен быть в поиске"

# What closes the site: the homepage's noindex (header or meta) and a
# robots.txt ban for Google or Yandex — the audit's only 🔴.
BLOCKS = frozenset({"robots_search", "noindex_header", "noindex_meta"})
# What matters only for being found in search — moot on a closed site. A
# robots.txt that closes the site to every crawler closes it to the AI ones
# too, so «robots_ai» goes with it; a block by signature or Cloudflare's
# «Block AI bots» is a choice of its own and stays.
SEARCH_ONLY = BLOCKS | {
    "robots_ai", "sitemap_missing", "sitemap_foreign", "soft404", "soft404_spa",
    "no_title", "title_len", "no_description", "desc_len", "no_h1", "canonical_bad", "jsonld_invalid",
}


def _code(p) -> str:
    return p.get("code") if isinstance(p, dict) else p.code


def _severity(p) -> str:
    return p.get("severity") if isinstance(p, dict) else p.severity


def is_blocked(problems) -> bool:
    """The audit found the site closed to search engines: a 🔴 block."""
    return any(_code(p) in BLOCKS and _severity(p) == "critical" for p in problems)


def split(problems) -> tuple[list, list]:
    """(kept, hidden): what is still the owner's to act on, and what the
    choice makes moot. The order of each part is kept."""
    kept = [p for p in problems if _code(p) not in SEARCH_ONLY]
    hidden = [p for p in problems if _code(p) in SEARCH_ONLY]
    return kept, hidden


async def since(site_id: int) -> str | None:
    """The day the owner marked the site, None when not marked."""
    return await get_state(KEY.format(site_id))


async def mark(site_id: int) -> None:
    if not await since(site_id):
        await set_state(KEY.format(site_id), now_local().date().isoformat())


async def unmark(site_id: int) -> None:
    await set_state(KEY.format(site_id), None)


def day(value: str | None) -> str:
    """'2026-12-01' → «1 дек»; '' when unknown."""
    try:
        return day_words(date.fromisoformat(value or ""))
    except ValueError:
        return ""


def reopened_text(url: str) -> str:
    """The one message the end of the choice gets: a fact (ℹ️), what it
    means now, what to do if it was not meant."""
    return t("ℹ️ {label} снова открыт для поисковиков: noindex и запрета в robots.txt больше нет.\n"
             "Ты говорил, что сайт закрыт от поиска нарочно; теперь слежу за поиском, как у других сайтов, "
             "и запрет снова будет 🔴.\n"
             "Так и задумано — ничего делать не нужно. Запрет пропал случайно (например, с деплоем) — верни его "
             "и снова нажми «{button}».").format(label=esc(site_label(url)), button=t(MARK))

