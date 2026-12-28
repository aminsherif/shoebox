"""The pages that need no catalog and no connector: the front page, the samples, the sample timeline and the proof. The front door
(web.py) serves them by itself, and so does the whole program when it runs on one Sprite."""
from flask import Response, jsonify, request, send_file, send_from_directory

from . import config
from .archive import Refused
from .demo import Demo
from .ripple import Ripple

DAY = 86400
BOX_LINK = '<a href="{}" target="_blank" rel="noopener noreferrer">Inspect real Box folder ↗</a>'      # config.py has checked the address


def safe(r):
    """The headers every answer gets."""
    r.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    r.headers["X-Content-Type-Options"] = "nosniff"; r.headers["Referrer-Policy"] = "no-referrer"
    if request.path.startswith("/api/") or request.path == "/": r.headers["Cache-Control"] = "no-store"
    return r


def body():
    b = request.get_json(silent=True)
    if not isinstance(b, dict): raise Refused("I didn't understand that.", 400)
    return b


def public(app, cfg, site, here, demo=None):
    """`site` gives the page's own address, and `here` is the line about where it runs."""
    demo = demo or Demo(cfg.demo); ripple = Ripple(demo)

    @app.get("/")
    def home():
        page = (config.HERE / "static" / "index.html").read_text(encoding="utf-8")      # link previews need whole addresses, taken from the settings and never from the request
        return Response(page.replace("{{site}}", site()).replace("{{here}}", here).replace("{{box}}", BOX_LINK.format(cfg.public_box_url) if cfg.public_box_url else ""), mimetype="text/html")

    @app.get("/try/grandma")
    def try_grandma():
        """A sample page. No Sprite is copied here. The table of who may use what is only filled in from a proof that passed."""
        page = (config.HERE / "static" / "try.html").read_text(encoding="utf-8"); p = demo.proof() or {}
        for k in ("box", "gemini", "tigris"):
            got = p.get(k) or {}
            page = page.replace(f"{{{{{k}-main}}}}", "Allowed (200)" if got.get("main") == 200 else "Allowed").replace(f"{{{{{k}}}}}", "Refused (403)" if got.get("copy") == 403 else "Not allowed")
        return Response(page, mimetype="text/html")

    @app.get("/api/try/grandma")
    def try_grandma_photos(): return jsonify(photos=demo.for_grandma(), names=[], can_fix=True, sample=True, proof=demo.proof())

    @app.get("/api/ripple")
    def ripple_start(): return jsonify(ripple.start())

    @app.post("/api/ripple")
    def ripple_run():
        """The sample timeline. Nothing is kept: the page sends the file as it was and as it is now."""
        b = body(); return jsonify(ripple.run(b.get("was"), b.get("text"), b.get("approve") is True))

    @app.get("/static/<path:name>")
    def static_file(name): return send_from_directory(config.HERE / "static", name, max_age=300)

    @app.get("/demo/<kind>/<id>.jpg")
    def demo_file(kind, id):
        if kind not in ("thumb", "photo", "table"): raise Refused("No such picture.", 404)
        return send_file(cfg.demo / kind / f"{demo.get(id)['id']}.jpg", max_age=DAY)

    @app.get("/demo/safety-proof.log")
    def demo_proof():
        if not demo.proof(): raise Refused("There is no saved proof yet.", 404)
        return send_file(cfg.demo / "safety-proof.log", mimetype="text/plain")

    @app.get("/demo/album.pdf")
    def demo_album(): return send_file(cfg.demo / "album.pdf", max_age=3600)
