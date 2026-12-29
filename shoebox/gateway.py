"""Calls through the Sprites connector gateway. It adds the credential outside this machine, so no key is ever here."""
import json
import subprocess
import urllib.error
import urllib.request

GATEWAY = "http://sprite.internal/v1/gateway"
QUIET = False                      # the gateway gave no list of connectors when it was last asked, as in the first seconds after a deploy


class ServiceError(Exception):
    def __init__(self, message, status=None, body=b""):
        super().__init__(message); self.status, self.body = status, body


def passing(e) -> bool:
    """A failure that goes away by itself: no connection, a 502, 503 or 504, or the gateway's own 5xx while it can't reach the sign-in
    service yet, as in the first minute after a deploy. A refusal (401, 403), a missing thing (404) or an odd answer isn't one."""
    return isinstance(e, ServiceError) and (e.status in (None, 502, 503, 504) or e.status >= 500 and b"oauth_unreachable" in (e.body or b""))


def quiet() -> bool: return QUIET


def request(url, body=None, headers=None, method=None, timeout=30, limit=None) -> bytes:
    q = urllib.request.Request(url, body, {"User-Agent": "shoebox/1.0", **(headers or {})}, method=method)
    try:
        with urllib.request.urlopen(q, timeout=timeout) as r: b = r.read(limit + 1 if limit else None)
    except urllib.error.HTTPError as e:
        b = e.read(); raise ServiceError(f"HTTP {e.code}: {b[:200].decode(errors='replace')}", e.code, b) from None
    except (urllib.error.URLError, OSError) as e: raise ServiceError(f"no answer: {getattr(e, 'reason', e)}") from None
    if limit and len(b) > limit: raise ServiceError("the answer was too big", 413)
    return b


def _mine(provider: str) -> dict:
    global QUIET
    try: got = json.loads(request(f"{GATEWAY}/list", timeout=8)); QUIET = False
    except (ServiceError, ValueError):
        try: got = json.loads(subprocess.run(["sprite-env", "connectors", "list"], capture_output=True, text=True, timeout=10).stdout); QUIET = False
        except (OSError, subprocess.SubprocessError, ValueError): QUIET = True; return {}
    for c in got.get("connections") or []:
        url = str(c.get("gateway_base_url") or "")
        if c.get("provider") == provider and url.startswith("http://sprite.internal/"): return c
    return {}


def find(provider: str) -> str | None:
    """The gateway address of a connector this Sprite may use, or None. Checked on every call, since access can change."""
    return _mine(provider).get("gateway_base_url", "").rstrip("/") or None


def example(provider: str) -> str: return str(_mine(provider).get("usage_snippet") or "")[:600]
