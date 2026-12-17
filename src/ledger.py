"""Durable one-shot fence. Store only preferences, slots and protected receipts."""

import ctypes
import json
import os
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict

from .preferences import now


class Conflict(Exception):
    pass


def _dpapi(blob, decrypt=False):
    """Current Windows user only, no UI. Never fall back to plaintext."""

    class Blob(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]

    buffer = ctypes.create_string_buffer(blob)
    source = Blob(len(blob), ctypes.addressof(buffer))
    result = Blob()
    crypt = ctypes.windll.crypt32
    call = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    if not call(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))


class Ledger:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.memory = None
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS current_booking (
                    id INTEGER PRIMARY KEY CHECK(id=1),
                    slot TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('unknown','confirmed')),
                    protected BLOB,
                    updated TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS preferences (
                    id INTEGER PRIMARY KEY CHECK(id=1), rule TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY, stamp TEXT NOT NULL, detail TEXT NOT NULL
                );
            """)

    @contextmanager
    def db(self):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            yield db

    def save(self, rule):
        with self.db() as db:
            db.execute(
                "INSERT OR REPLACE INTO preferences VALUES (1,?)",
                (json.dumps(asdict(rule)),),
            )

    def load(self):
        with self.db() as db:
            row = db.execute("SELECT rule FROM preferences WHERE id=1").fetchone()
            return json.loads(row[0]) if row else None

    def event(self, detail):
        with self.db() as db:
            db.execute(
                "INSERT INTO events(stamp,detail) VALUES (?,?)",
                (now().strftime("%m-%d %H:%M:%S"), detail[:220]),
            )
            db.execute(
                "DELETE FROM events WHERE id <= (SELECT MAX(id)-300 FROM events)"
            )

    def history(self):
        with self.db() as db:
            return db.execute(
                "SELECT stamp,detail FROM events ORDER BY id DESC LIMIT 24"
            ).fetchall()

    def reserve(self, slot):
        """Commit BEFORE dispatch. Even a process crash leaves the fence in place."""
        stamp = now().isoformat()
        with self.db() as db:
            try:
                db.execute(
                    "INSERT INTO current_booking VALUES(1,?,'unknown',NULL,?)",
                    (json.dumps(slot.public()), stamp),
                )
            except sqlite3.IntegrityError:
                raise Conflict("存在待核对或已确认的预约，已阻止再次提交。") from None

        return stamp

    def current(self):
        with self.db() as db:
            row = db.execute(
                "SELECT slot,status,protected,updated FROM current_booking WHERE id=1"
            ).fetchone()
        if not row:
            return None
        number = self.memory[1] if self.memory and self.memory[0] == row[3] else None
        if row[2] and os.name == "nt":
            try:
                number = _dpapi(row[2], True).decode("ascii")
            except (OSError, UnicodeError):
                number = None
        return dict(
            slot=json.loads(row[0]),
            status=row[1],
            reference=number,
            saved=bool(row[2]),
            stamp=row[3],
        )

    def confirm(self, number, stamp):
        """A late receipt must never confirm a different attempt."""
        updated = now().isoformat()
        protected = None
        if os.name == "nt":
            try:
                protected = _dpapi(number.encode("ascii"))
            except OSError:
                pass  # Memory only, reported by saved=False.
        with self.db() as db:
            changed = db.execute(
                "UPDATE current_booking SET status='confirmed',protected=?,updated=? "
                "WHERE id=1 AND status='unknown' AND updated=?",
                (protected, updated, stamp),
            )
            if changed.rowcount != 1:
                raise Conflict("没有对应的待确认递交。")
        self.memory = (updated, number)

    def clear(self, stamp):
        with self.db() as db:
            if (
                db.execute(
                    "DELETE FROM current_booking WHERE id=1 AND updated=?", (stamp,)
                ).rowcount
                != 1
            ):
                raise Conflict("记录已变化，请先刷新核对。")
        self.memory = None
