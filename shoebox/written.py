"""Does the writing on a print really say this date?

Gemini copies the writing, and beside it gives the date it took from it. Only the part of that date that the copied writing says counts as
exact: "'84 8 14" gives a day, "Aug 84" a month, "Summer 1962" a year, and "Happy birthday" nothing at all. No AI in here.
"""
import re
import unicodedata

from .metadata import parse

MONTHS = "january february march april may june july august september october november december".split()
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "- - twenty thirty forty fifty sixty seventy eighty ninety".split()
NTH = "- first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth".split()
NTH += [f"twenty {n}" for n in NTH[1:10]] + ["thirtieth", "thirty first"]
GAP = r"[\W_]{0,3}"
ETHIOPIAN, WESTERN = re.compile(r"ዓ\W{0,2}ም|\bE\.\s?C\b|\d\s*EC\b"), re.compile(r"እ\W{0,2}ኤ\W{0,2}አ")
# Numbers that are no part of a date: an age, a street or negative number, a size
OTHER = re.compile(r"\b(?:age|aged|no|nr|number|lot|roll|camp|apt|room|box|photo|print|size|route|highway|grade|class)\b\W{0,3}\d+|#\s*\d+|\d+\s*x\s*\d+|\d+\s*(?:years?|yrs?|cm|mm|months?|weeks?|days?)\b")


def _word(n): return ONES[n] if n < 20 else TENS[n // 10] + (f" {ONES[n % 10]}" if n % 10 else "")
def _numbers(t): return re.findall(r"(?<!\d)\d{1,2}(?!\d)", t)


def _months(t):
    """The months named in it."""
    out = {n for n, m in enumerate(MONTHS, 1) for w in re.findall(r"[a-z]+", t) if w in (m, m[:3]) or m == "september" and w == "sept"}
    return out | ({12} if re.search(r"\b(?:xmas|christmas)\b", t) else set())


def _year(t, y):
    """The year in full, in words, or as its last two digits where those can only be the year."""
    if re.search(rf"(?<!\d){y}(?!\d|['’]?s\b)", t) or re.search(rf"(?<!\d){GAP.join(str(y))}(?!{GAP}\d|['’]?s\b)", t): return True
    c, r = divmod(y, 100); said = " ".join(w for w in re.findall(r"[a-z]+", t) if w != "and"); century = {18: "eighteen", 19: "nineteen", 20: "twenty"}[c]
    spoken = [f"{century} hundred" + (f" {_word(r)}" if r else "")] + ([f"{century} {_word(r)}"] if r > 9 else [f"{century} {o} {_word(r)}" for o in ("oh", "o", "nought")] if r else []) + (["two thousand" + (f" {_word(r)}" if r else "")] if c == 20 else [])
    if re.search(rf"\b(?:{'|'.join(spoken)})\b(?! (?:{'|'.join([*ONES[1:10], *(ONES[10:] + TENS[2:] if not r else [])])})\b)", said): return True
    if re.search(r"(?<!\d)(?:1[89]|20)\d\d(?!\d)", t): return False          # another year stands there in full
    short = f"{r:02d}"
    if re.search(rf"['’‘`´]\s?{short}(?!\d|['’]?s\b)", t): return True
    left = _numbers(OTHER.sub(" ", re.sub(r"\d0['’]?s\b", " ", t))); big = [n for n in left if int(n) > 31]
    if big: return short in big                                             # no day or month is that high
    if len(left) == 1: return left[0] == short and (not _months(t) or short[0] == "0")      # "July 14" is a day
    return len(left) > 1 and short in (left[0], left[-1])


def says(text, date):
    """(the part of `date` that the writing says or None, a range of years or None). The range is for the Ethiopian calendar, whose year
    begins in September: 1976 ዓ.ም. is 1983 or 1984."""
    t = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in str(text or "")[:2000]); y, m, d = parse(date)
    if ETHIOPIAN.search(t) and not WESTERN.search(t):
        for e in map(int, re.findall(r"(?<!\d)(?:1[89]|20)\d\d(?!\d)", t)):
            if y in (e, e + 7, e + 8): return None, (e + 7, e + 8)
    t = t.lower(); year = f"{y:04d}"
    if m and d:                                                             # written as one number, like 19840814
        for form, first in ((f"{y}{m:02d}{d:02d}", True), (f"{y % 100:02d}{m:02d}{d:02d}", True), (f"{m:02d}{d:02d}{y}", False), (f"{d:02d}{m:02d}{y}", False), (f"{m:02d}{d:02d}{y % 100:02d}", False), (f"{d:02d}{m:02d}{y % 100:02d}", False)):
            if re.search(rf"(?<!\d){form}(?!\d)", t): return (date if first or d > 12 or d == m else year), None
    if not _year(t, y): return None, None
    if not m: return year, None
    found, named = re.findall(r"(?<!\d)\d+(?!\d)", t), _months(t); rest = _numbers(t); short = year[2:]
    if year not in found and short in rest: del rest[len(rest) - 1 - rest[::-1].index(short) if rest[-1] == short else rest.index(short)]
    rest = [int(n) for n in rest]
    if named:
        if m not in named: return year, None
    else:
        if m not in rest: return year, None
        if len(rest) > 1 and max(rest[:2]) <= 12 and rest[0] != rest[1] and found[0] not in (year, short): return year, None      # 5/8/84 is May in one country and August in another
        rest.remove(m)
    if not d: return date, None
    said = " ".join(re.findall(r"[a-z]+", t)); nth = re.search(rf"(?<!twenty )(?<!thirty )\b{NTH[d]}\b", said)
    return (date if d in rest or nth else f"{year}-{m:02d}"), None
