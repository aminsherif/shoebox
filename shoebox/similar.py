"""Find photos like this one, and search the box in plain words, with Pinecone.

    python -m shoebox index        makes the index, sends what is missing, and tries one search (scripts/pinecone.sh runs it on the Sprite)

Pinecone gets a short description of each photo in words, never the picture, and turns it into a vector itself. The samples and the
family's photos are in two separate namespaces of one index. A visitor's search can only ever ask the one with the samples, and a
visitor's own photo is never sent.

The Sprite talks only to the connector gateway. The key is added outside it, and the gateway finds the index's own address by itself:
GATEWAY/indexes/NAME/... goes to that index, so no outside host has to be allowed. Of the answer only IDs and scores are used. What is
shown comes from the catalog here, so a photo that was undone, or anything else that ended up in the index, never appears.
"""
import hashlib
import json
import re
import sqlite3
import threading
import time
from pathlib import Path

from . import gateway, metadata
from .box import FINISHED, SAMPLES
from .gateway import ServiceError
from .inside import dated_name
from .shelf import split

INDEX, MODEL, VERSION = "shoebox-photos", "llama-text-embed-v2", "2025-10"
PUBLIC, FAMILY = "samples", "family"             # the two namespaces
BATCH = 90                                       # Pinecone takes up to 96 texts at once
ODD = (ServiceError, KeyError, ValueError, TypeError, AttributeError)
PLAIN = set("about above after against along also appear around away back background before being black both brown camera casual century characteristic clothe clothing color colour consistent dark date decade design dressed early faded family film from front group hair hairstyle have here image indicate large late light like look near next old one other over paper people period person photo photograph picture pose posing print scene sepia shot show shown side sitter sitting small some standing style suggest taken that their them then there these they this together tone typical under very visible wall wear wearing were white with wooden year young".split())      # said of nearly every old photo, so no reason


class GatewayPinecone:
    """The few calls Shoebox needs, through the Sprite's Pinecone connector. It adds and reads records, and never deletes any."""
    def ready(self): return bool(gateway.find("pinecone"))

    def _call(self, path, body=None, kind="application/json", timeout=20):
        base = gateway.find("pinecone")
        if not base: raise ServiceError("this computer has no access to Pinecone", 502 if gateway.quiet() else 403)
        b = gateway.request(base + path, body, {"X-Pinecone-Api-Version": VERSION, "Accept": "application/json", **({"Content-Type": kind} if body is not None else {})}, timeout=timeout)
        return json.loads(b) if b.strip() else {}

    def make(self, wait=60):
        """The index, made once. Asking again changes nothing."""
        until = time.monotonic() + wait
        while True:
            try:
                if ((self._call(f"/indexes/{INDEX}").get("status") or {}).get("ready")): return
            except ServiceError as e:
                if e.status != 404: raise
                try: self._call("/indexes/create-for-model", json.dumps({"name": INDEX, "cloud": "aws", "region": "us-east-1", "embed": {"model": MODEL, "field_map": {"text": "text"}}}).encode())
                except ServiceError as e:
                    if e.status != 409: raise                         # 409: someone else just made it
            if time.monotonic() > until: raise ServiceError("the new index isn't ready yet")
            time.sleep(1)

    def add(self, space, records):
        for n in range(0, len(records), BATCH):
            self._call(f"/indexes/{INDEX}/records/namespaces/{space}/upsert", "".join(json.dumps(r) + "\n" for r in records[n:n + BATCH]).encode(), "application/x-ndjson", 40)

    def search(self, space, text, n):
        got = self._call(f"/indexes/{INDEX}/records/namespaces/{space}/search", json.dumps({"query": {"inputs": {"text": text}, "top_k": n}, "fields": ["decade"]}).encode(), timeout=12)
        return [(str(h["_id"]), float(h["_score"])) for h in got["result"]["hits"]]


class LocalPinecone:
    """Stand-in: a file on this computer, and words in common in place of meaning."""
    def __init__(self, file): self.file, self.broken, self.log = Path(file), False, []
    def ready(self): return not self.broken
    def _do(self, what):
        if self.broken: raise ServiceError("Pinecone is not answering")
        self.log.append(what); return json.loads(self.file.read_text()) if self.file.exists() else {}
    def make(self, wait=0): self._do(("make",))
    def add(self, space, records): d = self._do(("add", space, [r["_id"] for r in records])); d.setdefault(space, {}).update({r["_id"]: r for r in records}); self.file.write_text(json.dumps(d))
    def search(self, space, text, n):
        want = words(text); got = self._do(("search", space, text)).get(space, {})
        return sorted(((i, len(want & words(r["text"])) / (len(want) or 1)) for i, r in got.items()), key=lambda x: -x[1])[:n]


def make(cfg): return GatewayPinecone() if cfg.backend == "sprite" else LocalPinecone(cfg.data.parent / (cfg.data.name + "-pinecone.json"))


def words(text): return {w[:-1] if w.endswith("s") and not w.endswith("ss") and len(w) > 4 else w for w in re.findall(r"[^\W\d_]{4,}", text.casefold())} - PLAIN


def decades(text):
    """The decades somebody typed: "the 70s", "1970s" and "1973" all mean 1970s."""
    return {f"{m[0][:3]}0s" for m in re.finditer(r"\b(?:18[3-9]|19\d|20[0-2])\d(?=s?\b)", text)} | {f"19{m[1]}0s" for m in re.finditer(r"(?<!\d)(\d)0s\b", text)}


def describe(p, dated=True):
    """What Pinecone reads about a photo. To learn from a corrected date the search leaves the date out, or it would only find its own answer."""
    said = [p["caption"], p["saw"] if p["saw"] != p["caption"] else ""]; out = " ".join(s.rstrip(".") + "." for s in said if s)
    out += (f" Taken {metadata.in_words(p['from'], p['to'])}, in the {p['decade']}." if dated else "") + (f" In the photo: {', '.join(p['people'])}." if p["people"] else "") + (f" Clues: {'; '.join(p['clues'])}." if p["clues"] else "")
    return metadata.clean(out, 1500)


THEMES = (                   # what a description says, in words people use. The first that fits is told
    (r"weddings?|brides?|grooms?", "show a wedding", "a wedding"), (r"birthdays?", "show a birthday", "a birthday"), (r"horses?|mules?|pon(?:y|ies)", "have a horse in them", "a horse"), (r"dogs?|pupp(?:y|ies)", "have a dog in them", "a dog"),
    (r"beach|seaside|sea|lake|swim\w*|by the water", "are by the water", "a day by the water"), (r"studio", "are studio portraits", "a studio portrait"), (r"wagons?|farms?|rural|homestead\w*|cabins?", "show life in the country", "life in the country"),
    (r"(?:on|in|down) (?:a|the) streets?|city|graffiti", "show a street", "a street"), (r"child(?:ren)?|kids?|bab(?:y|ies)|boys?|girls?|youngest|school\w*", "have children in them", "children"), (r"famil(?:y|ies)|wife|husband|couple|parents", "are family photos", "a family"))


def themes(text): return [(both, one) for pattern, both, one in THEMES if re.search(rf"\b(?:{pattern})\b", text, re.I)]


def place(p, q):
    """The longest name in both captions, like "Pie Town, New Mexico", if one of them says that it was taken there."""
    runs = lambda s: [m[0] for m in re.finditer(r"[^\W\d_a-z]\w+(?:,? [^\W\d_a-z]\w+)*", s)]; best = ""
    for a in runs(p["caption"]):
        for b in runs(q["caption"]):
            x, y = a.split(), b.split()
            for m in range(len(x)):
                for n in range(len(y)):
                    k = 0
                    while m + k < len(x) and n + k < len(y) and x[m + k].strip(",") == y[n + k].strip(","): k += 1
                    best = max(best, " ".join(x[m:m + k]).strip(","), key=len)
    return best if best and any(re.search(rf"\b(?:in|at|near) {re.escape(best)}\b", c["caption"]) for c in (p, q)) else ""


def reason(p, q):
    """In a few words, why two photos are alike. It only says what the catalog here really shows, and no AI is asked."""
    names = [n for n in p["people"] if n.casefold() in {m.casefold() for m in q["people"]}]; there = {t[0] for t in themes(q["said"])}; what = [t[0] for t in themes(p["said"]) if t[0] in there]; out = []
    if (at := place(p, q)): out.append(f"were taken in {at}")
    same = [f"are from the {p['decade']}"] if p["decade"] == q["decade"] else []; out += same + what if out else what[:1] + same + what[1:]; first = f"{listed(names[:3])} {'are' if len(names) > 1 else 'is'} in both photos." if names else ""
    return " ".join(x for x in (first, "Both " + (", and " if "," in out[0] else " and ").join(out[:1 if first else 2]) + "." if out else "") if x) or f"Close in meaning, though it’s from the {q['decade']}."


def common(p, q):
    """What two photos share apart from their dates, or "" if the catalog shows nothing."""
    r = reason(p, {**q, "decade": ""}); return "" if r.startswith("Close in meaning") else r


def why(text, q):
    """The same for something typed in the search box."""
    want = words(text); names = [n for n in q["people"] if words(n) & want]; there = {t[1] for t in themes(q["said"])}; what = [t[1] for t in themes(text) if t[1] in there]
    same = list(dict.fromkeys(w for w in re.findall(r"[^\W\d_]{4,}", text) if words(w) & words(q["said"]) and not any(words(w) & words(n) for n in names))); ten = q["decade"] in decades(text)
    out = [f"{listed(names[:3])} {'are' if len(names) > 1 else 'is'} in it"] if names else []
    if what: out.append("it shows " + listed(what[:2]))
    elif same: out.append("its description says " + listed([f"“{w}”" for w in same[:3]]))
    if ten: out.append(f"it is from the {q['decade']}")
    t = ", and ".join(out[:2]); return t[0].upper() + t[1:] + "." if t else f"Close in meaning, from the {q['decade']}."


def listed(l): return " and ".join(", ".join(l).rsplit(", ", 1)) if len(l) > 1 else "".join(l)


class Similar:
    def __init__(self, cfg, db, demo, client):
        self.cfg, self.db, self.demo, self.client = cfg, db, demo, client
        self.lock = threading.Lock(); self.jobs = []; self.queued = threading.Lock(); self.seen = (0, False); self.quiet = False; self.down = 0; self.shaky = False; self.probe = threading.Lock()

    # ---- what is known about each photo ---------------------------------------------------------------------------

    def samples(self):
        out = {}
        for c in self.demo.cards():
            i = self.demo.items[c["id"]]; g = i["guess"]
            out[c["id"]] = self._one(c["id"], i["date_from"], i.get("date_to"), c["decade"], c["caption"], c["people"], g, f"Shoebox/{SAMPLES}/{FINISHED}/{c['decade']}/{dated_name(i)}") | {"thumb": c["thumb"], "date": c["date"]}
        return out

    def family(self):
        """Only the family's own finished photos. A visitor's are never in this list."""
        return {p["id"]: self._one(p["id"], p["date_from"], p["date_to"], p["decade"], p["caption"], json.loads(p["people"]), json.loads(p["guess"] or "{}"),
                                   f"Shoebox/{FINISHED}/{p['decade']}/{p['finished_name']}" if p["box_finished"] and split(p["box_finished"])[0] == "box" else "") | {"thumb": f"/photo/{p['id']}/thumb.jpg", "date": metadata.in_words(p["date_from"], p["date_to"]), "sent": p["indexed"]}
                for p in self.db.all("select * from photos where scope='family' and status='saved'")}

    @staticmethod
    def _one(id, a, b, decade, caption, people, g, path):
        saw = g.get("caption") or ""; clues = [] if g.get("how") == "rough" else g.get("clues") or []
        return {"id": id, "from": a, "to": b, "decade": decade, "caption": caption or "", "people": people, "saw": saw, "clues": clues, "path": path, "said": f"{caption or ''} {saw} {' '.join(clues)}"}

    @staticmethod
    def record(p): return {"_id": p["id"], "text": describe(p), "decade": p["decade"], "title": p["caption"] or "No caption yet", "box_path": p["path"]}

    # ---- keeping the index up to date -----------------------------------------------------------------------------

    def update(self, family=True, again=False):
        """Send what is new or was changed since, or everything again. Returns how many went, or None if Pinecone isn't connected."""
        with self.lock:
            if not self.client.ready(): return None
            mark = lambda r: hashlib.sha1(json.dumps([INDEX, MODEL, r]).encode()).hexdigest(); n = 0
            some = [self.record(p) for p in self.samples().values()]; mine = [(r, mark(r)) for p in (self.family().values() if family else []) if mark(r := self.record(p)) != p["sent"] or again]
            fresh = again or self.db.get("samples_indexed") != mark(some)
            if fresh or mine: self.client.make()
            if fresh: self.client.add(PUBLIC, some); self.db.set("samples_indexed", mark(some)); n += len(some)
            for k in range(0, len(mine), BATCH):
                part = mine[k:k + BATCH]; self.client.add(FAMILY, [r for r, _ in part]); n += len(part)
                for r, m in part: self.db.update("photos", r["_id"], indexed=m)
            return n

    def soon(self, family=True):
        """The same, beside whatever is going on. If it fails, the next finished photo or Sync from Box makes up for it. It doesn't hold the
        Sprite awake: that would cost more than it is worth."""
        if family and not self.queued.acquire(blocking=False): return          # one is about to start, and it will see this photo too
        def work():
            if family: self.queued.release()
            try: self.update(family)
            except (*ODD, sqlite3.Error) as e: print("pinecone:", e, flush=True)
        self.jobs = [t for t in self.jobs if t.is_alive()]; t = threading.Thread(target=work, daemon=True); self.jobs.append(t); t.start()

    def settle(self): [t.join(30) for t in self.jobs]

    # ---- finding --------------------------------------------------------------------------------------------------

    def on(self):
        """Whether to offer it at all. It hides for a minute after a refusal or an odd answer. A failure that passes doesn't hide it: the
        open page asks again by itself (common.js, `patiently`)."""
        t = time.monotonic()
        if t < self.down: return False
        if t > self.seen[0]: ok = self.client.ready(); self.quiet = not ok and gateway.quiet(); self.seen = (t + (2 if self.quiet else 30), ok)
        return self.seen[1] and self.db.get("samples_indexed") is not None

    def soon_back(self):
        """It is off only because the gateway didn't say yet what is connected, so it is worth asking again in a moment."""
        return not self.on() and self.quiet and self.db.get("samples_indexed") is not None

    def _ask(self, space, text, n):
        """One search. After a failure that passes, one visitor at a time tries again, and the others are told to come back without waiting."""
        if not self.shaky: return self.client.search(space, text, n)
        if not self.probe.acquire(blocking=False): raise ServiceError("Pinecone is being asked right now", 503)
        try: return self.client.search(space, text, n)
        finally: self.probe.release()

    def _find(self, space, text, n, first=()):
        """IDs of photos that are in the catalog here, closest first."""
        known = self.samples() if space == PUBLIC else self.family(); began = time.monotonic()
        try: got = self._ask(space, text, n); self.shaky = False
        except ODD as e:
            if space == FAMILY and getattr(e, "status", 0) == 404: return [], 0      # no family photo was ever sent
            print("pinecone:", e, flush=True)
            if gateway.passing(e): self.shaky = True; raise ServiceError("Pinecone didn't answer", 503) from None
            self.down = time.monotonic() + 60; raise ServiceError("Pinecone said no", 500) from None
        ids = [i for i in dict.fromkeys(i for i, _ in sorted(got, key=lambda x: -x[1])) if i in known]
        return sorted((known[i] for i in ids), key=lambda p: p["decade"] not in first) if first else [known[i] for i in ids], round((time.monotonic() - began) * 1000)

    @staticmethod
    def _show(space, hits, ms): return {"by": "Pinecone", "searched": space, "ms": ms, "hits": [{"id": p["id"], "caption": p["caption"], "date": p["date"], "decade": p["decade"], "thumb": p["thumb"], "reason": r} for p, r in hits]}

    def like(self, id, space, n=4):
        p = (self.samples() if space == PUBLIC else self.family())[id]; hits, ms = self._find(space, describe(p), n + 1)
        return self._show(space, [(q, reason(p, q)) for q in hits if q["id"] != id][:n], ms)

    def near(self, id, n=8):
        """Family photos to learn from a corrected date: {id: what they share}. A nearest photo is always found, however far off, so one only
        counts if the catalog shows something in common too. None if Pinecone didn't answer or today's searches are used up."""
        if (self.cfg.data / "review.json").exists() or not self.on(): return {}      # never on Grandma's copy
        if self.db.take([("search-owner", "", self.cfg.owner_searches_per_day)]): return None
        p = self.family()[id]
        try: hits, _ = self._find(FAMILY, describe(p, dated=False), n + 1)
        except ServiceError: return None
        return {q["id"]: c for q in hits if q["id"] != id and (c := common(p, q))}

    def afresh(self):
        """After an Undo the catalog is older than what Pinecone was told, so the family's descriptions are sent again."""
        self.db.run("update photos set indexed=null where scope='family'"); self.soon()

    def search(self, text, space, n=6):
        """A few more than are shown, so that a decade somebody typed can come first."""
        want = decades(text); hits, ms = self._find(space, f"{text} {' '.join(sorted(want))}".strip(), n * 2, want)
        return {**self._show(space, [(q, why(text, q)) for q in hits[:n]], ms), "first": sorted(want & {q["decade"] for q in hits[:n]})}


def run(args) -> int:
    from . import config
    from .db import Db
    from .demo import Demo
    cfg = config.load()
    if args or cfg.role == "web" or any((cfg.data / n).exists() for n in ("review.json", "retired.json")): print("Use: python -m shoebox index, on the main computer"); return 2
    it = Similar(cfg, Db(cfg.db), Demo(cfg.demo), make(cfg))
    try:
        n = it.update(again=True)                                     # everything, in case the index was deleted in Pinecone's console
        if n is None: print("  Pinecone isn't connected to this Sprite."); return 1
        print(f"  the index {INDEX} is there, and {n} photos were sent just now ({len(it.samples())} samples and {len(it.family())} of the family's are in it)")
        for k in range(20):                                           # a record can be found a few seconds after it was sent
            r = it.like("whinery-family", PUBLIC)
            if r["hits"]: break
            time.sleep(2)
    except ODD as e: print("  Pinecone said no:", e); return 1
    for h in r["hits"]: print(f"  like the Whinery family: {h['caption']} - {h['reason']}")
    print(f"  {len(r['hits'])} photos found in {r['ms']} ms"); return int(not r["hits"])
