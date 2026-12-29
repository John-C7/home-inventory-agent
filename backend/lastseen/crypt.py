"""Encryption, by the `cryptography` library (spec 058, ADR-0030). Nothing here invents any.

- `seal` / `unseal`: AES-256-GCM with a key made from the recovery key. A file only opens under the name it was sealed for.
- `lock` / `unlock`: the same with a passphrase (scrypt), for the bundle you download from Settings.
- Bundles made before spec 058 (`LSE1`) can still be opened, never made.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

SEALED, LOCKED, OLD_LOCKED = b"LSB1", b"LSE2", b"LSE1"
NONCE = 12
KEY_BYTES = 20                          # 160 random bits: 32 letters and digits, plus 4 to notice a typing mistake


class WontOpen(ValueError):
    """The wrong key, or a damaged file. They can't be told apart."""


# ── the recovery key ────────────────────────────────────────────────────────
def _b32(data: bytes) -> str:
    return base64.b32encode(data).decode("ascii")


def _check(raw: bytes) -> str:
    return _b32(hashlib.sha256(b"lastseen recovery key" + raw).digest())[:4]


def new_key() -> str:
    raw = secrets.token_bytes(KEY_BYTES)
    text = _b32(raw) + _check(raw)
    return "-".join(text[i:i + 4] for i in range(0, len(text), 4))


def read_key(text: str) -> bytes:
    """The key's bytes from what someone typed: small letters, spaces and 0 for O or 1 for I are fine."""
    tidy = "".join(c for c in (text or "").upper() if c.isalnum()).translate(str.maketrans("018", "OIB"))
    try:
        raw = base64.b32decode(tidy[:-4])
    except ValueError:
        raw = b""
    if len(raw) != KEY_BYTES or _check(raw) != tidy[-4:]:
        raise WontOpen("That isn't a whole recovery key. It's 9 groups of 4 letters and digits: check for a typing mistake.")
    return raw


class Keys:
    """What one recovery key gives: a key for contents, one for names, and an id that says which key a backup needs."""

    def __init__(self, recovery_key: str):
        raw = read_key(recovery_key)
        self._data = AESGCM(self._derive(raw, b"contents"))
        self._names = self._derive(raw, b"names")
        self.id = self._derive(raw, b"id").hex()[:8]

    @staticmethod
    def _derive(raw: bytes, purpose: bytes) -> bytes:
        return HKDF(algorithm=SHA256(), length=32, salt=None, info=b"lastseen backup 1 " + purpose).derive(raw)

    def name(self, text: str) -> str:
        """A file name that says nothing about what's inside, the same every time."""
        return hmac.new(self._names, text.encode(), hashlib.sha256).hexdigest()

    def seal(self, name: str, data: bytes) -> bytes:
        nonce = secrets.token_bytes(NONCE)
        return SEALED + nonce + self._data.encrypt(nonce, data, name.encode())

    def unseal(self, name: str, blob: bytes) -> bytes:
        if not blob.startswith(SEALED):
            raise WontOpen("It isn't a lastseen backup file, or it's damaged.")
        try:
            return self._data.decrypt(blob[4:4 + NONCE], blob[4 + NONCE:], name.encode())
        except (InvalidTag, ValueError):
            raise WontOpen("It's damaged, or it was made with another key.") from None


# ── a passphrase ────────────────────────────────────────────────────────────
def _from_passphrase(passphrase: str, salt: bytes) -> AESGCM:
    return AESGCM(Scrypt(salt=salt, length=32, n=2 ** 16, r=8, p=1).derive(passphrase.encode("utf-8")))


def lock(data: bytes, passphrase: str) -> bytes:
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(NONCE)
    return LOCKED + salt + nonce + _from_passphrase(passphrase, salt).encrypt(nonce, data, LOCKED)


def unlock(blob: bytes, passphrase: str) -> bytes:
    if blob.startswith(OLD_LOCKED) and len(blob) >= 68:
        return _unlock_old(blob, passphrase)
    if not blob.startswith(LOCKED) or len(blob) < 48:
        raise WontOpen("File is not a valid lastseen encrypted bundle.")
    try:
        return _from_passphrase(passphrase, blob[4:20]).decrypt(blob[20:32], blob[32:], LOCKED)
    except InvalidTag:
        raise WontOpen("Wrong passphrase or damaged encrypted bundle.") from None


def _unlock_old(blob: bytes, passphrase: str) -> bytes:
    """LSE1: PBKDF2-SHA256, a SHA-256 keystream and an HMAC-SHA256 over everything before it."""
    salt, nonce, ct, tag = blob[4:20], blob[20:36], blob[36:-32], blob[-32:]
    dk = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, 200_000, dklen=64)
    if not hmac.compare_digest(tag, hmac.new(dk[32:], blob[:-32], hashlib.sha256).digest()):
        raise WontOpen("Wrong passphrase or damaged encrypted bundle.")
    stream = b"".join(hashlib.sha256(dk[:32] + nonce + n.to_bytes(8, "big")).digest() for n in range((len(ct) + 31) // 32))
    return (int.from_bytes(ct, "big") ^ int.from_bytes(stream[:len(ct)], "big")).to_bytes(len(ct), "big")
