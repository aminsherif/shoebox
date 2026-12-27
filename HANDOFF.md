# Handoff

Written December 27, 2026. Shoebox is due **Saturday January 2, 2027, 10:59 AM in Addis Ababa** (midnight Friday in
California). Aim to submit on Friday.

## Where things stand

Shoebox is built and works on one computer with stand-ins for Box, Gemini and Sprites. **Nothing here has run on Fly.io,
and it has never talked to real Box or real Gemini.** The code follows the Sprites 2 docs and the flyctl source as they
were on December 26. `scripts/smoke.sh` is there to find out whether the real thing agrees.

### Works, and tested here

118 automatic tests pass on Linux, all with stand-ins:

- Finding, straightening and cleaning a print, and dragging the corners.
- Dates and captions written with ExifTool and read back from the file.
- The catalog, corrections, names, visitor limits, Box folders and the PDF album.
- The public demo with its 12 real sample photos, with Gemini and Box both down.
- Undo with a real program restart, and Grandma's copy as a separate program.
- `smoke.sh` itself, against a pretend `fly`, including both fallbacks.

I also clicked through it in a real browser: the visitor demo at laptop and phone size, and the owner's side at laptop size
(scan, date, Grandma's link on a phone-size page, fixes, Undo, and a pretend camera). I looked at every page of the sample album.

The sample photos run from about 1897 to 1973. Wikimedia Commons marks all 12 as public domain. Each shows its credit and
a link to where it comes from. The "MAY 1973" stamp on the Brooklyn photo is ours, to show stamp reading, and its credit
says so. The pictures of prints lying on a table are made by `scripts/build_demo.py`.

### Still needs a real Sprite test

| What | Why it is in doubt | If it fails |
|---|---|---|
| Shoebox checkpoints itself | Documented | Scanning into the family box stops, on purpose. Send me the logs |
| Shoebox **forks itself** | The grant is documented, but I found no published example of a Sprite doing it to itself | Ask Grandma becomes a page for looking only |
| The fork is public straight away | Follows from the label on the public grant | Same |
| **Box refuses the fork** | Documented: access is by name prefix. You set this by hand, so it is easy to get wrong | Ask Grandma becomes a page for looking only |
| Shoebox **restores itself** and the page reconnects | One other project reports doing it | Undo forks from the earlier checkpoint instead |
| Box uploads, folders and moves | Written from Box's API docs | Photos stay safe on the Sprite and wait. "Try now" sends them again |
| Gemini answers and reads date stamps well | Never called. The model name `gemini-3.5-flash-lite` may need changing | You get a rough guess with a note |
| Your own webcam and prints | Tested with a pretend camera and drawn prints | Drag the corners, or upload a phone photo |

`smoke.sh` checks the first five, and that Box takes a photo. It writes down what failed, and Shoebox then uses the
fallback in the last column by itself. Gemini and the webcam are yours to try by hand.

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

**2. Put it on a Sprite.** The free plan allows 3 Sprites in total. Shoebox uses 1, a second for Grandma, and a third only
if Undo has to fork. Check with `fly sprites list` that you have room.

```bash
bash scripts/deploy.sh
```

It prints your page's address and **your passcode, once**. Save it. For a new one: `SHOEBOX_NEW_PASSCODE=1 bash scripts/deploy.sh`

**3. Connect Box and Gemini** in the Fly.io dashboard, under Connectors.

- **Box:** connect your account. Under Access Configuration set **Name Prefix** to exactly `shoebox-main`. Leave labels
  empty and "Allow all sprites" off. This is what keeps Grandma's copy out of your Box.
- **Gemini:** make a free key in Google AI Studio, paste it there, and set the same Name Prefix. Don't put the key in this
  repo or in chat.

**4. Prove it.** This makes one test photo in your Box, which it then undoes. It takes a few minutes.

```bash
bash scripts/smoke.sh
```

If something fails, the details are in the `smoke-output` folder. Paste me the output. Run it again after a fix.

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
   with a code link, a demo link, and a sentence or two on what your agent does. Make sure the repo is public and
   the work is on the branch you link to.

The page also lists who can enter, so check that before you submit. Winners are announced January 4 to 7.

For the video, the strongest minute is: hold up a print, watch the year come out, show the date in Windows file
properties, then press Undo and let the page go quiet and come back.

A sentence you could use: *Shoebox is an agent that lives on a Sprite. Hold an old family print up to your webcam and it
cuts it out, works out when it was taken, writes the date into the file and files it in Box. Undo rewinds the whole
computer, and Ask Grandma forks it into a copy your family can correct but that can't touch your Box.*

## Money

Deploy sets a spend limit of $3.50 a month on the main Sprite, since going over $5 bills the whole month. That limit
does not cover Grandma's copy, so press **End the link** when she is done. Both sleep when nobody is on the page. If the
main Sprite stops because of its limit, the demo goes down with it, so look now and then:

```bash
fly sprites spend-limit shoebox-main
```

To raise it: `SHOEBOX_SPEND=4.50 bash scripts/deploy.sh`

## If Undo had to fork

If smoke.sh says "Undo by fork", each Undo makes a new main Sprite from the earlier checkpoint, and the old address sends
people to the new one. The names swap between `shoebox-main` and `shoebox-main-b`. Then:

- Deploy and test the Sprite you are on now: `SHOEBOX_MAIN=shoebox-main-b bash scripts/deploy.sh`, and the same in front of
  `smoke.sh`. The Box and Gemini prefix `shoebox-main` already covers both names.
- Don't delete the old Sprite while people have its link. The next Undo replaces it.
- After you post the demo link, avoid Undo until judging is over, so the address stays the same.

## Good to know

- **Undo goes back for everyone.** It rewinds the whole computer, so visitors' scans since that batch go too. The page
  warns you first.
- **Undo doesn't cross an update.** After a deploy that changes the program, older batches can't be undone, since that
  would undo the update as well.
- **Nothing is ever deleted from Box.** Undone copies are moved to the "Earlier copies" folder. If Box refuses the move they stay
  where they are, and the page tells you.
- **Grandma's copy holds copies of your family photos.** It can't reach Box or Gemini, and shows nothing without her link.
  But it does carry the same label, so it has the same rights to checkpoint, fork or delete Shoebox's Sprites. The program
  never uses them there. Only send the link to people you trust.
- **Visitor limits:** 3 live Gemini calls and 12 scans each a day, 40 calls and 150 scans for everyone, and 60 files in the
  visitors' Box folder. The limit for each visitor uses a cookie and address, so a stubborn person can get around it. The
  daily totals are the real limits.
- **Gemini is only used when someone ticks the box**, which says that Google may use what is sent.
