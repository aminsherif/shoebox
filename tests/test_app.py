import io
import json

import pytest
from conftest import fake_print, on_table

from shoebox import config, server
from shoebox import metadata as md
from shoebox.box import LocalBox
from shoebox.dating import PretendGemini
from shoebox.imaging import to_jpeg
from shoebox.sprite import LocalSprite

H = {"X-Shoebox": "1"}


class Kit:
    def __init__(self, tmp, **over):
        self.cfg = config.Config(data=tmp / "data", local_name="shoebox-main", base_url="http://main", **over); self.cfg.data.mkdir(exist_ok=True)
        self.box = LocalBox(tmp / "box"); self.ai = PretendGemini(); self.machine = LocalSprite(self.cfg, restart=False)
        self.boot()

    def boot(self):
        self.app = server.create(self.cfg, self.box, self.ai, self.machine); self.k = self.app.shoebox; self.db = self.k["db"]
        self.guest = self.app.test_client(); self.owner = self.app.test_client()
        assert self.post(self.owner, "/api/login", passcode="shoebox").status_code == 200
        return self

    @staticmethod
    def post(c, url, **b): return c.post(url, json=b, headers=H)

    def scan(self, c, n=1, back=None, data=None):
        d = {"front": (io.BytesIO(data or to_jpeg(on_table(fake_print(seed=n), n % 9)[0])), "x.jpg")}
        if back: d["back"] = (io.BytesIO(back), "b.jpg")
        return c.post("/api/scan", data=d, headers=H)

    def add(self, c, n=1, date="1984", to=None, caption="A day out", people=()):
        r = self.scan(c, n); assert r.status_code == 200, r.json
        id = r.json["id"]; self.post(c, f"/api/scan/{id}/date", ai=False)
        r = self.post(c, f"/api/scan/{id}/save", date_from=date, date_to=to, caption=caption, people=list(people)); assert r.status_code == 200, r.json
        return r.json

    def files(self):
        """What is in Box, apart from Shoebox's own text files, which have their own tests."""
        return sorted(f for p in self.box.root.rglob("*") if p.is_file() and not (f := p.relative_to(self.box.root / "Shoebox").as_posix()).endswith(".md"))

    def rewind(self):
        """Undo, then start the program again as the real restart would."""
        import time
        r = self.post(self.owner, "/api/undo"); assert r.status_code == 202, r.json
        for _ in range(60):
            time.sleep(.1)
            if not self.k["undo"].busy: break
        self.db.close(); self.boot(); return r.json


@pytest.fixture
def kit(tmp_path): return Kit(tmp_path)


def test_full_scan_for_the_owner(kit):
    raw = to_jpeg(on_table(fake_print(), 6)[0])
    r = kit.scan(kit.owner, data=raw).json; assert r["sure"]
    g = kit.post(kit.owner, f"/api/scan/{r['id']}/date", ai=True).json
    assert (g["from"], g["to"]) == (1976, 1984) and g["by"] == "a stand-in for Gemini" and g["note"] is None
    p = kit.post(kit.owner, f"/api/scan/{r['id']}/save", date_from="1984-08-14", caption="At the lake", people=["Almaz", "almaz", " "]).json
    assert p["decade"] == "1980s" and p["people"] == ["Almaz"] and p["in_box"]
    f = kit.files()
    assert len(f) == 2 and f[0].startswith("Finished/1980s/1984-08-14_At-the-lake_") and f[1].startswith("Raw captures/")
    assert (kit.box.root / "Shoebox" / f[1]).read_bytes() == raw                       # the raw capture is untouched
    assert md.read(kit.box.root / "Shoebox" / f[0])["DateTimeOriginal"] == "1984:08:14 12:00:00"
    dl = kit.owner.get(f"/photo/{p['id']}/download"); assert dl.status_code == 200 and "1984-08-14" in dl.headers["Content-Disposition"]


def test_a_correction_keeps_every_version_and_teaches(kit):
    p = kit.add(kit.owner, 1, "1984", caption="Hawassa", people=["Abebe"])
    q = kit.post(kit.owner, f"/api/photo/{p['id']}/edit", date_from="1962", date_to="1964", caption="Hawassa", people=["Abebe", "Sara"]).json
    assert q["decade"] == "1960s" and len(kit.owner.get(f"/api/photo/{p['id']}/history").json) == 2
    f = kit.files(); assert sum(x.startswith("Finished/1960s") for x in f) == 1 and sum(x.startswith("Finished/1980s") for x in f) == 1      # Box can't move the older one
    s = kit.scan(kit.owner, 2).json; g = kit.post(kit.owner, f"/api/scan/{s['id']}/date", ai=True).json
    said = kit.ai.calls[-1]["prompt"]
    assert "Abebe" in said and "Sara" in said and "really 1962 to 1964" in said and g["learned"] == 1
    s = kit.scan(kit.owner, 2).json; g = kit.post(kit.owner, f"/api/scan/{s['id']}/date", ai=False).json
    assert (g["from"], g["to"]) == (1959, 1967) and "similar print" in g["clues"][1]


def test_guests_never_send_or_see_family_details(kit):
    p = kit.add(kit.owner, 1, people=["Secret Name"])
    for u in (f"/photo/{p['id']}/view.jpg", f"/photo/{p['id']}/download", f"/api/photo/{p['id']}/history"): assert kit.guest.get(u).status_code == 404
    s = kit.scan(kit.guest, 2).json; kit.post(kit.guest, f"/api/scan/{s['id']}/date", ai=True)
    assert kit.ai.calls[-1]["context"] == {}
    st = kit.guest.get("/api/state"); assert b"Secret Name" not in st.data and "family" not in st.json
    other = kit.app.test_client(); other.get("/api/state")
    assert other.get(f"/photo/{s['id']}/table.jpg").status_code == 404
    for u in ("/api/undo", "/api/review/create", "/api/review/pull", "/api/album", "/api/session/start", "/api/archive/retry", "/api/undo/finish"): assert kit.post(kit.guest, u).status_code == 403
    assert kit.guest.post("/api/login", json={"passcode": "shoebox"}).status_code == 403      # no page header, so another site can't post
    assert kit.post(kit.guest, "/api/login", passcode="wrong").status_code == 403


def test_guest_limits(tmp_path):
    kit = Kit(tmp_path, guest_ai_per_visitor=1, guest_ai_per_day=2, guest_scans_per_visitor=4)
    ids = [kit.scan(kit.guest, n).json["id"] for n in range(1, 5)]
    assert kit.scan(kit.guest, 5).status_code == 429
    ask = lambda c, i: kit.post(c, f"/api/scan/{i}/date", ai=True).json
    assert ask(kit.guest, ids[0])["note"] is None
    assert ask(kit.guest, ids[0])["note"] is None and len(kit.ai.calls) == 1                  # the same photo again is free
    g = ask(kit.guest, ids[1]); assert "used today's live" in g["note"] and g["how"] == "rough"
    for n in (6, 7):
        c = kit.app.test_client(); g = ask(c, kit.scan(c, n).json["id"])
    assert "used up" in g["note"] and len(kit.ai.calls) == 2
    got = [kit.post(kit.guest, f"/api/scan/{i}/save", date_from="1990", caption=str(i), people=[]).json for i in ids]
    assert not any(x["in_box"] for x in got) and kit.files() == [] == list(kit.box.root.rglob("*"))      # nothing of a visitor's goes to Box
    assert kit.guest.get(f"/photo/{ids[3]}/download").status_code == 200                      # it is theirs to download


def test_ai_failure_gives_a_rough_guess(kit):
    kit.ai.fail = "Gemini's free allowance is used up for now"
    s = kit.scan(kit.guest).json; g = kit.post(kit.guest, f"/api/scan/{s['id']}/date", ai=True).json
    assert g["note"].startswith("Gemini's free allowance") and g["from"] < g["to"] and "without AI" in g["by"]


def test_box_down_never_loses_a_photo(kit):
    kit.box.broken = True
    p = kit.add(kit.owner); assert p["box"] == "waiting" and kit.owner.get("/api/state").json["waiting"] == 1
    kit.box.broken = False
    assert kit.post(kit.owner, "/api/archive/retry").json["waiting"] == 0 and len(kit.files()) == 2


@pytest.mark.parametrize("b", [dict(date_from="84"), dict(date_from="1984", date_to="1980"), dict(date_from="1984", people="x"), dict()])
def test_bad_details(kit, b):
    s = kit.scan(kit.guest).json; assert kit.post(kit.guest, f"/api/scan/{s['id']}/save", **b).status_code == 400


def test_bad_uploads(kit):
    assert kit.scan(kit.guest, data=b"<script>").status_code == 400
    assert kit.scan(kit.guest, data=b"\xff" * (8 * 1024 * 1024 + 1)).status_code == 400
    assert kit.scan(kit.guest, data=b"\xff" * (17 * 1024 * 1024)).status_code == 413
    assert kit.guest.post("/api/scan", headers=H).status_code == 400


# ---- Undo ---------------------------------------------------------------------------------------------------------

def test_undo_takes_back_one_batch_and_only_that(kit):
    a = kit.add(kit.owner, 1, "1951", caption="Keep me", people=["Abebe"]); kit.post(kit.owner, "/api/session/end")
    b = kit.add(kit.owner, 2, "1984", caption="Wrong batch", people=["Mistake"])
    kit.post(kit.owner, f"/api/photo/{a['id']}/edit", date_from="1999", caption="Spoiled", people=[])
    s = kit.owner.get("/api/state").json; assert s["batch"]["changes"] == 2 and len(s["family"]) == 2
    g = kit.scan(kit.guest, 3).json; kit.post(kit.guest, f"/api/scan/{g['id']}/date", ai=True)
    t = kit.rewind()
    s = kit.owner.get("/api/state").json
    assert [p["caption"] for p in s["family"]] == ["Keep me"] and s["family"][0]["date_from"] == "1951" and s["names"] == ["Abebe"]
    assert kit.k["undo"].state() is None                                                      # the marker went with the rewind
    r = kit.post(kit.owner, "/api/undo/finish", ticket=t["ticket"]).json; assert r["files"] == 2 and r["in_tigris"] == 0
    f = kit.files()
    assert [x.split("_")[1] for x in f if x.startswith("Finished/")] == ["Keep-me", "Wrong-batch", "Spoiled"]                # Undo doesn't rewind Box
    assert sum(x.startswith("Raw captures/") for x in f) == 2 and sum(x.startswith("Undo history/") for x in f) == 1       # nothing in Box was deleted
    assert kit.db.used("ai-day", "") == 1                                                     # AI limits don't rewind
    assert kit.post(kit.owner, "/api/undo/finish", ticket=t["ticket"]).json["again"]
    s = kit.owner.get("/api/state").json; assert s["batch"]["changes"] == 1                    # and the batch before can be undone next
    kit.rewind(); assert kit.owner.get("/api/state").json["family"] == []


def test_undo_works_when_box_refuses_everything(kit):
    kit.add(kit.owner, 1); kit.box.broken = True
    t = kit.rewind(); assert kit.owner.get("/api/state").json["family"] == []
    assert kit.post(kit.owner, "/api/undo/finish", ticket=t["ticket"]).status_code == 200


def test_undo_failure_is_told_and_nothing_is_lost(kit):
    kit.add(kit.owner, 1); kit.machine.fail = {"restore"}
    kit.rewind()
    s = kit.owner.get("/api/undo/status").json; assert s["state"] == "failed" and "refused" in s["error"]
    assert len(kit.owner.get("/api/state").json["family"]) == 1


def test_undo_by_forking_when_restore_is_not_possible(kit, monkeypatch):
    kit.add(kit.owner, 1); (kit.cfg.data / "platform.json").write_text('{"undo":"fork"}')
    made = []; monkeypatch.setattr(kit.machine, "fork", lambda point, new: made.append((point["id"], new)))
    import time
    kit.post(kit.owner, "/api/undo"); time.sleep(1.6)
    s = kit.owner.get("/api/undo/status").json; assert s["state"] == "moved" and made[0][1] == "shoebox-main-b" and kit.machine.log[-1] == "destroy"
    r = kit.owner.get("/"); assert r.status_code == 307 and kit.owner.get("/api/health").json["undo"]["state"] == "moved"


def test_no_checkpoint_means_no_scan(kit):
    kit.machine.fail = {"checkpoint"}
    r = kit.scan(kit.owner); assert r.status_code == 503 and "Nothing was changed" in r.json["error"] and kit.db.all("select * from photos") == [] == kit.db.all("select * from sessions")


def test_the_version_covers_the_pages_and_the_samples(tmp_path):
    app, demo = tmp_path / "shoebox", tmp_path / "demo"; get = lambda: config.code_version((app, demo)); seen = set()
    for f in (app / "a.py", app / "static/app.js", demo / "safety-proof.json", demo / "photo/new.jpg"):
        f.parent.mkdir(parents=True, exist_ok=True); f.write_text("one"); seen.add(get()); f.write_text("two"); seen.add(get())
    assert len(seen) == 8; was = get(); (app / "__pycache__").mkdir(); (app / "__pycache__/a.pyc").write_text("x"); assert get() == was


def test_undo_never_crosses_a_deploy_of_the_pages(kit, monkeypatch):
    kit.add(kit.owner); assert kit.owner.get("/api/state").json["batch"]["possible"]
    monkeypatch.setattr("shoebox.undo.code_version", lambda: "newer"); assert not kit.owner.get("/api/state").json["batch"]["possible"]
    assert "updated after that batch" in kit.post(kit.owner, "/api/undo").json["error"] and "restore" not in kit.machine.log


def test_undo_refused_after_an_update(kit):
    kit.add(kit.owner); kit.db.run("update sessions set code='older'")
    assert "updated after that batch" in kit.post(kit.owner, "/api/undo").json["error"]
    assert kit.post(kit.owner, "/api/undo/finish", ticket="forged").status_code == 400


# ---- Ask Grandma --------------------------------------------------------------------------------------------------

def fork_of(kit, tmp, monkeypatch):
    """Run the copy's disk as its own app, and send the main app's request to it."""
    from shoebox import review as rv
    box = {}
    def fork(point, new):
        import shutil
        d = tmp / "copy"; shutil.rmtree(d, ignore_errors=True); shutil.copytree(kit.machine.points / point["id"], d)
        cfg = config.Config(data=d, local_name=new, base_url="http://copy"); b = LocalBox(tmp / "copybox"); b.broken = True
        box["app"] = server.create(cfg, b, PretendGemini(), LocalSprite(cfg, restart=False)); box["c"] = box["app"].test_client()
    monkeypatch.setattr(kit.machine, "fork", fork)
    monkeypatch.setattr(rv, "request", lambda url, headers, timeout: box["c"].get("/" + url.split("/", 3)[3], headers=headers).data)
    return box


def test_ask_grandma(kit, tmp_path, monkeypatch):
    a = kit.add(kit.owner, 1, "1984", caption="Who is this", people=["Abebe"]); g = kit.add(kit.guest, 3)
    box = fork_of(kit, tmp_path, monkeypatch)
    r = kit.post(kit.owner, "/api/review/create").json; assert r["mode"] == "fork"
    tok = r["url"].rsplit("/", 1)[1]; c = box["c"]; T = {**H, "X-Review-Token": tok}
    assert not (kit.cfg.data / "review.json").exists() and kit.owner.get("/api/health").json["role"] == "main"
    assert c.get("/api/health").json["role"] == "review" and not (tmp_path / "copy" / "secret").exists()
    for u in ("/", "/api/state", "/api/undo/status", f"/photo/{a['id']}/view.jpg", f"/photo/{a['id']}/download?k={tok}", f"/photo/{g['id']}/view.jpg?k={tok}", f"/photo/{a['id']}/table.jpg?k={tok}", "/r/wrong"): assert c.get(u).status_code == 404, u
    assert c.post("/api/login", json={"passcode": "shoebox"}, headers=H).status_code == 404 and c.get("/api/review/photos").status_code == 403
    assert c.get(f"/r/{tok}").status_code == 200 and c.get(f"/photo/{a['id']}/view.jpg?k={tok}").status_code == 200
    assert [p["caption"] for p in c.get("/api/review/photos", headers=T).json["photos"]] == ["Who is this"]
    fix = dict(photo_id=a["id"], who="Grandma", date_from="1961", caption="Your grandfather at Hawassa", people=["Tesfaye"], note="I took it")
    assert c.post("/api/review/fix", json=fix, headers=T).status_code == 200
    assert c.post("/api/review/fix", json={**fix, "date_from": "soon"}, headers=T).status_code == 400
    assert kit.owner.get("/api/state").json["family"][0]["caption"] == "Who is this"          # nothing changes until I say so
    f = kit.post(kit.owner, "/api/review/pull").json; assert f["new"] == 1 and f["fixes"][0]["changed"] == ["date_from", "caption", "people"]
    assert kit.post(kit.owner, "/api/review/pull").json["new"] == 0
    kit.post(kit.owner, "/api/review/decide", ids=[f["fixes"][0]["id"]], accept=True)
    p = kit.owner.get("/api/state").json["family"][0]; assert (p["caption"], p["date_from"], p["people"]) == ("Your grandfather at Hawassa", "1961", ["Tesfaye"])
    assert kit.owner.get(f"/api/photo/{a['id']}/history").json[0]["why"] == "Fixed by Grandma"
    kit.post(kit.owner, "/api/review/create"); assert kit.machine.log.count("destroy") == 2   # the old copy goes before the new one


def test_hostile_review_copy(kit, monkeypatch):
    from shoebox import review as rv
    a = kit.add(kit.owner, 1); monkeypatch.setattr(kit.machine, "fork", lambda *a: None); kit.post(kit.owner, "/api/review/create")
    for bad in ('[]', '{"fixes":[1,null,{"photo_id":"../../x","date_from":"1984"},{"photo_id":"%s","date_from":"9999"}]}' % a["id"], 'oops', '{"fixes":[{"photo_id":"%s","date_from":"1984"}]}' % ("0" * 16)):
        monkeypatch.setattr(rv, "request", lambda *a, _b=bad, **k: _b.encode()); r = kit.post(kit.owner, "/api/review/pull")
        assert r.status_code == 502 or r.json["new"] == 0


def test_review_falls_back_to_looking_only(kit):
    a = kit.add(kit.owner); kit.machine.fail = {"fork"}
    r = kit.post(kit.owner, "/api/review/create").json; assert r["mode"] == "readonly" and "looking only" in r["why"]
    tok = r["url"].rsplit("/", 1)[1]; T = {**H, "X-Review-Token": tok}
    assert kit.guest.get(r["url"]).status_code == 200 and kit.guest.get(f"/photo/{a['id']}/thumb.jpg?k={tok}").status_code == 200
    s = kit.guest.get("/api/review/photos", headers=T).json; assert len(s["photos"]) == 1 and not s["can_fix"]
    assert kit.guest.post("/api/review/fix", json={}, headers=T).status_code == 403
    kit.post(kit.owner, "/api/review/close"); assert kit.guest.get(r["url"]).status_code == 404


def test_undo_keeps_track_of_a_review_copy_made_during_the_batch(kit, monkeypatch):
    kit.add(kit.owner); monkeypatch.setattr(kit.machine, "fork", lambda *a: None); kit.post(kit.owner, "/api/review/create")
    t = kit.rewind(); assert kit.owner.get("/api/state").json["review"] is None
    kit.post(kit.owner, "/api/undo/finish", ticket=t["ticket"]); assert kit.owner.get("/api/state").json["review"]["mode"] == "fork"


# ---- the album ----------------------------------------------------------------------------------------------------

def test_album(kit):
    import time
    for n, (y, c) in enumerate([("1951", "አልማዝ at school " * 12), ("1984", "x" * 300), ("1985", "")], 1): kit.add(kit.owner, n, y, caption=c, people=["አበበ"] * n)
    kit.post(kit.owner, "/api/album", title="The Family")
    for _ in range(100):
        time.sleep(.1); s = kit.owner.get("/api/album").json
        if s["state"] != "working": break
    assert s == {"state": "ready", "archive": "Box", "photos": 3}
    assert kit.owner.get("/album.pdf").data.startswith(b"%PDF") and any(f.startswith("Albums/family-album_") for f in kit.files())
    assert kit.guest.get("/album.pdf").status_code == 403


def test_old_guest_scans_are_cleared(kit):
    s = kit.add(kit.guest); kit.add(kit.owner, 2); kit.db.run("update photos set created_at='2020-01-01T00:00:00+00:00'"); kit.k["archive"].sweep()
    assert not (kit.cfg.photos / s["id"]).exists() and len(kit.db.all("select * from photos")) == 1


def test_a_rough_guess_never_replaces_a_real_answer(kit):
    kit.ai.answer = {"year_from": 1980, "year_to": 1995, "caption": "A man holds a child", "clues": ["colour print"]}
    ask = lambda c, id, ai: kit.post(c, f"/api/scan/{id}/date", ai=ai).json
    for c in (kit.owner, kit.guest):
        id = kit.scan(c, 3).json["id"]; assert ask(c, id, False)["how"] == "rough"                      # rough first, then the real one
        real = ask(c, id, True); assert (real["from"], real["to"], real["how"]) == (1980, 1995, "look")
        again = ask(c, id, False); assert again == real
        assert json.loads(kit.db.one("select guess from photos where id=?", id)["guess"])["caption"] == "A man holds a child"
    id = kit.scan(kit.owner, 4).json["id"]; ask(kit.owner, id, True); kit.ai.fail = "Gemini did not answer"
    g = ask(kit.owner, id, True); assert g["from"] == 1980 and "The earlier answer is still here" in g["note"] and "rough" not in g["note"]


def test_past_corrections_follow_the_new_names(kit):
    p = kit.add(kit.owner, 1, date="1984"); assert kit.db.one("select look from corrections")["look"].endswith(", standard")
    right = kit.db.one("select look from corrections")["look"]
    kit.db.run("update corrections set look='black and white, wide'"); kit.db.update("photos", p["id"], look='{"tone":"black and white","shape":"wide"}')
    kit.db.insert("corrections", photo_id="long-gone", at="2026", look="sepia, wide", clue="", guess_from=1900, guess_to=1910, real_from=1920, real_to=1920)
    kit.db.run("delete from kv where key='looks'"); kit.db.close(); kit.boot()
    assert [c["look"] for c in kit.db.all("select look from corrections order by id")] == [right, "sepia, standard"]
    assert ", ".join(json.loads(kit.db.one("select look from photos where id=?", p["id"])["look"]).values()) == right
    id = kit.scan(kit.owner, 2).json["id"]; g = kit.post(kit.owner, f"/api/scan/{id}/date", ai=False).json
    assert g["learned"] == 1 and (g["from"], g["to"]) == (1981, 1987)


def test_the_agent_works_on_the_real_capture_and_keeps_family_things_at_home(kit):
    kit.add(kit.owner, 1, "1984", caption="Hawassa"); kit.add(kit.owner, 2, "1950", caption="Too old"); got = {}
    class Agent(PretendGemini):
        def ask(self, front, back, context, closer=None, box=None, step=None):
            from shoebox.imaging import open_image
            got["size"] = max(open_image(closer("front", "bottom right"), 1 << 30, 1 << 30).shape); got["box"] = box and box(1980, 1990); step({"did": "Looked", "why": "to see"})
            got["live"] = kit.app.test_client().get(f"/api/scan/{got['id']}/steps").status_code, (c.get(f"/api/scan/{got['id']}/steps").json["steps"])
            return super().ask(front, back, context)
    kit.k["archive"].ai = Agent()
    for c in (kit.owner, kit.guest):
        got["id"] = kit.scan(c, 3).json["id"]; kit.post(c, f"/api/scan/{got['id']}/crop", corners=json.loads(kit.db.one("select corners from photos where id=?", got["id"])["corners"]))
        g = kit.post(c, f"/api/scan/{got['id']}/date", ai=True).json; assert g["steps"] == [{"did": "Looked", "why": "to see"}] and g["need_back"]
        assert got["live"] == (404, g["steps"]) and c.get(f"/api/scan/{got['id']}/steps").json["steps"] == [] and got["size"] > 300
        if c is kit.owner: assert [x["caption"] for x in got["box"]] == ["Hawassa"] and set(got["box"][0]) == {"date", "caption", "print"}
        else: assert got["box"] is None


def test_grandma_sees_the_question_while_the_year_is_open(kit):
    id = kit.scan(kit.owner, 3).json["id"]; kit.post(kit.owner, f"/api/scan/{id}/date", ai=True)
    kit.post(kit.owner, f"/api/scan/{id}/save", date_from="1976", date_to="1984", caption="", people=[])
    show = lambda: {p["id"]: p["question"] for p in kit.k["review"].show()}
    assert show() == {id: "Whose house is this?"}
    kit.post(kit.owner, f"/api/photo/{id}/edit", date_from="1980", caption="", people=[]); assert show() == {id: ""}


def test_every_shape_and_tone_has_a_rough_guess():
    from shoebox.dating import rough_guess
    for tone in ("black and white", "sepia", "faded colour", "colour"):
        for shape in ("square", "standard", "wide", "tall"): assert rough_guess({"tone": tone, "shape": shape}, [])["from"] < 1980
    assert rough_guess({"tone": "faded colour", "shape": "tall"}, [])["clues"] == ["It is a tall print in faded colour"]


def test_the_theme_is_set_before_the_page_is_drawn(kit):
    import re
    for page in ("index.html", "review.html"):
        t = (config.HERE / "static" / page).read_text(encoding="utf-8")
        assert t.index('<script src="/static/theme.js"></script>') < t.index("stylesheet") and t.count('role="switch"') == 1      # not a module, which would wait
    assert kit.guest.get("/static/theme.js").status_code == 200
    css = (config.HERE / "static/style.css").read_text(encoding="utf-8"); light, dark = (set(re.findall(r"(--[a-z-]+):", b)) for b in re.findall(r":root(?:\[data-theme=dark\])?\{(.*?)\}", css, re.S)[:2])
    assert light - dark == {"--stamp", "--hand", "--body", "--label"} and not dark - light                   # every other colour has a dark one
    assert not re.search(r"\bimg[^{}]*\{[^}]*(filter|opacity|mix-blend)", css)                             # photos are never dimmed or tinted
