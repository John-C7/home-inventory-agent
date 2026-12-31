# 065: Several homes on a server

**Repo:** lastseen   **Status:** done   **Date:** 2026-12-31
**Depends on:** 054 and 059 (phones and their keys), 060 (what changed since), 035 (export and restore), 064 (the phone app on its own)
**Decisions:** ADR-0037. **Related:** 013 (gatehouse), still a draft: it can take over signing in later

## Why
lastseen runs on your own computer, so it's there while that computer is on, and for whoever is on its private network. A server would be
there always, and for more than one home. This is the part of it that can be built and tried without a server: nothing is online.

## What you get
- **`lastseen host serve`** answers for several homes at one address. Without it, everything is as it was: local is the default.
- **Signing in** with a name and a password, by invitation only. There's no sign-up.
- **People in a home**: its owner invites and removes them. They share one home, and each change is signed.
- **The phone app** pairs as before, with a code from **Your phone**. Its offline copy works the same.
- **In and out**: a backup from your computer becomes a home on the server, and "Download everything" brings it back.
- **A container** with a certificate of its own, in `deploy/`.

## How homes are kept apart
Each home is a folder with its own git repository, SQLite file and photos, and its own copy of the app in memory. A request is given to one
home by the account or the phone key it came with. Nothing in a request names a home, so nothing in it can name another one.

## API
All under `/api/account`, only on a server.

| Call | What it does |
|---|---|
| `POST sign-in`, `POST sign-out` | A session in an `HttpOnly` cookie: 30 days after the last use, 180 days at most |
| `POST join` | Uses up an invitation: `{code, login, name, password}` |
| `GET` | Who you are, and the people in your home |
| `POST password` | Signs out every other browser |
| `POST invites`, `DELETE people/{id}` | For the owner. Removing someone also removes the phones they paired |
| `GET export` | For the owner: the whole home as one file |

`GET /api/health` says `"hosted": true`. An unknown caller gets `401 signed_out`. What works on the server's own files, or has it send
something to an address you give, answers `403 not_hosted`: admin, storage, backups, sync, reminder webhooks, the labels' address.

## Limits
20 tries in 10 minutes from one network for signing in, joining and pairing, and 30 for one name. 25 MB for a request, 50 megapixels for a picture (a JPEG may have more), 5 GB for a home. Photos that nothing uses go each night.
24 homes ready at once; the next one closes the one that was idle longest.

## Not yet
- It runs nowhere. A host, a name and the first start are the owner's.
- Mail: so no "forgot my password" by yourself (whoever runs the server gives a new one), and invitations are links you send.
- A list of open invitations. Deleting an account or a home from the app, a second step when signing in, and signing in through gatehouse (013).
- Homes aren't encrypted on the server: whoever runs it can read them.
- More than one server at a time.

## Scenarios

### SC-065-01 Nobody gets in without an invitation
Then  without a session or a key every call but health answers 401, and an invitation works once, for a week

### SC-065-02 Signing in is hard to guess and easy to end
Then  a wrong name and a wrong password look the same, guessing is slowed down, a new password ends the other sessions, and what's kept on
      disk opens nothing

### SC-065-03 Two homes never meet
Then  another home's things, photos, changes and phones answer as if they didn't exist, also when many ask at once

### SC-065-04 The server's own files are out of reach
Then  what works on them is refused, no answer says where they are, other sites can't write, and too much is refused

### SC-065-05 The owner decides who lives there
Then  they invite and remove people, and a removed person's sessions and phones stop at once

### SC-065-06 The phone app pairs with a home
Then  a code gives a key for that home only, and a phone can't do what a person signed in can

### SC-065-07 A home moves in and out
Then  a computer's backup becomes a home with its whole history, and comes back as one that `restore` accepts

### SC-065-08 Local is as it was
Then  without `lastseen host` there are no accounts, and none of this is loaded

### SC-065-09 The screens
Then  joining, signing in, inviting, removing and pairing work in a browser, and no page offers what a server doesn't do
