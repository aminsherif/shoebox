"""What Shoebox does with Box beyond filing photos: the "To date" folder, the family timeline and record, and the public shelf."""
import json
import subprocess
import sys
import time

import pytest
from conftest import fake_print, on_table
from test_app import H, Kit, fork_of, kit  # noqa: F401  (kit is a fixture)
from test_gateway import FakeBox

from shoebox import box as bx
from shoebox import gateway, imaging, papers, rules, samples, server, sprite
from shoebox.archive import Refused
from shoebox.config import ROOT
from shoebox.dating import PretendGemini

jpeg = lambda n=1: imaging.to_jpeg(on_table(fake_print(seed=n))[0])


def top(kit): return kit.box.root / "Shoebox"
def drop(kit, name, data): d = top(kit) / "To date"; d.mkdir(parents=True, exist_ok=True); (d / name).write_bytes(data); return d / name
def tl(kit): return top(kit) / papers.TIMELINE
def facts(kit): return {f["who"]: f["year"] for f in kit.k["archive"].facts()}


# ---- To date ------------------------------------------------------------------------------------------------------

def test_photos_wait_in_box_and_are_dated_one_at_a_time(kit):
    look = lambda: kit.post(kit.owner, "/api/to-date").json; assert look() == {"waiting": 0, "others": 0, "items": []} and (top(kit) / "To date").is_dir()
    a = drop(kit, "a.jpg", jpeg(1)); drop(kit, "b.png", jpeg(2)); drop(kit, "IMG_1.HEIC", b"x"); drop(kit, "notes.txt", b"x"); drop(kit, "big.jpg", b"\xff" * (8 << 20) + b"1"); drop(kit, ".DS_Store", b"x")
    r = look(); assert (r["waiting"], r["others"]) == (2, 3) and [i["name"] for i in r["items"]][:2] == ["a.jpg", "b.png"]
    why = {i["name"]: i["why"] for i in r["items"]}; assert "export it as JPEG" in why["IMG_1.HEIC"] and "8 MB" in why["big.jpg"] and "JPEG, PNG and WebP" in why["notes.txt"] and why["a.jpg"] is None
    was = (a.read_bytes(), a.stat().st_mtime_ns); id = r["items"][0]["id"]
    s = kit.post(kit.owner, "/api/to-date/open", id=id).json; assert s["sure"] and len(s["corners"]) == 4 and kit.owner.get("/api/state").json["batch"]["open"]      # with a checkpoint first
    assert look()["waiting"] == 2 and not kit.ai.calls                                                    # opening isn't dating, and Gemini isn't asked by itself
    p = kit.post(kit.owner, f"/api/scan/{s['id']}/save", date_from="1984", caption="From Box", people=[]).json; assert p["in_box"]
    assert [i["name"] for i in look()["items"]][0] == "b.png" and look()["waiting"] == 1 and (a.read_bytes(), a.stat().st_mtime_ns) == was
    assert "already in the box" in kit.post(kit.owner, "/api/to-date/open", id=id).json["error"]
    a.write_bytes(jpeg(5)); assert look()["waiting"] == 2                                                 # a new picture under the old name is a new photo
    a.write_bytes(was[0]); kit.rewind(); assert look()["waiting"] == 2 and kit.owner.get("/api/state").json["family"] == []      # an Undo makes it wait again


def test_only_the_owner_and_only_that_folder(kit):
    drop(kit, "a.jpg", jpeg()); kit.add(kit.owner, 2)
    for u in ("/api/to-date", "/api/to-date/open", "/api/timeline/sync", "/api/timeline/apply", "/api/archive/original"): assert kit.post(kit.guest, u, id="Shoebox/To date/a.jpg").status_code == 403
    other = next(f for f in kit.files() if f.startswith("Raw")); n = len(kit.db.all("select * from photos"))
    for id in ("Shoebox/" + other, "../data/secret", "nothing", None): assert kit.post(kit.owner, "/api/to-date/open", id=id).status_code == 404
    drop(kit, "phone.jpg", b"\0\0\0\x18ftypheic" + b"0" * 99); r = kit.post(kit.owner, "/api/to-date/open", id="Shoebox/To date/phone.jpg"); assert r.status_code == 400 and "HEIC" in r.json["error"]
    drop(kit, "fake.jpg", b"<script>"); assert kit.post(kit.owner, "/api/to-date/open", id="Shoebox/To date/fake.jpg").status_code == 400
    assert len(kit.db.all("select * from photos")) == n
    kit.box.broken = True; assert kit.post(kit.owner, "/api/to-date").status_code == 409


def test_a_long_folder_shows_twenty_and_never_gets_stuck(kit):
    for n in range(30): drop(kit, f"{n:02}.jpg", b"%d" % n)
    kit.db.insert("photos", id="p", scope="family", created_at="2026", status="saved", raw_file="r", raw_name="r")
    r = kit.post(kit.owner, "/api/to-date").json; assert r["waiting"] == 30 and len(r["items"]) == 20
    for f in kit.box.files(["To date"])[:25]: kit.db.run("insert or replace into picked values(?,?,?)", "p" + f["name"], f["id"], f["sha1"]); kit.db.run("insert into photos(id,scope,created_at,status,raw_file,raw_name) values(?,'guest','2026','saved','r','r')", "p" + f["name"])
    r = kit.post(kit.owner, "/api/to-date").json; assert r["waiting"] == 5 == len(r["items"])


def test_to_date_through_the_real_connector_code(tmp_path, monkeypatch):
    f = FakeBox(); monkeypatch.setattr(gateway, "find", lambda p: f.url); k = Kit(tmp_path)
    k.box = bx.GatewayBox(); k.db.close(); k.boot(); f.files["f1"] = {"name": "a.jpg", "parent": "900", "data": jpeg(), "etag": 0}; f.folders[("77", "To date")] = "900"
    r = k.post(k.owner, "/api/to-date").json; assert r["waiting"] == 1; s = k.post(k.owner, "/api/to-date/open", id="f1").json
    p = k.post(k.owner, f"/api/scan/{s['id']}/save", date_from="1984", caption="x", people=[]).json; assert p["in_box"] and k.post(k.owner, "/api/to-date").json["waiting"] == 0
    f.files["f1"]["parent"] = "77"; assert k.post(k.owner, "/api/to-date/open", id="f1").status_code == 404
    k.post(k.owner, "/api/facts", kind="birth", who="Almaz", year="1950"); k.post(k.owner, "/api/facts", kind="birth", who="Almaz", year="1951")
    t = f.files[f.named("Family timeline.md")]; assert b"- Almaz: 1951" in t["data"] and t["etag"] == 1 and "1984" in f.files[f.named("Family record.md")]["data"].decode()
    assert k.post(k.owner, "/api/archive/original").json["original"]["second"] == 409
    assert {m for m, *_ in f.seen} == {"GET", "POST"} and not any("comments" in p for _, p, *_ in f.seen)


# ---- the family timeline ------------------------------------------------------------------------------------------

F = [dict(kind="birth", who="Almaz", year=1950), dict(kind="birth", who="A: B", year=1960), dict(kind="wedding", who="ሳራ and Abebe", year=1975)]
same = lambda a: sorted((f["kind"], f["who"], f["year"]) for f in a)


def test_the_file_reads_back_and_keeps_the_owners_words():
    t = papers.write("", F); assert same(papers.read(t).values()) == same(F) and "- Almaz: 1950" in t
    mine = "# Family timeline\r\nMy own note, 1999.\r\n## births\r\n* almaz:1950\r\nShe loved the lake.\r\n- Gone: 1901\r\n# Other\r\n- Not a person: 1900\r\n"
    assert same(papers.read(mine).values()) == same([dict(kind="birth", who="almaz", year=1950), dict(kind="birth", who="Gone", year=1901)])
    out = papers.write(mine, F); assert same(papers.read(out).values()) == same(F) and "My own note, 1999." in out and "She loved the lake." in out and "- Not a person: 1900" in out and "Gone" not in out and papers.write(out, F) == out
    assert papers.write(papers.write("", F), F[1:]).count("Almaz") == 0


@pytest.mark.parametrize("bad,word", [("", "headings"), ("hello", "headings"), ("## Births\n- Almaz 1950", "line 2"), ("## Births\nAlmaz, 1950", "line 2"), ("## Births\n- Almaz: 195", "line 2"), ("## Births\n- : 1950", "line 2"), ("## Births\n- Almaz: 1950\n- ALMAZ: 1951", "twice"),
                                      ("## Births\n- Almaz: 9999", "Line 2"), ("## Births\n" + "- x" * 200, "line 2"), ("## Births\n" + "".join(f"- p{n}: 1950\n" for n in range(201)), "200")])
def test_a_strange_file_stops_everything(bad, word):
    with pytest.raises(Refused, match=word): papers.read(bad)


def test_a_hostile_file_is_quick(): t = time.time(); papers.read("## Births\n" + "\n".join(["a" + " " * 40000 + "b", ":" * 40000, "#" * 9000])); assert time.time() - t < 1


def test_sync_shows_first_and_applies_after_a_yes(kit):
    sync, add = lambda: kit.post(kit.owner, "/api/timeline/sync").json, lambda who, year: kit.post(kit.owner, "/api/facts", kind="birth", who=who, year=year).json
    r = sync(); assert r["made"] and r["state"] == "filed" and "## Births" in tl(kit).read_text()
    add("Almaz", "1950"); assert "- Almaz: 1950" in tl(kit).read_text() and sync()["changes"] == []
    tl(kit).write_text(tl(kit).read_text().replace("Almaz: 1950", "Almaz: 1952\n- Sara: 1960\nA note"))
    r = add("Here", "1970"); assert r["papers"]["timeline"] == "changed" and "Here" not in tl(kit).read_text()                  # an edit in Box is never written over
    r = sync(); assert [(c["who"], c["was"], c["now"]) for c in r["changes"]] == [("Almaz", 1950, 1952), ("Sara", None, 1960)] and facts(kit) == {"Almaz": 1950, "Here": 1970}
    assert kit.post(kit.owner, "/api/timeline/apply", token="wrong").status_code == 409 and facts(kit)["Almaz"] == 1950
    good = tl(kit).read_text(); tl(kit).write_text(good.replace("1960", "1961")); assert "Something changed" in kit.post(kit.owner, "/api/timeline/apply", token=r["token"]).json["error"] and facts(kit)["Almaz"] == 1950
    assert kit.post(kit.owner, "/api/timeline/apply", token=sync()["token"]).status_code == 200
    assert facts(kit) == {"Almaz": 1952, "Sara": 1961, "Here": 1970} and "- Here: 1970" in tl(kit).read_text() and "A note" in tl(kit).read_text()      # both sides, and the note
    tl(kit).write_text(tl(kit).read_text().replace("- Sara: 1961\n", "")); r = sync(); assert r["changes"] == [{"kind": "birth", "who": "Sara", "was": 1961, "now": None}]
    kit.post(kit.owner, "/api/timeline/apply", token=r["token"]); assert "Sara" not in facts(kit)
    for bad in (b"## Births\n" + b"x" * papers.LIMIT, b"\xff\xfe\x00", b"## Births\n- Almaz, 1950"): tl(kit).write_bytes(bad); r = kit.post(kit.owner, "/api/timeline/sync"); assert r.status_code == 409 and "error" in r.json and tl(kit).read_bytes() == bad
    assert facts(kit) == {"Almaz": 1952, "Here": 1970}


def test_an_edit_at_the_last_moment_is_not_lost(kit, monkeypatch):
    kit.post(kit.owner, "/api/facts", kind="birth", who="Almaz", year="1950"); real = kit.box.replace
    monkeypatch.setattr(kit.box, "replace", lambda *a: (tl(kit).write_text("typed just now"), real(*a)))
    r = kit.post(kit.owner, "/api/facts", kind="birth", who="Sara", year="1960").json; assert r["papers"]["timeline"] == "changed" and tl(kit).read_text() == "typed just now"


def test_box_down_and_undo_lose_no_years(kit):
    add = lambda who: kit.post(kit.owner, "/api/facts", kind="birth", who=who, year="1950").json
    kit.add(kit.owner); add("Almaz"); kit.box.broken = True; assert add("Sara")["papers"]["timeline"] == "waiting"; kit.add(kit.owner, 2); assert not kit.owner.get("/api/state").json["papers"]["record"] and set(facts(kit)) == {"Almaz", "Sara"}
    kit.box.broken = False; assert kit.post(kit.owner, "/api/archive/retry").json["papers"] == {"timeline": "filed", "record": True, "edited": []} and "Sara" in tl(kit).read_text()
    had = tl(kit).read_text(); t = kit.rewind(); kit.post(kit.owner, "/api/undo/finish", ticket=t["ticket"]); assert facts(kit) == {} and tl(kit).read_text() == had      # Undo doesn't rewind Box
    assert "0 photos." in (top(kit) / papers.RECORD).read_text() and add("New")["papers"]["timeline"] == "changed"
    r = kit.post(kit.owner, "/api/timeline/sync").json; assert {c["who"] for c in r["changes"]} == {"Almaz", "Sara"}


def test_the_rules_run_again_without_gemini(kit):
    ids = [kit.add(kit.owner, n, *d, caption=c, people=who)["id"] for n, d, c, who in ((1, ("1940", "1960"), "At home", ["Almaz"]), (2, ("1945",), "School", ["Almaz"]), (3, ("1940", "1960"), "Elsewhere", ["Nobody"]), (4, ("1955", "1970"), "The wedding", ["Sara"]))]
    kit.post(kit.owner, "/api/timeline/sync"); tl(kit).write_text("## Births\n- Almaz: 1950\n## Weddings\n- Sara and Abebe: 1962\n"); n = len(kit.ai.calls)
    r = kit.post(kit.owner, "/api/timeline/apply", token=kit.post(kit.owner, "/api/timeline/sync").json["token"]).json; assert (r["suggested"], r["clash"]) == (2, 1) and len(kit.ai.calls) == n
    s = kit.owner.get("/api/state").json; got = {f["photo_id"]: (f["date_from"], f["date_to"], f["changed"]) for f in s["fixes"]}
    assert got == {ids[0]: ("1950", "1960", ["date_from"]), ids[3]: ("1962", None, ["date_from", "date_to"])} and {p["id"]: p["date_from"] for p in s["family"]}[ids[0]] == "1940"
    assert kit.post(kit.owner, "/api/review/decide", ids=[f["id"] for f in s["fixes"]], accept=True).json["done"] == 2
    d = {p["id"]: p["date"] for p in kit.owner.get("/api/state").json["family"]}; assert d[ids[0]] == "between 1950 and 1960" and d[ids[3]] == "about 1962" and kit.owner.get(f"/api/photo/{ids[0]}/history").json[0]["why"] == "The family years changed"
    r = kit.post(kit.owner, "/api/facts", kind="wedding", who="Sara and Abebe", year="1963").json; assert r["suggested"] == 1      # a photo dated by that wedding moves along
    f, = kit.owner.get("/api/state").json["fixes"]; assert f["date_from"] == "1963"; kit.post(kit.owner, "/api/review/decide", ids=[f["id"]], accept=False)
    kit.post(kit.owner, "/api/facts", kind="birth", who="Almaz", year="1955"); f, = kit.owner.get("/api/state").json["fixes"]; assert (f["photo_id"], f["date_from"]) == (ids[0], "1955")
    kit.post(kit.owner, f"/api/photo/{ids[0]}/edit", date_from="1958", caption="At home", people=["Almaz"]); assert kit.owner.get("/api/state").json["fixes"] == []      # the owner decided by hand


def test_a_corrected_year_can_widen_a_date_again():
    look = {"tone": "sepia", "shape": "standard"}; b = lambda y: [dict(kind="birth", who="Almaz", year=y)]; again = lambda old, new, now, guess: rules.again(old, new, look, now, guess, ["Almaz"])
    assert again(b(1950), b(1945), (1950, 1960), (1940, 1960))[0] == (1945, 1960) and again(b(1950), [], (1950, 1960), (1940, 1960))[0] == (1940, 1960)
    assert again(b(1950), b(1945), (1952, 1960), (1940, 1960)) is None and again([], b(1970), (1950, 1960), None)[0] is None      # the owner's own years are left alone


# ---- the family record --------------------------------------------------------------------------------------------

def test_the_record_says_how_each_date_was_found(kit):
    f = top(kit) / papers.RECORD; a = kit.add(kit.owner, 1, "1984", caption="[click](http://x) <b>", people=["Almaz"]); kit.add(kit.owner, 2, "1951", "1955", caption="", people=[]); t = f.read_text()
    assert t.index("## The 1950s") < t.index("### Between 1951 and 1955") < t.index("## The 1980s") and "Caption: none yet" in t and "In it: Almaz" in t and "A rough guess, without AI" in t and "Rule check:" in t and r"\[click\](http://x) \<b\>" in t
    kit.post(kit.owner, f"/api/photo/{a['id']}/edit", date_from="1962", caption="Lake", people=[]); assert "### About 1962" in f.read_text() and "Corrected on" in f.read_text() and "click" not in f.read_text()
    n = kit.box.log.count("replace"); kit.post(kit.owner, "/api/archive/retry"); assert kit.box.log.count("replace") == n                # nothing new, nothing sent
    f.write_text("scribble"); kit.post(kit.owner, "/api/facts", kind="birth", who="Nobody", year="1900"); kit.add(kit.owner, 3); assert "3 photos." in f.read_text()


# ---- the public shelf ---------------------------------------------------------------------------------------------

@pytest.fixture
def clock(monkeypatch): t = {"now": time.time()}; monkeypatch.setattr(samples.time, "time", lambda: t["now"]); return t


def test_the_public_shelf(kit, clock):
    get = lambda: kit.guest.get("/api/samples?folder=0&id=1").json; want = samples.expected(kit.k["archive"].demo); assert len(want) == 12
    r = get(); assert r["from"] is None and r["answered"] and len(r["ids"]) == 12                        # Box answered, but nothing there matches, so the copies here
    d = top(kit) / "Public samples"; d.mkdir(parents=True)
    for n in want: (d / n).write_bytes((ROOT / "demo/photo" / n).read_bytes())
    (d / "secret.jpg").write_bytes(b"x"); (d / "long-beach.jpg").write_bytes((d / "logging-camp.jpg").read_bytes())
    n = len(kit.box.log); assert get()["from"] is None and len(kit.box.log) == n; clock["now"] += 599; get(); assert len(kit.box.log) == n      # at most once in ten minutes
    clock["now"] += 2; r = get(); assert r["from"] == "Box" and len(r["ids"]) == 11 and "long-beach" not in r["ids"] and "secret" not in str(r) and r["read_at"]
    n = len(kit.box.log); kit.db.close(); kit.boot(); assert get()["from"] == "Box" and len(kit.box.log) == n                               # also after a restart
    kit.box.broken = True; clock["now"] += 601; was = r["read_at"]; r = get(); assert r["from"] is None and not r["answered"] and r["read_at"] == was and (r["cached"], r["badge"], len(r["ids"])) == (True, "Cached snapshot", 11)      # what was there last time
    kit.box.broken = False; get(); assert len(kit.box.log) == n; clock["now"] += 601; r = get(); assert (r["from"], r["badge"], r["cached"]) == ("Box", "Live Box", False)


def test_a_box_that_never_answered_is_not_called_live(kit):
    kit.box.broken = True; r = kit.guest.get("/api/samples").json; assert (r["from"], r["badge"], r["cached"], len(r["ids"])) == (None, "Cached snapshot", False, 12) and r["read_at"] is None


def test_one_visitor_asks_and_the_others_do_not_wait(kit):
    s = samples.Samples(kit.k["archive"].demo, kit.db, kit.k["box"]); s.lock.acquire(); assert len(s.show()["ids"]) == 12 and "list" not in kit.box.log


def test_others_see_the_last_result_while_box_is_read_again(kit, clock, monkeypatch):
    s = samples.Samples(kit.k["archive"].demo, kit.db, kit.k["box"]); d = top(kit) / "Public samples"; d.mkdir(parents=True)
    (d / "long-beach.jpg").write_bytes((ROOT / "demo/photo/long-beach.jpg").read_bytes()); assert s.show()["from"] == "Box"
    clock["now"] += 601; during = []; files = kit.box.files; monkeypatch.setattr(kit.box, "files", lambda *a, **k: (during.append(s.show()), files(*a, **k))[1])
    assert s.show()["from"] == "Box" and [x["ids"] for x in during] == [["long-beach"]] and during[0]["answered"]


def test_the_samples_are_uploaded_once(tmp_path):
    env = {"SHOEBOX_DATA": str(tmp_path / "data")}; import os
    run = lambda: subprocess.run([sys.executable, "-m", "shoebox", "samples"], cwd=ROOT, capture_output=True, text=True, timeout=60, env={**os.environ, **env})
    r = run(); assert r.returncode == 0 and r.stdout.count("  uploaded") == 12 and "12 of 12" in r.stdout, r.stdout + r.stderr
    d = tmp_path / "data-box/Shoebox/Public samples"; assert len(list(d.glob("*.jpg"))) == 12
    (d / "more.txt").write_text("x"); r = run(); assert r.returncode == 0 and "uploaded" not in r.stdout and "1 other file is" in r.stdout
    (d / "long-beach.jpg").write_text("x"); r = run(); assert r.returncode == 1 and "DIFFERENT" in r.stdout and (d / "long-beach.jpg").read_text() == "x"
    (tmp_path / "data/review.json").write_text("{}"); assert run().returncode == 1


def test_the_sample_timeline_is_worked_out_by_the_rules(kit):
    s = kit.guest.get("/api/ripple").json; t = s["text"]; run = lambda text, **b: kit.post(kit.guest, "/api/ripple", was=t, text=text, **b)
    assert "made up" in t and s["of"] == 12 and [(p["id"], p["before"], p["held"]) for p in s["photos"]] == [("proctor-family", "1930 to 1945", True), ("lee-county-wagon", "1938 to 1940", False), ("logging-camp", "1920 to 1939", True)]
    baby = t.replace("## Births\n", "## Births\n- The baby: 1939\n"); r = run(baby).json
    assert r["changes"] == [{"who": "The baby", "kind": "birth", "was": None, "now": 1939}] and "+- The baby: 1939" in r["diff"] and "photos" not in r      # looking changes nothing
    r = run(baby, approve=True).json; p, = r["photos"]; assert (r["narrowed"], r["checked"], r["ai_calls"]) == (1, 12, 0) and r["ms"] >= 0
    assert (p["id"], p["before"], p["after"], p["holds"], p["change"]) == ("proctor-family", "1930 to 1945", "1939 to 1945", True, "narrowed") and "born in 1939" in p["why"]
    p, = run(t.replace("1938", "1931"), approve=True).json["photos"]; assert (p["after"], p["held"], p["holds"], p["change"]) == ("1931 to 1940", False, True, "widened")      # a wrong year put right
    p, = run(t.replace("1938", "1945"), approve=True).json["photos"]; assert p["change"] == "clash" and "after" not in p
    assert run(t, approve=True).json["photos"] == [] and "can't read line" in run(t.replace("1938", "19x8")).json["error"]


def test_the_sample_timeline_keeps_nothing(kit, tmp_path):
    kit.post(kit.owner, "/api/facts", kind="birth", who="Almaz", year="1950"); was, log, mine = facts(kit), len(kit.box.log), tl(kit).read_bytes()
    s = kit.guest.get("/api/ripple").json; t = s["text"]
    for text in (t.replace("1938", "1931"), "## Births\n- Almaz: 1999\n"): assert kit.post(kit.guest, "/api/ripple", was=t, text=text, approve=True).status_code == 200
    assert facts(kit) == was and len(kit.box.log) == log and tl(kit).read_bytes() == mine and not kit.ai.calls and kit.guest.get("/api/ripple").json == s
    for b in ({"was": t, "text": "x" * 4001}, {"was": t}, {"was": 1, "text": t}): assert kit.post(kit.guest, "/api/ripple", **b).status_code == 400
    assert "Almaz" not in json.dumps(s)


# ---- Grandma's copy, and the proof --------------------------------------------------------------------------------

def test_grandmas_copy_never_touches_box(kit, tmp_path, monkeypatch):
    kit.add(kit.owner); drop(kit, "a.jpg", jpeg(2)); made = {}; create = server.create
    def watch(cfg, b, *a): b = bx.LocalBox(kit.box.root); made["box"] = b; return create(cfg, b, *a)      # even with the family's own Box in reach
    box = fork_of(kit, tmp_path, monkeypatch); monkeypatch.setattr(server, "create", watch)
    url = kit.post(kit.owner, "/api/review/create").json["url"]; c, T = box["c"], {**H, "X-Review-Token": url.rsplit("/", 1)[1]}
    for u in ("/api/to-date", "/api/to-date/open", "/api/timeline/sync", "/api/timeline/apply", "/api/facts", "/api/archive/original", "/api/archive/retry"): assert c.post(u, json={}, headers=T).status_code == 404
    assert c.get("/api/samples").status_code == 404 and c.get("/api/review/photos", headers=T).status_code == 200
    p = c.get("/api/review/photos", headers=T).json["photos"][0]["id"]; assert c.post("/api/review/fix", json={"photo_id": p, "date_from": "1950"}, headers=T).status_code == 200
    assert made["box"].log == []


def test_the_original_for_the_proof(kit):
    ask = lambda: kit.post(kit.owner, "/api/archive/original").json["original"]; assert ask() is None
    kit.add(kit.owner); f = kit.files(); r = ask(); assert r["whole"] and r["second"] == 409 and kit.files() == f
    kit.post(kit.owner, "/api/session/end"); kit.post(kit.owner, "/api/session/start"); t = kit.rewind(); kit.post(kit.owner, "/api/undo/finish", ticket=t["ticket"]); assert ask() == r
    raw = next(p for p in (top(kit) / "Raw captures").iterdir()); raw.write_bytes(b"changed"); assert not ask()["whole"]
    raw.rename(top(kit) / raw.name); assert kit.post(kit.owner, "/api/archive/original").status_code == 502 and not list((top(kit) / "Raw captures").iterdir())


def test_the_page_says_box_only_when_it_is_box():
    js = (ROOT / "shoebox/static/app.js").read_text(encoding="utf-8"); page = (ROOT / "shoebox/static/index.html").read_text(encoding="utf-8")
    assert "h('span.badge" in js and "Live from Box" not in page.split("<main")[1] and "Box wherever it says so" in page and "Tigris is only the fallback" in page and "refused it" not in (ROOT / "shoebox/static/review.js").read_text(encoding="utf-8")      # who refused her copy comes from the record, in shell.py
