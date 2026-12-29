"""Four plain files in Box that the owner can read without Shoebox.

"Family timeline.md" holds the birth and wedding years. The owner may edit it in Box. Shoebox reads it only when asked, shows what
changed and waits for a yes. "Family record.md" says how each photo got its date. Shoebox writes it and never reads it.
"Needs Grandma.md" lists the photos that are still unsure, with a question for each. "Archive Index.md" says which untouched original
belongs to which dated copy, and rebuild.py can make the catalog again from it. Shoebox writes these two as well, but never over one
that somebody changed in Box.

Whatever comes from Box is treated like a stranger's upload: small, plain text, and only lines of the expected shape count.
"""
import hashlib
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor

from . import metadata, rules
from .archive import Refused
from .box import VOICES, sha1
from .gateway import ServiceError
from .shelf import split

TIMELINE, RECORD, KIND = "Family timeline.md", "Family record.md", "text/markdown"
GRANDMA, INDEX = "Needs Grandma.md", "Archive Index.md"
BIG = 3_000_000                    # bytes in the index, a line or two for each photo
LIMIT, MOST = 100_000, 200         # bytes in the timeline, and people in it
HEADS = {"birth": "Births", "wedding": "Weddings"}
REBUILT = "Rebuilt from Box"
START = """# Family timeline

Shoebox checks photo dates against these years. You can edit them here, then press "Sync from Box" in Shoebox.
Keep one name or couple on a line, then a colon and the year. Anything else you write in this file is left alone.

## Births

## Weddings
"""
LINE = re.compile(r"(.+?) ?: ?([0-9]{4})")
ODD = (ServiceError, KeyError, ValueError, TypeError, IndexError)      # Box said no, or said something strange


def _key(kind, who): return kind, re.sub("[A-Z]", lambda m: m[0].lower(), who)      # the same person as in the catalog, which only folds A to Z


def _lines(text):
    """Each line with the list it is in, whether it is a heading, and the (name, year) on it."""
    kind = None
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = metadata.clean(raw, 400); head = line.startswith("#")
        if head: word = line.strip("# ").casefold(); kind = next((k for k, h in HEADS.items() if word in (h.casefold(), h.casefold()[:-1])), None)
        m = LINE.fullmatch(re.sub(r"^[-*+] ", "", line)) if kind and not head else None
        yield raw, line, kind, head, (metadata.clean(m[1], 80), m[2]) if m else None


def read(text) -> dict:
    """The years in the file. A line in the lists that looks like a person but can't be read stops everything, so nobody is dropped by a typo."""
    out, seen = {}, False
    for n, (_, line, kind, head, got) in enumerate(_lines(text), 1):
        seen = seen or bool(head and kind)
        if not got:
            if kind and not head and (re.match(r"[-*+]( |$)", line) or re.search(r"\d{3}", line)): raise Refused(f"I can't read line {n} of the file: \u201c{line[:60]}\u201d. It should look like \u201c- Almaz: 1950\u201d. Nothing was changed.")
            continue
        try: year = metadata.parse(got[1])[0]
        except metadata.DateError as e: raise Refused(f"Line {n} of the file: {e} Nothing was changed.") from None
        if _key(kind, got[0]) in out: raise Refused(f"{got[0]} is in the file twice, on line {n} for the second time. Nothing was changed.")
        out[_key(kind, got[0])] = {"kind": kind, "who": got[0], "year": year}
    if not seen: raise Refused("I can't find the headings \u201c## Births\u201d and \u201c## Weddings\u201d in the file. Nothing was changed.")
    if len(out) > MOST: raise Refused(f"The file has more than {MOST} family years, and that's as many as I can keep. Nothing was changed.")
    return out


def write(text, facts) -> str:
    """The same file with only the years brought up to date, so the owner's own words in it stay."""
    want = {_key(f["kind"], f["who"]): f for f in facts}; out, end = [], {}
    for raw, _, kind, head, got in _lines(text or START):
        if got:
            f = want.pop(_key(kind, got[0]), None)
            if not f: continue
            if (f["who"], str(f["year"])) != got: raw = f"- {f['who']}: {f['year']}"
        out.append(raw)
        if got or head and kind: end[kind] = len(out)
    for kind in HEADS:
        if kind not in end: out += ["", f"## {HEADS[kind]}", ""]; end[kind] = len(out) - 1
    for kind in sorted(HEADS, key=lambda k: -end[k]): out[end[kind]:end[kind]] = [f"- {f['who']}: {f['year']}" for k, f in want.items() if k[0] == kind]
    return "\n".join(out)


def plain(text): return re.sub(r"([\\`*_\[\]<>#|])", r"\\\1", str(text))        # a caption can't turn into a link or a heading


def bare(text): return re.sub(r"\\([\\`*_\[\]<>#|])", r"\1", text)             # the way back from plain()


SEAL = re.compile(r"\n<!-- Written by Shoebox\. If you change this file, Shoebox leaves it alone from then on\. ([0-9a-f]{40}) -->\n")
def seal(text): return f"{text}\n<!-- Written by Shoebox. If you change this file, Shoebox leaves it alone from then on. {sha1(text.encode())} -->\n"


def untouched(text) -> bool:
    """Whether a file still is just as Shoebox wrote it. The seal is in the file itself, so this also works after an Undo."""
    at = text.rfind("\n<!-- Written by"); m = SEAL.fullmatch(text, at) if at >= 0 else None
    return bool(m) and m[1] == sha1(text[:at].encode())


def grandma_text(items, about):
    out = ["# Needs Grandma", "", *about, "", f"{len(items)} photo{'s' if len(items) != 1 else ''}."]
    for i in items:
        out += ["", f"## {i['when'][0].upper()}{i['when'][1:]}", "", f"- Caption: {plain(i['caption']) or 'none yet'}", f"- In it: {plain(', '.join(i['people'])) or 'no names yet'}", f"- What was enlarged: {plain('; '.join(i['saw'])) or 'nothing'}",
                f"- Clues: {plain('; '.join(i['clues'])) or 'none'}", f"- **Question:** {plain(i['ask'])}", f"- File: {plain(i['file'])}"]
    return seal("\n".join(out) + "\n")


def index_text(rows, about, more=()):
    """`rows` have the original's name, file ID and SHA-1, the dated copy's name and ID, the date and why."""
    out = ["# Archive Index", "", *about, "", f"{len(rows)} photo{'s' if len(rows) != 1 else ''} in Box.", "", "| Untouched original | Box file ID | SHA-1 | Dated copy | Box file ID | Date in the file | Why |", "|---|---|---|---|---|---|---|"]
    out += [f"| `{raw}` | `{raw_id}` | `{sha}` | `{name}` | `{id}` | {date} | {plain(why)} |" for raw, raw_id, sha, name, id, date, why in rows]
    return seal("\n".join([*out, *more]) + "\n")


class Papers:
    def __init__(self, db, shelf, archive): self.db, self.shelf, self.archive = db, shelf, archive; self.lock = threading.RLock()

    def state(self): return {"timeline": (self.db.get("timeline") or {}).get("state"), "record": bool((self.db.get("record") or {}).get("sha")),
                             "edited": [n for k, n in (("grandma", GRANDMA), ("index", INDEX)) if (self.db.get(k) or {}).get("edited")]}

    def _find(self, name, id, named=False):
        """The file as Box has it now, or None. By its ID first, so it is still found if someone renamed it. With `named`, a renamed
        one is somebody's own from then on."""
        if id:
            try:
                f = self.shelf.box.info(id)
                if not named or f["name"].casefold() == name.casefold(): return f
            except ServiceError as e:
                if e.status != 404: raise
        return next((f for f in self.shelf.box.files([]) if f["name"].casefold() == name.casefold()), None)

    # ---- the family timeline --------------------------------------------------------------------------------------

    def _kept(self): return self.db.get("timeline") or {}
    def _say(self, state): self.db.set("timeline", {**self._kept(), "state": state}); return state

    def push(self):
        """Bring the file in Box up to date with the years here: "filed", or "waiting" if Box can't be reached. "changed" means it was
        edited in Box and not synced yet, and then it is never written over."""
        with self.lock:
            kept, facts = self._kept(), self.archive.facts(); same = {_key(f["kind"], f["who"]): f["year"] for f in facts}
            text = kept.get("text", "")
            if not text or {k: f["year"] for k, f in read(text).items()} != same: text = write(text, facts)
            data = text.encode()
            try:
                if self.shelf.current() != "box": return self._say("waiting")
                f = self._find(TIMELINE, kept.get("id"))
                if not f: id = self.shelf.box.upload([], TIMELINE, data, KIND)
                else:
                    id = f["id"]
                    if f["sha1"] != sha1(data):
                        if f["sha1"] != kept.get("sha"): return self._say("changed")
                        self.shelf.box.replace(f, data, KIND)
                self.db.set("timeline", {"id": id, "sha": sha1(data), "text": text, "state": "filed"}); return "filed"
            except ODD as e: print("timeline:", e, flush=True); return self._say("changed" if getattr(e, "status", None) in (409, 412) else "waiting")

    def _look(self):
        """The file in Box, and what was changed there since the last sync. Changes made here meanwhile are not in the list, and stay."""
        if self.shelf.current() != "box": raise Refused("Box isn't connected right now, so there is nothing to read.")
        kept = self._kept(); f = self._find(TIMELINE, kept.get("id"))
        if not f: return None, "", []
        big = Refused(f"The file in Box is too big. I read up to {LIMIT // 1000} KB. Nothing was changed.")
        if int(f["size"]) > LIMIT: raise big
        try: data = self.shelf.box.get(f["id"], LIMIT)
        except ServiceError as e:
            if e.status == 413: raise big from None
            raise
        if sha1(data) != f["sha1"]: raise Refused("The file was being changed while I read it. Please try again.")
        try: text = data.decode("utf-8-sig")
        except UnicodeDecodeError: raise Refused("The file in Box isn't plain text any more. Nothing was changed.") from None
        there, base, here = read(text), read(kept["text"]) if kept.get("text") else {}, {_key(f["kind"], f["who"]): f for f in self.archive.facts()}
        year = lambda d, k: d[k]["year"] if k in d else None
        changes = [{"kind": k[0], "who": (there.get(k) or here[k])["who"], "was": year(here, k), "now": year(there, k)}
                   for k in dict.fromkeys([*there, *base]) if year(there, k) != year(base, k) and year(there, k) != year(here, k)]
        if len(here) + sum(c["was"] is None for c in changes) - sum(c["now"] is None for c in changes) > MOST: raise Refused("That's as many family years as I can keep.")
        return f, text, changes

    @staticmethod
    def _token(f, changes): return hashlib.sha256(json.dumps([f["sha1"], changes]).encode()).hexdigest()

    def sync(self):
        """Read the file and say what changed. Nothing is applied. If there is no file yet, it is made."""
        with self.lock:
            f, text, changes = self._look()
            if f and changes: return {"changes": changes, "token": self._token(f, changes), "state": self._say("changed")}
            if f: self.db.set("timeline", {"id": f["id"], "sha": f["sha1"], "text": text, "state": "filed"})
            return {"changes": [], "token": None, "state": self.push(), "made": not f}

    def apply(self, token):
        """The owner said yes to what sync() showed. If the file, or a year here, is different by now, they are asked again. A push()
        has to follow, for whatever was changed here meanwhile."""
        with self.lock:
            f, text, changes = self._look()
            if not f or not changes or token != self._token(f, changes): raise Refused("Something changed since you looked. Please press Sync from Box again.")
            with self.db.tx():
                for c in changes:
                    if c["now"] is None: self.db.run("delete from facts where kind=? and who=?", c["kind"], c["who"])
                    else: self.archive.put_fact(c["kind"], c["who"], c["now"])
                self.db.set("timeline", {"id": f["id"], "sha": f["sha1"], "text": text, "state": "filed"})

    # ---- the family record ----------------------------------------------------------------------------------------

    def _record(self):
        facts = self.archive.facts(); photos = self.db.all("select * from photos where scope='family' and status='saved' order by taken_at, created_at")
        out = ["# Family record", "", "How each photo in Shoebox got its date. Shoebox writes this file again after every change, so please don't keep notes here.", "", f"{len(photos)} photo{'s' if len(photos) != 1 else ''}."]
        decade = None
        for p in photos:
            if p["decade"] != decade: decade = p["decade"]; out += ["", f"## The {decade}"]
            how = self.archive.record(p, facts)[:2]; last = self.db.one("select why, at from history where photo_id=? order by id desc limit 1", p["id"])
            if last and last["why"] != "Scanned": how.append(f"{last['why']} on {last['at'][:10]}.")
            elif (g := json.loads(p["guess"] or "{}")) and (g["from"], g["to"]) != self.archive._years(p): how.append("The owner changed the guess before saving.")
            when = metadata.in_words(p["date_from"], p["date_to"])
            out += ["", f"### {when[0].upper()}{when[1:]}", "", f"- Caption: {plain(p['caption']) or 'none yet'}", f"- In it: {plain(', '.join(json.loads(p['people']))) or 'no names yet'}", f"- How the date was found: {plain(' '.join(how))}", f"- File: {plain(p['finished_name'])}"]
            out += [f"- Grandma's voice: {f['audio']['name']}" + (f" and {f['words']['name']}" if "words" in f else "") + f", in the folder {VOICES}" for _, f in self._voices(p["id"])]
        return "\n".join(out) + "\n"

    def _voices(self, id):
        """The recordings of a photo that are in Box, with their files there."""
        return [(v, f) for v in self.db.all("select * from voices where photo_id=? and status='accepted' order by sha", id) if "audio" in (f := json.loads(v["filed"]))]

    # ---- what is still unsure, and the index ----------------------------------------------------------------------

    def _grandma(self):
        facts = self.archive.facts(); photos = self.db.all("select * from photos where scope='family' and status='saved' and date_to is not null order by taken_at, created_at")
        items, about = [], ["Photos that Shoebox couldn't date closely, what it looked at, and a question that could settle each one. You can write answers in this file.",
               "Shoebox then leaves it alone, and doesn't read it either: whoever keeps the box corrects the dates there. For a fresh list, rename this file."]
        for p in photos:
            g = json.loads(p["guess"] or "{}"); lo, hi = self.archive._years(p); when = metadata.in_words(p["date_from"], p["date_to"])
            saw = [s["did"] + (f" ({s['why']})" if s.get("why") else "") for s in g.get("steps") or [] if s.get("place")]
            ask = g.get("question") or next(iter(rules.question(facts, lo, hi)), "Do you remember when this was, or who is in it?")
            items.append({"when": when, "caption": p["caption"], "people": json.loads(p["people"]), "saw": saw, "clues": g.get("clues") or [], "ask": ask, "file": p["finished_name"]})
        return grandma_text(items, about)

    def _why(self, p):
        """In one line, why the photo has this date. A rebuilt photo brings its line along."""
        g = json.loads(p["guess"] or "{}"); last = self.db.one("select why from history where photo_id=? order by id desc limit 1", p["id"])
        said = g.get("why") or " ".join([*self.archive.record(p, [])[:1], *(["Clues: " + "; ".join(g["clues"]) + "."] if g.get("clues") else [])])
        return metadata.clean(said + (f" {last['why']}." if last and last["why"] not in ("Scanned", REBUILT) else ""), 400)

    def _index(self):
        rows = []
        for p in self.db.all("select p.*, s.name raw from photos p join stored s on s.ref=p.box_raw where scope='family' and status='saved' and box_raw like 'box:%' and box_finished like 'box:%' order by s.name"):
            if not p["raw_sha1"]:
                f = self.archive.folder(p["id"]) / p["raw_file"]
                if not f.exists(): continue
                p["raw_sha1"] = sha1(f.read_bytes()); self.db.update("photos", p["id"], raw_sha1=p["raw_sha1"])
            rows.append(p)
        about = ["Which untouched original belongs to which dated copy, by its file ID in Box, and why it has that date. With this file, Family timeline.md and",
               "the photos themselves, a new Shoebox can rebuild its catalog, with no AI: `python -m shoebox sync --from-box`"]
        out = ["", "## How each print was cut out", "", "The four corners, as parts of the picture's width and height."]
        out += ["", *(f"- `{p['raw']}`: {' '.join(f'{x:.5f},{y:.5f}' for x, y in json.loads(p['corners']))}, turned {p['turn'] or 0}, {'colours lifted' if p['clean'] else 'colours as they were'}" for p in rows)] if rows else []
        said = [f"- `{p['raw']}`: `{f['audio']['name']}` `{f['audio']['id']}` `{f['audio']['sha1']}`" + (f", in words `{f['words']['name']}` `{f['words']['id']}` `{f['words']['sha1']}`" if "words" in f else "") for p in rows for _, f in self._voices(p["id"])]
        out += ["", "## Grandma's voice", "", f"Recordings that the owner accepted, in the folder {VOICES}, by file ID and SHA-1, with their words.", "", *said] if said else []
        return index_text([(p["raw"], split(p["box_raw"])[1], p["raw_sha1"], p["finished_name"], split(p["box_finished"])[1], p["taken_at"][:10].replace(":", "-"), self._why(p)) for p in rows], about, out)

    # ---- writing them ---------------------------------------------------------------------------------------------

    def record(self, again=False):
        """Write the record, the list for Grandma and the index, each only if it is different. `again` checks Box even if nothing seems
        new, as after an Undo, which doesn't rewind Box."""
        with self.lock:
            todo = []
            for key, name, text in (("record", RECORD, self._record()), ("grandma", GRANDMA, self._grandma()), ("index", INDEX, self._index())):
                data = text.encode(); kept = self.db.get(key) or {}
                if kept.get("sha") == sha1(data) and not again: continue
                self.db.set(key, {**kept, "sha": None, "last": kept.get("sha") or kept.get("last")}); todo.append((key, name, data))
            if todo and self.shelf.current() == "box":
                with ThreadPoolExecutor(3) as pool: list(pool.map(lambda t: self._put(*t), todo))      # at the same time, since each is a few calls to Box

    def _put(self, key, name, data):
        kept = self.db.get(key) or {}; guarded = key != "record"
        try:
            f = self._find(name, kept.get("id"), named=guarded)
            if not f: id = self.shelf.box.upload([], name, data, KIND)
            else:
                id = f["id"]
                if f["sha1"] != sha1(data):
                    if guarded and f["sha1"] != kept.get("last") and not self._ours(f): self.db.set(key, {**kept, "edited": True}); return
                    self.shelf.box.replace(f, data, KIND)
            self.db.set(key, {"id": id, "sha": sha1(data)})
        except ODD as e: print(f"{key}:", e, flush=True)

    def _ours(self, f):
        if int(f["size"]) > BIG: return False
        try: return untouched(self.shelf.box.get(f["id"], BIG).decode())
        except UnicodeDecodeError: return False
