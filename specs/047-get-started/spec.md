# 047: Get started, or explore the sample home

**Repo:** lastseen   **Status:** done (iteration 6, first slice). Scenarios tagged *(manual)* still need a check by hand (T7)   **Date:** 2026-10-03
**Depends on:** 002 (places), 029 (place pickers), 034 (homes), 035 (bulk add), 021/032 (routines), 046 (the week the sample feeds)

## Why
A new lastseen opens on an empty search box. You have to know that places come first (rooms, then furniture, then spots), that
"Bag" and "Gym" are places too, and that routines are what make a week learnable. "Walk me through setting up my house and
my things once, or let me look around with made-up data first, and let me start for real later without a mess."

## What you get
**A first open goes to Get started** (`#/start`), once: a brand-new lastseen (no things, no places) opens it; **Skip**
remembers that in this browser. It's also in the menu and the palette for adding more later.
- **Set up my home**, five steps, each saved as you go:
  1. **Rooms**: Bedroom, Living room, Kitchen, Hall, Bathroom, Study, Garage, Utility room, or your own.
  2. **Furniture** in each room, each with its usual spots (Wardrobe: Top shelf, Hanging rail, Drawer).
  3. **Places you go**: Bag, Car, Office, Gym, School, Parents' place, Locker, or your own. **Save N places** is one commit,
     `place: set up N places` ("You set up 34 places"). A room you already have is reused, never doubled.
  4. **Things**: common ones in groups (every day, documents, tech, home and tools, sport and travel) and your own, each with
     "where is it now" filled in from where such a thing usually starts (keys → Key bowl). **Add N things** is one bulk-add
     commit (spec 035), and each thing also *lives* there (spec 034), so Out of place works from day one. Things you
     already have are shown ticked and not added again.
  5. **Routines** for the places you go (Office, Gym, School, Visit parents) with the things you picked; one commit each.
  Done says what to do next: log changes for a week, then the Assistant page (046).
- **Explore a sample home** loads the invented flat with four weeks of a steady week (office Mon, Tue, Thu mornings; gym
  Mon, Wed, Fri evenings; tennis Saturday mornings), so the map, Today and the Assistant page all have something to show.
  Find shows "You're exploring the sample home. Start your own home…".
- **Start my own home** (only in a sample) puts the sample's world repo aside in `data/set-aside/sample-<time>/` and starts
  empty. It is refused anywhere else: your own history is never set aside.

## Scenarios

### SC-047-01 A whole home is set up in one commit
When  I send rooms, furniture, spots and places you go, parents named by earlier rows' keys
Then  one commit `place: set up 8 places` makes them all, with the right parents, phrases and search costs, and the diary reads "You set up 8 places"

### SC-047-02 Setting up again reuses what exists
When  I send the same rows again, in capitals, then a known room with new furniture
Then  nothing is committed the first time and the ids are the same; the second time only the new furniture is made, inside the existing room

### SC-047-03 A wrong row is refused before anything is written
Then  furniture at Home, a person, a spot in a room, an empty name, a repeated key and an unknown parent are each refused, and HEAD is unchanged
And   `POST /api/setup/places` creates the rows and refuses a body that isn't a list

### SC-047-04 The sample can be left without losing it, and your home never can
Given the sample home loaded through the dashboard's seed
When  I start my own home
Then  the sample's repo, with all its commits, is in `data/set-aside/sample-…/world`, and lastseen is empty (Home, Elsewhere, one commit)
And   doing it again, or in a folder that isn't the sample, is `409 not_sample` and changes nothing

### SC-047-05 The dashboard's sample has a steady week
Then  after `POST /api/admin/seed`, the summary says `sample: true` and the patterns show Office by car and Gym on Mondays and Tennis on Saturdays

### SC-047-06 Choices become requests
Then  rooms, furniture with template spots and places you go become keyed rows, each once; a thing's suggested place is its spot, else its furniture, else its room, else the place it names; things are placed and live there; routines are offered only with things you picked (vitest)

### SC-047-07 Get started in the browser (manual)
At 390 and 1280 px: a fresh lastseen opens Get started; Skip stays skipped; the five steps save; Explore the sample and Start my own home work
