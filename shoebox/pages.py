"""The pages that need no catalog and no connector: the front page, the samples, the sample timeline and the proof. The front door
(web.py) serves them by itself, and so does the whole program when it runs on one Sprite."""
from flask import Response, jsonify, request, send_file, send_from_directory

from . import config, shell
from .archive import Refused
from .demo import Demo
from .inside import Inside
from .ripple import Ripple

DAY = 86400


def safe(r):
    """The headers every answer gets."""
    for k, v in shell.SAFE.items(): r.headers[k] = v
    if request.path.startswith(("/r/", "/try/grandma")): r.headers["Content-Security-Policy"] += "; media-src 'self' blob:"      # so that she can listen to her own recording
    if request.path.startswith("/api/") or request.path == "/": r.headers["Cache-Control"] = "no-store"
    return r


def body():
    b = request.get_json(silent=True)
    if not isinstance(b, dict): raise Refused("I didn't understand that.", 400)
    return b


def public(app, cfg, site, here, demo=None, find=None):
    """`site` gives the page's own address, and `here` is the line about where it runs."""
    demo = demo or Demo(cfg.demo); ripple = Ripple(demo); inside = Inside(demo)

    @app.get("/")
    def home(): head, b = shell.front(cfg, site(), here, request.headers.get("Accept-Encoding", "")); return Response(b, headers=head)

    @app.get("/demo/inside.json")
    def inside_saved(): return jsonify(**inside.view())

    @app.get("/try/grandma")
    def try_grandma():
        """A sample page. No Sprite is copied here. The table of who may use what is only filled in from a proof that passed."""
        page = (config.HERE / "static" / "try.html").read_text(encoding="utf-8"); got = shell.records(demo.root)
        rows = "".join(f'<tr role="row"><th role="rowheader" scope="row">{name}</th>{shell.cell(got, k, "main")}{shell.cell(got, k, "copy")}</tr>' for k, name, _ in shell.ASKED); who, top = shell.refused(got), shell.newest(got)
        page = page.replace("{{rows}}", rows).replace("{{check}}", f'<p>On {shell.when(got[top][0]["at"])}, a real copy of Shoebox was refused by {who}. <a href="/demo/{top}.log">See the record</a>.</p>' if who else "")
        return Response(page, mimetype="text/html")

    @app.get("/api/try/grandma")
    def try_grandma_photos(): return jsonify(photos=demo.for_grandma(), names=[], can_fix=True, sample=True, proof=demo.proof())

    @app.get("/api/ripple")
    def ripple_start(): return jsonify(ripple.start())

    @app.post("/api/ripple")
    def ripple_run():
        """The sample timeline. Nothing is kept: the page sends the file as it was and as it is now."""
        b = body(); return jsonify(ripple.run(b.get("was"), b.get("text"), b.get("approve") is True))

    @app.post("/api/learn")
    def learn(): b = body(); return jsonify(**ripple.learn(b.get("id"), b.get("said"), find), stand_in=cfg.backend == "local")      # practice with the public samples. It never reads the family's catalog or writes anything

    @app.get("/static/<path:name>")
    def static_file(name):
        if not (got := shell.text(name, request.headers.get("Accept-Encoding", ""))): return send_from_directory(config.HERE / "static", name, max_age=300)
        r = Response(got[1], headers=got[0]); r.add_etag(); return r.make_conditional(request)

    @app.get("/favicon.ico")
    def icon(): return static_file("favicon.svg")      # browsers ask for this by themselves on a page that names no icon, like a log

    @app.get("/demo/<kind>/<id>.jpg")
    def demo_file(kind, id):
        if kind not in ("thumb", "photo", "table", "small"): raise Refused("No such picture.", 404)
        return send_file(cfg.demo / kind / f"{demo.get(id)['id']}.jpg", max_age=DAY)

    @app.get("/demo/safety-proof.log")
    def demo_proof():
        if not demo.proof(): raise Refused("There is no saved proof yet.", 404)
        return send_file(cfg.demo / "safety-proof.log", mimetype="text/plain")

    @app.get("/demo/<any('fork-proof', 'connectors-proof', 'pinecone-check'):name>.log")
    def demo_later(name):
        if name not in shell.records(cfg.demo): raise Refused("There is no such record.", 404)
        return send_file(cfg.demo / f"{name}.log", mimetype="text/plain")

    @app.get("/demo/live-batch-undo.log")
    @app.get("/demo/live-batch-undo.json")
    def demo_live_batch():
        name = request.path.rsplit("/", 1)[1]
        if not (cfg.demo / name).is_file(): raise Refused("There is no such record.", 404)
        return send_file(cfg.demo / name, mimetype="application/json" if name.endswith(".json") else "text/plain")

    @app.get("/demo/album.pdf")
    def demo_album(): return send_file(cfg.demo / "album.pdf", max_age=3600)
