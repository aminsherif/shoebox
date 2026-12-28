"""The "To date" folder in Box: photos the owner drops there wait to be dated here, one at a time.

Nothing is ever changed in the folder. The connector can't move a file out of it, so the catalog remembers which ones are done.
It is read only when the owner opens the page or presses a button.
"""
from . import metadata
from .archive import Refused
from .box import TO_DATE, sha1
from .gateway import ServiceError
from .imaging import HEIC

SHOW = 20


class ToDate:
    def __init__(self, cfg, db, shelf): self.cfg, self.db, self.shelf = cfg, db, shelf

    def _box(self):
        if self.shelf.current() != "box": raise Refused("Box isn't connected right now.")
        return self.shelf.box

    def _why_not(self, f):
        """What is wrong with a file, going by its name and size. The picture itself is checked when it is opened."""
        end = f["name"].rpartition(".")[2].lower()
        if end in ("heic", "heif"): return HEIC
        if end not in ("jpg", "jpeg", "png", "webp"): return "Not a photo I can open. I take JPEG, PNG and WebP."
        if int(f["size"]) > self.cfg.max_upload: return f"Bigger than {self.cfg.max_upload // 1048576} MB. Please put a smaller copy there."

    def _done(self): return {(r["box_id"], r["sha"]) for r in self.db.all("select box_id, sha from picked k join photos p on p.id=k.photo_id where p.status='saved'")}

    def is_done(self, photo_id):
        """Whether the same file was saved already, through another draft."""
        k = self.db.one("select box_id, sha from picked where photo_id=?", photo_id); return bool(k) and (k["box_id"], k["sha"]) in self._done()

    def look(self):
        done = self._done()                                        # by contents too, so a new picture under an old name counts as new
        left = [f for f in self._box().files([TO_DATE], make=True) if (f["id"], f["sha1"]) not in done and not f["name"].startswith(".")]
        rows = sorted(({"id": f["id"], "name": metadata.clean(f["name"], 120), "why": self._why_not(f)} for f in left), key=lambda r: bool(r["why"]))
        good = sum(not r["why"] for r in rows)
        return {"waiting": good, "others": len(rows) - good, "items": rows[:SHOW]}

    def open(self, id):
        """One photo's bytes, after checking that it really is in the folder. The connector could reach the whole Box account, so this has to."""
        box = self._box()
        try: f = box.info(str(id))
        except ServiceError as e:
            if e.status == 404: raise Refused("That photo isn't in the folder any more. Press Look again.", 404) from None
            raise
        if (f.get("parent") or {}).get("id") != box.folder([TO_DATE]): raise Refused("That photo isn't in the folder any more. Press Look again.", 404)
        if (f["id"], f["sha1"]) in self._done(): raise Refused("That photo is already in the box.")
        if why := self._why_not(f): raise Refused(why, 400)
        data = box.get(f["id"], self.cfg.max_upload)
        if sha1(data) != f["sha1"]: raise Refused("The photo didn't come over whole. Please try again.", 502)
        return f, data

    def opened(self, photo_id, f): self.db.insert("picked", photo_id=photo_id, box_id=f["id"], sha=f["sha1"])
