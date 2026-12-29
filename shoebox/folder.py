"""Date the whole folder: the agent works through up to ten photos waiting in Shoebox/To date, and the owner answers once.

One checkpoint is taken first. Every result stays a draft on this machine, so nothing is filed in Box before "Accept all". The
originals stay where they are. If Gemini's limit is reached, or Box stops answering, the run ends there and the rest keep waiting.
"""
import json
import threading
import time

from . import dating, gateway
from .archive import Refused
from .db import now
from .gateway import ServiceError
from .imaging import BadImage
from .metadata import in_words

MOST = 10                          # photos in one run
PAUSES = 6                         # short waits in one run, for Gemini's limit per minute or a moment without an answer, before it stops
WIDE = 10                          # a range of more years than this is a question for Grandma
HELD = ("ready", "corners", "ask")      # the three groups with a draft behind them


class Folder:
    def __init__(self, db, archive, todate, undo, papers, machine):
        self.db, self.archive, self.todate, self.undo, self.papers, self.machine = db, archive, todate, undo, papers, machine
        self.lock = threading.Lock(); self.thread = None

    @property
    def running(self): return self.lock.locked()

    def _get(self): return self.db.get("folder")
    def _put(self, r): self.db.set("folder", r)

    def boot(self):
        """After a restart in the middle of a run: what was dated is kept, and the photo it was on goes back to waiting."""
        r = self._get()
        if not r or r["state"] not in ("working", "filing"): return
        for i in r["items"]:
            if i["state"] == "working": self._drop(i)
        self._put({**r, "state": "stopped", "note": "Shoebox restarted before it was finished. What it had dated is here, and the rest are still waiting."})

    def _drop(self, i, state="waiting", why=""):
        if i.get("photo_id"): self.archive.discard(i["photo_id"])
        i.update(state=state, photo_id=None, why=why)

    def _draft(self, i):
        """The photo behind an item, while it is still waiting for a yes."""
        p = self.db.one("select * from photos where id=? and status='draft'", i["photo_id"]) if i["state"] in HELD else None
        return p

    def _go(self, work, *a):
        """Run in the background. The lock is already held, and is let go at the end."""
        def run():
            try:
                with self.machine.held(): work(*a)
            except Exception as e:
                print("folder:", repr(e), flush=True)
                r = self._get()
                if r:
                    for i in r["items"]:
                        if i["state"] == "working": self._drop(i)
                    self._put({**r, "state": "stopped", "note": "Something went wrong, so I stopped. The rest are still waiting."})
            finally: self.lock.release()
        self.thread = threading.Thread(target=run, daemon=True); self.thread.start()

    def _take(self):
        if not self.lock.acquire(blocking=False): raise Refused("I'm already working on the folder.")

    # ---- dating ---------------------------------------------------------------------------------------------------

    def start(self, ai):
        if ai is not True: raise Refused("Please agree to send these photos to Gemini first.", 400)
        self._take()
        try:
            old = self._get() or {"items": []}; held = [i for i in old["items"] if self._draft(i)]; have = {i["box_id"] for i in held}      # carrying on after a stop
            if len(held) >= MOST: raise Refused("Please answer these first: accept them, or put them back.")
            items = [i for i in self.todate.look()["items"] if not i["why"] and i["id"] not in have][:MOST - len(held)]
            if not items: raise Refused("Nothing else is waiting in the folder.")
            if held: s = self._batch(old)
            else: self._put(None); self.undo.end(); s = self.undo.ensure()      # a batch of its own, so one Undo takes back these photos and no others
            self._put({"state": "working", "session": s["id"], "at": now(), "note": "", "items": held + [{"box_id": i["id"], "name": i["name"], "state": "waiting", "photo_id": None, "why": ""} for i in items]})
            self._go(self._date_all, s["id"])
        except BaseException: self.lock.release(); raise
        return self.state()

    def _batch(self, r):
        """The checkpoint this run began with, opened again if it was closed, so that Undo still goes back to before the run. If
        something newer is in the way, or Shoebox was updated since, a new one."""
        last = self.undo.last()
        if last and last["id"] == r.get("session") and last["possible"] and not self.undo.busy:
            self.db.set("last_change", time.time()); self.db.run("update sessions set status='open', ended_at=null where id=?", last["id"])
        return self.undo.ensure()

    def _date_all(self, session):
        r = self._get(); end = ("done", ""); pauses = PAUSES
        for i in r["items"]:
            if self.undo.busy: return
            if i["state"] in HELD: continue
            i["state"] = "working"; self._put(r)
            try:
                self._open(i, session); self._put(r)
                while i["state"] == "working":
                    try: self._date(i)
                    except ServiceError as e:
                        short = str(e) == "Gemini did not answer" and gateway.passing(e); wait = (dating.pause(e) or (10 if short else None)) if pauses else None
                        if wait is None: raise
                        pauses -= 1; i["why"] = f"{'Gemini takes only so many requests a minute' if e.status == 429 else 'Gemini is busy'}, so I'm waiting {round(wait)} seconds."; self._put(r); time.sleep(wait); i["why"] = ""; self._put(r)
            except (Refused, BadImage) as e: self._drop(i, "failed", str(e))
            except ServiceError as e:
                print("folder:", e, flush=True); asked = i["photo_id"]
                if asked and (str(e) == dating.UNREADABLE or str(e).startswith("the answer")): self._drop(i, "failed", "Gemini's answer for this one made no sense. It is still waiting.")
                else: self._drop(i); end = ("stopped", f"{str(e) if asked else 'Box stopped answering'}, so I stopped there. The rest are still waiting in Box."); break
            self._put(r)
        self._put({**r, "state": end[0], "note": end[1]})

    def _open(self, i, session):
        f, data = self.todate.open(i["box_id"]); scan = self.archive.scan(data, "family", session=session)
        i["photo_id"] = scan["id"]; self.todate.opened(scan["id"], f)
        if not scan["sure"]: i.update(state="corners", why="I'm not sure where this print ends, so I haven't asked Gemini about it.")

    def _date(self, i):
        g = self.archive.date(i["photo_id"], True, None, strict=True); clash = [x["text"] for x in g["check"]["lines"] if x["kind"] == "clash"]
        lo, hi = (g["from"], g["to"]) if g["exact"] else g["check"]["narrow"] or (g["from"], g["to"])
        i.update(state="ask" if clash or hi - lo > WIDE else "ready", date_from=g["exact"] or str(lo), date_to=None if g["exact"] or lo == hi else str(hi), caption=g["caption"], question=g.get("question", ""),
                 clash=bool(clash), why=" ".join(clash) or (g["clues"] or [""])[0], did=[s["did"] for s in g.get("steps") or []])

    # ---- the owner's answer ---------------------------------------------------------------------------------------

    def accept(self):
        """Save and file every dated draft. A date that breaks a rule is left for the owner to open, and so is a print with unsure edges."""
        self._take()
        try:
            r = self._get() or {"items": []}; ids = [i["photo_id"] for i in r["items"] if i["state"] in ("ready", "ask") and not i["clash"] and self._draft(i)]
            if not ids: raise Refused("There is nothing to accept yet.")
            s = self._batch(r); self._put({**r, "state": "filing", "session": s["id"], "note": ""}); self._go(self._file_all, ids)
        except BaseException: self.lock.release(); raise
        return self.state()

    def _file_all(self, ids):
        r = self._get()
        for i in r["items"]:
            if self.undo.busy: return
            if i["photo_id"] not in ids: continue
            if self.todate.is_done(i["photo_id"]): self._drop(i, "saved"); self._put(r); continue      # dated by hand in the meantime
            try: self.archive.save(i["photo_id"], i["date_from"], i["date_to"], i["caption"], [])
            except Refused as e: print("folder:", e, flush=True); continue
            i["state"] = "saved"; self._put(r)
        self._put({**r, "state": "done"}); self.papers.record()

    def edit(self, box_id, date_from, date_to, caption):
        """The owner's own date for one draft, right in the list. It is still a draft, so nothing is filed."""
        self._take()
        try:
            r = self._get() or {"items": []}; i = next((i for i in r["items"] if i["box_id"] == box_id and i["state"] in ("ready", "ask") and self._draft(i)), None)
            if not i or self.undo.busy: raise Refused("That photo isn't in the list any more.", 404)
            a, b, _, words, _ = self.archive._checked(date_from, date_to, caption, []); clash = [x["text"] for x in self.archive.check(self._draft(i), a, b, [], words)["lines"] if x["kind"] == "clash"]
            i.update(state="ready", date_from=a, date_to=b, caption=words, clash=False, why=" ".join(["You set this date.", *clash])); self._put(r)
        finally: self.lock.release()
        return self.state()

    def put_back(self):
        """Throw the drafts away and close the list. The photos never left Box, so they are simply waiting again."""
        self._take()
        try:
            for i in (self._get() or {"items": []})["items"]:
                if self._draft(i): self.archive.discard(i["photo_id"])
            self._put(None)
        finally: self.lock.release()

    # ---- showing --------------------------------------------------------------------------------------------------

    def state(self):
        """What the page shows, or None when there has been no run since the list was closed."""
        r = self._get()
        if not r: return None
        running, out = self.running, []
        for i in r["items"]:
            p = self._draft(i); s = i["state"]; had = i["photo_id"] and self.db.one("select status, box_finished from photos where id=?", i["photo_id"])
            if s in HELD and not p: s = "saved" if had else "waiting"      # finished by hand, or cleared after a day
            row = {"name": i["name"], "box_id": i["box_id"], "state": s, "id": i["photo_id"], "why": i["why"]}
            if s == "working" and i["photo_id"]: row["steps"] = [x["did"] for x in self.archive.steps.get(i["photo_id"], [])]
            if i["photo_id"] and s != "waiting": row["thumb"] = f"/photo/{i['photo_id']}/{'view' if s == 'saved' else 'clean'}.jpg"
            if s == "saved": row["filed"] = not had or bool(had["box_finished"])
            if p: row["corners"] = json.loads(p["corners"])
            if i.get("date_from"): row.update({k: i[k] for k in ("date_from", "date_to", "caption", "question", "clash", "did")}, when=in_words(i["date_from"], i["date_to"]))
            out.append(row)
        held = [x for x in out if x["state"] in HELD]
        return {"state": r["state"], "session": r.get("session"), "running": running, "at": r["at"], "note": r["note"], "items": out, "held": len(held), "saved": sum(x["state"] == "saved" for x in out), "can_accept": sum(x["state"] in ("ready", "ask") and not x["clash"] for x in held)}
