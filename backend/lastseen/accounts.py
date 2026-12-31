"""Who may sign in to a hosted lastseen, and to which home (spec 065, ADR-0037).

One SQLite file beside the homes. It never holds a password, a session or an invitation: only what they hash to. There's no sign-up: an
account begins with an invitation, from whoever runs the server (a new home) or from a home's owner (someone who lives there too).
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from .errors import DomainError
from .worldrepo import SAFE_BY

DAY = 24 * 3600
SESSION_IDLE, SESSION_LONGEST = 30 * DAY, 180 * DAY
INVITE_SECONDS = 7 * DAY
PASSWORD_LEAST, PASSWORD_MOST = 10, 200
MAX_PEOPLE, MAX_INVITES, MAX_SESSIONS = 20, 20, 30
LOGIN = re.compile(r"[a-z0-9][a-z0-9._@+-]{1,79}")

WRONG = "That name and password don't go together."
BAD_INVITE = "That invitation doesn't work. It may be mistyped, used or over 7 days old. Ask for a new one."

SCHEMA = """
CREATE TABLE IF NOT EXISTS homes (id TEXT PRIMARY KEY, made_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS accounts (
  id TEXT PRIMARY KEY, login TEXT NOT NULL UNIQUE, name TEXT NOT NULL, password TEXT NOT NULL, home TEXT NOT NULL REFERENCES homes(id),
  owner INTEGER NOT NULL, made_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
  hash TEXT PRIMARY KEY, account TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, made_at REAL NOT NULL, used_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS invites (
  hash TEXT PRIMARY KEY, home TEXT REFERENCES homes(id), owner INTEGER NOT NULL, ends_at REAL NOT NULL);
"""

# About 64 MB and a tenth of a second for each guess. At most two at once, so that a flood of sign-ins can't take all the memory.
_N, _R, _P = 2 ** 16, 8, 1
_hashing = threading.BoundedSemaphore(2)


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    with _hashing:
        return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, maxmem=256 * n * r, dklen=32)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${_scrypt(password, salt, _N, _R, _P).hex()}"


def check_password(password: str, kept: str) -> bool:
    _, n, r, p, salt, want = kept.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p)).hex(), want)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _tidy_login(login: str) -> str:
    out = login.strip().lower()
    if not LOGIN.fullmatch(out):
        raise DomainError(422, "validation_error", "A sign-in name is 2 to 80 letters, digits and . _ - @ +, like sam or sam@example.com.", field="login")
    return out


def _good_password(password: str, login: str) -> str:
    if not PASSWORD_LEAST <= len(password) <= PASSWORD_MOST:
        raise DomainError(422, "validation_error", f"Take a password of at least {PASSWORD_LEAST} characters. A few words in a row are easy to remember.",
                          field="password")
    if login in password.lower() and len(password) < len(login) + 6 or len(set(password)) < 5:
        raise DomainError(422, "validation_error", "That password is too easy to guess.", field="password")
    return password


class Accounts:
    def __init__(self, folder: Path, clock: Callable[[], float] = time.time):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.clock = clock
        self._lock = threading.RLock()
        path = folder / "accounts.db"
        path.touch(mode=0o600)
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=10)
        self._db.row_factory = sqlite3.Row
        self._db.executescript("PRAGMA journal_mode = WAL; PRAGMA synchronous = FULL; PRAGMA foreign_keys = ON;" + SCHEMA)
        self._nobody = hash_password(secrets.token_hex(16))           # so that a name nobody has takes as long as a wrong password

    def close(self) -> None:
        with self._lock:
            self._db.close()

    @contextmanager
    def _writing(self) -> Iterator[sqlite3.Connection]:
        """All of it or nothing, and nobody else in between: the command line may be making an invitation just now."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield self._db
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")

    def _one(self, sql: str, *args) -> dict | None:
        with self._lock:
            row = self._db.execute(sql, args).fetchone()
            return dict(row) if row else None

    def _all(self, sql: str, *args) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, args)]

    # ── homes and invitations ───────────────────────────────────────────────
    def homes(self) -> list[dict]:
        return [h | {"people": self.people(h["id"])} for h in self._all("SELECT id, made_at FROM homes ORDER BY made_at, id")]

    def add_home(self, home: str) -> None:
        with self._writing() as db:
            db.execute("INSERT INTO homes VALUES (?, ?)", (home, self.clock()))

    def has_home(self, home: str) -> bool:
        return self._one("SELECT id FROM homes WHERE id = ?", home) is not None

    def invite(self, home: str | None = None, owner: bool = False) -> str:
        """A code for one person. Without a home it makes one, and they own it."""
        if home is not None and not self.has_home(home):
            raise DomainError(404, "not_found", f"No home called {home}.")
        code = secrets.token_urlsafe(18)
        with self._writing() as db:
            db.execute("DELETE FROM invites WHERE ends_at < ?", (self.clock(),))
            if home and db.execute("SELECT count(*) FROM invites WHERE home = ?", (home,)).fetchone()[0] >= MAX_INVITES:
                raise DomainError(409, "too_many_invites", f"{MAX_INVITES} invitations are still open. Wait until one is used or a week old.")
            db.execute("INSERT INTO invites VALUES (?, ?, ?, ?)", (_hash(code), home, int(owner or home is None), self.clock() + INVITE_SECONDS))
        return code

    def join(self, code: str, login: str, name: str, password: str) -> tuple[dict, str]:
        """An account and its first session. The invitation is only used up when all of it worked."""
        bad = DomainError(403, "bad_invite", BAD_INVITE)
        if not self._one("SELECT hash FROM invites WHERE hash = ? AND ends_at >= ?", _hash(code.strip()), self.clock()):
            raise bad
        login = _tidy_login(login)
        kept = hash_password(_good_password(password, login))
        with self._writing() as db:
            row = db.execute("DELETE FROM invites WHERE hash = ? AND ends_at >= ? RETURNING home, owner", (_hash(code.strip()), self.clock())).fetchone()
            if row is None:
                raise bad                                             # someone was faster with the same one
            if db.execute("SELECT 1 FROM accounts WHERE login = ?", (login,)).fetchone():
                raise DomainError(409, "login_taken", "Someone has that sign-in name already. Take another.", field="login")
            home = row["home"]
            if home is None:
                home = "h" + secrets.token_hex(8)
                db.execute("INSERT INTO homes VALUES (?, ?)", (home, self.clock()))
            others = [r["name"] for r in db.execute("SELECT name FROM accounts WHERE home = ?", (home,))]
            if len(others) >= MAX_PEOPLE:
                raise DomainError(409, "too_many_people", f"{MAX_PEOPLE} people are in this home already.")
            account = "a" + secrets.token_hex(8)
            db.execute("INSERT INTO accounts VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (account, login, _own_name(name, others), kept, home, row["owner"], self.clock()))
            token = self._begin(db, account)
        return self.account(account), token

    # ── signing in ──────────────────────────────────────────────────────────
    def account(self, account: str) -> dict | None:
        row = self._one("SELECT id, login, name, home, owner FROM accounts WHERE id = ?", account)
        return row and row | {"owner": bool(row["owner"])}

    def _begin(self, db: sqlite3.Connection, account: str) -> str:
        token, now = secrets.token_urlsafe(32), self.clock()
        db.execute("DELETE FROM sessions WHERE used_at < ? OR made_at < ?", (now - SESSION_IDLE, now - SESSION_LONGEST))
        db.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)", (_hash(token), account, now, now))
        db.execute("DELETE FROM sessions WHERE account = ? AND hash NOT IN (SELECT hash FROM sessions WHERE account = ? "
                   "ORDER BY made_at DESC, rowid DESC LIMIT ?)", (account, account, MAX_SESSIONS))
        return token

    def sign_in(self, login: str, password: str) -> tuple[dict, str]:
        row = self._one("SELECT id, password FROM accounts WHERE login = ?", login.strip().lower())
        ok = len(password) <= PASSWORD_MOST and check_password(password, row["password"] if row else self._nobody)
        if not ok or row is None:
            raise DomainError(403, "wrong_password", WRONG)
        with self._writing() as db:
            # A password that was changed while this one was being checked doesn't open anything any more.
            if not db.execute("SELECT 1 FROM accounts WHERE id = ? AND password = ?", (row["id"], row["password"])).fetchone():
                raise DomainError(403, "wrong_password", WRONG)
            token = self._begin(db, row["id"])
        return self.account(row["id"]), token

    def who(self, token: str | None) -> dict | None:
        """The account a session belongs to."""
        if not token or len(token) > 100:
            return None
        now = self.clock()
        row = self._one("SELECT account, used_at FROM sessions WHERE hash = ? AND used_at >= ? AND made_at >= ?",
                        _hash(token), now - SESSION_IDLE, now - SESSION_LONGEST)
        if row is None:
            return None
        if now - row["used_at"] > DAY:
            with self._writing() as db:
                db.execute("UPDATE sessions SET used_at = ? WHERE hash = ?", (now, _hash(token)))
        return self.account(row["account"])

    def sign_out(self, token: str | None) -> None:
        with self._writing() as db:
            db.execute("DELETE FROM sessions WHERE hash = ?", (_hash(token or ""),))

    def set_password(self, account: str, password: str, keep: str | None = None) -> None:
        """Everyone signed in as them has to sign in again, except the session `keep`."""
        login = self.account(account)["login"]
        kept = hash_password(_good_password(password, login))
        with self._writing() as db:
            db.execute("UPDATE accounts SET password = ? WHERE id = ?", (kept, account))
            db.execute("DELETE FROM sessions WHERE account = ? AND hash != ?", (account, _hash(keep or "")))

    def change_password(self, account: str, old: str, new: str, keep: str | None) -> None:
        row = self._one("SELECT password FROM accounts WHERE id = ?", account)
        if len(old) > PASSWORD_MOST or not check_password(old, row["password"]):
            raise DomainError(403, "wrong_password", "That isn't your password now.", field="old")
        self.set_password(account, new, keep)

    def by_login(self, login: str) -> dict | None:
        row = self._one("SELECT id FROM accounts WHERE login = ?", login.strip().lower())
        return row and self.account(row["id"])

    # ── the people in a home ────────────────────────────────────────────────
    def people(self, home: str) -> list[dict]:
        return [r | {"owner": bool(r["owner"])} for r in self._all("SELECT id, login, name, owner FROM accounts WHERE home = ? ORDER BY made_at, id", home)]

    def remove(self, home: str, account: str) -> None:
        with self._writing() as db:
            if not db.execute("DELETE FROM accounts WHERE id = ? AND home = ? AND owner = 0", (account, home)).rowcount:
                raise DomainError(404, "not_found", "Nobody like that can be removed here.")


def _own_name(name: str, others: list[str]) -> str:
    """The name signs what they change, so it's one that git's trailers can hold, and no two in a home share one."""
    base = " ".join("".join(c if SAFE_BY.fullmatch(c) else " " for c in name).split())[:40].strip() or "Someone"
    taken, n, out = {o.casefold() for o in others}, 2, base
    while out.casefold() in taken:
        out, n = f"{base} {n}", n + 1
    return out
