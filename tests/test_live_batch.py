"""The recorded live folder batch and its Undo, and what the pages say about it."""
import json

from test_app import kit  # noqa: F401  (a fixture)

from shoebox.config import ROOT


def test_the_live_folder_batch_and_undo_are_recorded(kit):  # noqa: F811
    p = json.loads((ROOT / "demo/live-batch-undo.json").read_text(encoding="utf-8"))
    log = kit.guest.get("/demo/live-batch-undo.log"); data = kit.guest.get("/demo/live-batch-undo.json")
    assert log.status_code == 200 and log.mimetype == "text/plain" and "Result: passed" in log.text
    assert data.status_code == 200 and data.json == p and p["passed"] and kit.guest.get("/demo/live-batch-undo.txt").status_code == 404
    assert len(p["photos"]) == 3 and all(x["dated_by"] == "Gemini" for x in p["photos"])
    before, filed, after = (p[k] for k in ("before", "after_filing", "after_undo"))
    assert filed["saved_owner_photos"] == before["saved_owner_photos"] + 3 and after["saved_owner_photos"] == before["saved_owner_photos"]
    v = p["verification"]; assert all(v["catalog_tables_identical"].values()) and v["local_photo_files_identical"] and not v["deployed_between_batch_and_undo"]
    assert all(x["unchanged"] and x["original_sha1"] == x["after_undo_downloaded_sha1"] for x in v["batch_originals"])
    assert v["preexisting_originals_unchanged"] and not v["preexisting_box_items_missing"] and p["undo"]["finish"] == {"files": 3, "in_tigris": 0, "again": False}
    for x in p["photos"]:
        for k in ("to_date", "raw_capture", "finished"): assert x[k]["path"] in log.text and x[k]["id"] in log.text
    left = [x for x in p["left_in_box_for_owner_to_delete"] if x["type"] == "file"]
    assert len(left) == 10 and after["box_files"] == before["box_files"] + len(left)
    assert all(e["eat"].endswith(" EAT") and e["utc"].endswith("Z") for e in p["events"])


def test_pages_show_the_live_run_and_keep_practice_as_practice(kit):  # noqa: F811
    page = kit.guest.get("/").text; undo = page.split('<section id="undo"')[1].split("</section>")[0]
    assert undo.count('href="/demo/live-batch-undo.log"') == 2 and "Later, on 29 December 2026, the live Sprite saved a checkpoint" in undo
    assert ">Practice a Box batch, then undo it</h2>" in undo and "This is the practice version." in undo and "In your browser: nothing changes on the Sprite or in Box" in undo
    assert "Watch an Undo (practice, with stand-ins)" in undo
    for old in ("hasn’t been recorded yet", "haven't been recorded yet", "have not been recorded on the Sprite yet"): assert old not in page
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "(demo/live-batch-undo.log)" in readme and "**pending**" not in readme
    js = kit.guest.get("/static/review.js")
    assert js.status_code == 200
    source = (ROOT / "shoebox/static/review.js").read_text(encoding="utf-8")
    assert "/demo/live-batch-undo.log" in source and "On 29 December 2026, a live folder batch" in source
