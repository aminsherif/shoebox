"""Starts the program. The port opens at once and the front page goes out from plain files, while Flask, the image libraries and the
catalog load behind it. That takes a few seconds on a Sprite that was asleep and had to start again. Anything else waits its turn."""
import os
import re
import threading
import traceback
from pathlib import Path

from . import config, shell

WAITING = 6                        # requests that may wait for the program. Two of the eight threads stay free for the page itself
PICTURE = re.compile(r"/demo/(thumb|small)/([a-z0-9-]{1,60}\.jpg)")
HERO = re.compile(r"/static/((?:hero|calendar|undo)\.webp)")
FONT = re.compile(r"/static/fonts/([A-Za-z0-9-]{1,80}\.woff2)")


class Door:
    """A WSGI program that stands in front of the real one until that is ready, and then only passes requests on."""
    def __init__(self, cfg): self.cfg, self.app = cfg, None; self.ready = threading.Event(); self.room = threading.BoundedSemaphore(WAITING)

    def open(self, app): self.app = app; self.ready.set()

    def __call__(self, env, start):
        if not self.ready.is_set():
            if got := self.early(env):
                head, body = got; start("200 OK", [*{**shell.SAFE, **head, "Content-Length": str(len(body))}.items()]); return [body]
            waited = False
            if self.room.acquire(blocking=False):
                try: waited = self.ready.wait(60)
                finally: self.room.release()
            if not waited and not self.ready.is_set():
                body = b'{"error":"Shoebox is waking up. Please try again in a few seconds.","waking":true}'
                start("503 Service Unavailable", [("Content-Type", "application/json"), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("Retry-After", "2"), *shell.SAFE.items()]); return [body]
        return self.app(env, start)

    def early(self, env):
        """The front page and its files. Not on Grandma's copy, on a computer Shoebox has left, or on the vault's internal port: there
        the program itself has to say who may see what."""
        cfg, path = self.cfg, env.get("PATH_INFO", "")
        if env["REQUEST_METHOD"] != "GET" or (cfg.data / "review.json").exists() or (cfg.data / "retired.json").exists(): return None
        if cfg.role == "vault" and env.get("SERVER_PORT") == str(cfg.vault_port): return None
        if path == "/": return shell.front(cfg, cfg.base_url if cfg.role == "web" and cfg.base_url else cfg.public_url(cfg.web_name if cfg.role == "web" else cfg.main_name), shell.here(cfg), env.get("HTTP_ACCEPT_ENCODING", ""))
        if path == "/favicon.ico": path = "/static/favicon.svg"
        if path.startswith("/static/") and (got := shell.text(path[8:], env.get("HTTP_ACCEPT_ENCODING", ""))): return got
        if m := HERO.fullmatch(path): return {"Content-Type": "image/webp", "Cache-Control": "public, max-age=300"}, (config.HERE / "static" / m[1]).read_bytes()
        for want, root, kind in ((PICTURE, cfg.demo, "image/jpeg"), (FONT, config.HERE / "static", "font/woff2")):
            if m := want.fullmatch(path):
                f = Path(root, m[1], m[2]) if want is PICTURE else Path(root, "fonts", m[1])
                if f.is_file(): return {"Content-Type": kind, "Cache-Control": "public, max-age=86400" if want is PICTURE else "public, max-age=300"}, f.read_bytes()


def main():
    from waitress import serve
    cfg = config.load(); door = Door(cfg)

    def load():
        try:
            if cfg.role == "web": from . import web; door.open(web.create(cfg)); boot = "none"
            else:
                from . import server; app = server.create(cfg); door.open(app); boot = server.BOOT
                if not any((cfg.data / n).exists() for n in ("review.json", "retired.json")): app.shoebox["similar"].soon(family=False)      # once after a deploy: the samples go into the search index
            print(f"Shoebox is ready on port {cfg.port} ({cfg.role or 'one computer'}, {cfg.backend}, boot {boot}, pid {os.getpid()})", flush=True)
        except BaseException: traceback.print_exc(); os._exit(1)      # so that the service starts it again, as when it fails without the door

    threading.Thread(target=load, daemon=True).start()
    listen = " ".join(f"{cfg.host}:{p}" for p in ([cfg.port, cfg.vault_port] if cfg.role == "vault" else [cfg.port]))      # the vault has a second, internal port for the front door
    serve(door, listen=listen, threads=16 if cfg.role == "web" else 8, max_request_body_size=2 * cfg.max_upload + 200_000, ident="shoebox")
