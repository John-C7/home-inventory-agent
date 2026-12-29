# Design note: the backend before the phone app

**In one line:** the shape is right, so keep it. Make saving safe when several programs write, move slow work out of the way, and give each device its own key. Then a phone can be added.

Written 2026-12-27, with the digital closet (spec 053) included.
**Changes 1 to 6 are built, so a phone app can start:** the save gate ([spec 055](../specs/055-one-save-gate/spec.md)), safe photo and settings files
([spec 056](../specs/056-safe-photo-and-settings/spec.md)), the job runner ([spec 057](../specs/057-job-runner/spec.md)), the nightly
backup ([spec 058](../specs/058-nightly-backup/spec.md)), a key per device ([spec 059](../specs/059-a-key-per-device/spec.md)), and safe retries with
"what changed since" ([spec 060](../specs/060-safe-retries-and-changes/spec.md)). Change 7 goes along with other work.
Pictures: [today](as-built/1-high-level.md) · [improved](improved/1-high-level.md)

## What to keep

- **Git first, SQLite second.** It gives history, undo and a rebuild for free.
- **One program on one computer.** No cloud, no database server, no queue service. A home doesn't need them.
- **Search, locator and habits as pure code.** Easy to test, and reusable.
- **Speed.** With 2,000 made-up things, a thing's page took about 20 ms and a save about 0.16 s. Nothing needs to be faster yet.

## Weak points in today's code

"Tested" means a small script made it happen on throwaway data. "Read" means it's plain from the code.

| # | What can go wrong | Where | Checked |
|---|---|---|---|
| 1 | ✅ **Fixed by change 1.** **A change can be lost.** The dashboard and an assistant save at the same moment: one adds a room and the other's room disappears, or a thing's place goes back to the old one. Reads happen before the lock that all programs share. Saving the floor plan is worse: it can erase a room another program added earlier | `World._mutate_list`, `_update_item`, `save_plan`, `_undo_places` | Tested |
| 2 | ✅ **Fixed by change 1.** **SQLite can miss a commit for good.** Logging a use, a wash or an undo doesn't catch up with git first, but marks SQLite as up to date. A commit made by another program that hadn't reached SQLite stays invisible until a rebuild | `usage.py`, `wardrobe.py`, `undo.py`, `lostmode.py` (giving up a search) | Tested (a use) |
| 3 | ✅ **Fixed by change 3.** **A slow backup blocks every save.** The git push holds the server's lock and has no time limit. Downloading an encrypted bundle holds it too, and packing runs inside every 250th save | `sync.py`, `worldrepo.py` | Tested (the push) |
| 4 | ✅ **Fixed by change 2.** **Photo files are fragile.** A cut-off write is never repaired, and clean-up can delete a photo you just uploaded but haven't saved yet | `photos.py`, `prune_orphan_blobs` | Tested |
| 5 | ✅ **Fixed by changes 3 and 4.** **Photos have no automatic backup,** the history is only pushed when you press Compact, and after "Bundle & squash history" the git remote refuses every later push. | `sync.py`, `archive_history` | Tested (the refusal) |
| 6 | ✅ **Fixed by pairing (spec 054) and change 5.** **Every device is the owner.** Any host name you allow can change backup settings and clean up storage. The one shared token locks the dashboard out on the phone, and the "By" name is whatever the caller says | `guard.py`, `api.py` | Read |
| 7 | ✅ **Fixed by change 6.** **No safe retry.** If the answer gets lost and the phone sends again, the change is logged twice. Nothing can ask "what changed since?" either | `api.py` | Read |
| 8 | ✅ **Fixed by change 2.** **One upload can stall the rest.** `POST /api/photos` and an event's photo shrink the picture on the thread that serves everyone. The closet's upload avoids this | `api.py` | Read |
| 9 | ✅ **Fixed by change 2.** **A snooze can vanish** if you press it while a reminder is being sent | `reminders.py` | Tested |
| 10 | **`World` is one very large class:** about 1,900 lines plus 19 mixins that can all call each other. The new parts since then (jobs, storage, changes) have files of their own | `service.py` | Read |

None of these matter much with one browser and no assistant. 6 and 7 matter as soon as a phone writes too, and so did 1 and 2.

## The changes, in order

| | Change | Fixes | What it buys | Size | Picture |
|---|---|---|---|---|---|
| **1** ✅ built | **One save gate:** take both locks, catch up, check, commit, copy | 1, 2 | No change is ever lost, whoever saves. Tested with real programs saving at once and killed partway | Small | [Saving](as-built/3-saving-and-reading.md) |
| **2** ✅ built | **Safe photo and settings files:** write then rename, a day's grace before clean-up, one lock for settings, picture work off the main thread | 4, 8, 9 | You don't lose a photo or a setting to bad timing | Small | [Photos and settings](as-built/3-saving-and-reading.md#photos-and-settings) |
| **3** ✅ built | **A job runner,** one job at a time, with time limits and retries | 3 | Saving doesn't wait for the network or for packing | Medium | [Slow work](as-built/5-running-it.md#slow-work) |
| **4** ✅ built | **A nightly encrypted backup** of history, photos and safe settings, test-restored weekly | 5 | A dead disk costs you about a day, if the last backup worked and you kept the recovery key | Medium | [The nightly backup](as-built/5-running-it.md#the-nightly-backup) |
| **5** ✅ built | **A key per device,** with owner-only actions kept on the computer | 6 | You can remove a lost phone, and "who did it" is true | Medium | [Running it](as-built/5-running-it.md) |
| **6** ✅ built | **Op ids and "changes since",** checked against a published API description | 7 | The phone works offline and never logs twice | Medium | [Sync](improved/3-devices-and-sync.md#using-the-phone-while-the-computer-sleeps) |
| **7** | **Split `World`** into saves and views, one feature at a time as it's touched | 10 | Changes stay local, and tests get smaller | Large, spread out | [Modules today](as-built/2-modules.md) |

**1 to 4 are worth doing even without a phone.** 6 was the last one a phone app needs. 7 never needs a project of its own.

Two changes go against a rule the repo has now, so each needs an ADR: 4 puts some settings in a backup (ADR-0016), and 5 with 6 let the phone save a tap without a preview (ADR-0010).

Encryption was written by hand from standard parts. Since change 4 a well-known library does it (`cryptography`).

## For the owner to decide

| Question | Options | Suggestion |
|---|---|---|
| **Where does lastseen run?** | This computer: free, but a phone can only sync while it's awake. A small always-on computer at home: always reachable, but one more thing to buy and look after | This computer. The outbox covers the hours it sleeps, and moving later is one export and one restore |
| **Who gets in?** | Your own devices, one key each (spec 026). Or a login per person (spec 013), which needs a login service running too | Your own devices first. Each key has a name, so a second person can still have one |
| **Where do backups go?** | A drive at home: private, but lost in the same fire. A folder your cloud app syncs: safe from that, and encrypted before it leaves | Both work, and it's a choice in Settings now |

Once these are settled, each change becomes a spec and, where it needs one, an ADR, as the repo's rules ask.
