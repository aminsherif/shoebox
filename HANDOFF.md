# Handoff

Written December 27, 2026. Shoebox is due **Saturday January 2, 2027, 10:59 AM in Addis Ababa** (midnight Friday in
California). Aim to submit on Friday.

## Where things stand

Shoebox is live at https://http--shoebox-main--default--amin-mohammed-sherif.sprites.app

### Passed on Fly.io, by your own run of smoke.sh

- Shoebox saves a checkpoint of itself, makes the public Grandma copy, and restores itself.
- Gemini is connected for `shoebox-main` only, and a live `gemini-3.5-flash-lite` call through the gateway worked.

That was the version **before** Tigris was added. Run `deploy.sh` and `smoke.sh` again for this one.

### New, and not tested on Fly.io yet

**Tigris as the archive when Box isn't connected.** No real file has gone to Tigris so far, and Box has never been
connected. Everything about both is tested here with stand-ins only.

| What | Why it is in doubt | If it fails |
|---|---|---|
| Saving to Tigris through the gateway | Fly.io's page says the connector exists and signs requests itself, but publishes no example of the address. I use the usual S3 one: gateway address, then bucket, then file | deploy.sh says so and prints the connector's own example. Send me that. Photos stay safe on the Sprite and wait |
| **Tigris refuses Grandma's copy** | Same rule as Gemini's: access by name prefix. You set it by hand | smoke.sh says FAIL, and Ask Grandma becomes a page for looking only |
| Copying from Tigris to Box later | Needs a working Box account | The files stay in Tigris, and the page offers to try again |
| Box uploads, folders and moves | Written from Box's API docs | Photos wait on the Sprite |
| Your own webcam and prints | Tested with a pretend camera and drawn prints | Drag the corners, or upload a phone photo |

### Works, and tested here

140 automatic tests pass on Linux, all with stand-ins:

- Finding, straightening and cleaning a print, and dragging the corners.
- Dates and captions written with ExifTool and read back from the file.
- The catalog, corrections, names, visitor limits, archive folders and the PDF album.
- Box, Tigris or neither: which one is used, the free tier limits, and moving from Tigris to Box, also when it stops
  half way, when an answer gets lost, and after an Undo.
- The public demo with its 12 real sample photos, with the archive and Gemini both down.
- Undo with a real program restart, and Grandma's copy as a separate program.
- `deploy.sh` and `smoke.sh`, against a pretend `fly`, with Box, with Tigris and with neither.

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
git checkout claude/shoebox-photo-archive-o9sfqr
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

**5. Get real Gemini answers for the samples** (optional, but better for the demo). The saved answers in the repo were
written by hand, not by Gemini, and the page says only "an answer saved earlier".

```bash
bash scripts/refresh_demo.sh
git diff demo/photos.json     # read them before you keep them
bash scripts/deploy.sh
```

**6. Try it as a person.** Open the page, sign in at the bottom, and scan three real prints: one with an orange date
stamp, one with writing on the back, one with neither. Then make Grandma's link, fix a date on your phone, fetch the fix
and accept it. Scan another and press Undo.

**7. Save the work**

```bash
git add demo/photos.json && git commit -m "Real Gemini answers for the samples" && git push
```

## Submitting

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
- **Gemini is only used when someone ticks the box**, which says that Google may use what is sent.
