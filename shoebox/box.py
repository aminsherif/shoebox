"""Box, the first choice for the family archive. shelf.py decides when it is used.

Shoebox only ever adds files. Deleting and version history can both fail on a free Box account, so nothing here depends
on them: every upload has a new timestamped name, and the history is in SQLite. `tidy` moves an old copy out of the
decade folders when Box allows it, and it is fine if Box doesn't.
"""
import hashlib
import json
import re
import secrets
import shutil
from pathlib import Path

from . import gateway
from .gateway import ServiceError

TOP = "Shoebox"
RAW, FINISHED, ALBUMS, GUESTS, UNDO, OLD = "Raw captures", "Finished", "Albums", "Guest scans", "Undo history", "Earlier copies"


def safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", name).strip(" .")[:180] or "photo"


class LocalBox:
    """Stand-in: a folder on this computer. Like the real one here, it can add, list and move, but never delete."""
    label = "a local folder standing in for Box"

    def __init__(self, root: Path): self.root = Path(root); self.broken = False

    def ready(self): return not self.broken

    def _dir(self, folders):
        if self.broken: raise ServiceError("Box is not answering")
        d = self.root.joinpath(TOP, *map(safe_name, folders)); d.mkdir(parents=True, exist_ok=True); return d

    def upload(self, folders, name, data: bytes, kind="image/jpeg") -> str:
        p = self._dir(folders) / safe_name(name)
        if p.exists():
            if p.read_bytes() == data: return p.name
            raise ServiceError("name in use", 409)
        p.write_bytes(data)
        return p.name                                          # names are never reused, so a name still finds a file that was moved

    def count(self, folders): return sum(1 for p in self._dir(folders).iterdir() if p.is_file())
    def link(self, id): return None

    def tidy(self, id, folders):
        try:
            d = self._dir(folders) / id; p = next(self.root.rglob(id), None)
            if p and p != d: shutil.move(p, d)
            return bool(p)
        except (ServiceError, OSError): pass
        return False


class GatewayBox:
    """The real one, through the Sprite's Box connector."""
    label = "Box"

    def __init__(self): self.ids = {}

    def _base(self):
        b = gateway.find("box")
        if not b: raise ServiceError("this computer has no access to Box", 403)
        return b

    def ready(self): return bool(gateway.find("box"))

    def _call(self, path, body=None, kind="application/json", method=None, timeout=60):
        if isinstance(body, dict): body = json.dumps(body).encode()
        b = gateway.request(self._base() + path, body, {"Content-Type": kind} if body is not None else {}, method, timeout)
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
            if c["sha1"] == hashlib.sha1(data).hexdigest(): return c["id"]
        except (ValueError, KeyError, IndexError, TypeError): pass
        raise e

    def _folder(self, folders):
        parent, path = "0", ()
        for name in (TOP, *folders):
            path += (safe_name(name),)
            if path not in self.ids:
                try: self.ids[path] = self._call("/2.0/folders", {"name": path[-1], "parent": {"id": parent}})["id"]
                except ServiceError as e:
                    if e.status != 409: raise
                    self.ids[path] = self._clash(e)
            parent = self.ids[path]
        return parent

    def upload(self, folders, name, data: bytes, kind="image/jpeg") -> str:
        for again in (True, False):
            about = json.dumps({"name": safe_name(name), "parent": {"id": self._folder(folders)}})
            edge = "shoebox" + secrets.token_hex(16)
            # Box needs "attributes" to come before the file.
            body = (f'--{edge}\r\nContent-Disposition: form-data; name="attributes"\r\n\r\n{about}\r\n--{edge}\r\nContent-Disposition: form-data; name="file"; filename="upload"\r\n'
                    f"Content-Type: {kind}\r\n\r\n").encode() + data + f"\r\n--{edge}--\r\n".encode()
            try: return self._call("/upload/files/content", body, f"multipart/form-data; boundary={edge}", timeout=120)["entries"][0]["id"]
            except ServiceError as e:
                if e.status == 409: return self._same(e, data)
                if e.status != 404 or not again: raise
                self.ids.clear()                                # someone moved or deleted the folder, so make it again

    def count(self, folders): return int(self._call(f"/2.0/folders/{self._folder(folders)}/items?limit=1&fields=id")["total_count"])
    def link(self, id): return f"https://app.box.com/file/{id}" if id else None

    def tidy(self, id, folders):
        try: self._call(f"/2.0/files/{id}", {"parent": {"id": self._folder(folders)}}, method="PUT"); return True
        except (ServiceError, KeyError): return False

