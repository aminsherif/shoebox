"""The public demo, with the real sample files: it has to work with no Gemini and no Box."""
import io
import json

import pytest
from PIL import Image
from test_app import kit  # noqa: F401  (a fixture)

from shoebox import config, dating, imaging, metadata

if not (config.ROOT / "demo" / "photos.json").exists(): pytest.skip("the sample photos are not in demo/ yet", allow_module_level=True)

ITEMS = json.loads((config.ROOT / "demo" / "photos.json").read_text(encoding="utf-8"))
IDS = [i["id"] for i in ITEMS]


def test_about_twelve_across_the_years():
    assert 10 <= len(ITEMS) <= 14 and len(set(IDS)) == len(IDS)
    assert len({metadata.taken_at(i["date_from"], i.get("date_to"))[:3] for i in ITEMS}) >= 6


@pytest.mark.parametrize("i", ITEMS, ids=IDS)
def test_each_sample_is_whole(i):
    assert i["credit"] and i["source"].startswith("https://") and i["guess_by"]
    g = i["guess"]; assert 1826 <= g["from"] <= g["to"] and set(g) == set(dating.rough_guess({"tone": "sepia", "shape": "wide"}, []))
    for d in ("photo", "thumb", "table"): Image.open(config.ROOT / "demo" / d / f"{i['id']}.jpg").verify()


@pytest.mark.parametrize("id", IDS)
def test_edges_are_found_on_the_table(id):
    f = imaging.find_print(imaging.open_image((config.ROOT / "demo/table" / f"{id}.jpg").read_bytes(), 8 << 20, 50_000_000))
    assert f.sure


def test_a_sample_works_when_everything_else_is_down(kit):
    kit.ai.fail = "Gemini's free allowance is used up for now"; kit.box.broken = True; id = ITEMS[0]["id"]
    s = kit.post(kit.guest, f"/api/scan/sample/{id}").json; assert s["sample"] and s["sure"]
    kit.post(kit.guest, f"/api/scan/{s['id']}/crop", corners=s["corners"])
    g = kit.post(kit.guest, f"/api/scan/{s['id']}/date", ai=True).json
    assert (g["from"], g["to"]) == (ITEMS[0]["guess"]["from"], ITEMS[0]["guess"]["to"]) and g["note"] is None and not kit.ai.calls
    p = kit.post(kit.guest, f"/api/scan/{s['id']}/save", date_from="1911", caption="Mine", people=[]).json
    got = kit.guest.get(f"/photo/{p['id']}/download"); assert got.status_code == 200
    assert Image.open(io.BytesIO(got.data)).getexif().get_ifd(0x8769)[36867] == "1911:07:01 12:00:00"
    assert kit.guest.get("/demo/album.pdf").data[:5] == b"%PDF-" and len(kit.guest.get("/api/state").json["demo"]) == len(ITEMS)
