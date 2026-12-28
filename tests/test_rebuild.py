"""The files Shoebox keeps in Box beside the timeline, and a catalog made again from Box alone."""
import json
import os
import re
import shutil
import subprocess
import sys

import pytest
from test_app import Kit, kit  # noqa: F401  (kit is a fixture)
from test_box import top
from test_gateway import FakeBox

from shoebox import box, config, gateway, metadata, papers, rebuild
from shoebox.config import ROOT
from shoebox.db import Db

SURE = {"year_from": 1951, "year_to": 1955, "caption": "By the lake", "clues": ["Wide | collars", "a *new* car"], "question": "Whose car is this?"}
index = lambda kit: top(kit) / papers.INDEX
grandma = lambda kit: top(kit) / papers.GRANDMA


def ask(kit, n, **save):
    """A photo dated by the stand-in for Gemini, and saved."""
    s = kit.scan(kit.owner, n).json; g = kit.post(kit.owner, f"/api/scan/{s['id']}/date", ai=True).json
    r = kit.post(kit.owner, f"/api/scan/{s['id']}/save", **{"date_from": str(g["from"]), "date_to": str(g["to"]), "caption": g["caption"], "people": [], **save}); assert r.status_code == 200, r.json
    return kit.db.one("select * from photos where id=?", s["id"])


# ---- inside the photo ---------------------------------------------------------------------------------------------

def test_the_dated_copy_says_which_original_it_came_from(kit):
    kit.ai.answer = SURE; p = ask(kit, 1); f = kit.box.root / p["box_finished"][4:]; m = metadata.read(f)
    assert m["DateTimeOriginal"] == "1953:07:01 12:00:00" and m["UserComment"] == f"Shoebox: date taken is between 1951 and 1955. Untouched original: Box file {p['box_raw'][4:]}. Clues: Wide | collars; a *new* car."
    assert f.read_bytes() == (kit.cfg.photos / p["id"] / p["finished_file"]).read_bytes() and kit.box.created[f.name] is None      # from before 1970, so Box gets no date of its own
    kit.post(kit.owner, f"/api/photo/{p['id']}/edit", date_from="1984", caption="By the lake", people=[]); p = kit.db.one("select * from photos"); f = kit.box.root / p["box_finished"][4:]
    assert kit.box.created[f.name] == "1984-07-01T12:00:00Z" and p["box_raw"][4:] in metadata.read(f)["UserComment"]


def test_a_photo_that_waited_for_box_gets_the_id_too(kit):
    kit.box.broken = True; p = ask(kit, 1); f = kit.cfg.photos / p["id"] / p["finished_file"]; assert "Box file" not in metadata.read(f)["UserComment"]
    kit.box.broken = False; assert kit.post(kit.owner, "/api/archive/retry").json["waiting"] == 0; p = kit.db.one("select * from photos")
    assert p["box_raw"][4:] in metadata.read(kit.box.root / p["box_finished"][4:])["UserComment"] and metadata.read(f)["ImageDescription"] == p["caption"]


# ---- the two files ------------------------------------------------------------------------------------------------

def test_the_list_for_grandma_and_the_index(kit):
    kit.ai.answer = SURE; p = ask(kit, 1); sure = kit.add(kit.owner, 2, "1984", caption="Known", people=["Almaz"]); t = grandma(kit).read_text()
    assert "1 photo." in t and "## Between 1951 and 1955" in t and "- What was enlarged: Looked closer at the bottom right" in t and "- Clues: Wide \\| collars; a \\*new\\* car" in t and "- **Question:** Whose car is this?" in t and "Known" not in t
    i = index(kit).read_text(); rows, n = rebuild.read(i); assert n == len(rows) == 2 and papers.untouched(i) and papers.untouched(t)
    r = next(r for r in rows if p["id"] in r["raw"]); assert (r["raw_id"], r["id"], r["name"], r["taken"]) == (p["box_raw"][4:], p["box_finished"][4:], p["finished_name"], "1953-07-01") and r["sha"] == box.sha1((kit.box.root / r["raw_id"]).read_bytes())
    assert "said 1951 to 1955" in r["why"] and "Wide \\| collars" in r["why"]
    kit.post(kit.owner, f"/api/photo/{p['id']}/edit", date_from="1952", caption="By the lake", people=[]); assert "0 photos." in grandma(kit).read_text() and "Corrected." in index(kit).read_text()      # settled, so nothing is left to ask
    n = kit.box.log.count("replace"); kit.post(kit.owner, "/api/archive/retry"); assert kit.box.log.count("replace") == n and sure["in_box"]


def test_what_someone_wrote_there_is_never_written_over(kit):
    kit.ai.answer = SURE; p = ask(kit, 1); mine = grandma(kit).read_text().replace("Whose car is this?", "Whose car is this? UNCLE'S, 1953!"); grandma(kit).write_text(mine)
    ask(kit, 2); s = kit.owner.get("/api/state").json["papers"]; assert grandma(kit).read_text() == mine and s["edited"] == [papers.GRANDMA] and "2 photos" in index(kit).read_text()
    kit.db.close(); kit.boot(); kit.post(kit.owner, "/api/timeline/sync"); assert grandma(kit).read_text() == mine      # also after a restart
    grandma(kit).rename(top(kit) / "Grandma's answers.md"); kit.post(kit.owner, "/api/timeline/sync"); assert "2 photos." in grandma(kit).read_text() and kit.owner.get("/api/state").json["papers"]["edited"] == [] and p
    index(kit).write_text("| all mine |"); kit.add(kit.owner, 3); assert index(kit).read_text() == "| all mine |"


def test_after_an_undo_shoebox_knows_its_own_files(kit):
    kit.add(kit.owner, 1); kit.post(kit.owner, "/api/session/end"); kit.ai.answer = SURE; ask(kit, 2); assert "2 photos" in index(kit).read_text()
    t = kit.rewind()["ticket"]; kit.post(kit.owner, "/api/undo/finish", ticket=t); assert "1 photo in Box" in index(kit).read_text() and "0 photos." in grandma(kit).read_text() and kit.owner.get("/api/state").json["papers"]["edited"] == []


# ---- a new catalog from Box alone ----------------------------------------------------------------------------------

def lose(kit, tmp):
    """The computer is gone, and only Box is left."""
    kit.db.close(); new = Kit.__new__(Kit); new.cfg = config.Config(data=tmp / "new", local_name="shoebox-main", base_url="http://main"); new.cfg.data.mkdir(); new.box = kit.box; new.ai = None; return new


def again(new):
    db = Db(new.cfg.db)
    try: return rebuild.Rebuild(new.cfg, db, new.box).run()
    finally: db.close()


def test_the_catalog_can_be_rebuilt_from_box_alone(kit, tmp_path):
    kit.ai.answer = SURE; ask(kit, 1); kit.post(kit.owner, "/api/facts", kind="birth", who="Almaz", year="1950"); kit.ai.answer = {**SURE, "clues": ["back\\slash `x`"]}; ask(kit, 2, date_from="1984-08-14", date_to=None, caption="ሰላም, 1984", people=["Almaz", "Sara"])
    s = kit.scan(kit.owner, 3).json; c = [[x * .9 + .05, y * .9 + .05] for x, y in s["corners"]]; kit.post(kit.owner, f"/api/scan/{s['id']}/crop", corners=c, turn=90, clean=False); kit.post(kit.owner, f"/api/scan/{s['id']}/save", date_from="1972", caption="", people=[])
    kit.post(kit.owner, "/api/timeline/sync"); keep = ("id", "date_from", "date_to", "taken_at", "decade", "caption", "people", "box_link", "in_box", "date"); cards = lambda k: [{x: p[x] for x in keep} for p in k.owner.get("/api/state").json["family"]]
    had, facts, inside, n = cards(kit), [(f["kind"], f["who"], f["year"]) for f in kit.k["archive"].facts()], sorted((p, p.read_bytes()) for p in kit.box.root.rglob("*") if p.is_file()), len(kit.ai.calls); new = lose(kit, tmp_path); kit.box.log.clear()
    r = again(new); assert (r["photos"], r["of"], r["years"], r["wrong"], r["same"]) == (3, 3, 1, [], True)                      # and the index made from the new catalog is the same, letter for letter
    assert sorted((p, p.read_bytes()) for p in kit.box.root.rglob("*") if p.is_file()) == inside and not {"upload", "replace"} & set(kit.box.log) and len(kit.ai.calls) == n      # nothing in Box changed, and no AI
    from shoebox.dating import PretendGemini
    from shoebox.sprite import LocalSprite
    new.ai = PretendGemini(); new.machine = LocalSprite(new.cfg, restart=False); new.boot(); assert cards(new) == had and [(f["kind"], f["who"], f["year"]) for f in new.k["archive"].facts()] == facts
    for p in had: assert new.owner.get(f"/photo/{p['id']}/view.jpg").status_code == new.owner.get(f"/photo/{p['id']}/download").status_code == 200
    r = again(new); assert (r["photos"], r["had"], r["years"]) == (0, 3, 0)                              # a second time changes nothing
    q = new.post(new.owner, f"/api/photo/{had[0]['id']}/edit", date_from="1952", caption="Fixed", people=[]).json; assert q["in_box"] and q["date_from"] == "1952" and not new.ai.calls and new.owner.get("/api/state").json["papers"]["edited"] == []


def test_a_strange_index_leads_nowhere(kit, tmp_path):
    kit.add(kit.owner, 1); kit.add(kit.owner, 2); (kit.box.root / "Private").mkdir(); (kit.box.root / "Private/x.jpg").write_bytes(b"secret"); t = index(kit).read_text(); rows, _ = rebuild.read(t)
    t = t.replace(rows[0]["id"], "Private/x.jpg").replace("| `" + rows[1]["raw"], "| `../../" + rows[1]["raw"]); index(kit).write_text(t); kit.box.log.clear(); new = lose(kit, tmp_path)
    r = again(new); assert r["photos"] == 0 and len(r["wrong"]) == 2 and "can't be read" in r["wrong"][0] and "isn't in" in r["wrong"][1] and not list(new.cfg.photos.iterdir()) and kit.box.log.count("get") <= 2      # the text files, and never the stranger's file
    index(kit).write_bytes(b"x" * (papers.BIG + 1))
    with pytest.raises(gateway.ServiceError, match="too big"): again(new)
    index(kit).unlink()
    with pytest.raises(papers.Refused, match="no Archive Index.md"): again(new)


def test_an_original_that_was_changed_is_not_used(kit, tmp_path):
    p = kit.add(kit.owner, 1); raw = next((top(kit) / box.RAW).iterdir()); raw.write_bytes(raw.read_bytes() + b"x"); new = lose(kit, tmp_path); r = again(new)
    assert r["photos"] == 0 and "isn't the one in the index" in r["wrong"][0] and p


def test_the_command_can_check_without_touching_anything(tmp_path):
    kit = Kit(tmp_path); kit.cfg.data.rename(tmp_path / "gone"); kit.db.close(); kit = Kit(tmp_path); kit.add(kit.owner, 1); kit.post(kit.owner, "/api/timeline/sync"); kit.db.close(); (tmp_path / "box").rename(tmp_path / "data-box")
    def run(*a): return subprocess.run([sys.executable, "-m", "shoebox", "sync", *a], cwd=ROOT, capture_output=True, text=True, timeout=60, env={**os.environ, "SHOEBOX_DATA": str(tmp_path / "data")})
    was = (tmp_path / "data/catalog.sqlite3").read_bytes(); r = run("--from-box", "--check"); assert r.returncode == 0 and "1 of 1 photos" in r.stdout and "0 AI calls" in r.stdout and "letter for letter" in r.stdout and (tmp_path / "data/catalog.sqlite3").read_bytes() == was, r.stdout + r.stderr
    r = run("--from-box"); assert r.returncode == 0 and "1 photos were here already" in r.stdout
    shutil.rmtree(tmp_path / "data"); r = run("--from-box"); assert r.returncode == 0 and "1 of 1 photos" in r.stdout and (tmp_path / "data/catalog.sqlite3").exists(), r.stdout + r.stderr
    assert run().returncode == 2; (tmp_path / "data/review.json").write_text("{}"); assert run("--from-box").returncode == 1


def test_it_works_through_the_real_box_connector(tmp_path, monkeypatch):
    f = FakeBox(); monkeypatch.setattr(gateway, "find", lambda p: f.url if p == "box" else None); kit = Kit(tmp_path); kit.box = box.GatewayBox(); kit.db.close(); kit.boot(); kit.add(kit.owner, 1, "1984", caption="Hello"); kit.add(kit.owner, 2, "1936")
    made = {x["name"][:4]: x["made"] for x in f.files.values() if x["name"].startswith(("1984", "1936"))}; assert made == {"1984": "1984-07-01T12:00:00Z", "1936": None}
    raw = kit.db.one("select box_raw from photos where date_from='1984'")["box_raw"]; done = next(x for x in f.files.values() if x["name"].startswith("1984")); (tmp_path / "x.jpg").write_bytes(done["data"]); assert re.search(rf"Box file {raw[4:]}\.", metadata.read(tmp_path / "x.jpg")["UserComment"])
    assert {papers.GRANDMA, papers.INDEX, papers.RECORD} <= {x["name"] for x in f.files.values()}; n = len(f.files)
    r = again(lose(kit, tmp_path)); assert (r["photos"], r["same"], r["wrong"]) == (2, True, []) and len(f.files) == n
    assert json.dumps(r)


# ---- the owner's public link --------------------------------------------------------------------------------------

def test_a_public_box_link_only_when_the_owner_gave_one(kit, monkeypatch, tmp_path):
    page = lambda: kit.guest.get("/").get_data(as_text=True).split('<nav class="judge"')[1].split("</nav>")[0]; assert "box.com" not in page() and "{{" not in page()
    monkeypatch.setenv("SHOEBOX_DATA", str(tmp_path / "other"))
    for url, ok in (("https://app.box.com/s/abc123", True), ("https://ada.app.box.com/s/abc", True), ("http://app.box.com/s/a", False), ("https://box.com.evil.example/s/a", False), ('https://app.box.com/s/a"><script>', False), ("javascript:alert(1)", False)):
        monkeypatch.setenv("SHOEBOX_PUBLIC_BOX_URL", url); kit.cfg.public_box_url = config.load().public_box_url
        assert (f'href="{url}" target="_blank" rel="noopener noreferrer">Inspect real Box folder ↗</a>' in page()) is ok and ("box.com" in page()) is ok
