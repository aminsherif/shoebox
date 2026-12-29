"""The front page and its files, without Flask or any image library, so that they can be sent while the rest of the program still loads."""
import datetime
import functools
import gzip
import json
from html import escape

from . import config

SAFE = {"Content-Security-Policy": "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}
STRIP = '<a href="{}" target="_blank" rel="noopener noreferrer">The real Box folder ↗</a>'      # config.py has checked the address
BUTTON = '<a class="btn" href="{}" target="_blank" rel="noopener noreferrer">View the real Box folder ↗</a>'
KINDS = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}


def here(cfg):
    if cfg.role == "web": return "Front door on its own Sprite · No connectors attached"
    return "Running on Fly.io Sprites · No API keys on disk" if cfg.backend == "sprite" else "Practice run on one computer"


def page(cfg, site, where) -> str:
    """The front page, whole, before any script runs. Only public samples are in it, whoever asks: what the owner sees comes later, from
    /api/state. Link previews need whole addresses. `site` comes from the settings, never from the request."""
    t = (config.HERE / "static" / "index.html").read_text(encoding="utf-8"); url = cfg.public_box_url; way, inside = boxed(cfg.demo); checks, proof = proven(cfg.demo)
    for k, v in {"site": site, "here": where, "runs": str(cfg.guest_live_per_day), "box": STRIP.format(url) if url else "", "box-button": BUTTON.format(url) if url else "", "way": way, "inside": inside, "checks": checks, "proof": proof}.items(): t = t.replace("{{" + k + "}}", v)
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
    shots = "".join(f'<figure><img src="{escape(p["thumb"])}" alt="{escape(p["caption"])}" loading="lazy"><figcaption><b>Date taken: {p["date"]}</b><br>{escape(p["file"])}</figcaption></figure>' for p in by.get("1940s", []))
    return way, ('<div class="box"><div class="tree" role="group" aria-label="Folders and files"><b class="step">1. New prints</b>' + tab("To date", "folder all", len(photos)) + '<b class="step">2. Finished, by decade</b>' + "".join(tab(d, "folder", len(l)) for d, l in by.items())
                 + '<b class="step">3. Files anyone can read</b>' + tab("Archive Index.md", "file", "") + tab("Needs Grandma.md", "file", "") + '</div><div class="pane stack" role="region" aria-label="What is in it"><p class="path">Shoebox / Public samples / Finished / 1940s</p>'
                 '<p class="soft says"><span class="badge">Saved copy</span> This is Shoebox’s own copy of what it puts there.</p><p>A dated copy goes in the folder of its decade. The date is inside the photo file, where Windows and Google Photos look for it.</p><div class="shots">' + shots + "</div></div></div>")


ASKED = (("box", "Box", "the family archive"), ("gemini", "Gemini", "looks at the photo"), ("pinecone", "Pinecone", "finds photos that are alike"), ("tigris", "Tigris", "only when Box isn’t connected"))


@functools.lru_cache(4)
def proven(root):
    """The recorded safety proof, as (how many checks passed, the table and the log). Only what scripts/prove.sh wrote down is said here."""
    try: p, log = json.loads((root / "safety-proof.json").read_text(encoding="utf-8")), (root / "safety-proof.log").read_text(encoding="utf-8")
    except (FileNotFoundError, ValueError): p, log = {}, ""
    if p.get("passed") is not True: return "", '<p class="soft">There is no saved proof to show right now.</p>'
    at = datetime.datetime.fromisoformat(p["at"].replace("Z", "+00:00")); lines = log.rstrip().split("\n"); ok = [l for l in lines if l.startswith("  ok ")]
    cell = lambda n, want, yes: f'<td class="{"good" if want else "bad"}">{yes} ({n})</td>' if n else "<td>Not tested yet</td>"
    rows = "".join(f'<tr><th scope="row">{name}<br><span>{what}</span></th>' + cell(p.get(k, {}).get("main"), True, "Allowed") + cell(p.get(k, {}).get("copy"), False, "Refused") + "</tr>" for k, name, what in ASKED)
    if (p.get("network") or {}).get("deny_all"): rows += '<tr><th scope="row">Any outside website<br><span>deny-all network policy</span></th><td class="good">Blocked</td><td class="good">Blocked</td></tr>'
    later = "" if "pinecone" in p else '<p class="soft">Pinecone was connected after this was recorded. Its row fills in when the test is run and recorded again.</p>'
    told = "".join(f'<p class="good">✓ ok  {escape(l[4:].strip())}</p>' if l in ok else f'<p class="{"soft" if l.startswith(" ") else "head"}">{escape(l.strip())}</p>' for l in lines)
    return f"{len(ok)} checks passed", (f'<p><span class="badge live">Recorded on the live Sprites</span> <time datetime="{escape(p["at"])}">{at.day} {at:%B %Y, %H:%M} UTC</time></p><div class="wide-table"><table><thead><tr><th scope="col">Asked for</th><th scope="col">Main Sprite<br><span>the owner’s</span></th><th scope="col">Grandma’s forked Sprite<br><span>her copy</span></th></tr></thead><tbody>{rows}</tbody></table></div>{later}'
        f'<details><summary>The raw log, line by line</summary><div class="log">{told}</div><p><a href="/demo/safety-proof.log">Open it as a text file</a></p></details>')


@functools.lru_cache(32)
def _packed(path, _): b = path.read_bytes(); return b, gzip.compress(b, 9, mtime=0)


def text(name, accept):
    """A script or a style sheet as (headers, bytes), packed if the browser takes that. None for any other file."""
    path = config.HERE / "static" / name; kind = KINDS.get(path.suffix)
    if not kind or "/" in name or not path.is_file(): return None
    plain, packed = _packed(path, path.stat().st_mtime_ns); zipped = "gzip" in accept
    return {"Content-Type": kind, "Cache-Control": "public, max-age=300", "Vary": "Accept-Encoding", **({"Content-Encoding": "gzip"} if zipped else {})}, packed if zipped else plain
