# Handoff

Written December 27, 2026, updated December 28. Shoebox is due **Saturday January 2, 2027, 10:59 AM in Addis Ababa** (midnight Friday in
California). Aim to submit on Friday.

## Where things stand

Shoebox is live at https://http--shoebox-main--default--amin-mohammed-sherif.sprites.app

### Passed on Fly.io, by your own runs

- **Everything in `smoke.sh`, with Tigris as the archive.** Shoebox saves a checkpoint of itself, files photos in the private
  Tigris bucket, makes the public Grandma copy, and restores itself. Strangers and Grandma's copy can't open the bucket.
- Gemini works through the gateway, for `shoebox-main` only. The 12 sample photos now show **real Gemini answers**.
- You scanned a real family photo on your phone, and Gemini dated it right.

### New on December 28, and not on Fly.io yet

- **The front page says what it runs on:** its own Sprite, asleep when idle, the spend limit, which services are connected, and that
  their keys are never on it. The limit shows once `deploy.sh` has set it.
- **Family years.** Enter births and weddings. Fixed rules check every date against them and against the type of print. Part of a range
  that can't be right is left out, and the page says why. A wedding year is only offered, since it may be another wedding.
- **Looking again.** After you accept Grandma's fix, up to three similar unsure photos get a suggested range, for you to accept or
  dismiss. That is a plain rule and free. If you tick the box, Gemini does it in one request, with words and no pictures.
- **Questions for Grandma.** Up to three, picked without Gemini, first on her next link. **Run it now** works at once. The weekly run
  needs step 8 below.
- **What Shoebox remembers,** and under each photo how it got its date.
- **Link previews,** with a picture of the page and a public domain photo.
- **Long jobs hold the Sprite awake until they end.** Before, they asked for 5 or 10 minutes once, so a slow copy to Box, or a fork with
  many retries, could have outlasted it.
- **Grandma's copy now deletes visitors' photos and drafts** when it first wakes. They used to come along unseen. Unfinished files from
  a broken scan are swept up too.

### Added just before that, and not on Fly.io yet

Run `bash scripts/deploy.sh` once more to put these live. Batches from before that deploy can no longer be undone.

- The table now has the samples that show Gemini at work, with the Whinery family first. Each step shows the piece Gemini enlarged.
- Anyone can try a sample of Grandma's page at `/try/grandma`. Nothing typed there is sent or saved.
- **Watch an Undo** plays an 11 second clip from a practice run, and says so. To use a recording of the real one, save it as
  `shoebox/static/undo.mp4` and change the line under the clip in `undoClip` in `app.js`.
- The headline is now "When was this photo taken?"

### Added earlier, and deployed

- A faded colour print is no longer taken for black and white, and an ordinary 4 by 6 print is no longer called wide. This
  changes "Guess without AI", and "Lift faded colours" can now take a colour cast out of such prints. I tested it on faded
  versions of the samples, not on your own photo. A colour print with nearly all its colour gone can still be mistaken.
- Past corrections were filed under the old descriptions. The first start after the update looks at those photos again.
- Once Gemini has answered, "Guess without AI" goes away and can't replace the answer.
- The caption box shows the whole caption, when saving, when editing and on Grandma's page.
- There is a **Dark** switch at the top of every page, Grandma's included. Light is the default, and each browser remembers its own
  choice. Photos look the same in both. Spacing, field outlines and phone buttons were tidied too.

- **Gemini now works in steps.** It chooses whether to look closer at a corner, check the photos your family has already dated, ask
  for the back, or suggest a question for Grandma. The page shows each step as it happens. It takes at most three looks, then
  must answer. Shoebox runs every step, and Gemini can't save, change or file anything.
- The family check sends dates, captions and kinds of print, never other pictures, and only when you are signed in. The tick box
  says so.

### Still not tested for real

| What | Why it is in doubt | If it fails |
|---|---|---|
| Gemini's steps | Written from Google's published API definition. It has now been tried with the real Gemini on Fly.io, and the real one did not refuse a step | If the steps are refused, it asks one plain question, as before |
| Copying from Tigris to Box later | Needs a working Box account | The files stay in Tigris, and the page offers to try again |
| Box uploads, folders and moves | Written from Box's API docs | Photos wait on the Sprite |
| `prove.sh` | Tested here only against a pretend Fly.io | It says what failed. Paste me the log |
| The weekly schedule | Written from Fly.io's published JavaScript library. I could not open their docs from here | The button still works |
| Looking again with Gemini | The one-request answer has only been tried with a stand-in | It uses the plain rule |
| Your webcam | Tested with a pretend camera | Drag the corners, or upload a phone photo |

### Works, and tested here

209 automatic tests pass on Linux, all with stand-ins:

- Finding, straightening and cleaning a print, and dragging the corners.
- Dates and captions written with ExifTool and read back from the file.
- The catalog, corrections, names, visitor limits, archive folders and the PDF album.
- Box, Tigris or neither: which one is used, the free tier limits, and moving from Tigris to Box, also when it stops
  half way, when an answer gets lost, and after an Undo.
- The public demo with its 12 real sample photos, with the archive and Gemini both down.
- Undo with a real program restart, and Grandma's copy as a separate program.
- `deploy.sh`, `smoke.sh`, `prove.sh` and `weekly.sh`, against a pretend `fly`.
- The fixed rules, looking again, the weekly questions, and that a copy refuses to run them.

I also clicked through it in a real browser: saving to Tigris, making an album, downloading a photo and the move to Box; the
visitor demo at laptop and phone size; and the owner's side at laptop size (scan, date, Grandma's link on a phone-size page,
fixes, Undo, and a pretend camera). I looked at every page of the sample album.

The sample photos run from about 1897 to 1973. Wikimedia Commons marks all 12 as public domain. Each shows its credit and
a link to where it comes from. The "MAY 1973" stamp on the Brooklyn photo is ours, to show stamp reading, and its credit
says so. The pictures of prints lying on a table are made by `scripts/build_demo.py`.

## What to run next

On Windows, use **Git Bash** (it comes with Git for Windows). I could not test the scripts on Windows, so if one
misbehaves, run it in WSL.

**1. Install and sign in**

```bash
# Once, in PowerShell:   iwr https://fly.io/install.ps1 -useb | iex
# Then in Git Bash:
fly version upgrade          # needs 0.5.39 or later
fly auth login
git clone https://github.com/aminsherif/shoebox && cd shoebox
git checkout claude/shoebox-sprite-safety-g0cvvw
```

**2. Set up Tigris** (once, about ten minutes)

*Make the bucket*

1. Make a free account at [storage.new](https://storage.new), or sign in at [console.storage.dev](https://console.storage.dev).
2. Go to **Buckets**, then **New bucket**, then **Start fresh**.
3. Pick a name nobody else has, with small letters, digits and dashes only, such as `shoebox-` and some random letters.
   Leave the tier on **Standard**. Leave the bucket **private**, which is how new buckets start.
4. Click **Create bucket**.

*Make a key that opens only that bucket*

5. Go to **Access Keys**, then **Create New Access Key**. If it asks for an endpoint, keep **Default**.
6. Name it `shoebox`, choose **ReadWrite** and choose only your new bucket. Click **Create**, and leave the page open. The
   secret is shown once.
7. Optional but better: open the key's details and turn **Default allowed operations** off, so it can do nothing outside
   that bucket.

*Give it to the Fly.io gateway, not to Shoebox*

8. In the Fly.io dashboard choose your organization, then **Sprites**, **Connectors**, **Add connector**, **Tigris**.
9. Paste the access key ID and the secret there. They don't go in this repo, on the Sprite, in a command or in chat.
10. Open the connector's access settings. Turn **Allow all sprites** off, set **Name Prefix** to exactly `shoebox-main`, leave
    the labels empty, and save.
11. Leave endpoint restrictions off. Shoebox reads the bucket's list once after an Undo or before moving to Box, and a
    restricted connector refuses lists.

**3. Deploy with the bucket's name.** The name is not a secret. The script remembers it, so later a plain
`bash scripts/deploy.sh` is enough.

```bash
git pull
SHOEBOX_BUCKET=your-bucket-name bash scripts/deploy.sh
```

The script now asks Fly.io for your organization's real name, so the address it checks is the
`amin-mohammed-sherif` one. Step 6 of its output should say "Tigris is connected and the bucket … answers". Your passcode stays the same.
For a new one: `SHOEBOX_NEW_PASSCODE=1 bash scripts/deploy.sh`

**4. Prove it.** This takes a few minutes. It scans one test photo and undoes it. The test files stay in the bucket.

```bash
bash scripts/smoke.sh
```

Look for these lines:

- `Tigris took the raw capture and the finished copy`
- `a stranger gets 403 from …` (any 4xx number is fine: the bucket is private)
- `the copy is told it may not use tigris`
- `same tigris address: main gets 200, the copy gets 403`

If something fails, the details are in the `smoke-output` folder. Paste me the output.

Photos you scanned while nothing was connected are still waiting. Sign in and press **Try now** to send them.

**5. Real Gemini answers for the samples: done**, in commit b6685f9.
`bash scripts/refresh_demo.sh` was run once more, so visitors now see Gemini's steps on the samples too.

**6. Try it as a person.** Open the page, sign in at the bottom, and scan three real prints: one with an orange date
stamp, one with writing on the back, one with neither. Then make Grandma's link, fix a date on your phone, fetch the fix
and accept it. Scan another and press Undo.

**7. Keep the safety proof.** Run it after deploying. It uses Grandma's copy if there is one and leaves it alone, or makes one and
removes it. It asks for your passcode and changes no photo.

```bash
bash scripts/prove.sh
git add demo/safety-proof.log demo/safety-proof.json && git commit -m "Safety proof from the live site" && git push
bash scripts/deploy.sh       # shows the result on the sample of Grandma's page
```

The log leaves out your bucket's name, stored files, connector IDs and her private link. It is saved also when something fails, but the page
only shows a pass. Then check each connector's settings by eye once more, as in step 2, point 10, for **Gemini** as well as Tigris.

**8. The weekly check** (optional). It needs a Sprites API token with full rights, since Fly.io refuses restricted ones here. The
script asks for it, uses it from your computer and forgets it. Don't put it on the Sprite.

```bash
bash scripts/weekly.sh            # Sundays at 9:17 in Addis Ababa. SHOEBOX_WHEN and SHOEBOX_ZONE change that
bash scripts/weekly.sh status     # and "off" to remove it
```

Fly.io may copy a schedule along with a Sprite. On Grandma's copy the command stops at once, and the copy's server refuses it too, but the
copy would still wake for a moment each week. End her link when she is done.

## Left out, and why

- **A public copy that visitors can use.** Shoebox can only copy its whole disk, so a "sample-only checkpoint" of this Sprite would still
  hold your photos and the passcode's hash. A copy also has the label that lets it delete Shoebox's Sprites, it would compete with
  Grandma's copy, and the spend limit doesn't cover it. The log from `prove.sh` on the sample page is the proof instead.
- **The main Sprite blocking the internet on Grandma's copy.** Sprites 2 has such a block, but it can only be set from outside with an
  account token, and one kept on the Sprite would be worse than the problem. You can set it by hand from your computer: see
  `fly sprites network-policy set --help`. The rule that blocks everything is `{"rules": [{"domain": "*", "action": "deny"}]}`. I have not
  tried whether her page still answers with it, so open her link afterwards. A new copy would need it again.

## Submitting

The README has a marked spot for the demo video link near the top. If `prove.sh` passes, add its date to the table
"What backs each claim" too. Judges see the `main` branch first, and it still holds only a two-line README, so bring this
branch into `main` before you share the code.

From the [official page](https://fly.io/hackmas), read December 27:

1. Post about it on X, Bluesky, LinkedIn or Reddit with a short demo, and tag **@flydotio**. A video earns bonus points, they
   say, but doesn't change the score.
2. Fill in [the form](https://docs.google.com/forms/d/e/1FAIpQLSfyfa0GMCBakU0rt54H54aFKYaVroS7R0yL96fNtbItREuRxg/viewform)
   with a code link, a demo link, and a sentence or two on what your agent does. Your repo is private and I have left it that
   way, so a judge who opens the code link would see "not found". Before you submit, ask the organizers how to share a private repo.

The page also lists who can enter, so check that before you submit. Winners are announced January 4 to 7.

For the video, the strongest minute is: hold up a print, watch the year come out, show the date in Windows file
properties, then press Undo and let the page go quiet and come back.

A sentence you could use: *Shoebox is an agent that lives on a Sprite. Hold an old family print up to your webcam and it
cuts it out, works out when it was taken, writes the date into the file and files it in your archive. Undo rewinds the whole
computer, and Ask Grandma forks it into a copy your family can correct but that can't touch your archive.*

## Money

Deploy sets a spend limit of $3.50 a month on the main Sprite, since going over $5 bills the whole month. That limit
does not cover Grandma's copy, so press **End the link** when she is done. Both sleep when nobody is on the page. If the
main Sprite stops because of its limit, the demo goes down with it, so look now and then:

```bash
fly sprites spend-limit shoebox-main
```

To raise it: `SHOEBOX_SPEND=4.50 bash scripts/deploy.sh`

## When Box works

Connect Box in the same place, with the same Name Prefix `shoebox-main`. **Leave the Tigris connector in place.** Then open the
page and sign in.

- New files go to Box from then on.
- Shoebox copies everything from Tigris into the same folders in Box and shows how many are left. If it stops, open the page
  again and it goes on from there.
- A photo gets its Box link only once its file is really in Box. Until then Shoebox still remembers where it is in Tigris.
- Nothing is removed from Tigris. Once the page says "Everything in Tigris is now in Box too", keeping it is up to you.

If Box is connected but not answering, photos wait for Box. They don't go to Tigris instead.

## Staying in the Tigris free tier

You said the free tier is 5 GB and 10,000 writes or lists a month. Shoebox stops by itself at **4 GB** and **8,000**, and the
page says so. Photos then wait on the Sprite. One photo is two or three writes, saving never lists the bucket, and visitors
can fill at most 60 files. Undo can't turn these counts back. Shoebox only counts its own requests, so keep other things out of this account.

## If Undo had to fork

If smoke.sh says "Undo by fork", each Undo makes a new main Sprite from the earlier checkpoint, and the old address sends
people to the new one. The names swap between `shoebox-main` and `shoebox-main-b`. Then:

- Deploy and test the Sprite you are on now: `SHOEBOX_MAIN=shoebox-main-b bash scripts/deploy.sh`, and the same in front of
  `smoke.sh`. The connector prefix `shoebox-main` already covers both names.
- Don't delete the old Sprite while people have its link. The next Undo replaces it.
- After you post the demo link, avoid Undo until judging is over, so the address stays the same.

## Good to know

- **Undo goes back for everyone.** It rewinds the whole computer, so visitors' scans since that batch go too. The page
  warns you first.
- **Undo doesn't cross an update.** After a deploy that changes the program, older batches can't be undone, since that
  would undo the update as well.
- **Nothing is ever deleted from the archive.** After an Undo, Box copies are moved to "Earlier copies". In Tigris they stay where
  they are, and a list of them goes into "Undo history".
- **Grandma's copy holds copies of your family photos.** It can't reach Box, Tigris or Gemini, and shows nothing without her link.
  But it does carry the same label, so it has the same rights to checkpoint, fork or delete Shoebox's Sprites. The program
  never uses them there. Only send the link to people you trust.
- **Visitor limits:** 3 live Gemini calls and 12 scans each a day, 40 calls and 150 scans for everyone, and 60 files in the
  visitors' archive folder. The limit for each visitor uses a cookie and address, so a stubborn person can get around it. The
  daily totals are the real limits.
- **One guess can now be up to four Gemini requests**, or five if the steps fail, so the free quota runs out sooner. The limits above count
  guesses, not requests. If Gemini says the quota is used up, the page gives the rough guess.
- **Gemini is only used when someone ticks the box**, which says that Google may use what is sent.
