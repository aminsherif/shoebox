"""After a deploy the connectors can fail for half a minute. The open page asks again a few times, and only for what reads."""
import json
import re
import shutil
import subprocess

import pytest
from test_app import Kit, kit  # noqa: F401
from test_box import clock  # noqa: F401
from test_inside import fill as fill_box
from test_live import live  # noqa: F401
from test_similar import cone, fill  # noqa: F401

from shoebox import box, gateway, inside, samples, shell
from shoebox.box import GatewayBox
from shoebox.config import ROOT
from shoebox.gateway import ServiceError
from shoebox.ripple import Ripple


WAKING = b'{"error":"oauth_unreachable","message":"could not reach the sign-in service"}'


def test_only_failures_that_pass_are_asked_again():
    assert all(gateway.passing(ServiceError("x", s)) for s in (None, 502, 503, 504)) and not any(gateway.passing(e) for e in (ServiceError("x", 400), ServiceError("x", 401), ServiceError("x", 403), ServiceError("x", 404), ServiceError("x", 429), ServiceError("x", 500), ServiceError("x", 403, b'{"error":"oauth_unreachable"}'), ValueError("x")))
    assert gateway.passing(ServiceError("x", 500, WAKING)) and all(box.passing(ServiceError("x", s)) for s in (None, 500, 502, 599)) and not any(box.passing(e) for e in (ServiceError("x", 401), ServiceError("x", 403, WAKING), ServiceError("x", 404), ServiceError("x", 429), ValueError("x")))
    js = (ROOT / "shoebox/static/common.js").read_text(); waits = json.loads(re.search(r"WAITS = (\[[^]]+\])", js)[1]); assert 40 <= sum(waits) <= 60 and "[0, 502, 503, 504]" in js
    code = "".join((ROOT / f"shoebox/static/{n}.js").read_text() for n in ("app", "home")); assert code.count("setInterval") == 1      # the clock of a rewind
    asked = re.findall(r"patiently\((.{0,90})", code); assert len(asked) == 5 and not any(w in " ".join(asked) for w in ("/date", "undo", "upload", "scan"))


@pytest.mark.parametrize("code, said", [(502, b""), (500, WAKING), (500, b"")])
def test_a_first_failure_of_box_is_forgotten_in_seconds(kit, clock, code, said):  # noqa: F811
    fill_box(kit); clock["now"] += 601; files, asked = kit.box.files, []
    def down(*a, **k): asked.append(1); raise ServiceError("x", code, said)
    kit.box.files = down
    for path in ("/api/inside", "/api/samples"): r = kit.guest.get(path).json; assert r["retry"] is True
    assert not any(kit.guest.get("/api/inside").json["live"].values()); n = len(asked); kit.box.files = lambda *a, **k: asked.append(1) or files(*a, **k)
    assert kit.guest.get("/api/inside").json["retry"] and len(asked) == n; clock["now"] += 4                # within three seconds nobody asks Box twice
    r = kit.guest.get("/api/inside").json; assert all(r["live"].values()) and r["retry"] is False; s = kit.guest.get("/api/samples").json; assert s["badge"] == "Live from Box" and s["retry"] is False


def test_the_gateway_can_be_down_for_a_minute_after_a_deploy(kit, clock, monkeypatch):  # noqa: F811
    """The real client, against a gateway that answers 500 oauth_unreachable for 60 seconds, and then works."""
    fill_box(kit); clock["now"] += 601; began, good, up = clock["now"], kit.box.files, GatewayBox()
    def ask(*a, **k):
        if clock["now"] - began < 60: raise ServiceError("HTTP 500", 500, WAKING)
        raise AssertionError("only files() is used once it is up")
    monkeypatch.setattr(gateway, "find", lambda p: "http://sprite.internal/v1/gateway/box/c1" if p == "box" else None); monkeypatch.setattr(gateway, "request", ask)
    kit.box.files = lambda *a, **k: up.files(*a, **k) if clock["now"] - began < 60 else good(*a, **k)
    while clock["now"] - began < 60:
        for path in ("/api/inside", "/api/samples"): assert kit.guest.get(path).json["retry"] is True
        clock["now"] += 10
    assert all(kit.guest.get("/api/inside").json["live"].values()) and kit.guest.get("/api/samples").json["badge"] == "Live from Box"; assert inside.SOON <= 30 and samples.SOON <= 30


@pytest.mark.parametrize("code", [401, 403, 404])
def test_a_refusal_by_box_is_kept_for_ten_minutes(kit, clock, monkeypatch, code):  # noqa: F811
    asked = []
    def no(*a, **k): asked.append(1); raise ServiceError("no", code)
    monkeypatch.setattr(kit.box, "files", no); clock["now"] += 601; assert kit.guest.get("/api/inside").json["retry"] is False
    n = len(asked); clock["now"] += 500; kit.guest.get("/api/inside"); assert len(asked) == n


@pytest.mark.parametrize("bad", [502, 503, 504])
def test_the_search_stays_and_may_be_asked_again(kit, cone, bad):  # noqa: F811
    fill(kit); cone.no = {("POST", "/indexes/shoebox-photos/records/namespaces/samples/search"): bad}
    for _ in range(3): r = kit.post(kit.guest, "/api/search", text="horse"); assert r.status_code == 503 and r.json["retry"] is True
    assert kit.guest.get("/api/state").json["search"] is True and not kit.db.used("search-day", "")               # what came to nothing isn't counted
    kit.sim.probe.acquire(); n = len(cone.seen); assert kit.post(kit.guest, "/api/search", text="horse").json["retry"] is True and len(cone.seen) == n; kit.sim.probe.release()      # one visitor tries, and the others don't queue up
    cone.no = {}; assert kit.post(kit.guest, "/api/search", text="horse").status_code == 200 and kit.db.used("search-day", "") == 1 and not kit.sim.shaky


def test_the_search_comes_back_without_a_reload(kit, cone, monkeypatch):  # noqa: F811
    fill(kit); found = gateway.find
    def dark(p): gateway.QUIET = True
    monkeypatch.setattr(gateway, "find", dark); kit.sim.seen = (0, False); s = kit.guest.get("/api/state").json; assert s["search"] is False and s["search_soon"] is True
    n = len(cone.seen); assert kit.guest.get("/api/search").json == {"search": False, "soon": True}; gateway.QUIET = False; monkeypatch.setattr(gateway, "find", found); kit.sim.seen = (0, False)
    assert kit.guest.get("/api/search").json == {"search": True, "soon": False} and len(cone.seen) == n           # Pinecone itself was asked nothing
    monkeypatch.setattr(gateway, "find", lambda p: None); kit.sim.seen = (0, False); assert kit.guest.get("/api/search").json == {"search": False, "soon": False}      # not connected: nothing to wait for


# ---- the separate check of Pinecone, and the page before it wakes ------------------------------------------------

def test_the_check_of_pinecone_is_a_record_of_its_own(kit):  # noqa: F811
    old = json.loads((ROOT / "demo/safety-proof.json").read_text()); assert old["at"] == "2026-12-28T12:41:32Z" and "pinecone" not in old
    log = kit.guest.get("/demo/pinecone-check.log").get_data(as_text=True); raw = log + (ROOT / "demo/pinecone-check.json").read_text()
    assert "2026-12-29T00:54:13Z" in log and "NOT tested" in log and "Made by the owner" in log and not re.search(r"http|gateway/|/photo/|/api/|[0-9a-f]{12}", raw)      # no address, no ID and no caption
    page = kit.guest.get("/").text; assert "29 December 2026, 00:54 UTC" in page and "/demo/pinecone-check.log" in page and "Not tested yet" not in page
    proof = kit.guest.get("/").text.split('<section id="proof"')[1].split("</section>")[0]; assert "Shoebox itself enforced that" in proof and "is not tested yet" not in proof and "28 December 2026, 12:41 UTC" in proof
    assert kit.guest.get("/demo/connectors-proof.log").status_code == (200 if (ROOT / "demo/connectors-proof.json").exists() else 404) and kit.guest.get("/demo/credits.log").status_code == 404


def test_a_later_full_check_fills_the_gap_and_keeps_the_old_proof(tmp_path):
    for n in ("safety-proof", "pinecone-check"): [shutil.copy(ROOT / f"demo/{n}.{e}", tmp_path) for e in ("json", "log")]
    f = tmp_path / "connectors-proof.json"; (tmp_path / "connectors-proof.log").write_text("  ok    <i>\n"); p = {"at": "2026-12-30T01:02:03Z", "passed": True, "complete": True, **{k: {"main": 200, "copy": 403} for k in ("gemini", "box", "pinecone")}}
    f.write_text(json.dumps(p)); shell.proven.cache_clear(); n, t = shell.proven(tmp_path)
    assert n == "1 checks passed" and "28 December 2026, 12:41 UTC" in t and t.count("Not tested yet") == 2 and "not tested yet" not in t and t.count("Refused (403)") == 4 and "30 December 2026, 01:02 UTC" in t.split("<table")[0] and "28 December" not in t.split("<table")[0] and "<i>" not in t and t.index("The raw log") < t.index("Earlier runs") < t.index("The first proof, with an Undo")
    f.write_text(json.dumps({**p, "complete": False, **{k: {"main": 200} for k in ("gemini", "box", "pinecone")}})); shell.proven.cache_clear(); t = shell.proven(tmp_path)[1]; assert "Not tested yet" in t and "Only the main Sprite was asked" in t
    f.write_text(json.dumps({**p, "passed": False})); shell.proven.cache_clear(); assert "30 December" not in shell.proven(tmp_path)[1]; shell.proven.cache_clear()


def test_the_page_is_full_before_it_wakes(kit):  # noqa: F811
    page = kit.guest.get("/").text; assert json.loads((ROOT / "demo/ripple.json").read_text()) == Ripple(kit.k["demo"]).start()      # after a change: python scripts/dated.py
    assert "Opening the file" not in page and "Fix the wrong year (1938 → 1931)" in page and "1897–1973" in page and page.count("Scan this sample:") == 6
    undo = page.split('<section id="undo"')[1].split("</section>")[0]
    assert all(w in undo for w in ("Practice: recorded on one computer", "28 December 2026, 12:41 UTC", "rewound itself and came back", "same fingerprint, same version, same time", "That earlier batch was empty", "/demo/live-batch-undo.log", "originals stay in Box"))


WALK = r"""
const { chromium } = require('playwright'); const base = process.argv[2];
(async () => {
  const b = await chromium.launch(), is = (what, ok) => { if (!ok) throw new Error(what); }, all = [];
  const open = async (path, plan) => {                     // `plan` answers the nth request, or null lets it through
    const p = await b.newPage(); const seen = []; p.on('pageerror', e => { console.error(e); process.exit(1); }); await p.clock.install();
    await p.route('**' + path, async r => { const a = plan(seen.push(r.request().method()), r); a ? r.fulfill({ status: a[0], json: a[1] }) : r.continue(); }); return [p, seen];
  }; const down = [502, { error: 'x' }], step = async (p, n) => { for (let i = 0; i < n; i++) { await p.clock.runFor(1000); await new Promise(r => setTimeout(r, 25)); } };

  const box = async () => { const [p, n] = await open('/api/inside', k => k < 4 ? down : null); await p.goto(base); await p.waitForSelector('text=Box isn’t answering yet'); is('it says it is checking', await p.locator('#inside-box .badge').first().innerText() === 'Checking Box…' && /being checked/.test(await p.innerText('#box-line')));
    await step(p, 15); is('box was asked ' + n.length, n.length === 4); await step(p, 60); is('it went on asking', n.length === 4); };
  const boxGone = async () => { let up = false; const [p, n] = await open('/api/inside', () => up ? null : down); await p.goto(base); await p.waitForSelector('text=Box isn’t answering yet'); await step(p, 60); await p.waitForSelector('#inside-box >> text=Try again'); is('tries ' + n.length, n.length === 7); is('a saved copy, once Box failed', await p.innerText('#way-badge') === 'Saved copy' && await p.locator('#inside-box .badge').first().innerText() === 'Saved copy' && /couldn’t be confirmed/.test(await p.innerText('#box-line')));
    await step(p, 60); is('it polls', n.length === 7); up = true; await p.click('#inside-box >> text=Try again'); await step(p, 3); is('the button', n.length === 8); };
  const refused = async () => { const [p, n] = await open('/api/inside', () => [403, { error: 'x' }]); await p.goto(base); await p.waitForSelector('#inside-box >> text=Try again'); await step(p, 30); is('a refusal was asked again', n.length === 1); };
  const find = async () => { const [p, n] = await open('/api/similar/*', k => k < 3 ? [503, { error: 'x', retry: true }] : null); await p.goto(base); await p.waitForSelector('#box .print'); is('searched by itself', n.length === 0); await p.click('#similar-like'); await p.waitForSelector('#similar >> text=Trying again by itself'); await step(p, 8); await p.waitForSelector('.hit'); is('searches ' + n.length, n.length === 3); };
  const findNo = async () => { const [p, n] = await open('/api/similar/*', () => [503, { error: 'x', retry: false }]); await p.goto(base); await p.waitForSelector('#box .print'); await p.click('#similar-like'); await step(p, 30); is('a refused search was repeated', n.length === 1); };
  const findGone = async () => { const [p, n] = await open('/api/similar/*', () => [503, { error: 'x', retry: true }]); await p.goto(base); await p.waitForSelector('#box .print'); await p.click('#similar-like'); await p.waitForSelector('#similar >> text=Trying again by itself'); await step(p, 60); await p.waitForSelector('#similar >> text=Pinecone didn’t answer just now'); is('it is still there', n.length === 7 && await p.isEnabled('#similar-text')); };
  const back = async () => { const [p, n] = await open('/api/search', k => k < 3 ? [200, { search: false, soon: true }] : null); await p.route('**/api/state', async r => { const g = await r.fetch(); r.fulfill({ response: g, json: { ...await g.json(), search: false, search_soon: true } }); });
    await p.goto(base); await p.waitForSelector('#similar >> text=Trying again by itself'); is('off', await p.isDisabled('#similar-form button')); await step(p, 10); await p.waitForSelector('#similar-form input:enabled'); is('nothing to look for', await p.isDisabled('#similar-form button')); await p.fill('#similar-text', 'horse'); is('text is enough', await p.isEnabled('#similar-form button')); is('only looks', n.length === 3 && n.every(m => m === 'GET')); };
  const once = async () => { const [p, n] = await open('/api/scan/*/date', () => [503, { error: 'x' }]); await p.goto(base); await p.waitForSelector('#box .print'); await p.click('#go'); for (let i = 0; i < 40 && !n.length; i++) { await step(p, 1); await new Promise(r => setTimeout(r, 100)); } await step(p, 40); is('a Gemini run was repeated ' + n.length, n.length === 1); };
  const r = await Promise.allSettled([box, boxGone, refused, find, findNo, findGone, back, once].map(f => f().catch(e => { throw new Error(f.name + ': ' + e.message); }))); await b.close();
  const bad = r.filter(x => x.reason); if (bad.length) { console.error(bad.map(x => x.reason.message).join('\n')); process.exit(1); }
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_the_open_page_asks_again_and_then_stops(live, tmp_path):  # noqa: F811
    if not shutil.which("node") or subprocess.run(["node", "-e", "require('playwright')"], cwd=tmp_path, capture_output=True).returncode: pytest.skip("needs Node and Playwright")
    b, _ = live
    for _ in range(40):
        if b.go("/api/state")["search"]: break
        __import__("time").sleep(.25)
    f = tmp_path / "walk.js"; f.write_text(WALK); r = subprocess.run(["node", str(f), b.base], capture_output=True, text=True, timeout=100); assert r.returncode == 0, r.stderr
