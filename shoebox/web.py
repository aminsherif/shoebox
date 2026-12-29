"""The front door: an optional second Sprite that visitors reach instead of the one that holds the family's photos.

    SHOEBOX_ROLE=web  SHOEBOX_VAULT_URL=http://vault-api--shoebox-main.sprite.internal   python -m shoebox

It has no catalog, no signing key and no connector. The front page, the samples, the sample timeline and the proof it serves by itself.
A visitor's own scan goes on to shoebox-main (the vault), over the one internal service that a Fly.io service grant opens to this
Sprite. Only the routes in MAY go through, and the vault checks the same list again (see gate() in server.py). The owner isn't
served here at all: they use shoebox-main's own private address.

Every picture is opened and drawn again here first, so a file made to attack the image library meets this empty computer, not the vault.
"""
import http.client
import ipaddress
import json
import re
import time
import urllib.error
import urllib.request
import uuid

from flask import Flask, Response, jsonify, request

from . import imaging, pages, shell
from .archive import Refused
from .imaging import BadImage

ID = r"[0-9a-f]{16}"
MAY = {"GET": re.compile(rf"/api/(health|state|samples|inside|search)|/api/similar/[a-z0-9-]{{1,60}}|/api/scan/{ID}/steps|/photo/{ID}/((table|plain|clean|view|thumb|back-view)\.jpg|download)"),
       "POST": re.compile(rf"/api/scan|/api/search|/api/scan/sample/[a-z0-9-]{{1,60}}|/api/scan/{ID}/(back|crop|date|check|save)")}
ADDRESS = "X-Shoebox-Visitor-Address"            # the visitor's address, for the daily counts. The vault believes it only on its internal port
KEEP = ("Content-Type", "Content-Disposition", "Cache-Control")
MOST, WAIT = 40_000_000, 175                     # bytes in an answer, and seconds for one


def allowed(method, path): return bool((m := MAY.get("GET" if method == "HEAD" else method)) and m.fullmatch(path))


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None      # the vault can't send us anywhere else


def visitor_address():
    """As Fly.io gives it, or nothing. It is only used for counting."""
    for a in (request.headers.get("Fly-Client-IP"), request.headers.get("X-Forwarded-For", "").split(",")[-1].strip()):
        try: return str(ipaddress.ip_address(a))
        except ValueError: continue
    return None


def create(cfg) -> Flask:
    if not cfg.vault_url: raise SystemExit("SHOEBOX_ROLE=web needs SHOEBOX_VAULT_URL, such as http://vault-api--shoebox-main.sprite.internal")
    ask = urllib.request.build_opener(urllib.request.ProxyHandler({}), Stay())
    app = Flask(__name__, static_folder=None); app.json.ensure_ascii = False
    app.config["MAX_CONTENT_LENGTH"] = 2 * cfg.max_upload + 200_000; app.config["MAX_FORM_MEMORY_SIZE"] = 200_000

    @app.before_request
    def gate():
        if request.method not in ("GET", "HEAD") and request.headers.get("X-Shoebox") != "1": raise Refused("That request didn't come from the Shoebox page.", 403)

    app.after_request(pages.safe)

    @app.errorhandler(Refused)
    def refused(e): return jsonify(error=str(e)), e.status
    @app.errorhandler(BadImage)
    def bad(e): return jsonify(error=str(e)), 400
    @app.errorhandler(404)
    @app.errorhandler(405)
    def none(e): return jsonify(error="That isn't here."), 404
    @app.errorhandler(413)
    def big(e): return jsonify(error="That file is bigger than 8 MB. Please send a smaller one."), 413
    @app.errorhandler(500)
    def broken(e): return jsonify(error="Something went wrong on my side. Please try again."), 500

    pages.public(app, cfg, lambda: cfg.base_url or cfg.public_url(cfg.web_name), shell.here(cfg))

    @app.get("/api/front")
    def front(): return jsonify(ok=True, role="web")

    @app.post("/api/login")
    def login(): raise Refused("The owner doesn't sign in here. Please open shoebox-main at its own private address.", 403)

    def redrawn():
        """The visitor's pictures, opened here and saved again as plain JPEGs, in a new form."""
        edge, parts = uuid.uuid4().hex, b""
        for k in ("front", "back"):
            f = request.files.get(k)
            if f: parts += f'--{edge}\r\nContent-Disposition: form-data; name="{k}"; filename="{k}.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode() + small(imaging.open_image(f.read(), cfg.max_upload, cfg.max_pixels)) + b"\r\n"
        if not parts: raise Refused("I didn't get a picture.", 400)
        return parts + f"--{edge}--\r\n".encode(), f"multipart/form-data; boundary={edge}"

    def small(img):
        for q in (95, 88, 75):
            if len(b := imaging.to_jpeg(img, q)) <= cfg.max_upload: return b
        return imaging.to_jpeg(imaging.fit(img, 4000), 85)

    @app.route("/<path:path>", methods=["GET", "POST"])
    def through(path):
        path = "/" + path
        if not allowed(request.method, path): raise Refused("That isn't here.", 404)
        head = {"User-Agent": "shoebox-web/1.0", "X-Shoebox": "1"}; data = None      # a new request with only what is needed. Nothing else a visitor sends goes along
        if c := request.cookies.get("visitor"):
            if re.fullmatch(r"[A-Za-z0-9_.\-]{1,300}", c): head["Cookie"] = f"visitor={c}"
        if a := visitor_address(): head[ADDRESS] = a
        if request.method == "POST":
            if path == "/api/scan" or path.endswith("/back"): data, head["Content-Type"] = redrawn()
            else:
                got = request.get_json(silent=True)
                if not isinstance(got, dict): raise Refused("I didn't understand that.", 400)
                data, head["Content-Type"] = json.dumps(got).encode(), "application/json"
        r, code, body = call(path, data, head)
        if 300 <= code < 400 or len(body) > MOST: raise Refused("Shoebox isn't answering right now. The sample timeline on the front page still works.", 502)
        out = Response(body, code)
        for k in KEEP:
            if r.headers.get(k): out.headers[k] = r.headers[k]
        for c in r.headers.get_all("Set-Cookie") or []:
            if c.startswith("visitor="): out.headers.add("Set-Cookie", c)
        return out

    def call(path, data, head):
        for n in range(3):
            q = urllib.request.Request(cfg.vault_url + path, data, head)
            try:
                try: r = ask.open(q, timeout=WAIT)
                except urllib.error.HTTPError as e: r = e
                with r: return r, r.status, r.read(MOST + 1)
            except (urllib.error.URLError, http.client.HTTPException, OSError) as e:      # it may be asleep, or rewinding
                print("vault:", e, flush=True)
                if data is not None or n == 2: raise Refused("Shoebox isn't answering right now. The sample timeline on the front page still works.", 503) from None
                time.sleep(1)

    return app
