"""The front page and its files, without Flask or any image library, so that they can be sent while the rest of the program still loads."""
import functools
import gzip

from . import config

SAFE = {"Content-Security-Policy": "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}
STRIP = '<a href="{}" target="_blank" rel="noopener noreferrer">Inspect real Box folder ↗</a>'      # config.py has checked the address
BUTTON = '<a class="btn" href="{}" target="_blank" rel="noopener noreferrer">View the real Box folder ↗</a>'
KINDS = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}


def here(cfg):
    if cfg.role == "web": return "Front door on its own Sprite · No connectors attached"
    return "Running on Fly.io Sprites · No API keys on disk" if cfg.backend == "sprite" else "Practice run on one computer"


def page(cfg, site, where) -> str:
    """Link previews need whole addresses. `site` comes from the settings, never from the request."""
    t = (config.HERE / "static" / "index.html").read_text(encoding="utf-8"); url = cfg.public_box_url
    return t.replace("{{site}}", site).replace("{{here}}", where).replace("{{box}}", STRIP.format(url) if url else "").replace("{{box-button}}", BUTTON.format(url) if url else "")


@functools.lru_cache(32)
def _packed(path, _): b = path.read_bytes(); return b, gzip.compress(b, 9, mtime=0)


def text(name, accept):
    """A script or a style sheet as (headers, bytes), packed if the browser takes that. None for any other file."""
    path = config.HERE / "static" / name; kind = KINDS.get(path.suffix)
    if not kind or "/" in name or not path.is_file(): return None
    plain, packed = _packed(path, path.stat().st_mtime_ns); zipped = "gzip" in accept
    return {"Content-Type": kind, "Cache-Control": "public, max-age=300", "Vary": "Accept-Encoding", **({"Content-Encoding": "gzip"} if zipped else {})}, packed if zipped else plain
