"""The sample timeline on the front page: change a line, see the difference, approve it, and the real rules date the samples again.

It works on the text the page sends and keeps nothing, so each visitor has a copy of their own that ends with the tab. It never
reads or writes Box, and never asks Gemini. The years, and who is in which photo, are made up. Gemini's ranges are the real saved ones.
"""
import difflib
import functools
import time

from . import imaging, papers, rules
from .archive import Refused
from .metadata import in_words

MOST = 4000                        # letters in the file
IN = {"proctor-family": ["The baby"], "lee-county-wagon": ["The girl in the wagon"], "logging-camp": ["The boy on the log"]}      # described, never named: these were real people
BABY, GIRL, BOY = "- The baby: 1939", "- The girl in the wagon: 1931", "- The boy on the log: 1921"
PRESETS = [{"label": "Fix the wrong year (1938 → 1931)", "lines": [GIRL]}, {"label": "Add the baby, born in 1939", "lines": [BABY]},
           {"label": "Do both, and add the boy", "lines": [BABY, GIRL, BOY]}, {"label": "Make a typo, and see it caught", "lines": ["- The baby: 19x9"]}]


def words(r): return str(r[0]) if r[0] == r[1] else f"{r[0]} to {r[1]}"


class Ripple:
    def __init__(self, demo): self.demo = demo

    @functools.cached_property
    def _looks(self): return {id: imaging.look_of(imaging.open_image((self.demo.root / "photo" / f"{id}.jpg").read_bytes(), 1 << 30, 1 << 30)) for id in self.demo.items}

    def _now(self, id, facts):
        g = self.demo.items[id]["guess"]; r = g["from"], g["to"]
        return tuple(rules.check(facts, self._looks[id], *r, IN.get(id, ()), g["caption"])["narrow"] or r)

    def _photo(self, id, now, **more):
        i = self.demo.items[id]; a, b = int(i["date_from"][:4]), int((i.get("date_to") or i["date_from"])[:4]); holds = lambda r: r[0] <= b and a <= r[1]
        return {"id": id, "caption": i["caption"], "thumb": f"/demo/thumb/{id}.jpg", "who": IN.get(id, []), "known": in_words(i["date_from"], i.get("date_to")), "before": words(now), "held": holds(now),
                **{k: v for k, v in more.items() if k != "after"}, **({"after": words(more["after"]), "holds": holds(more["after"])} if more.get("after") else {})}

    def start(self):
        text = (self.demo.root / "Family timeline.md").read_text(encoding="utf-8"); facts = list(papers.read(text).values())
        return {"text": text, "presets": PRESETS, "photos": [self._photo(id, self._now(id, facts)) for id in IN], "of": len(self.demo.items)}

    def run(self, was, text, approve):
        """The difference between two versions of the file, and with `approve` what it does to the samples."""
        if not isinstance(was, str) or not isinstance(text, str): raise Refused("I didn't understand that.", 400)
        if max(len(was), len(text)) > MOST: raise Refused(f"That's too long for the sample. I read up to {MOST} letters here.", 400)
        looks = self._looks; began = time.perf_counter()
        old, new = papers.read(was), papers.read(text)
        changes = [{"who": (new.get(k) or old[k])["who"], "kind": k[0], "was": old[k]["year"] if k in old else None, "now": new[k]["year"] if k in new else None} for k in dict.fromkeys([*new, *old]) if old.get(k, {}).get("year") != new.get(k, {}).get("year")]
        out = {"changes": changes, "diff": [l for l in difflib.unified_diff(was.splitlines(), text.splitlines(), n=1, lineterm="") if l.strip() and not l.startswith(("---", "+++", "@@"))]}
        if approve:
            a, b, photos = list(old.values()), list(new.values()), []
            for id, i in self.demo.items.items():
                g = i["guess"]; now = self._now(id, a); r = rules.again(a, b, looks[id], now, (g["from"], g["to"]), IN.get(id, ()), g["caption"])
                if not r or r[0] == now: continue
                photos.append(self._photo(id, now, after=r[0], why=r[1], change="clash" if not r[0] else "narrowed" if r[0][1] - r[0][0] < now[1] - now[0] else "widened"))
            out.update(photos=photos, narrowed=sum(p["change"] == "narrowed" for p in photos), checked=len(self.demo.items), ai_calls=0)
        return {**out, "ms": round((time.perf_counter() - began) * 1000, 2)}
