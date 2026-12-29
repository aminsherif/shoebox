"""The front page and its files, without Flask or any image library, so that they can be sent while the rest of the program still loads."""
import datetime
import functools
import gzip
import json
import re
from html import escape

from . import config
from .metadata import in_words

SAFE = {"Content-Security-Policy": "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}
STRIP = '<a href="{}" target="_blank" rel="noopener noreferrer">The real Box folder ↗</a>'      # config.py has checked the address
BUTTON = '<a class="btn" href="{}" target="_blank" rel="noopener noreferrer">View the real Box folder ↗</a>'
KINDS = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}


def here(cfg):
    if cfg.role == "web": return "Front door on its own Sprite · No connectors attached"
    return "Running on Fly.io Sprites · No API keys on disk" if cfg.backend == "sprite" else "Practice run on one computer"


def page(cfg, site, where) -> str:
    """The front page, whole, before any script runs. Only public samples are in it, whoever asks: what the owner sees comes later, from
    /api/state. Link previews need whole addresses. `site` comes from the settings, never from the request."""
    t = (config.HERE / "static" / "index.html").read_text(encoding="utf-8"); url = cfg.public_box_url; way, inside = boxed(cfg.demo); checks, proof = proven(cfg.demo); scan, ripple, span, many = started(cfg.demo)
    for k, v in {"site": site, "here": where, "runs": str(cfg.guest_live_per_day), "box": STRIP.format(url) if url else "", "box-button": BUTTON.format(url) if url else "", "way": way, "inside": inside, "checks": checks, "proof": proof, "batch": batch(cfg.demo), **dict(zip(("score", "answers"), scored(cfg.demo))), "undo": rewound(cfg.demo), "scan": scan, "ripple": ripple, "span": span, "many": many, "lives": lives(cfg), "asleep": "" if lives(cfg) else " hidden"}.items(): t = t.replace("{{" + k + "}}", v)
    return t


def front(cfg, site, where, accept):
    """The same as (headers, bytes), packed if the browser takes that."""
    b = page(cfg, site, where).encode(); zipped = "gzip" in accept
    return {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "Vary": "Accept-Encoding", **({"Content-Encoding": "gzip"} if zipped else {})}, gzip.compress(b, 6, mtime=0) if zipped else b


@functools.lru_cache(4)
def boxed(root):
    """The saved copy of what is in Box, from demo/inside.json: the row under the photo, and Inside Box with the 1940s open. home.js draws
    the same again, and calls it live only once Box has said so."""
    try: photos = json.loads((root / "inside.json").read_text(encoding="utf-8"))["photos"]
    except (FileNotFoundError, ValueError, KeyError): return "", '<p class="soft">There is no saved copy to show.</p>'
    by = {d: [p for p in photos if p["decade"] == d] for d in sorted({p["decade"] for p in photos})}
    link = lambda name, kind, words: f'<a class="{kind}" href="#inside" data-open="{name}">{words}</a>'
    way = (f'<ol class="way"><li>{link("To date", "folder", "To date")}<span>New prints wait here</span></li><li class="wide"><div>' + "".join(link(d, "folder", f"<i>Finished/</i>{d}" if d == "1940s" else d) for d in sorted(by, key=lambda d: d != "1940s"))
           + f'</div><span>Dated copies, by decade</span></li><li>{link("Archive Index.md", "file", "Archive Index.md")}<span>Every original, and why it got its date</span></li></ol>')
    tab = lambda name, kind, n: f'<button type="button" class="{kind}" aria-pressed="{str(name == "1940s").lower()}"><span>{name}</span><span class="many">{n}</span></button>'
    shots = "".join(f'<figure><img src="{escape(p["thumb"])}" alt="{escape(p["caption"])}" loading="lazy"><figcaption><b>Date taken: {p["when"]}</b><br>{re.sub('(?<=[_-])', '<wbr>', escape(p['file']))}</figcaption></figure>' for p in by.get("1940s", []))
    return way, ('<div class="box"><div class="tree" role="group" aria-label="Folders and files"><b class="step">1. New prints</b>' + tab("To date", "folder all", len(photos)) + '<b class="step">2. Finished, by decade</b>' + "".join(tab(d, "folder", len(l)) for d, l in by.items())
                 + '<b class="step">3. Files anyone can read</b>' + tab("Archive Index.md", "file", "") + tab("Needs Grandma.md", "file", "") + '</div><div class="pane stack" role="region" aria-label="What is in it"><p class="path">Shoebox / Public samples / Finished / 1940s</p>'
                 '<p class="soft says"><span class="badge">Saved copy</span> This is Shoebox’s own copy of what it puts there.</p><div class="shots">' + shots + '</div><p class="soft">The date is inside each file. Photo apps need one exact day to sort by, so a year alone is stored as 1 July.</p></div></div>')


ASKED = (("box", "Box", "the family archive"), ("gemini", "Gemini", "looks at the photo"), ("pinecone", "Pinecone", "finds photos that are alike"), ("tigris", "Tigris", "only when Box isn’t connected"), ("deepgram", "Deepgram", "writes out voice notes"))
PROOFS = ("safety-proof", "fork-proof", "connectors-proof", "pinecone-check")      # the whole proof, a real fork asking all five connectors, a later run of prove.sh --connectors-only, and the owner's own check of Pinecone
REACHED = {("tigris", 404): "it answered, but has no such file", ("deepgram", 400): "it answered an empty test"}      # for the main Sprite: no success, but the connector let it through. The logs say how that is known
TOLD = ("the main Sprite saved a checkpoint", "the original in Box is unchanged")
# The Undo clip. To swap in a recording from the real Sprite: replace static/undo.mp4 and static/undo.webp, and change this one caption. The README has the same note.
UNDO_CAPTION = "Practice clip: recorded on one computer with stand-ins, not on the live Sprite."


def day(at): d = datetime.datetime.fromisoformat(at.replace("Z", "+00:00")); return f"{d.day} {d:%B %Y, %H:%M} UTC"
def when(at): return f'<time datetime="{escape(at)}">{day(at)}</time>'


def records(root):
    """What was written down, by name. Only what passed counts, and each record keeps its own date."""
    out = {}
    for n in PROOFS:
        try: p, log = json.loads((root / f"{n}.json").read_text(encoding="utf-8")), (root / f"{n}.log").read_text(encoding="utf-8")
        except (FileNotFoundError, ValueError): continue
        if p.get("passed") is True: out[n] = (p, log)
    return out


def both(p, names=None): return any({"main", "copy"} <= set(p.get(k) or {}) for k in names or [k for k, *_ in ASKED])


def newest(got):
    """The latest record in which both computers asked. Its date stands above the table."""
    return max((n for n in got if both(got[n][0])), key=lambda n: got[n][0]["at"], default=None)


def cell(got, name, side):
    """One answer in the table, from the latest record that asked both computers, or else from any that asked this one. An answer from
    another day than the one above the table has its date."""
    top = newest(got); order = sorted(got, key=lambda n: (both(got[n][0], [name]), got[n][0]["at"]), reverse=True)
    for n in order:
        p = got[n][0]
        if code := (p.get(name) or {}).get(side):
            note = REACHED.get((name, code)) if side == "main" else None; want = "Allowed" if side == "main" else "Refused"
            words = f"Reached ({code})<br><span>{note}</span>" if note else f"{want} ({code})" if (code < 400) is (side == "main") else f"Answered {code}"
            return f'<td role="cell" class="{"good" if side == "main" else "bad"}">{words}' + ("" if n == top else f"<br><span>{when(p['at'])}</span>") + "</td>"
    return '<td role="cell">Not tested yet</td>'


def refused(got):
    """Which connectors refused her copy, by name and never "all of them", or nothing without a record."""
    l = [name for k, name, _ in ASKED if "Refused (" in cell(got, k, "copy")]; return f"{', '.join(l[:-1])} and {l[-1]}" if len(l) > 1 else "".join(l)


def _log(name, log, title="The raw record"):
    ok = lambda l: l.startswith("  ok ")
    return ('<details><summary>' + title + '</summary><div class="log">' + "".join(f'<p class="good">✓ ok  {escape(l[4:].strip())}</p>' if ok(l) else f'<p class="{"soft" if l.startswith(" ") else "head"}">{escape(l.strip())}</p>' for l in log.rstrip().split("\n"))
            + f'</div><p><a href="/demo/{name}.log">Open it as a text file</a></p></details>')


@functools.lru_cache(4)
def proven(root):
    """The recorded safety proof, as (how many checks passed, the table and the logs). Only what was written down is said here."""
    got = records(root); p, log = got.get("safety-proof", ({}, ""))
    if not p: return "", '<p class="soft">There is no saved proof to show right now.</p>'
    rows = "".join(f'<tr role="row"><th role="rowheader" scope="row">{name}<br><span>{what}</span></th>' + cell(got, k, "main") + cell(got, k, "copy") + "</tr>" for k, name, what in ASKED)
    if (p.get("network") or {}).get("deny_all"): rows += '<tr role="row"><th role="rowheader" scope="row">Any outside website<br><span>deny-all network policy</span></th><td role="cell" class="good">Blocked</td><td role="cell" class="good">Blocked</td></tr>'
    fork = got.get("fork-proof"); more = _log("safety-proof", log, f"The first proof, with an Undo, {day(p['at'])}") if fork else ""
    if later := got.get("connectors-proof"): more += f'<div class="stack also"><p><b>The connectors, asked again on {when(later[0]["at"])}.</b> ' + ("Both computers were asked." if later[0].get("complete") else "Only the main Sprite was asked, because Grandma had no copy then.") + "</p>" + _log("connectors-proof", later[1]) + "</div>"
    if (c := got.get("pinecone-check")) and (s := c[0].get("stranger")):
        more += (f'<div class="stack also"><p><b>Pinecone, a separate check on {when(c[0]["at"])}.</b> The main Sprite got 200. A stranger asked for the family’s {s["private_photos"]} private photos in {s["ways"]} ways each and got {s["answer"]} every time, and a public search that asked for the family’s part still found only samples. '
                 'Shoebox itself enforced that.' + (' Whether Fly.io refuses Grandma’s copy Pinecone is not tested yet: she had no copy then.' if 'Not tested' in cell(got, "pinecone", "copy") else "") + "</p>" + _log("pinecone-check", c[1]) + "</div>")
    count = lambda l: l.count(chr(10) + "  ok ") + l.startswith("  ok "); top = newest(got) or "safety-proof"
    return f"{count(log) + (count(fork[1]) if fork else 0)} checks passed", (f'<p><span class="badge live">Recorded on the live Sprites</span> {when(got[top][0]["at"])}</p>' + (f"<p><b>Refused her copy: {who}.</b></p>" if (who := refused(got)) else "") + f'<table class="asked" role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col">Asked for</th><th role="columnheader" scope="col">Main Sprite<br><span>the owner’s</span></th><th role="columnheader" scope="col">Grandma’s forked Sprite<br><span>her copy</span></th></tr></thead><tbody role="rowgroup">{rows}</tbody></table>'
        + _log(*(("fork-proof", fork[1]) if fork else ("safety-proof", log)), "The raw log, line by line") + (f'<details><summary>Other checks</summary>{more}</details>' if more else ""))


BATCH, WIDE = ("whinery-family", "brooklyn-street", "crystal-radio", "proctor-family"), 10      # WIDE is the same as in folder.py


@functools.lru_cache(4)
def batch(root):
    """The practice batch as it looks before the first click, and what batch.js needs for the rest: four samples with their saved answers."""
    try: by = {i["id"]: i for i in json.loads((root / "photos.json").read_text(encoding="utf-8"))}; picked = [by[i] for i in BATCH]
    except (FileNotFoundError, ValueError, KeyError): return ""
    out = []
    for i in picked:
        g = i["guess"]; e = g["exact"]; step = (g.get("steps") or [None])[0]; title = "-".join("".join(c if c.isalnum() else " " for c in g["caption"]).split())[:32].strip("-")
        out.append({"raw": f"{i['id']}.jpg", "small": f"/demo/small/{i['id']}.jpg", "thumb": f"/demo/thumb/{i['id']}.jpg", "from": g["from"], "to": g["to"], "date": in_words(e, e if len(e) == 4 else None) if e else "", "file": e or "", "title": title, "step": step["did"] if step else "",
                    "why": f"The print says “{g['stamp_text']}”." if e else f"{g['clues'][0][0].upper()}{g['clues'][0][1:]}.", "question": g.get("question") or "", "ask": not e and g["to"] - g["from"] > WIDE, "known": int(i["date_from"][:4]), "source": in_words(i["date_from"], i.get("date_to"))})
    waiting = "".join(f'<li class="waiting"><img src="{p["small"]}" alt="" loading="lazy"><div><b>{escape(p["raw"])}</b><p class="soft">No date yet</p></div></li>' for p in out)
    return ('<div id="batch" data-stage="0"><ol class="stages" id="batch-stages" aria-label="The steps"><li aria-current="step">Waiting</li><li>Checkpoint</li><li>Dated</li><li>Approved</li><li>Rewound</li></ol>'
            '<div class="ask-bar"><button type="button" class="main" id="batch-go">Date the whole folder</button><p id="batch-say" role="status">Four prints wait in To date. None has a date.</p></div>'
            f'<div id="batch-after" class="two even" hidden><div><h3>Went back, on the practice Sprite</h3><ul class="ticks"><li>The catalog, to the checkpoint</li><li>The {len(out)} dates, captions and corrections</li><li>All {len(out)} prints wait to be dated again</li></ul></div><div><h3>Still in the practice Box, as Box doesn’t rewind</h3><ul class="ticks"><li>The {len(out)} originals, never changed</li><li>The {len(out)} dated copies, until the owner deletes them</li><li>A note in “Undo history” that lists those copies</li></ul></div><p class="row"><a class="btn main" href="#inside">Next: look in Box</a></p></div>'
            '<div class="bench"><div class="bay"><h3>Practice Box</h3><div class="drawer all"><span>To date</span>' + "".join(f'<img src="{p["small"]}" alt="{escape(p["raw"])}" loading="lazy">' for p in out) + '</div><p class="good" id="batch-stay">Untouched originals</p>'
            '<p class="path">Finished, by decade</p><div id="batch-done"><p class="soft">No dated copies yet</p></div><details id="batch-index"><summary>Archive Index.md: empty</summary><p class="soft">It gets a line for each photo that is filed.</p></details></div>'
            f'<div class="bay sprite"><h3>Practice Sprite</h3><p class="saved">Checkpoint <span class="stamp" id="batch-clock">--:--:--</span> <span id="batch-count">{len(out)} waiting, 0 drafted, 0 filed</span></p><ul id="batch-rows">{waiting}</ul></div></div>'
            '<script type="application/json" id="batch-data">' + json.dumps(out, ensure_ascii=False).replace("<", "\\u003c") + "</script></div>")


@functools.lru_cache(4)
def rewound(root):
    """What the live Sprite really did in an Undo, from the log of the whole proof, and the clip with its label."""
    p, log = records(root).get("safety-proof", ({}, "")); lines = [l[4:].strip() for l in log.split("\n") if l.startswith("  ok ") and any(w in l for w in TOLD)]
    real = (f'<p><span class="badge live">Recorded on the live Sprite</span> {when(p["at"])}</p><ul class="ticks">' + "".join(f"<li>{escape(l[0].upper() + l[1:])}.</li>" for l in lines) + "</ul>"
            '<p class="soft">The batch was empty. This tested the rewind itself, not dating a whole folder. A live folder batch hasn’t been recorded yet.</p>') if len(lines) == len(TOLD) and (p.get("undo") or {}).get("original_unchanged") else '<p class="soft">There is no saved result from the live Sprite right now.</p>'
    return (f'<div class="also stack"><h3>What the live Sprite did</h3>{real}<p>The real Undo takes the whole Sprite back for everyone, so only the owner can press it. The originals stay in Box.</p><details><summary>Watch an Undo (practice clip, with stand-ins)</summary><figure class="clip"><figcaption><b>{UNDO_CAPTION}</b> <a href="/demo/safety-proof.log">See the real restore, recorded on the live Sprite</a></figcaption><video src="/static/undo.mp4" poster="/static/undo.webp" width="1000" height="640" controls muted playsinline preload="none" aria-label="An Undo. {UNDO_CAPTION}"></video></figure></details></div>')


@functools.lru_cache(4)
def started(root):
    """What the scanning table and the sample timeline look like once the page is awake, so that nothing moves then. The scripts draw the
    same again, with buttons that work."""
    items = json.loads(f.read_text(encoding="utf-8")) if (f := root / "photos.json").exists() else []; picks = sorted((i for i in items if i.get("pick")), key=lambda i: i["pick"])
    table = ('<div class="table pre"><div class="top"><h2>Try it with a print</h2></div><div class="row"><button class="main" disabled>Hold it up to the camera</button><button disabled>Choose a photo of it</button></div><div class="near"><h3>No print nearby? Pick one off our table.</h3><div class="samples">'
             + "".join(f'<button disabled aria-label="Scan this sample: {escape(i["caption"])}"><img src="/demo/small/{i["id"]}.jpg" alt="" loading="lazy"></button>' for i in picks) + '</div></div><p class="soft foot"><span class="busy" aria-hidden="true"></span> Waking up the Sprite (a few seconds). It sleeps when nobody is here.</p></div>')
    years = sorted(p["date"][:4] for p in json.loads(f.read_text(encoding="utf-8"))["photos"]) if (f := root / "inside.json").exists() else []; span = f"{years[0]}–{years[-1]}" if years else "&nbsp;"
    try: s = json.loads((root / "ripple.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError): return table, '<p class="soft">Opening the file.</p>', span, str(len(items) or "&nbsp;")
    card = lambda p: (f'<article class="ripple"><img src="{p["thumb"]}" alt="{escape(p["caption"])}" loading="lazy"><div class="stack" style="gap:6px"><b>{escape(p["caption"])}</b><p class="soft">In the photo: {escape(", ".join(p["who"]))}.</p><div class="found">{p["before"]}</div>'
                      f'<p class="{"good" if p["held"] else "bad"}">{"✓ Fits" if p["held"] else "✗ Misses"} the real date: {p["known"]}</p>' + ("" if p["held"] else '<p class="soft">The planted mistake is to blame: the file says she was born in 1938.</p>') + "</div></article>")
    ripple = ('<div class="two"><div class="stack"><div class="chips">' + "".join(f'<button disabled{"" if n else " class=on"}>{p["label"]}</button>' for n, p in enumerate(s["presets"])) + '<button disabled>Start again</button></div><label>Family timeline.md'
              f'<textarea class="file" rows="11" readonly>{escape(s["text"])}</textarea></label><div><p class="soft">No change yet. Start with “Fix the wrong year”, or type in the file.</p></div><div class="row"><button class="main" disabled>Approve, and date again (0 AI calls)</button></div></div>'
              '<div class="stack"><div></div><div class="stack">' + "".join(map(card, s["photos"])) + "</div></div></div>")
    return table, ripple, span, str(len(items))


def verdict(known, r): return "yes" if r[0] <= known[0] and known[1] <= r[1] else "partly" if r[0] <= known[1] and known[0] <= r[1] else "no"      # accuracy.py prints the README's table with this too


@functools.lru_cache(4)
def scored(root):
    """How good the saved answers are, as (one line for the top, the table), with every miss in it."""
    items = json.loads(f.read_text(encoding="utf-8")) if (f := root / "photos.json").exists() else []; years = lambda r: str(r[0]) if r[0] == r[1] else f"{r[0]} to {r[1]}"
    rows = sorted(((int(i["date_from"][:4]), int((i.get("date_to") or i["date_from"])[:4])), i["id"], (i["guess"]["from"], i["guess"]["to"])) for i in items); said = [verdict(k, g) for k, _, g in rows]
    if not rows: return "", ""
    line = f"Saved answers: {said.count('yes')} of {len(rows)} right, {said.count('partly')} partly, {said.count('no')} wrong"
    body = "".join(f'<tr><th scope="row">{escape(id.replace("-", " ").capitalize())}</th><td>{years(k)}</td><td>{years(g)}</td><td class="{"good" if v == "yes" else "bad"}">{ {"yes": "Right", "partly": "Partly", "no": "Wrong"}[v]}</td></tr>' for (k, id, g), v in zip(rows, said))
    return f'{line} (<a href="#accuracy">misses shown below</a>).', (f'<p>{line}. “Partly” means the source only gives a few years, and the answer covers some of them. Twelve well-known photos are a demonstration, not a benchmark.</p><table class="uses"><thead><tr><th scope="col">Sample</th><th scope="col">Known year</th><th scope="col">Gemini said</th><th scope="col">Right?</th></tr></thead><tbody>{body}</tbody></table>')


def lives(cfg):
    """The quiet line under the scanning table. app.js adds what is connected."""
    if cfg.role == "web": return "You are at the front door, a small Fly.io computer of its own. It holds no family photos and has no connectors."
    return "This page runs on its own Sprite, a small Fly.io computer that sleeps when nobody is here. Keys are kept outside the Sprite, never on it." if cfg.backend == "sprite" else ""


@functools.lru_cache(32)
def _packed(path, _): b = path.read_bytes(); return b, gzip.compress(b, 9, mtime=0)


def text(name, accept):
    """A script, a style sheet or the icon as (headers, bytes), packed if the browser takes that. None for any other file."""
    path = config.HERE / "static" / name; kind = KINDS.get(path.suffix)
    if not kind or "/" in name or not path.is_file(): return None
    plain, packed = _packed(path, path.stat().st_mtime_ns); zipped = "gzip" in accept
    return {"Content-Type": kind, "Cache-Control": "public, max-age=300", "Vary": "Accept-Encoding", **({"Content-Encoding": "gzip"} if zipped else {})}, packed if zipped else plain
