"""`lastseen serve | seed | rebuild | export | restore | context | journal | log` (run with `uv run lastseen …`)."""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path

from . import host_cli


def _home() -> Path:
    return Path(os.environ.get("HOME") or Path.home())


def default_out() -> Path:
    """~/lastseen-YYYYMMDD.tar.gz, or …-2, …-3 when that file exists (a second backup on the same day)."""
    base = _home() / f"lastseen-{date.today():%Y%m%d}"
    out, n = Path(f"{base}.tar.gz"), 2
    while out.exists():
        out, n = Path(f"{base}-{n}.tar.gz"), n + 1
    return out


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _job(world, kind: str, **args) -> dict:
    """Slow work, one at a time with whatever the server is doing (spec 057)."""
    from .jobs import do
    from .service import DomainError, WorldWriteError
    try:
        return do(world, kind, args, wait=60.0)
    except (DomainError, WorldWriteError) as exc:
        print(f"lastseen: {getattr(exc, 'detail', exc)}", file=sys.stderr)
        raise SystemExit(1) from None


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="lastseen")
    parser.add_argument("--data", type=Path, help="data directory (default: <repo>/data or $LASTSEEN_DATA)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    serve = sub.add_parser("serve", help="run the API (and the built dashboard) on localhost")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")
    sub.add_parser("seed", help="load the sample home into an empty world")
    sub.add_parser("rebuild", help="rebuild the SQLite projection from the world repo")
    sub.add_parser("compact", help="delta-pack git history and build commit-graph for space efficiency (spec 050)")
    sub.add_parser("jobs", help="show the server's slow work: what runs, what waits, and how each went last (spec 057)")
    arch = sub.add_parser("archive", help="bundle full git history and optionally squash to a single snapshot commit")
    arch.add_argument("--out", type=Path, help="output .bundle path (default: data/archives/world-<ts>.bundle)")
    arch.add_argument("--squash", action="store_true", help="squash history to a single snapshot after writing the bundle")
    prune = sub.add_parser("prune-blobs", help="report or remove orphan photo blobs not referenced by data/world")
    prune.add_argument("--apply", action="store_true", help="actually delete orphan blobs (default: dry-run)")
    mod_p = sub.add_parser("models", help="download the two small models that label photos of clothes (spec 053)")
    mod_p.add_argument("--status", action="store_true", help="only say which are here")
    sync_p = sub.add_parser("sync", help="configure or push opt-in private remote backup sync for data/world")
    sync_p.add_argument("sync_cmd", choices=["status", "configure", "push"], default="status", nargs="?")
    sync_p.add_argument("--url", type=str, help="private remote git URL or bare repo path (for configure)")
    sync_p.add_argument("--branch", type=str, default="main")
    sync_p.add_argument("--auto-push", action="store_true")
    sync_p.add_argument("--confirm-private", action="store_true")
    sync_p.add_argument("--dry-run", action="store_true")
    rem_p = sub.add_parser("remind", help="evaluate or proactively dispatch home inventory reminders (cron-ready)")
    rem_p.add_argument("--dispatch", action="store_true", help="send to configured webhook (default: print digest)")
    rem_p.add_argument("--webhook", type=str, help="override webhook URL")
    rem_p.add_argument("--min-priority", type=int, default=None, help="1 (urgent) .. 5 (all)")
    rem_p.add_argument("--force", action="store_true", help="deliver even if digest hash is unchanged")
    cal_p = sub.add_parser("calendar", help="export a subscribable .ics calendar of loans, warranties, and check-ups")
    cal_p.add_argument("--out", type=Path, help="output .ics file (default: ~/lastseen-reminders.ics; - for stdout)")
    ts_p = sub.add_parser("tailscale", help="show Tailnet PWA + remote access configuration and commands (spec 026)")
    ts_p.add_argument("--port", type=int, default=8000)
    export = sub.add_parser("export", help="write a self-checked backup: history, photos, a CSV and a manifest")
    export.add_argument("--out", type=Path, help="the archive to write (default: ~/lastseen-YYYYMMDD.tar.gz)")
    restore = sub.add_parser("restore", help="restore a backup into an empty folder and check it")
    restore.add_argument("archive", type=Path, help="an archive from `export`, or the folder of the nightly backup")
    restore.add_argument("--backup", help="which nightly backup, like 0007-20261229T030000 (default: the newest)")
    restore.add_argument("--into", type=Path, required=True, help="a new or empty folder (it becomes a data directory)")
    nb = sub.add_parser("backup", help="the nightly encrypted backup (spec 058)")
    nb.add_argument("backup_cmd", choices=["status", "setup", "now", "test", "off"], default="status", nargs="?")
    nb.add_argument("--place", type=str, help="the folder to keep backups in (for setup)")
    nb.add_argument("--fresh-key", action="store_true", help="start again with a new recovery key (for setup)")
    context = sub.add_parser("context", help="write the assistant pack: LASTSEEN.md (or JSON) for an AI chat (spec 046)")
    context.add_argument("--out", type=Path, help="the file to write (default: ~/LASTSEEN.md, or ~/lastseen-context.json with --json)")
    context.add_argument("--json", action="store_true", help="write the JSON pack instead of Markdown")
    context.add_argument("--days", type=int, default=90, help="how far back patterns look (default 90)")
    context.add_argument("--people", choices=["names", "initials", "hide"], default="names")
    context.add_argument("--no-notes", action="store_true", help="leave things' notes out")
    journal = sub.add_parser("journal", help="import an assistant's journal lines: a preview, or --apply (spec 046)")
    journal.add_argument("file", type=Path, help="LASTSEEN.md, the JSON pack, or a text file of journal lines")
    journal.add_argument("--apply", action="store_true", help="import the ready lines (default: only preview)")
    log_cmd = sub.add_parser("log", help="write the whole history as JSON lines for pattern mining (spec 049)")
    log_cmd.add_argument("--out", type=Path, help="the file to write (default: ~/lastseen-log.jsonl; - for stdout)")
    report = sub.add_parser("report", help="a contents and value report for insurance, now or as of a past day (spec 039)")
    report.add_argument("--as-of", help="a day, YYYY-MM-DD (default: now)")
    report.add_argument("--by", choices=["room", "category"], default="room")
    kind = report.add_mutually_exclusive_group()
    kind.add_argument("--csv", action="store_true")
    kind.add_argument("--json", action="store_true")
    report.add_argument("--out", type=Path, help="the file to write (default: the terminal)")
    sub.add_parser("mcp", help="run the local stdio MCP server for personal AI agents (spec 052)")
    host_cli.add_parser(sub)
    args = parser.parse_args(argv)

    if args.cmd == "host":
        return host_cli.run(args)

    if args.data:
        os.environ["LASTSEEN_DATA"] = str(args.data.resolve())

    if args.cmd == "mcp":
        from .mcp_server import serve_stdio
        serve_stdio(args.data)
        return

    if args.cmd == "serve":
        import uvicorn
        uvicorn.run("lastseen.main:app", host="127.0.0.1", port=args.port, reload=args.reload)
        return

    data = Path(os.environ.get("LASTSEEN_DATA") or Path(__file__).resolve().parents[2] / "data")
    if args.cmd in ("export", "restore"):
        from .backup import BackupError, export_archive, restore_archive
        try:
            if args.cmd == "export":
                out = (args.out or default_out()).expanduser()
                m = export_archive(data, out)
                print(f"Backed up {_plural(m['items'], 'thing', 'things')}, {_plural(m['sightings'], 'sighting', 'sightings')}, "
                      f"{_plural(len(m['blobs']), 'photo', 'photos')} and {_plural(m['counts']['commits'], 'change', 'changes')} "
                      f"(commit {m['head'][:7]}) to {out}.\nIt was checked: the history in it rebuilds to the same counts. "
                      f"Restore it with: make restore ARCHIVE={out} INTO=<a new or empty folder>")
            else:
                if args.archive.expanduser().is_dir():
                    from getpass import getpass
                    from .nightly import restore_folder
                    key = os.environ.get("LASTSEEN_RECOVERY_KEY") or getpass("Recovery key: ")
                    r = restore_folder(args.archive, key, args.into, args.backup)
                    print(f"This is the backup {r['stamp']}, made {r['made_at']}.")
                    if r["missing"]:
                        print(f"{_plural(r['missing'], 'photo was', 'photos were')} already missing when it was made.")
                    if r.get("settings_problem"):
                        print(r["settings_problem"])
                else:
                    r = restore_archive(args.archive, args.into)
                if r["differs"]:
                    print(f"It was made by another version, which counts differently: {'; '.join(r['differs'])}. Its history and photos were "
                          "checked and are whole.")
                print(f"Restored {_plural(r['counts']['items'], 'thing', 'things')}, "
                      f"{_plural(r['counts']['sightings'], 'sighting', 'sightings')} and "
                      f"{_plural(r['blobs'], 'photo', 'photos')} at commit {r['head'][:7]} into {r['into']}, and checked "
                      f"them against the backup.\nUse it with: LASTSEEN_DATA={r['into']} make api")
        except BackupError as exc:
            print(f"lastseen {args.cmd}: {exc}", file=sys.stderr)
            raise SystemExit(1) from None
        return

    from . import jobs
    from .seed import seed
    from .service import DomainError, World, WorldWriteError
    try:
        world = World(data)
    except WorldWriteError as exc:
        print(f"lastseen: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    if args.cmd == "context":
        from .context import estimate_tokens, render_markdown
        pack = world.context_pack(days=args.days, people=args.people, notes=not args.no_notes)
        import json
        text = json.dumps(pack, ensure_ascii=False, indent=1) if args.json else render_markdown(pack)
        # Your home folder by default, never the repo: the file describes your home (spec 046).
        out = (args.out or _home() / ("lastseen-context.json" if args.json else "LASTSEEN.md")).expanduser()
        out.write_text(text, encoding="utf-8", newline="\n")
        print(f"Wrote {out} ({_plural(len(pack['things']), 'thing', 'things')}, about {estimate_tokens(text):,} tokens). "
              f"{pack['coverage']['summary']}")
        return
    if args.cmd == "report":
        import json
        from .report import report_text
        try:
            text = world.contents_csv(args.as_of) if args.csv else None
            if text is None:
                rep = world.contents_report(args.as_of, args.by)
                text = json.dumps(rep, ensure_ascii=False, indent=1) + "\n" if args.json else report_text(rep)
        except DomainError as exc:
            print(f"lastseen report: {exc.detail}", file=sys.stderr)
            raise SystemExit(1) from None
        if args.out and str(args.out) != "-":
            args.out.expanduser().write_text(text, encoding="utf-8", newline="")
            print(f"Wrote {args.out}.")
        else:
            sys.stdout.write(text)
        return
    if args.cmd == "log":
        import json
        rows = list(world.commit_log())
        text = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)
        if str(args.out) == "-":
            sys.stdout.write(text)
            return
        out = (args.out or _home() / "lastseen-log.jsonl").expanduser()
        out.write_text(text, encoding="utf-8", newline="\n")
        moves = sum(len(r["moves"]) for r in rows)
        print(f"Wrote {out}: {_plural(len(rows), 'commit', 'commits')} and {_plural(moves, 'move', 'moves')}, "
              "oldest first, one JSON object per line.")
        return
    if args.cmd == "journal":
        try:
            text = args.file.expanduser().read_text(encoding="utf-8")
            if args.apply:
                result = world.journal_apply(text)
                print(result["message"])
                for r in result["applied"]:
                    print(f"  ✓ line {r['line']}: {r['summary']}")
            else:
                preview = world.journal_preview(text)
                mark = {"ready": "→", "done": "✓", "problem": "✗", "info": "·"}
                for r in preview["entries"]:
                    why = "; ".join(r["problems"]) if r["problems"] else r["summary"]
                    print(f"  {mark[r['status']]} line {r['line']} {r['text']!r}: {why}")
                print(preview["summary"] + (" Run again with --apply to import." if preview["ready"] else ""))
        except (DomainError, OSError, WorldWriteError) as exc:
            print(f"lastseen journal: {getattr(exc, 'detail', exc)}", file=sys.stderr)
            raise SystemExit(1) from None
        return
    if args.cmd == "backup":
        from . import nightly
        try:
            if args.backup_cmd == "setup":
                key = nightly.setup(world.data_dir, args.place or "", args.fresh_key)["recovery_key"]
                if key:
                    print(f"Your recovery key, shown only now:\n\n    {key}\n\nKeep it somewhere other than this computer. "
                          "Without it a backup can't be opened.")
            elif args.backup_cmd == "off":
                nightly.turn_off(world.data_dir)
            elif args.backup_cmd in ("now", "test"):
                kind = "backup" if args.backup_cmd == "now" else "test"
                print(jobs.KINDS[kind].brief(_job(world, kind)))
        except DomainError as exc:
            print(f"lastseen backup: {exc.detail}", file=sys.stderr)
            raise SystemExit(1) from None
        st = nightly.status(world.data_dir, jobs.load(world.data_dir)["last"])
        print(f"Nightly backup: {'on, in ' + st['folder'] if st['on'] else 'off'}. Last good one: {st['last_ok_at'] or 'none yet'}. "
              f"Last test: {st['tested_at'] or 'none yet'}." + (f"\n{st['problem']}" if st["problem"] else ""))
        return
    if args.cmd == "jobs":
        state = jobs.load(world.data_dir)
        if state["running"]:
            print(f"Running: {jobs.KINDS[state['running']['kind']].label}")
        for j in state["waiting"]:
            print(f"Waiting: {jobs.KINDS[j['kind']].label}" + (f" (not before {j['not_before']})" if j.get("not_before") else ""))
        for name, kind in jobs.KINDS.items():
            last = state["last"].get(name)
            print(f"{kind.label}: " + (f"{'ok' if last['ok'] else 'FAILED'} {last['finished_at']} {last['detail']}" if last else "never"))
        return
    if args.cmd == "compact":
        res = _job(world, "pack")
        b, a = res["before"], res["after"]
        print(f"Compacted git history at {res['head'][:7] if res['head'] else 'empty'}: "
              f"loose {b['loose_objects']} -> {a['loose_objects']}, "
              f"packed {a['packed_objects']} ({a['git_bytes']:,} B, saved {res['saved_bytes']:,} B).")
        return
    if args.cmd == "archive":
        res = _job(world, "archive", out=str(args.out) if args.out else None, squash=args.squash)
        mode = "squashed to 1 snapshot commit" if res["squashed"] else "lossless bundle only"
        print(f"Archived history ({mode}) to {res['bundle']} ({res['bundle_bytes']:,} B); "
              f"head {res['head_before'][:7]} -> {res['head_after'][:7]}, saved {res['saved_bytes']:,} B.")
        return
    if args.cmd == "prune-blobs":
        res = _job(world, "clean", dry_run=not args.apply)
        verb = "Removed" if not res["dry_run"] else "Found"
        print(f"{verb} {_plural(res['orphan_count'], 'orphan photo', 'orphan photos')} "
              f"({res['reclaimed_bytes']:,} B; {res['referenced_count']} referenced; "
              f"{res['recent_count']} newer than a day left alone).")
        return
    if args.cmd == "models":
        from .vision import ModelError
        vision = world.vision
        if not args.status:
            try:
                vision.download(lambda text: print(text, flush=True))
            except ModelError as exc:
                raise SystemExit(str(exc)) from None
        st = vision.status()
        for m in st["models"]:
            print(f"{'ready  ' if m['present'] else 'missing'}  {m['what']}: {m['name']} ({m['bytes'] / 1e6:.0f} MB, {m['licence']})")
        print("Photos of clothes are labelled on this computer." if st["ready"] else
              "Labels are off: " + st["why"])
        return
    if args.cmd == "sync":
        from . import sync as sync_module
        try:
            if args.sync_cmd == "configure":
                res = sync_module.configure_sync(
                    world,
                    remote_url=args.url or "",
                    branch=args.branch,
                    auto_push_on_compact=args.auto_push,
                    confirm_private=args.confirm_private,
                )
                print(f"Configured private backup remote -> {sync_module.mask_sign_in(res['remote_url'])} (branch {res['branch']}).")
            elif args.sync_cmd == "push":
                res = _job(world, "push", dry_run=args.dry_run, ask=sys.stdin.isatty())
                tag = " (dry-run)" if args.dry_run else ""
                print(f"Synced {res['head'][:7]} to {sync_module.mask_sign_in(res['remote_url'])}{tag}.")
            else:
                res = sync_module.sync_status(world)
                if not res["configured"]:
                    print("Backup sync is not configured. Run: lastseen sync configure --url <private-repo-url>")
                else:
                    state = "up to date" if res["up_to_date"] else "pending push"
                    print(f"Remote: {sync_module.mask_sign_in(res['remote_url'])} (branch {res['branch']}, {state}; last synced {res['last_synced_at'] or 'never'}).")
        except DomainError as exc:
            print(f"lastseen sync: {exc.detail}", file=sys.stderr)
            raise SystemExit(1) from None
        return
    if args.cmd == "remind":
        from . import reminders as reminders_module
        try:
            res = reminders_module.dispatch_reminders(
                world,
                webhook_url=args.webhook,
                min_priority=args.min_priority,
                dry_run=not args.dispatch,
                force=args.force,
            )
            print(res["markdown"])
            if res.get("delivered"):
                print(f"Delivered to webhook (HTTP {res['status_code']}).")
            elif args.dispatch:
                print(f"Not delivered ({res.get('skipped_reason')}).")
        except DomainError as exc:
            print(f"lastseen remind: {exc.detail}", file=sys.stderr)
            raise SystemExit(1) from None
        return
    if args.cmd == "calendar":
        from .integrations import export_calendar_ics
        ics = export_calendar_ics(world)
        if str(args.out) == "-":
            sys.stdout.write(ics)
            return
        out = (args.out or _home() / "lastseen-reminders.ics").expanduser()
        out.write_text(ics, encoding="utf-8", newline="")
        print(f"Wrote calendar feed to {out}.")
        return
    if args.cmd == "tailscale":
        from .guard import access_status
        info = access_status(port=args.port)
        print("Tailnet PWA & Remote Access (spec 026):")
        print(f"  Allowed hosts: {', '.join(info['allowed_hosts']) or '(loopback only)'}")
        print(f"  API token set: {'yes' if info['api_token_configured'] else 'no'}")
        print(f"  1. {info['tailscale_commands']['serve']}")
        print(f"  2. {info['tailscale_commands']['env_powershell']}")
        return
    print(seed(world, rhythm=True) if args.cmd == "seed" else world.rebuild())


if __name__ == "__main__":
    main()
