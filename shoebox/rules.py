"""Fixed rules that check a date against years the owner entered and against the type of print. No AI, and nothing is sent anywhere."""
import datetime
import re

KINDS = ("birth", "wedding")
COLOUR = 1940                      # colour prints for ordinary cameras began in the early 1940s
WEDDING = re.compile(r"\b(wedding|bride|groom|bridegroom|married|marriage)\b|ሰርግ|ሙሽራ", re.I)


def couple(who): return {n.strip().casefold() for n in re.split(r"\s+(?:and|እና)\s+|[&,]", who) if n.strip()}


def check(facts, look, lo, hi, people=(), caption=""):
    """What the rules say about the years lo to hi. `narrow` is the part of the range they leave, or None if they change nothing.

    Each line is "clash" (can't be right as it stands), "narrow" (part of the range is ruled out), "maybe" (one year to
    consider, never applied by itself) or "ok". A clash also says on which "side" the years are: "early" or "late"."""
    lines, low, names, used = [], lo, {p.casefold() for p in people}, 0
    say = lambda kind, text, **more: lines.append({"kind": kind, "text": text, **more})
    tone = (look or {}).get("tone", "")
    if "colour" in tone:
        if hi < COLOUR: say("clash", f"This looks like a colour print, and those were rare before {COLOUR}. It may be a later reprint, or tinted by hand.", side="early")
        elif lo < COLOUR: low = COLOUR; say("narrow", f"This looks like a colour print, and those were rare before {COLOUR}, so it is probably not earlier.")
    elif tone == "sepia" and lo > 1960: say("clash", "Brown-toned prints like this are unusual after 1960.", side="late")
    elif tone == "black and white" and lo > 1995: say("clash", "Black and white prints are unusual this late.", side="late")
    for f in facts:
        who, year = f["who"], f["year"]
        if f["kind"] == "birth" and who.casefold() in names:
            used += 1
            if hi < year: say("clash", f"{who} is in it, but was born in {year}.", side="early")
            elif lo < year: low = max(low, year); say("narrow", f"{who} is in it, and was born in {year}, so it can't be earlier.")
    if WEDDING.search(caption or ""):
        weddings = [f for f in facts if f["kind"] == "wedding"]; named = [f for f in weddings if couple(f["who"]) & names]
        for f in named:
            used += 1
            if not lo <= f["year"] <= hi: say("clash", f"If this is the wedding of {f['who']}, that was in {f['year']}.", side="early" if hi < f["year"] else "late")
            elif lo != hi: say("maybe", f"If this is the wedding of {f['who']}, that was in {f['year']}.", year=f["year"])
        inside = [f for f in weddings if lo <= f["year"] <= hi]
        if not named and len(inside) == 1 and lo != hi: say("maybe", f"The wedding of {inside[0]['who']} was in {inside[0]['year']}. Could this be it?", year=inside[0]["year"])
    if not lines: say("ok", "Fits the type of print" + (" and the family years you entered." if used else "."))
    return {"lines": lines, "narrow": [low, hi] if low != lo else None}


YEAR = r"((?:18[3-9]|19\d|20\d)\d)"
NOT_THIS = re.compile(rf"(?:\bnot|n't|\bnever|\bborn|\bmarried|\bdied)\b(?:\s+[a-z]+){{0,3}}?\s+{YEAR}s?\b")
UNCLEAR = re.compile(rf"\b(?:before|after|until|till|since|by)\s+(?:[a-z]+\s+){{0,2}}{YEAR}")


UNITS = {w: i for i, w in enumerate("one two three four five six seven eight nine".split(), 1)}
TEENS = {w: i for i, w in enumerate("ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), 10)}
TENS = {w: i * 10 for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
DECADES = {w: i * 10 for i, w in enumerate("twenties thirties forties fifties sixties seventies eighties nineties".split(), 2)}
SEP = r"[\s-]+"


def _one(d): return "(?:" + "|".join(sorted(d, key=len, reverse=True)) + ")"


SPOKEN_YEAR = re.compile(
    rf"\b(?P<century>eighteen|nineteen|twenty){SEP}(?:"
    rf"(?P<decade>{_one(DECADES)})|"
    rf"(?P<tens>{_one(TENS)})(?:{SEP}(?P<unit>{_one(UNITS)}))?|"
    rf"(?P<teen>{_one(TEENS)})|"
    rf"(?:oh|o|zero){SEP}(?P<early>{_one(UNITS)})|"
    rf"(?P<hundred>hundred)(?:{SEP}(?:and{SEP})?(?P<after>{_one(TEENS)}|{_one(TENS)}(?:{SEP}{_one(UNITS)})?|{_one(UNITS)}))?"
    rf")\b"
)
NEW_YEAR = re.compile(rf"\btwo{SEP}thousand(?:{SEP}(?:and{SEP})?(?:(?P<tens>{_one(TENS)})(?:{SEP}(?P<unit>{_one(UNITS)}))?|(?P<teen>{_one(TEENS)})|(?P<single>{_one(UNITS)})))?\b")


def digits(t):
    """Deepgram may write a year out: "nineteen forty". Turn years said in English words into digits."""
    def old(m):
        c = {"eighteen": 18, "nineteen": 19, "twenty": 20}[m["century"]]
        if m["decade"]: return f"{c * 100 + DECADES[m['decade']]}s"
        if m["tens"]: n = TENS[m["tens"]] + UNITS.get(m["unit"], 0)
        elif m["teen"]: n = TEENS[m["teen"]]
        elif m["early"]: n = UNITS[m["early"]]
        else:
            n = sum(UNITS.get(w, TEENS.get(w, TENS.get(w, 0))) for w in re.split(SEP, m["after"] or "") if w)
        return str(c * 100 + n)

    def new(m):
        n = TENS.get(m["tens"], 0) + UNITS.get(m["unit"], 0) + TEENS.get(m["teen"], 0) + UNITS.get(m["single"], 0)
        return str(2000 + n)

    return NEW_YEAR.sub(new, SPOKEN_YEAR.sub(old, t))


def spoken(text):
    """The years somebody gives in a sentence, as (from, to), or None unless there is exactly one clear answer. "It was 1935", "between 1930 and
    1934" and "the 1930s" are clear. "Before 1940", "not 1940" and two different years are not. No AI is asked, and a person confirms it."""
    t = NOT_THIS.sub(" ", digits(str(text or "").casefold().replace("’", "'")))
    if UNCLEAR.search(t): return None
    years = {int(y) for y in re.findall(rf"\b{YEAR}\b", t)}; tens = {int(y) for y in re.findall(rf"\b{YEAR}'?s\b", t)}; last = datetime.date.today().year
    m = re.search(rf"\b{YEAR}\s*(?:-|–|to|and|or)\s*{YEAR}\b", t)
    if m and years == {int(m[1]), int(m[2])} and not tens: r = int(m[1]), int(m[2])
    elif len(years) == 1 and not tens: y, = years; near = 2 if re.search(rf"\b(?:about|around|maybe|roughly|circa|perhaps)\s+(?:in\s+)?{y}\b", t) else 0; r = y - near, min(y + near, max(y, last))
    elif len(tens) == 1 and not years and not (y := next(iter(tens))) % 10: r = y, y + 9
    else: return None
    return r if r[0] <= r[1] <= last + 9 and r[0] <= last and r[1] - r[0] <= 30 else None


def learn(facts, look, now, years, people=(), caption=""):
    """New years for a photo dated `now`, suggested from a similar one: (from, to, why the family years changed it), or None if they
    wouldn't help. The rules and the family's own years always win."""
    a, b = years
    if a > b or b - a > now[1] - now[0] or (a, b) == tuple(now): return None
    c = check(facts, look, a, b, people, caption)
    if any(x["kind"] == "clash" for x in c["lines"]): return None
    if c["narrow"]: a, b = c["narrow"]
    return a, b, " ".join(x["text"] for x in c["lines"] if x["kind"] == "narrow")


def beside(now, real, margin): return max(now[0], real[0] - margin), min(now[1], real[1] + margin)      # the part of `now` close to a date somebody was sure of


def rejected(check):
    """"early" or "late" if the rules reject a guess, or None if they don't, or if they disagree on the side."""
    sides = {x["side"] for x in check["lines"] if x["kind"] == "clash"}
    return sides.pop() if len(sides) == 1 else None


def question(facts, lo, hi):
    """Questions that could split a range in two, best first."""
    order = sorted((f for f in facts if lo < f["year"] < hi), key=lambda f: (f["kind"] != "wedding", abs(f["year"] - (lo + hi) / 2)))
    return [f"Was this before or after {f['who']} got married, in {f['year']}?" if f["kind"] == "wedding" else f"Was {f['who']} born yet? That was in {f['year']}." for f in order]


def again(old, new, look, now, guess, people=(), caption=""):
    """The family years changed from `old` to `new`. None if that changes nothing for a photo dated `now`. Else its years, which may be
    the same, and why. The years are None when the change rules out its date.

    If the photo only had the part of its first guess that the old years left, the new ones are tried on the whole guess, so a
    corrected year can also widen it again."""
    left = lambda c, r: tuple(c["narrow"] or r); run = lambda facts, r: check(facts, look, *r, people, caption)
    start = guess if guess and guess != now and left(run(old, guess), guess) == now else now
    was, c = run(old, start), run(new, start); fresh = [x for x in c["lines"] if x not in was["lines"]]
    if was["lines"] == c["lines"]: return None
    if any(x["kind"] == "clash" for x in c["lines"]):
        names = {p.casefold() for p in people}      # a photo dated by a wedding moves along when that wedding's year is corrected
        moved = [n for n in new if n["kind"] == "wedding" and couple(n["who"]) & names and any(o["kind"] == "wedding" and o["who"] == n["who"] and (o["year"],) * 2 == now for o in old)]
        if WEDDING.search(caption or "") and len(moved) == 1: return (moved[0]["year"],) * 2, f"The wedding of {moved[0]['who']} is now {moved[0]['year']} in your family years."
        return None, " ".join(x["text"] for x in c["lines"] if x["kind"] == "clash")
    years = left(c, start); maybe = [x for x in fresh if x["kind"] == "maybe" and x["year"] >= years[0]]
    if len(maybe) == 1: return (maybe[0]["year"],) * 2, maybe[0]["text"]
    return years, " ".join(x["text"] for x in c["lines"] if x["kind"] == "narrow") or "Your family years no longer rule these years out."
