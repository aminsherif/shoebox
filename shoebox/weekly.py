"""The weekly check, as a command:  python -m shoebox weekly

A Sprites schedule wakes the Sprite and runs this. It asks the program that is already running to prepare up to three questions
for Grandma, then ends, and the Sprite falls asleep by itself. A schedule may be copied along with a Sprite, so this first
looks at which computer it is on. On Grandma's copy it stops here, and the copy's own server refuses the request as well."""
import json
import os
import time
import urllib.error
import urllib.request

from itsdangerous import URLSafeTimedSerializer

from . import config


def run() -> int:
    cfg = config.load()
    if (cfg.data / "review.json").exists(): print("weekly: this is Grandma's copy, so there is nothing to do here"); return 0
    if (cfg.data / "retired.json").exists(): print("weekly: this computer was replaced by an Undo, so there is nothing to do here"); return 0
    ticket = lambda: URLSafeTimedSerializer((cfg.data / "secret").read_text(), salt="weekly").dumps("weekly")       # proves this runs on the same machine
    for n in range(30):                                            # the server may still be starting after a cold wake
        try:
            q = urllib.request.Request(f"http://127.0.0.1:{os.environ.get('SHOEBOX_PORT', cfg.port)}/api/weekly", b"{}", {"X-Shoebox": "1", "X-Weekly": ticket(), "Content-Type": "application/json"})
            with urllib.request.urlopen(q, timeout=120) as r: got = json.loads(r.read())
            print(f"weekly: {len(got['items'])} questions are ready for Grandma"); return 0
        except urllib.error.HTTPError as e: print("weekly: refused,", e.code); return 1
        except (FileNotFoundError, urllib.error.URLError, OSError): time.sleep(2)
    print("weekly: Shoebox isn't answering"); return 1
