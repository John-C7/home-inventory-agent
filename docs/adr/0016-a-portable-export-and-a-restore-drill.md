# ADR-0016: A portable export and a restore drill

**Status:** accepted (the nightly backup of ADR-0030 reuses its checks, and takes a few settings along) · **Date:** 2026-10-03

## Context
lastseen's source of truth is the world repo (ADR-0002), but photos live outside git in `data/blobs` (spec 003, SC-003-07),
and the SQLite projection and the photo maps are derived (ADR-0005). The planned backup (PROMPTS §5) pushes the world repo to a
private remote: a restore from it would lose every photo, and nobody had ever tried a restore. Spec 035 asks for one file you
can keep on a USB stick that restores everything on a new machine, and proof that it works. `data/config`, `data/imports`
(Google exports, ADR-0009) and the depth model must never travel with it.

## Options
1. **Copy `data/` as it is** (a tar of the folder). Easy, but it takes the settings, the imports and the models along, and a
   copy of a live SQLite file or a repo mid-commit can be inconsistent. Nothing checks it.
2. **Push the repo to a remote and sync the blobs separately.** Two places to keep in step, and still no check.
3. **One archive with a whitelist, checked twice.** `world.bundle` (`git bundle create --all`), the photos something refers
   to, `items.csv` for a spreadsheet, and `MANIFEST.json` (the commit, every table's count, the photos, a sha256 per part).
   Export clones its own bundle into a temporary folder and rebuilds a projection there; restore does the same into the
   target and compares with the manifest.

## Decision
Option 3, as `lastseen export [--out]` and `lastseen restore ARCHIVE --into DIR` (`make export`, `make restore`), with the
standard library's `tarfile` and gzip (no zstd or age dependency).
- **Export is a pure read.** `git bundle` reads the repo; the counts, the list of photos and the CSV come from the
  temporary clone, so they describe exactly the bundled commit even while the server keeps writing. The live projection is
  never opened and the world repo is never reset. The archive is written as `….part` and renamed at the end.
- **Only what's referenced.** Photos named by items, by log records (sightings, events) and by room photos at that commit;
  a referenced photo that's missing, or whose bytes don't match its name, fails the export with its sha.
- **Restore never half-restores.** Members outside the whitelist (including any path with `..`) are refused before anything
  is extracted; every part and photo is checked against the manifest in a temporary folder; only then is the target (which
  must be new or empty) written. If the restored commit or any count differs from the manifest, what restore wrote is
  removed again and it exits non-zero with a sentence.

## Consequences
- A backup restores with its photos and its whole history, and every backup has been rebuilt once already, when it was made.
- Photos only an older version referred to (an item photo replaced since) aren't in the archive: the history restores, that
  old picture doesn't. The manifest says which photos it carries.
- Archives aren't encrypted. They describe a home, so keep them like the world repo: private, never public. `age` (or an
  encrypted disk) can wrap one; it isn't a dependency.
- The format is versioned (`lastseen-export/1`). A future change of the archive gets a new format string, and restore says
  which one it reads.

## Revisit when
- Archives get large enough to want incremental backups (a bundle of new commits only, plus new photos), or
- a remote backup (PROMPTS §5) lands: it should reuse the same manifest and restore drill.
