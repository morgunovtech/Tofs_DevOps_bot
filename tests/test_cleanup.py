"""Small promises of the code kept: a follow-up does not edit an alert of a
removed site, the card shows what card_lines returns, a weekly tip can be
switched off and is not offered where it cannot help."""

from types import SimpleNamespace

from conftest import FakeCall

from handlers import sites
from reports import scheduler
from services import notifier, screenshots, sitestatus


async def _no_phrase(url):
    return None                                       # ex.test is not a real page


async def _no_picture(url):
    return None, "tests: no screenshot service"


async def test_a_followup_for_a_removed_site_edits_nothing(bot, db, monkeypatch):
    edits = []

    async def fake_edit(message_id, text, reply_markup=None):
        edits.append(text)
        return True
    monkeypatch.setattr(notifier, "edit", fake_edit)
    sid = await db.activate_or_create_site("https://gone.test")
    await db.deactivate_site(sid)
    await scheduler._followup("https://gone.test", sid, 4242, "🔴 alert", None, 2)
    await scheduler._followup_slow("https://gone.test", sid, 4243, "🟠 slow", None, 3000)
    await scheduler._group_followup(["https://gone.test"], 4244, "🔴 group", None, 2)
    assert edits == []


async def test_a_slow_page_that_is_well_again_during_the_followup_keeps_its_recovery(bot, db, monkeypatch):
    """The recovery was written into the alert while the follow-up was measuring: its old words stay out."""
    edits = []

    async def fake_edit(message_id, text, reply_markup=None):
        edits.append(text)
        return True
    sid = await db.activate_or_create_site("https://slow.test")
    await db.save_incident(sid, "performance", "slow", "warning")

    async def measured(url, manage=True):
        await db.resolve_incident(sid, "performance")
        return SimpleNamespace(ok=True, response_time_ms=100, error=None)
    monkeypatch.setattr(notifier, "edit", fake_edit)
    monkeypatch.setattr(scheduler, "check_availability", measured)
    await scheduler._followup_slow("https://slow.test", sid, 4243, "🟠 slow", None, 3000)
    assert edits == []


async def test_the_card_shows_exactly_what_card_lines_returns(bot, db, monkeypatch):
    monkeypatch.setattr(screenshots, "fetch_screenshot", _no_picture)
    sid = await db.activate_or_create_site("https://ex.test")
    await sitestatus.update(sid, "avail", status="ok", ms=90, error=None)
    await sitestatus.update(sid, "ssl", days_left=5, issuer="LE", not_after=None, error=None)
    call = FakeCall(f"check_site:{sid}")
    await sites.cb_check_single_site(call)
    body = "\n".join(await sites.card_lines(await db.get_site(sid)))
    assert body and body in call.message.texts[-1]

