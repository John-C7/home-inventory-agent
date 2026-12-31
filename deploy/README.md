# lastseen on a server

For several homes, each with its own people (spec 065). On your own computer nothing changes: `make api` is still all you need.

**It isn't running anywhere yet.** You need three things that this repository can't bring: a small server with a disk that stays (1 GB of
memory is enough for a few homes), a name that points at it, and Docker on it.

```sh
git clone https://github.com/John-C7/home-inventory-agent lastseen && cd lastseen/deploy
echo "LASTSEEN_NAME=home.example.com" > .env
docker compose up -d --build
docker compose exec lastseen lastseen host invite
```

The last line prints a link that works once. Open it, choose a name and a password, and you own a new, empty home.

| To | Run |
|---|---|
| Bring your home from your computer | There: `make export`. Then on the server: `docker compose cp <file> lastseen:/data/home.tar.gz`, `docker compose exec lastseen lastseen host import /data/home.tar.gz`, and delete that file |
| See the homes and people | `docker compose exec lastseen lastseen host list` |
| Help someone who forgot their password | `docker compose exec lastseen lastseen host password sam` |
| Update | `git pull && docker compose up -d --build` |
| Take a home back to a computer | In the app: Settings, Download everything. Then `make restore ARCHIVE=… INTO=…` |

## Backups
Make a folder once with `sudo install -d -o 10001 -m 700 /srv/copies`. Then every night, for example from cron:

```sh
docker compose run --rm -v /srv/copies:/copies lastseen lastseen host backup /copies
```

It writes one checked file for each home, and the accounts. They aren't encrypted, so encrypt them before they leave the server, and do keep them somewhere else too.

## What to know
- Whoever runs the server can read every home on it. The homes aren't encrypted there.
- It has to be one process on one machine: a home is a folder with a git repository and a SQLite file. Serverless hosts, or ones whose disk
  is emptied at every update, don't fit.
- What works on a computer's own files isn't there: the nightly backup, backup sync, storage tools and reminder webhooks.
- The two models that cut clothes out better are optional: `docker compose exec lastseen lastseen host models` (66 MB), then `docker compose restart lastseen`.
