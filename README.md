# Shoebox

**When was this photo taken?** Hold an old family print up to your webcam and Shoebox works it out, shows you what gave it away,
and writes the date into the photo file.

**[Try it live](https://http--shoebox-main--default--amin-mohammed-sherif.sprites.app)**: no sign-in, and there are sample prints
if you have none nearby.

<!-- DEMO VIDEO: when it is ready, replace the next line with:  **[Watch the demo](PASTE-THE-LINK-HERE)** -->
**Demo video:** coming soon

![Shoebox dating an old family photo. Gemini chose to look closer at the calendar on the wall, read "Greetings 1940" on it, and gave 1940 as the date.](docs/shoebox.jpg)

<sub>Gemini chose to zoom in on the calendar on the wall, and read the year off it. The photo is a public domain sample from 1940, and
the answer is a real one, saved earlier.</sub>

## Why this needs Sprites

Shoebox lives on a [Fly.io Sprite](https://sprites.dev), a small computer that can save itself, rewind and be copied. Two parts
of it would be hard to build anywhere else:

- **Grandma gets her own copy of the computer.** Shoebox copies its whole Sprite and gives the copy a private link. She fixes
  dates and names there on her phone. The copy can't open the family archive, and nothing changes at home until the owner
  accepts her fixes.
- **Undo rewinds the computer.** Shoebox saves a checkpoint of its own Sprite before each batch of photos. Press Undo and the
  whole machine, program and catalog together, goes back to that moment. The page waits and reconnects by itself.

Both need the owner's passcode. Without it, you can still [try a sample of Grandma's page](https://http--shoebox-main--default--amin-mohammed-sherif.sprites.app/try/grandma)
and press **Watch an Undo** on the live site. That clip was recorded on a practice run on one computer.

## How it works

1. **Finds the print.** It cuts the print out of the picture and straightens it. If it isn't sure, you drag four corners.
2. **Works out when.** If you agree, a small Gemini agent looks at the photo. It decides for itself whether to look closer at a
   corner, check what the family has already dated, ask to see the back, or leave a question for Grandma. It gives a date or a
   range of years and says what it saw. You confirm or correct it.
3. **Writes it down.** The date, caption and names go into the photo file itself, so Windows and Google Photos put it under the
   right year, not under today.
4. **Remembers.** Names and corrections help with the next guess. Names are typed. There is no face recognition, and the
   clean-up only changes colour and contrast, so no face is ever redrawn.
5. **Keeps it safe.** The untouched capture and the finished copy go to a private archive, in a folder for each decade.

The Sprite sleeps when nobody is on the page. Gemini and the archive are reached through Sprites connectors, so their keys are
never on the machine.

## What has really been tested

- **On Fly.io:** scanning, dating with Gemini, filing in Tigris, Grandma's copy, and Undo.
- **Archive:** the live site uses a private **Tigris** bucket. **Box** support is written and tested against a stand-in, but it has
  not been tried on a real Box account yet.
- **Gemini's steps:** choosing its own steps has now been tried with the real Gemini on Fly.io.

[HANDOFF.md](HANDOFF.md) has the details.

## Run it on your own computer

You need Python 3.10 or later and [ExifTool](https://exiftool.org). Box, Tigris, Gemini and Sprites are replaced by stand-ins.

    python -m venv .venv
    .venv/bin/pip install -r requirements-dev.txt        # Windows: .venv\Scripts\pip
    .venv/bin/python -m shoebox                          # http://127.0.0.1:8080, passcode "shoebox" (local runs only)
    .venv/bin/python -m pytest -n 4

## Put it on a Sprite

    bash scripts/deploy.sh      # makes the Sprite, copies the code, prints your passcode once
    bash scripts/smoke.sh       # proves checkpoint, public copy, archive refusal and rewind on the real thing

## Where things are

| | |
|---|---|
| `shoebox/imaging.py` | finding, straightening and gently cleaning a print |
| `shoebox/dating.py` | the Gemini agent and its tools, its stand-in, and the guess without AI |
| `shoebox/metadata.py` | dates in and out of photo files with ExifTool |
| `shoebox/archive.py` | the catalog of photos |
| `shoebox/shelf.py`, `box.py` | choosing Tigris or Box, remembering which one has each file, and copying from Tigris to Box |
| `shoebox/undo.py`, `review.py`, `sprite.py` | rewinding, the review copy, and talking to the Sprite |
| `shoebox/static/` | the pages, in plain HTML and JavaScript |
| `demo/` | the public domain sample photos, with credits in `photos.json` |

The fonts in `shoebox/static/fonts` and `shoebox/fonts` are under the SIL Open Font License, included beside them.

Made by Amin Sherif for [Fly.io Hack-mas](https://fly.io/hackmas).
