"""Box, the first choice for the family archive. shelf.py decides when it is used.

The connector lets Shoebox list a folder, add a file, read one, and replace a file's contents in place. It refuses to move, rename,
describe or delete one, so nothing here tries: every photo has a new timestamped name, and the history is in SQLite.
"""
import hashlib
import json
import re
import secrets
from pathlib import Path

from . import gateway
from .gateway import ServiceError

TOP = "Shoebox"
RAW, FINISHED, ALBUMS, UNDO, OLD = "Raw captures", "Finished", "Albums", "Undo history", "Earlier copies"
TO_DATE, SAMPLES = "To date", "Public samples"
VOICES = "Grandma's voice"        # recordings the owner accepted, and their words (voice.py)
GUESTS = "Guest scans"             # visitors' photos used to go here. Nothing is added to it any more
MOST = 5000                        # files looked through in one folder


def sha1(data: bytes) -> str: return hashlib.sha1(data).hexdigest()


def created(taken):
    """When the print was taken, for Box's own "content created" date, or None. `taken` is the moment written into the file. Box
    refuses (400) any time before 1970, so older prints go without one. Their date is still inside the file."""
    if not taken or int(taken[:4]) < 1970: return None
    return taken[:10].replace(":", "-") + "T" + taken[11:19] + "Z"


def passing(e) -> bool:
    """As in gateway.py, and any other 5xx too: Box is only read again, so asking once more does no harm. Never a refusal (4xx)."""
    return gateway.passing(e) or isinstance(e, ServiceError) and e.status >= 500


def safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", name).strip(" .")[:180] or "photo"


class LocalBox:
    """Stand-in: a folder on this computer. Like the real one here, it can add, list, read and replace, but never move or delete.
    A file's ID is its path."""
    label = "a local folder standing in for Box"

    def __init__(self, root: Path): self.root = Path(root); self.broken = False; self.log = []; self.created = {}

    def ready(self): return not self.broken

    def _do(self, what):
        if self.broken: raise ServiceError("Box is not answering")
        self.log.append(what)

    def _path(self, folders): return self.root.joinpath(TOP, *map(safe_name, folders))
    def _about(self, p):
        s = p.stat(); id = p.relative_to(self.root).as_posix()
        return {"type": "file", "id": id, "name": p.name, "size": s.st_size, "sha1": sha1(p.read_bytes()), "etag": str(s.st_mtime_ns), "modified_at": str(s.st_mtime_ns), "parent": {"id": id.rpartition("/")[0]}}

    def upload(self, folders, name, data: bytes, kind="image/jpeg", taken=None) -> str:
        self._do("upload"); self.created[safe_name(name)] = created(taken); d = self._path(folders); d.mkdir(parents=True, exist_ok=True); p = d / safe_name(name)
        if p.exists():
            if p.read_bytes() != data: raise ServiceError("name in use", 409)
        else: p.write_bytes(data)
        return p.relative_to(self.root).as_posix()

    def folder(self, folders): self._do("list"); p = self._path(folders); return p.relative_to(self.root).as_posix() if p.is_dir() else None

    def files(self, folders, make=False, timeout=30):
        self._do("list"); d = self._path(folders)
        if make: d.mkdir(parents=True, exist_ok=True)
        return [self._about(p) for p in sorted(d.iterdir()) if p.is_file()] if d.is_dir() else []

    def _find(self, id):
        p = next((p for p in self.root.rglob("*") if p.is_file() and p.relative_to(self.root).as_posix() == id), None)      # so an ID can't lead out of the folder
        if not p: raise ServiceError("HTTP 404: not_found", 404)
        return p

    def info(self, id): self._do("info"); return self._about(self._find(id))

    def get(self, id, limit):
        self._do("get"); b = self._find(id).read_bytes()
        if len(b) > limit: raise ServiceError("the answer was too big", 413)
        return b

    def replace(self, file, data: bytes, kind):
        self._do("replace"); p = self._find(file["id"])
        if self._about(p)["etag"] != file["etag"]: raise ServiceError("HTTP 412: precondition_failed", 412)
        p.write_bytes(data)

    def link(self, id): return None


class GatewayBox:
    """The real one, through the Sprite's Box connector."""
    label = "Box"

    def __init__(self): self.ids = {}

    def _base(self):
        b = gateway.find("box")
        if not b: raise ServiceError("this computer has no access to Box", 502 if gateway.quiet() else 403)
        return b

    def ready(self): return bool(gateway.find("box"))

    def _call(self, path, body=None, headers=None, timeout=60):
        if isinstance(body, dict): body = json.dumps(body).encode(); headers = {"Content-Type": "application/json"}
        b = gateway.request(self._base() + path, body, headers, timeout=timeout)
        return json.loads(b) if b else {}

    @staticmethod
    def _clash(e: ServiceError):
        try:
            c = json.loads(e.body)["context_info"]["conflicts"]
            return (c[0] if isinstance(c, list) else c)["id"]
        except (ValueError, KeyError, IndexError, TypeError): raise e from None

    @staticmethod
    def _same(e: ServiceError, data):
        """The name is taken. That is fine if Box already has this very file, which happens when an answer got lost."""
        try:
            c = json.loads(e.body)["context_info"]["conflicts"]; c = c[0] if isinstance(c, list) else c
            if c["sha1"] == sha1(data): return c["id"]
        except (ValueError, KeyError, IndexError, TypeError): pass
        raise e

    # ---- folders --------------------------------------------------------------------------------------------------

    def _list(self, id, timeout=30):
        out = []
        while len(out) < MOST:
            got = self._call(f"/2.0/folders/{id}/items?fields=id,type,name,size,sha1,etag&limit=1000&offset={len(out)}", timeout=timeout)
            out += (new := got.get("entries") or [])
            if not new or len(out) >= int(got.get("total_count") or 0): break
        return out

    def folder(self, folders, make=False, timeout=30):
        """The ID of a folder, or None if it isn't there. With make, it is made."""
        parent, path = "0", ()
        for name in (TOP, *folders):
            path += (safe_name(name),)
            if path not in self.ids:
                id = next((i["id"] for i in self._list(parent, timeout) if i.get("type") == "folder" and i["name"].casefold() == path[-1].casefold()), None)
                if not id and not make: return None
                if not id:
                    try: id = self._call("/2.0/folders", {"name": path[-1], "parent": {"id": parent}}, timeout=timeout)["id"]
                    except ServiceError as e:
                        if e.status != 409: raise
                        id = self._clash(e)
                self.ids[path] = id
            parent = self.ids[path]
        return parent

    def _twice(self, work):
        """Folder IDs are remembered. If someone moved or deleted the folder, forget them and try once more."""
        try: return work()
        except ServiceError as e:
            if e.status != 404: raise
            self.ids.clear(); return work()

    def files(self, folders, make=False, timeout=30):
        """The files in one folder: id, name, size, sha1 and etag."""
        def work(): id = self.folder(folders, make, timeout); return [i for i in self._list(id, timeout) if i.get("type") == "file"] if id else []
        return self._twice(work)

    # ---- files ----------------------------------------------------------------------------------------------------

    def _send(self, path, about, data, kind, headers=None):
        edge = "shoebox" + secrets.token_hex(16)
        # Box needs "attributes" to come before the file.
        body = (f'--{edge}\r\nContent-Disposition: form-data; name="attributes"\r\n\r\n{json.dumps(about)}\r\n--{edge}\r\nContent-Disposition: form-data; name="file"; filename="upload"\r\n'
                f"Content-Type: {kind}\r\n\r\n").encode() + data + f"\r\n--{edge}--\r\n".encode()
        got = self._call(path, body, {"Content-Type": f"multipart/form-data; boundary={edge}", **(headers or {})}, timeout=120)["entries"][0]
        if (got.get("sha1") or self.info(got["id"])["sha1"]) != sha1(data): raise ServiceError("Box's fingerprint of the file isn't ours, so it didn't arrive whole")
        return got["id"]

    def upload(self, folders, name, data: bytes, kind="image/jpeg", taken=None) -> str:
        """Add a file, and check Box's SHA-1 of it against ours."""
        when = {"content_created_at": at} if (at := created(taken)) else {}
        def work(): return self._send("/upload/files/content", {"name": safe_name(name), "parent": {"id": self.folder(folders, make=True)}, **when}, data, kind)
        try: return self._twice(work)
        except ServiceError as e:
            if e.status == 409: return self._same(e, data)
            raise

    @staticmethod
    def _id(id):
        if not re.fullmatch(r"[A-Za-z0-9]{1,30}", str(id)): raise ServiceError("that isn't a Box file", 404)      # it becomes part of an address
        return id

    def info(self, id): return self._call(f"/2.0/files/{self._id(id)}", timeout=30)
    def get(self, id, limit): return gateway.request(f"{self._base()}/2.0/files/{self._id(id)}/content", timeout=60, limit=limit)

    def replace(self, file, data: bytes, kind):
        """New contents for a file, as it was when `file` was read. If-Match makes Box refuse (412) when someone changed it since."""
        self._send(f"/upload/files/{self._id(file['id'])}/content", {"name": file["name"]}, data, kind, {"If-Match": str(file["etag"])})

    def link(self, id): return f"https://app.box.com/file/{id}" if id else None
