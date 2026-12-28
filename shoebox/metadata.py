"""Write the real date and the caption into the JPEG with exiftool, and read them back."""
import json
import re
import subprocess
from pathlib import Path


class DateError(ValueError): pass


DATE = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")


def parse(text: str):
    """'1984', '1984-08' or '1984-08-14' to (year, month or None, day or None)."""
    import datetime
    m = DATE.match(str(text or "").strip())
    if not m: raise DateError("Please give the date as a year, a year and month, or a full date.")
    y, mo, d = (int(x) if x else None for x in m.groups())
    try: at = datetime.date(y, mo or 1, d or 1)
    except ValueError: raise DateError("That date doesn't exist.") from None
    if y < 1826 or at > datetime.date.today() + datetime.timedelta(days=1): raise DateError("The date must be between 1826 and today.")
    return y, mo, d


def taken_at(date_from: str, date_to: str | None = None) -> str:
    """The single moment a photo app will sort by. A year alone becomes 1 July, and a range uses its middle year."""
    y, mo, d = parse(date_from)
    y2 = parse(date_to)[0] if date_to else y
    if y2 < y: raise DateError("The first year must come before the last.")
    if y2 != y: return f"{(y + y2) // 2:04d}:07:01 12:00:00"
    return f"{y:04d}:{mo or 7:02d}:{d or (15 if mo else 1):02d} 12:00:00"


def in_words(date_from: str, date_to: str | None = None) -> str:
    y, mo, d = parse(date_from)
    if date_to and parse(date_to)[0] != y: return f"between {y} and {parse(date_to)[0]}"
    months = "January February March April May June July August September October November December".split()
    if d: return f"{d} {months[mo - 1]} {y}"
    if mo: return f"{months[mo - 1]} {y}"
    return f"about {y}" if date_to is None else str(y)


def clean(text, limit) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\x00-\x1f\x7f]", " ", str(text or ""))).strip()[:limit]


def comment(date_from, date_to, original=None, clues=()) -> str:
    """The note kept inside the file: its date in words, which file in Box is the untouched original, and what gave the date away."""
    return f"Shoebox: date taken is {in_words(date_from, date_to)}." + (f" Untouched original: Box file {clean(original, 300)}." if original else "") + (f" Clues: {clean('; '.join(clues), 300)}." if clues else "")


def recomment(path: Path, text: str):
    r = subprocess.run(["exiftool", "-q", "-q", "-m", "-overwrite_original", f"-EXIF:UserComment={text}", str(Path(path).resolve())], capture_output=True, text=True, timeout=60)
    if r.returncode: raise RuntimeError("exiftool could not write the note: " + r.stderr.strip()[:300])


def write(path: Path, date_from: str, date_to, caption: str, people=(), note=None):
    when = taken_at(date_from, date_to)
    caption = clean(caption, 500); people = [clean(p, 80) for p in people if clean(p, 80)]
    note = note or comment(date_from, date_to)
    tags = {"EXIF:DateTimeOriginal": when, "EXIF:CreateDate": when, "XMP-photoshop:DateCreated": when, "XMP-exif:DateTimeOriginal": when,
            "IPTC:DateCreated": when[:10], "EXIF:ImageDescription": caption, "XMP-dc:Description": caption, "IPTC:Caption-Abstract": caption,
            "EXIF:XPTitle": caption, "XMP-dc:Title": caption, "EXIF:UserComment": note, "EXIF:Software": "Shoebox", "EXIF:Orientation#": 1}
    # Each value is its own argument and no shell is involved, so a caption can't turn into a command.
    args = ["exiftool", "-q", "-q", "-m", "-overwrite_original", "-codedcharacterset=utf8", "-charset", "iptc=utf8"]
    args += [f"-{k}={v}" for k, v in tags.items()]
    for p in people: args += [f"-XMP-iptcExt:PersonInImage={p}", f"-XMP-dc:Subject={p}", f"-IPTC:Keywords={p}"]
    if people: args.append("-EXIF:XPKeywords=" + ";".join(people))
    r = subprocess.run([*args, str(Path(path).resolve())], capture_output=True, text=True, timeout=60)
    got = read(path)
    if r.returncode or got.get("DateTimeOriginal") != when: raise RuntimeError("exiftool could not write the date: " + (r.stderr or "it read back wrong").strip()[:300])
    return when


def read(path: Path) -> dict:
    r = subprocess.run(["exiftool", "-j", "-charset", "iptc=utf8", str(Path(path).resolve())], capture_output=True, text=True, timeout=60)
    return json.loads(r.stdout or "[{}]")[0]
