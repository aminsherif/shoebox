"""Run the real smoke.sh with a pretend `fly` and `curl` in front of local processes.

This checks the script's own logic, both ways out of every check. It says nothing about whether Fly.io allows these things.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_live import Browser, live, up  # noqa: F401  (live is a fixture)

ROOT = Path(__file__).resolve().parents[1]
FLY = '''#!{py}
import os, subprocess, sys
a = sys.argv[1:]
if a[:2] == ["sprites", "exec"]:
    who = a[a.index("-s") + 1]; r = subprocess.run(a[a.index("--") + 1:], env={{**os.environ, "SPRITE": who}}, stdin=subprocess.DEVNULL); sys.exit(r.returncode)
if a[:2] == ["sprites", "network-policy"]: print('{{"rules": [{{"action": "deny", "domain": "*"}}]}}' if not {opennet} else '{{"rules": []}}'); sys.exit()
if a[:2] == ["sprites", "info"] and "grandma-review" in a and os.environ.get("NO_COPY"): sys.exit(1)
if a[0] == "sprites" and a[1] not in ("exec", "info", "network-policy"): print("CHANGED SOMETHING", *a)
if a[:2] == ["sprites", "info"] and "--json" in a: import json; print(json.dumps({{"name": "shoebox-main", "organization": "ada-lovelace", "url": "https://x"}}, indent=2)); sys.exit()
print("pretend fly:", *a)
'''
ENV = '''#!{py}
import json, os, sys
if sys.argv[1:3] == ["policy", "network"]: sys.stderr.write("" if {opennet} else "403 network_policy_read_only: The network policy can only be changed through the Sprites API."); sys.exit(0 if {opennet} else 1)
if sys.argv[1:3] == ["connectors", "find"]:
    main = sys.argv[3] in ("{archive}".split() + ["gemini"]) and (os.environ.get("SPRITE") == "shoebox-main" or {leaky})
    print(json.dumps({{"match": "connected", "connector": {{"gateway_base_url": "http://sprite.internal/v1/gateway/" + sys.argv[3] + "/c1"}}}} if main else {{"match": "restricted"}}))
'''
CURL = '''#!{py}
import json, os, pathlib, sys
a = sys.argv[1:]; data = pathlib.Path("{data}")
if any("sprite.internal" in x for x in a): print(("404" if "no-such-file" in a[-1] else "200") if os.environ.get("SPRITE") == "shoebox-main" or {leaky} else "403", end=""); sys.exit()
if os.environ.get("NO_START") and any("/api/session/start" in x for x in a): print('{{"error":"I could not save a checkpoint"}}'); sys.exit()
if any("example.com" in x for x in a): print("200" if {opennet} else "000", end=""); sys.exit()
if any("t3." in x for x in a): print("200" if {public} else "403", end=""); sys.exit()
try: urls = json.loads((data / "platform.json").read_text()).get("local_urls", {{}})
except Exception: urls = {{}}
urls["shoebox-main"] = "{base}"
for i, x in enumerate(a):
    for n, u in urls.items(): x = x.replace("https://http--" + n + "--default--ada-lovelace.sprites.app", u)
    a[i] = x
os.execv("{curl}", ["curl", *a])
'''


def smoke(live, leaky=False, archive="box", public=False, script="smoke.sh", opennet=False, args=(), before=()):
    b, tmp = live; bin = tmp / "bin"; bin.mkdir()
    app = tmp / "app"; app.mkdir(); (app / "data").symlink_to(tmp / "data")
    for n, t in (("fly", FLY), ("sprite-env", ENV), ("curl", CURL)):
        (bin / n).write_text(t.format(py=sys.executable, data=tmp / "data", base=b.base, curl=shutil.which("curl"), leaky=leaky, archive=archive, public=public, opennet=opennet)); (bin / n).chmod(0o755)
    work = tmp / "repo"; work.mkdir(); shutil.copytree(ROOT / "scripts", work / "scripts"); (work / "demo/table").mkdir(parents=True)
    from conftest import fake_print, on_table
    from shoebox.imaging import to_jpeg
    (work / "demo/table/a.jpg").write_bytes(to_jpeg(on_table(fake_print())[0]))
    (work / "shoebox").mkdir(); shutil.copy(ROOT / "shoebox/config.py", work / "shoebox")
    for n, t in dict(before).items(): (work / "demo" / n).write_text(t)
    r = subprocess.run(["bash", f"scripts/{script}", *args], cwd=work, capture_output=True, text=True, timeout=110,
                       env={**os.environ, "PATH": f"{bin}:{os.environ['PATH']}", "SHOEBOX_PASSCODE": "shoebox", "SHOEBOX_APP": str(app), "SHOEBOX_ORG": "personal"})
    print(r.stdout, r.stderr)
    if args: return r, {f.name: f.read_text() for f in (work / "demo").glob("*proof*")}
    if script == "prove.sh": return r, json.loads((work / "demo/safety-proof.json").read_text()), (work / "demo/safety-proof.log").read_text()
    return r, json.loads((tmp / "data" / "platform.json").read_text())


def test_smoke_passes(live):
    r, modes = smoke(live)
    assert r.returncode == 0 and "FAIL" not in r.stdout and "Everything passed" in r.stdout, r.stdout + r.stderr
    assert modes == {"undo": "restore", "review": "fork"} and "main gets 200, the copy gets 403" in r.stdout


@pytest.mark.parametrize("live", [{"SHOEBOX_LOCAL_ARCHIVE": "tigris"}], indirect=True)
def test_smoke_with_tigris(live):
    r, modes = smoke(live, archive="tigris")
    assert r.returncode == 0 and "FAIL" not in r.stdout and modes == {"undo": "restore", "review": "fork"}, r.stdout + r.stderr
    assert "Tigris took the raw capture" in r.stdout and "same tigris address: main gets 200, the copy gets 403" in r.stdout and r.stdout.count("a stranger gets 403") == 3


@pytest.mark.parametrize("live", [{"SHOEBOX_LOCAL_ARCHIVE": "tigris"}], indirect=True)
def test_smoke_notices_a_public_bucket_and_a_leaky_copy(live):
    r, modes = smoke(live, archive="tigris", leaky=True, public=True)
    assert r.returncode == 1 and "ANYONE CAN READ THE BUCKET" in r.stdout and "the copy may be able to use tigris" in r.stdout and modes["review"] == "readonly"


@pytest.mark.parametrize("live", [{"SHOEBOX_LOCAL_ARCHIVE": "none"}], indirect=True)
def test_smoke_with_no_archive(live):
    r, _ = smoke(live, archive="neither")
    assert r.returncode == 1 and "neither Box nor Tigris is connected" in r.stdout and "Files go to no archive yet" in r.stdout


def test_smoke_notices_a_copy_that_can_reach_box(live):
    r, modes = smoke(live, leaky=True)
    assert r.returncode == 1 and "the copy may be able to use box" in r.stdout and modes["review"] == "readonly"


@pytest.mark.parametrize("live", [{"SHOEBOX_TEST_FAIL": "fork"}], indirect=True)
def test_smoke_falls_back_when_forking_fails(live):
    r, modes = smoke(live)
    assert r.returncode == 1 and modes == {"undo": "restore", "review": "readonly"}, r.stdout + r.stderr


@pytest.mark.parametrize("live", [{"SHOEBOX_TEST_FAIL": "restore"}], indirect=True)
def test_smoke_falls_back_when_restoring_fails(live):
    r, modes = smoke(live)
    assert r.returncode == 1 and modes["undo"] == "fork" and "is up at" in r.stdout and '"role":"main"' not in r.stderr, r.stdout + r.stderr


@pytest.mark.parametrize("live", [{"SHOEBOX_LOCAL_ARCHIVE": "box"}], indirect=True)
@pytest.mark.parametrize("leaky,had_one", [(False, False), (False, True), (True, False)])
def test_the_safety_proof(live, leaky, had_one):
    b, tmp = live; b.scan(1); b.go("/api/session/end", {}); old = "Shoebox/Finished/1980s/from before Box.jpg"
    if had_one:                                                                                             # a file that went to Tigris before Box was connected
        import sqlite3
        with sqlite3.connect(tmp / "data/catalog.sqlite3") as c: c.execute("insert into stored values('tigris',?,'[\"Finished\", \"1980s\"]','from before Box.jpg',1,null,'2026')", ("tigris:" + old,))
    url = b.go("/api/review/create", {})["url"] if had_one else None; had = b.go("/api/state")["family"]
    r, got, log = smoke(live, archive="tigris box", leaky=leaky, script="prove.sh"); s = b.go("/api/state")
    assert r.returncode == int(leaky) and got["passed"] is not leaky and ("FAIL" in log) is leaky, r.stdout + r.stderr
    assert (s["review"] or {}).get("url") == url and s["family"] == had and s["batch"]["changes"] == 1      # her own copy is left alone, one made for the test is gone, and the last batch can still be undone
    want = {"main": 200, "copy": 200 if leaky else 403}; assert got["gemini"] == got["box"] == want and f"box: the main Sprite {'got' if leaky else 'gets'} 200" in log
    assert got["tigris"] == (want if had_one else {"main": 404, "copy": 404 if leaky else 403})            # with no old file there, the bucket's own "no such file" is enough
    assert "pinecone" not in got and "pinecone is not connected to the main Sprite" in log
    assert got["undo"] == {"original_unchanged": True} and got["duplicate"] == 409 and "the original in Box is unchanged" in log and "undid an empty batch" in log and "refuses a second file" in log
    for private in ("local-bucket", "/r/", "Finished", "Raw captures", "sprite.internal", "c1"): assert private not in log


@pytest.mark.parametrize("live", [{"SHOEBOX_LOCAL_ARCHIVE": "box"}], indirect=True)
def test_the_safety_proof_with_pinecone(live):
    b, _ = live; b.scan(1); b.go("/api/session/end", {}); r, got, log = smoke(live, archive="tigris box pinecone", script="prove.sh")
    assert r.returncode == 0 and got["pinecone"] == {"main": 200, "copy": 403} and "pinecone: the main Sprite gets 200, the copy gets 403" in log, r.stdout + r.stderr


def test_the_proof_never_undoes_the_familys_own_batch(live, monkeypatch):
    b, tmp = live; b.scan(1); b.go("/api/session/end", {}); monkeypatch.setenv("NO_START", "1")             # the checkpoint for the empty batch fails
    r, got, log = smoke(live, archive="tigris box", script="prove.sh"); s = b.go("/api/state")
    assert r.returncode == 1 and got["passed"] is False and "it did not start" in log and [p["caption"] for p in s["family"]] == ["Photo 1"] and not s["undone"]


OLD = {"safety-proof.json": "the old proof", "safety-proof.log": "the old log"}


@pytest.mark.parametrize("live", [{"SHOEBOX_LOCAL_ARCHIVE": "box"}], indirect=True)
@pytest.mark.parametrize("copy,leaky,before", [(False, False, False), (False, False, True), (True, False, False), (True, True, False)])
def test_asking_only_the_connectors_changes_nothing(live, copy, leaky, before, monkeypatch):
    b, tmp = live; b.scan(1); b.go("/api/session/end", {}); monkeypatch.setenv("SHOEBOX_NAP", "0")
    if copy: b.go("/api/review/create", {})
    else: monkeypatch.setenv("NO_COPY", "1")
    was, boot = b.go("/api/state"), b.go("/api/health")["boot"]; full = {"connectors-proof.json": '{"complete": true}\n', "connectors-proof.log": "her side too\n"} if before else {}
    r, got = smoke(live, archive="tigris box pinecone", leaky=leaky, script="prove.sh", args=("--connectors-only",), before={**OLD, **full}); s = b.go("/api/state")
    assert r.returncode == int(leaky) and "CHANGED SOMETHING" not in r.stdout and {k: got[k] for k in OLD} == OLD, r.stdout + r.stderr       # the whole proof stays as it is
    assert b.go("/api/health")["boot"] == boot and s["batch"] == was["batch"] and s["family"] == was["family"] and (s["review"] or {}).get("url") == (was["review"] or {}).get("url") and bool(s["review"]) is copy
    if leaky: assert len(got) == 2 and "nothing was saved" in r.stdout; return
    if before: assert {k: got[k] for k in full} == full and "that one is kept" in r.stdout; return                                         # a look at one side never hides a look at both
    p, log = json.loads(got["connectors-proof.json"]), got["connectors-proof.log"]; want = {"main": 200, "copy": 403} if copy else {"main": 200}
    assert p["passed"] and p["complete"] is copy and p["pinecone"] == p["box"] == p["gemini"] == want and ("was NOT tested" in log) is not copy and "no bucket is remembered" in log
    for private in ("sprite.internal", "c1", "/r/", "local-bucket"): assert private not in got["connectors-proof.json"] + log


def test_the_proof_waits_for_an_open_batch(live):
    b, tmp = live; b.scan(1)
    with pytest.raises(FileNotFoundError): smoke(live, archive="tigris box", script="prove.sh")             # it stops before it writes anything
    assert len(b.go("/api/state")["family"]) == 1


def test_turning_the_weekly_check_on(tmp_path):
    bin = tmp_path / "bin"; bin.mkdir(); log = tmp_path / "log"
    (bin / "fly").write_text("#!/bin/sh\nexit 0\n"); (bin / "curl").write_text(f'#!/bin/sh\ncat >> {log}.in\necho "$@" >> {log}\nprintf \'{{"data":{{"next_run_at":"2027-01-03T06:17:00Z","last_error":null}}}}\\n%s\' "$CODE"\n')
    for f in bin.iterdir(): f.chmod(0o755)
    run = lambda *a, code="200", **env: subprocess.run(["bash", str(ROOT / "scripts/weekly.sh"), *a], capture_output=True, text=True, timeout=30, env={**os.environ, "PATH": f"{bin}:{os.environ['PATH']}", "CODE": code, "SPRITES_TOKEN": "tok-secret", "SHOEBOX_MAIN": "shoebox-main", **env})
    r = run(); assert r.returncode == 0 and "Next run: 2027-01-03T06:17:00Z" in r.stdout, r.stdout + r.stderr
    said = log.read_text(); body = json.loads(said[said.index('{"when"'):said.index("} -w") + 1]); assert body["when"] == {"type": "cron", "expression": "17 9 * * SUN", "timezone": "Africa/Addis_Ababa"} and body["action"]["argv"][2].endswith("-m shoebox weekly")
    assert "/v1/sprites/shoebox-main/automations/weekly-questions" in said and "tok-secret" not in said + r.stdout and "tok-secret" in (tmp_path / "log.in").read_text()
    assert run("off", code="204").returncode == 0 and "no weekly check" in run("status", code="404").stdout and run(code="401").returncode == 1 and run(SHOEBOX_WHEN='"; rm').returncode == 1


def test_nothing_secret_is_tracked():
    names = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
    assert not [n for n in names if n.startswith("data") or n.endswith((".env", ".key", "secret"))]


DEPLOY_FLY = '''#!{py}
import subprocess, sys
a = sys.argv[1:]; open("{log}", "a").write(" ".join(a) + "\\n")
if a[:2] == ["sprites", "info"] and "--json" in a: print('{{"name":"shoebox-main","organization":"ada-lovelace","url":"https://x"}}')
if a[:2] == ["sprites", "exec"]:
    c = a[a.index("--") + 1:]
    if "--stdin" in a: sys.stdin.buffer.read()
    if "config.json" in c[-1]: sys.exit(subprocess.run(c, stdin=subprocess.DEVNULL).returncode)
    if "shelf.report" in c[-1]: print("  Tigris is connected"); sys.exit(0)
'''


@pytest.fixture
def deploy(tmp_path):
    bin = tmp_path / "bin"; bin.mkdir(); app = tmp_path / "app"; (app / ".venv/bin").mkdir(parents=True); (app / "shoebox").symlink_to(ROOT / "shoebox")
    log = tmp_path / "log"; work = tmp_path / "repo"; work.mkdir(); shutil.copytree(ROOT / "scripts", work / "scripts"); (work / "demo").mkdir(); (work / "shoebox").mkdir(); (work / "requirements.txt").touch(); (work / "demo/photos.json").write_text("[]")
    for f, t in ((bin / "fly", DEPLOY_FLY.format(py=sys.executable, log=log)), (bin / "curl", f'#!/bin/sh\necho "$@" >> {log}\necho \'{{"ok":true,"role":"main"}}\'\n'), (app / ".venv/bin/python", f'#!/bin/sh\nexec {sys.executable} "$@"\n')): f.write_text(t); f.chmod(0o755)
    def run(**env):
        r = subprocess.run(["bash", "scripts/deploy.sh"], cwd=work, capture_output=True, text=True, timeout=60, env={**os.environ, "PATH": f"{bin}:{os.environ['PATH']}", "SHOEBOX_APP": str(app), **env})
        f = app / "data/config.json"; return r, json.loads(f.read_text()) if f.exists() else None, log.read_text() if log.exists() else ""
    return run


def test_deploy_uses_the_real_address_and_remembers_the_bucket(deploy):
    r, c, log = deploy(SHOEBOX_BUCKET="ada-shoebox-1")
    assert r.returncode == 0, r.stdout + r.stderr
    assert c["org"] == "ada-lovelace" and c["tigris_bucket"] == "ada-shoebox-1" and c["owner_hash"] and c["spend"] == "4.50"
    assert "https://http--shoebox-main--default--ada-lovelace.sprites.app/api/health" in log and "--default--personal" not in log and "create -o ada" not in log
    r, again, _ = deploy(); assert r.returncode == 0 and again == c                                    # nothing to type the second time


def test_deploy_refuses_a_bad_bucket_name(deploy):
    r, c, _ = deploy(SHOEBOX_BUCKET="My Bucket'"); assert r.returncode == 1 and "can't be a bucket name" in r.stderr and c is None
