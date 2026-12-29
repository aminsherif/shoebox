"""The public shelf: the sample photos, checked against one fixed folder in Box.

    python -m shoebox samples        puts the samples there, once (scripts/samples.sh runs it on the Sprite)

Visitors never choose a file or a folder. Box is asked for the folder's list at most once every ten minutes, and only while someone is
on the page. A sample counts as on the shelf only if Box's own fingerprint (SHA-1) of the file is that of the copy in demo/photo, so
nothing else that ends up in the folder can ever be shown.
"""
import threading
import time

from . import config, gateway
from . import shelf as sh
from .box import SAMPLES, passing, sha1
from .db import now
from .papers import ODD

EVERY, SOON = 600, 3               # the second one after a failure that passes, as in inside.py


def expected(demo): return {f"{id}.jpg": (id, sha1((demo.root / "photo" / f"{id}.jpg").read_bytes())) for id in demo.items}


class Samples:
    def __init__(self, demo, db, shelf): self.demo, self.db, self.shelf = demo, db, shelf; self.lock = threading.Lock()

    def show(self):
        """Which samples to show, and where that comes from. If Box can't be read, it is what was found there last time, or all of
        them from the copies here. If none there match, it is all of them too. `answered` tells those apart, and `badge` says it in
        two words: only a list that Box gave on the last try is called live."""
        kept = self.db.get("samples") or {}
        if not 0 <= time.time() - kept.get("tried", 0) < (SOON if kept.get("soon") else EVERY) and self.lock.acquire(blocking=False):      # one visitor asks Box, and nobody else waits
            try: kept = self._read(kept)
            finally: self.lock.release()
        ok, found = bool(kept.get("ok")), [i for i in kept.get("ids") or [] if i in self.demo.items]; live = ok and bool(found)
        return {"from": "Box" if live else None, "answered": ok, "cached": bool(found) and not ok, "badge": "Live Box" if live else "Shoebox’s copies" if ok else "Cached snapshot", "ids": found or list(self.demo.items), "read_at": kept.get("read_at"), "of": len(self.demo.items), "retry": bool(kept.get("soon"))}

    def _read(self, kept):
        kept = {**kept, "tried": time.time()}; self.db.set("samples", kept); kept.update(ok=False, soon=False)      # a failure counts as a try too. Until it is over, others see the last result
        try:
            if self.shelf.current() == "box":
                want = expected(self.demo); there = self.shelf.box.files([SAMPLES], timeout=10)
                kept.update(ok=True, read_at=now(), ids=[want[f["name"]][0] for f in there if f["name"] in want and f["sha1"] == want[f["name"]][1]])
            else: kept["soon"] = gateway.quiet()
        except ODD as e: print("samples:", e, flush=True); kept["soon"] = passing(e)
        self.db.set("samples", kept); return kept


def put_up() -> int:
    from . import inside, papers
    from .demo import Demo
    cfg = config.load()
    if (cfg.data / "review.json").exists(): print("samples: this is Grandma's copy, so there is nothing to do here"); return 1
    box, demo = sh.make(cfg, None).box, Demo(cfg.demo); want = expected(demo)
    try:
        there = {f["name"]: f["sha1"] for f in box.files([SAMPLES], make=True)}
        for name, (id, sha) in want.items():
            if there.get(name) == sha: print("  there already  ", name); continue
            if name in there: print("  DIFFERENT      ", name, "- Box has another file with this name. Delete it in Box and run this again"); continue
            box.upload([SAMPLES], name, (demo.root / "photo" / name).read_bytes()); print("  uploaded       ", name)
        whole = inside.put_up(box, demo); got = {f["name"]: f["sha1"] for f in box.files([SAMPLES]) if f["name"] not in (papers.INDEX, papers.GRANDMA)}
    except ODD as e: print("  Box said no:", e); return 1
    right = sum(got.get(n) == sha for n, (_, sha) in want.items()); extra = len(set(got) - set(want))
    print(f"  {right} of {len(want)} samples are in Box and match the copies here.")
    if extra: print(f"  {extra} other file{'s are' if extra != 1 else ' is'} in the folder. Visitors never see {'them' if extra != 1 else 'it'}, but only the samples belong there.")
    print("  Their dated copies, Archive Index.md and Needs Grandma.md are there too." if whole else "  Their dated copies or the two files aren't all there yet.")
    return int(right != len(want) or not whole)
