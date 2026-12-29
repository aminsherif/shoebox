"""Scanning, dating, saving and correcting photos, and filing them in the archive (see shelf.py)."""
import datetime
import hashlib
import json
import re
import secrets
import shutil
import time

from . import box as bx
from . import dating, imaging, metadata, rules
from .db import now
from .gateway import ServiceError
from .imaging import BadImage
from .shelf import NAMES, split

EXT = {b"\xff\xd8": "jpg", b"\x89P": "png", b"RI": "webp"}
VIEW = 1600
LOOKS = 2             # goes up when imaging.look_of starts to use other names


class Refused(Exception):
    """Something the person can't do right now. The message is for them."""
    def __init__(self, message, status=409, retry=None): super().__init__(message); self.status, self.retry = status, retry      # retry: whether the page may ask again by itself


def told(g, by):
    """What Gemini did, in one line, from the steps that were kept."""
    did = [s["did"][0].lower() + s["did"][1:] for s in g.get("steps") or []]; years = g["exact"] or (str(g["from"]) if g["from"] == g["to"] else f"{g['from']} to {g['to']}")
    return by[0].upper() + by[1:] + ": " + ("".join(d + ", then " for d in did) + "said " + years + ".")


def stamp(): return datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)


class Archive:
    def __init__(self, cfg, db, box, ai, demo):
        self.cfg, self.db, self.box, self.ai, self.demo = cfg, db, box, ai, demo
        self.steps = {}                                            # what the agent has done so far, while the page waits
        if db.get("looks") != LOOKS: self._look_again()

    @staticmethod
    def finished(): """Called after a photo was saved, corrected or filed. server.py puts the search index here."""

    def _look_again(self):
        """The names for tones and shapes changed. Look at the saved photos again, so that past corrections still match new prints."""
        for p in self.db.all("select id, look from photos where look is not null"):
            try: look = imaging.look_of(imaging.open_image((self.folder(p["id"]) / "plain.jpg").read_bytes(), 1 << 30, 1 << 30))
            except (OSError, BadImage): continue
            self.db.update("photos", p["id"], look=json.dumps(look)); self.db.run("update corrections set look=? where photo_id=?", f"{look['tone']}, {look['shape']}", p["id"])
        # Where there is no picture to look at: most prints that used to be called wide were ordinary 4 by 6 ones.
        self.db.run("update corrections set look=replace(look, ', wide', ', standard') where photo_id not in (select id from photos)")
        self.db.set("looks", LOOKS)

    # ---- the scan -------------------------------------------------------------------------------------------------

    def folder(self, id): return self.cfg.photos / id

    def scan(self, data: bytes, scope, visitor=None, session=None, back: bytes | None = None, demo_id=None):
        img = imaging.open_image(data, self.cfg.max_upload, self.cfg.max_pixels)
        found = imaging.find_print(img)
        id = secrets.token_hex(8); d = self.folder(id); d.mkdir(parents=True)
        raw = "raw." + EXT[data[:2]]
        (d / raw).write_bytes(data)                                # the capture, byte for byte
        (d / "table.jpg").write_bytes(imaging.to_jpeg(imaging.fit(img, VIEW), 85))
        self.db.insert("photos", id=id, scope=scope, visitor=visitor, session_id=session, created_at=now(), raw_file=raw, raw_name=("demo:" + demo_id) if demo_id else raw, raw_sha1=bx.sha1(data),
                       corners=json.dumps(found.corners), confidence=found.confidence)
        h, w = img.shape[:2]
        self.crop(id, found.corners)
        if back: self.add_back(id, back)
        return {"id": id, "corners": found.corners, "confidence": found.confidence, "sure": found.sure, "width": w, "height": h, "has_back": bool(back)}

    def add_back(self, id, data: bytes):
        if self.photo(id)["status"] != "draft": raise Refused("This photo is already in the box.")
        img = imaging.open_image(data, self.cfg.max_upload, self.cfg.max_pixels); d = self.folder(id)
        for f in d.glob("back.*"): f.unlink()
        (d / ("back." + EXT[data[:2]])).write_bytes(data); (d / "back-view.jpg").write_bytes(imaging.to_jpeg(imaging.fit(img, VIEW), 85))

    def _raw(self, p): return imaging.open_image((self.folder(p["id"]) / p["raw_file"]).read_bytes(), self.cfg.max_upload, self.cfg.max_pixels)

    def render(self, p, corners, turn, clean, longest=3000):
        out = imaging.straighten(self._raw(p), corners, turn, longest)
        return imaging.gentle_clean(out) if clean else out

    def crop(self, id, corners, turn=0, clean=True):
        p = self.photo(id)
        if p["status"] != "draft": raise Refused("This photo is already in the box.")
        c = imaging.check_corners(corners).tolist()
        plain = self.render(p, c, turn, False)
        look = imaging.look_of(plain); d = self.folder(id)
        (d / "plain.jpg").write_bytes(imaging.to_jpeg(imaging.fit(plain, VIEW), 90))
        (d / "clean.jpg").write_bytes(imaging.to_jpeg(imaging.fit(imaging.gentle_clean(plain), VIEW), 90))
        self.db.update("photos", id, corners=json.dumps(c), turn=int(turn) % 360, clean=int(bool(clean)), look=json.dumps(look))
        return look

    def photo(self, id):
        p = self.db.one("select * from photos where id=?", id)
        if not p: raise Refused("I can't find that photo.", 404)
        return p

    # ---- the date -------------------------------------------------------------------------------------------------

    def corrections(self, look=None, limit=8):
        rows = self.db.all("select * from corrections order by id desc limit 60")
        if look: rows.sort(key=lambda r: r["look"] != look)            # stable, so similar prints first and then newest
        return rows[:limit]

    def names(self, limit=60): return [r["name"] for r in self.db.all("select name from people order by uses desc, last_used desc limit ?", limit)]

    def _closer(self, p):
        """Enlarges a part of the print for the agent, from the full capture rather than the small copy it was sent."""
        got = {}
        def look(side, place):
            if side not in got:
                if side == "front": got[side] = self.render(p, json.loads(p["corners"]), p["turn"], False)
                else: got[side] = imaging.open_image(next(self.folder(p["id"]).glob("back.*")).read_bytes(), self.cfg.max_upload, self.cfg.max_pixels)
            return dating.enlarge(got[side], place)
        return look

    def _dated(self, id):
        """Lets the agent see what the family has already dated. Words only, never pictures."""
        def find(lo, hi):
            rows = self.db.all("select date_from, date_to, caption, look from photos where scope='family' and status='saved' and id<>? and substr(taken_at,1,4) between ? and ? order by taken_at limit 8", id, f"{lo:04d}", f"{hi:04d}")
            return [{"date": metadata.in_words(r["date_from"], r["date_to"]), "caption": r["caption"], "print": ", ".join(json.loads(r["look"]).values()) if r["look"] else ""} for r in rows]
        return find

    @staticmethod
    def _small(path): return imaging.to_jpeg(imaging.fit(imaging.open_image(path.read_bytes(), 1 << 30, 1 << 30), 1024), 85)      # what Gemini is sent

    def discard(self, id):
        """Throw a draft away. A photo that is in the box is never touched."""
        if self.photo(id)["status"] != "draft": return
        shutil.rmtree(self.folder(id), ignore_errors=True)
        with self.db.tx(): self.db.run("delete from photos where id=?", id); self.db.run("delete from picked where photo_id=?", id)

    def _judge(self, p, g):
        """What the fixed rules say about a guess. Names count only if they are written on the print."""
        said = [n for n in self.names() if p["scope"] == "family" and n.casefold() in g.get("back_text", "").casefold()]
        return self.check(p, str(g["from"]), str(g["to"]), said, f"{g.get('caption', '')} {g.get('back_text', '')}")

    def _ask(self, p, front, back, context, day):
        """Ask Gemini, and once more if the fixed rules reject its answer. It then hears "too early" or "too late" and nothing else.
        `day` is the daily count that the second request goes on. If that one fails, or the rules reject it too, the first answer stays."""
        family = p["scope"] == "family"; steps = self.steps[p["id"]] = []
        try:
            g = self.ai.ask(front, back, context, closer=self._closer(p), box=self._dated(p["id"]) if family else None, step=steps.append)
            side = rules.rejected(self._judge(p, g))
            if side and not self.db.take([day]):
                years = str(g["from"]) if g["from"] == g["to"] else f"{g['from']} to {g['to']}"
                steps.append({"did": f"Said {years}, and the fixed rules said too {side}", "why": "it gets one more try, and isn't told which rule or which year"})
                try:
                    new = self.ai.ask(front, back, {**context, "hint": {"from": g["from"], "to": g["to"], "side": side}})
                    if any(x["kind"] == "clash" for x in self._judge(p, new)["lines"]): steps.append({"did": "Tried once more, and the rules still didn't agree", "why": "so this is the first answer"})
                    else: g = {**new, "question": new["question"] or (g["question"] if new["from"] != new["to"] else ""), "need_back": g["need_back"] and new["from"] != new["to"]}; steps.append({"did": "Tried once more, and the rules agreed", "why": ""})
                except ServiceError as e: print("second try:", e, flush=True); steps.append({"did": "Gemini didn't answer the second time", "why": "so this is the first answer"})
            return {**g, "by": self.ai.label, "steps": steps}
        finally: self.steps.pop(p["id"], None)

    def date(self, id, use_ai, who, strict=False, live=False):
        """A guess to show the person. `who` is (visitor, address) for guests and None for the owner. With `strict` it is Gemini's
        answer or a ServiceError, and never a rough guess instead. A sample has a saved answer. With `live`, Gemini is asked about it
        now, within a small daily limit of its own, and the saved answer is there if that doesn't work."""
        p = self.photo(id); d = self.folder(id); family = p["scope"] == "family"
        look = json.loads(p["look"]); kind = f"{look['tone']}, {look['shape']}"
        past = self.corrections(kind) if family else []
        g, note = None, None
        had = json.loads(p["guess"]) if p["guess"] else None
        if had and had["how"] == "rough": had = None               # a real answer is never replaced by a rough guess
        if use_ai and p["raw_name"].startswith("demo:"):
            item = self.demo.get(p["raw_name"][5:]); day = ("live-day", "", self.cfg.guest_live_per_day)
            if live:
                full = self.db.take([day] + [("live-visitor", w, self.cfg.guest_live_per_visitor) for w in who or () if w])
                if full: note = {"live-visitor": "You have used today's live runs on the samples.", "live-day": "Today's live runs on the samples are used up."}[full]
                else:
                    try: g = {**self._ask(p, self._small(d / "plain.jpg"), None, {}, day), "live": True}      # the print alone: a back someone added isn't part of the sample
                    except ServiceError as e: note = f"{e}."
                if note: note += " This is the answer saved earlier."
            if g is None: g = {**item["guess"], "by": item["guess_by"]}
        elif use_ai:
            front = self._small(d / "plain.jpg"); back = self._small(d / "back-view.jpg") if (d / "back-view.jpg").exists() else None
            key = hashlib.sha256(front + b"|" + (back or b"")).hexdigest()
            kept = None if family else self.db.one("select answer from ai_cache where key=?", key)
            if kept: g = json.loads(kept["answer"])
            else:
                if family: full = self.db.take([("ai-owner", "", self.cfg.owner_ai_per_day)])
                else: full = self.db.take([("ai-day", "", self.cfg.guest_ai_per_day)] + [("ai-visitor", w, self.cfg.guest_ai_per_visitor) for w in who if w])
                if full and strict: raise ServiceError("Today's AI limit is reached", 429)
                if full: note = {"ai-visitor": "You have used today's live AI guesses. The sample photos still work.", "ai-day": "Today's live AI guesses are used up. The sample photos still work."}.get(full, "Today's AI limit is reached.") + " Here is a rough guess instead."
                else:
                    try:
                        # A guest's photo is sent alone. Family names and corrections only go along with the owner's own photos.
                        g = self._ask(p, front, back, {"names": self.names(30), "corrections": past} if family else {}, ("ai-owner", "", self.cfg.owner_ai_per_day) if family else ("ai-day", "", self.cfg.guest_ai_per_day))
                        if not family: self.db.run("insert or replace into ai_cache values(?,?,?)", key, json.dumps(g), now())
                    except ServiceError as e:
                        if strict: raise
                        note = f"{e}. Here is a rough guess instead."
        if g is None and had: g = had; note = note and note.replace("Here is a rough guess instead.", "The earlier answer is still here.")
        if g is None: g = {**dating.rough_guess(look, past), "by": "a rough guess, without AI"}
        self.db.update("photos", id, guess=json.dumps(g))
        return {**g, "check": self._judge(p, g), "note": note, "learned": len([c for c in past if c["look"] == kind])}

    # ---- the family years, and looking again -----------------------------------------------------------------------

    def facts(self): return self.db.all("select id, kind, who, year from facts order by year, who")

    def add_fact(self, kind, who, year):
        who = metadata.clean(who, 80)
        try: year = metadata.parse(str(year or "").strip())[0]
        except metadata.DateError as e: raise Refused(str(e), 400) from None
        if kind not in rules.KINDS or not who: raise Refused("Please give a name and a year.", 400)
        if len(self.facts()) >= 200: raise Refused("That's as many family years as I can keep.")
        self.put_fact(kind, who, year)

    def put_fact(self, kind, who, year): self.db.run("insert into facts(kind, who, year) values(?,?,?) on conflict(kind, who) do update set year=excluded.year", kind, who, year)

    def check(self, p, date_from, date_to, people, caption, facts=None):
        """The fixed rules, on any date for this photo. The family's years are only used on the family's own photos."""
        lo = metadata.parse(date_from)[0]; hi = metadata.parse(date_to)[0] if date_to else lo
        facts = [] if p["scope"] != "family" else self.facts() if facts is None else facts
        return rules.check(facts, json.loads(p["look"]) if p["look"] else {}, lo, hi, people, caption)

    def _years(self, p): return int(p["date_from"][:4]), int((p["date_to"] or p["date_from"])[:4])

    def look_again(self, before, use_ai=False, near=lambda id: {}):
        """After fixes were accepted: suggest years for up to three similar photos that are still unsure. `before` holds the photos as
        they were. `near` asks Pinecone which descriptions are close (similar.py), beside the names, words and session known here. A plain rule does it for free. With use_ai, one request to Gemini, words only, for all of them together.
        Suggestions wait in the owner's list of fixes, and change nothing by themselves."""
        if (self.cfg.data / "review.json").exists(): return {"suggested": 0, "note": None}      # a copy never suggests anything
        fixed = [(old, self.photo(old["id"])) for old in before]; fixed = [(o, n) for o, n in fixed if self._years(o) != self._years(n)]; wrong = len(fixed)
        fixed = [(o, n) for o, n in fixed if not any(x["kind"] == "clash" for x in self.check(n, n["date_from"], n["date_to"], json.loads(n["people"]), n["caption"])["lines"])]; wrong -= len(fixed); notes = []
        if wrong: notes.append("A new date doesn't fit the rules or your family years, so I suggested nothing from it.")
        open_ = self.db.one("select 1 from photos where scope='family' and status='saved' and date_to is not null limit 1"); close = [near(n["id"]) for _, n in fixed[:5]] if open_ else []
        if None in close: notes.append("Pinecone didn't answer, so I only compared names, captions and prints.")
        close = [c or {} for c in close] + [{}] * len(fixed)
        words = lambda p: {w for w in re.findall(r"\w{4,}", p["caption"].casefold())}; who = lambda p: {n.casefold() for n in json.loads(p["people"])}
        found = []
        for p in self.db.all("select * from photos where scope='family' and status='saved' and date_to is not null and id not in (select photo_id from fixes where status='new' and review_id not in ('again', 'timeline'))"):
            if p["id"] in {o["id"] for o, _ in fixed}: continue
            near = [(3 * len(who(p) & who(n)) + (k2 if (k2 := len(words(p) & words(n))) > 1 else 0) + bool(p["session_id"] and p["session_id"] == n["session_id"]) + 2 * (p["id"] in close[k]), k) for k, (_, n) in enumerate(fixed) if p["id"] in close[k] or p["look"] and json.loads(p["look"]) == json.loads(n["look"] or "{}")]
            if near and max(near)[0]: found.append((*max(near), p))
        found = sorted(found, key=lambda f: -f[0])[:3]
        if not found: return {"suggested": 0, "note": " ".join(notes) or None}
        got = None
        if use_ai:
            if self.db.take([("ai-owner", "", self.cfg.owner_ai_per_day)]): notes.append("Today's AI limit is reached, so I only used the plain rule.")
            else:
                about = lambda p, y: {"print": ", ".join(json.loads(p["look"]).values()), "from": y[0], "to": y[1], "people": json.loads(p["people"]), "caption": p["caption"], "clues": json.loads(p["guess"] or "{}").get("clues", [])}
                try: got = self.ai.again([{**about(n, self._years(o)), "real_from": self._years(n)[0], "real_to": self._years(n)[1]} for o, n in (fixed[k] for k in sorted({k for _, k, _ in found}))], [about(p, self._years(p)) for *_, p in found])
                except ServiceError as e: notes.append(f"{e}, so I only used the plain rule.")
        got_plain = got is None
        if got_plain:
            got = []
            for n, (score, k, p) in enumerate(found):
                new = fixed[k][1]; share = who(p) & who(new); by = close[k].get(p["id"]); same = bool(p["look"]) and json.loads(p["look"]) == json.loads(new["look"] or "{}"); a, b = rules.beside(self._years(p), self._years(new), 5 if by and score == 2 else 3)      # only alike in words: a wider guess
                got.append({"n": n, "from": a, "to": b, "why": f"{'The same kind of print' if same else 'A similar photo'}{', with ' + next(x for x in json.loads(p['people']) if x.casefold() in share) + ' in it too' if share else ''}, turned out to be {metadata.in_words(new['date_from'], new['date_to'])}" + (f". Pinecone found their descriptions close. {by}" if by else "")})
        done = 0
        for g in got:
            p = found[g["n"]][2]; r = rules.learn(self.facts(), json.loads(p["look"] or "{}"), self._years(p), (g["from"], g["to"]), json.loads(p["people"]), p["caption"])
            if not r: continue
            a, b, limit = r
            if limit and got_plain: g["why"] += ("" if g["why"].endswith(".") else ".") + " " + limit
            date = (str(a), str(b) if b != a else None); had = self.db.one("select * from fixes where photo_id=? and review_id='again'", p["id"])
            if had and had["status"] != "new" and (had["date_from"], had["date_to"]) == date: continue      # already answered
            self.db.run("delete from fixes where photo_id=? and review_id='again'", p["id"])
            self.db.insert("fixes", photo_id=p["id"], who="Shoebox", date_from=date[0], date_to=date[1], caption=p["caption"], people=p["people"], note=g["why"], at=now(), review_id="again"); done += 1
        return {"suggested": done, "note": " ".join(notes) or None}

    def years_changed(self, old):
        """The family's years were changed: `old` is how they were. Runs the fixed rules again on every saved photo and suggests new
        years where the change matters. No AI. Suggestions wait in the owner's list, and `clash` counts photos that no longer fit."""
        new, done, clash = self.facts(), 0, 0
        for p in self.db.all("select * from photos where scope='family' and status='saved'"):
            now_, g = self._years(p), json.loads(p["guess"] or "{}")
            r = rules.again(old, new, json.loads(p["look"] or "{}"), now_, (g["from"], g["to"]) if g else None, json.loads(p["people"]), p["caption"])
            if not r: continue
            self.db.run("delete from fixes where photo_id=? and review_id='timeline' and status='new'", p["id"]); years, why = r
            if not years or years != now_ and len(p["date_from"]) > 4: clash += 1; continue      # a full date is never swapped for a year
            date = (str(years[0]), str(years[1]) if years[1] != years[0] else None)
            if years == now_ or self.db.one("select 1 from fixes where photo_id=? and review_id='timeline' and status='dismissed' and date_from=? and date_to is ?", p["id"], *date): continue
            self.db.run("delete from fixes where photo_id=? and review_id='timeline'", p["id"])
            self.db.insert("fixes", photo_id=p["id"], who="Shoebox", date_from=date[0], date_to=date[1], caption=p["caption"], people=p["people"], note=why, at=now(), review_id="timeline"); done += 1
        return {"suggested": done, "clash": clash}

    def memory(self):
        """What the owner's page shows under "What Shoebox remembers"."""
        n = self.db.one("select count(*) n, coalesce(sum(date_to is not null), 0) unsure from photos where scope='family' and status='saved'")
        span = lambda a, b: str(a) if a == b else f"{a} to {b}"
        return {"dated": n["n"], "unsure": n["unsure"], "facts": self.facts(),
                "learned": [{"print": c["look"], "guessed": span(c["guess_from"], c["guess_to"]), "really": span(c["real_from"], c["real_to"]), "caption": c["caption_after"] or ""} for c in self.corrections(limit=12)]}

    # ---- saving ---------------------------------------------------------------------------------------------------

    @staticmethod
    def _checked(date_from, date_to, caption, people):
        try:
            date_from = str(date_from or "").strip(); date_to = str(date_to or "").strip() or None
            when = metadata.taken_at(date_from, date_to)
        except metadata.DateError as e: raise Refused(str(e), 400) from None
        if date_to and metadata.parse(date_to)[0] == metadata.parse(date_from)[0]: date_to = None
        if not isinstance(people, list): raise Refused("Names must be a list.", 400)
        seen = {}
        for n in people[:40]:
            n = metadata.clean(n, 80)
            if n: seen.setdefault(n.casefold(), n)
        return date_from, date_to, when, metadata.clean(caption, 500), list(seen.values())

    @staticmethod
    def _comment(p, date_from, date_to):
        """The note inside the finished file. A guess without AI has no clues worth keeping."""
        where, id = split(p["box_raw"]) if p["box_raw"] else (None, None); g = json.loads(p["guess"] or "{}")
        return metadata.comment(date_from, date_to, id if where == "box" else None, [] if g.get("how") == "rough" else g.get("clues") or [])

    def _finish(self, p, date_from, date_to, when, caption, people):
        """Make the finished file. Always a new name, so nothing is ever written over."""
        d = self.folder(p["id"])
        title = re.sub(r"[^\w]+", "-", caption or "photo", flags=re.U).strip("-")[:40].strip("-") or "photo"
        name = f"{date_from}{'_to_' + date_to if date_to else ''}_{title}_{stamp()}.jpg"
        out = self.render(p, json.loads(p["corners"]), p["turn"], p["clean"])
        f = d / name; f.write_bytes(imaging.to_jpeg(out, 94))
        try: metadata.write(f, date_from, date_to, caption, people, self._comment(p, date_from, date_to))
        except Exception: f.unlink(missing_ok=True); raise
        (d / "view.jpg").write_bytes(imaging.to_jpeg(imaging.fit(out, VIEW), 88)); (d / "thumb.jpg").write_bytes(imaging.to_jpeg(imaging.fit(out, 480), 85))
        return dict(date_from=date_from, date_to=date_to, taken_at=when, decade=f"{int(when[:4]) // 10 * 10}s", caption=caption, people=json.dumps(people, ensure_ascii=False),
                    finished_file=name, finished_name=name, box_finished=None, box_error=None)

    def save(self, id, date_from, date_to, caption, people):
        p = self.photo(id)
        if p["status"] != "draft": raise Refused("This photo is already in the box.")
        v = self._checked(date_from, date_to, caption, people)
        new = self._finish(p, *v)
        with self.db.tx():
            self.db.update("photos", id, status="saved", **new); self._note(id, "Scanned", new)
            if p["scope"] == "family":
                self.db.remember_people(v[4]); self._learn(p, *v)
        self.file(id)
        return self.photo(id)

    def edit(self, id, date_from, date_to, caption, people, why="Corrected"):
        p = self.photo(id)
        if p["status"] != "saved": raise Refused("This photo isn't in the box yet.")
        v = self._checked(date_from, date_to, caption, people)
        if (v[0], v[1], v[3], v[4]) == (p["date_from"], p["date_to"], p["caption"], json.loads(p["people"])): return p
        new = self._finish(p, *v)
        with self.db.tx():
            self.db.update("photos", id, **new); self._note(id, why, new)
            if v[:2] != (p["date_from"], p["date_to"]): self.db.run("delete from fixes where photo_id=? and review_id in ('timeline', 'again') and status='new'", id)      # it was about the old years
            if p["scope"] == "family":
                self.db.remember_people([n for n in v[4] if n not in json.loads(p["people"])])
                self._learn({**p, "guess": p["guess"] or json.dumps({"from": int(p["taken_at"][:4]), "to": int(p["taken_at"][:4]), "clues": [], "caption": p["caption"]})}, *v)
        self.file(id)
        return self.photo(id)

    def _note(self, id, why, v):
        self.db.insert("history", photo_id=id, at=now(), why=why, **{k: v[k] for k in ("date_from", "date_to", "caption", "people", "finished_file", "finished_name")})

    def _learn(self, p, date_from, date_to, when, caption, people):
        g = json.loads(p["guess"]) if p["guess"] else None
        if not g: return
        lo = metadata.parse(date_from)[0]; hi = metadata.parse(date_to)[0] if date_to else lo
        look = json.loads(p["look"])
        # A stamp read right teaches nothing. Anything the person narrowed or changed does.
        if (g["from"], g["to"]) == (lo, hi): return
        self.db.run("delete from corrections where photo_id=?", p["id"])
        self.db.insert("corrections", photo_id=p["id"], at=now(), look=f"{look['tone']}, {look['shape']}", clue="; ".join(g.get("clues", [])[:2])[:200] if g.get("how") != "rough" else "",
                       guess_from=g["from"], guess_to=g["to"], real_from=lo, real_to=hi, caption_before=g.get("caption"), caption_after=caption)

    # ---- filing ----------------------------------------------------------------------------------------------------

    def file(self, id):
        try: self._file(id)
        finally: self.finished()

    def _file(self, id):
        """Put this photo's files in the archive if they aren't there. A failure is kept and tried again later, and never loses the photo.
        Only the family's own photos go. A visitor's photo is theirs to download, and isn't kept."""
        p = self.photo(id)
        if p["status"] != "saved" or p["scope"] != "family": return
        d = self.folder(id)
        try:
            if not p["box_raw"]:
                n = f"{p['created_at'][:10]}_raw_{id}"
                b = self.box.upload([bx.RAW], f"{n}.{p['raw_file'].split('.')[-1]}", (d / p["raw_file"]).read_bytes())
                for f in d.glob("back.*"): self.box.upload([bx.RAW], f"{n}_back{f.suffix}", f.read_bytes())
                # Only now is its ID in Box known. It goes into the finished copy, which hasn't been sent yet and never changes after that.
                if not p["box_finished"]: metadata.recomment(d / p["finished_file"], self._comment({**p, "box_raw": b}, p["date_from"], p["date_to"]))
                self.db.update("photos", id, box_raw=b)
            if not p["box_finished"]:
                b = self.box.upload([bx.FINISHED, p["decade"]], p["finished_name"], (d / p["finished_file"]).read_bytes(), taken=p["taken_at"])
                with self.db.tx():
                    self.db.update("photos", id, box_finished=b, box_error=None)
                    self.db.run("update history set box_finished=? where photo_id=? and finished_name=?", b, id, p["finished_name"])
        except (ServiceError, KeyError, ValueError, IndexError, RuntimeError) as e:
            print("filing:", e, flush=True); self.db.update("photos", id, box_error="waiting")

    def waiting(self): return [r["id"] for r in self.db.all("select id from photos where scope='family' and status='saved' and box_finished is null")]

    def file_waiting(self, limit=25):
        for id in self.waiting()[:limit]:
            self.file(id)
            if self.photo(id)["box_error"]: break
        return len(self.waiting())

    # ---- showing --------------------------------------------------------------------------------------------------

    def record(self, p, facts=None):
        """A few plain lines on how this photo got its date."""
        g = json.loads(p["guess"]) if p["guess"] else None; out = [g["why"]] if g and g.get("why") else [told(g, g["by"])] if g else ["You gave the date. Nothing was guessed."]
        lines = self.check(p, p["date_from"], p["date_to"], json.loads(p["people"]), p["caption"], facts)["lines"]
        return out + ["Rule check: " + " ".join(x["text"] for x in lines), "No face was redrawn. " + ("Only colour and contrast were lifted." if p["clean"] else "The print was only straightened."),
                      f"Written into the file and read back: {p['taken_at'][:10].replace(':', '-')}."]

    def card(self, p, facts=None):
        return {"record": self.record(p, facts), "id": p["id"], "date_from": p["date_from"], "date_to": p["date_to"], "date": metadata.in_words(p["date_from"], p["date_to"]), "taken_at": p["taken_at"], "decade": p["decade"],
                "caption": p["caption"], "people": json.loads(p["people"]), "thumb": f"/photo/{p['id']}/thumb.jpg?v={p['finished_name'][-10:-4]}", "view": f"/photo/{p['id']}/view.jpg?v={p['finished_name'][-10:-4]}",
                "in_box": bool(p["box_finished"]), "archive": NAMES[split(p["box_finished"])[0]] if p["box_finished"] else None, "box": p["box_error"] or ("filed" if p["box_finished"] else "waiting"), "box_link": self.box.link(p["box_finished"]) if p["scope"] == "family" and p["box_finished"] else None, "scope": p["scope"]}

    def cards(self, scope, visitor=None):
        q = "select * from photos where scope=? and status='saved'" + (" and visitor=?" if visitor else "") + " order by taken_at, created_at"
        facts = self.facts()
        return [self.card(p, facts) for p in self.db.all(q, scope, *([visitor] if visitor else []))]

    def history(self, id): return [{**h, "people": json.loads(h["people"]), "date": metadata.in_words(h["date_from"], h["date_to"])} for h in self.db.all("select at,why,date_from,date_to,caption,people,finished_name from history where photo_id=? order by id desc", id)]

    def sweep(self, hours=None):
        """Clear guest scans, forgotten drafts and half-written files off the disk."""
        since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=self.cfg.guest_hours if hours is None else hours); old = since.isoformat(timespec="milliseconds")
        for r in self.db.all("select id from photos where created_at<? and (scope='guest' or status='draft')", old):
            shutil.rmtree(self.folder(r["id"]), ignore_errors=True)
            with self.db.tx(): self.db.run("delete from photos where id=?", r["id"]); self.db.run("delete from history where photo_id=?", r["id"])
        known = {r["id"] for r in self.db.all("select id from photos")}
        for d in self.cfg.photos.iterdir():                        # a scan that broke off before it reached the catalog, or a file ExifTool didn't finish
            if d.is_dir() and d.stat().st_mtime < since.timestamp():
                if d.name not in known: shutil.rmtree(d, ignore_errors=True)
                else:
                    for f in d.glob("*_exiftool_tmp"): f.unlink(missing_ok=True)
        self.db.run("delete from ai_cache where at<?", old)
        self.db.run("delete from usage where day<?", old[:10]); self.db.run("delete from picked where photo_id not in (select id from photos)")
        self.db.set("swept", time.time())
