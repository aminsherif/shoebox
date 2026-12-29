"""Find photos like this one: the real Pinecone code against a pretend gateway, and the pages with the stand-in."""
import json
import re
import subprocess
import sys

import pytest
from test_app import H, Kit, kit  # noqa: F401  (kit is a fixture)
from test_box import fork_of
from test_gateway import Fake
from test_web import code, pair  # noqa: F401

from shoebox import gateway, rebuild, similar
from shoebox.config import ROOT
from shoebox.gateway import ServiceError


class FakePinecone(Fake):
    """The connector's gateway: only names of indexes in the path, and no address of an index anywhere."""
    def __init__(self): super().__init__(); self.there = False; self.wait = 0; self.no = {}; self.spaces = {}
    def reply(self, m, path, b):
        if (m, path) in self.no: return self.no[m, path], {"error": "no"}
        if (m, path) == ("GET", "/indexes/shoebox-photos"):
            if not self.there: return 404, {}
            self.wait -= 1; return 200, {"name": "shoebox-photos", "host": "x.svc.pinecone.io", "status": {"ready": self.wait < 0}}
        if (m, path) == ("POST", "/indexes/create-for-model"):
            if self.there: return 409, {}
            self.there = True; return 201, {}
        if m == "POST" and (r := re.fullmatch(r"/indexes/shoebox-photos/records/namespaces/(\w+)/(upsert|search)", path)) and self.there:
            if r[2] == "upsert": rows = [json.loads(x) for x in b.decode().splitlines()]; assert len(rows) <= 96; self.spaces.setdefault(r[1], {}).update({x["_id"]: x for x in rows}); return 201, b""
            if r[1] not in self.spaces: return 404, {}
            n = json.loads(b)["query"]["top_k"]; return 200, {"result": {"hits": [{"_id": "not-ours", "_score": 1.0, "fields": {"title": "<script>"}}] + [{"_id": i, "_score": .9 - k / 100, "fields": {}} for k, i in enumerate(self.spaces[r[1]])][:n - 1]}}
        return 403, {"error": "endpoint is not supported by the Pinecone connector"}


@pytest.fixture
def cone(kit, monkeypatch):
    f = FakePinecone(); monkeypatch.setattr(gateway, "find", lambda p: f.url if p == "pinecone" else None); monkeypatch.setattr(similar.time, "sleep", lambda s: None)
    kit.sim = kit.k["similar"]; kit.sim.client = similar.GatewayPinecone(); return f


def fill(kit): s = kit.k["similar"]; s.settle(); s.update(); s.seen = (0, False); return s


# ---- the gateway --------------------------------------------------------------------------------------------------

def test_the_index_is_made_once_and_filled(kit, cone):
    cone.wait = 2; assert kit.sim.update() == 12 and kit.sim.update() == 0                               # the second time there is nothing to do, so nothing is asked
    assert [x[1] for x in cone.seen].count("/indexes/create-for-model") == 1 and list(cone.spaces) == ["samples"]
    made = json.loads(next(b for _, p, _, b in cone.seen if p.endswith("for-model"))); assert made == {"name": "shoebox-photos", "cloud": "aws", "region": "us-east-1", "embed": {"model": "llama-text-embed-v2", "field_map": {"text": "text"}}}
    r = cone.spaces["samples"]["whinery-family"]; assert set(r) == {"_id", "text", "decade", "title", "box_path"} and r["decade"] == "1940s" and r["box_path"].startswith("Shoebox/Public samples/Finished/1940s/1940") and "1940" in r["text"]
    for _, path, h, b in cone.seen:
        h = {k.lower(): v for k, v in h.items()}; assert h["x-pinecone-api-version"] == "2025-10" and not {"api-key", "authorization"} & set(h) and "svc.pinecone" not in path      # the key isn't here
    assert next({k.lower(): v for k, v in h.items()} for _, p, h, _ in cone.seen if p.endswith("upsert"))["content-type"] == "application/x-ndjson"


def test_making_it_when_it_is_there_or_refused(kit, cone):
    cone.no["GET", "/indexes/shoebox-photos"] = 404; cone.there = True                                    # someone else is making it: 409, and it is waited for
    with pytest.raises(ServiceError, match="isn't ready"): kit.sim.client.make(wait=0)
    cone.no = {("POST", "/indexes/create-for-model"): 403}; cone.there = False
    with pytest.raises(ServiceError) as e: kit.sim.update()
    assert e.value.status == 403 and kit.guest.get("/api/state").json["search"] is False                  # so it isn't offered, and a later try starts again
    kit.sim.soon(); kit.sim.settle(); cone.no = {}; assert kit.sim.update() == 12


def test_the_answer_only_brings_ids(kit, cone):
    fill(kit); r = kit.guest.get("/api/similar/whinery-family"); assert r.status_code == 200 and "not-ours" not in r.text and "<script>" not in r.text
    hits = r.json["hits"]; assert len(hits) == 4 and "whinery-family" not in [h["id"] for h in hits] and all(h["reason"] and h["thumb"].startswith("/demo/") for h in hits) and r.json["searched"] == "samples"
    asked = json.loads(cone.seen[-1][3]); assert cone.seen[-1][1].endswith("/namespaces/samples/search") and asked["query"]["top_k"] == 5
    kit.add(kit.owner, 1); assert cone.spaces.get("family") is None or len(cone.spaces["family"]) == 1


def test_no_family_photo_was_ever_sent(kit, cone):
    fill(kit); r = kit.post(kit.owner, "/api/search", text="beach"); assert r.status_code == 200 and r.json["hits"] == [] and kit.guest.get("/api/state").json["search"] is True


@pytest.mark.parametrize("bad", [429, 401, 403])
def test_when_pinecone_fails_only_the_search_goes(kit, cone, bad):
    fill(kit); assert kit.guest.get("/api/state").json["search"] is True
    cone.no = {("POST", f"/indexes/shoebox-photos/records/namespaces/{n}/{w}"): bad for n in ("samples", "family") for w in ("search", "upsert")}
    r = kit.guest.get("/api/similar/whinery-family"); assert r.status_code == 503 and "Everything else still works" in r.json["error"] and r.json["retry"] is False      # a refusal is never asked again
    n = len(cone.seen); assert kit.guest.get("/api/state").json["search"] is False and kit.post(kit.guest, "/api/search", text="horse").status_code == 503 and len(cone.seen) == n      # it isn't asked again for a minute
    p = kit.add(kit.owner, 1); kit.sim.settle(); assert p["in_box"] and kit.guest.get("/").status_code == 200 and kit.db.one("select indexed from photos")["indexed"] is None
    cone.no = {}; assert kit.sim.update() == 1 and list(cone.spaces["family"]) == [p["id"]]                # and it makes up for it later


def test_an_answer_that_makes_no_sense(kit, cone, monkeypatch):
    fill(kit); real = cone.reply
    for odd in (b"<html>", [], {"result": None}, {"result": {"hits": [{"_id": "whinery-family"}]}}):
        kit.sim.down = 0; monkeypatch.setattr(cone, "reply", lambda m, p, b, o=odd: (200, o) if p.endswith("search") else real(m, p, b)); assert kit.guest.get("/api/similar/whinery-family").status_code == 503


def test_without_the_connector(kit, monkeypatch):
    kit.k["similar"].client = similar.GatewayPinecone(); monkeypatch.setattr(gateway, "find", lambda p: None); s = kit.k["similar"]
    assert s.update() is None and kit.guest.get("/api/state").json["search"] is False and kit.guest.get("/api/similar/whinery-family").status_code == 503
    assert "Pinecone" not in kit.guest.get("/api/state").json["sprite"]["connected"]


# ---- who may search what ------------------------------------------------------------------------------------------

def test_the_family_and_visitors_are_kept_apart(kit):
    mine = kit.add(kit.owner, 1, "1974", caption="Wedding at the beach", people=["Almaz"]); two = kit.add(kit.owner, 2, "1975", caption="The beach again", people=["Almaz"]); theirs = kit.add(kit.guest, 3, caption="A visitor's beach")
    s = fill(kit); index = json.loads(s.client.file.read_text()); assert set(index) == {"samples", "family"} and set(index["family"]) == {mine["id"], two["id"]} and "visitor's" not in json.dumps(index)
    assert not {mine["id"], two["id"]} & set(index["samples"]) and index["family"][mine["id"]]["box_path"].startswith("Shoebox/Finished/1970s/1974")
    r = kit.owner.get(f"/api/similar/{mine['id']}").json; assert [h["id"] for h in r["hits"]] == [two["id"]] and r["hits"][0]["reason"] == "Almaz is in both photos. Both are by the water."
    r = kit.post(kit.owner, "/api/search", text="wedding at the beach in the 70s").json; assert r["hits"][0]["id"] == mine["id"] and r["hits"][0]["reason"] == "It shows a wedding and a day by the water, and it is from the 1970s."
    n = len(s.client.log); r = kit.post(kit.guest, "/api/search", text="Almaz wedding beach").json
    assert all(x[1] == "samples" for x in s.client.log[n:]) and mine["id"] not in json.dumps(r) and "Almaz" not in json.dumps(r)
    assert kit.guest.get(f"/api/similar/{mine['id']}").status_code == 404 and kit.guest.get(f"/api/similar/{theirs['id']}").status_code == 404 and kit.guest.get("/api/similar/nothing").status_code == 404
    assert kit.guest.get("/api/state").json["sprite"]["connected"][-1] == "Pinecone"


def test_family_years_stay_here(kit):
    kit.post(kit.owner, "/api/facts", kind="birth", who="Almaz", year=1931); kit.add(kit.owner, 1, "1974", people=["Almaz"]); s = fill(kit); assert "1931" not in json.dumps(json.loads(s.client.file.read_text())["family"])


def test_a_correction_is_sent_again_and_an_undone_photo_is_not_shown(kit):
    a = kit.add(kit.owner, 1, "1974", caption="Beach day"); kit.post(kit.owner, "/api/session/end"); b = kit.add(kit.owner, 2, "1975", caption="Beach night"); s = fill(kit)
    kit.post(kit.owner, f"/api/photo/{b['id']}/edit", date_from="1981", caption="Beach night", people=[]); s.settle(); assert json.loads(s.client.file.read_text())["family"][b["id"]]["decade"] == "1980s"
    kit.rewind(); s = fill(kit); assert b["id"] in json.loads(s.client.file.read_text())["family"]                            # its description is still in the index
    r = kit.post(kit.owner, "/api/search", text="beach").json; assert [h["id"] for h in r["hits"]] == [a["id"]]


def test_a_daily_limit(tmp_path):
    k = Kit(tmp_path, guest_searches_per_visitor=2); fill(k); assert [k.post(k.guest, "/api/search", text="horse").status_code for _ in range(3)] == [200, 200, 429] and k.post(k.guest, "/api/search", text=" ").status_code == 400
    n = len(k.k["similar"].client.log); k.post(k.owner, "/api/search", text="x" * 5000); assert len(k.k["similar"].client.log[n][2]) <= 200


def test_grandmas_copy_has_no_search(kit, tmp_path, monkeypatch):
    kit.add(kit.owner); fill(kit); box = fork_of(kit, tmp_path, monkeypatch); url = kit.post(kit.owner, "/api/review/create").json["url"]; c, T = box["c"], {**H, "X-Review-Token": url.rsplit("/", 1)[1]}
    assert c.get("/api/similar/whinery-family", headers=T).status_code == 404 and c.post("/api/search", json={"text": "horse"}, headers=T).status_code == 404
    p = c.get("/api/review/photos", headers=T).json["photos"][0]["id"]; assert c.get(f"/api/similar/{p}", headers=T).status_code == 404


# ---- words, the page and the rest ---------------------------------------------------------------------------------

def test_decades_and_reasons():
    assert similar.decades("the beach in the 70s") == similar.decades("1970s") == similar.decades("in 1973") == {"1970s"} and similar.decades("5 dogs, 12 cats, 3000") == set() and similar.decades("1890s or 2004") == {"1890s", "2000s"}
    p = lambda **k: {"people": [], "caption": "", "decade": "1940s", "said": "", **k}
    assert similar.reason(p(said="Two horses"), p(said="A horse", decade="1950s")) == "Both have a horse in them." and similar.reason(p(), p(decade="1950s")) == "Close in meaning, though it’s from the 1950s." and similar.why("a car", p(said="cat")) == "Close in meaning, from the 1940s."
    assert similar.reason(p(caption="At home in Pie Town, New Mexico"), p(caption="Children singing, Pie Town, New Mexico")) == "Both were taken in Pie Town, New Mexico, and are from the 1940s." and similar.why("old radio, 1940s", p(said="A crystal radio")) == "Its description says “radio”, and it is from the 1940s."
    assert similar.reason(p(caption="Almaz smiling"), p(caption="Almaz again", decade="1950s")).startswith("Close in meaning") and similar.themes("811 Madison Street, Seattle") == []      # a name isn't a place, and an address isn't a street scene


def test_the_page(kit):
    page = kit.guest.get("/").text; js = (ROOT / "shoebox/static/app.js").read_text()
    assert '<a href="#similar" id="step-similar" data-say=' in page and '>5. Search with Pinecone</a>' in page and '<section id="similar"><div' in page and "Find photos like this'" in js
    p = json.loads((ROOT / "demo/safety-proof.json").read_text()); t = kit.guest.get("/try/grandma").text; assert "{{" not in t and ("Not tested yet" in t) is ("pinecone" not in p)


def test_through_the_front_door(pair):
    for _ in range(40):
        if pair.own.go("/api/state")["search"]: break
        similar.time.sleep(.5)
    assert pair.front.go("/api/state")["search"] is True and len(pair.front.go("/api/similar/whinery-family")["hits"]) == 4 and pair.front.go("/api/search", {"text": "horse"})["searched"] == "samples"
    assert code(pair.front, "/api/similar/" + "0" * 16) == 404


def test_the_command_and_the_rebuild(kit, monkeypatch, capsys):
    kit.add(kit.owner, 1, caption="Beach"); kit.k["similar"].settle(); monkeypatch.setenv("SHOEBOX_DATA", str(kit.cfg.data)); monkeypatch.setenv("SHOEBOX_BACKEND", "local")
    kit.k["similar"].client.file.unlink(); r = subprocess.run([sys.executable, "-m", "shoebox", "index"], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "13 photos were sent" in r.stdout and "4 photos found" in r.stdout, r.stdout + r.stderr
    monkeypatch.setattr(rebuild.config, "load", lambda: kit.cfg); monkeypatch.setattr(rebuild.sh, "make", lambda *a: type("X", (), {"box": kit.box})())
    log = kit.k["similar"].client.file; log.unlink(); rebuild.run(["--from-box", "--check"]); assert not log.exists()                # a check sends nothing
    kit.db.run("delete from photos"); assert rebuild.run(["--from-box"]) == 0; assert "1 descriptions were sent" in capsys.readouterr().out and len(json.loads(log.read_text())["family"]) == 1
