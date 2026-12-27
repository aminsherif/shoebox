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
print("pretend fly:", *a)
'''
ENV = '''#!{py}
import json, os, sys
if sys.argv[1:3] == ["connectors", "find"]:
    main = os.environ.get("SPRITE") == "shoebox-main" or {leaky}
    print(json.dumps({{"match": "connected", "connector": {{"gateway_base_url": "http://sprite.internal/v1/gateway/" + sys.argv[3] + "/c1"}}}} if main else {{"match": "restricted"}}))
'''
CURL = '''#!{py}
import json, os, pathlib, sys
a = sys.argv[1:]; data = pathlib.Path("{data}")
if any("sprite.internal" in x for x in a): print("200" if os.environ.get("SPRITE") == "shoebox-main" or {leaky} else "403", end=""); sys.exit()
try: urls = json.loads((data / "platform.json").read_text()).get("local_urls", {{}})
except Exception: urls = {{}}
urls["shoebox-main"] = "{base}"
for i, x in enumerate(a):
    for n, u in urls.items(): x = x.replace("https://http--" + n + "--default--personal.sprites.app", u)
    a[i] = x
os.execv("{curl}", ["curl", *a])
'''


def smoke(live, leaky=False):
    b, tmp = live; bin = tmp / "bin"; bin.mkdir()
    app = tmp / "app"; app.mkdir(); (app / "data").symlink_to(tmp / "data")
    for n, t in (("fly", FLY), ("sprite-env", ENV), ("curl", CURL)):
        (bin / n).write_text(t.format(py=sys.executable, data=tmp / "data", base=b.base, curl=shutil.which("curl"), leaky=leaky)); (bin / n).chmod(0o755)
    work = tmp / "repo"; work.mkdir(); shutil.copytree(ROOT / "scripts", work / "scripts"); (work / "demo/table").mkdir(parents=True)
    from conftest import fake_print, on_table
    from shoebox.imaging import to_jpeg
    (work / "demo/table/a.jpg").write_bytes(to_jpeg(on_table(fake_print())[0]))
    r = subprocess.run(["bash", "scripts/smoke.sh"], cwd=work, capture_output=True, text=True, timeout=110,
                       env={**os.environ, "PATH": f"{bin}:{os.environ['PATH']}", "SHOEBOX_PASSCODE": "shoebox", "SHOEBOX_APP": str(app), "SHOEBOX_ORG": "personal"})
    print(r.stdout, r.stderr); return r, json.loads((tmp / "data" / "platform.json").read_text())


def test_smoke_passes(live):
    r, modes = smoke(live)
    assert r.returncode == 0 and "FAIL" not in r.stdout and "Everything passed" in r.stdout, r.stdout + r.stderr
    assert modes == {"undo": "restore", "review": "fork"} and "main gets 200, the copy gets 403" in r.stdout


def test_smoke_notices_a_copy_that_can_reach_box(live):
    r, modes = smoke(live, leaky=True)
    assert r.returncode == 1 and "the copy may be able to use Box" in r.stdout and modes["review"] == "readonly"


@pytest.mark.parametrize("live", [{"SHOEBOX_TEST_FAIL": "fork"}], indirect=True)
def test_smoke_falls_back_when_forking_fails(live):
    r, modes = smoke(live)
    assert r.returncode == 1 and modes == {"undo": "restore", "review": "readonly"}, r.stdout + r.stderr


@pytest.mark.parametrize("live", [{"SHOEBOX_TEST_FAIL": "restore"}], indirect=True)
def test_smoke_falls_back_when_restoring_fails(live):
    r, modes = smoke(live)
    assert r.returncode == 1 and modes["undo"] == "fork" and "is up at" in r.stdout and '"role":"main"' not in r.stderr, r.stdout + r.stderr


def test_nothing_secret_is_tracked():
    names = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
    assert not [n for n in names if n.startswith("data") or n.endswith((".env", ".key", "secret"))]
