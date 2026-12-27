# Shoebox

**Old prints, filed under the year they were taken.** Amin Sherif's entry for [Fly.io Hack-mas](https://fly.io/hackmas).

Scan a 1936 family photo and every app files it under today. Shoebox works out the real date and writes it inside the
file, so Windows and Google Photos put it where it belongs.

Hold a print up to a webcam, or upload a phone photo of it. Then Shoebox:

1. **Cuts it out.** OpenCV finds the edges and straightens the print. If it isn't sure, you drag four corners.
2. **Dates it.** If you agree, a small Gemini agent takes over. It decides for itself whether to look closer at a corner, check
   what the family has already dated, ask to see the back, or leave a question for Grandma. The page shows each step as it
   happens. It gives a date or a range of years and says what it saw. You confirm or correct it.
3. **Writes it down.** ExifTool puts the date, caption and names into the photo file itself.
4. **Files it.** The untouched capture and the finished copy go to the family's archive, in a folder for each decade. That
   is Box, or a private Tigris bucket when Box isn't connected. The page says which one it is using.
5. **Remembers.** Names and corrections are kept in SQLite and help with the next guess. Names are typed. There is no
   face recognition, and the clean-up only changes colour and contrast, so no face is ever redrawn.

## What the Sprite does

- **Undo is a time machine.** Shoebox saves a checkpoint of its own computer before each batch. Undo rewinds the whole
  computer, and the page waits and reconnects by itself.
- **Ask Grandma is a second computer.** Shoebox forks itself into a review copy with its own public link. The
  archive is granted by Sprite name, so the copy can't open it even though it is an exact copy. She fixes dates and names there,
  and the owner chooses which fixes to bring home.
- **No keys on the machine.** Box, Tigris and Gemini go through the Sprites connector gateway.
- **It sleeps** when nobody is on the page.

[HANDOFF.md](HANDOFF.md) says what has been tested, and what has not been tested on Fly.io yet.

## Run it on your own computer

You need Python 3.10 or later and [ExifTool](https://exiftool.org). Box, Tigris, Gemini and Sprites are replaced by stand-ins.

    python -m venv .venv
    .venv/bin/pip install -r requirements-dev.txt        # Windows: .venv\Scripts\pip
    .venv/bin/python -m shoebox                          # http://127.0.0.1:8080, passcode "shoebox"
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
| `shoebox/shelf.py`, `box.py` | choosing Box or Tigris, remembering which one has each file, and copying from Tigris to Box |
| `shoebox/undo.py`, `review.py`, `sprite.py` | rewinding, the review copy, and talking to the Sprite |
| `shoebox/static/` | the pages, in plain HTML and JavaScript |
| `demo/` | the public domain sample photos, with credits in `photos.json` |

The fonts in `shoebox/static/fonts` and `shoebox/fonts` are under the SIL Open Font License, included beside them.
