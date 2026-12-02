"""Someone else's text cannot redraw the owner's screen: direction overrides
and zero-width marks are removed on the way to Telegram."""

from utils.text import clean, esc

BIDI = "evil.com \u202emoc.elgoog\u202c"


def test_clean_removes_direction_and_format_characters_but_keeps_text():
    assert clean(BIDI) == "evil.com moc.elgoog"
    assert clean("a\u200bb\u200fc\u2066d\u2069e\ufeff") == "abcde"
    assert clean("line one\nline two\tx") == "line one\nline two\tx"      # newline and tab stay
    assert clean("bell\x07 null\x00") == "bell null"
    assert clean(None) == "" and clean(12) == "12"


def test_esc_goes_through_clean():
    out = esc("<b>" + BIDI)
    assert "\u202e" not in out and "\u202c" not in out
    assert out.startswith("&lt;b&gt;evil.com")
