"""The public demo, with the real sample files: it has to work with no Gemini and no Box."""
import io
import json

import pytest
from PIL import Image
from test_app import kit  # noqa: F401  (a fixture)

from shoebox import config, dating, imaging, metadata

ITEMS = json.loads((config.ROOT / "demo" / "photos.json").read_text(encoding="utf-8"))
IDS = [i["id"] for i in ITEMS]


def test_about_twelve_across_the_years():
    assert 10 <= len(ITEMS) <= 14 and len(set(IDS)) == len(IDS)
    assert len({metadata.taken_at(i["date_from"], i.get("date_to"))[:3] for i in ITEMS}) >= 6


@pytest.mark.parametrize("i", ITEMS, ids=IDS)
def test_each_sample_is_whole(i):
    assert i["credit"] and i["source"].startswith("https://") and i["guess_by"]
    g = i["guess"]; assert 1826 <= g["from"] <= g["to"] and set(g) >= set(dating.rough_guess({"tone": "sepia", "shape": "wide"}, []))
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


def test_the_table_has_the_best_samples():
    picks = [i for i in ITEMS if i.get("pick")]; assert sorted(i["pick"] for i in picks) == [1, 2, 3, 4, 5, 6] and min(picks, key=lambda i: i["pick"])["id"] == "whinery-family"
    assert all(i["guess"].get("steps") or i["guess"]["exact"] for i in picks)                  # each one shows a step, or a date read off the print
    assert all(s["place"] in dating.PLACES and s["place"] in s["did"] for i in ITEMS for s in i["guess"].get("steps", []))


def test_anyone_can_try_grandmas_page_and_nothing_is_kept(kit):
    kit.add(kit.owner, 1, caption="Private"); got = kit.guest.get("/api/try/grandma"); photos = got.json["photos"]
    assert len(photos) == 3 and all(p["question"] and p["date_to"] and p["view"].startswith("/demo/") for p in photos) and got.json["sample"] and b"Private" not in got.data
    page = kit.guest.get("/try/grandma").get_data(as_text=True); assert "This page is a sample, and no Sprite was copied" in page and "{{" not in page      # there before any script runs
    assert page.count("Refused (403)") == 3 and page.count("Allowed (200)") == 3 and "when the owner ends the link" in page
    kit.k["demo"].root = kit.cfg.data; page = kit.guest.get("/try/grandma").get_data(as_text=True); assert "403" not in page and page.count("Not allowed") == 3; kit.k["demo"].root = kit.cfg.demo      # no numbers without a proof
    assert b"review.js" in kit.guest.get("/try/grandma").data and kit.guest.get("/static/undo.mp4").mimetype == "video/mp4"
    assert kit.post(kit.guest, "/api/review/fix", photo_id=photos[0]["id"], date_from="1950").status_code == 403 and kit.post(kit.guest, "/api/try/grandma").status_code == 405


def test_every_sample_can_be_tried_and_uses_up_no_scans(kit):
    kit.cfg.guest_scans_per_visitor = 1; kit.cfg.guest_samples_per_visitor = len(IDS) + 1
    for id in [*IDS, IDS[0]]: assert kit.post(kit.guest, f"/api/scan/sample/{id}").status_code == 200
    assert "tomorrow" in kit.post(kit.guest, f"/api/scan/sample/{IDS[0]}").json["error"]                   # still a limit, only a higher one
    assert kit.scan(kit.guest).status_code == 200 and kit.scan(kit.guest).status_code == 429 and not kit.ai.calls
    assert config.Config().guest_samples_per_visitor >= 5 * len(IDS) and (config.Config().guest_ai_per_visitor, config.Config().guest_ai_per_day) == (3, 40)


def test_the_front_page_says_what_shoebox_is(kit):
    page = kit.guest.get("/").get_data(as_text=True); assert "personal AI agent" in page.split("<main")[0] and 'id="try"' in page
    assert "personal AI agent" in page.split("<noscript>")[1] and all(w in page for w in ("To date", "Family timeline.md", "public shelf"))


def test_the_judges_strip_and_link_cards_need_no_script(kit):
    page = kit.guest.get("/").get_data(as_text=True); strip = page.split('<nav class="judge"')[1].split("</nav>")[0]
    assert all(w in strip for w in ('href="#ripple">1. Edit Box timeline (0 AI)', 'href="/try/grandma">2. Ask Grandma fork', 'href="#proof">3. Safety proof', "Practice run on one computer")) and "{{" not in page
    assert 'id="ripple"' in page and 'id="proof"' in page and "/demo/safety-proof.log" in page
    for tag in ("og:title", "og:description", "og:image", "twitter:card", "twitter:image"): assert page.count(f'="{tag}"') == 1
    assert 'content="http://main/static/share.jpg"' in page and Image.open(config.HERE / "static/share.jpg").size == (1200, 630)
    log = kit.guest.get("/demo/safety-proof.log").get_data(as_text=True); assert log.count("\n  ok ") == 17 and "deny *" in log and "network_policy_read_only" in log and "ordinary internet. Fly.io" not in log and "Result: passed" in log
