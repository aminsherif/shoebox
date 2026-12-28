"""Fixed rules that check a date against years the owner entered and against the type of print. No AI, and nothing is sent anywhere."""
import re

KINDS = ("birth", "wedding")
COLOUR = 1940                      # colour prints for ordinary cameras began in the early 1940s
WEDDING = re.compile(r"\b(wedding|bride|groom|bridegroom|married|marriage)\b|ሰርግ|ሙሽራ", re.I)


def couple(who): return {n.strip().casefold() for n in re.split(r"\s+(?:and|እና)\s+|[&,]", who) if n.strip()}


def check(facts, look, lo, hi, people=(), caption=""):
    """What the rules say about the years lo to hi. `narrow` is the part of the range they leave, or None if they change nothing.

    Each line is "clash" (can't be right as it stands), "narrow" (part of the range is ruled out), "maybe" (one year to
    consider, never applied by itself) or "ok"."""
    lines, low, names, used = [], lo, {p.casefold() for p in people}, 0
    say = lambda kind, text, **more: lines.append({"kind": kind, "text": text, **more})
    tone = (look or {}).get("tone", "")
    if "colour" in tone:
        if hi < COLOUR: say("clash", f"This looks like a colour print, and those were rare before {COLOUR}. It may be a later reprint, or tinted by hand.")
        elif lo < COLOUR: low = COLOUR; say("narrow", f"This looks like a colour print, and those were rare before {COLOUR}, so it is probably not earlier.")
    elif tone == "sepia" and lo > 1960: say("clash", "Brown-toned prints like this are unusual after 1960.")
    elif tone == "black and white" and lo > 1995: say("clash", "Black and white prints are unusual this late.")
    for f in facts:
        who, year = f["who"], f["year"]
        if f["kind"] == "birth" and who.casefold() in names:
            used += 1
            if hi < year: say("clash", f"{who} is in it, but was born in {year}.")
            elif lo < year: low = max(low, year); say("narrow", f"{who} is in it, and was born in {year}, so it can't be earlier.")
    if WEDDING.search(caption or ""):
        weddings = [f for f in facts if f["kind"] == "wedding"]; named = [f for f in weddings if couple(f["who"]) & names]
        for f in named:
            used += 1
            if not lo <= f["year"] <= hi: say("clash", f"If this is the wedding of {f['who']}, that was in {f['year']}.")
            elif lo != hi: say("maybe", f"If this is the wedding of {f['who']}, that was in {f['year']}.", year=f["year"])
        inside = [f for f in weddings if lo <= f["year"] <= hi]
        if not named and len(inside) == 1 and lo != hi: say("maybe", f"The wedding of {inside[0]['who']} was in {inside[0]['year']}. Could this be it?", year=inside[0]["year"])
    if not lines: say("ok", "Fits the type of print" + (" and the family years you entered." if used else "."))
    return {"lines": lines, "narrow": [low, hi] if low != lo else None}


def question(facts, lo, hi):
    """Questions that could split a range in two, best first."""
    order = sorted((f for f in facts if lo < f["year"] < hi), key=lambda f: (f["kind"] != "wedding", abs(f["year"] - (lo + hi) / 2)))
    return [f"Was this before or after {f['who']} got married, in {f['year']}?" if f["kind"] == "wedding" else f"Was {f['who']} born yet? That was in {f['year']}." for f in order]
