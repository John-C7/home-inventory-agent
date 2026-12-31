"""`lastseen host …`: running lastseen for several homes (spec 065). These are for whoever has the server: none of it can be done over
the network."""
from __future__ import annotations

import argparse
import os
import secrets
import shutil
import sys
import tempfile
import time
from getpass import getpass
from pathlib import Path

from .util import now

FOLDER, ADDRESS, QUOTA = "LASTSEEN_HOST_DATA", "LASTSEEN_HOST_ADDRESS", "LASTSEEN_HOST_QUOTA_MB"


def add_parser(sub) -> None:
    host = sub.add_parser("host", help="run lastseen for several homes, on a server of your own (spec 065)")
    host.add_argument("--folder", type=Path, help=f"where the homes are kept (default: ${FOLDER})")
    host.add_argument("--address", help=f"how it's reached, like https://home.example.com (default: ${ADDRESS})")
    do = host.add_subparsers(dest="do", required=True)
    serve = do.add_parser("serve", help="answer requests. Put something that speaks https in front of it (deploy/)")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--listen", default="127.0.0.1", help="0.0.0.0 inside a container, never on an open network")
    do.add_parser("list", help="the homes and the people in them")
    invite = do.add_parser("invite", help="print an invitation: a new home, or --home for one that's there")
    invite.add_argument("--home", help="a home's id, from `list`")
    invite.add_argument("--owner", action="store_true", help="with --home: they may invite and remove people too")
    password = do.add_parser("password", help="give someone who forgot theirs a new password; it signs them out everywhere")
    password.add_argument("login")
    take = do.add_parser("import", help="make a home from a backup of lastseen on a computer (`make export`), and print an invitation to it")
    take.add_argument("archive", type=Path)
    save = do.add_parser("backup", help="write every home and the accounts into a new folder")
    save.add_argument("out", type=Path)
    do.add_parser("models", help="download the two small models that cut out and name clothes, once for all homes (66 MB)")


def run(args: argparse.Namespace) -> None:
    from .errors import DomainError
    folder = args.folder or (Path(os.environ[FOLDER]) if os.environ.get(FOLDER) else None)
    if folder is None:
        sys.exit(f"Say where the homes are kept: --folder, or {FOLDER}.")
    folder = folder.expanduser().resolve()
    address = (args.address or os.environ.get(ADDRESS) or "").rstrip("/")
    # Packing and unpacking a home takes as much room as the home. A server's /tmp may be small, or memory.
    (folder / "tmp").mkdir(parents=True, exist_ok=True, mode=0o700)
    tempfile.tempdir = str(folder / "tmp")
    try:
        {"serve": _serve, "list": _list, "invite": _invite, "password": _password, "import": _import, "backup": _backup, "models": _models}[args.do](args, folder, address)
    except (DomainError, ValueError) as exc:
        sys.exit(str(getattr(exc, "detail", None) or exc))


def _serve(args, folder: Path, address: str) -> None:
    import uvicorn

    from .hosted import QUOTA as MOST
    from .hosted import Front
    if not address:
        sys.exit(f"Say how it's reached: --address https://home.example.com, or {ADDRESS}.")
    megabytes = os.environ.get(QUOTA, "")
    for left in (folder / "tmp").iterdir():                 # by a server that was stopped halfway, not by a backup that runs now
        if time.time() - left.stat().st_mtime < 24 * 3600:
            continue
        shutil.rmtree(left, ignore_errors=True) if left.is_dir() else left.unlink(missing_ok=True)
    front = Front(folder, address, quota=int(megabytes) * 1024 ** 2 if megabytes.isdigit() else MOST)
    if front.web is None:
        print("The dashboard isn't built, so only the phone app will work. Run: make build", file=sys.stderr)
    # No access log: the addresses in it say what people looked for. One process: the homes that are open live in its memory.
    uvicorn.run(front, host=args.listen, port=args.port, access_log=False, proxy_headers=False, server_header=False, timeout_graceful_shutdown=20)


def _accounts(folder: Path):
    from .accounts import Accounts
    return Accounts(folder)


def _print_invite(accounts, address: str, home: str | None, owner: bool) -> None:
    code = accounts.invite(home, owner)
    print(f"{address}/#/join/{code}" if address else f"Invitation: {code}  (set {ADDRESS} to print it as a link)")
    print("It works once, for a week. Send it only to the person it's for.")


def _list(args, folder: Path, address: str) -> None:
    homes = _accounts(folder).homes()
    for h in homes:
        print(f"{h['id']}  " + (", ".join(f"{p['name']} ({p['login']}{', owner' if p['owner'] else ''})" for p in h["people"]) or "nobody yet"))
    if not homes:
        print("No homes yet. Make an invitation: lastseen host invite")


def _invite(args, folder: Path, address: str) -> None:
    _print_invite(_accounts(folder), address, args.home, args.owner)


def _password(args, folder: Path, address: str) -> None:
    accounts = _accounts(folder)
    who = accounts.by_login(args.login)
    if who is None:
        sys.exit(f"Nobody signs in as {args.login}.")
    new = getpass("New password: ")
    if new != getpass("Once more: "):
        sys.exit("Those two aren't the same. Nothing was changed.")
    accounts.set_password(who["id"], new)
    print(f"{who['name']} has a new password, and is signed out everywhere. Phones that are paired stay paired.")


def _import(args, folder: Path, address: str) -> None:
    from .backup import BackupError, restore_archive
    home = "h" + secrets.token_hex(8)
    into = folder / "homes" / home
    try:
        done = restore_archive(args.archive, into)
    except BackupError as exc:
        shutil.rmtree(into, ignore_errors=True)               # a folder made just now
        sys.exit(str(exc))
    accounts = _accounts(folder)
    accounts.add_home(home)
    print(f"Home {home} has {done['counts']['items']} things and {done['blobs']} photos.")
    _print_invite(accounts, address, home, owner=True)


def _backup(args, folder: Path, address: str) -> None:
    import sqlite3

    from .backup import BackupError, export_archive
    out = args.out.expanduser().resolve() / f"lastseen-host-{now():%Y%m%d-%H%M%S}"
    if out.is_relative_to(folder):
        sys.exit(f"Write it outside {folder}: a backup kept there is lost with it.")
    out.mkdir(parents=True, mode=0o700)
    failed = 0
    for h in _accounts(folder).homes():
        if not (folder / "homes" / h["id"] / "world").exists():
            continue                                          # they never opened it
        try:
            export_archive(folder / "homes" / h["id"], out / f"{h['id']}.tar.gz")
        except (BackupError, OSError) as exc:
            failed += 1
            print(f"{h['id']}: {exc}", file=sys.stderr)
    with sqlite3.connect(folder / "accounts.db") as source, sqlite3.connect(out / "accounts.db") as copy:
        source.backup(copy)
    (out / "accounts.db").chmod(0o600)
    print(f"Wrote {len(list(out.glob('*.tar.gz')))} homes and the accounts to {out}.")
    if failed:
        sys.exit(f"{failed} couldn't be backed up.")


def _models(args, folder: Path, address: str) -> None:
    from .vision import ModelError, Vision
    vision = Vision(folder / "models")
    try:
        vision.download(lambda text: print(text, flush=True))
    except ModelError as exc:
        sys.exit(str(exc))
    print("Photos of clothes are labelled on this server." if vision.status()["ready"] else vision.status()["why"])
