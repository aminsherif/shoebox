"""Where finished files go: Box when its connector is there, else a private Tigris bucket, else nowhere yet.

Every stored file gets a row in `stored` and a reference that starts with its archive ("box:123", "tigris:Shoebox/…"), so
an ID from one archive can never be used in the other. If Box is connected later, `copy_to_box` copies over whatever went
to Tigris. The Tigris files stay where they are.
"""
import datetime
import hashlib
import json
import re
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path

from . import gateway
from .box import FINISHED, GUESTS, OLD, RAW, TOP, GatewayBox, LocalBox, safe_name, sha1
from .db import now
from .gateway import ServiceError

NAMES = {"box": "Box", "tigris": "Tigris"}
BUCKET = re.compile(r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]")


class Full(ServiceError):
    """We are close to the end of the free Tigris allowance, so we stop by ourselves."""


def split(ref):
    """("box", "123") from "box:123". A bare ID is from before Tigris was added, when Box was the only archive."""
    where, _, id = (ref or "").partition(":")
    return (where, id) if where in NAMES and id else ("box", ref)


def key_path(key): return urllib.parse.quote(key, safe="/~")


class GatewayTigris:
    """The S3 calls we need, through the Sprite's Tigris connector. The gateway signs them. It can add, read and list, never delete."""
    label = "Tigris"

    def __init__(self, bucket): self.bucket = bucket

    def ready(self): return bool(self.bucket and gateway.find("tigris"))

    def _call(self, path, body=None, headers=None, method="GET", timeout=60):
        b = gateway.find("tigris") if self.bucket else None
        if not b: raise ServiceError("this computer has no access to Tigris", 403)
        return gateway.request(f"{b}/{self.bucket}{path}", body, headers, method, timeout)

    def put(self, key, data, kind): self._call("/" + key_path(key), data, {"Content-Type": kind}, "PUT", 120)
    def get(self, key): return self._call("/" + key_path(key), timeout=120)

    def page(self, prefix, after=None):
        """Up to 1,000 files as [(key, size)], and where to go on from. Each page counts as one list request."""
        q = {"list-type": "2", "prefix": prefix, **({"continuation-token": after} if after else {})}
        try: root = ET.fromstring(self._call("?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)))
        except ET.ParseError: raise ServiceError("Tigris gave a list I couldn't read") from None
        tag = lambda e, n: next((c.text or "" for c in e if c.tag.split("}")[-1] == n), "")
        found = [(tag(c, "Key"), int(tag(c, "Size") or 0)) for c in root if c.tag.split("}")[-1] == "Contents"]
        return found, (tag(root, "NextContinuationToken") or None) if tag(root, "IsTruncated") == "true" else None


class LocalTigris:
    """Stand-in: a folder on this computer."""
    label = "a local folder standing in for Tigris"

    def __init__(self, root): self.root = Path(root); self.broken = False; self.log = []; self.bucket = "local-bucket"
    def ready(self): return not self.broken

    def _do(self, what):
        if self.broken: raise ServiceError("Tigris is not answering")
        self.log.append(what)

    def put(self, key, data, kind): self._do("put"); p = self.root / key; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data)

    def get(self, key):
        self._do("get"); p = self.root / key
        if not p.is_file(): raise ServiceError("HTTP 404: NoSuchKey", 404)
        return p.read_bytes()

    def page(self, prefix, after=None):
        self._do("list"); return sorted((p.relative_to(self.root).as_posix(), p.stat().st_size) for p in self.root.rglob("*") if p.is_file() and p.relative_to(self.root).as_posix().startswith(prefix)), None


class Shelf:
    def __init__(self, cfg, db, box=None, tigris=None):
        self.cfg, self.db, self.box, self.tigris = cfg, db, box, tigris
        self.busy = threading.Lock(); self.copying = {"running": False, "failed": 0}; self._seen = (0, None)

    # ---- which archive --------------------------------------------------------------------------------------------

    def current(self):
        """Box if this computer may use it, else Tigris, else None. Box being connected but not answering doesn't mean Tigris."""
        w = "box" if self.box and self.box.ready() else "tigris" if self.tigris and self.tigris.ready() else None
        self._seen = (time.monotonic() + (2 if gateway.quiet() else 30), w); return w

    def name(self):
        """For showing on the page, so it may be half a minute old."""
        w = self._seen[1] if time.monotonic() < self._seen[0] else self.current()
        return NAMES.get(w)

    # ---- the free Tigris allowance --------------------------------------------------------------------------------

    def used(self):
        m = self.db.get("tigris_calls") or {}; month = now()[:7]
        return {"bytes": self.db.one("select coalesce(sum(bytes),0) n from stored where archive='tigris'")["n"], "calls": m.get("n", 0) if m.get("month") == month else 0, "month": month}

    def _count_call(self):
        with self.db.tx():
            u = self.used()
            if u["calls"] >= self.cfg.tigris_max_calls: raise Full("this month's free Tigris requests are nearly used up", 429)
            self.db.set("tigris_calls", {"month": u["month"], "n": u["calls"] + 1})

    def carry_calls(self, was):
        """Undo rewinds our count along with everything else, but Tigris's own count doesn't go back."""
        u = self.used()
        if was and was.get("month") == u["month"] and was.get("calls", 0) > u["calls"]: self.db.set("tigris_calls", {"month": u["month"], "n": was["calls"]})

    def full(self):
        u = self.used()
        return "space" if u["bytes"] >= self.cfg.tigris_max_bytes else "requests" if u["calls"] >= self.cfg.tigris_max_calls else None

    # ---- adding files ---------------------------------------------------------------------------------------------

    def _keep(self, where, id, folders, name, size, sha=None):
        self.db.run("insert or ignore into stored(archive,ref,folders,name,bytes,sha,at) values(?,?,?,?,?,?,?)", where, f"{where}:{id}", json.dumps(folders, ensure_ascii=False), name, size, sha, now())
        return f"{where}:{id}"

    def upload(self, folders, name, data: bytes, kind="image/jpeg", taken=None) -> str:
        """Add one file under a name that is never used again, and return its reference. The same name twice is the same file. `taken`
        is for a dated photo: Box can keep that date too."""
        folders = [safe_name(f) for f in folders]; name = safe_name(name)
        had = self.db.one("select ref from stored where name=? order by archive limit 1", name)
        if had: return had["ref"]
        where = self.current()
        if where == "box": id = self.box.upload(folders, name, data, kind, taken)
        elif where == "tigris":
            if self.used()["bytes"] + len(data) > self.cfg.tigris_max_bytes: raise Full("the free Tigris space is nearly used up", 507)
            id = "/".join((TOP, *folders, name)); self._count_call(); self.tigris.put(id, data, kind)
        else: raise ServiceError("no archive is connected", 403)
        return self._keep(where, id, folders, name, len(data), hashlib.sha256(data).hexdigest())

    def link(self, ref):
        where, id = split(ref); return self.box.link(id) if ref and where == "box" and self.box else None

    def original(self):
        """For prove.sh: the newest untouched capture in Box, as Box has it now, and what Box says to a second file with its name."""
        r = self.db.one("select ref, name, sha from stored where archive='box' and folders=? order by at desc limit 1", json.dumps([RAW]))
        if not r or not self.box: return None
        id = split(r["ref"])[1]; f = self.box.info(id); data = self.box.get(id, 20_000_000)
        if f["name"] != r["name"] or f["parent"]["id"] != self.box.folder([RAW]): raise ServiceError("the original was moved or renamed in Box, so it can't be used for this")
        try: self.box.upload([RAW], r["name"], b"Not the photo. Box should refuse this."); second = 201
        except ServiceError as e: second = e.status
        return {"sha1": sha1(data), "etag": f["etag"], "modified_at": f["modified_at"], "whole": f["sha1"] == sha1(data) and hashlib.sha256(data).hexdigest() == r["sha"], "second": second}

    # ---- after an Undo, and before a move to Box ------------------------------------------------------------------

    def relist(self):
        """Read the bucket's list once, and note any file the catalog has forgotten because it was rewound."""
        after = None
        try:
            while True:
                self._count_call(); found, after = self.tigris.page(TOP + "/", after)
                with self.db.tx():
                    for key, size in found:
                        parts = key.split("/")
                        if len(parts) > 2 and parts[-1]: self._keep("tigris", key, parts[1:-1], parts[-1], size)
                if not after: self.db.set("relist", False); self.db.set("unlisted", False); return True
        except ServiceError as e:
            print("tigris, list:", e, flush=True)
            if e.status == 403: self.db.set("relist", False); self.db.set("unlisted", True)      # the connector or key doesn't allow lists, so asking again won't help
            return False

    # ---- Box was connected later ----------------------------------------------------------------------------------

    def to_copy(self):
        """Visitors' photos from before stay where they are: nothing of theirs goes to Box."""
        return self.db.all("select * from stored t where archive='tigris' and folders not like ? and not exists(select 1 from stored b where b.archive='box' and b.name=t.name) order by at, name", f'["{GUESTS}"%')

    def copy_to_box(self, stop=lambda: False):
        """Copy what went to Tigris into Box, one file at a time. Safe to stop and to run again. Returns how many are left."""
        if not self.busy.acquire(blocking=False): return len(self.to_copy())
        try:
            self.copying = {"running": True, "failed": 0}; row = 0
            if self.current() != "box" or not self.tigris: return len(self.to_copy())
            if self.tigris.ready() and self.db.get("relist") is not False: self.relist()
            for f in self.to_copy():
                if stop() or row >= 3: break
                try:
                    data = self.tigris.get(split(f["ref"])[1])
                    if len(data) != f["bytes"] or f["sha"] and hashlib.sha256(data).hexdigest() != f["sha"]: raise ServiceError("the copy from Tigris was not whole")
                    folders = json.loads(f["folders"])
                    # A finished copy that no photo uses any more was corrected or undone.
                    if folders[0] == FINISHED and not self.db.one("select 1 from photos where finished_name=?", f["name"]): folders = [OLD]
                    dated = self.db.one("select taken_at from photos where finished_name=?", f["name"]) or {}
                    id = self.box.upload(folders, f["name"], data, taken=dated.get("taken_at"), kind={"pdf": "application/pdf", "json": "application/json", "png": "image/png", "webp": "image/webp"}.get(f["name"].rsplit(".", 1)[-1], "image/jpeg"))
                    if stop(): break
                    with self.db.tx():
                        ref = self._keep("box", id, folders, f["name"], len(data), hashlib.sha256(data).hexdigest())
                        for table, col in (("photos", "box_raw"), ("photos", "box_finished"), ("history", "box_finished")): self.db.run(f"update {table} set {col}=? where {col}=?", ref, f["ref"])
                    row = 0
                except (ServiceError, KeyError, ValueError, IndexError) as e:
                    print("copy to box:", f["name"], e, flush=True); self.copying["failed"] += 1; row += 1
            return len(self.to_copy())
        finally: self.copying["running"] = False; self.busy.release()

    def status(self):
        """For the owner's page and smoke.sh. `sample` is one stored file, for checking that nobody else can open it."""
        running = self.copying["running"]; u = self.used(); left = self.to_copy()      # in this order, or a copy that ends in between looks unfinished
        s = self.db.one("select ref from stored where archive='tigris' order by at desc limit 1")
        b = getattr(self.tigris, "bucket", None); boxed = self.name() == "Box"
        ask = boxed and bool(self.db.get("relist")) and bool(self.tigris and self.tigris.ready())      # an undone batch may have left files we no longer know of
        return {"name": self.name(), "bucket": b, "used_mb": round(u["bytes"] / 1e6, 1), "calls": u["calls"], "full": self.full(), "to_copy": len(left) if boxed else 0, "check": ask, "unlisted": boxed and bool(self.db.get("unlisted")),
                "running": running, "failed": self.copying["failed"], "sample": f"{b}/{key_path(split(s['ref'])[1])}" if b and s else None}


def make(cfg, db):
    if cfg.backend == "sprite": return Shelf(cfg, db, GatewayBox(), GatewayTigris(cfg.tigris_bucket))
    beside = lambda n: cfg.data.parent / f"{cfg.data.name}-{n}"; s = Shelf(cfg, db, LocalBox(beside("box")), LocalTigris(beside("tigris")))
    s.box.broken = cfg.local_archive != "box"; s.tigris.broken = cfg.local_archive == "none"
    return s


def report(cfg) -> tuple[bool, str]:
    """One plain line for deploy.sh and smoke.sh. The check of Tigris is a read of a file that isn't there, so it stores nothing."""
    if gateway.find("box"): return True, "Box is connected, so Shoebox will use Box"
    if not gateway.find("tigris"): return False, "neither Box nor Tigris is connected yet, so photos wait safely on the Sprite"
    if not cfg.tigris_bucket: return False, "Tigris is connected, but no bucket is set. Run: SHOEBOX_BUCKET=your-bucket-name bash scripts/deploy.sh"
    try: GatewayTigris(cfg.tigris_bucket).get(f"{TOP}/no such file")
    except ServiceError as e:
        said = e.body.decode(errors="replace")
        if e.status == 404 and "NoSuchBucket" not in said and "NoSuchKey" in said: return True, f"Tigris is connected and the bucket {cfg.tigris_bucket} answers, so Shoebox will use Tigris"
        why = "there is no bucket with that name" if "NoSuchBucket" in said else "the key may not open this bucket, or the connector blocks it" if e.status == 403 else str(e)
        return False, f"Tigris is connected, but the bucket {cfg.tigris_bucket} did not answer: {why}" + (f". The connector's own example is: {hint}" if (hint := gateway.example("tigris")) else "")
    return False, f"the bucket {cfg.tigris_bucket} gave an answer I didn't expect"
