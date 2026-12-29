# Diagrams

How lastseen's backend works today, and how it should work before a phone app is built on it.

**Built** means it's in the code on `main`. **Improved** means proposed, except [saving](improved/2-saving.md), [jobs and backups](improved/4-jobs-and-backups.md), and the computer's side of [devices and sync](improved/3-devices-and-sync.md), which are now built.

| | Built today | Improved (proposed) |
|---|---|---|
| The whole system on one page | [High level](as-built/1-high-level.md) | [High level](improved/1-high-level.md) |
| Inside the backend | [Modules](as-built/2-modules.md) | [Jobs and backups](improved/4-jobs-and-backups.md) |
| What happens when you save | [Saving and reading](as-built/3-saving-and-reading.md) | [Saving](improved/2-saving.md) |
| What's stored | [Data model](as-built/4-data-model.md) | [What changes in the data](improved/3-devices-and-sync.md#what-changes-in-the-data) |
| Where it runs, who can reach it | [Running it](as-built/5-running-it.md) | [Devices and sync](improved/3-devices-and-sync.md) |

**Start with the [design note](design-note.md):** the weak points, the changes in order, and what each one buys.

## Reading them

- 🟦 blue: lastseen's own code · 🟨 yellow: your data · ⬜ grey: outside lastseen
- 🟩 green, only in `improved/`: new or changed
- Dotted lines: optional, or off until you set them up

They're [Mermaid](https://mermaid.js.org) text inside Markdown, so GitHub draws them and a change shows up as a normal diff.
When a change to the backend makes a picture in `as-built/` wrong, fix the picture in the same pull request.
