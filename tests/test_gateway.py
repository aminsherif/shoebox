"""The real Box, Gemini and Sprite code, against small pretend servers that answer the way the docs describe."""
import base64
import hashlib
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from shoebox import box, config, dating, gateway, sprite


class Fake:
    def __init__(self):
        self.seen, self.replies = [], []
        me = self
        class S(BaseHTTPRequestHandler):
            def do(self):
                b = self.rfile.read(int(self.headers.get("Content-Length") or 0)); me.seen.append((self.command, self.path, dict(self.headers), b))
                code, out = me.reply(self.command, self.path, b); out = out if isinstance(out, bytes) else out.encode() if isinstance(out, str) else json.dumps(out).encode()
                self.send_response(code); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
            do_GET = do_POST = do_PUT = do_DELETE = do
            def log_message(self, *a): pass
        self.srv = HTTPServer(("127.0.0.1", 0), S); self.url = f"http://127.0.0.1:{self.srv.server_port}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


class FakeBox(Fake):
    """Answers as the connector did on the live Sprite: list, add, read and replace work, and everything else is refused."""
    def __init__(self): super().__init__(); self.folders = {("0", "Shoebox"): "77"}; self.files = {}; self.lost = False; self.page = 1000
    def about(self, id): f = self.files[id]; return {"type": "file", "id": id, "name": f["name"], "size": len(f["data"]), "sha1": hashlib.sha1(f["data"]).hexdigest(), "etag": str(f["etag"]), "modified_at": "2026-12-28", "parent": {"id": f["parent"]}}
    def named(self, name): return next((i for i, f in self.files.items() if f["name"] == name), None)
    def reply(self, m, path, b):
        path, _, q = path.partition("?")
        if m == "POST" and path == "/2.0/folders":
            j = json.loads(b); k = (j["parent"]["id"], j["name"])
            if k in self.folders: return 409, {"context_info": {"conflicts": [{"id": self.folders[k]}]}}
            self.folders[k] = str(100 + len(self.folders)); return 201, {"id": self.folders[k]}
        if m == "POST" and path.startswith("/upload/files/"):
            about, data = json.loads(re.search(rb'name="attributes"\r\n\r\n(.*?)\r\n--', b, re.S)[1]), re.search(rb'name="file".*?\r\n\r\n(.*)\r\n--shoebox', b, re.S)[1]
            assert b.index(b'"attributes"') < b.index(b'name="file"')
            if about.get("content_created_at", "1970") < "1970": return 400, {"code": "bad_request", "message": "Timestamp is before the Unix epoch"}      # as Box's guide says
            if path == "/upload/files/content":
                if self.lost: self.lost = False; return 404, {"code": "not_found"}
                for i, f in self.files.items():
                    if (f["name"], f["parent"]) == (about["name"], about["parent"]["id"]): return 409, {"code": "item_name_in_use", "context_info": {"conflicts": self.about(i)}}
                id = f"f{len(self.files) + 1}"; self.files[id] = {"name": about["name"], "parent": about["parent"]["id"], "data": data, "etag": 0, "made": about.get("content_created_at")}; return 201, {"entries": [self.about(id)]}
            id = path.split("/")[3]; f = self.files[id]
            if self.seen[-1][2].get("If-Match") != str(f["etag"]): return 412, {"code": "precondition_failed"}
            f.update(data=data, etag=f["etag"] + 1); return 201, {"entries": [self.about(id)]}
        if m == "GET" and path.endswith("/items"):
            id = path.split("/")[3]; n = int(dict(x.split("=") for x in q.split("&")).get("offset", 0)); got = [{"type": "folder", "id": i, "name": k[1]} for k, i in self.folders.items() if k[0] == id] + [self.about(i) for i, f in self.files.items() if f["parent"] == id]
            return (200, {"total_count": len(got), "entries": got[n:n + self.page]}) if id == "0" or id in self.folders.values() else (404, {})
        if m == "GET" and path.startswith("/2.0/files/"):
            id = path.split("/")[3]
            return (404, {}) if id not in self.files else (200, self.files[id]["data"]) if path.endswith("/content") else (200, self.about(id))
        return 403, {"error": "endpoint is not supported by the Box connector"}


@pytest.fixture
def realbox(monkeypatch):
    f = FakeBox(); monkeypatch.setattr(gateway, "find", lambda p: f.url); return f, box.GatewayBox()


def test_box(realbox):
    f, b = realbox
    assert b.upload(["Finished", "1980s"], "a/b:c.jpg", b"\xff\xd8\r\n--x\r\nbytes") == "f1"
    assert f.files["f1"]["name"] == "abc.jpg" and f.folders[("77", "Finished")] and b"\xff\xd8\r\n--x\r\nbytes" in f.seen[-1][3]
    n = len(f.seen); b.upload(["Finished", "1980s"], "d.jpg", b"x"); assert len(f.seen) == n + 1       # folder ids are remembered
    f.lost = True; b.upload(["Finished", "1980s"], "e.jpg", b"x"); assert f.named("e.jpg")             # a folder that went missing is made again
    assert b.upload(["Finished", "1980s"], "d.jpg", b"x") == f.named("d.jpg")                           # the very same file again is fine
    with pytest.raises(gateway.ServiceError) as e: b.upload(["Finished", "1980s"], "d.jpg", b"other")
    assert e.value.status == 409 and not any("Authorization" in h or m not in ("GET", "POST") for m, _, h, _ in f.seen)      # it never asks for what the connector refuses


def test_box_reads_and_replaces(realbox):
    f, b = realbox; assert b.files(["To date"]) == [] and ("77", "To date") not in f.folders            # looking makes nothing
    assert b.files(["To date"], make=True) == [] and f.folders[("77", "To date")]
    f.page = 2; ids = [b.upload(["To date"], f"{n}.jpg", b"%d" % n) for n in range(5)]
    assert [x["id"] for x in b.files(["To date"])] == ids and b.info(ids[1])["parent"]["id"] == b.folder(["To date"]) and b.get(ids[1], 1) == b"1"
    old = b.info(ids[2]); b.replace(old, b"new\r\nwords", "text/markdown"); assert b.get(ids[2], 99) == b"new\r\nwords" and len(f.files) == 5
    with pytest.raises(gateway.ServiceError) as e: b.replace(old, b"late", "text/markdown")             # someone changed it in between
    assert e.value.status == 412 and f.files[ids[2]]["data"] == b"new\r\nwords"
    with pytest.raises(gateway.ServiceError, match="too big"): b.get(ids[2], 5)
    n = len(f.seen)
    for bad in ("../../folders/0", "1/content?x=", "", "a b"):
        with pytest.raises(gateway.ServiceError): b.info(bad)
    assert len(f.seen) == n                                                                             # a strange ID never becomes an address


def test_box_gets_the_real_date_but_never_one_before_1970(realbox):
    f, b = realbox; made = lambda name, taken: f.files[b.upload(["Finished"], name, name.encode(), taken=taken)]["made"]
    assert made("a", "1984:08:14 12:00:00") == "1984-08-14T12:00:00Z" and made("b", "1970:01:01 12:00:00") == "1970-01-01T12:00:00Z"
    n = len(f.seen); assert made("c", "1969:12:31 12:00:00") is None and made("d", "1936:07:01 12:00:00") is None and made("e", None) is None and len(f.seen) == n + 3      # left out, not refused and sent again
    assert all(b'"content_created_at"' not in s[3] for s in f.seen[n:])
    assert b._send("/upload/files/content", {"name": "x", "parent": {"id": "77"}}, b"x", "text/plain") and box.created("1970:01:01 00:00:00") == "1970-01-01T00:00:00Z"
    with pytest.raises(gateway.ServiceError): b._send("/upload/files/content", {"name": "y", "parent": {"id": "77"}, "content_created_at": "1969-12-31T12:00:00Z"}, b"x", "text/plain")


def test_a_file_that_did_not_arrive_whole_is_not_called_filed(realbox, monkeypatch):
    f, b = realbox; about = f.about; monkeypatch.setattr(f, "about", lambda id: {**about(id), "sha1": "0" * 40})
    with pytest.raises(gateway.ServiceError, match="didn't arrive whole"): b.upload(["Finished"], "a.jpg", b"x")
    monkeypatch.setattr(f, "about", lambda id: {k: v for k, v in about(id).items() if k != "sha1"} if f.seen[-1][0] == "POST" else about(id)); assert b.upload(["Finished"], "b.jpg", b"x")      # asked for, if the answer leaves it out


def test_box_is_refused_on_a_copy(monkeypatch):
    monkeypatch.setattr(gateway, "find", lambda p: None)
    with pytest.raises(gateway.ServiceError, match="no access"): box.GatewayBox().upload(["x"], "y", b"")


def test_find_only_trusts_the_gateway(monkeypatch):
    lst = {"connections": [{"provider": "box", "gateway_base_url": "https://evil.example/x"}, {"provider": "gemini", "gateway_base_url": "http://sprite.internal/v1/gateway/gemini/c1/"}], "restricted": [{"provider": "box"}]}
    monkeypatch.setattr(gateway, "request", lambda *a, **k: json.dumps(lst).encode())
    assert gateway.find("box") is None and gateway.find("gemini") == "http://sprite.internal/v1/gateway/gemini/c1"


def answer(**a): return 200, {"candidates": [{"content": {"parts": [{"text": json.dumps({"year_from": 1970, "year_to": 1975, "caption": "Two people", "clues": ["wide collars"], **a})}]}}]}


@pytest.fixture
def gemini(monkeypatch):
    f = Fake(); f.queue = []; f.reply = lambda m, p, b: f.queue.pop(0); monkeypatch.setattr(gateway, "find", lambda p: f.url); monkeypatch.setattr(dating.time, "sleep", lambda s: None)
    return f, dating.GatewayGemini("gemini-3.5-flash-lite")


def test_the_gateways_own_words_reach_us(monkeypatch):
    """What it says in a 500 is kept whole, so that a sign-in service out of reach is told apart from a real refusal."""
    f = Fake(); f.reply = lambda m, p, b: (500, {"detail": "x" * 400, "error": "oauth_unreachable"}); monkeypatch.setattr(gateway, "find", lambda p: f.url)
    with pytest.raises(gateway.ServiceError) as e: box.GatewayBox().files(["Public samples"])
    assert e.value.status == 500 and gateway.passing(e.value) and len(f.seen) == 1


def test_gemini(gemini):
    f, g = gemini; f.queue = [(503, {}), answer(stamp_text="'84 8 14", stamp_date="1984-08-14")]
    a = g.ask(b"front", b"back", {"names": ["Almaz"], "corrections": []})
    assert (a["from"], a["to"], a["exact"], a["how"]) == (1984, 1984, "1984-08-14", "stamp")
    _, path, h, b = f.seen[-1]; parts = json.loads(b)["contents"][0]["parts"]
    assert path == "/v1beta/models/gemini-3.5-flash-lite:generateContent" and "Almaz" in parts[0]["text"] and base64.b64decode(parts[2]["inlineData"]["data"]) == b"back" and "Authorization" not in h
    f.queue = [(429, {})]
    with pytest.raises(gateway.ServiceError, match="used up"): g.ask(b"x", None, {})
    f.queue = [(200, {"candidates": []})]
    with pytest.raises(gateway.ServiceError, match="couldn't read"): g.ask(b"x", None, {})


def calls(*c, sig=None): return 200, {"candidates": [{"content": {"role": "model", "parts": [{"functionCall": {"name": n, "args": a, "id": f"c{i}"}, **({"thoughtSignature": sig} if sig else {})} for i, (n, a) in enumerate(c)]}}]}
END = ("give_answer", {"year_from": 1984, "year_to": 1984, "caption": "A picnic", "clues": ["date stamp"], "stamp_text": "AUG 84", "stamp_date": "1984-08", "why": "done"})


def test_the_agent_chooses_its_steps(gemini):
    f, g = gemini; steps, looks = [], []
    f.queue = [calls(("look_closer", {"side": "front", "place": "bottom right", "why": "Orange digits."}), sig="S1"), calls(("check_family_box", {"year_from": 1990, "year_to": 1980, "why": "same picnic"})), calls(END)]
    a = g.ask(b"front", None, {}, closer=lambda *w: looks.append(w) or b"BIG", box=lambda lo, hi: [{"date": f"{lo}", "caption": "Picnic", "print": "colour"}], step=steps.append)
    assert a["exact"] == "1984-08" and looks == [("front", "bottom right")] and not a["question"] and not a["need_back"]
    assert steps == [{"did": "Looked closer at the bottom right", "why": "Orange digits", "place": "bottom right"}, {"did": "Checked the family box from 1980 to 1990: 1 photo", "why": "same picnic"}]
    one, two, three = (json.loads(b) for *_, b in f.seen)
    assert [t["name"] for t in one["tools"][0]["functionDeclarations"]] == ["look_closer", "check_family_box", "give_answer"] and one["toolConfig"]["functionCallingConfig"] == {"mode": "ANY"}
    assert two["contents"][1]["parts"][0]["thoughtSignature"] == "S1"                                       # sent back exactly as it came
    r = two["contents"][2]["parts"][0]["functionResponse"]; assert r["id"] == "c0" and base64.b64decode(r["parts"][0]["inlineData"]["data"]) == b"BIG"
    assert three["contents"][4]["parts"][0]["functionResponse"]["response"]["photos"][0]["caption"] == "Picnic"


def test_it_can_ask_for_one_detail(gemini):
    f, g = gemini; steps, looks = [], []; look = lambda **a: calls(("look_closer", {"side": "front", "place": "middle", "why": "a sign", **a}))
    f.queue = [look(box=[100, 100, 200, 200]), look(box=[101, 99, 200, 201]), look(box=["x"]), calls(END)]; g.ask(b"front", None, {}, closer=lambda *w: looks.append(w) or b"BIG", step=steps.append)
    assert looks == [("front", (.05, .05, .2, .2)), ("front", "middle")] and steps[0]["did"] == "Looked closer at a detail at the top left" and steps[0]["box"] == [.05, .05, .2, .2] and "place" not in steps[0] and steps[1]["place"] == "middle"      # the same detail isn't sent twice


def test_the_agent_has_to_stop(gemini):
    f, g = gemini; steps = []; look = lambda p: calls(("look_closer", {"side": "back", "place": p, "why": "x" * 500}))
    f.queue = [look("top left"), look("top left"), calls(("check_family_box", {"year_from": 1, "year_to": 2}), ("rm", {})), calls(END)]
    g.ask(b"front", None, {}, closer=lambda *w: b"", step=steps.append)                                       # no family box was offered, and no back
    assert len(f.seen) == dating.LOOKS + 1 and len(steps) == 1 and steps[0]["did"] == "Looked closer at the top left" and len(steps[0]["why"]) <= 90
    assert json.loads(f.seen[-1][3])["toolConfig"]["functionCallingConfig"]["allowedFunctionNames"] == ["give_answer"]
    said = json.loads(f.seen[-1][3])["contents"]; assert "already" in said[4]["parts"][0]["functionResponse"]["response"]["error"] and len(said[6]["parts"]) == 2
    f.seen.clear(); f.queue = [look(p) for p in ("top left", "top right", "middle", "bottom left")] + [answer()]
    assert g.ask(b"front", None, {}, closer=lambda *w: b"")["from"] == 1970 and len(f.seen) == 5             # it never answered, so one plain question


def test_when_the_tools_fail(gemini):
    f, g = gemini; f.queue = [(400, {"error": "no tools"}), answer()]
    assert g.ask(b"front", None, {}, closer=lambda *w: b"")["from"] == 1970 and "tools" not in json.loads(f.seen[-1][3])
    f.seen.clear(); f.queue = [(429, {})]
    with pytest.raises(gateway.ServiceError, match="used up"): g.ask(b"front", None, {}, closer=lambda *w: b"")
    assert len(f.seen) == 1                                                                                   # no second try on an empty quota


def test_it_only_asks_for_help_when_unsure():
    t = lambda back=False, **a: dating.tidy_answer({"year_from": 1970, "year_to": 1980, "need_back": True, "question": "Whose car\nis this?", **a}, back)
    assert t()["need_back"] and t()["question"] == "Whose car is this?" and not t(back=True)["need_back"]
    assert not t(year_to=1970)["need_back"] and not t(stamp_date="1975", stamp_text="1975")["question"]


def test_strange_answers_are_made_safe():
    t = dating.tidy_answer
    a = t({"year_from": 2300, "year_to": 1700, "caption": "x" * 900 + "\n", "clues": ["a"] * 9 + [None], "stamp_date": "someday"})
    assert 1826 == a["from"] < a["to"] <= 2100 and len(a["caption"]) == 200 and len(a["clues"]) == 3 and a["exact"] is None
    for bad in ({}, [], None, {"year_from": "x", "year_to": 1}):
        with pytest.raises(gateway.ServiceError): t(bad)


# ---- the Sprite itself --------------------------------------------------------------------------------------------

@pytest.fixture
def real(monkeypatch, tmp_path):
    s = sprite.RealSprite(config.Config(data=tmp_path, backend="sprite", org="me")); s.calls = []; s.socket = {}; s.env = {}
    def control(name, action, body, tries=5):
        s.calls.append(("socket", action, name, body)); e = s.socket.get(action)
        if e: raise e
    def env(*a, timeout=0):
        s.calls.append(("env", *a)); r = s.env.get(a[1], "")
        if isinstance(r, Exception): raise r
        return r
    s.control = control; s._env = env; monkeypatch.setattr(sprite.time, "sleep", lambda n: None); return s


def test_checkpoint_both_ways(real):
    assert real.checkpoint("session-1") == {"id": "session-1", "via": "socket"}
    real.socket["checkpoint"] = sprite.SpriteError("403", 403); real.env = {"create": "Checkpoint v12 created"}
    assert real.checkpoint("session-2") == {"id": "v12", "via": "sprite-env"}
    real.env = {"create": "done", "list": "v3 session-1\nv4 session-3"}
    assert real.checkpoint("session-3")["id"] == "v4"


def test_restore_tries_both_and_reports(real):
    with pytest.raises(sprite.SpriteError, match="nothing happened"): real.restore({"id": "v1", "via": "sprite-env"})
    assert [c[:2] for c in real.calls] == [("env", "checkpoints"), ("socket", "restore")] and real.calls[1][2] == "shoebox-main"


def test_never_destroys_itself(real):
    with pytest.raises(sprite.SpriteError): real.destroy("shoebox-main")
    with pytest.raises(sprite.SpriteError): real.destroy("somebody-else")
    real.current = "shoebox-main-b"; real.destroy("shoebox-main"); real.socket["destroy"] = sprite.SpriteError("gone", 404); real.destroy("grandma-review")


def test_names_keep_the_copy_out_of_box(tmp_path, monkeypatch):
    c = config.Config(); assert not c.review_name.startswith(c.main_name) and c.fallback_name.startswith(c.main_name)
    (tmp_path / "config.json").write_text('{"review_name":"shoebox-main-review"}'); monkeypatch.setenv("SHOEBOX_DATA", str(tmp_path))
    with pytest.raises(SystemExit): config.load()


def test_which_computer_am_i(tmp_path):
    """On a Sprite the name comes from the web address."""
    from shoebox import server
    cfg = config.Config(data=tmp_path / "d", backend="sprite", org="me", owner_hash=server.hash_passcode("p")); cfg.data.mkdir()
    b = box.LocalBox(tmp_path / "b"); b.broken = True; app = server.create(cfg, b, dating.PretendGemini(), sprite.LocalSprite(cfg, restart=False)); c = app.test_client()
    role = lambda host: c.get("/api/health", headers={"Host": host})
    for h in ("shoebox-main-ab12.sprites.app", "http--shoebox-main--default--me.sprites.app", "http--grandma-review--default--me.sprites.app"): assert role(h).json["role"] == "main"
    (cfg.data / "review.json").write_text('{"token":"t"}')                            # the moment while the copy is being made
    assert role("http--shoebox-main--default--me.sprites.app").json["role"] == "main" and role("localhost").status_code == 503
    assert role("http--grandma-review--default--me.sprites.app").json["role"] == "review"
    assert role("http--shoebox-main--default--me.sprites.app").json["role"] == "review"   # and it stays a copy from then on
