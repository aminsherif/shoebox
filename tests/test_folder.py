"""Date the whole folder: one checkpoint, drafts only, and one yes."""
import json
import time

import pytest
from test_app import Kit, kit  # noqa: F401  (kit is a fixture)
from test_box import drop, jpeg, top
from test_gateway import Fake, FakeBox, answer

from shoebox import box, dating, folder, gateway, imaging
from shoebox.dating import UNREADABLE
from shoebox.gateway import ServiceError

NARROW = {"year_from": 1976, "year_to": 1984, "caption": "A day out", "clues": ["The car"]}


def wait(kit):
    for _ in range(400):
        if not kit.k["folder"].running: return kit.owner.get("/api/folder").json
        time.sleep(.05)
    raise AssertionError("the folder run never ended")


def go(kit, what="start", **b):
    r = kit.post(kit.owner, f"/api/folder/{what}", **({"ai": True} if what == "start" else {}), **b); assert r.status_code == 202, r.json
    return wait(kit)


def states(f): return [i["state"] for i in f["items"]]
def filed(kit): return [f for f in kit.files() if not f.startswith("To date/")]
def waiting(kit): return kit.post(kit.owner, "/api/to-date").json["waiting"]
def points(kit): return sorted(p.name for p in kit.machine.points.iterdir()) if kit.machine.points.exists() else []


def answers(kit, monkeypatch, *each):
    """Gemini's answer for each photo in turn. An exception is raised instead."""
    left, ask = list(each), kit.ai.ask
    def one(*a, **k):
        x = left.pop(0)
        if isinstance(x, Exception): kit.ai.calls.append({}); raise x
        kit.ai.answer = x; return ask(*a, **k)
    monkeypatch.setattr(kit.ai, "ask", one)


def test_nothing_is_filed_before_accept_all_and_undo_makes_them_wait(kit):
    kit.ai.answer = NARROW; put = [drop(kit, f"{n}.jpg", jpeg(n)) for n in (1, 2, 3)]; was = [(p.read_bytes(), p.stat().st_mtime_ns) for p in put]; n = len(points(kit))
    f = go(kit); assert states(f) == ["ready"] * 3 and (f["state"], f["held"], f["can_accept"], f["running"]) == ("done", 3, 3, False)
    assert len(points(kit)) == n + 1 and len(kit.ai.calls) == 3                                          # one checkpoint, one run of the agent for each
    i = f["items"][0]; assert (i["when"], i["why"]) == ("between 1976 and 1984", "The car") and kit.owner.get(i["thumb"]).status_code == 200
    assert filed(kit) == [] and kit.owner.get("/api/state").json["family"] == [] and waiting(kit) == 3
    f = go(kit, "accept"); s = kit.owner.get("/api/state").json
    assert states(f) == ["saved"] * 3 and len(s["family"]) == 3 and all(p["in_box"] for p in s["family"]) and len(filed(kit)) == 6 and waiting(kit) == 0
    assert s["batch"]["changes"] == 3 and s["batch"]["id"] == f["session"] and len(points(kit)) == n + 1 and [(p.read_bytes(), p.stat().st_mtime_ns) for p in put] == was
    copies = filed(kit); kit.rewind(); s = kit.owner.get("/api/state").json
    assert s["family"] == [] and s["folder"] is None and waiting(kit) == 3 and [(p.read_bytes(), p.stat().st_mtime_ns) for p in put] == was
    assert set(copies) <= set(filed(kit))                                                                 # Box doesn't rewind


def test_one_undo_even_after_the_batch_was_closed(kit):
    drop(kit, "a.jpg", jpeg(1)); kit.add(kit.owner, 5); f = go(kit); kit.post(kit.owner, "/api/session/end"); assert go(kit, "accept")["session"] == f["session"]
    kit.rewind(); assert waiting(kit) == 1 and len(kit.owner.get("/api/state").json["family"]) == 1       # the photo before the run is not part of it


def test_the_owner_agrees_once_and_only_the_owner(kit):
    drop(kit, "a.jpg", jpeg(1))
    for ai in (None, False, 1, "yes"): assert kit.post(kit.owner, "/api/folder/start", ai=ai).status_code == 400
    for w in ("start", "accept", "put-back"): assert kit.post(kit.guest, f"/api/folder/{w}", ai=True).status_code == 403
    assert kit.guest.get("/api/folder").status_code == 403 and "folder" not in kit.guest.get("/api/state").json and not kit.ai.calls
    assert kit.post(kit.owner, "/api/folder/accept").status_code == 409 and kit.post(kit.owner, "/api/folder/other").status_code == 404
    (top(kit) / "To date/a.jpg").unlink(); assert "waiting" in kit.post(kit.owner, "/api/folder/start", ai=True).json["error"] and not kit.k["folder"].running


def test_at_most_ten(kit, monkeypatch):
    for n in range(12): drop(kit, f"{n:02}.jpg", jpeg(n + 1))
    drop(kit, "x.HEIC", b"x"); f = go(kit); assert len(f["items"]) == 10 and "x.HEIC" not in [i["name"] for i in f["items"]]
    assert "answer these first" in kit.post(kit.owner, "/api/folder/start", ai=True).json["error"]
    go(kit, "accept"); assert waiting(kit) == 2 and len(go(kit)["items"]) == 2


@pytest.mark.parametrize("ours", [False, True])
def test_a_limit_halfway(kit, monkeypatch, ours):
    for n in (1, 2, 3, 4): drop(kit, f"{n}.jpg", jpeg(n))
    if ours: kit.cfg.owner_ai_per_day = 2; kit.ai.answer = NARROW
    else: answers(kit, monkeypatch, NARROW, NARROW, ServiceError("Gemini's free allowance is used up for now", 429), NARROW, NARROW)
    f = go(kit); assert states(f) == ["ready", "ready", "waiting", "waiting"] and f["state"] == "stopped" and "limit is reached" in f["note"] if ours else "allowance is used up" in f["note"]
    assert "rest are still waiting" in f["note"] and len(kit.ai.calls) == (2 if ours else 3) and filed(kit) == []
    assert kit.db.one("select count(*) n from photos")["n"] == 2 and all("rough" not in str(i) for i in f["items"])      # no half-dated draft, and no rough guess passed off as an answer
    kit.cfg.owner_ai_per_day = 200; g = go(kit); assert states(g) == ["ready"] * 4 and g["session"] == f["session"] and g["note"] == ""      # carrying on is the same batch
    go(kit, "accept"); kit.rewind(); assert waiting(kit) == 4


def test_unsure_corners_wait_for_the_owner_and_gemini_is_not_asked(kit, monkeypatch):
    drop(kit, "a.jpg", jpeg(1)); drop(kit, "b.jpg", jpeg(2)); find, seen = imaging.find_print, []
    def unsure(img): seen.append(1); r = find(img); return r if len(seen) > 1 else type(r)(r.corners, .1)
    monkeypatch.setattr(imaging, "find_print", unsure); f = go(kit)
    assert states(f) == ["corners", "ready"] and len(kit.ai.calls) == 1 and f["can_accept"] == 1 and len(f["items"][0]["corners"]) == 4 and "when" not in f["items"][0]
    f = go(kit, "accept"); assert states(f) == ["corners", "saved"] and len(kit.owner.get("/api/state").json["family"]) == 1
    i = f["items"][0]; kit.post(kit.owner, f"/api/scan/{i['id']}/crop", corners=i["corners"]); assert kit.post(kit.owner, f"/api/scan/{i['id']}/save", date_from="1984", caption="", people=[]).status_code == 200
    f = kit.owner.get("/api/folder").json; assert states(f) == ["saved", "saved"] and f["held"] == 0 and waiting(kit) == 0


def test_grandma_is_asked_when_the_range_is_wide_or_breaks_a_rule(kit, monkeypatch):
    for n in (1, 2, 3): drop(kit, f"{n}.jpg", jpeg(n))
    answers(kit, monkeypatch, {**NARROW, "year_from": 1950, "question": "Whose car?"}, *[{**NARROW, "year_from": 1930, "year_to": 1936}] * 2, NARROW); f = go(kit)      # the second photo's answer breaks a rule twice
    a, b, c = f["items"]; assert (a["state"], a["question"], a["clash"], c["state"]) == ("ask", "Whose car?", False, "ready") and (b["state"], b["clash"]) == ("ask", True) and "colour print" in b["why"]
    f = go(kit, "accept"); assert states(f) == ["saved", "ask", "saved"]                                   # a date that breaks a rule is never filed by the lot


def test_the_owner_changes_a_date_in_the_list(kit, monkeypatch):
    for n in (1, 2): drop(kit, f"{n}.jpg", jpeg(n))
    answers(kit, monkeypatch, *[{**NARROW, "year_from": 1930, "year_to": 1936}] * 2, NARROW); f = go(kit); bad = next(i for i in f["items"] if i["clash"]); n = len(kit.ai.calls)
    edit = lambda who=None, **b: kit.post(who or kit.owner, "/api/folder/edit", **{"box_id": bad["box_id"], "date_from": "1975-06", "date_to": "", "caption": "At the lake", **b})
    assert edit(kit.guest).status_code == 403 and edit(date_from="soon").status_code == 400 and edit(box_id="9").status_code == 404 and filed(kit) == []
    f = edit().json; i = next(i for i in f["items"] if i["box_id"] == bad["box_id"]); assert (i["state"], i["clash"], i["when"], i["caption"]) == ("ready", False, "June 1975", "At the lake") and "You set this date" in i["why"] and f["can_accept"] == 2 and filed(kit) == [] and len(kit.ai.calls) == n
    go(kit, "accept"); s = kit.owner.get("/api/state").json["family"]; assert {p["date_from"] for p in s} == {"1975-06", "1976"}
    assert edit().status_code == 404                                                                      # it is filed now


def test_a_moment_without_an_answer_is_waited_out(kit, monkeypatch):
    drop(kit, "a.jpg", jpeg(1)); slept, sleep = [], time.sleep; monkeypatch.setattr(folder.time, "sleep", lambda s: slept.append(s) if s >= 10 else sleep(s))
    answers(kit, monkeypatch, ServiceError("Gemini did not answer", 503), NARROW); assert states(go(kit)) == ["ready"] and slept == [10]


def test_a_restart_in_the_middle(kit):
    for n in (1, 2, 3): drop(kit, f"{n}.jpg", jpeg(n))
    f = go(kit); r = kit.db.get("folder"); lost = r["items"][1]["photo_id"]; r["state"] = "working"; r["items"][1]["state"] = "working"; kit.k["archive"].discard(r["items"][2]["photo_id"]); r["items"][2].update(state="waiting", photo_id=None)
    kit.db.set("folder", r); kit.db.close(); kit.boot(); f = kit.owner.get("/api/folder").json
    assert states(f) == ["ready", "waiting", "waiting"] and f["state"] == "stopped" and not f["running"] and "restarted" in f["note"] and not kit.db.one("select 1 from photos where id=?", lost)
    assert filed(kit) == [] and waiting(kit) == 3 and states(go(kit)) == ["ready"] * 3
    r = kit.db.get("folder"); r["state"] = "filing"; kit.db.set("folder", r); kit.db.close(); kit.boot(); assert states(go(kit, "accept")) == ["saved"] * 3


def test_one_bad_photo_does_not_stop_the_rest(kit, monkeypatch):
    drop(kit, "1.jpg", b"\xff\xd8 not a photo"); drop(kit, "2.jpg", jpeg(2)); drop(kit, "3.jpg", jpeg(3)); drop(kit, "4.jpg", jpeg(4))
    answers(kit, monkeypatch, ServiceError(UNREADABLE), NARROW, ServiceError("Gemini did not answer", 500)); f = go(kit)
    assert states(f) == ["failed", "failed", "ready", "waiting"] and f["items"][0]["why"] and "did not answer" in f["note"] and waiting(kit) == 4


def test_put_back_and_photos_done_by_hand(kit):
    drop(kit, "a.jpg", jpeg(1)); drop(kit, "b.jpg", jpeg(2)); f = go(kit); s = kit.post(kit.owner, "/api/to-date/open", id=f["items"][0]["box_id"]).json
    kit.post(kit.owner, f"/api/scan/{s['id']}/save", date_from="1984", caption="By hand", people=[]); f = go(kit, "accept")
    assert states(f) == ["saved", "saved"] and len(kit.owner.get("/api/state").json["family"]) == 2      # not filed twice
    assert kit.post(kit.owner, "/api/folder/put-back").json is None and kit.owner.get("/api/folder").json is None and len(kit.owner.get("/api/state").json["family"]) == 2
    drop(kit, "c.jpg", jpeg(3)); go(kit); kit.post(kit.owner, "/api/folder/put-back"); assert waiting(kit) == 1 and not kit.db.one("select 1 from photos where status='draft'")


def test_no_undo_or_copy_while_it_works(kit, monkeypatch):
    import threading
    hold, ask = threading.Event(), kit.ai.ask; monkeypatch.setattr(kit.ai, "ask", lambda *a, **k: (hold.wait(20), ask(*a, **k))[1]); drop(kit, "a.jpg", jpeg(1)); kit.add(kit.owner, 4)
    assert kit.post(kit.owner, "/api/folder/start", ai=True).status_code == 202
    try:
        for u in ("/api/undo", "/api/review/create", "/api/folder/start", "/api/folder/accept", "/api/folder/put-back"): r = kit.post(kit.owner, u, ai=True); assert r.status_code == 409 and "working on the folder" in r.json["error"]
        assert kit.owner.get("/api/folder").json["running"]
    finally: hold.set()
    assert states(wait(kit)) == ["ready"]


def limit(id="GenerateRequestsPerMinutePerProjectPerModel-FreeTier", wait="34s"): return json.dumps({"error": {"code": 429, "details": [{"violations": [{"quotaId": id}]}, {"retryDelay": wait}]}}).encode()


def test_only_a_limit_per_minute_is_waited_out():
    p = lambda b, s=429: dating.pause(ServiceError("x", s, b)); day = "GenerateRequestsPerDayPerProjectPerModel-FreeTier"
    assert p(limit()) == 35 and p(limit(), 503) is None and p(limit(day)) is None and p(limit(wait="3600s")) is None
    assert [p(b) for b in (b"", b"no", b"[]", b'{"error":{}}', b'{"error":{"details":[1]}}', limit(wait="soon"))] == [None] * 6


def test_a_short_pause_and_then_it_carries_on(kit, monkeypatch):
    for n in (1, 2): drop(kit, f"{n}.jpg", jpeg(n))
    slept, busy, sleep = [], ServiceError("Gemini's free allowance is used up for now", 429, limit()), time.sleep
    monkeypatch.setattr(folder.time, "sleep", lambda s: slept.append(next(i["why"] for i in kit.db.get("folder")["items"] if i["state"] == "working")) if s > 30 else sleep(s))
    answers(kit, monkeypatch, NARROW, busy, NARROW); f = go(kit); assert states(f) == ["ready"] * 2 and f["note"] == "" and len(slept) == 1 and "waiting 35 seconds" in slept[0]
    assert kit.db.one("select count(*) n from photos")["n"] == 2                                            # the same draft, not another one
    kit.post(kit.owner, "/api/folder/put-back"); answers(kit, monkeypatch, *[busy] * 9); f = go(kit); assert states(f) == ["waiting"] * 2 and len(slept) == 1 + folder.PAUSES and "used up" in f["note"]


def test_it_never_says_filed_when_box_did_not_take_it(kit):
    drop(kit, "a.jpg", jpeg(1)); go(kit); kit.box.broken = True; f = go(kit, "accept"); assert states(f) == ["saved"] and f["items"][0]["filed"] is False
    kit.box.broken = False; kit.post(kit.owner, "/api/archive/retry"); assert kit.owner.get("/api/folder").json["items"][0]["filed"] is True


def test_the_whole_run_through_the_real_connector_code(tmp_path, monkeypatch):
    """The real Box and Gemini code, against servers that answer as the connectors do."""
    b, g = FakeBox(), Fake(); call = lambda n, **a: (200, {"candidates": [{"content": {"parts": [{"functionCall": {"name": n, "args": a}}]}}]})
    done = {"year_from": 1940, "year_to": 1940, "caption": "A family", "clues": ["A calendar says 1940"]}
    queue = [call("look_closer", side="front", place="top left", why="a calendar"), call("give_answer", **done), (429, limit()), call("give_answer", **done)]; g.reply = lambda m, p, x: queue.pop(0)
    monkeypatch.setattr(gateway, "find", {"box": b.url, "gemini": g.url}.get); sleep = time.sleep; monkeypatch.setattr(folder.time, "sleep", lambda s: None if s > 30 else sleep(s))
    real = box.GatewayBox(); put = {n: jpeg(k) for k, n in enumerate(("1.jpg", "2.jpg"), 1)}
    for n, d in put.items(): real.upload(["To date"], n, d)
    kit = Kit.__new__(Kit); from shoebox import config; from shoebox.sprite import LocalSprite
    kit.cfg = config.Config(data=tmp_path / "data", local_name="shoebox-main", base_url="http://main"); kit.cfg.data.mkdir(); kit.box, kit.ai, kit.machine = real, dating.GatewayGemini("g"), LocalSprite(kit.cfg, restart=False); kit.boot()
    f = go(kit); assert states(f) == ["ready"] * 2 and f["items"][0]["why"] == "A calendar says 1940" and "ooked closer at the top left" in f["items"][0]["did"][0] and len(b.files) == 2 and not queue
    f = go(kit, "accept"); assert all(i["filed"] for i in f["items"]) and sum(x["name"].startswith("1940_") for x in b.files.values()) == 2
    n = len(b.files); kit.rewind(); assert waiting(kit) == 2 and len(b.files) == n + 1 and all(b.files[b.named(k)]["data"] == d and b.files[b.named(k)]["etag"] == 0 for k, d in put.items())      # one more: the note about the Undo
