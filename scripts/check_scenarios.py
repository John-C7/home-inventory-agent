"""Cross-platform scenario coverage check (mirrors scripts/check-scenarios.sh).

Every SC-NNN-NN heading in a spec marked `Status: done` (unless tagged `(manual)` or `(retired`)
must appear as `"SC-NNN-NN"` in `backend/tests`, `web/src` or the phone app's tests.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATUS_DONE = re.compile(r"^\*\*Repo:\*\*.*\*\*Status:\*\* done", re.MULTILINE)
SCENARIO_HEAD = re.compile(r"^### (SC-\d{3}-\d{2}) (.+)$", re.MULTILINE)


def main() -> int:
    search_roots = [ROOT / "backend" / "tests", ROOT / "web" / "src", ROOT / "mobile" / "test", ROOT / "mobile" / "screens"]
    corpus_parts: list[str] = []
    for base in search_roots:
        if not base.exists():
            continue
        for p in base.rglob("*"):
            if p.is_file() and p.suffix in {".py", ".ts", ".tsx"}:
                corpus_parts.append(p.read_text(encoding="utf-8", errors="replace"))
    corpus = "\n".join(corpus_parts)

    checked = 0
    missing = 0
    for spec in sorted((ROOT / "specs").glob("*/spec.md")):
        text = spec.read_text(encoding="utf-8", errors="replace")
        if not STATUS_DONE.search(text):
            continue
        for match in SCENARIO_HEAD.finditer(text):
            sc_id, title = match.group(1), match.group(2)
            if "(manual)" in title or "(retired" in title:
                continue
            checked += 1
            if not re.search(rf'"{sc_id}[": ]', corpus):
                print(f"MISSING {sc_id} ({spec.relative_to(ROOT)})", file=sys.stderr)
                missing = 1

    if missing == 0:
        print(f"OK: all {checked} automated scenarios in done specs have tests")
    return missing


if __name__ == "__main__":
    raise SystemExit(main())
