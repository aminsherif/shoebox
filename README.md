# Shoebox

## For judges in 60 seconds

**When was this photo taken?** Shoebox is a personal AI agent for old family prints, living on a Fly.io Sprite. It finds the clues in a photo, checks the date against fixed rules,
asks Grandma when it isn't sure, writes the date into the file and files it in the family's own Box.

**[Try it live](https://http--shoebox-main--default--amin-mohammed-sherif.sprites.app)**, no sign-in. If the Sprite is asleep, the first page takes a few seconds.

**Demo video:** _link coming soon_ <!-- replace "_link coming soon_" with [Watch the demo](THE-LINK) -->

1. **[Date a photo live](https://http--shoebox-main--default--amin-mohammed-sherif.sprites.app/#live).** Press **Run it live** and Gemini finds the clue in a 1940 family photo. There are 40 live runs a day for everybody, 2 for each visitor.
   After that you get the saved answer, marked as one. Opening a link never starts a run.
2. **[See Grandma's copy refused](https://http--shoebox-main--default--amin-mohammed-sherif.sprites.app/#proof),** then [try a sample of her page](https://http--shoebox-main--default--amin-mohammed-sherif.sprites.app/try/grandma).
3. **[Look in Box, then Undo](https://http--shoebox-main--default--amin-mohammed-sherif.sprites.app/#inside).** Just below it, [date a practice folder and undo it](https://http--shoebox-main--default--amin-mohammed-sherif.sprites.app/#undo) in your browser. The real thing ran on the live Sprite on December 29, 2026: [read the log](demo/live-batch-undo.log).

With more time: [correct a sample photo's date and approve or dismiss suggestions for similar photos](https://http--shoebox-main--default--amin-mohammed-sherif.sprites.app/#learn). Pinecone searches the public samples there, and nothing is saved. Or [fix a planted wrong year](https://http--shoebox-main--default--amin-mohammed-sherif.sprites.app/#ripple), or [search the samples](https://http--shoebox-main--default--amin-mohammed-sherif.sprites.app/#similar) with Pinecone.

| Connector | What it does here |
|---|---|
| Gemini | looks at the photo, chooses where to look closer, and gives a date with its clues |
| Box | the family archive: untouched originals, dated copies by decade, and files the family can read |
| Pinecone | finds similar photos from descriptions in words, also to suggest dates after Grandma's correction. It never gets a picture, and never a visitor's photo |
| Deepgram | writes out Grandma's voice notes on the main Sprite, so the owner can check the date she says |
| Tigris | the fallback archive, only when Box isn't connected |

**The fork proof:** Grandma gets a forked copy of the whole computer. On December 29, 2026, a real one was refused by Gemini, Box, Pinecone, Tigris and Deepgram (403 from all five), while the main Sprite was allowed through to each.
Both have a deny-all network policy, and no API key is on either. [Read the proof](demo/fork-proof.log) ([JSON](demo/fork-proof.json)).

![Shoebox dating an old family photo. Gemini chose to look closer at the calendar on the wall, read "Greetings 1940" on it, and gave 1940 as the date.](docs/shoebox.jpg)

<sub>Gemini chose to zoom in on the calendar on the wall, and read the year off it. The photo is a public domain sample from 1940, and
the answer is a real one, saved earlier.</sub>

More proof: [how good the dates are](#how-good-are-the-dates) (9 of 12 right, misses shown), [the test and live run behind each claim](#what-backs-each-claim),
[known limits](#known-limits), and [SETUP.md](SETUP.md) to run your own.

## Why this needs Sprites

Shoebox lives on a [Fly.io Sprite](https://sprites.dev), a small computer that can save itself, rewind and be copied. These parts
of it would be hard to build anywhere else:

- **Grandma gets her own copy of the computer.** Shoebox copies its whole Sprite and gives the copy a private link. She fixes
  dates and names there on her phone. The copy can't open the family archive, and nothing changes at home until the owner
  accepts her fixes. If talking is easier than typing, she can record a voice note. Grandma's copy still holds no keys; the main Sprite transcribes.
- **One answer helps other photos.** When the owner accepts a date she typed or said, Pinecone finds photos with similar descriptions, and
  Shoebox suggests years for up to three that are still unsure. Each waits for its own yes. An accepted one gets a new dated copy in the right decade, and Undo takes it back here.
- **Undo rewinds the computer.** Shoebox saves a checkpoint of its own Sprite before each batch of photos. Press Undo and the
  whole machine, program and catalog together, goes back to that moment. The page waits and reconnects by itself.

All of this needs the owner's passcode. Without it, you can still [try a sample of Grandma's page](https://http--shoebox-main--default--amin-mohammed-sherif.sprites.app/try/grandma)
and [date and undo a practice folder](https://http--shoebox-main--default--amin-mohammed-sherif.sprites.app/#undo) on the live site, above a record of what the live Sprite did. Her page there is only a sample and copies nothing: just the owner's
**Ask Grandma** button copies a real Sprite, and that copy is deleted when the owner ends the link. **The clip of the owner's screen there is practice:**
it was recorded on one computer with stand-ins, not on the live Sprite. There is no public Undo, because it goes back for everyone.
<!-- UNDO CLIP: for a live recording, replace shoebox/static/undo.mp4 and undo.webp, change UNDO_CAPTION in shoebox/shell.py, and change the sentence above. -->

### What it uses, and for what

| Sprites feature or connector API | What Shoebox does with it |
|---|---|
| Sprite checkpoint and restore | saves the whole computer before a batch, and Undo puts it back |
| Sprite fork | gives Grandma her own copy, deleted when the owner ends her link |
| Deny-all network policy | neither computer can reach any outside website |
| Sprites connectors | add each key outside the Sprite, and are set to answer the main Sprite only |
| Sleep when idle | nothing runs while nobody is here. A long batch keeps the Sprite awake only until it is done |
| Box API 2.0, folders and files | lists, adds, reads and updates files, and checks each one by its SHA-1 |
| Gemini `generateContent` | looks at the photo, and chooses where to look closer |
| Deepgram `/v1/listen`, Nova-3 | writes out Grandma's voice notes in English or Amharic, once the owner has fetched them |
| Pinecone records with integrated embedding, and search | gets descriptions in words, never pictures, turns them into vectors itself and finds the closest |
| Tigris, S3 files | the fallback archive when Box isn't connected |

## Why Box

The family's photos shouldn't be locked inside Shoebox. They are kept in the owner's own [Box](https://www.box.com) account, in plain
folders that anyone in the family can be shown without this program:

- **Untouched originals, and finished photos** with a folder for each decade.
- **A "To date" folder.** Drop photos in it from any device, then press **Date the whole folder**. After one yes to Gemini and one
  checkpoint, the agent works through up to ten photos and brings back one list: ready, needs your corners, or ask Grandma. Nothing is
  filed before **Accept all**. It waits out Gemini's limit per minute, up to six
  times. You can change a date right in the list. At the daily limit it stops, and the rest keep waiting. The originals stay as they are.
- **Family timeline.md,** agent memory you can edit. It is a plain file with birth and wedding years. Change it in Box, press **Sync from
  Box**, and Shoebox shows the difference for review. Only after a yes does it check every photo against the new years and suggest better dates,
  without asking Gemini.
- **Family record.md,** agent memory you can read. It lists every photo with its date, caption, names and how the date was found. Shoebox
  writes it, so corrections go in the timeline or on the page.
- **Needs Grandma.md,** the photos that are still unsure: what Gemini enlarged, its clues, and a question that could settle each one.
  Relatives can write answers in it. Once someone has, Shoebox leaves the file alone, and doesn't read it either.
- **Archive Index.md,** a ledger. For each untouched original it gives the Box file ID and SHA-1, the dated copy that came from it, the date
  in that file, and why. Shoebox never writes over a version somebody changed.
- **No lock-in.** `python -m shoebox sync --from-box` makes the catalog again from the Shoebox folder alone, with 0 AI calls. Every photo is
  checked against its fingerprint. Add `--check` to try it in a temporary folder. Past corrections, each photo's history and the details
  of Gemini's answers were never in Box, so they don't come back.
- **The real date in Box too.** Box gets the date as the file's `content_created_at`, but only from 1970 on. Box refuses anything earlier (400),
  so for older prints Shoebox leaves the field out, and the date is only inside the photo. After each upload Box's SHA-1 must be ours. The
  dated copy also names its original by Box file ID, with a line of clues.
- **A public shelf** with the 12 public domain samples. At most once every ten minutes, while someone is on the page, Shoebox reads the
  shelf's list from Box and shows only the samples whose fingerprint there is that of the copy in this repository. The picture itself is
  then sent from that copy. If Box is down, the page shows what was there last time and
  says **Saved copy** instead of **Live from Box**. If none match, all of them are shown from here.
- **Inside Box** on the front page shows the whole way of a photo with those same samples: the untouched originals, the dated copies by decade,
  `Archive Index.md` and `Needs Grandma.md`. All of it is made from this repository's 12 sample IDs. Box is asked only for file names and
  SHA-1 fingerprints, at most once every ten minutes. A part says **Live from Box** only if every file in it matches. It says **Checking Box…** until Box has answered, and **Saved copy** if Box couldn't confirm it.
  The page is sent with the last answer already in it, if that is less than ten minutes old.

Visitors' photos never go to Box. They download theirs, and Shoebox clears it after a day. Grandma's copy can't reach Box at all.

## How it works

1. **Finds the print.** It cuts the print out of the picture and straightens it. If it isn't sure, you drag four corners.
2. **Works out when.** If you agree, a small Gemini agent looks at the photo. It decides for itself whether to look closer at a
   corner or at one detail, check what the family has already dated, ask to see the back, or leave a question for Grandma. It gives a date or a
   range of years and says what it saw. A date read off the print counts as exact only when the writing it copied really says so. If the fixed rules reject that, it gets one more try. You confirm or correct it.
3. **Writes it down.** The date, caption and names go into the photo file itself, so Windows and Google Photos put it under the
   right year, not under today. They need one exact day to sort by, so a year alone is stored as 1 July, and Shoebox still shows only the year.
4. **Checks and remembers.** Fixed rules, with no AI, compare each date with the type of print and with birth and wedding years the
   owner entered. The years stay here. If the rules reject Gemini's first answer, it hears only "too early" or "too late", with its own
   answer repeated. That is a tiny hint about a family year, and nothing more is sent: no year, no name and no reason. When the owner accepts one of Grandma's fixes, Shoebox looks again at up to three similar photos and suggests
   better years. Pinecone finds photos with close descriptions that also have something in common in the catalog, whatever the kind of print, and the rules for each photo still apply. Shoebox also suggests the same kind of print that shares a name, a scan session or words. The family years always win. Once a week it can pick three questions for her. Names and corrections help with the next guess. Names are typed. There is no face recognition, and the
   clean-up only changes colour and contrast, so no face is ever redrawn.
5. **Keeps it safe.** The untouched capture and the finished copy go to the owner's Box, in a folder for each decade. A private
   Tigris bucket is the fallback, used only when Box isn't connected. It is not a second copy.

The Sprite sleeps when nobody is on the page. When it has to start again, the front page goes out first and the rest of the program loads behind it. Gemini and the archive are reached through Sprites connectors, so their keys are
never on the machine.

## How good are the dates?

These are the answers saved with the 12 public domain samples, misses included. `python scripts/accuracy.py` prints this table from
[demo/photos.json](demo/photos.json), and a test fails if the two differ.

| Sample | Known year | Without AI | Gemini | Closer looks | Gemini right? |
|---|---|---|---|---|---|
| Gainesville studio | 1895 to 1905 | 1920 to 1970 (wrong) | 1902 to 1912 | 0 | **partly** |
| Temple yard | 1896 to 1898 | 1900 to 1945 (wrong) | 1890 to 1900 | 1 | yes |
| Warren brothers | 1905 | 1880 to 1940 | 1900 to 1910 | 1 | yes |
| Long beach | 1915 to 1920 | 1920 to 1970 (partly right) | 1920 to 1929 | 1 | **partly** |
| Crystal radio | 1922 | 1920 to 1970 | 1920 to 1925 | 1 | yes |
| Logging camp | 1926 | 1920 to 1970 | 1920 to 1939 | 1 | yes |
| Lee county wagon | 1935 | 1920 to 1970 | 1930 to 1940 | 1 | yes |
| Proctor family | 1940 | 1920 to 1970 | 1930 to 1945 | 1 | yes |
| Whinery family | 1940 | 1965 to 1995 (wrong) | 1940, read off the print | 1 | yes |
| Pie town singing | 1940 | 1972 to 2005 (wrong) | 1950 to 1960 | 0 | **no** |
| Florida trailer | 1966 | 1920 to 1970 | 1965 to 1975 | 1 | yes |
| Brooklyn street | 1973 | 1965 to 1995 | 1973, read off the print | 0 | yes |

Of 12, Gemini got 9 right, 2 partly and 1 wrong, with ranges 9 years wide on average. The guess without AI got 7 right, 1 partly and 4 wrong, and its ranges are 46 years wide.

Gemini took one closer look at 9 of the 12 and none at the other 3. "Partly" means the source only gives a few years, and the range covers some of them. "Closer looks" counts how often Gemini chose to
enlarge a part. The "MAY 1973" on the Brooklyn print was added by us to show
stamp reading, and a calendar in the Whinery photo shows its year. Twelve well-known photos are a demonstration, not a benchmark:
Gemini may have seen some of them before.

## What backs each claim

The tests use stand-ins for Fly.io, Gemini and the archives. The scripts run against the real ones.

| Claim | Automatic test | On the real Sprites |
|---|---|---|
| Grandma's copy can't open the archive | `test_smoke_with_tigris` | `scripts/smoke.sh`, passed December 27, 2026 |
| Her copy is refused by both Gemini and Tigris | `test_the_safety_proof` | `scripts/prove.sh`, passed December 28, 2026. It saves `demo/safety-proof.log` |
| Her copy never uses Box, and Box refuses it | `test_grandmas_copy_never_touches_box`, `test_the_safety_proof` | `scripts/prove.sh`, passed December 28, 2026, in `demo/safety-proof.log` |
| An untouched original in Box is the same after an Undo of an empty batch, and a second file with its name is refused (409) | `test_the_original_for_the_proof` | `scripts/prove.sh`, passed December 28, 2026, in `demo/safety-proof.log` |
| The Box connector lists, adds, reads and replaces files, and refuses to move or rename them | `test_box`, `test_box_reads_and_replaces` | checked by hand |
| Photos wait in "To date" and stay unchanged there | `test_photos_wait_in_box_and_are_dated_one_at_a_time` | by hand, passed December 28, 2026: uploaded, dated, original untouched, a second copy refused (409) |
| A whole folder is dated as drafts with one checkpoint, stops cleanly at a limit or a restart, and files nothing before a yes | `tests/test_folder.py` | passed December 29, 2026 with three photos: one checkpoint, drafts, then filing; limits and restarts were not tried live. In [demo/live-batch-undo.log](demo/live-batch-undo.log) |
| **Checklist:** a live folder batch plus Undo on the real Sprite | the two tests above and below this line and `tests/test_live_batch.py` | passed December 29, 2026: three public samples dated with live Gemini and filed in Box, then Undo restored the catalog; originals in Box unchanged. In [demo/live-batch-undo.log](demo/live-batch-undo.log) and [JSON](demo/live-batch-undo.json). No video of this run was recorded, so the Undo clip is still the practice one |
| After an Undo the whole folder waits again, and Box keeps its originals and the finished copies | `test_nothing_is_filed_before_accept_all_and_undo_makes_them_wait` | passed December 29, 2026, in [demo/live-batch-undo.log](demo/live-batch-undo.log) |
| The sample timeline on the front page uses the real rules, keeps nothing and never touches Box | `test_the_sample_timeline_is_worked_out_by_the_rules`, `test_the_sample_timeline_keeps_nothing` | not run there yet |
| A timeline edited in Box is never written over, and applies only after a yes | `test_sync_shows_first_and_applies_after_a_yes` | by hand, passed December 28, 2026, and an edit not yet synced was not written over |
| The public shelf shows only exact samples, and reads Box at most once in ten minutes | `test_the_public_shelf` | by hand, passed December 28, 2026: 12 of 12 matched |
| Inside Box shows only the public samples, and says live only when Box's fingerprints match | `tests/test_inside.py` | by hand, passed in December 2026: all four parts live from Box |
| The front page is sent before the program has loaded | `tests/test_start.py` | not run there yet |
| Visitors' photos go to no archive | `test_visitors_photos_go_to_neither_archive` | by hand, passed December 28, 2026: downloaded with its date inside, nothing in Box or Tigris |
| Nothing changes at home until the owner accepts | `test_ask_grandma` | by hand, passed December 28, 2026: copied, fixed, accepted, link ended |
| Her voice notes stay on her copy until the owner fetches them, go to Box only after a yes, and are never public | `tests/test_voice.py` | by hand, December 29, 2026: Deepgram transcribed a short synthetic English clip on the main Sprite, as both WebM and M4A, using a temporary catalog and saving nothing to Box. Anonymous requests for voice notes were refused. Amharic transcription and the full trip from Grandma's copy haven't been tested live |
| A date Grandma types or says leads to suggestions for similar photos, never past the family years, and each needs the owner's yes. Her copy can't do it, and the practice on the front page keeps nothing | `tests/test_learn.py` | not run there yet |
| Undo rewinds the whole computer | `test_rewind_restarts_and_reconnects` | a live folder batch of three photos, passed December 29, 2026, in [demo/live-batch-undo.log](demo/live-batch-undo.log). `scripts/smoke.sh` with a photo in it, passed December 27, 2026 |
| The date is really inside the file | `test_full_scan_for_the_owner` | `scripts/smoke.sh`, passed December 27, 2026 |
| The clean-up never redraws a face | `tests/test_imaging.py` | not needed: each pixel changes only by its own old value |
| Visitors never see or send family details | `test_guests_never_send_or_see_family_details` | tests only |
| The rules narrow or flag a guess, and no family year is sent to Gemini | `tests/test_memory.py` | by hand, passed December 28, 2026: an edited year narrowed a date with 0 Gemini calls |
| An answer the rules reject gets one more try, and Gemini hears only "too early" or "too late" | `test_a_rejected_answer_gets_one_more_try_and_only_hears_the_side` | not run there yet |
| Live runs on the samples have their own small daily limit, then show the saved answer | `test_live_runs_have_a_small_limit_and_then_the_saved_answer` | not run there yet |
| Box gets the real date from 1970 on, and an upload counts only if Box's SHA-1 is ours | `test_box_gets_the_real_date_but_never_one_before_1970`, `test_a_file_that_did_not_arrive_whole_is_not_called_filed` | not run there yet |
| Notes someone writes in Needs Grandma.md or Archive Index.md are never written over | `test_what_someone_wrote_there_is_never_written_over` | not run there yet |
| The catalog can be rebuilt from Box alone, with no AI | `test_the_catalog_can_be_rebuilt_from_box_alone` | by hand, passed December 28, 2026: after **Sync from Box** wrote `Archive Index.md`, `sync --from-box --check` on the main Sprite rebuilt 2 of 2 photos with 0 AI calls, and the index came out the same, letter for letter |
| With two Sprites, the front door has no catalog and no signing key, and refuses every owner route | `tests/test_web.py` | not set up yet. `scripts/deploy-split.sh` checks it there |
| The weekly check never runs on a copy | `test_the_weekly_check_never_runs_on_a_copy` | **Run it now** passed on the main Sprite, December 28, 2026, with the schedule off. The refusal on a copy: tests only |
| Similar photos and the search: the index is made once, visitors search only the samples, a visitor's photo is never sent, and only the search stops when Pinecone doesn't answer | `tests/test_similar.py` | by hand, passed in December 2026: 12 samples and 2 family photos in separate namespaces, searches the same as Pinecone's own, and private photos answered 404 to a visitor. Checked again December 29, 2026, in [`demo/pinecone-check.log`](demo/pinecone-check.log) |
| Gemini, Box, Pinecone, Tigris and Deepgram each refuse Grandma's copy (403) | `test_the_safety_proof_with_pinecone`, without Deepgram | a real fork, made with **Ask Grandma** on December 29, 2026, and removed afterwards, in [`demo/fork-proof.log`](demo/fork-proof.log). The main Sprite got through to all five: 200 from Gemini, Box and Pinecone, 404 from Tigris for a file that isn't there, and 400 from Deepgram for an empty test |
| After a failure that passes by itself (502, 503, 504, no connection, or a 500 from the gateway while it can't sign in to Box yet), the open page asks Box or Pinecone again for about 45 seconds, then stops with a **Try again** button. It never repeats a write, a Gemini run or an Undo | `tests/test_retry.py` | not run there yet |
| Opening, reloading or coming back to a link starts no live run and no search, and one click is one run | `tests/test_page.py` | not run there yet |
| Gemini picks its own steps | `test_the_agent_chooses_its_steps` | the saved answers above |

The safety proof, the fork's own check, the later look at the connectors and the separate Pinecone check have a log in [demo/](demo). The Pinecone check was written down from the owner's own look, not by `prove.sh`. The December 27 runs, and the others marked "by hand", left none here.

## Known limits

- **Visitors' uploads are opened on the main Sprite,** the one that holds the family's catalog and photos. Size and type are checked
  first, but a flaw in the image library could be used against it. The optional [front door](#two-sprites-optional) opens and redraws each
  picture on a Sprite that holds nothing, before it goes on. The live site doesn't use it yet.
- **Grandma's copy holds the family's photos, captions, names and family years.** It shows photos only to someone with the private link.
  It carries the same label as the main Sprite, so the platform would let it checkpoint, copy or delete Shoebox's Sprites. The program
  never does that there.
- **The outside internet is blocked by Fly.io, not by Shoebox.** `shoebox-main` has a deny-all network policy (deny *), and a copy inherits it.
  Only the account can change that policy; from inside a Sprite it is read only (403).
- **The spend limit covers the main Sprite only,** not a copy.
- **The Box connector can reach the owner's whole Box account,** not only the Shoebox folder. Shoebox itself only works
  inside that folder, but use a Box account that holds nothing else.
- **Undo doesn't rewind Box.** Copies from an undone batch stay there, and so do years added to the timeline since. Shoebox then shows
  those as changes to accept or leave.
- **Files in Box can't be deleted, moved or renamed through the connector.** That is how the connector works for everyone, not a limit
  Shoebox set. It can still replace a file's contents, which Shoebox does only for its own four text files. After a correction, the older copy stays in its decade folder beside
  the new one, and dated photos stay in "To date". Only the owner can tidy up, in Box.
- **A free Box account keeps one version of a file.** When Shoebox updates one of its text files, the version before is gone.
- **The dates are guesses.** The rules use whole years, and need names to be typed the same way each time. A tinted print or a later
  reprint can fool them.
- **Undo goes back for everyone,** can't cross an update of Shoebox, and never deletes files from the archive.
- **Pinecone holds words about the family's photos, never a picture.** For each finished family photo, its caption, names, date, clues and Box path go to
  the owner's own Pinecone project, in a namespace that visitors' searches never ask. Family years aren't sent. After an Undo the descriptions of photos
  still in the catalog are sent again, and those of undone photos stay in the index, but Shoebox shows only photos that are in its catalog. To remove it all, delete the index in Pinecone's console. Don't connect Pinecone if
  you don't want this: everything else works without it. What someone types in the search box goes to Pinecone too.
- **Voice notes go to Deepgram,** from the main Sprite, when the owner fetches them, whether or not they are accepted later. Her page says so before she
  records. Accepted ones and their words go to `Shoebox/Grandma's voice` in Box. Her browser stops at 60 seconds, but the server only checks the size (3 MB).
  A year she says in English is read from the words by fixed rules, and the owner checks it before it counts. In Amharic the owner writes it down, because it may be in the Ethiopian calendar.
  An Undo takes a fetched recording away here as well, so fetch it again before ending her link.
- **Google may use what is sent to Gemini,** since this uses the free tier. Nothing is sent unless someone ticks the box.

[SETUP.md](SETUP.md) has the setup and operations guide.

## Run it on your own computer

You need Python 3.10 or later and [ExifTool](https://exiftool.org). Box, Tigris, Gemini, Pinecone and Sprites are replaced by stand-ins.

    python -m venv .venv
    .venv/bin/pip install -r requirements-dev.txt        # Windows: .venv\Scripts\pip
    .venv/bin/python -m shoebox                          # http://127.0.0.1:8080, passcode "shoebox" (local runs only)
    .venv/bin/python -m pytest -n 4

## Put it on a Sprite

    bash scripts/deploy.sh      # makes the Sprite, copies the code, prints your passcode once
    bash scripts/smoke.sh       # proves checkpoint, public copy, archive refusal and rewind on the real thing
    bash scripts/pinecone.sh    # once: makes the Pinecone index, fills it and tries one search
    bash scripts/samples.sh     # once: puts the public samples on their shelf in Box
    bash scripts/prove.sh       # saves a log: Gemini, Tigris, Box and Pinecone refuse the copy, and an Undo leaves originals in Box alone
    bash scripts/prove.sh --connectors-only    # only asks the connectors and only reads: no Undo, no checkpoint, no copy made
    bash scripts/weekly.sh      # optional: turns on the weekly questions for Grandma

### Two Sprites (optional)

`bash scripts/deploy-split.sh` puts a second Sprite, `shoebox-web`, in front:

    visitors  ->  shoebox-web: no connectors, no photos, no keys  ->  service grant  ->  shoebox-main: private

The front door serves the page, the samples, the sample timeline and the proof by itself. A visitor's own scan goes on to `shoebox-main`
through one internal service, `vault-api`, which a Sprites 2.0 service grant opens to `shoebox-web` only. Both sides check the same short list
of routes, and no owner route is on it. The owner uses `shoebox-main`'s own private address. Nothing depends on the `x-sprite-name` or
`x-sprite-public-internet` headers, which short addresses don't carry. One Sprite stays the default. This has been tested as two real
programs on one computer, but not on Fly.io yet, so the script checks each promise there and closes `shoebox-main` only when you run it
again with `close`.

**Connectors.** Add these once in the Fly.io dashboard, under Sprites, Connectors. The keys go there and nowhere else.

| Connector | What you need | Status |
|---|---|---|
| Gemini | a free key from [Google AI Studio](https://aistudio.google.com/apikey) | live |
| Pinecone | a free key, optional. [SETUP.md](SETUP.md#set-up-pinecone-optional) | live |
| Deepgram | an API key, optional. It writes out Grandma's voice notes, and only the main Sprite asks it | connected. It has transcribed one short synthetic English clip live, but no real voice note yet |
| Tigris | a **private** bucket, and an access key for only that bucket. Deploy once with `SHOEBOX_BUCKET=its-name` in front | live |
| Box | a Box account with nothing else in it. The free one is enough | live |

In each connector's access settings, set **Name Prefix** to exactly `shoebox-main`, leave **Sprite Labels** empty and turn **Allow all
sprites** off. Grandma's copy is called `grandma-review` and has the same label as the main Sprite, so a label there would let it in.
[SETUP.md](SETUP.md) has the steps one by one.

## Where things are

| | |
|---|---|
| `shoebox/imaging.py` | finding, straightening and gently cleaning a print |
| `shoebox/similar.py` | similar photos and the search, with Pinecone, and its stand-in |
| `shoebox/dating.py` | the Gemini agent and its tools, its stand-in, and the guess without AI |
| `shoebox/rules.py`, `weekly.py` | the fixed rules, and the weekly questions |
| `shoebox/metadata.py` | dates in and out of photo files with ExifTool |
| `shoebox/archive.py` | the catalog of photos |
| `shoebox/shelf.py`, `box.py` | choosing Tigris or Box, remembering which one has each file, and copying from Tigris to Box |
| `shoebox/todate.py`, `papers.py`, `samples.py` | the "To date" folder, the four text files in Box, and the public shelf |
| `shoebox/rebuild.py` | making the catalog again from Box alone |
| `shoebox/inside.py` | Inside Box on the front page, and its files on the public shelf |
| `shoebox/start.py`, `shell.py` | the quick start: the front page first, then the program |
| `shoebox/web.py`, `pages.py` | the optional front door, and the pages that need no catalog |
| `shoebox/folder.py` | dating the whole folder in one batch |
| `shoebox/ripple.py` | the sample timeline and the practice corrections on the front page |
| `shoebox/voice.py` | Grandma's voice notes: checked, kept, transcribed and filed |
| `shoebox/undo.py`, `review.py`, `sprite.py` | rewinding, the review copy, and talking to the Sprite |
| `shoebox/static/` | the pages, in plain HTML and JavaScript |
| `demo/` | the public domain sample photos, with credits in `photos.json`. `scripts/dated.py` makes the dated copies |
| `docs/index.html` | an optional page for GitHub Pages that opens at once and wakes the Sprite |

The fonts in `shoebox/static/fonts` and `shoebox/fonts` are under the SIL Open Font License, included beside them.
Shoebox itself is under the [MIT License](LICENSE).

Made by Amin Sherif for [Fly.io Hack-mas](https://fly.io/hackmas).
