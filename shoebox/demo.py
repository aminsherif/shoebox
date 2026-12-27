"""The sample photos: public domain, with answers saved ahead of time so the demo works with no AI at all."""
import json
from pathlib import Path

from .archive import Refused
from .metadata import in_words, taken_at


class Demo:
    def __init__(self, root: Path):
        self.root = Path(root)
        f = self.root / "photos.json"
        self.items = {i["id"]: i for i in json.loads(f.read_text(encoding="utf-8"))} if f.exists() else {}

    def get(self, id):
        if id not in self.items: raise Refused("I can't find that sample.", 404)
        return self.items[id]

    def table(self, id): return (self.root / "table" / f"{self.get(id)['id']}.jpg").read_bytes()

    def cards(self):
        out = []
        for i in self.items.values():
            when = taken_at(i["date_from"], i.get("date_to"))
            out.append({"id": i["id"], "date_from": i["date_from"], "date_to": i.get("date_to"), "date": in_words(i["date_from"], i.get("date_to")), "taken_at": when, "decade": f"{int(when[:4]) // 10 * 10}s",
                        "caption": i["caption"], "people": i.get("people", []), "thumb": f"/demo/thumb/{i['id']}.jpg", "view": f"/demo/photo/{i['id']}.jpg", "table": f"/demo/table/{i['id']}.jpg", "scope": "demo", "credit": i["credit"], "source": i["source"]})
        return sorted(out, key=lambda c: c["taken_at"])
