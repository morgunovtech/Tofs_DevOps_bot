"""The chat language.

Russian is the source language: every user-facing string in the code is
written in Russian and is the lookup key of its English translation in
locales/en/. The mechanism is botkit.i18n — t(), plural(), fmt_duration(),
set_language() (BOT_LANG, «ru» by default); this module tells it where
English lives. A string without an English entry falls back to Russian —
tests/test_i18n.py renders every screen, alert and report in English and
fails on the first Cyrillic letter, so a key that drifted from its entry is
caught.

Module-level constants (button labels, the help text) stay Russian and are
translated where they are shown: t() runs at render time, after config.py
called set_language(). Usage: t("Сохранено"); t("Сайт {label} лёг").format(
label=…) — the placeholders are part of the key; for counts,
plural(n, "сайт", "сайта", "сайтов") — the English forms are looked up by
the Russian singular; fmt_duration() picks the unit words by language.

What visitors see — the status page, its badges and the widget — has its
own STATUS_PAGE_LANG and never goes through here.
"""

from botkit import i18n as _kit
from botkit.i18n import fmt_duration, language, plural, t

from utils import text as _text

LANGUAGES = ("ru", "en")


def _english() -> tuple[dict[str, str], dict[str, tuple[str, str]]]:
    from locales.en import PLURALS, STRINGS  # noqa: PLC0415 — only when English is on

    return STRINGS, PLURALS


_kit.register("en", _english)


def set_language(lang: str) -> None:
    _kit.set_language(lang)
    # utils.text cannot import this module (it is imported by it): the one
    # string it shows, the mark of a clipped message, is set from here.
    _text.CLIP_SUFFIX = "\n" + t(_text.CLIPPED)


__all__ = ["LANGUAGES", "fmt_duration", "language", "plural", "set_language", "t"]
