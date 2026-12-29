"""Opt-in private remote backup sync for `data/world` (TODO 1.3 / roadmap Phase 5).

Config lives in `data/config/sync.json` (never inside `data/world`, never in `export_archive`).
Supports:
- Pushing `data/world` to a configured private git remote (`backup` remote: local bare repo, NAS, SSH, or private HTTPS).
- Writing/restoring passphrase-encrypted `world.bundle.enc` files (HMAC-SHA256 + PBKDF2-SHA256 + SHA256-CTR, stdlib only)
  for zero-trust cloud storage (Drive/Dropbox/iCloud).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import subprocess
import sys
import tempfile
import threading
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from .errors import DomainError
from .proc import at_the_terminal
from .safefile import read_text, read_to_change, settings_lock, write_atomic
from .util import iso, now

REMOTE_NAME = "backup"
PUBLIC_HOST_HINTS = ("github.com", "gitlab.com", "bitbucket.org")
ENC_MAGIC = b"LSE1"  # 4-byte header + 16-byte salt + 16-byte nonce + ciphertext + 32-byte HMAC-SHA256
MIN_PASSPHRASE_LENGTH = 8
MAX_PASSPHRASE_LENGTH = 256


def sync_config_path(data_dir: Path) -> Path:
    return Path(data_dir) / "config" / "sync.json"


def load_sync_config(data_dir: Path) -> dict[str, Any]:
    path = sync_config_path(data_dir)
    if not path.is_file():
        return {
            "configured": False,
            "remote_url": None,
            "branch": "main",
            "auto_push_on_compact": False,
            "last_synced_at": None,
            "last_synced_head": None,
            "pushed_branch": None,
        }
    try:
        raw = json.loads(read_text(path))
    except (OSError, ValueError):
        raw = {}
    return {
        "configured": bool(raw.get("remote_url")),
        "remote_url": raw.get("remote_url"),
        "branch": raw.get("branch") or "main",
        "auto_push_on_compact": bool(raw.get("auto_push_on_compact", False)),
        "last_synced_at": raw.get("last_synced_at"),
        "last_synced_head": raw.get("last_synced_head"),
        "pushed_branch": raw.get("pushed_branch") or raw.get("branch") or "main",
    }


def _save_sync_config(data_dir: Path, cfg: dict[str, Any]) -> None:
    """Call with `settings_lock` held."""
    write_atomic(sync_config_path(data_dir), (json.dumps(cfg, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def configure_sync(
    world,
    remote_url: str,
    branch: str = "main",
    auto_push_on_compact: bool = False,
    confirm_private: bool = False,
) -> dict[str, Any]:
    """Configure the `backup` git remote on `data/world` and save sync settings."""
    url = (remote_url or "").strip()
    if not url:
        raise DomainError(422, "validation_error", "remote_url is required.")
    if any(host in url.lower() for host in PUBLIC_HOST_HINTS) and not confirm_private:
        raise DomainError(
            422,
            "confirm_private_remote",
            "This remote looks like a hosted git service. Your world repo describes your home — "
            "pass confirm_private=true once you've verified the repository is private.",
        )
    branch = (branch or "main").strip()
    if not branch or any(c.isspace() for c in branch):
        raise DomainError(422, "validation_error", "branch must be a valid git branch name.")
    with settings_lock(world.data_dir):
        remotes = world.repo.git("remote", check=False).splitlines()
        if REMOTE_NAME in remotes:
            world.repo.git("remote", "set-url", REMOTE_NAME, url)
        else:
            world.repo.git("remote", "add", REMOTE_NAME, url)
        prev = read_to_change(sync_config_path(world.data_dir)) or {}
        # A new remote has nothing yet, so what was last sent to the old one says nothing about it.
        same = (prev.get("remote_url"), prev.get("branch") or "main") == (url, branch)
        cfg = {
            "configured": True,
            "remote_url": url,
            "branch": branch,
            "auto_push_on_compact": bool(auto_push_on_compact),
            "last_synced_at": prev.get("last_synced_at") if same else None,
            "last_synced_head": prev.get("last_synced_head") if same else None,
            "pushed_branch": (prev.get("pushed_branch") if same else None) or branch,
        }
        _save_sync_config(world.data_dir, cfg)
        return cfg


def sync_status(world) -> dict[str, Any]:
    cfg = load_sync_config(world.data_dir)
    head = world.repo.fast_head()
    return cfg | {
        "head": head,
        "up_to_date": bool(cfg["configured"] and head and cfg.get("last_synced_head") == head),
    }


def sync_push(world, dry_run: bool = False, ask: bool = False) -> dict[str, Any]:
    """Push `data/world` to the configured private `backup` remote. Holds no lock, so saving goes on (spec 057).
    `ask`: someone is at the computer, so git may ask them to sign in."""
    cfg = load_sync_config(world.data_dir)
    if not cfg["configured"] or not cfg["remote_url"]:
        raise DomainError(409, "sync_not_configured", "No backup remote is configured yet.")
    head = world.repo.head()
    if not head:
        raise DomainError(409, "empty_world", "World repo has no commits to push.")
    branch, before = cfg["pushed_branch"], cfg["last_synced_head"]
    fresh = f"{cfg['branch']}-{now():%Y%m%d-%H%M%S}"
    if before and not world.repo.is_ancestor(before, head):
        branch = fresh                              # the history was squashed: the old one stays on its own branch
    env = {} if ask else {"GCM_INTERACTIVE": "never", "GIT_ASKPASS": "true", "SSH_ASKPASS": "true"}
    try:
        try:
            _push(world, head, branch, dry_run, env)
        except subprocess.CalledProcessError as exc:
            if branch == fresh or "[rejected]" not in (exc.stderr or ""):
                raise
            branch = fresh                          # it holds a history that isn't this one: never write over it
            _push(world, head, branch, dry_run, env)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or str(exc)).strip()
        raise DomainError(502, "sync_push_failed", f"Backup push failed: {detail}") from None
    done = {"last_synced_at": iso(now()), "last_synced_head": head, "pushed_branch": branch}
    if not dry_run:
        with settings_lock(world.data_dir):
            current = load_sync_config(world.data_dir)        # the remote may have been changed during the push
            if (current["remote_url"], current["branch"]) == (cfg["remote_url"], cfg["branch"]):
                _save_sync_config(world.data_dir, current | done)
        cfg |= done
    return cfg | {"head": head, "dry_run": dry_run, "pushed_branch": branch,
                  "up_to_date": cfg["last_synced_head"] == world.repo.fast_head()}


def _push(world, head: str, branch: str, dry_run: bool, env: dict[str, str]) -> None:
    # At the command line git and ssh may ask at the terminal. A job of the server's runs in a thread, with no terminal of yours.
    typing = not env and threading.current_thread() is threading.main_thread() and bool(sys.stdin and sys.stdin.isatty())
    with at_the_terminal() if typing else nullcontext():
        world.repo.git("push", *(["--dry-run"] if dry_run else []), REMOTE_NAME, f"{head}:refs/heads/{branch}",
                       env={"LC_ALL": "C", **env})


# ── Encrypted bundle helpers (PBKDF2-SHA256 + SHA256-CTR + Encrypt-then-MAC) ──

def _derive_keys(passphrase: str, salt: bytes) -> tuple[bytes, bytes]:
    dk = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, 200_000, dklen=64)
    return dk[:32], dk[32:]


def _ctr_xor(data: bytes, enc_key: bytes, nonce: bytes) -> bytes:
    out = bytearray(len(data))
    counter = 0
    pos = 0
    while pos < len(data):
        block = hashlib.sha256(enc_key + nonce + counter.to_bytes(8, "big")).digest()
        chunk = data[pos:pos + 32]
        for i, b in enumerate(chunk):
            out[pos + i] = b ^ block[i]
        pos += len(chunk)
        counter += 1
    return bytes(out)


def encrypt_bytes(plaintext: bytes, passphrase: str) -> bytes:
    if not passphrase:
        raise DomainError(422, "validation_error", "Passphrase must not be empty.")
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(16)
    enc_key, mac_key = _derive_keys(passphrase, salt)
    ct = _ctr_xor(plaintext, enc_key, nonce)
    header = ENC_MAGIC + salt + nonce
    tag = hmac.new(mac_key, header + ct, hashlib.sha256).digest()
    return header + ct + tag


def decrypt_bytes(blob: bytes, passphrase: str) -> bytes:
    if len(blob) < 4 + 16 + 16 + 32 or not blob.startswith(ENC_MAGIC):
        raise DomainError(422, "invalid_encrypted_bundle", "File is not a valid lastseen encrypted bundle.")
    salt = blob[4:20]
    nonce = blob[20:36]
    ct = blob[36:-32]
    tag = blob[-32:]
    enc_key, mac_key = _derive_keys(passphrase, salt)
    expected = hmac.new(mac_key, blob[:-32], hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise DomainError(422, "decryption_failed", "Wrong passphrase or damaged encrypted bundle.")
    return _ctr_xor(ct, enc_key, nonce)


def build_encrypted_bundle_bytes(world, passphrase: str) -> bytes:
    """Bundle `data/world` into a temp dir, encrypt with `encrypt_bytes()`, and return raw bytes.
    Never writes anything into `data_dir` and never logs or stores `passphrase`."""
    if not isinstance(passphrase, str) or len(passphrase) < MIN_PASSPHRASE_LENGTH:
        raise DomainError(
            422, "validation_error",
            f"Passphrase must be at least {MIN_PASSPHRASE_LENGTH} characters.",
        )
    if len(passphrase) > MAX_PASSPHRASE_LENGTH:
        raise DomainError(
            422, "validation_error",
            f"Passphrase must be at most {MAX_PASSPHRASE_LENGTH} characters.",
        )
    if not world.repo.head():
        raise DomainError(409, "empty_world", "World repo has no commits to export.")
    with tempfile.TemporaryDirectory(prefix="lastseen-enc-") as tmp:
        raw_bundle = Path(tmp) / "world.bundle"
        world.repo.bundle(raw_bundle)
        return encrypt_bytes(raw_bundle.read_bytes(), passphrase)


def export_encrypted_bundle(world, out_path: Path, passphrase: str) -> dict[str, Any]:
    """Create a passphrase-encrypted `world.bundle.enc` outside `data_dir`."""
    out_path = Path(out_path).expanduser()
    if out_path.resolve().is_relative_to(world.data_dir.resolve()):
        raise DomainError(422, "validation_error", "Write the encrypted bundle outside data_dir.")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lastseen-enc-") as tmp:
        raw_bundle = Path(tmp) / "world.bundle"
        world.repo.bundle(raw_bundle)
        enc = encrypt_bytes(raw_bundle.read_bytes(), passphrase)
        write_atomic(out_path, enc)
    return {
        "out": str(out_path.resolve()),
        "bytes": len(enc),
        "head": world.repo.fast_head(),
    }


def decrypt_bundle_file(enc_path: Path, out_bundle: Path, passphrase: str) -> dict[str, Any]:
    enc_path = Path(enc_path).expanduser()
    out_bundle = Path(out_bundle).expanduser()
    if not enc_path.is_file():
        raise DomainError(404, "not_found", f"No file at {enc_path}.")
    raw = decrypt_bytes(enc_path.read_bytes(), passphrase)
    out_bundle.parent.mkdir(parents=True, exist_ok=True)
    out_bundle.write_bytes(raw)
    return {"out": str(out_bundle.resolve()), "bytes": len(raw)}
