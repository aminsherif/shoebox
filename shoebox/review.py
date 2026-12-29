"""Ask Grandma: a public copy of this computer where a relative can fix names and dates.

The copy is a fork. Its name does not start with the main name, so the Box, Tigris and Gemini connectors refuse it. It answers
only the review pages, only to someone holding the private link, and it has no way to write to the main archive.
"""
import hashlib
import hmac
import json
import re
import secrets

from . import rules
from . import voice as vo
from .archive import Refused, stamp
from .db import now
from .gateway import ServiceError, request
from .metadata import DateError, clean, taken_at
from .sprite import SpriteError

OWN = {"again": "Looked at again", "timeline": "The family years changed"}      # Shoebox's own suggestions, and what the history says when one is accepted


class Review:
    def __init__(self, cfg, db, sprite, archive, undo, voice):
        self.cfg, self.db, self.sprite, self.archive, self.undo, self.voice = cfg, db, sprite, archive, undo, voice
        self.file = cfg.data / "review.json"

    # ---- which computer am I? -------------------------------------------------------------------------------------

    def mark(self):
        try: return json.loads(self.file.read_text())
        except (FileNotFoundError, ValueError): return None

    def is_copy(self, name):
        """`name` is the Sprite's name taken from the web address. Without a match, a marked disk is never treated as the main one."""
        m = self.mark()
        if not m: return False
        if m.get("sure") or name == self.cfg.review_name:
            if not m.get("sure"):
                self.file.write_text(json.dumps({**m, "sure": True}))
                (self.cfg.data / "secret").unlink(missing_ok=True)     # the copy never signs anyone in, so it doesn't keep the means to
                f = self.cfg.data / "config.json"
                if f.exists(): f.write_text(json.dumps({**json.loads(f.read_text()), "owner_hash": ""}))
                self.cfg.owner_hash = ""
                self.archive.sweep(0)                               # visitors' scans and drafts came along with the disk, and have no business here
                self.voice.clear()
            return True
        if name in (self.cfg.main_name, self.cfg.fallback_name): return False
        raise Refused("This copy is still being set up. Try again in a moment.", 503)

    # ---- on the main computer -------------------------------------------------------------------------------------

    def create(self):
        if self.undo.busy: raise Refused("The computer is busy rewinding.", 503)
        if not self.db.one("select 1 from photos where scope='family' and status='saved' limit 1"): raise Refused("There are no photos to ask about yet.")
        token = secrets.token_urlsafe(18); self.cfg.load_platform()
        r = {"token": token, "at": now(), "mode": self.cfg.review_mode()}
        if r["mode"] == "fork":
            with self.undo.lock, self.sprite.held():
                try:
                    self.sprite.destroy(self.cfg.review_name)          # at most one copy, and the old one goes first
                    with self.db.lock:
                        try:
                            self.file.write_text(json.dumps({"token": token}))
                            point = self.sprite.checkpoint("review-" + stamp())
                        finally: self.file.unlink(missing_ok=True)
                    self.sprite.fork(point, self.cfg.review_name)
                    r["url"] = f"{self.cfg.public_url(self.cfg.review_name)}/r/{token}"
                except SpriteError as e:
                    print("review copy:", e, flush=True)
                    r["mode"] = "readonly"; r["why"] = "The separate copy could not be made, so this is a page for looking only."
        if r["mode"] == "readonly": r["url"] = f"/r/{token}"
        self.db.set("review", r)
        if r["mode"] == "fork" and (q := self.db.get("questions")):      # they went along with the copy, so next week asks something else
            asked = self.db.get("asked", {})
            for i in q["items"]: asked.setdefault(i["id"], []).append(i["question"])
            self.db.set("asked", asked); self.db.set("questions", {**q, "items": [], "sent": len(q["items"])})
        return r

    def prepare(self, by):
        """Choose up to three questions for Grandma, from what is already known. No Gemini request is made."""
        facts, asked, found = self.archive.facts(), self.db.get("asked", {}), []
        for p in self.db.all("select * from photos where scope='family' and status='saved' and date_to is not null and id not in (select photo_id from fixes where status='new')"):
            lo, hi = self.archive._years(p); own = json.loads(p["guess"] or "{}").get("question")
            for rank, q in enumerate([own, *rules.question(facts, lo, hi), "Do you remember when this was, or who is in it?"]):
                if q and q not in asked.get(p["id"], []): found.append((rank > 0 and not rules.question(facts, lo, hi), lo - hi, p["id"], q)); break
        items = [{"id": id, "question": q} for *_, id, q in sorted(found)[:3]]
        out = {"at": now(), "by": by, "items": items}; self.db.set("questions", out); return out

    def close(self):
        r = self.db.get("review")
        if r and r["mode"] == "fork":
            try: self.sprite.destroy(self.cfg.review_name)
            except SpriteError as e: print("review copy:", e, flush=True); raise Refused("I could not remove the copy. Please try again.", 502) from None
        self.db.set("review", None)

    def _id(self, r): return hashlib.sha256(r["token"].encode()).hexdigest()[:16]

    def pull(self):
        """Fetch the relative's fixes: how many are new, and how many recordings didn't come over. The copy is public, so what it says is
        checked like any stranger's upload. A recording is saved here before the fix that belongs to it, and one is never lost to a failure."""
        r = self.db.get("review")
        if not r or r["mode"] != "fork": raise Refused("There is no review copy to ask.")
        base = r["url"].rsplit("/r/", 1)[0]
        try: got = json.loads(request(f"{base}/api/review/export", headers={"X-Review-Token": r["token"], "Accept": "application/json"}, timeout=70))
        except (ServiceError, ValueError) as e: print("review pull:", e, flush=True); raise Refused("The review copy isn't answering. Try again in a moment.", 502) from None
        n = missing = 0
        for f in (got.get("fixes") if isinstance(got, dict) else None) or []:
            try: v = self._fix(f); voice, lang = self._voice(f)
            except (Refused, AttributeError, TypeError): continue
            if not self.db.one("select 1 from photos where id=? and scope='family' and status='saved'", v["photo_id"]): continue
            old = self.db.one("select * from fixes where photo_id=? and review_id=?", v["photo_id"], self._id(r))
            same = old and all(old[k] == v[k] for k in v if k != "at")
            if same and old["voice"] == voice: n += bool(voice and self.voice.speak(v["photo_id"], voice, lang)); continue
            if voice and not ((had := self.voice.one(v["photo_id"], voice)) and self.voice.path(had).exists()):
                try:
                    data = request(f"{base}/api/review/voice/{v['photo_id']}", headers={"X-Review-Token": r["token"]}, timeout=70, limit=vo.MOST)
                    if hashlib.sha256(data).hexdigest() != voice: raise ServiceError("the recording didn't come over whole")
                    self.voice.keep(v["photo_id"], data, v["who"], lang)
                except (ServiceError, Refused, OSError) as e:
                    print("review recording:", e, flush=True); missing += 1; voice = old and old["voice"]      # the one from before stays, and the next fetch tries again
                    if same: continue
            elif voice: self.voice.speak(v["photo_id"], voice, lang)
            if old and old["voice"] != voice: self.voice.drop(v["photo_id"], old["voice"])      # she recorded it again, or took it away
            self.db.run("delete from fixes where photo_id=? and review_id=?", v["photo_id"], self._id(r))
            self.db.insert("fixes", **v, voice=voice, review_id=self._id(r)); n += 1
        self.voice.hear(); return n, missing

    @staticmethod
    def _voice(f):
        """Which recording belongs to a fix, by its SHA-256, and its language."""
        v = f.get("voice")
        if v is None: return None, "en"
        if not isinstance(v, dict) or not re.fullmatch("[0-9a-f]{64}", str(v.get("sha"))) or v.get("lang") not in vo.LANGS: raise Refused("I can't use that recording.", 400)
        return v["sha"], v["lang"]

    @staticmethod
    def _fix(f):
        id = str(f.get("photo_id") or "")
        if not re.fullmatch(r"[0-9a-f]{16}", id): raise Refused("I can't find that photo.", 404)
        a, b = str(f.get("date_from") or "").strip(), str(f.get("date_to") or "").strip() or None
        try: taken_at(a, b)
        except DateError as e: raise Refused(str(e), 400) from None
        people = f.get("people") if isinstance(f.get("people"), list) else json.loads(f["people"]) if isinstance(f.get("people"), str) else []
        return {"photo_id": id, "who": clean(f.get("who"), 60), "date_from": a, "date_to": b, "caption": clean(f.get("caption"), 500), "note": clean(f.get("note"), 500),
                "people": json.dumps([clean(n, 80) for n in people[:40] if clean(n, 80)], ensure_ascii=False), "at": now()}

    def fixes(self, status="new"):
        out = []
        for f in self.db.all("select f.* from fixes f join photos p on p.id=f.photo_id where f.status=? order by f.id", status):
            p = self.archive.card(self.archive.photo(f["photo_id"])); f["people"] = json.loads(f["people"])
            if f["review_id"] in OWN:                              # only the years are a suggestion, and after a look again only while the photo is unsure
                if f["review_id"] == "again" and not p["date_to"]: continue
                f["caption"], f["people"] = p["caption"], p["people"]
            v = self.voice.one(f["photo_id"], f.pop("voice")); f["recording"] = self.voice.card(v) if v and v["status"] != "dismissed" else None
            f["photo"] = p; f["changed"] = [k for k in ("date_from", "date_to", "caption", "people") if f[k] != p[k]]
            if f["recording"] and not {"date_from", "date_to"} & set(f["changed"]):      # she typed no new date, so perhaps she says one. Years in Amharic may be in the Ethiopian calendar, so those are left to the owner
                y = rules.spoken(v["words"] or v["heard"]) if v["lang"] == "en" else None; f["says"] = {"from": str(y[0]), "to": str(y[1]) if y[1] != y[0] else ""} if y and y != self.archive._years(p) else {"from": "", "to": ""}
            out.append(f)
        return out

    def decide(self, ids, accept, said=None, dates=None):
        """How many were decided, and how the photos a relative fixed looked before. `said` has the owner's words for a recording, by fix, and
        `dates` the date they agreed that she says in it. What Shoebox learned from another photo is only ever accepted one at a time."""
        n, before, says = 0, [], {}
        for id in ids[:200] if accept else ():
            d = (dates or {}).get(str(id)); a, b = (str(d.get(k) or "").strip() for k in ("from", "to")) if isinstance(d, dict) else ("", "")
            if a or b: says[id] = self.archive._checked(a, b, "", [])[:2]
        for id in ids[:200]:
            f = self.db.one("select * from fixes where id=? and status='new'", id)
            if not f: continue
            if accept and f["review_id"] == "again" and len(set(ids)) > 1: continue
            if id in says and f["voice"] and f["review_id"] not in OWN: f["date_from"], f["date_to"] = says[id]; self.db.update("fixes", id, date_from=says[id][0], date_to=says[id][1])
            own = OWN.get(f["review_id"]); p = self.archive.photo(f["photo_id"])
            if accept and own and (p["date_to"] or f["review_id"] == "timeline"): self.archive.edit(p["id"], f["date_from"], f["date_to"], p["caption"], json.loads(p["people"]), why=own)
            elif accept and not own: before.append(p); self.archive.edit(p["id"], f["date_from"], f["date_to"], f["caption"], json.loads(f["people"]), why=f"Fixed by {f['who'] or 'a relative'}")
            self.db.update("fixes", id, status="accepted" if accept else "dismissed"); n += 1
            if f["voice"]: self.voice.decide(f["photo_id"], f["voice"], accept, (said or {}).get(str(id)))
        return n, before

    # ---- on the copy ----------------------------------------------------------------------------------------------

    def allowed(self, token):
        m = self.mark(); r = self.db.get("review")
        want = m["token"] if m else r["token"] if r and r["mode"] == "readonly" else None
        return bool(want and token and hmac.compare_digest(want.encode(), str(token).encode()))

    def show(self):
        voices = {v["photo_id"]: v["lang"] for v in self.db.all("select v.photo_id, v.lang from voices v join fixes f on f.photo_id=v.photo_id and f.voice=v.sha where f.review_id='copy'")}
        fixes = {f["photo_id"]: {**f, "people": json.loads(f["people"]), "lang": voices.get(f["photo_id"])} for f in self.db.all("select * from fixes where review_id='copy'")}
        asked = {p["id"]: json.loads(p["guess"] or "{}").get("question", "") for p in self.db.all("select id, guess from photos where scope='family' and date_to is not null")}      # only while the year is still open
        ready = [q for q in (self.db.get("questions") or {}).get("items", []) if q["id"] in asked]; first = [q["id"] for q in ready]      # the ones prepared for her come first
        asked.update({q["id"]: q["question"] for q in ready})
        return [{**{k: c[k] for k in ("id", "date_from", "date_to", "date", "decade", "caption", "people", "thumb", "view")}, "fix": fixes.get(c["id"]), "question": asked.get(c["id"], "")} for c in sorted(self.archive.cards("family"), key=lambda c: first.index(c["id"]) if c["id"] in first else len(first))]

    def fix(self, f):
        v = self._fix(f); self._ours(v["photo_id"]); voice, lang = self._voice(f)
        if voice and not self.voice.one(v["photo_id"], voice): raise Refused("The recording didn't arrive. Please send it again.")
        if voice: self.voice.speak(v["photo_id"], voice, lang)
        with self.db.tx():
            self.db.run("delete from fixes where photo_id=? and review_id='copy'", v["photo_id"])
            self.db.insert("fixes", **v, voice=voice, review_id="copy")
        self.voice.only(v["photo_id"], voice)

    def _ours(self, id):
        if not self.db.one("select 1 from photos where id=? and scope='family' and status='saved'", id): raise Refused("I can't find that photo.", 404)

    def _sent(self, id): f = self.db.one("select voice from fixes where photo_id=? and review_id='copy'", id); return f and f["voice"]

    def record(self, id, data):
        """Her recording, kept on the copy and sent nowhere. It counts once she presses Send, and until then the one from before stays too."""
        self._ours(id); sha = self.voice.keep(id, data); self.voice.only(id, sha, self._sent(id)); return sha

    def recording(self, id):
        v = self.voice.one(id, self._sent(id))
        if not v or not self.voice.path(v).exists(): raise Refused("There is no recording for that photo.", 404)
        return self.voice.path(v), vo.KINDS[v["ext"]]

    def export(self):
        out = self.db.all("select f.photo_id,f.who,f.date_from,f.date_to,f.caption,f.people,f.note,f.voice,v.lang from fixes f left join voices v on v.photo_id=f.photo_id and v.sha=f.voice where f.review_id='copy' order by f.id")
        return [{**f, "voice": {"sha": f["voice"], "lang": lang or "en"} if f["voice"] else None} for f in out for lang in [f.pop("lang")]]
