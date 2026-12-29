"""Grandma's voice notes: kept on her copy, fetched and checked by the main Sprite, transcribed there, and filed only after a yes."""
import json
import re
import shutil
import subprocess

import pytest
from test_app import H, Kit, fork_of, kit  # noqa: F401
from test_box import top
from test_gateway import Fake
from test_live import live  # noqa: F401

from shoebox import gateway, papers, rebuild, similar, voice, web
from shoebox import review as rv
from shoebox.archive import Refused
from shoebox.db import Db
from shoebox.gateway import ServiceError

WEBM = b"\x1a\x45\xdf\xa3\x01\x00\x00\x00\x00\x00\x00\x1f\x42\x86\x81\x01\x42\x82\x84webm" + b"\x00" * 20 + b"\x86\x86A_OPUS" + b"sound" * 200
M4A = b"\x00\x00\x00\x1cftypiso5\x00\x00\x00\x01isom" + b"\x00" * 30 + b"hdlr\x00\x00\x00\x00soun" + b"sound" * 200
WHERE = "Grandma's voice"


class Grandma:
    """The owner's Shoebox, and a real copy of it with her page."""
    def __init__(self, kit, tmp, monkeypatch):
        self.kit, self.box = kit, fork_of(kit, tmp, monkeypatch); self.down = False; self.asked = []; self.ear = kit.k["voice"].ear
        self.photo = kit.add(kit.owner, 1, "1961", caption="By the lake", people=["Almaz"]); self.link()
        def ask(url, headers, timeout, limit=None):
            self.asked.append(url.split("/", 3)[3]); r = self.c.get("/" + self.asked[-1], headers=headers)
            if self.down and "/voice/" in url: raise ServiceError("no answer")
            if r.status_code != 200: raise ServiceError("no", r.status_code)
            return self.change(url, r.data) if hasattr(self, "change") else r.data
        monkeypatch.setattr(rv, "request", ask)

    def link(self): tok = self.kit.post(self.kit.owner, "/api/review/create").json["url"].rsplit("/", 1)[1]; self.T = {**H, "X-Review-Token": tok}; self.tok = tok
    @property
    def c(self): return self.box["c"]
    def record(self, data=WEBM, **k): return self.c.post(f"/api/review/voice/{self.photo['id']}", data=data, headers={**self.T, **k}, content_type="audio/webm")
    def say(self, data=WEBM, lang="en", **more):
        v = {"sha": self.record(data).json["sha"], "lang": lang} if data else None
        r = self.c.post("/api/review/fix", json={"photo_id": self.photo["id"], "who": "Grandma", "date_from": "1961", "date_to": None, "caption": "By the lake", "people": ["Almaz"], "note": "", "voice": v, **more}, headers=self.T); assert r.status_code == 200, r.json
    def pull(self): r = self.kit.post(self.kit.owner, "/api/review/pull"); assert r.status_code == 200, r.json; return r.json
    def decide(self, accept=True, **words): f = self.kit.owner.get("/api/state").json["fixes"]; return self.kit.post(self.kit.owner, "/api/review/decide", ids=[f[0]["id"]], accept=accept, words={str(f[0]["id"]): words["text"]} if words else {})
    def filed(self): return sorted(p.name for p in (top(self.kit) / WHERE).glob("*"))
    def local(self): return sorted(p.name for p in (self.kit.cfg.data / "voice").glob("*"))


@pytest.fixture
def her(kit, tmp_path, monkeypatch): return Grandma(kit, tmp_path, monkeypatch)  # noqa: F811


# ---- a whole answer -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("data,ext,kind", [(WEBM, "webm", "audio/webm"), (M4A, "m4a", "audio/mp4")])
def test_a_voice_only_answer_from_her_page_to_box(her, kit, data, ext, kind):  # noqa: F811
    her.say(data, "am"); mine = her.c.get(f"/api/review/voice/{her.photo['id']}", headers=her.T); assert mine.data == data and mine.mimetype == kind
    p = her.c.get("/api/review/photos", headers=her.T).json["photos"][0]; assert p["fix"]["voice"] and p["fix"]["lang"] == "am"
    r = her.pull(); f = r["fixes"][0]; v = f["recording"]; assert (r["new"], r["missing"], f["changed"]) == (1, 0, []) and her.ear.log == [(kind, "am", len(data))]
    assert v["heard"].startswith("This is a stand-in") and v["language"] == "Amharic" and not v["accepted"] and kit.owner.get(v["audio"]).data == data and kit.owner.get(v["audio"]).mimetype == kind
    assert her.filed() == []                                                                               # Box can't take anything back, so nothing goes there before a yes
    assert her.decide(text="ያ በጋ ነበር።\nMy sister | is on the `left`.").json["done"] == 1
    a, t = sorted(her.filed(), key=lambda n: n.endswith(".txt")); assert re.fullmatch(her.photo["id"] + rf"-[0-9a-f]{{12}}\.{ext}", a) and re.fullmatch(her.photo["id"] + r"-[0-9a-f]{12}-[0-9a-f]{8}\.txt", t)
    assert (top(kit) / WHERE / a).read_bytes() == data and "ያ በጋ ነበር።\nMy sister | is on the `left`." in (top(kit) / WHERE / t).read_text() and "Language: am" in (top(kit) / WHERE / t).read_text()
    assert a in (top(kit) / papers.RECORD).read_text() and a in (top(kit) / papers.INDEX).read_text() and t in (top(kit) / papers.INDEX).read_text()      # the photo's record points to them
    s = kit.owner.get("/api/state").json; assert s["fixes"] == s["voices"] == [] and (got := kit.owner.get(f"/api/photo/{her.photo['id']}/voices").json[0])["in_box"] and got["words"].startswith("ያ በጋ")


def test_an_answer_with_no_recording_works_as_before(her):
    her.say(None, date_from="1962", note="I took it"); r = her.pull(); f = r["fixes"][0]; assert r["new"] == 1 and f["recording"] is None and f["note"] == "I took it" and her.ear.log == [] and not any("/voice/" in u for u in her.asked)
    her.decide(); assert her.filed() == [] and her.kit.owner.get("/api/state").json["family"][0]["date_from"] == "1962"


def test_a_copy_from_before_voice_notes_still_sends_typed_answers(her, tmp_path):
    her.say(None, date_from="1962"); her.change = lambda url, b: json.dumps({"fixes": [{k: v for k, v in f.items() if k != "voice"} for f in json.loads(b)["fixes"]]}).encode()
    assert her.pull()["new"] == 1 and her.pull()["new"] == 0
    old = tmp_path / "old.sqlite3"; d = Db(old); d.run("drop table fixes"); d.run("drop table voices"); d.run("create table fixes(id integer primary key, photo_id text, review_id text, status text default 'new')"); d.run("insert into fixes(photo_id) values('x')"); d.close()
    d = Db(old); assert d.one("select voice from fixes") == {"voice": None} and d.all("select * from voices") == []


# ---- the copy asks nobody, and the recordings are for the owner alone ---------------------------------------------

def test_her_copy_never_asks_deepgram_or_box(her, monkeypatch):
    asked = []; monkeypatch.setattr(gateway, "find", lambda p: asked.append(p)); copy = her.box["app"].shoebox; monkeypatch.setattr(copy["voice"], "ear", voice.GatewayDeepgram()); copy["box"].box.log.clear()
    her.say(); copy["voice"].hear(); id = copy["db"].one("select id from voices")["id"]; copy["db"].run("update voices set status='accepted', words='x'"); copy["voice"].file(id); copy["voice"].file_waiting()
    assert asked == [] and copy["box"].box.log == [] and copy["db"].one("select heard from voices")["heard"] is None
    for u in (f"/api/voice/{id}", f"/api/photo/{her.photo['id']}/voices"): assert her.c.get(u, headers=her.T).status_code == 404
    for u in (f"/api/voice/{id}/again", f"/api/voice/{id}/words", "/api/review/pull", "/api/review/decide"): assert her.c.post(u, json={}, headers=her.T).status_code in (403, 404)


def test_a_new_copy_doesnt_take_earlier_recordings_along(her):
    her.say(); her.pull(); her.link(); assert her.c.get("/api/health").json["role"] == "review" and list((her.box["app"].shoebox["cfg"].data / "voice").glob("*")) == [] and her.box["app"].shoebox["db"].all("select * from voices") == []
    assert len(her.local()) == 1


def test_only_the_link_opens_her_recording_and_only_the_owner_hears_it_here(her, kit):  # noqa: F811
    her.say(); url = f"/api/review/voice/{her.photo['id']}"
    for h in ({}, {"X-Review-Token": "wrong"}): assert her.c.get(url, headers=h).status_code == 403 and her.c.post(url, data=WEBM, headers={**H, **h}).status_code == 403
    v = her.pull()["fixes"][0]["recording"]; her.decide(text="A very private story"); id = v["id"]
    for u in (v["audio"], f"/api/photo/{her.photo['id']}/voices"): assert kit.guest.get(u).status_code == 403
    for u in (f"/api/voice/{id}/again", f"/api/voice/{id}/words"): assert kit.post(kit.guest, u, text="x").status_code == 403
    assert kit.guest.get(url, headers=her.T).status_code == 403 and not any(web.allowed(m, u) for m in ("GET", "POST") for u in (v["audio"], url, f"/api/voice/{id}/words"))
    out = b"".join(kit.guest.get(u).data for u in ("/", "/api/state", "/api/inside", "/api/samples", "/demo/inside.json", "/try/grandma", "/api/try/grandma")); assert b"private story" not in out and WHERE.encode() + b"/" not in out and her.photo["id"].encode() not in out
    s = kit.k["similar"]; s.settle(); s.update(); assert "private story" not in s.client.file.read_text() and her.photo["id"] in s.client.file.read_text()


def test_the_looking_only_page_takes_no_recording(kit):  # noqa: F811
    a = kit.add(kit.owner); kit.machine.fail = {"fork"}; tok = kit.post(kit.owner, "/api/review/create").json["url"].rsplit("/", 1)[1]
    assert kit.guest.post(f"/api/review/voice/{a['id']}", data=WEBM, headers={**H, "X-Review-Token": tok}).status_code == 403 and not (kit.cfg.data / "voice").exists()


# ---- a stranger's upload ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("data", [b"", b"hello" * 200, b"\xff\xd8\xff" + b"x" * 900, WEBM.replace(b"A_OPUS", b"V_VP9."), WEBM + b"", M4A.replace(b"soun", b"vide"), M4A.replace(b"soun", b"pict")])
def test_only_sound_recordings_are_taken(her, data):
    r = her.record(data); assert r.status_code == (200 if data == WEBM else 415)


def test_too_big_is_refused_on_both_sides(her):
    big = WEBM + b"x" * voice.MOST; r = her.record(big); assert r.status_code == 413 and "recording is too big" in r.json["error"] and her.box["app"].shoebox["db"].all("select * from voices") == []
    with pytest.raises(Refused): voice.check(big)
    assert her.c.post("/api/review/voice/" + "0" * 16, data=WEBM, headers=her.T).status_code == 404 and her.c.post("/api/review/voice/..%2Fx", data=WEBM, headers=her.T).status_code == 404


@pytest.mark.parametrize("change", [lambda b: b"\xff\xd8" + b, lambda b: b + b"more", lambda b: b""])
def test_a_copy_that_sends_something_else_is_not_believed(her, change):
    her.say(note="Hello"); her.change = lambda url, b: change(b) if "/voice/" in url else b
    r = her.pull(); assert r["missing"] == 1 and r["fixes"][0]["note"] == "Hello" and r["fixes"][0]["recording"] is None and her.local() == [] and her.ear.log == []
    assert her.pull()["missing"] == 1 and len(her.pull()["fixes"]) == 1


def test_odd_entries_in_the_export_are_skipped(her):
    her.say(); good = her.change = lambda url, b: json.dumps({"fixes": [{**f, "voice": x} for f in json.loads(b)["fixes"] for x in ("x", {"sha": "../../etc"}, {"sha": "0" * 64, "lang": "xx"}, 5)]}).encode() if "export" in url else b
    assert good and her.pull()["new"] == 0 and her.local() == []


def test_an_unknown_recording_or_language_is_refused(her):
    f = {"photo_id": her.photo["id"], "date_from": "1961"}
    assert her.c.post("/api/review/fix", json={**f, "voice": {"sha": "0" * 64, "lang": "en"}}, headers=her.T).status_code == 409 and her.c.post("/api/review/fix", json={**f, "voice": {"sha": "0" * 64, "lang": "fr"}}, headers=her.T).status_code == 400


# ---- fetching again -----------------------------------------------------------------------------------------------

def test_fetching_again_keeps_the_recording_and_asks_deepgram_once(her):
    her.say(); her.pull(); was = her.local()
    for _ in range(3): r = her.pull(); assert r["new"] == 0 and r["fixes"][0]["recording"]["heard"]
    her.say(caption="At the lake"); r = her.pull(); assert r["new"] == 1 and r["fixes"][0]["recording"]["heard"] and her.local() == was       # only the caption is new
    assert len(her.ear.log) == 1 and sum("/voice/" in u for u in her.asked) == 1


def test_a_recording_that_doesnt_come_over_is_fetched_next_time(her):
    her.down = True; her.say(note="Hello"); r = her.pull(); assert (r["new"], r["missing"]) == (1, 1) and r["fixes"][0]["recording"] is None; r = her.pull(); assert (r["new"], r["missing"]) == (0, 1)
    her.down = False; r = her.pull(); assert (r["new"], r["missing"], len(r["fixes"])) == (1, 0, 1) and r["fixes"][0]["recording"]["heard"]
    her.down = True; her.say(M4A); r = her.pull(); assert r["missing"] == 1 and r["fixes"][0]["recording"] and her.local()[0].endswith(".webm")      # the first one stays until the new one is safely here
    her.down = False; her.pull(); assert len(her.local()) == 1 and her.local()[0].endswith(".m4a")


def test_she_can_take_it_away_or_change_the_language(her):
    her.say(lang="en"); her.pull(); her.say(lang="am"); r = her.pull(); assert r["new"] == 1 and r["fixes"][0]["recording"]["language"] == "Amharic" and [x[1] for x in her.ear.log] == ["en", "am"]
    her.say(None); assert her.box["app"].shoebox["db"].all("select * from voices") == []; r = her.pull(); assert r["fixes"][0]["recording"] is None and her.local() == []


def test_an_accepted_recording_outlives_her_link_and_a_new_answer(her):
    her.say(); her.pull(); her.decide(); her.say(M4A); r = her.pull(); assert len(her.local()) == 2 and r["fixes"][0]["recording"]["accepted"] is False
    her.decide(); assert sum(not n.endswith(".txt") for n in her.filed()) == 2; her.kit.post(her.kit.owner, "/api/review/close"); assert len(her.kit.owner.get(f"/api/photo/{her.photo['id']}/voices").json) == 2


def test_a_dismissed_one_never_goes_to_box(her):
    her.say(); her.pull(); her.decide(accept=False); assert her.local() == [] and her.filed() == []; her.kit.post(her.kit.owner, "/api/archive/retry")
    assert her.pull()["new"] == 0 and her.local() == [] and her.filed() == [] and not (top(her.kit) / WHERE).exists() and "voice" not in (top(her.kit) / papers.INDEX).read_text()
    her.say(note="Please listen"); assert her.pull()["fixes"][0]["recording"]["heard"] and len(her.local()) == 1                                    # she sent it once more


# ---- when something is down ---------------------------------------------------------------------------------------

def test_deepgram_down_loses_nothing(her, kit):  # noqa: F811
    her.ear.broken = True; her.say(caption="At the lake"); r = her.pull(); v = r["fixes"][0]["recording"]; assert r["missing"] == 0 and v["heard"] is None and kit.owner.get(v["audio"]).data == WEBM
    again = f"/api/voice/{v['id']}/again"; assert kit.post(kit.owner, again).json["heard"] is None; her.decide(); s = kit.owner.get("/api/state").json
    assert s["family"][0]["caption"] == "At the lake" and s["voices"][0]["in_box"] and len(her.filed()) == 1                                         # the recording is filed, and its words are still to come
    her.ear.broken = False; assert kit.post(kit.owner, again).json["heard"] and len(her.filed()) == 1 and kit.owner.get("/api/state").json["voices"]      # and they wait for a yes
    kit.post(kit.owner, f"/api/voice/{v['id']}/words", text="By the lake, in May"); assert len(her.filed()) == 2 and kit.owner.get("/api/state").json["voices"] == [] and kit.post(kit.owner, f"/api/voice/{v['id']}/words", text=" ").status_code == 400


def test_box_down_loses_nothing(her, kit):  # noqa: F811
    her.say(); her.pull(); kit.box.broken = True; her.decide(text="In May"); s = kit.owner.get("/api/state").json; assert s["voices"][0]["in_box"] is False and s["voices"][0]["words"] == "In May" and len(her.local()) == 1
    assert kit.post(kit.owner, f"/api/voice/{s['voices'][0]['id']}/again").json["in_box"] is False; kit.box.broken = False
    assert kit.post(kit.owner, f"/api/voice/{s['voices'][0]['id']}/again").json["in_box"] and len(her.filed()) == 2 and her.filed()[0] in (top(kit) / papers.INDEX).read_text() and len(her.ear.log) == 1
    was = her.filed(); kit.post(kit.owner, "/api/archive/retry"); assert her.filed() == was


def test_a_daily_limit_on_deepgram(her, kit):  # noqa: F811
    kit.cfg.voices_per_day = 0; her.say(); assert her.pull()["fixes"][0]["recording"]["heard"] is None and her.ear.log == []


# ---- the real calls, against a pretend gateway --------------------------------------------------------------------

class FakeDeepgram(Fake):
    code = 200
    def reply(self, m, path, b): return self.code, {"metadata": {"duration": 3}, "results": {"channels": [{"alternatives": [{"transcript": "It was\u0000 in May.", "confidence": .9}]}]}}


def test_the_request_to_deepgram(her, monkeypatch):
    f = FakeDeepgram(); asked = []; monkeypatch.setattr(gateway, "find", lambda p: asked.append(p) or f.url); monkeypatch.setattr(her.kit.k["voice"], "ear", voice.GatewayDeepgram())
    her.say(M4A, "am"); assert her.pull()["fixes"][0]["recording"]["heard"] == "It was  in May." and asked == ["deepgram"]; (m, path, h, b), = f.seen
    assert (m, path, b, h["Content-Type"]) == ("POST", "/v1/listen?model=nova-3&smart_format=true&language=am", M4A, "audio/mp4") and "Authorization" not in h
    f.code = 503; her.say(WEBM); assert her.pull()["fixes"][0]["recording"]["heard"] is None; f.reply = lambda *a: (200, {"odd": 1}); her.pull(); assert her.kit.owner.get("/api/state").json["fixes"][0]["recording"]["heard"] is None
    monkeypatch.setattr(gateway, "find", lambda p: None)
    with pytest.raises(ServiceError) as e: voice.GatewayDeepgram().hear(WEBM, "audio/webm", "en")
    assert e.value.status == 403


# ---- found again from Box, and the pages --------------------------------------------------------------------------

def test_a_rebuild_finds_them_again_and_believes_nothing_else(her, kit, tmp_path):  # noqa: F811
    her.say(lang="am"); her.pull(); her.decide(text="In May\n\nby the lake")
    def again(n): k = Kit(tmp_path / n) if (tmp_path / n).mkdir() is None else None; k.box.root = kit.box.root; return k, rebuild.Rebuild(k.cfg, k.db, k.box).run()
    k, r = again("one"); v = k.k["voice"].of(her.photo["id"]); assert (r["photos"], r["voices"], r["wrong"], r["same"]) == (1, 1, [], True) and v[0]["words"] == "In May\n\nby the lake" and v[0]["in_box"] and v[0]["language"] == "Amharic" and v[0]["who"] == "Grandma"
    f = next((top(kit) / WHERE).glob("*.webm")); f.write_bytes(M4A); k, r = again("two"); assert r["photos"] == 1 and r["voices"] == 0 and len(r["wrong"]) == 1 and k.k["voice"].of(her.photo["id"]) == []


def test_the_pages(her, kit):  # noqa: F811
    for page in (her.c.get(f"/r/{her.tok}"), kit.guest.get("/try/grandma")): assert "media-src 'self' blob:" in page.headers["Content-Security-Policy"] and "default-src 'self'" in page.headers["Content-Security-Policy"]
    assert "media-src" not in kit.guest.get("/").headers["Content-Security-Policy"] and "Grandma’s copy still holds no keys; the main Sprite transcribes." in kit.guest.get("/").text and "Nothing you type or record is sent or saved." in kit.guest.get("/try/grandma").text
    assert similar and "voice" not in (kit.cfg.demo.parent / "shoebox/similar.py").read_text().lower() + (kit.cfg.demo.parent / "shoebox/inside.py").read_text().lower()


def test_her_copy_has_the_icon_too(her):
    r = her.c.get("/favicon.ico"); assert r.status_code == 200 and r.mimetype == "image/svg+xml" and r.data.startswith(b"<svg") and her.c.get("/favicon.png").status_code == 404


WALK = r"""
const { chromium } = require('playwright'); const [base, id, shots] = process.argv.slice(2);
(async () => {
  const b = await chromium.launch({ args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] }), is = (what, ok) => { if (!ok) throw new Error(what); };
  const c = await b.newContext({ viewport: { width: 390, height: 844 }, permissions: ['microphone'] }), p = await c.newPage(), posts = []; p.on('console', m => m.type() === 'error' && posts.push('ERROR ' + m.text())); p.on('pageerror', e => posts.push('ERROR ' + e));
  p.on('request', r => { if (r.method() === 'POST') posts.push(new URL(r.url()).pathname); });
  const take = async (box, ms) => { await box.locator('.record').click(); await box.locator('.record.on').waitFor(); await p.waitForTimeout(ms); if (shots) await p.screenshot({ path: shots + '/voice-on.png' }); await box.locator('.record').click(); await box.locator('.record:not(.on)').waitFor(); await box.locator('audio').waitFor(); };
  const plays = box => box.locator('audio').evaluate(a => new Promise((ok, no) => { a.onerror = () => no(new Error('it does not play')); a.oncanplay = () => ok(true); a.load(); }));
  await p.goto(base + '/try/grandma'); let one = p.locator('article.ask').first(); await take(one, 900); await plays(one); await one.locator('button.main').click(); await one.locator('text=Sample transcript, written by us').waitFor(); is('the sample page sent something ' + posts, posts.length === 0);
  const who = await c.request.post(base + '/api/login', { data: { passcode: 'shoebox' }, headers: { 'X-Shoebox': '1' } }); is('signed in', who.ok());
  const link = (await (await c.request.post(base + '/api/review/create', { data: {}, headers: { 'X-Shoebox': '1' } })).json()).url;
  for (let i = 0; i < 60; i++) { try { if ((await c.request.get(link)).ok()) break; } catch { } await p.waitForTimeout(250); }
  await p.goto(link); one = p.locator('article.ask').first(); await one.waitFor(); await p.click('text=አማርኛ'); await p.reload(); await one.waitFor(); is('the language is forgotten', await p.isChecked('input[value=am]'));
  const big = await one.locator('.record').boundingBox(); is('the button is small', big.height >= 64 && big.width > 200);
  await take(one, 700); await one.locator('text=Remove it').click(); is('still there', await one.locator('audio').count() === 0); await take(one, 700); await take(one, 1100); await plays(one); is('sent too soon', posts.length === 0); if (shots) await p.screenshot({ path: shots + '/voice-her.png', fullPage: true });
  await one.locator('button.main').click(); await one.locator('text=That’s saved.').first().waitFor(); is('posts ' + posts, posts.join() === `/api/review/voice/${id},/api/review/fix`);
  const lang = one.locator('.speak'), fix = async () => { const [r] = await Promise.all([p.waitForRequest(r => /review\/fix$/.test(r.url())), one.locator('button.main').click()]); await one.locator('text=That’s saved.').first().waitFor(); return r.postDataJSON().voice.lang; };
  await p.reload(); await one.locator('audio').waitFor(); await p.locator('input[name=lang][value=en]').check(); is('the choice for new ones changed a kept one', await lang.locator('input[value=am]').isChecked() && await fix() === 'am'); await lang.locator('input[value=en]').check(); is('her change was lost', await fix() === 'en'); await p.reload(); await one.locator('audio').waitFor(); is('not kept', await lang.locator('input[value=en]').isChecked()); await lang.locator('input[value=am]').check(); is('and back', await fix() === 'am');
  const dates = async () => { const [r] = await Promise.all([p.waitForRequest(r => /review\/fix$/.test(r.url())), one.locator('button.main').click()]); await one.locator('text=That’s saved.').first().waitFor(); const f = r.postDataJSON(); return [f.date_from, f.date_to].join(); }, y = one.locator('.fields input');
  const old = await dates(); is('only the voice moved the date ' + old, old === await y.nth(0).inputValue() + ','); await y.nth(1).fill('1986'); is('her range', await dates() === old + '1986'); await p.reload(); await one.locator('audio').waitFor(); await y.nth(0).fill('1983'); is('one year', await y.nth(1).inputValue() === '' && await dates() === '1983,');
  const sent = posts.length; await y.nth(1).fill('1980'); await one.locator('button.main').click(); await one.locator('.bad:not([hidden])').waitFor(); await p.waitForTimeout(300); is('a wrong date was sent', posts.length === sent); await y.nth(1).fill(''); await y.nth(0).fill(old.slice(0, 4)); await dates();
  await p.reload(); await one.locator('audio').waitFor(); await plays(one); is('wider than the phone', await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  const o = await c.newPage(); o.on('pageerror', e => posts.push('ERROR ' + e)); o.on('dialog', d => d.accept()); await o.goto(base); await o.click('text=Fetch the fixes'); const v = o.locator('.fix .voice'); await v.locator('textarea').waitFor();
  is('no words', /stand-in for the words/.test(await v.locator('textarea').inputValue()) && /Amharic/.test(await v.innerText())); await v.locator('audio').evaluate(a => new Promise((ok, no) => { a.onerror = no; a.oncanplay = ok; a.load(); }));
  await v.locator('textarea').fill('We were by the lake.'); if (shots) await v.locator('xpath=ancestor::*[contains(@class,"table")]').screenshot({ path: shots + '/voice-owner.png' }); await o.locator('.fix >> text=Accept').click(); await o.locator('.fix').first().waitFor({ state: 'detached' });
  await o.locator('#box .print').first().click(); await o.locator('#look .voice textarea').waitFor(); is('the words were lost', await o.locator('#look .voice textarea').inputValue() === 'We were by the lake.' && /In Box/.test(await o.locator('#look .voice').innerText())); if (shots) await o.locator('#look').screenshot({ path: shots + '/voice-look.png' });
  is(posts.join(), !posts.some(x => x.startsWith('ERROR'))); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


@pytest.mark.parametrize("live", [{"SHOEBOX_LOCAL_ARCHIVE": "box"}], indirect=True)
def test_recording_in_a_real_browser(live, tmp_path):  # noqa: F811
    import os
    if not shutil.which("node") or subprocess.run(["node", "-e", "require('playwright')"], cwd=tmp_path, capture_output=True).returncode: pytest.skip("needs Node and Playwright")
    b, _ = live; b.scan(1); b.go("/api/session/end", {}); id = b.go("/api/state")["family"][0]["id"]
    f = tmp_path / "walk.js"; f.write_text(WALK); r = subprocess.run(["node", str(f), b.base, id, os.environ.get("SHOTS", "")], capture_output=True, text=True, timeout=100); assert r.returncode == 0, r.stderr
