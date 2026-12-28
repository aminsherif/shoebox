"""The sample photos: public domain, with answers saved ahead of time so the demo works with no AI at all."""
import json
from pathlib import Path

from .archive import Refused, told
from .metadata import in_words, taken_at


class Demo:
    def __init__(self, root: Path):
        self.root = Path(root)
        f = self.root / "photos.json"
        self.items = {i["id"]: i for i in json.loads(f.read_text(encoding="utf-8"))} if f.exists() else {}

    def get(self, id):
        if id not in self.items: raise Refused("I can't find that sample.", 404)
        return self.items[id]

    def proof(self):
        """The result of scripts/prove.sh on the real Sprites, or None until it has been run and everything was refused."""
        try: p = json.loads((self.root / "safety-proof.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError): return None
        return p if p.get("passed") is True else None

    def table(self, id): return (self.root / "table" / f"{self.get(id)['id']}.jpg").read_bytes()

    def for_grandma(self):
        """A few samples as Grandma would see them: Gemini's open answer, and the question it left."""
        out = []
        for i in sorted(self.items.values(), key=lambda i: i.get("pick") or 99):
            g = i["guess"]
            if g.get("question") and g["from"] != g["to"]:
                a, b = str(g["from"]), str(g["to"])
                out.append({"id": i["id"], "date_from": a, "date_to": b, "date": in_words(a, b), "caption": g["caption"], "people": [], "view": f"/demo/photo/{i['id']}.jpg", "question": g["question"], "fix": None})
        return out[:3]

    def cards(self):
        out = []
        for i in self.items.values():
            when = taken_at(i["date_from"], i.get("date_to"))
            out.append({"id": i["id"], "date_from": i["date_from"], "date_to": i.get("date_to"), "date": in_words(i["date_from"], i.get("date_to")), "taken_at": when, "decade": f"{int(when[:4]) // 10 * 10}s",
                        "caption": i["caption"], "people": i.get("people", []), "thumb": f"/demo/thumb/{i['id']}.jpg", "view": f"/demo/photo/{i['id']}.jpg", "table": f"/demo/table/{i['id']}.jpg", "small": f"/demo/small/{i['id']}.jpg", "scope": "demo", "credit": i["credit"], "source": i["source"], "pick": i.get("pick"), "record": [told(i["guess"], i["guess_by"])]})
        return sorted(out, key=lambda c: c["taken_at"])
