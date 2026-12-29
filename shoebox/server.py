"""The web server: one program that is the main archive, or a review copy, depending on which computer it wakes up on."""
import functools
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from flask import Flask, Response, g, jsonify, redirect, request, send_file
from itsdangerous import BadSignature, URLSafeTimedSerializer

from . import album, config
from . import box as bx
from . import dating, gateway, metadata, pages, shelf, shell, sprite, web
from . import voice as vo
from .archive import Archive, Refused, stamp
from .db import Db
from .demo import Demo
from .folder import Folder
from .gateway import ServiceError
from .imaging import BadImage
from .inside import Inside
from .pages import body
from .papers import Papers
from .review import Review
from .samples import Samples
from .similar import FAMILY, PUBLIC, Similar
from .similar import describe as describe_sample
from .similar import make as make_pinecone
from .todate import ToDate
from .undo import Undo

BOOT = secrets.token_hex(6)
DAY = 86400


def hash_passcode(code: str) -> str:
    salt = secrets.token_bytes(16)
    return salt.hex() + "$" + hashlib.scrypt(code.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def check_passcode(code: str, kept: str) -> bool:
    try: salt, want = kept.split("$")
    except ValueError: return False
    return hmac.compare_digest(hashlib.scrypt(code.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex(), want)


def create(cfg=None, box=None, ai=None, machine=None, tigris=None, pinecone=None, deepgram=None) -> Flask:
    cfg = cfg or config.load()
    cfg.photos.mkdir(parents=True, exist_ok=True)
    key = cfg.data / "secret"
    if not key.exists(): key.write_text(secrets.token_hex(32)); key.chmod(0o600)
    secret = key.read_text()
    signer = lambda what: URLSafeTimedSerializer(secret, salt=what)
    db = Db(cfg.db); box = shelf.Shelf(cfg, db, box, tigris) if box or tigris else shelf.make(cfg, db); ai = ai or dating.make(cfg); machine = machine or sprite.make(cfg); demo = Demo(cfg.demo)
    archive = Archive(cfg, db, box, ai, demo)
    undo = Undo(cfg, db, machine, box, archive, signer("undo")); voice = vo.Voice(cfg, db, box, deepgram or vo.make(cfg)); review = Review(cfg, db, machine, archive, undo, voice)
    papers = Papers(db, box, archive); todate = ToDate(cfg, db, box); samples = Samples(demo, db, box); inside = Inside(demo, db, box); folder = Folder(db, archive, todate, undo, papers, machine)
    similar = Similar(cfg, db, demo, pinecone or make_pinecone(cfg)); archive.finished = similar.soon
    if not review.mark(): undo.boot(); folder.boot()
    owner_hash = cfg.owner_hash or (hash_passcode("shoebox") if cfg.backend == "local" else "")
    jobs = {"album": (db.get("album") if (cfg.data / "album.pdf").exists() else None) or {"state": "none"}}      # the last album is still there after a restart

    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = 2 * cfg.max_upload + 200_000
    app.config["MAX_FORM_MEMORY_SIZE"] = 200_000
    app.json.ensure_ascii = False
    app.shoebox = dict(cfg=cfg, db=db, box=box, ai=ai, machine=machine, archive=archive, undo=undo, review=review, jobs=jobs, folder=folder, demo=demo, similar=similar, voice=voice)

    # ---- who is asking, and which computer is this ----------------------------------------------------------------

    def sprite_name():
        """From the web address. Sprites 2 sets x-sprite-name itself on the long address and drops one a visitor sends."""
        if cfg.backend == "local": return cfg.local_name
        host = request.host.split(":")[0].lower()
        if host.endswith(".sprite.internal"): return host.split(".")[0].split("--")[-1]      # asked by another Sprite, as SERVICE--SPRITE
        if host.startswith("http--"): return host.removeprefix("http--").split("--")[0]
        first = host.split(".")[0]
        for n in (cfg.review_name, cfg.fallback_name, cfg.main_name):
            if host.endswith(".sprites.app") and first.startswith(n + "-"): return n
        return request.headers.get("x-sprite-name", "")

    COPY_MAY = ("/r/", "/static/", "/favicon.ico", "/api/health", "/api/review/photos", "/api/review/fix", "/api/review/export", "/api/review/voice/", "/photo/")

    def from_web():
        """Whether this came in on the internal port, which only the front door's Sprite may reach. It goes by the port the server
        listens on, never by anything in the request."""
        return cfg.role == "vault" and request.environ.get("SERVER_PORT") == str(cfg.vault_port)

    @app.before_request
    def gate():
        g.fresh = None; g.owner = False; g.visitor = None; g.web = from_web()
        if g.web and not web.allowed(request.method, request.path): raise Refused("That isn't here.", 404)
        g.copy = review.is_copy(sprite_name())
        if g.copy:
            if not request.path.startswith(COPY_MAY): return Response("This is a private review page. Please use the full link you were sent.", 404, mimetype="text/plain")
        else:
            if sprite_name() in (cfg.main_name, cfg.fallback_name): machine.current = sprite_name()
            if undo.retired.exists() and g.web: raise Refused("Shoebox moved to another computer.", 503)
            if undo.retired.exists() and not request.path.startswith(("/api/undo/status", "/api/health", "/static/", "/favicon.ico")):
                return redirect(json.loads(undo.retired.read_text())["url"] + (request.full_path if request.method == "GET" else "/"), 307)
        if request.method != "GET" and request.headers.get("X-Shoebox") != "1": raise Refused("That request didn't come from the Shoebox page.", 403)
        if g.copy: return
        if undo.busy and request.method != "GET": raise Refused("The computer is rewinding. Hold on a moment.", 503)
        try: g.owner = not g.web and bool(owner_hash) and signer("owner").loads(request.cookies.get("owner", ""), max_age=30 * DAY) == "owner"
        except BadSignature: pass
        try: g.visitor = signer("visitor").loads(request.cookies.get("visitor", ""), max_age=30 * DAY)
        except BadSignature: g.visitor = g.fresh = secrets.token_hex(8)

    @app.after_request
    def finish(r):
        secure = cfg.backend == "sprite"
        # Only an answer the page waits for gives out a new visitor cookie. After a quick start the first requests come side by side, and a late one would take the visitor's scan away.
        if g.get("fresh") and r.status_code < 400 and (request.method == "POST" or request.path in ("/", "/api/state")): r.set_cookie("visitor", signer("visitor").dumps(g.fresh), max_age=30 * DAY, httponly=True, secure=secure, samesite="Lax")
        return pages.safe(r)

    @app.errorhandler(Refused)
    def refused(e): return jsonify(error=str(e), **({} if e.retry is None else {"retry": e.retry})), e.status
    @app.errorhandler(BadImage)
    def bad(e): return jsonify(error=str(e)), 400
    @app.errorhandler(ServiceError)
    def no_box(e): print("box:", e, flush=True); return jsonify(error="Box isn't answering right now. Nothing was changed. Please try again."), 502
    @app.errorhandler(413)
    def big(e): return jsonify(error="That file is bigger than 8 MB. Please send a smaller one."), 413
    @app.errorhandler(500)
    def broken(e): return jsonify(error="Something went wrong on my side. Please try again."), 500

    def owner_only(f):
        @functools.wraps(f)
        def inner(*a, **k):
            if not g.owner: raise Refused("Only the owner can do that.", 403)
            return f(*a, **k)
        return inner

    seen = {"until": 0, "ai": False}
    def running_on():
        """For the quiet line on the front page. Whether Gemini is connected may be half a minute old, as it is for the archive."""
        if time.monotonic() > seen["until"]:
            with ThreadPoolExecutor(2) as pool: archive_too = pool.submit(box.name); pool.submit(similar.on); seen.update(ai=ai.ready(), until=time.monotonic() + (2 if gateway.quiet() else 30)); archive_too.result()      # both at once, since a computer that just woke up is slow to answer
        return {"own": cfg.backend == "sprite", "connected": (["Gemini"] if seen["ai"] else []) + ([box.name()] if box.name() else []) + (["Pinecone"] if similar.on() else []), "spend": cfg.spend}

    def address():
        """Best effort. It only adds a second count beside the cookie; the daily total is what really holds."""
        if g.web: a = request.headers.get(web.ADDRESS, "")
        else: a = request.headers.get("Fly-Client-IP") or request.headers.get("X-Forwarded-For", "").split(",")[-1].strip() or (request.remote_addr if cfg.backend == "local" else "")
        return "ip-" + hashlib.sha256((secret + a).encode()).hexdigest()[:16] if a and cfg.backend == "sprite" else None

    def mine(id):
        p = archive.photo(id)
        if g.owner if p["scope"] == "family" else p["visitor"] == g.visitor: return p
        raise Refused("I can't find that photo.", 404)

    # ---- pages. The ones that need no catalog are in pages.py -----------------------------------------------------

    def practice_similar(id):
        """Public samples only, for anybody, the owner too. None means the practice compares shared words and says so."""
        if review.mark(): return None
        try: searching()
        except Refused: return None
        try:
            p = similar.samples()[id]
            hits, _ = similar._find(PUBLIC, describe_sample(p, dated=False), 13)
            return [q["id"] for q in hits if q["id"] != id]
        except ServiceError:
            db.give_back(g.counted)
            return None

    pages.public(app, cfg, lambda: cfg.public_url(machine.me if cfg.backend == "sprite" else cfg.main_name), shell.here(cfg), demo, practice_similar)

    @app.get("/r/<token>")
    def review_page(token):
        if not review.allowed(token): return Response("This link has ended. Please ask for a new one.", 404, mimetype="text/plain")
        return send_file(config.HERE / "static" / "review.html")

    @app.get("/api/samples")
    def public_shelf(): return jsonify(**samples.show())

    @app.get("/api/inside")
    def inside_box(): return jsonify(**inside.show())

    # ---- finding photos that are alike. Visitors only ever search the samples -------------------------------------

    def searching():
        if not similar.on(): raise Refused("The search isn't available right now. Everything else still works.", 503, retry=similar.soon_back())
        g.counted = [("search-owner", "", cfg.owner_searches_per_day)] if g.owner else [("search-day", "", cfg.guest_searches_per_day)] + [("search-visitor", w, cfg.guest_searches_per_visitor) for w in (g.visitor, address()) if w]
        if db.take(g.counted): raise Refused("That's all the searching for today. Please come back tomorrow.", 429)

    def found(look):
        try: return jsonify(look())
        except ServiceError as e: db.give_back(g.counted); raise Refused("Pinecone isn't answering right now. Everything else still works.", 503, retry=gateway.passing(e)) from None

    @app.get("/api/similar/<id>")
    def alike(id):
        if id in demo.items: searching(); return found(lambda: similar.like(id, PUBLIC))
        p = mine(id)
        if p["scope"] != "family" or p["status"] != "saved": raise Refused("Only the family's own finished photos can be compared. Yours isn't sent anywhere.", 404)
        searching(); return found(lambda: similar.like(id, FAMILY))

    @app.get("/api/search")
    def search_there():
        """Whether the search is there. It only looks at the list of connectors and asks Pinecone nothing."""
        return jsonify(search=similar.on(), soon=similar.soon_back())

    @app.post("/api/search")
    def search():
        text = metadata.clean(body().get("text"), 200)
        if len(text) < 2: raise Refused("Please type a few words.", 400)
        searching(); return found(lambda: similar.search(text, FAMILY if g.owner else PUBLIC))

    @app.get("/photo/<id>/<which>.jpg")
    def picture(id, which):
        if which not in ("table", "plain", "clean", "view", "thumb", "back-view"): raise Refused("No such picture.", 404)
        if review.allowed(request.args.get("k")) and which in ("view", "thumb"):
            p = archive.photo(id)
            if p["scope"] != "family" or p["status"] != "saved": raise Refused("I can't find that photo.", 404)
        elif g.copy: raise Refused("I can't find that photo.", 404)
        else: mine(id)
        f = archive.folder(id) / f"{which}.jpg"
        if not f.exists(): raise Refused("I can't find that photo.", 404)
        r = send_file(f, max_age=3600); r.headers["Cache-Control"] = "private, max-age=3600"; return r

    @app.get("/photo/<id>/download")
    def download(id):
        p = mine(id)
        if p["status"] != "saved": raise Refused("Save the photo first.")
        return send_file(archive.folder(id) / p["finished_file"], as_attachment=True, download_name=p["finished_name"])

    # ---- state ----------------------------------------------------------------------------------------------------

    @app.get("/api/health")
    def health():
        s = None if g.copy else undo.state()
        return jsonify(ok=True, boot=BOOT, role="review" if g.copy else "main", undo=s and {k: s.get(k) for k in ("nonce", "state", "url")}, code=config.code_version())

    @app.get("/api/state")
    def state():
        if time.time() - db.get("swept", 0) > 3600: archive.sweep()
        out = {"owner": g.owner, "front": g.web, "boot": BOOT, "demo": demo.cards(), "mine": archive.cards("guest", g.visitor), "stand_ins": cfg.backend == "local", "archive": {"name": box.name()}, "sprite": running_on(), "search": similar.on(), "search_soon": similar.soon_back(),
               "ai": {"label": ai.label, "left": max(0, min(cfg.guest_ai_per_visitor - db.used("ai-visitor", g.visitor), cfg.guest_ai_per_day - db.used("ai-day", ""))),
                      "live": max(0, min(cfg.guest_live_per_visitor - db.used("live-visitor", g.visitor), cfg.guest_live_per_day - db.used("live-day", ""))) if "Gemini" in running_on()["connected"] else 0}}
        if g.owner:
            cfg.load_platform()
            r = db.get("review")
            out.update(family=archive.cards("family"), names=archive.names(), memory=archive.memory(), questions=db.get("questions"), batch=undo.last(), waiting=len(archive.waiting()), corrections=len(archive.corrections(limit=60)), undone=db.get("undone", [])[-5:],
                       review=r and {k: r.get(k) for k in ("url", "at", "mode", "why")}, fixes=review.fixes(), voices=[voice.card(v) for v in voice.waiting()], album=jobs["album"], undo_mode=cfg.undo_mode(), papers=papers.state(), folder=folder.state())
            out["archive"] = box.status()
            out["ai"]["left"] = cfg.owner_ai_per_day - db.used("ai-owner", "")
        return jsonify(out)

    @app.post("/api/login")
    def login():
        time.sleep(.4)
        full = db.take([("login", address() or g.visitor, 30)])
        if full or not owner_hash or not check_passcode(str(body().get("passcode", "")), owner_hash): raise Refused("That isn't the passcode." if not full else "Too many tries today.", 403)
        r = jsonify(ok=True); r.set_cookie("owner", signer("owner").dumps("owner"), max_age=30 * DAY, httponly=True, secure=cfg.backend == "sprite", samesite="Lax"); return r

    @app.post("/api/logout")
    def logout(): r = jsonify(ok=True); r.delete_cookie("owner"); return r

    # ---- scanning -------------------------------------------------------------------------------------------------

    def new_scan(data, back=None, demo_id=None):
        if g.owner and not demo_id: return archive.scan(data, "family", session=undo.ensure()["id"], back=back)
        kind, day, each = ("sample", cfg.guest_samples_per_day, cfg.guest_samples_per_visitor) if demo_id else ("scan", cfg.guest_scans_per_day, cfg.guest_scans_per_visitor)
        full = db.take([(f"{kind}-day", "", day)] + [(f"{kind}-visitor", w, each) for w in (g.visitor, address()) if w])
        if full: raise Refused({"scan-visitor": "You've reached today's scan limit for visitors. The samples still work.", "scan-day": "Visitors have used up today's scans. The samples still work."}.get(full, "The samples have been tried a great many times today. Please come back tomorrow."), 429)
        return archive.scan(data, "guest", visitor=g.visitor, back=back, demo_id=demo_id)

    @app.post("/api/scan")
    def scan():
        f = request.files.get("front"); b = request.files.get("back")
        if not f: raise Refused("I didn't get a picture.", 400)
        return jsonify(new_scan(f.read(), b.read() if b else None))

    @app.post("/api/scan/sample/<id>")
    def scan_sample(id): return jsonify({**new_scan(demo.table(id), demo_id=id), "sample": True})

    @app.post("/api/scan/<id>/back")
    def add_back(id):
        mine(id); f = request.files.get("back")
        if not f: raise Refused("I didn't get a picture.", 400)
        archive.add_back(id, f.read()); return jsonify(ok=True)

    @app.post("/api/scan/<id>/crop")
    def crop(id):
        mine(id); b = body()
        try: turn = int(b.get("turn", 0))
        except (TypeError, ValueError): turn = 0
        return jsonify(look=archive.crop(id, b.get("corners"), turn, b.get("clean", True)))

    @app.post("/api/scan/<id>/date")
    def date(id):
        mine(id); b = body(); return jsonify(archive.date(id, b.get("ai") is True, None if g.owner else (g.visitor, address()), live=b.get("live") is True))

    @app.post("/api/scan/<id>/check")
    def check(id):
        """The fixed rules again, whenever a year or a name is changed on the page."""
        p = mine(id); b = body(); v = archive._checked(b.get("date_from"), b.get("date_to"), b.get("caption"), b.get("people") or [])
        return jsonify(archive.check(p, v[0], v[1], v[4], v[3]))

    @app.get("/api/scan/<id>/steps")
    def steps(id): mine(id); return jsonify(steps=list(archive.steps.get(id, [])))

    @app.post("/api/scan/<id>/save")
    def save(id):
        p = mine(id); b = body()
        if p["scope"] == "family": undo.ensure()
        p = archive.save(id, b.get("date_from"), b.get("date_to"), b.get("caption"), b.get("people") or [])
        if p["scope"] == "family": papers.record()
        return jsonify(archive.card(p))

    @app.post("/api/photo/<id>/edit")
    def edit(id):
        p = mine(id); b = body()
        if p["scope"] == "family": undo.ensure()
        p = archive.edit(id, b.get("date_from"), b.get("date_to"), b.get("caption"), b.get("people") or [])
        if p["scope"] == "family": papers.record()
        return jsonify(archive.card(p))

    @app.get("/api/photo/<id>/history")
    def history(id): mine(id); return jsonify(archive.history(id))

    @app.post("/api/archive/retry")
    @owner_only
    def retry(): n = archive.file_waiting(); voice.file_waiting(); papers.push(); papers.record(); return jsonify(waiting=n, papers=papers.state())

    @app.get("/api/archive")
    @owner_only
    def archive_state(): return jsonify(box.status())

    @app.post("/api/archive/original")
    @owner_only
    def archive_original():
        """For prove.sh. It reads one untouched capture in Box, and tries to add a second file with its name, which Box refuses."""
        return jsonify(original=box.original())

    # ---- photos waiting in Box ------------------------------------------------------------------------------------

    @app.post("/api/to-date")
    @owner_only
    def to_date(): return jsonify(todate.look())

    @app.post("/api/to-date/open")
    @owner_only
    def to_date_open():
        f, data = todate.open(body().get("id")); r = new_scan(data); todate.opened(r["id"], f); return jsonify(r)

    @app.get("/api/folder")
    @owner_only
    def folder_state(): return jsonify(folder.state())

    @app.post("/api/folder/<what>")
    @owner_only
    def folder_do(what):
        if what == "start": return jsonify(folder.start(body().get("ai"))), 202
        if what == "accept": return jsonify(folder.accept()), 202
        if what == "edit": b = body(); return jsonify(folder.edit(str(b.get("box_id")), b.get("date_from"), b.get("date_to"), b.get("caption")))
        if what == "put-back": folder.put_back(); return jsonify(None)
        raise Refused("I can't do that.", 404)

    def copy_job():
        try:
            with machine.held(): box.copy_to_box(stop=lambda: undo.busy)
        except Exception as e: print("copy to box:", repr(e), flush=True)

    @app.post("/api/archive/copy")
    @owner_only
    def archive_copy():
        """Box was connected after Tigris was used. The page asks for this by itself when it sees files left to copy."""
        if not box.copying["running"]: box.copying = {"running": True, "failed": 0}; threading.Thread(target=copy_job, daemon=True).start()
        return jsonify(box.status()), 202

    # ---- sessions and Undo ----------------------------------------------------------------------------------------

    @app.post("/api/session/start")
    @owner_only
    def session_start(): undo.ensure(); return jsonify(undo.last())

    @app.post("/api/session/end")
    @owner_only
    def session_end(): undo.end(); return jsonify(undo.last())

    @app.post("/api/undo")
    @owner_only
    def undo_start():
        if folder.running: raise Refused("I'm still working on the folder. Undo it when that is done.")
        return jsonify(undo.start()), 202

    @app.get("/api/undo/status")
    @owner_only
    def undo_status(): return jsonify(undo.state())

    @app.post("/api/undo/finish")
    @owner_only
    def undo_finish():
        r = undo.finish(body().get("ticket", ""))
        if not r["again"]: papers.record(again=True); similar.afresh()
        return jsonify(r)

    # ---- Ask Grandma ----------------------------------------------------------------------------------------------

    @app.post("/api/review/create")
    @owner_only
    def review_create():
        if folder.running: raise Refused("I'm still working on the folder. Please make her link when that is done.")
        r = review.create(); return jsonify({k: r.get(k) for k in ("url", "at", "mode", "why")})

    @app.post("/api/review/close")
    @owner_only
    def review_close(): review.close(); return jsonify(ok=True)

    @app.post("/api/review/pull")
    @owner_only
    def review_pull(): n, missing = review.pull(); return jsonify(new=n, missing=missing, fixes=review.fixes())

    @app.post("/api/review/decide")
    @owner_only
    def review_decide():
        b = body(); ids = [i for i in b.get("ids", []) if isinstance(i, int)]
        if b.get("accept") and ids: undo.ensure()
        with machine.held():
            done, before = review.decide(ids, bool(b.get("accept")), b["words"] if isinstance(b.get("words"), dict) else None, b["dates"] if isinstance(b.get("dates"), dict) else None); papers.record()
            return jsonify(done=done, **(archive.look_again(before, b.get("ai") is True, similar.near) if before else {"suggested": 0, "note": None}))

    # ---- Grandma's voice, for the owner alone ----------------------------------------------------------------------

    @app.get("/api/voice/<int:id>")
    @owner_only
    def voice_file(id): v = voice.by_id(id); return send_file(voice.path(v), mimetype=vo.KINDS[v["ext"]])

    @app.get("/api/photo/<id>/voices")
    @owner_only
    def voices_of(id): return jsonify(voice.of(id))

    @app.post("/api/voice/<int:id>/again")
    @owner_only
    def voice_again(id): voice.by_id(id); voice.hear(id); voice.file(id); papers.record(); return jsonify(voice.card(voice.by_id(id)))

    @app.post("/api/voice/<int:id>/words")
    @owner_only
    def voice_words(id): undo.ensure(); voice.approve(id, body().get("text")); papers.record(); return jsonify(voice.card(voice.by_id(id)))

    # ---- what it remembers, and the weekly check ------------------------------------------------------------------

    def years(change):
        """Change the family's years, bring the file in Box up to date, and run the rules again. No Gemini."""
        old = archive.facts(); change()
        if archive.facts() == old: return jsonify(facts=old, suggested=0, clash=0)
        papers.push(); again = archive.years_changed(old); papers.record(); return jsonify(facts=archive.facts(), papers=papers.state(), **again)

    @app.post("/api/facts")
    @owner_only
    def fact_add(): b = body(); return years(lambda: archive.add_fact(b.get("kind"), b.get("who"), b.get("year")))

    @app.post("/api/facts/<int:id>/remove")
    @owner_only
    def fact_remove(id): return years(lambda: db.run("delete from facts where id=?", id))

    @app.post("/api/timeline/sync")
    @owner_only
    def timeline_sync(): r = papers.sync(); papers.record(); similar.soon(); return jsonify(r)

    @app.post("/api/timeline/apply")
    @owner_only
    def timeline_apply(): b = body(); return years(lambda: papers.apply(b.get("token")))

    @app.post("/api/weekly")
    def weekly():
        """Run by the owner's button, or by the schedule through shoebox/weekly.py. A copy never gets here: gate() turns it away."""
        try: here = signer("weekly").loads(request.headers.get("X-Weekly", ""), max_age=60) == "weekly"
        except BadSignature: here = False
        if not here and not g.owner: raise Refused("Only the owner can do that.", 403)
        with machine.held(): archive.sweep(); return jsonify(review.prepare("schedule" if here else "owner"))

    def link_holder():
        if not review.allowed(request.headers.get("X-Review-Token")): raise Refused("This link has ended. Please ask for a new one.", 403)

    @app.get("/api/review/photos")
    def review_photos(): link_holder(); return jsonify(photos=review.show(), names=archive.names(), can_fix=g.copy)

    @app.post("/api/review/fix")
    def review_fix():
        link_holder()
        if not g.copy: raise Refused("This page is for looking only.", 403)
        if db.take([("fix", "", 500)]): raise Refused("That's a lot of fixes for one day. Please carry on tomorrow.", 429)
        review.fix(body()); return jsonify(ok=True)

    def on_the_copy():
        link_holder()
        if not g.copy: raise Refused("This page is only for looking.", 403)

    @app.post("/api/review/voice/<id>")
    def review_voice(id):
        on_the_copy()
        if (request.content_length or 0) > vo.MOST: raise Refused("That recording is too big. Please make a shorter one.", 413)
        return jsonify(sha=review.record(id, request.get_data(cache=False)))

    @app.get("/api/review/voice/<id>")
    def review_voice_file(id): on_the_copy(); f, kind = review.recording(id); return send_file(f, mimetype=kind)

    @app.get("/api/review/export")
    def review_export(): link_holder(); return jsonify(fixes=review.export() if g.copy else [])

    # ---- the album ------------------------------------------------------------------------------------------------

    def make_album(title):
        with machine.held(): return _make_album(title)

    def _make_album(title):
        try:
            items = [{**c, "path": archive.folder(c["id"]) / "view.jpg"} for c in archive.cards("family")]
            pdf = album.make(items, title); f = cfg.data / "album.pdf"; f.write_bytes(pdf)
            ref = None
            try: ref = box.upload([bx.ALBUMS], f"family-album_{stamp()}.pdf", pdf, "application/pdf")
            except (ServiceError, KeyError, ValueError) as e: print("archive, album:", e, flush=True)
            jobs["album"] = {"state": "ready", "archive": shelf.NAMES[shelf.split(ref)[0]] if ref else None, "photos": len(items)}; db.set("album", jobs["album"])
        except Exception as e: print("album:", repr(e), flush=True); jobs["album"] = {"state": "failed"}

    @app.post("/api/album")
    @owner_only
    def album_start():
        if jobs["album"]["state"] == "working": return jsonify(jobs["album"])
        if not archive.cards("family"): raise Refused("There are no photos in the box yet.")
        jobs["album"] = {"state": "working"}
        threading.Thread(target=make_album, args=(str(body().get("title") or "Our family album").strip()[:60],), daemon=True).start()
        return jsonify(jobs["album"]), 202

    @app.get("/api/album")
    @owner_only
    def album_state(): return jsonify(jobs["album"])

    @app.get("/album.pdf")
    @owner_only
    def album_file():
        f = cfg.data / "album.pdf"
        if not f.exists(): raise Refused("There is no album yet.", 404)
        return send_file(f, as_attachment=True, download_name="family-album.pdf")

    return app
