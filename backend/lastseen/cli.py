"""`lastseen serve | seed | rebuild | export | restore | context | journal | log` (run with `uv run lastseen …`)."""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path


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
    export = sub.add_parser("export", help="write a self-checked backup: history, photos, a CSV and a manifest")
    export.add_argument("--out", type=Path, help="the archive to write (default: ~/lastseen-YYYYMMDD.tar.gz)")
    restore = sub.add_parser("restore", help="restore a backup into an empty folder and check it")
    restore.add_argument("archive", type=Path)
    restore.add_argument("--into", type=Path, required=True, help="a new or empty folder (it becomes a data directory)")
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
    sub.add_parser("mcp", help="run the local stdio MCP server for personal AI agents (spec 052)")
    args = parser.parse_args(argv)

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
                r = restore_archive(args.archive, args.into)
                print(f"Restored {_plural(r['counts']['items'], 'thing', 'things')}, "
                      f"{_plural(r['counts']['sightings'], 'sighting', 'sightings')} and "
                      f"{_plural(r['blobs'], 'photo', 'photos')} at commit {r['head'][:7]} into {r['into']}, and checked "
                      f"them against the backup.\nUse it with: LASTSEEN_DATA={r['into']} make api")
        except BackupError as exc:
            print(f"lastseen {args.cmd}: {exc}", file=sys.stderr)
            raise SystemExit(1) from None
        return

    from .seed import seed
    from .service import DomainError, World
    world = World(data)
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
        except (DomainError, OSError) as exc:
            print(f"lastseen journal: {getattr(exc, 'detail', exc)}", file=sys.stderr)
            raise SystemExit(1) from None
        return
    if args.cmd == "compact":
        res = world.compact_storage()
        b, a = res["before"], res["after"]
        print(f"Compacted git history at {res['head'][:7] if res['head'] else 'empty'}: "
              f"loose {b['loose_objects']} -> {a['loose_objects']}, "
              f"packed {a['packed_objects']} ({a['git_bytes']:,} B, saved {res['saved_bytes']:,} B).")
        return
    print(seed(world, rhythm=True) if args.cmd == "seed" else world.rebuild())


if __name__ == "__main__":
    main()
