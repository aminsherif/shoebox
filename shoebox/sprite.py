"""What Shoebox may ask of its own computer: save, rewind, copy, and throw a copy away.

On a Sprite there are two ways in, both without a token: the machine's own socket with a service grant (`sprite.fork`
and friends), and the `sprite-env` command. The socket is tried first, since it lets us choose the checkpoint's name.
smoke.sh shows which of these an account allows. Sources: Sprites 2 docs, "Internal network" and "Forking and templates".
"""
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path


class SpriteError(Exception):
    def __init__(self, message, status=None): super().__init__(message); self.status = status


class Awake:
    @contextmanager
    def held(self, every=240):
        """Stay awake until a long job is done, however long it takes. Each hold is five minutes and is renewed after four, so
        the Sprite can fall asleep soon after the job ends, or if this program dies."""
        done = threading.Event(); self.awake(5)
        def renew():
            while not done.wait(every): self.awake(5)
        threading.Thread(target=renew, daemon=True).start()
        try: yield
        finally: done.set()


class _Conn(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); self.sock.settimeout(120); self.sock.connect("/.sprite/api.sock")


class RealSprite(Awake):
    label = "a Sprite"

    def __init__(self, cfg): self.cfg = cfg; self.current = None      # the name we run under, set from the web address

    @property
    def me(self): return self.current or self.cfg.main_name

    def control(self, name, action, body, tries=5):
        for n in range(tries):
            c = _Conn("sprite")
            try:
                c.request("POST", f"/v1/sprites/{name}/control/{action}", json.dumps(body), {"Content-Type": "application/json"})
                r = c.getresponse(); status, text = r.status, r.read().decode(errors="replace")
            except OSError as e: raise SpriteError(f"{action}: {e}") from None
            finally: c.close()
            # Some answers are a stream whose status is 200 even when the last line is an error.
            bad = None
            for line in text.splitlines():
                try: m = json.loads(line.removeprefix("data:").strip())
                except ValueError: continue
                if isinstance(m, dict) and (m.get("type") == "error" or m.get("event") == "error"): bad = json.dumps(m)[:300]
            if status < 300 and not bad: return text
            said = bad or text[:300]
            busy = status in (429, 502, 503, 504) or any(w in said for w in ("fork_source_busy", "name_being_deleted", "storage_busy", "rate_limited"))
            if busy and n < tries - 1: time.sleep(2 * (n + 1)); continue
            raise SpriteError(f"{action} {name}: {status} {said}", status)

    def _env(self, *args, timeout=120):
        try: r = subprocess.run(["sprite-env", *args], capture_output=True, text=True, timeout=timeout)
        except (OSError, subprocess.SubprocessError) as e: raise SpriteError(f"sprite-env {args[0]}: {e}") from None
        if r.returncode: raise SpriteError(f"sprite-env {' '.join(args[:2])}: {(r.stderr or r.stdout).strip()[:300]}")
        return r.stdout

    def awake(self, minutes=5):
        """Hold the Sprite awake through a long job. It sleeps by itself when the hold ends."""
        try: self._env("keep-awake", "--for", f"{minutes}m", timeout=10)
        except SpriteError as e: print("keep-awake:", e, flush=True)

    def checkpoint(self, name):
        os.sync()
        try: self.control(self.me, "checkpoint", {"checkpoint_id": name}); return {"id": name, "via": "socket"}
        except SpriteError as first:
            out = self._env("checkpoints", "create", "--comment", name)
            m = re.search(r"\bv\d+\b", out)
            if not m: m = next((x for l in self._env("checkpoints", "list").splitlines() if name in l for x in [re.search(r"\bv\d+\b", l)] if x), None)
            if not m: raise SpriteError(f"saved, but I could not read the checkpoint's name ({first})") from None
            return {"id": m[0], "via": "sprite-env"}

    def restore(self, point):
        """Rewind this very machine. If it works, this process is stopped and never returns from here."""
        ways = [lambda: self.control(self.me, "restore", {"checkpoint_id": point["id"]}), lambda: self._env("checkpoints", "restore", point["id"])]
        if point["via"] == "sprite-env": ways.reverse()
        wrong = []
        for w in ways:
            try: w(); time.sleep(90)                     # accepted, so the machine is about to go down
            except SpriteError as e: wrong.append(str(e))
            else: wrong.append("accepted, but nothing happened for 90 seconds")
        raise SpriteError("; ".join(wrong))

    def fork(self, point, new):
        self.control(self.me, "fork", {"checkpoint_id": point["id"], "new_sprite_name": new}, tries=10)

    def destroy(self, name):
        """Only ever a copy. The main machine's grants would let it remove itself, so the names are checked here."""
        if name not in (self.cfg.review_name, self.cfg.fallback_name, self.cfg.main_name) or name == self.me: raise SpriteError("that is not a copy")
        try: self.control(name, "destroy", {})
        except SpriteError as e:
            if e.status != 404: raise


class LocalSprite(Awake):
    """Stand-in: a checkpoint is a copy of the data folder, a rewind restarts this process, a fork is a second process."""
    label = "folders standing in for Sprites"

    def __init__(self, cfg, restart=True):
        self.cfg, self.restart, self.forks, self.log, self.fail = cfg, restart, {}, [], set(filter(None, os.environ.get("SHOEBOX_TEST_FAIL", "").split(",")))
        self.points = cfg.data.parent / (cfg.data.name + "-checkpoints"); self.current = cfg.local_name

    @property
    def me(self): return self.current

    def _try(self, what):
        self.log.append(what)
        if what in self.fail: raise SpriteError(f"{what} was refused (test)")

    def awake(self, minutes=5): self._try("awake")

    def checkpoint(self, name):
        self._try("checkpoint"); shutil.copytree(self.cfg.data, self.points / name); return {"id": name, "via": "local"}

    def restore(self, point):
        self._try("restore")
        src = self.points / point["id"]
        if not src.is_dir(): raise SpriteError("there is no such checkpoint")
        for p in self.cfg.data.iterdir(): shutil.rmtree(p) if p.is_dir() else p.unlink()
        shutil.copytree(src, self.cfg.data, dirs_exist_ok=True)
        if self.restart: sys.stdout.flush(); os.execv(sys.executable, [sys.executable, "-m", "shoebox"])

    def fork(self, point, new):
        self._try("fork")
        data = self.cfg.data.parent / f"{self.cfg.data.name}-fork-{new}"
        if data.exists(): shutil.rmtree(data)
        shutil.copytree(self.points / point["id"], data)
        with socket.socket() as s: s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
        env = {**os.environ, "SHOEBOX_DATA": str(data), "SHOEBOX_LOCAL_NAME": new, "SHOEBOX_PORT": str(port), "SHOEBOX_BASE_URL": f"http://127.0.0.1:{port}", "SHOEBOX_HOST": "127.0.0.1"}
        p = subprocess.Popen([sys.executable, "-m", "shoebox"], env=env, cwd=str(Path(__file__).resolve().parents[1]))
        (self.cfg.data.parent / f"{self.cfg.data.name}-{new}.pid").write_text(str(p.pid))
        urls = {**self.cfg.load_platform().get("local_urls", {}), new: f"http://127.0.0.1:{port}"}
        (self.cfg.data / "platform.json").write_text(json.dumps({**self.cfg.platform, "local_urls": urls})); self.cfg.load_platform()

    def destroy(self, name):
        self._try("destroy")
        f = self.cfg.data.parent / f"{self.cfg.data.name}-{name}.pid"
        if f.exists():
            try: os.kill(int(f.read_text()), 15)
            except (ProcessLookupError, ValueError): pass
            f.unlink()


def make(cfg): return RealSprite(cfg) if cfg.backend == "sprite" else LocalSprite(cfg)
