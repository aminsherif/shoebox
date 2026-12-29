"""Inside Box on the front page: the public samples only, and nothing is called live unless Box really has it."""
import json
import re

import pytest
from test_app import Kit
from test_box import clock, top  # noqa: F401

from shoebox import inside, metadata, papers
from shoebox.box import sha1


@pytest.fixture
def kit(tmp_path): return Kit(tmp_path)


def fill(kit): d = kit.k["demo"]; [kit.box.upload(["Public samples"], f"{i}.jpg", (d.root / "photo" / f"{i}.jpg").read_bytes()) for i in d.items]; assert inside.put_up(kit.box, d)
def get(kit): return kit.guest.get("/api/inside?id=1&folder=0").json


def test_the_dated_copies_really_hold_their_dates(kit):
    for r in inside.Inside(kit.k["demo"]).rows():
        t = metadata.read(kit.cfg.demo / "dated" / f"{r['id']}.jpg"); assert t["DateTimeOriginal"] == r["taken_at"] and t["ImageDescription"] == r["caption"] and "Shoebox: date taken is" in t["UserComment"]
        assert (kit.cfg.demo / "small" / f"{r['id']}.jpg").stat().st_size < 60_000


def test_the_saved_copy_needs_no_box(kit):
    kit.box.log.clear(); s = kit.guest.get("/demo/inside.json").json; assert len(s["photos"]) == 12 and not any(s["live"].values()) and s["read_at"] is None and kit.box.log == []
    assert all(p["raw_id"] is None for p in s["photos"]) and sum(p["range"] for p in s["photos"]) == 3 and "1900s" in {p["decade"] for p in s["photos"]}


def test_all_of_it_is_live_once_the_samples_are_in_box(kit, clock):  # noqa: F811
    assert not any(get(kit)["live"].values()); fill(kit); clock["now"] += 601; s = get(kit); assert all(s["live"].values()) and s["read_at"] and all(p["raw_id"] and p["file_id"] for p in s["photos"])
    d = top(kit) / "Public samples"; assert (d / "Finished/1900s").is_dir() and papers.untouched((d / papers.INDEX).read_text()) and papers.untouched((d / papers.GRANDMA).read_text())
    n = len(kit.box.log); clock["now"] += 599; get(kit); assert len(kit.box.log) == n                      # at most once in ten minutes
    kit.box.broken = True; clock["now"] += 2; r = get(kit); assert not any(r["live"].values()) and r["read_at"] == s["read_at"] and len(r["photos"]) == 12 and r["photos"][0]["raw_id"] is None      # Box is down: the saved copy, and it says so


def test_nothing_from_box_or_the_family_can_reach_the_page(kit, clock):  # noqa: F811
    kit.add(kit.owner, 1, caption="Private birthday", people=["Almaz"]); fill(kit); d = top(kit) / "Public samples"
    (d / "SECRET.jpg").write_bytes(b"x"); (d / "Finished/1900s/SECRET.jpg").write_bytes(b"x"); (d / papers.INDEX).write_text("SECRET"); (d / "Finished/1940s").joinpath("extra.md").write_text("SECRET")
    f = next((d / "Finished/1970s").iterdir()); f.write_bytes(b"SECRET"); clock["now"] += 601; s = get(kit); t = json.dumps(s)
    assert s["live"] == {"to_date": True, "finished": False, "index": False, "grandma": True} and not any(w in t for w in ("SECRET", "Private", "Almaz", "Family"))
    assert {p["id"] for p in s["photos"]} == set(kit.k["demo"].items) and all(p["thumb"].startswith("/demo/thumb/") for p in s["photos"])
    assert "get" not in kit.box.log[-12:]                                                                  # names and fingerprints only: no file there is ever opened for a visitor


def test_one_visitor_asks_box_and_the_others_are_told_to_come_back(kit):
    it = inside.Inside(kit.k["demo"], kit.db, kit.k["box"]); it.lock.acquire(); kit.box.log.clear(); s = it.show(); assert s["reading"] and "list" not in kit.box.log; it.lock.release(); assert not it.show()["reading"]


def test_putting_it_up_again_changes_nothing_and_spares_an_edit(kit, capsys):
    fill(kit); demo = kit.k["demo"]; n = kit.box.log.count("upload"); assert inside.put_up(kit.box, demo) and kit.box.log.count("upload") == n and "replace" not in kit.box.log
    f = top(kit) / "Public samples" / papers.GRANDMA; f.write_text(papers.seal("# An older one\n")); assert inside.put_up(kit.box, demo) and sha1(f.read_bytes()) == sha1(inside.Inside(demo).grandma().encode())
    f.write_text("It was at Aunt Sara's"); assert not inside.put_up(kit.box, demo) and f.read_text() == "It was at Aunt Sara's" and "somebody edited it" in capsys.readouterr().out


def test_the_page_has_the_section_near_the_top_and_the_real_link_only_when_set(kit):
    page = kit.guest.get("/").get_data(as_text=True); assert page.index('id="scan"') < page.index('id="inside"') < page.index('id="ripple"') and "View the real Box folder" not in page and "{{" not in page
    kit.cfg.public_box_url = "https://app.box.com/s/abc"; page = kit.guest.get("/").get_data(as_text=True); assert 'href="https://app.box.com/s/abc" target="_blank" rel="noopener noreferrer">View the real Box folder' in page.split('id="folders"')[1].split("</section>")[0]


def test_the_saved_copy_in_the_page_is_what_the_program_makes(kit):
    assert json.loads((kit.cfg.demo / "inside.json").read_text()) == inside.Inside(kit.k["demo"]).view()      # after a sample changed: python scripts/dated.py


def test_live_comes_first_and_answers_are_labelled(kit):
    js = (kit.cfg.demo.parent / "shoebox/static/app.js").read_text(); page = kit.guest.get("/").get_data(as_text=True); strip = page.split('class="judge"')[1].split("</nav>")[0]
    assert re.findall(r">(\d)\. ", strip) == list("12345") and strip.index("#live") < strip.index("#ripple") and strip.count("data-say=") == 6 - 1
    assert "const LIVE = 'whinery-family'" in js and "Saved answer, not live" in js and "Live answer from Gemini, just now" in js and page.count("Practice clip:") == 1 + page.count('aria-label="An Undo. Practice clip:') == 2 and page.count("/static/undo.mp4") == 1 and "undo.mp4" not in js
