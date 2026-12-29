"""Grandma's voice notes: checking them, keeping them, turning them into words with Deepgram, and filing them in Box.

She records on her copy, which only stores the file. The copy has no connector, so it asks nobody anything. The main Sprite fetches the
file, checks it, saves it and only then has it transcribed. Box gets a recording and its words after the owner accepted them, never
before, since nothing can be taken out of Box again. Every one is for the owner alone: none is on a public page or goes to Pinecone.
"""
import hashlib
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor

from . import gateway
from .archive import Refused
from .box import VOICES, sha1
from .db import now
from .gateway import ServiceError

KINDS = {"webm": "audio/webm", "m4a": "audio/mp4"}
LANGS = {"en": "English", "am": "Amharic"}
MOST = 3_000_000                   # bytes. The page stops at 60 seconds, which is about 1 MB on an iPhone
LONG = 5000                        # characters in the words
ODD = (ServiceError, KeyError, IndexError, TypeError, ValueError, OSError)
HEAD = re.compile(r"Grandma's voice\nPhoto: [^\n]*\nRecording: [^\n]*\nFrom: ([^\n]*)\nLanguage: (en|am)\nReceived: ([^\n]*)\n\n(.*)\n", re.S)


def check(data: bytes) -> str:
    """The file's ending, if it really is a small sound recording from a browser. Goes by what is in the file, not by what it is called."""
    if len(data) > MOST: raise Refused("That recording is too big. Please make a shorter one.", 413)
    if data[:4] == b"\x1a\x45\xdf\xa3" and b"webm" in data[:64] and re.search(rb"A_[A-Z]{3}", data[:4096]) and not re.search(rb"V_(VP|AV|MPEG)", data[:4096]): return "webm"
    if data[4:8] == b"ftyp" and b"soun" in data and b"vide" not in data: return "m4a"
    raise Refused("I can't use that recording. Please try again, or type your answer.", 415)


def words(text) -> str: return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", str(text or "").replace("\r\n", "\n")).strip()[:LONG]


class GatewayDeepgram:
    """The real one, through the main Sprite's connector, which adds the key."""
    label = "Deepgram"

    def hear(self, data, kind, lang):
        base = gateway.find("deepgram")
        if not base: raise ServiceError("this computer has no access to Deepgram", 502 if gateway.quiet() else 403)
        b = gateway.request(f"{base}/v1/listen?model=nova-3&smart_format=true&language={lang}", data, {"Content-Type": kind, "Accept": "application/json"}, timeout=60, limit=2_000_000)
        return str(json.loads(b)["results"]["channels"][0]["alternatives"][0]["transcript"])


class LocalDeepgram:
    label = "a stand-in for Deepgram"

    def __init__(self): self.broken = False; self.log = []

    def hear(self, data, kind, lang):
        if self.broken: raise ServiceError("Deepgram is not answering")
        self.log.append((kind, lang, len(data))); return "This is a stand-in for the words. Nobody listened to the recording."


def make(cfg): return GatewayDeepgram() if cfg.backend == "sprite" else LocalDeepgram()


class Voice:
    def __init__(self, cfg, db, shelf, ear):
        self.cfg, self.db, self.shelf, self.ear = cfg, db, shelf, ear; self.dir = cfg.data / "voice"; self.lock = threading.RLock()

    def _a_copy(self): return (self.cfg.data / "review.json").exists()

    # ---- keeping --------------------------------------------------------------------------------------------------

    @staticmethod
    def name(v): return f"{v['photo_id']}-{v['sha'][:12]}.{v['ext']}"
    def path(self, v): return self.dir / self.name(v)
    def one(self, photo_id, sha): return self.db.one("select * from voices where photo_id=? and sha=?", photo_id, sha) if sha else None

    def by_id(self, id):
        v = self.db.one("select * from voices where id=? and status!='dismissed'", id)
        if not v or not self.path(v).exists(): raise Refused("I can't find that recording.", 404)
        return v

    def keep(self, photo_id, data, who="", lang="en"):
        """Check it and save it here, file first. The same recording again changes nothing, unless it was dismissed or is in another language."""
        v = {"photo_id": photo_id, "sha": hashlib.sha256(data).hexdigest(), "ext": check(data)}; self.dir.mkdir(exist_ok=True)
        f = self.path(v); t = f.with_suffix(".tmp"); t.write_bytes(data); t.replace(f); had = self.one(photo_id, v["sha"])
        if not had: self.db.insert("voices", **v, who=who, lang=lang, at=now())
        elif had["status"] == "dismissed": self.db.update("voices", had["id"], status="new", who=who)
        self.speak(photo_id, v["sha"], lang); return v["sha"]

    def speak(self, photo_id, sha, lang):
        """She chose another language for the same recording, so it needs new words."""
        v = self.one(photo_id, sha)
        if v and v["status"] == "new" and v["lang"] != lang: self.db.update("voices", v["id"], lang=lang, heard=None); return True
        return False

    def drop(self, photo_id, sha):
        """Take away one that wasn't accepted. An accepted one stays, whatever happens to the answer it came with."""
        v = self.one(photo_id, sha)
        if v and v["status"] != "accepted": self.path(v).unlink(missing_ok=True); self.db.run("delete from voices where id=?", v["id"])

    def only(self, photo_id, *shas):
        for v in self.db.all("select sha from voices where photo_id=?", photo_id):
            if v["sha"] not in shas: self.drop(photo_id, v["sha"])

    def clear(self):
        """On a new copy: recordings from before have no business there."""
        for f in self.dir.glob("*"): f.unlink(missing_ok=True)
        self.db.run("delete from voices")

    # ---- words, on the main Sprite only ---------------------------------------------------------------------------

    def _hear(self, v):
        try:
            if self.db.take([("voice", "", self.cfg.voices_per_day)]): raise ServiceError("today's limit for recordings is reached", 429)
            text = words(self.ear.hear(self.path(v).read_bytes(), KINDS[v["ext"]], v["lang"]))
        except ODD as e: print("deepgram:", e, flush=True); return
        self.db.run("update voices set heard=? where id=? and lang=?", text, v["id"], v["lang"])

    def hear(self, id=None):
        """Transcribe what has no words yet, each recording once. A failure is no harm: the recording stays, and the owner can ask again."""
        if self._a_copy(): return
        with self.lock:
            todo = [v for v in self.db.all("select * from voices where heard is null and words is null and status!='dismissed'") if id in (None, v["id"]) and self.path(v).exists()]
            with ThreadPoolExecutor(4) as pool: list(pool.map(self._hear, todo))

    # ---- the owner's answer ---------------------------------------------------------------------------------------

    def decide(self, photo_id, sha, accept, text=None):
        v = self.one(photo_id, sha)
        if not v or v["status"] != "new": return
        if not accept: self.path(v).unlink(missing_ok=True); self.db.update("voices", v["id"], status="dismissed", heard=None); return
        said = words(text) if isinstance(text, str) else None
        self.db.update("voices", v["id"], status="accepted", words=said or v["heard"]); self.file(v["id"])

    def approve(self, id, text):
        """New words for a recording that was accepted before."""
        v = self.by_id(id); said = words(text)
        if v["status"] != "accepted": raise Refused("Accept the answer first.")
        if not said: raise Refused("Please write down what is said.", 400)
        self.db.update("voices", id, words=said); self.file(id)

    def _page(self, v):
        text = (f"Grandma's voice\nPhoto: {v['photo_id']}\nRecording: {self.name(v)}\nFrom: {v['who'] or 'a relative'}\nLanguage: {v['lang']}\nReceived: {v['at'][:10]}\n\n{v['words']}\n").encode()
        return f"{v['photo_id']}-{v['sha'][:12]}-{sha1(text)[:8]}.txt", text

    def _filed(self, v):
        """Whether Box has the recording, and the words as they are now."""
        f = json.loads(v["filed"]); return "audio" in f and (not v["words"] or f.get("words", {}).get("name") == self._page(v)[0])

    def file(self, id):
        """Put an accepted one in Box. The names come from the contents, so trying again never makes a second file."""
        if self._a_copy(): return
        with self.lock:
            v = self.db.one("select * from voices where id=?", id); f = json.loads(v["filed"])
            if v["status"] != "accepted" or self._filed(v) or not self.path(v).exists(): return
            try:
                if self.shelf.current() != "box": return
                for part, name, data, kind in [("audio", self.name(v), self.path(v).read_bytes(), KINDS[v["ext"]])] + ([("words", *self._page(v), "text/plain")] if v["words"] else []):
                    if f.get(part, {}).get("name") == name: continue
                    f[part] = {"name": name, "id": self.shelf.box.upload([VOICES], name, data, kind), "sha1": sha1(data)}; self.db.update("voices", id, filed=json.dumps(f))
            except ODD as e: print("voice, box:", e, flush=True)

    def waiting(self):
        return [v for v in self.db.all("select v.* from voices v join photos p on p.id=v.photo_id where v.status='accepted' order by v.id") if (not v["words"] and v["heard"] != "") or not self._filed(v)]

    def file_waiting(self): [self.file(v["id"]) for v in self.waiting()]

    # ---- showing, to the owner ------------------------------------------------------------------------------------

    def card(self, v): return {"id": v["id"], "audio": f"/api/voice/{v['id']}", "photo_id": v["photo_id"], "who": v["who"], "at": v["at"], "language": LANGS[v["lang"]], "accepted": v["status"] == "accepted", "heard": v["heard"], "words": v["words"], "in_box": self._filed(v)}
    def of(self, photo_id): return [self.card(v) for v in self.db.all("select * from voices where photo_id=? and status='accepted' order by at", photo_id)]
