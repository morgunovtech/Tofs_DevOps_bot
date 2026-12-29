"""What the delivery (botkit.delivery) keeps in this database: the quiet queue
(pending_notifications), the messages Telegram did not take (outbox), the
full texts behind «ℹ️» (alert_details) and a few values (bot_state).

The tables are those of schema 12 as they were: a letter is its text plus
Letter.pack() in reply_markup, which the previous version reads as a plain
keyboard — so a rollback of the bot needs no change of the database. Rows
written by that version (a bare keyboard) are read here the same way.
"""

import json
import sqlite3
from datetime import UTC, datetime
from functools import wraps

from botkit.delivery import OUTBOX_MAX, QUIET_MAX, Letter, StoreRefused, details_tag, surplus
from botkit.notify import Priority

from db import database
from utils.text import parse_sqlite_utc

SHELF = "dg:"       # «ℹ️ N» of a digest: dg:<alert_details id>:<tag>


def _refusable(method):
    @wraps(method)
    async def call(*args):
        try:
            return await method(*args)
        except sqlite3.Error as e:
            raise StoreRefused(str(e)) from e
    return call


def _letter(row: dict) -> Letter:
    known = {"id": row["id"], "at": parse_sqlite_utc(row["created_at"])}
    if "priority" in row:
        known["priority"] = Priority(row["priority"])
    return Letter.unpack(row["text"], row["reply_markup"], **known)


async def _add(table: str, letter: Letter, limit: int) -> int:
    """The row in, the surplus out, in one transaction; how many went out."""
    values = {"text": letter.text, "reply_markup": letter.pack(),
              "created_at": f"{(letter.at or datetime.now(UTC)).astimezone(UTC):%Y-%m-%d %H:%M:%S}"}
    if table == "outbox":
        values["priority"] = letter.priority.value
    async with database._tx() as db:
        await db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})",
                         tuple(values.values()))
        cursor = await db.execute(f"SELECT COUNT(*) FROM {table}")
        if (await cursor.fetchone())[0] <= limit:
            return 0
        cursor = await db.execute(f"SELECT * FROM {table} ORDER BY id")
        over = surplus([_letter(dict(row)) for row in await cursor.fetchall()], limit)
        await db.executemany(f"DELETE FROM {table} WHERE id = ?", [(x.id,) for x in over])
    return len(over)


class Letters:
    """botkit.delivery.Store; a refused statement is StoreRefused."""

    def __init__(self) -> None:
        # A page that Telegram did not take is built again: its lines keep the
        # full texts they have instead of taking new rows every ten minutes.
        self._shelved: dict[int, str] = {}

    def forget(self) -> None:
        """Another database: its row numbers mean other letters."""
        self._shelved.clear()

    @_refusable
    async def quiet_add(self, letter: Letter) -> int:
        return await _add("pending_notifications", letter, QUIET_MAX)

    @_refusable
    async def quiet_peek(self) -> list[Letter]:
        return [_letter(r) for r in await database._all("SELECT * FROM pending_notifications ORDER BY id")]

    @_refusable
    async def shelve(self, letter: Letter) -> str:
        if letter.id not in self._shelved:
            kept = json.dumps({"text": letter.text, "at": letter.at.isoformat() if letter.at else None,
                               "letter": letter.pack()}, ensure_ascii=False)
            self._shelved[letter.id] = f"{SHELF}{await database.save_alert_details(kept)}:{details_tag(kept)}"
        return self._shelved[letter.id]

    async def shelved(self, data: str) -> Letter | None:
        """The letter behind «ℹ️ N»; None when it is not kept any more."""
        row_id, _, tag = data.removeprefix(SHELF).partition(":")
        kept = await database.get_alert_details(int(row_id)) if row_id.isdigit() else None
        if not kept or details_tag(kept) != tag:
            return None         # or the number was given again after a restore
        row = json.loads(kept)
        return Letter.unpack(row["text"], row["letter"], at=datetime.fromisoformat(row["at"]) if row["at"] else None)

    @_refusable
    async def quiet_done(self, letters: list[Letter], opened: set[int]) -> None:
        async with database._tx() as db:
            await db.executemany("DELETE FROM pending_notifications WHERE id = ?", [(x.id,) for x in letters])
        for letter in letters:
            self._shelved.pop(letter.id, None)

    @_refusable
    async def outbox_add(self, letter: Letter) -> int:
        return await _add("outbox", letter, OUTBOX_MAX)

    @_refusable
    async def outbox_peek(self) -> list[Letter]:
        return [_letter(r) for r in await database._all("SELECT * FROM outbox ORDER BY id")]

    @_refusable
    async def outbox_mark(self, letter: Letter) -> None:
        async with database._tx() as db:
            await db.execute("UPDATE outbox SET reply_markup = ? WHERE id = ?", (letter.pack(), letter.id))

    @_refusable
    async def outbox_delete(self, letter_id: int) -> None:
        async with database._tx() as db:
            await db.execute("DELETE FROM outbox WHERE id = ?", (letter_id,))

    @_refusable
    async def details_save(self, text: str) -> int:
        return await database.save_alert_details(text)

    @_refusable
    async def get(self, key: str) -> str | None:
        return await database.get_state(key)

    @_refusable
    async def set(self, key: str, value: str | None) -> None:
        await database.set_state(key, value)
