"""Which archive is used, what is remembered about each file, and the move from Tigris to Box."""
import html
import json
import time
import urllib.parse

import pytest
from test_app import Kit
from test_gateway import Fake, FakeBox

from shoebox import box as bx
from shoebox import config, gateway, server, shelf
from shoebox.gateway import ServiceError


class Both(Kit):
    """Box is out of reach at first, and Tigris is there."""
    def __init__(self, tmp, **over): self.tigris = shelf.LocalTigris(tmp / "tigris"); self.first = True; super().__init__(tmp, **over)
    def boot(self):
        if self.first: self.box.broken = True; self.first = False
        create = server.create; server.create = lambda c, b, a, m: create(c, b, a, m, self.tigris)
        try: super().boot()
        finally: server.create = create
        self.shelf = self.k["archive"].box; return self
    def keys(self): return sorted(p.relative_to(self.tigris.root / "Shoebox").as_posix() for p in self.tigris.root.rglob("*") if p.is_file())
    def connect_box(self): self.box.broken = False; self.shelf.current()
    def copy(self):
        assert self.post(self.owner, "/api/archive/copy").status_code == 202
        for _ in range(100):
            a = self.owner.get("/api/archive").json
            if not a["running"]: return a
            time.sleep(.05)
        raise AssertionError("still copying")


@pytest.fixture
def kit(tmp_path): return Both(tmp_path)


def test_tigris_takes_over_when_box_is_not_there(kit):
    p = kit.add(kit.owner); assert p["in_box"] and p["archive"] == "Tigris" and p["box"] == "filed" and p["box_link"] is None and not kit.files()
    k = kit.keys(); assert len(k) == 2 and k[0].startswith("Finished/1980s/1984") and k[1].startswith("Raw captures/") and "_raw_" in k[1]
    assert "list" not in kit.tigris.log and kit.tigris.log.count("put") == 2
    s = kit.owner.get("/api/state").json; assert s["archive"]["name"] == "Tigris" and s["archive"]["calls"] == 2 and s["archive"]["to_copy"] == 0
    assert kit.guest.get("/api/state").json["archive"] == {"name": "Tigris"} and kit.guest.get("/api/archive").status_code == 403 and kit.guest.post("/api/archive/copy", headers={"X-Shoebox": "1"}).status_code == 403


def test_box_wins_when_both_are_there(kit):
    kit.connect_box(); p = kit.add(kit.owner); assert p["archive"] == "Box" and not kit.tigris.log and len(kit.files()) == 2


def test_nothing_connected_waits(kit):
    kit.tigris.broken = True; kit.shelf.current()
    p = kit.add(kit.owner); assert p["box"] == "waiting" and p["archive"] is None and kit.owner.get("/api/state").json["archive"]["name"] is None
    kit.tigris.broken = False; assert kit.post(kit.owner, "/api/archive/retry").json["waiting"] == 0 and len(kit.keys()) == 2


def test_box_not_answering_does_not_scatter_files(kit, monkeypatch):
    kit.connect_box(); monkeypatch.setattr(kit.box, "ready", lambda: True); kit.box.broken = True
    assert kit.add(kit.owner)["box"] == "waiting" and not kit.tigris.log


def test_everything_moves_to_box_later(kit):
    a = kit.add(kit.owner, 1); b = kit.add(kit.owner, 2, date="1975")
    assert kit.post(kit.owner, f"/api/photo/{a['id']}/edit", date_from="1962", caption="Before the wedding", people=[]).status_code == 200      # leaves an older finished copy behind
    g = kit.add(kit.guest, 3); kit.post(kit.owner, "/api/album")
    for _ in range(100):
        if kit.owner.get("/api/state").json["album"]["state"] == "ready": break
        time.sleep(.05)
    assert kit.owner.get("/api/state").json["album"]["archive"] == "Tigris"
    had = kit.keys(); raw = {k.rsplit("/", 1)[-1]: (kit.tigris.root / "Shoebox" / k).read_bytes() for k in had}
    kit.connect_box(); s = kit.owner.get("/api/state").json["archive"]; assert s["name"] == "Box" and s["to_copy"] == len(had)
    assert kit.copy()["to_copy"] == 0 and kit.keys() == had                                            # and Tigris keeps its own
    got = kit.files(); assert {k.rsplit("/", 1)[-1]: (kit.box.root / "Shoebox" / k).read_bytes() for k in got} == raw
    assert sorted(x for x in had if not x.startswith("Finished/1980s")) == sorted(x for x in got if not x.startswith("Earlier copies")) and sum(x.startswith("Earlier copies") for x in got) == 1
    rows = kit.db.all("select box_raw, box_finished from photos"); assert all(v.startswith("box:") for r in rows for v in r.values() if v) and sum(bool(r["box_finished"]) for r in rows) == 2 and len(rows) == 3      # the third is a visitor's
    n = len(got); assert kit.copy()["to_copy"] == 0 and len(kit.files()) == n                           # doing it again changes nothing
    assert kit.add(kit.owner, 4)["archive"] == "Box" and kit.keys() == had


def test_a_move_that_stops_half_way_goes_on_later(kit, monkeypatch):
    for n in (1, 2, 3): kit.add(kit.owner, n)
    kit.connect_box(); up = kit.box.upload; n = []
    def flaky(f, name, data, kind="image/jpeg", taken=None):
        n.append(name)
        if len(n) == 2: up(f, name, data, kind); raise ServiceError("no answer")                       # Box took it, but the answer got lost
        if 3 <= len(n) <= 4: raise ServiceError("no answer")
        return up(f, name, data, kind)
    monkeypatch.setattr(kit.box, "upload", flaky)
    a = kit.copy(); assert a["to_copy"] == 5 and a["failed"] == 3
    mixed = {v.split(":")[0] for r in kit.db.all("select box_raw, box_finished from photos") for v in r.values()}; assert mixed == {"box", "tigris"}
    assert kit.copy()["to_copy"] == 0 and len(kit.files()) == 6


def test_a_damaged_copy_is_not_passed_on(kit):
    kit.add(kit.owner); f = next((kit.tigris.root / "Shoebox/Finished").rglob("*.jpg")); f.write_bytes(b"short"); kit.connect_box()
    a = kit.copy(); assert a["to_copy"] == 1 and a["failed"] == 1 and len(kit.files()) == 1


def test_undo_with_tigris(kit):
    kit.add(kit.owner, 1); kit.post(kit.owner, "/api/session/end"); kit.add(kit.owner, 2, date="1975"); before = kit.shelf.used()["calls"]
    t = kit.rewind(); r = kit.post(kit.owner, "/api/undo/finish", ticket=t["ticket"]).json
    assert r["in_tigris"] == 1 and len(kit.owner.get("/api/state").json["family"]) == 1
    assert kit.shelf.used()["calls"] >= before and any(k.startswith("Undo history/undo_") for k in kit.keys())      # the month's count doesn't rewind
    assert kit.db.get("relist") is True and "list" not in kit.tigris.log
    kit.connect_box(); assert kit.owner.get("/api/state").json["archive"]["check"] is True
    assert kit.copy()["to_copy"] == 0 and kit.tigris.log.count("list") == 1 and len(kit.files()) == len(kit.keys()) == 5      # also what the catalog had forgotten
    assert [f for f in kit.files() if f.startswith("Earlier copies/1975")] and kit.owner.get("/api/state").json["archive"]["check"] is False


def test_visitors_photos_go_to_neither_archive(kit):
    kit.add(kit.guest, 1); assert not kit.keys() and not kit.files()
    kit.shelf.upload(["Guest scans"], "old.jpg", b"from before"); kit.add(kit.owner, 2); kit.connect_box(); kit.add(kit.guest, 3)
    assert kit.owner.get("/api/archive").json["to_copy"] == 2 and kit.copy()["to_copy"] == 0 and len(kit.keys()) == 3      # nor does an old one move to Box later
    assert not any("Guest" in f for f in kit.files())


@pytest.mark.parametrize("over,word", [({"tigris_max_calls": 3}, "requests"), ({"tigris_max_bytes": 200_000}, "space")])
def test_it_stops_before_the_free_tier_ends(tmp_path, over, word):
    kit = Both(tmp_path, **over); done = [kit.add(kit.owner, n)["box"] for n in (1, 2, 3)]
    a = kit.owner.get("/api/archive").json; assert done[-1] == "waiting" and a["calls"] <= kit.cfg.tigris_max_calls and kit.shelf.used()["bytes"] <= kit.cfg.tigris_max_bytes
    if word == "requests": assert a["full"] == word and a["calls"] == 3
    kit.connect_box(); assert kit.post(kit.owner, "/api/archive/retry").json["waiting"] == 0             # Box takes over from there
    kit.copy(); assert len(kit.files()) == 6


def test_downloads(kit):
    p = kit.add(kit.owner); d = kit.owner.get(f"/photo/{p['id']}/download"); assert d.status_code == 200 and "attachment" in d.headers["Content-Disposition"] and d.data[:2] == b"\xff\xd8"
    assert kit.guest.get(f"/photo/{p['id']}/download").status_code == 404
    kit.post(kit.owner, "/api/album")
    for _ in range(100):
        if kit.owner.get("/api/state").json["album"]["state"] == "ready": break
        time.sleep(.05)
    assert kit.owner.get("/album.pdf").data[:4] == b"%PDF" and kit.guest.get("/album.pdf").status_code == 403
    kit.db.close(); kit.boot(); assert kit.owner.get("/api/state").json["album"]["state"] == "ready"    # still offered after a restart


# ---- the real Tigris code, against a pretend gateway ----------------------------------------------------------------

class FakeTigris(Fake):
    def __init__(self): super().__init__(); self.objects = {}; self.big = 2; self.said = None
    def reply(self, m, path, b):
        u = urllib.parse.urlsplit(path); key = urllib.parse.unquote(u.path.removeprefix("/fam-box/"))
        if self.said: return self.said
        if m == "PUT": self.objects[key] = b; return 200, {}
        if u.query:
            q = dict(urllib.parse.parse_qsl(u.query)); ks = sorted(k for k in self.objects if k.startswith(q["prefix"])); i = int(q.get("continuation-token", 0)); more = i + self.big < len(ks)
            return 200, '<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><IsTruncated>%s</IsTruncated>%s%s</ListBucketResult>' % (str(more).lower(), "".join(f"<Contents><Key>{html.escape(k)}</Key><Size>{len(self.objects[k])}</Size></Contents>" for k in ks[i:i + self.big]), f"<NextContinuationToken>{i + self.big}</NextContinuationToken>" if more else "")
        return (200, self.objects[key]) if key in self.objects else (404, "<Error><Code>NoSuchKey</Code></Error>")


@pytest.fixture
def gw(monkeypatch, tmp_path):
    f = FakeTigris(); f.box = FakeBox(); f.on = {"tigris": f.url}; monkeypatch.setattr(gateway, "find", lambda p: f.on.get(p)); monkeypatch.setattr(gateway, "example", lambda p: "curl example")
    from shoebox.db import Db
    f.shelf = shelf.Shelf(config.Config(data=tmp_path, tigris_bucket="fam-box"), Db(tmp_path / "x.db"), bx.GatewayBox(), shelf.GatewayTigris("fam-box")); return f


def test_real_tigris_calls(gw):
    ref = gw.shelf.upload(["Finished", "1980s"], "1984_ሰላም & co_x.jpg", b"\xff\xd8bytes")
    m, path, h, b = gw.seen[-1]; assert m == "PUT" and path.isascii() and path.startswith("/fam-box/Shoebox/Finished/1980s/1984_%E1%88%B0") and h["Content-Type"] == "image/jpeg" and b == b"\xff\xd8bytes"
    assert ref == "tigris:Shoebox/Finished/1980s/1984_ሰላም & co_x.jpg" and gw.shelf.tigris.get(shelf.split(ref)[1]) == b
    assert gw.shelf.upload(["Finished", "1980s"], "1984_ሰላም & co_x.jpg", b"\xff\xd8bytes") == ref and sum(s[0] == "PUT" for s in gw.seen) == 1
    for n in "abcd": gw.shelf.upload(["Raw captures"], n, b"1")
    gw.shelf.db.run("delete from stored"); assert gw.shelf.relist() and gw.shelf.db.one("select count(*) n from stored")["n"] == 5      # three pages
    assert not any("Authorization" in h or m in ("DELETE", "POST") for m, _, h, _ in gw.seen)
    assert gw.shelf.link(ref) is None


def test_real_move_to_box(gw):
    gw.shelf.upload(["Albums"], "a.pdf", b"%PDF", "application/pdf"); gw.on["box"] = gw.box.url
    assert gw.shelf.copy_to_box() == 0 and gw.box.named("a.pdf") and gw.shelf.db.one("select ref from stored where archive='box'")["ref"] == "box:f1" and gw.shelf.link("box:f1") == "https://app.box.com/file/f1"


def test_box_already_has_the_file(monkeypatch):
    import hashlib
    data = b"same"; said = lambda sha: ServiceError("HTTP 409", 409, json.dumps({"context_info": {"conflicts": {"id": "9", "sha1": sha}}}).encode())
    assert bx.GatewayBox._same(said(hashlib.sha1(data).hexdigest()), data) == "9"
    with pytest.raises(ServiceError): bx.GatewayBox._same(said("0" * 40), data)


def test_a_copy_of_the_sprite_has_no_archive(gw):
    gw.on.clear(); assert gw.shelf.current() is None
    with pytest.raises(ServiceError, match="no archive"): gw.shelf.upload(["Raw captures"], "x", b"1")
    with pytest.raises(ServiceError, match="no access"): gw.shelf.tigris.get("Shoebox/x")
    assert not gw.seen


def test_report(gw):
    cfg = gw.shelf.cfg; ok, said = shelf.report(cfg); assert ok and "will use Tigris" in said and [s[0] for s in gw.seen] == ["GET"]
    gw.said = (404, "<Error><Code>NoSuchBucket</Code></Error>"); ok, said = shelf.report(cfg); assert not ok and "no bucket with that name" in said and "curl example" in said
    gw.said = (403, "<Error><Code>AccessDenied</Code></Error>"); assert "may not open this bucket" in shelf.report(cfg)[1]
    cfg.tigris_bucket = ""; assert "SHOEBOX_BUCKET" in shelf.report(cfg)[1]
    gw.on["box"] = gw.box.url; assert shelf.report(cfg) == (True, "Box is connected, so Shoebox will use Box")
    gw.on.clear(); assert "neither" in shelf.report(cfg)[1]
