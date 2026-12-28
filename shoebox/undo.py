"""Scanning sessions and Undo.

A checkpoint of the whole computer is taken before each session. Undo restores it, so the catalog, the learned
corrections and the files on this machine all go back together. The archive is outside the machine and does not rewind, so a
signed ticket goes along: the page keeps it, a copy goes to the archive, and after the rewind it says which copies to set aside.
"""
import json
import os
import secrets
import threading
import time

from . import box as bx
from .archive import Refused, stamp
from .config import code_version
from .db import now, today
from .gateway import ServiceError
from .shelf import split
from .sprite import SpriteError

IDLE = 2 * 3600


class Undo:
    def __init__(self, cfg, db, sprite, box, archive, sign):
        self.cfg, self.db, self.sprite, self.box, self.archive, self.sign = cfg, db, sprite, box, archive, sign
        self.lock = threading.Lock(); self.busy = False
        self.file = cfg.data / "undo.json"                     # written after the checkpoint, so a real rewind makes it vanish
        self.retired = cfg.data / "retired.json"

    def boot(self):
        """After any start. A session still marked "opening" is the state its own checkpoint saved."""
        if self.db.run("update sessions set status='undone', ended_at=? where status='opening'", now()).rowcount: self.db.set("relist", True)      # files added since then are news to this catalog
        s = self.state()
        if s and s["state"] == "rewinding":                    # the machine restarted without going back
            self._write({**s, "state": "failed", "error": "the computer restarted without rewinding"})

    # ---- sessions -------------------------------------------------------------------------------------------------

    def open_session(self):
        s = self.db.one("select * from sessions where status='open' order by started_at desc limit 1")
        if s and time.time() - self.db.get("last_change", 0) > IDLE: self.end(); return None
        return s

    def ensure(self):
        """The open session, or a new one with its own checkpoint. Every change to the family archive goes through here."""
        if self.busy: raise Refused("The computer is busy rewinding.", 503)
        with self.lock:
            s = self.open_session()
            if not s:
                id = "session-" + stamp()
                with self.sprite.held(), self.db.lock:                            # nobody else writes to the catalog while the disk is saved
                    self.db.set("last_change", time.time())
                    self.db.insert("sessions", id=id, started_at=now(), status="opening", code=code_version())
                    try: point = self.sprite.checkpoint(id)
                    except SpriteError as e:
                        self.db.run("delete from sessions where id=?", id); print("checkpoint:", e, flush=True)
                        raise Refused("I could not save a checkpoint, so I haven't started. Nothing was changed. Please try again.", 503) from None
                    self.db.update("sessions", id, status="open", checkpoint=json.dumps(point))
                s = self.db.one("select * from sessions where id=?", id)
            self.db.set("last_change", time.time())
            return s

    def end(self): self.db.run("update sessions set status='closed', ended_at=? where status='open'", now())

    def last(self):
        """The batch that Undo would take back, or None."""
        s = self.db.one("select * from sessions where status in ('open','closed') and checkpoint is not null order by started_at desc limit 1")
        if not s: return None
        n = self.db.one("select count(distinct photo_id) n from history where at>=?", s["started_at"])["n"]
        return {"id": s["id"], "started_at": s["started_at"], "open": s["status"] == "open", "changes": n, "possible": s["code"] == code_version()}

    # ---- undo -----------------------------------------------------------------------------------------------------

    def state(self):
        try: return json.loads(self.file.read_text())
        except (FileNotFoundError, ValueError): return None

    def _write(self, s): t = self.file.with_suffix(".tmp"); t.write_text(json.dumps(s)); os.replace(t, self.file)

    def ticket(self, s):
        since = s["started_at"]
        rows = self.db.all("select h.photo_id, h.finished_name, h.box_finished from history h join photos p on p.id=h.photo_id where h.at>=? and p.scope='family'", since)
        return {"nonce": secrets.token_hex(8), "session": s["id"], "started_at": since, "at": now(), "photos": sorted({r["photo_id"] for r in rows}),
                "files": [[r["finished_name"], r["box_finished"]] for r in rows if r["box_finished"]],
                # The limits on AI use must not go back in time too.
                "tigris": self.box.used(), "usage": [[u["day"], u["kind"], u["who"], u["n"]] for u in self.db.all("select * from usage where day=?", today())][:500], "review": self.db.get("review")}

    def start(self):
        if self.busy: raise Refused("The computer is already rewinding.", 409)
        last = self.last()
        if not last: raise Refused("There is no batch to undo.")
        if not last["possible"]: raise Refused("Shoebox itself was updated after that batch, and going back would undo the update too. Please correct those photos one by one.")
        s = self.db.one("select * from sessions where id=?", last["id"]); point = json.loads(s["checkpoint"]); t = self.ticket(s)
        self.busy = True
        try:
            self.sprite.awake(5)
            try: self.box.upload([bx.UNDO], f"undo_{stamp()}.json", json.dumps({k: t[k] for k in ("session", "started_at", "at", "photos", "files")}, indent=1).encode(), "application/json")
            except (ServiceError, KeyError, ValueError) as e: print("archive, undo note:", e, flush=True)
            signed = self.sign.dumps(t)
            mode = self.cfg.load_platform() and self.cfg.undo_mode() or "restore"
            self._write({"nonce": t["nonce"], "state": "rewinding", "mode": mode})
        except BaseException: self.busy = False; raise
        threading.Thread(target=self._go, args=(mode, point, t["nonce"], signed), daemon=True).start()
        return {"ticket": signed, "mode": mode, "changes": last["changes"]}

    def _go(self, mode, point, nonce, signed):
        time.sleep(1.2)                                        # let the page have its answer first
        try:
            if mode == "restore":
                with self.sprite.held(), self.db.lock: self.sprite.restore(point)
            else:
                new = self.cfg.main_name if self.sprite.me == self.cfg.fallback_name else self.cfg.fallback_name
                with self.sprite.held(): self.sprite.destroy(new); self.sprite.fork(point, new)
                url = self.cfg.public_url(new)
                self._write({"nonce": nonce, "state": "moved", "mode": mode, "url": url})
                self.retired.write_text(json.dumps({"url": url}))
        except Exception as e:
            print("undo:", e, flush=True)
            self._write({"nonce": nonce, "state": "failed", "mode": mode, "error": str(e)[:300]})
        finally: self.busy = False

    def finish(self, signed):
        """After the rewind: remember it, carry the limits over, and set aside the copies that no longer count."""
        try: t = self.sign.loads(signed)
        except Exception: raise Refused("I don't recognise that undo ticket.", 400) from None
        done = self.db.get("undone", [])
        if t["nonce"] in [u["nonce"] for u in done]: return {"set_aside": 0, "again": True}
        st = self.state()
        if st and st["nonce"] == t["nonce"]: raise Refused("The computer hasn't rewound yet.")
        moved = 0
        for u in t["usage"]:
            self.db.run("insert into usage values(?,?,?,?) on conflict(day,kind,who) do update set n=max(n,excluded.n)", *u)
        self.box.carry_calls(t.get("tigris"))
        if t["review"] and not self.db.get("review"): self.db.set("review", t["review"])
        for _, id in t["files"]: moved += bool(self.box.tidy(id, [bx.OLD]))
        for id in t["photos"]:                                 # a photo that existed before the batch gets its old copy back in place
            p = self.db.one("select * from photos where id=?", id)
            if p and p["box_finished"]: self.box.tidy(p["box_finished"], [bx.FINISHED, p["decade"]])
        self.db.run("update sessions set status='undone', ended_at=? where id=?", now(), t["session"])
        self.db.set("undone", (done + [{"nonce": t["nonce"], "at": t["at"], "session": t["session"], "photos": len(t["photos"])}])[-50:])
        return {"set_aside": moved, "files": len(t["files"]), "in_tigris": sum(split(r)[0] == "tigris" for _, r in t["files"]), "again": False}
