"""The public shelf: the sample photos, checked against one fixed folder in Box.

    python -m shoebox samples        puts the samples there, once (scripts/samples.sh runs it on the Sprite)

Visitors never choose a file or a folder. Box is asked for the folder's list at most once every ten minutes, and only while someone is
on the page. A sample counts as on the shelf only if Box's own fingerprint (SHA-1) of the file is that of the copy in demo/photo, so
nothing else that ends up in the folder can ever be shown.
"""
import threading
import time

from . import config
from . import shelf as sh
from .box import SAMPLES, sha1
from .db import now
from .papers import ODD

EVERY = 600


def expected(demo): return {f"{id}.jpg": (id, sha1((demo.root / "photo" / f"{id}.jpg").read_bytes())) for id in demo.items}


class Samples:
    def __init__(self, demo, db, shelf): self.demo, self.db, self.shelf = demo, db, shelf; self.lock = threading.Lock()

    def show(self):
        """Which samples to show, and where that comes from. Without Box, or if none there match, it is all of
        them, from the copies here. `answered` tells those two apart."""
        kept = self.db.get("samples") or {}
        if not 0 <= time.time() - kept.get("tried", 0) < EVERY and self.lock.acquire(blocking=False):      # one visitor asks Box, and nobody else waits
            try: kept = self._read(kept)
            finally: self.lock.release()
        live = bool(kept.get("ok") and kept["ids"])
        return {"from": "Box" if live else None, "answered": bool(kept.get("ok")), "ids": kept["ids"] if live else list(self.demo.items), "read_at": kept.get("read_at"), "of": len(self.demo.items)}

    def _read(self, kept):
        kept = {**kept, "tried": time.time()}; self.db.set("samples", kept); kept["ok"] = False      # a failure counts as a try too. Until it is over, others see the last result
        try:
            if self.shelf.current() == "box":
                want = expected(self.demo); there = self.shelf.box.files([SAMPLES], timeout=10)
                kept.update(ok=True, read_at=now(), ids=[want[f["name"]][0] for f in there if f["name"] in want and f["sha1"] == want[f["name"]][1]])
        except ODD as e: print("samples:", e, flush=True)
        self.db.set("samples", kept); return kept


def put_up() -> int:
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
        got = {f["name"]: f["sha1"] for f in box.files([SAMPLES])}
    except ODD as e: print("  Box said no:", e); return 1
    right = sum(got.get(n) == sha for n, (_, sha) in want.items()); extra = len(set(got) - set(want))
    print(f"  {right} of {len(want)} samples are in Box and match the copies here.")
    if extra: print(f"  {extra} other file{'s are' if extra != 1 else ' is'} in the folder. Visitors never see {'them' if extra != 1 else 'it'}, but only the samples belong there.")
    return int(right != len(want))
