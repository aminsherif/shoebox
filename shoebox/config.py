"""Settings. Everything that lives on disk is under one data folder, so a checkpoint captures all of it.

No key for Fly.io, Box, Tigris or Gemini is ever read here: on a Sprite the connector gateway adds them outside the machine.
"""
import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MB = 1024 * 1024
BOX_LINK = re.compile(r"https://(?:[a-z0-9-]+\.){0,3}box\.com/[A-Za-z0-9/_.~-]+")


def code_version(roots=(HERE, ROOT / "demo")) -> str:
    """Changes whenever anything a deploy replaces does: the program, its pages or the samples. An Undo point from an older one is
    refused, since going back would undo the deploy too. Every file is read each time, so a same-size rewrite is never missed."""
    found = sorted((p.relative_to(r.parent).as_posix(), p) for r in roots for p in r.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    h = hashlib.sha256()
    for name, p in found: b = p.read_bytes(); h.update(f"{name}\0{len(b)}\0".encode() + b)
    return h.hexdigest()[:12]


@dataclass
class Config:
    data: Path = ROOT / "data"
    demo: Path = ROOT / "demo"
    backend: str = "local"                    # "local" uses stand-ins for Box, Tigris, Gemini and Sprites. "sprite" is the real thing
    org: str = ""
    main_name: str = "shoebox-main"           # Box, Tigris and Gemini are granted to names that start with this
    review_name: str = "grandma-review"       # so this name must not
    web_name: str = "shoebox-web"             # the optional front door. The connectors don't know this name either
    role: str = ""                            # "" is everything on one Sprite. "web" is the front door, and "vault" is the main Sprite behind it
    vault_url: str = ""                       # where the front door finds the vault: http://vault-api--shoebox-main.sprite.internal
    vault_port: int = 8081                    # the vault's second port, for the front door only
    local_name: str = ""                      # stand-in for the name in the web address, local runs only
    base_url: str = ""
    host: str = "0.0.0.0"
    port: int = 8080
    owner_hash: str = ""                      # scrypt hash of the owner's passcode, never the passcode
    gemini_model: str = "gemini-3.5-flash-lite"
    max_upload: int = 8 * MB
    max_pixels: int = 50_000_000
    guest_ai_per_visitor: int = 3
    guest_ai_per_day: int = 40
    guest_live_per_visitor: int = 2           # live runs on the samples have their own small count, apart from the one for visitors' photos
    guest_live_per_day: int = 40
    owner_ai_per_day: int = 200
    guest_searches_per_visitor: int = 40      # each search is one small request to Pinecone's free plan
    guest_searches_per_day: int = 800
    owner_searches_per_day: int = 500
    voices_per_day: int = 100                 # recordings sent to Deepgram, all of them from Grandma's page
    guest_scans_per_visitor: int = 12
    guest_scans_per_day: int = 150
    guest_samples_per_visitor: int = 100      # the samples use no Gemini, so they have their own, higher limits
    guest_samples_per_day: int = 1500
    tigris_bucket: str = ""                   # the private bucket used when Box isn't connected. deploy.sh sets it
    tigris_max_bytes: int = 4_000_000_000     # the free tier is 5 GB
    tigris_max_calls: int = 8000              # writes and lists a month. The free tier is 10,000
    local_archive: str = "box"                # local runs only: "box", "tigris" or "none"
    guest_hours: int = 24                     # guest scans are cleared off the Sprite after this
    public_box_url: str = ""                  # a public link the owner made in Box, shown to judges. Shoebox never makes one
    spend: str = ""                           # dollars a month, written by deploy.sh once Fly.io has taken the limit
    platform: dict = field(default_factory=dict)

    @property
    def db(self): return self.data / "catalog.sqlite3"
    @property
    def photos(self): return self.data / "photos"
    @property
    def fallback_name(self): return self.main_name + "-b"

    def public_url(self, name: str) -> str:
        """The address of the web page on a Sprite. The pattern is from the Sprites 2 "Per-service URLs" page."""
        if self.backend == "local":
            return self.platform.get("local_urls", {}).get(name) or self.base_url
        return f"https://http--{name}--default--{self.org}.sprites.app"

    def undo_mode(self): return self.platform.get("undo", "restore")       # or "fork"
    def review_mode(self): return self.platform.get("review", "fork")      # or "readonly"

    def load_platform(self):
        """What smoke.sh found out about this account. Read each time, since smoke.sh may write it while we run."""
        try: self.platform = json.loads((self.data / "platform.json").read_text())
        except (FileNotFoundError, ValueError): pass
        return self.platform


def load() -> Config:
    c = Config(data=Path(os.environ.get("SHOEBOX_DATA", ROOT / "data")).resolve())
    c.data.mkdir(parents=True, exist_ok=True)
    f = c.data / "config.json"
    if f.exists():
        for k, v in json.loads(f.read_text()).items():
            if k in ("backend", "org", "main_name", "review_name", "owner_hash", "gemini_model", "base_url", "tigris_bucket", "spend", "public_box_url", "role", "vault_url") or k.startswith(("guest_", "owner_ai")):
                setattr(c, k, v)
    for k in ("backend", "local_name", "local_archive", "base_url", "host", "public_box_url", "role", "vault_url"):
        if os.environ.get("SHOEBOX_" + k.upper()): setattr(c, k, os.environ["SHOEBOX_" + k.upper()])
    c.port = int(os.environ.get("SHOEBOX_PORT", c.port)); c.vault_port = int(os.environ.get("SHOEBOX_VAULT_PORT", c.vault_port)); c.vault_url = c.vault_url.rstrip("/")
    if c.role not in ("", "web", "vault"): raise SystemExit("SHOEBOX_ROLE can be web, vault or nothing.")
    if c.role == "vault" and c.port == c.vault_port: raise SystemExit("The vault needs two different ports.")
    if c.vault_url and not re.fullmatch(r"http://[a-z0-9.-]+(:\d{1,5})?", c.vault_url): raise SystemExit("SHOEBOX_VAULT_URL should look like http://vault-api--shoebox-main.sprite.internal")
    if c.backend == "local":
        c.local_name = c.local_name or c.main_name
        c.base_url = c.base_url or f"http://127.0.0.1:{c.port}"
    if c.web_name.startswith(c.main_name): raise SystemExit("The front door's name must not start with the main name, or the connectors would let it in.")
    if c.review_name.startswith(c.main_name):
        raise SystemExit("The review copy's name must not start with the main name, or Box and Tigris would let it in.")
    if c.public_box_url and not BOX_LINK.fullmatch(c.public_box_url): print("SHOEBOX_PUBLIC_BOX_URL isn't an https address at box.com, so it isn't shown", flush=True); c.public_box_url = ""
    c.load_platform()
    return c
