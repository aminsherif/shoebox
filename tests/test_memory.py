"""Family years, looking again after a fix, the weekly questions, and what stays off a copy."""
import json
import os
import subprocess
import sys
import time

import pytest
from conftest import fake_print, on_table
from test_app import H, Kit, fork_of, kit  # noqa: F401  (kit is a fixture)

from shoebox import config, dating, gateway, imaging, rules, sprite
from shoebox.config import ROOT
from shoebox.gateway import ServiceError

F = [dict(kind="birth", who="Abebe", year=1950), dict(kind="wedding", who="Sara and Tesfaye", year=1962)]
kinds = lambda c: [x["kind"] for x in c["lines"]]
BW = {"tone": "black and white", "shape": "standard"}


def test_rules():
    c = lambda look, lo, hi, people=(), cap="": rules.check(F, {"tone": look, "shape": "standard"}, lo, hi, people, cap)
    r = c("sepia", 1940, 1960, ["abebe"]); assert r["narrow"] == [1950, 1960] and kinds(r) == ["narrow"]
    r = c("sepia", 1930, 1945, ["Abebe"]); assert r["narrow"] is None and kinds(r) == ["clash"] and "born in 1950" in r["lines"][0]["text"]
    assert kinds(c("sepia", 1930, 1945, ["Abebech"])) == ["ok"]                                        # only the whole name counts
    assert c("faded colour", 1930, 1950)["narrow"] == [1940, 1950] and kinds(c("colour", 1920, 1930)) == ["clash"] and kinds(c("colour", 1940, 1940)) == ["ok"]
    r = c("sepia", 1955, 1970, ["Sara"], "A wedding party"); assert r["lines"][0]["year"] == 1962 and r["narrow"] is None       # offered, never applied: it may be another wedding
    assert kinds(c("black and white", 1970, 1970, ["Tesfaye"], "The bride")) == ["clash"] and kinds(c("sepia", 1955, 1970, ["Sara"], "At the lake")) == ["ok"]
    assert kinds(c("sepia", 1955, 1960, [], "ሰርግ")) == ["ok"] and "Could this be it" in c("sepia", 1955, 1970, [], "ሰርግ")["lines"][0]["text"]


def test_the_rules_do_not_flag_the_samples():
    for i in json.loads((ROOT / "demo/photos.json").read_text(encoding="utf-8")):
        look = imaging.look_of(imaging.open_image((ROOT / "demo/photo" / f"{i['id']}.jpg").read_bytes(), 1 << 30, 1 << 30))
        for lo, hi in ((i["guess"]["from"], i["guess"]["to"]), (int(i["date_from"][:4]), int((i.get("date_to") or i["date_from"])[:4]))): assert "clash" not in kinds(rules.check([], look, lo, hi)), i["id"]


def test_family_years_check_a_guess_and_stay_private(kit):
    add = lambda **b: kit.post(kit.owner, "/api/facts", **b)
    assert add(kind="birth", who="Almaz", year="1980").status_code == 200 and len(add(kind="birth", who="almaz", year="1979").json["facts"]) == 1      # the same person again is a correction
    for bad in (dict(kind="birth", who="", year="1980"), dict(kind="x", who="A", year="1980"), dict(kind="birth", who="A", year="soon")): assert add(**bad).status_code == 400
    assert kit.post(kit.guest, "/api/facts", kind="birth", who="A", year="1980").status_code == 403 and b"Almaz" not in kit.guest.get("/api/state").data
    kit.add(kit.owner, 1, people=["Almaz"])
    kit.ai.answer = {"year_from": 1970, "year_to": 1990, "caption": "A girl", "clues": [], "back_text": "Almaz at school"}
    for c in (kit.owner, kit.guest):
        id = kit.scan(c, 2).json["id"]; g = kit.post(c, f"/api/scan/{id}/date", ai=True).json; mine = c is kit.owner
        assert (g["from"], g["to"]) == (1970, 1990) and g["check"]["narrow"] == ([1979, 1990] if mine else None)          # Gemini's own answer is kept, and visitors never meet the family's years
        r = kit.post(c, f"/api/scan/{id}/check", date_from="1960", people=["Almaz"]).json; assert kinds(r) == (["clash"] if mine else ["ok"])
    assert "1979" not in kit.ai.calls[-2]["prompt"] and kit.post(kit.guest, f"/api/scan/{id}/check", date_from="").status_code == 400
    f = kit.owner.get("/api/state").json["memory"]["facts"]; assert kit.post(kit.owner, f"/api/facts/{f[0]['id']}/remove").json["facts"] == []


def test_each_photo_says_how_it_was_dated(kit):
    id = kit.scan(kit.owner, 1).json["id"]; kit.post(kit.owner, f"/api/scan/{id}/date", ai=True)
    p = kit.post(kit.owner, f"/api/scan/{id}/save", date_from="1980", caption="x", people=[]).json; r = p["record"]
    assert len(r) == 4 and "looked closer at the bottom right, then" in r[0] and r[0].endswith("said 1976 to 1984.") and r[1].startswith("Rule check: Fits") and "No face was redrawn" in r[2] and r[3].endswith("1980-07-01.")
    id = kit.scan(kit.owner, 2).json["id"]; assert kit.post(kit.owner, f"/api/scan/{id}/save", date_from="1980", people=[]).json["record"][0].startswith("You gave the date")
    m = kit.owner.get("/api/state").json["memory"]; assert m["dated"] == 2 and m["unsure"] == 0 and m["learned"][0]["really"] == "1980"
    assert all(len(d["record"]) == 1 and d["record"][0].startswith("Gemini, saved earlier: ") for d in kit.guest.get("/api/state").json["demo"])


# ---- looking again ------------------------------------------------------------------------------------------------

def fixed(kit, ids, ai=False, date="1981", **f):
    """A relative's fix arrives for the first photo, and the owner accepts it."""
    p = kit.db.one("select * from photos where id=?", ids[0])
    kit.db.insert("fixes", **{**dict(photo_id=ids[0], who="Grandma", date_from=date, caption=p["caption"], people=p["people"], at="2026", review_id="r"), **f})
    return kit.post(kit.owner, "/api/review/decide", ids=[kit.db.one("select max(id) n from fixes")["n"]], accept=True, ai=ai).json


def test_looking_again_without_ai(kit):
    ids = [kit.add(kit.owner, n, "1970", to, people=who)["id"] for n, to, who in ((1, "1990", ["Sara"]), (2, "1984", ["Sara"]), (3, None, ["Sara"]))]
    kit.post(kit.owner, "/api/session/end"); other = kit.add(kit.owner, 4, "1970", "1990", caption="Elsewhere", people=["Nobody"])["id"]
    n = len(kit.ai.calls); assert fixed(kit, ids) == {"done": 1, "suggested": 1, "note": None} and len(kit.ai.calls) == n
    s = kit.owner.get("/api/state").json; f, = s["fixes"]
    assert (f["photo_id"], f["date_from"], f["date_to"], f["changed"]) == (ids[1], "1978", "1984", ["date_from"]) and "with Sara in it too" in f["note"] and "1981" in f["note"]
    assert {p["id"]: p["date_from"] for p in s["family"]}[ids[1]] == "1970"                              # nothing changes until the owner agrees
    kit.post(kit.owner, f"/api/photo/{ids[1]}/edit", date_from="1970", date_to="1984", caption="A better caption", people=["Sara", "Abel"])
    r = kit.post(kit.owner, "/api/review/decide", ids=[f["id"]], accept=True).json; assert r["done"] == 1 and r["suggested"] == 0      # and it doesn't set off another round
    p = next(p for p in kit.owner.get("/api/state").json["family"] if p["id"] == ids[1]); assert (p["date_from"], p["date_to"], p["caption"], p["people"]) == ("1978", "1984", "A better caption", ["Sara", "Abel"])
    assert kit.db.one("select date_from from photos where id=?", other)["date_from"] == "1970"


def test_a_dismissed_suggestion_does_not_come_back(kit):
    ids = [kit.add(kit.owner, n, "1970", "1990", people=["Sara"])["id"] for n in (1, 2)]; fixed(kit, ids); f, = kit.owner.get("/api/state").json["fixes"]
    kit.post(kit.owner, "/api/review/decide", ids=[f["id"]], accept=False); kit.db.update("photos", ids[0], date_from="1960")
    assert fixed(kit, ids, review_id="r2")["suggested"] == 0 and kit.owner.get("/api/state").json["fixes"] == []


def test_looking_again_with_ai_is_one_request_and_the_family_years_win(kit):
    ids = [kit.add(kit.owner, n, "1970", "1990", people=["Sara"])["id"] for n in range(1, 6)]; kit.post(kit.owner, "/api/facts", kind="birth", who="Sara", year="1978")
    kit.ai.later = [{"photo": 1, "year_from": 1975, "year_to": 1983, "why": "same day."}, {"photo": 2, "year_from": 1971, "year_to": 1972, "why": "x"}, {"photo": 3, "year_from": 1900, "year_to": 1990, "why": "wider"}, {"photo": 9, "year_from": 1980, "year_to": 1981}, "junk"]
    n = len(kit.ai.calls); r = fixed(kit, ids, ai=True); assert r["suggested"] == 1 and len(kit.ai.calls) == n + 1 and kit.db.used("ai-owner", "") == 1
    said = kit.ai.calls[-1]["again"]; assert "Really 1981 to 1981" in said and said.count("Thought to be") == 4 and "1978" not in said
    f, = [f for f in kit.owner.get("/api/state").json["fixes"] if f["review_id"] == "again"]; assert (f["date_from"], f["date_to"], f["note"]) == ("1978", "1983", "same day")      # beside what the new family year suggests
    kit.ai.fail = "Gemini did not answer"; r = fixed(kit, ids[1:], ai=True, review_id="r2"); assert r["suggested"] and "plain rule" in r["note"]


def test_a_dismissed_fix_sets_off_nothing(kit):
    ids = [kit.add(kit.owner, n, "1970", "1990", people=["Sara"])["id"] for n in (1, 2)]
    kit.db.insert("fixes", photo_id=ids[0], who="G", date_from="1981", caption="", people="[]", at="2026", review_id="r")
    assert kit.post(kit.owner, "/api/review/decide", ids=[1], accept=False, ai=True).json == {"done": 1, "suggested": 0, "note": None}


def test_the_words_only_request(monkeypatch):
    g = dating.GatewayGemini("m"); seen = []; out = json.dumps([{"photo": 1, "year_from": 1983, "year_to": 1981, "why": "a"}])
    monkeypatch.setattr(g, "_send", lambda contents, **k: seen.append(contents) or [{"text": out}])
    p = {"print": "sepia, square", "from": 1970, "to": 1990, "people": ["Sara"], "caption": "Lake", "clues": []}
    assert g.again([{**p, "real_from": 1981, "real_to": 1981}], [p]) == [{"n": 0, "from": 1981, "to": 1983, "why": "a"}] and "inlineData" not in json.dumps(seen)
    out = "oops"
    with pytest.raises(gateway.ServiceError): g.again([], [p])


# ---- the weekly check, and copies ---------------------------------------------------------------------------------

def test_weekly_questions(kit, monkeypatch):
    kit.post(kit.owner, "/api/facts", kind="wedding", who="Sara and Abebe", year="1975")
    ids = [kit.add(kit.owner, n, "1970", to)["id"] for n, to in ((1, "1980"), (2, "1990"), (3, "1974"), (4, "1973"), (5, None))]
    assert kit.post(kit.guest, "/api/weekly").status_code == 403 and kit.guest.post("/api/weekly", headers={**H, "X-Weekly": "forged"}).status_code == 403
    r = kit.post(kit.owner, "/api/weekly").json; assert [i["id"] for i in r["items"]] == [ids[1], ids[0], ids[2]] and "before or after Sara and Abebe got married, in 1975" in r["items"][0]["question"] and not kit.ai.calls
    show = kit.k["review"].show(); assert [p["id"] for p in show][:3] == [ids[1], ids[0], ids[2]] and show[0]["question"] == r["items"][0]["question"]
    monkeypatch.setattr(kit.machine, "fork", lambda *a: None); kit.post(kit.owner, "/api/review/create")
    assert kit.owner.get("/api/state").json["questions"]["sent"] == 3
    again = kit.post(kit.owner, "/api/weekly").json["items"]; assert {i["question"] for i in again}.isdisjoint(i["question"] for i in r["items"] if i["id"] in {a["id"] for a in again if a["id"] in ids[:2]}) and ids[3] in [i["id"] for i in again]


def weekly(data, port): return subprocess.run([sys.executable, "-m", "shoebox", "weekly"], cwd=ROOT, capture_output=True, text=True, timeout=30, env={**os.environ, "SHOEBOX_DATA": str(data), "SHOEBOX_PORT": str(port)})


def test_the_weekly_check_never_runs_on_a_copy(kit, tmp_path, monkeypatch):
    kit.add(kit.owner, 1, "1970", "1980"); g = kit.add(kit.guest, 2); draft = kit.scan(kit.guest, 3).json["id"]; box = fork_of(kit, tmp_path, monkeypatch); kit.post(kit.owner, "/api/review/create")
    copy = tmp_path / "copy"; r = weekly(copy, 1); assert r.returncode == 0 and "Grandma's copy" in r.stdout                  # the command stops by itself
    from itsdangerous import URLSafeTimedSerializer
    good = {**H, "X-Weekly": URLSafeTimedSerializer((copy / "secret").read_text(), salt="weekly").dumps("weekly")}
    assert box["c"].post("/api/weekly", headers=good).status_code == 404                                                      # and so does the copy's server, even with a good ticket
    db = box["app"].shoebox["db"]; assert db.get("questions") is None
    assert [r["scope"] for r in db.all("select scope from photos")] == ["family"] and not {g["id"], draft} & set(os.listdir(copy / "photos"))      # no visitor's photo stays on it
    assert {g["id"], draft} < set(os.listdir(kit.cfg.photos)) and kit.guest.post("/api/weekly", headers={**H, "X-Weekly": URLSafeTimedSerializer((kit.cfg.data / "secret").read_text(), salt="weekly").dumps("weekly")}).json["by"] == "schedule"


def test_the_weekly_check_stops_on_a_replaced_computer(tmp_path):
    (tmp_path / "retired.json").write_text("{}"); r = weekly(tmp_path, 1); assert r.returncode == 0 and "replaced by an Undo" in r.stdout


def test_a_long_job_keeps_renewing_its_hold():
    class M(sprite.Awake):
        n = 0
        def awake(self, minutes): self.n += 1; assert minutes == 5
    m = M()
    with pytest.raises(ValueError):
        with m.held(every=.05): time.sleep(.28); had = m.n; raise ValueError
    assert had >= 4; time.sleep(.12); late = m.n; time.sleep(.15); assert m.n == late                       # and lets go when the job ends, or breaks


def test_every_long_job_is_held(kit, monkeypatch):
    held = []; real = kit.machine.held
    from contextlib import contextmanager
    @contextmanager
    def watch():
        with real(): held.append(1); yield; held.pop()
    monkeypatch.setattr(kit.machine, "held", watch); during = {}
    for what in ("checkpoint", "destroy"): monkeypatch.setattr(kit.machine, what, lambda *a, w=what, f=getattr(kit.machine, what): (during.setdefault(w, bool(held)), f(*a))[1])
    monkeypatch.setattr(kit.machine, "fork", lambda *a: during.update(fork=bool(held))); shelf = kit.k["box"]
    monkeypatch.setattr(shelf, "copy_to_box", lambda stop: (during.update(copy=bool(held)), shelf.copying.update(running=False)))
    kit.add(kit.owner); kit.post(kit.owner, "/api/review/create"); kit.post(kit.owner, "/api/archive/copy"); time.sleep(.3)
    assert during == {"checkpoint": True, "destroy": True, "fork": True, "copy": True} and not held


def test_leftover_files_are_swept(kit):
    p = kit.add(kit.owner); d = kit.cfg.photos; (d / "broken-off").mkdir(); (d / "just-now").mkdir(); t = d / p["id"] / "x.jpg_exiftool_tmp"; t.write_bytes(b"x"); n = len(os.listdir(d / p["id"]))
    for x in (d / "broken-off", d / p["id"]): os.utime(x, (1, 1))
    kit.k["archive"].sweep(); assert not (d / "broken-off").exists() and (d / "just-now").exists() and not t.exists() and len(os.listdir(d / p["id"])) == n - 1


# ---- what visitors see --------------------------------------------------------------------------------------------

def test_link_previews(kit):
    t = kit.guest.get("/").get_data(as_text=True); assert "{{" not in t and '<meta property="og:image" content="http://main/static/share.jpg">' in t and 'og:title' in t
    kit.cfg.backend, kit.cfg.org = "sprite", "me"; t = kit.guest.get("/", headers={"Host": "evil.example"}).get_data(as_text=True)
    assert 'content="https://http--shoebox-main--default--me.sprites.app/static/share.jpg"' in t and "evil" not in t
    r = kit.guest.get("/static/share.jpg"); assert r.mimetype == "image/jpeg" and imaging.open_image(r.data, 1 << 30, 1 << 30).shape[:2] == (630, 1200)


def test_the_quiet_line_and_the_proof(kit, tmp_path):
    kit.cfg.spend = "3.50"; s = kit.guest.get("/api/state").json["sprite"]; assert s == {"own": False, "connected": ["Gemini", "Box"], "spend": "3.50"}
    demo = kit.k["archive"].demo; demo.root = kit.cfg.demo = tmp_path / "demo"; demo.root.mkdir(); f = demo.root / "safety-proof.json"; (demo.root / "safety-proof.log").write_text("log")
    look = lambda: (kit.guest.get("/api/try/grandma").json["proof"], kit.guest.get("/demo/safety-proof.log").status_code)
    assert look() == (None, 404); f.write_text('{"passed": false}'); assert look() == (None, 404); f.write_text('{"passed": true, "at": "2026-12-29"}'); assert look()[0]["passed"] and look()[1] == 200


def test_the_readme_table_is_the_saved_results():
    sys.path.insert(0, str(ROOT / "scripts"))
    import accuracy
    assert accuracy.table() in (ROOT / "README.md").read_text(encoding="utf-8")


# ---- one more try when the rules reject an answer ----------------------------------------------------------------

def back_of(kit, n, answer, second, **more):
    """The owner's photo with a name on its back, dated by a stand-in that says `answer` and then `second`."""
    import io
    from shoebox.imaging import to_jpeg
    base = {"caption": "A girl", "clues": ["Her dress"], "back_text": "Almaz at home", **more}
    kit.ai.answer, kit.ai.second = ({**base, "year_from": a, "year_to": b} for a, b in (answer, second)); kit.ai.calls.clear()
    s = kit.scan(kit.owner, n, back=to_jpeg(on_table(fake_print(seed=9))[0])).json; return kit.post(kit.owner, f"/api/scan/{s['id']}/date", ai=True).json


def test_a_rejected_answer_gets_one_more_try_and_only_hears_the_side(kit):
    kit.post(kit.owner, "/api/facts", kind="birth", who="Almaz", year=1951); kit.db.remember_people(["Almaz"])
    g = back_of(kit, 1, (1940, 1945), (1955, 1960)); one, two = kit.ai.calls
    assert (g["from"], g["to"]) == (1955, 1960) and [x["kind"] for x in g["check"]["lines"]] == ["ok"]
    assert two["context"]["hint"] == {"from": 1940, "to": 1945, "side": "early"} and "You answered 1940 to 1945 for this print before. That is too early." in two["prompt"]
    new = two["prompt"].replace(one["prompt"], ""); assert "1951" not in one["prompt"] + two["prompt"] and "born" not in new and "Almaz" not in new      # never the year, nor whose it is
    assert [s["did"] for s in g["steps"]][-2:] == ["Said 1940 to 1945, and the fixed rules said too early", "Tried once more, and the rules agreed"] and kit.db.used("ai-owner", "") == 2
    kit.post(kit.owner, "/api/facts", kind="wedding", who="Almaz and Abebe", year=1972)
    g = back_of(kit, 2, (1980, 1984), (1970, 1974), caption="The bride"); assert g["from"] == 1970 and "That is too late." in kit.ai.calls[1]["prompt"] and "1972" not in kit.ai.calls[1]["prompt"]


def test_there_is_only_one_more_try_and_the_first_answer_stays(kit, monkeypatch):
    kit.post(kit.owner, "/api/facts", kind="birth", who="Almaz", year=1951); kit.db.remember_people(["Almaz"])
    g = back_of(kit, 1, (1940, 1945), (1946, 1948)); assert (g["from"], len(kit.ai.calls)) == (1940, 2) and "still didn't agree" in g["steps"][-1]["did"] and g["check"]["lines"][0]["kind"] == "clash"
    ask = kit.ai.ask
    def once(front, back, context, **k):
        if context.get("hint"): raise ServiceError("Gemini did not answer")
        return ask(front, back, context, **k)
    with monkeypatch.context() as m: m.setattr(kit.ai, "ask", once); g = back_of(kit, 2, (1940, 1945), (1955, 1960)); assert g["from"] == 1940 and g["note"] is None
    kit.cfg.owner_ai_per_day = kit.db.used("ai-owner", "") + 1; g = back_of(kit, 3, (1940, 1945), (1955, 1960)); assert g["from"] == 1940 and len(kit.ai.calls) == 1      # the second request counts too
    g = back_of(kit, 4, (1960, 1965), (1, 2)); assert len(kit.ai.calls) <= 1                                 # nothing to correct, so nothing more is asked
    assert rules.rejected({"lines": [{"kind": "clash", "side": "early"}, {"kind": "clash", "side": "late"}]}) is None
