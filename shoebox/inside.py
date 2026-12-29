"""Inside Box: the way of a photo through Box, shown on the front page with the 12 public samples and nothing else.

Everything shown is made here, from demo/. Box is only asked for file names and fingerprints (SHA-1), in the one public folder. A part is
called live only if every file that belongs to it is in Box and is, byte for byte, the one here. Otherwise the same part is shown as a
saved copy. So nothing that somebody puts in that folder, and no family file, can ever reach the page.

    Shoebox/Public samples/                   the untouched originals. For a family that is "To date"
    Shoebox/Public samples/Finished/1940s/    the dated copies, by decade (demo/dated, made by scripts/dated.py)
    Shoebox/Public samples/Archive Index.md   and Needs Grandma.md, written by the same code as the family's
"""
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import gateway, metadata, papers
from .archive import told
from .box import FINISHED, SAMPLES, passing, sha1
from .db import now
from .papers import GRANDMA, INDEX, ODD

EVERY, SOON = 600, 3               # seconds between two looks in Box, and after one that failed in a way that passes
ABOUT = ["Which untouched original belongs to which dated copy, by its file ID in Box, and why it has that date. These are the public samples.", "The family's own index is a private file."]
SHARED = ["The public samples with only a range of years, what Gemini looked at, and a question that could settle each one.", "The family's own list is a private file."]


def dated_name(i):
    title = re.sub(r"[^\w]+", "-", i["caption"]).strip("-")[:40].strip("-")
    return f"{i['date_from']}{'_to_' + i['date_to'] if i.get('date_to') else ''}_{title}.jpg"


class Inside:
    def __init__(self, demo, db=None, shelf=None):
        self.demo, self.db, self.shelf, self.lock = demo, db, shelf, threading.Lock(); self.made = None

    def rows(self):
        """One for each sample, oldest first, from demo/ alone."""
        if self.made is None:
            out = []
            for c in self.demo.cards():
                i = self.demo.items[c["id"]]; g = i["guess"]; there, copy = (self.demo.root / k / f"{c['id']}.jpg" for k in ("photo", "dated"))
                source = metadata.in_words(i["date_from"], i.get("date_to"))
                out.append({"id": c["id"], "raw": f"{c['id']}.jpg", "sha1": sha1(there.read_bytes()), "file": dated_name(i), "file_sha1": sha1(copy.read_bytes()), "decade": c["decade"], "when": source, "taken_at": c["taken_at"], "date": c["taken_at"][:10].replace(":", "-"),
                            "caption": c["caption"], "thumb": c["thumb"], "range": bool(i.get("date_to")), "why": f"The source says {source}. {told(g, 'Gemini')}", "clues": g.get("clues") or [], "question": g.get("question") or "Do you remember when this was, or who is in it?",
                            "looked": [s["did"] + (f" ({s['why']})" if s.get("why") else "") for s in g.get("steps") or []]})
            self.made = out
        return self.made

    def data(self, r): return (self.demo.root / "dated" / f"{r['id']}.jpg").read_bytes()

    def index(self, ids):
        """Archive Index.md, once Box has given every file its ID. `ids` goes by file name."""
        return papers.index_text([(r["raw"], ids[r["raw"]], r["sha1"], r["file"], ids[r["file"]], r["date"], r["why"]) for r in self.rows()], ABOUT)

    def grandma(self):
        return papers.grandma_text([{"when": r["when"], "caption": r["caption"], "people": [], "saw": r["looked"], "clues": r["clues"], "ask": r["question"], "file": r["file"]} for r in self.rows() if r["range"]], SHARED)

    # ---- what Box says --------------------------------------------------------------------------------------------

    def look(self):
        """Which parts are in Box just as they are here, and the IDs Box gave the files."""
        box, rows = self.shelf.box, self.rows(); top = {f["name"]: f for f in box.files([SAMPLES], timeout=10)}; done = {}
        if top and box.folder([SAMPLES, FINISHED]):
            with ThreadPoolExecutor(4) as pool:
                for files in pool.map(lambda d: box.files([SAMPLES, FINISHED, d], timeout=10), sorted({r["decade"] for r in rows})): done.update({f["name"]: f for f in files})
        ours = lambda there, name, sha: name in there and there[name]["sha1"] == sha
        ids = {**{r["raw"]: str(top[r["raw"]]["id"]) for r in rows if ours(top, r["raw"], r["sha1"])}, **{r["file"]: str(done[r["file"]]["id"]) for r in rows if ours(done, r["file"], r["file_sha1"])}}
        n, m = sum(r["raw"] in ids for r in rows), sum(r["file"] in ids for r in rows); all_ = len(rows)
        return {"to_date": n == all_, "finished": m == all_, "index": n == m == all_ and ours(top, INDEX, sha1(self.index(ids).encode())), "grandma": ours(top, GRANDMA, sha1(self.grandma().encode())), "ids": ids}

    def show(self):
        """For the page. Box is asked at most once in ten minutes, by one visitor, and nobody else waits. A failure that passes, like a 5xx
        after a deploy, isn't kept that long: `retry` tells the open page that it may ask again. The waiting is done there, never here."""
        kept = self.db.get("inside") or {}
        if not 0 <= time.time() - kept.get("tried", 0) < (SOON if kept.get("soon") else EVERY) and self.lock.acquire(blocking=False):
            try:
                kept = {**kept, "tried": time.time()}; self.db.set("inside", kept); kept.update(ok=False, soon=False)
                try:
                    if self.shelf.current() == "box": kept.update(ok=True, read_at=now(), found=self.look())
                    else: kept["soon"] = gateway.quiet()
                except ODD as e: print("inside:", e, flush=True); kept["soon"] = passing(e)
                self.db.set("inside", kept)
            finally: self.lock.release()
        return {**self.view(kept.get("found") if kept.get("ok") else None, kept.get("read_at")), "reading": self.lock.locked(), "retry": bool(kept.get("soon"))}      # reading: ask again in a moment

    def view(self, found=None, read_at=None):
        """The saved copy, and what of it is live."""
        found = found or {}; ids = found.get("ids", {}) if found.get("index") else {}; keep = ("id", "raw", "sha1", "file", "decade", "when", "date", "caption", "thumb", "why", "clues", "question", "looked", "range")
        return {"live": {k: bool(found.get(k)) for k in ("to_date", "finished", "index", "grandma")}, "read_at": read_at, "photos": [{**{k: r[k] for k in keep}, "raw_id": ids.get(r["raw"]), "file_id": ids.get(r["file"])} for r in self.rows()]}


def put_up(box, demo) -> bool:
    """The dated copies and the two files, beside the originals. Run again, it adds only what is missing."""
    it = Inside(demo); ok = True; ids = {f["name"]: f["id"] for f in box.files([SAMPLES])}
    for d in sorted({r["decade"] for r in it.rows()}):
        there = {f["name"]: f for f in box.files([SAMPLES, FINISHED, d], make=True)}
        for r in (r for r in it.rows() if r["decade"] == d):
            f = there.get(r["file"])
            if f and f["sha1"] != r["file_sha1"]: ok = False; print("  DIFFERENT      ", f"{d}/{r['file']}", "- Box has another file with this name. Delete it in Box and run this again"); continue
            ids[r["file"]] = f["id"] if f else box.upload([SAMPLES, FINISHED, d], r["file"], it.data(r), taken=r["taken_at"]); print("  there already  " if f else "  filed          ", f"{d}/{r['file']}")
    if not ok or any(r["raw"] not in ids for r in it.rows()): print("  The two files are written once every photo is there."); return False
    there = {f["name"]: f for f in box.files([SAMPLES])}
    for name, text in ((INDEX, it.index({k: str(v) for k, v in ids.items()})), (GRANDMA, it.grandma())):
        data, f = text.encode(), there.get(name)
        if f and f["sha1"] == sha1(data): print("  there already  ", name)
        elif not f: box.upload([SAMPLES], name, data, papers.KIND); print("  written        ", name)
        elif int(f["size"]) <= papers.BIG and papers.untouched(box.get(f["id"], papers.BIG).decode(errors="replace")): box.replace(f, data, papers.KIND); print("  brought up to date", name)
        else: ok = False; print("  CHANGED        ", name, "- somebody edited it in Box, so it is left alone. Delete it there and run this again")
    return ok
