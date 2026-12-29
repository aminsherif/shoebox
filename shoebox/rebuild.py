"""Make the catalog again from Box alone:  python -m shoebox sync --from-box

It needs only what anyone finds in the Shoebox folder: Family timeline.md, Archive Index.md, the untouched originals and the dated copies.
Gemini is never asked, and nothing in Box is changed. Photos that are in the catalog already are left as they are.

    --check     do it in a temporary folder and throw that away, to show that it would work

What can't come back, since it was never in Box: past corrections, each photo's own history, and the details of Gemini's answers.
"""
import dataclasses
import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path

from . import box as bx
from . import config, imaging, metadata, papers
from . import shelf as sh
from . import similar
from . import voice as vo
from .archive import Archive, Refused
from .db import Db, now
from .demo import Demo
from .imaging import BadImage

CELL = r" `([^`|]{1,400})` \|"
ROW = re.compile(r"\|" + CELL * 5 + r" (\d{4}-\d\d-\d\d) \| (.{0,900}) \|")
CUT = re.compile(r"- `([^`|]{1,200})`: ((?:[01]\.\d{5},[01]\.\d{5} ?){4}), turned (0|90|180|270), (colours lifted|colours as they were)")
RAW = re.compile(r"(\d{4}-\d\d-\d\d)_raw_([0-9a-f]{16})\.(jpg|png|webp)")
DATED = re.compile(r"(\d{4}(?:-\d\d){0,2})(?:_to_(\d{4}(?:-\d\d){0,2}))?_.*_\d{8}-\d{6}-[0-9a-f]{6}\.jpg")
FILE = r"`([^`|]{1,400})` `([^`|]{1,400})` `([0-9a-f]{40})`"
SAID = re.compile(rf"- `([^`|]{{1,200}})`: {FILE}(?:, in words {FILE})?")
FINISHED_MOST = 60_000_000
ODD = (*papers.ODD, Refused, BadImage, RuntimeError, OSError)


def read(text):
    """The photos in the index. It may have been edited by anyone, so only lines of exactly the expected shape count, and each one is
    checked against the files themselves later on."""
    cuts, rows = {}, []
    for line in text.split("\n"):
        if m := CUT.fullmatch(line): cuts[m[1]] = {"corners": [[float(n) for n in c.split(",")] for c in m[2].split()], "turn": int(m[3]), "clean": m[4] == "colours lifted"}
        elif (m := ROW.fullmatch(line)) and RAW.fullmatch(m[1]) and DATED.fullmatch(m[4]) and re.fullmatch("[0-9a-f]{40}", m[3]):
            rows.append(dict(zip(("raw", "raw_id", "sha", "name", "id", "taken", "why"), m.groups())))
    return [{**r, **cuts[r["raw"]]} for r in rows if r["raw"] in cuts], sum(l.startswith("| `") for l in text.split("\n"))


class Rebuild:
    def __init__(self, cfg, db, box):
        self.cfg, self.db, self.box = cfg, db, box; cfg.photos.mkdir(parents=True, exist_ok=True)
        self.shelf = sh.Shelf(cfg, db, box); self.archive = Archive(cfg, db, self.shelf, None, Demo(cfg.demo)); self.papers = papers.Papers(db, self.shelf, self.archive); self.lists = {}

    def _get(self, f, limit):
        """A file's bytes, only if they are what Box's list says."""
        data = self.box.get(f["id"], limit)
        if bx.sha1(data) != f["sha1"]: raise Refused(f"{f['name']} didn't come over whole")
        return data

    def _there(self, folders, id, name):
        """A file by its ID, but only if it is in that folder under that name. An ID in a text file must not lead anywhere else in the account."""
        key = "/".join(folders)
        if key not in self.lists: self.lists[key] = {f["id"]: f for f in self.box.files(folders)}
        f = self.lists[key].get(id)
        if not f or f["name"] != name: raise Refused(f"{name} isn't in {key} any more")
        return f

    def run(self):
        if self.shelf.current() != "box": raise Refused("Box isn't connected here, so there is nothing to read.")
        out = {"years": 0, "photos": 0, "voices": 0, "had": 0, "wrong": [], "of": 0, "same": None}
        f, text, _ = self.papers._look()
        if f and not self.archive.facts():
            years = papers.read(text).values()
            with self.db.tx():
                for y in years: self.archive.put_fact(y["kind"], y["who"], y["year"])
                self.db.set("timeline", {"id": f["id"], "sha": f["sha1"], "text": text, "state": "filed"})
            out["years"] = len(years)
        f = next((f for f in self.box.files([]) if f["name"].casefold() == papers.INDEX.casefold()), None)
        if not f: raise Refused(f"There is no {papers.INDEX} in Box yet. Shoebox writes it when a photo is saved, or when the owner presses Sync from Box.")
        try: text = self._get(f, papers.BIG).decode()
        except UnicodeDecodeError: raise Refused(f"{papers.INDEX} isn't plain text any more.") from None
        rows, out["of"] = read(text)
        if out["of"] != len(rows): out["wrong"].append(f"{out['of'] - len(rows)} lines in {papers.INDEX} can't be read")
        for r in rows:
            id = RAW.fullmatch(r["raw"])[2]
            if self.db.one("select 1 from photos where id=?", id): out["had"] += 1; continue
            try: self._one(id, r); out["photos"] += 1
            except ODD as e: out["wrong"].append(f"{r['name']}: {e}"); self._drop(id)
        for m in filter(None, map(SAID.fullmatch, text.split("\n"))):
            try: out["voices"] += self._said(*m.groups())
            except ODD as e: out["wrong"].append(f"{m[2]}: {e}")
        out["same"] = self.papers._index() == text
        return out

    def _said(self, raw, *files):
        """One of Grandma's recordings, with its words. It is checked like a new one."""
        id = (m := RAW.fullmatch(raw)) and m[2]; audio, page = files[:3], files[3:]; keep = vo.Voice(self.cfg, self.db, self.shelf, None)
        if not id or not self.db.one("select 1 from photos where id=?", id) or not re.fullmatch(id + r"-[0-9a-f]{12}\.(webm|m4a)", audio[0]) or page[0] and not re.fullmatch(id + r"-[0-9a-f]{12}-[0-9a-f]{8}\.txt", page[0]): raise Refused("it doesn't belong to a photo here")
        got = []
        for name, there, sha in (audio, page) if page[0] else (audio,):
            f = self._there([bx.VOICES], there, name)
            if f["sha1"] != sha: raise Refused("it isn't the file in the index any more")
            got.append(self._get(f, vo.MOST))
        sha = hashlib.sha256(got[0]).hexdigest(); said = vo.HEAD.fullmatch(got[1].decode()) if page[0] else None
        if f"{id}-{sha[:12]}.{vo.check(got[0])}" != audio[0] or page[0] and not said: raise Refused("it isn't what its name says")
        if keep.one(id, sha): return 0
        who, lang, at, text = said.groups() if said else ("", "en", now()[:10], None); keep.keep(id, got[0], "" if who == "a relative" else who, lang)
        self.db.update("voices", keep.one(id, sha)["id"], at=at, status="accepted", heard=text, words=text, filed=json.dumps({k: dict(zip(("name", "id", "sha1"), f)) for k, f in (("audio", audio), ("words", page)) if f[0]})); return 1

    def _drop(self, id):
        if self.db.one("select 1 from photos where id=?", id): self.archive.discard(id)
        else: shutil.rmtree(self.archive.folder(id), ignore_errors=True)

    def _one(self, id, r):
        day, _, ext = RAW.fullmatch(r["raw"]).groups(); a, b = DATED.fullmatch(r["name"]).groups(); taken = metadata.taken_at(a, b); decade = f"{int(taken[:4]) // 10 * 10}s"
        if taken[:10].replace(":", "-") != r["taken"]: raise Refused("its name and its line in the index give different dates")
        raw, done = self._there([bx.RAW], r["raw_id"], r["raw"]), self._there([bx.FINISHED, decade], r["id"], r["name"])
        if raw["sha1"] != r["sha"]: raise Refused("the original isn't the one in the index any more")
        data, dated = self._get(raw, self.cfg.max_upload), self._get(done, FINISHED_MOST)
        img = imaging.open_image(data, self.cfg.max_upload, self.cfg.max_pixels); out = imaging.open_image(dated, FINISHED_MOST, self.cfg.max_pixels)
        d = self.archive.folder(id); d.mkdir(parents=True, exist_ok=True)
        (d / f"raw.{ext}").write_bytes(data); (d / "table.jpg").write_bytes(imaging.to_jpeg(imaging.fit(img, 1600), 85)); (d / r["name"]).write_bytes(dated)
        inside = metadata.read(d / r["name"])                       # the date, caption and names come from the photo file itself
        if inside.get("DateTimeOriginal") != taken: raise Refused("the date inside the file isn't the one in its name")
        people = inside.get("PersonInImage") or []; people = [n for p in (people if isinstance(people, list) else [people])[:40] if (n := metadata.clean(p, 80))]
        self.db.insert("photos", id=id, scope="family", created_at=f"{day}T00:00:00.000+00:00", raw_file=f"raw.{ext}", raw_name=f"raw.{ext}", raw_sha1=r["sha"], corners="[]", confidence=1)
        self.archive.crop(id, r["corners"], r["turn"], r["clean"])
        for f in self.lists[bx.RAW].values():
            if re.fullmatch(re.escape(r["raw"].rpartition(".")[0]) + r"_back\.(jpg|png|webp)", f["name"]): self.archive.add_back(id, self._get(f, self.cfg.max_upload))
        (d / "view.jpg").write_bytes(imaging.to_jpeg(imaging.fit(out, 1600), 88)); (d / "thumb.jpg").write_bytes(imaging.to_jpeg(imaging.fit(out, 480), 85))
        lo, hi = metadata.parse(a)[0], metadata.parse(b or a)[0]; caption = metadata.clean(inside.get("ImageDescription"), 500)
        guess = {"from": lo, "to": hi, "exact": a if len(a) > 4 and not b else None, "how": "index", "by": papers.INDEX, "caption": caption, "clues": [], "steps": [], "why": metadata.clean(papers.bare(r["why"]), 400)}
        refs = [self.shelf._keep("box", f["id"], folders, f["name"], len(x), hashlib.sha256(x).hexdigest()) for f, folders, x in ((raw, [bx.RAW], data), (done, [bx.FINISHED, decade], dated))]
        new = dict(date_from=a, date_to=b, caption=caption, people=json.dumps(people, ensure_ascii=False), finished_file=r["name"], finished_name=r["name"])
        with self.db.tx():
            self.db.update("photos", id, status="saved", taken_at=taken, decade=decade, guess=json.dumps(guess), box_raw=refs[0], box_finished=refs[1], **new)
            self.db.insert("history", photo_id=id, at=now(), why=papers.REBUILT, box_finished=refs[1], **new); self.db.remember_people(people)


def run(args) -> int:
    if "--from-box" not in args or set(args) - {"--from-box", "--check"}: print("Use: python -m shoebox sync --from-box, and maybe --check"); return 2
    cfg = config.load()
    if any((cfg.data / n).exists() for n in ("review.json", "retired.json")): print("sync: this isn't the main computer, so there is nothing to do here"); return 1
    box = sh.make(cfg, None).box; check = "--check" in args
    with tempfile.TemporaryDirectory(prefix="shoebox-check-") as tmp:
        here = dataclasses.replace(cfg, data=Path(tmp)) if check else cfg; db = Db(here.db)
        try: r = Rebuild(here, db, box).run()
        except ODD as e: print("sync:", e); return 1
        finally: db.close()
    print(f"  {r['years']} family years and {r['photos']} of {r['of']} photos were rebuilt from Box alone{', in a temporary folder that is gone again' if check else ''}. 0 AI calls.")
    if r["voices"]: print(f"  {r['voices']} of Grandma's recordings came back too.")
    if r["had"]: print(f"  {r['had']} photos were here already and were left as they are.")
    if not check:
        db = Db(cfg.db)
        try: n = similar.Similar(cfg, db, Demo(cfg.demo), similar.make(cfg)).update()
        except similar.ODD as e: print("  The search index in Pinecone will catch up later:", e)
        else: print("  Pinecone isn't connected, so there is no search index." if n is None else f"  {n} descriptions were sent to the search index in Pinecone.")
        finally: db.close()
    for w in r["wrong"]: print("  NOT REBUILT ", w)
    print(f"  {papers.INDEX}, written again from the rebuilt catalog, is {'the same, letter for letter' if r['same'] else 'different from the one in Box'}.")
    return int(bool(r["wrong"]))
