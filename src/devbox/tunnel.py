"""Cloudflare Tunnel integration via the ``cloudflared`` CLI.

Design: a single named tunnel (``devbox``) with one *wildcard* ingress rule
(``*.<domain>`` → local Caddy). Public reachability needs no open ports.

DNS is also a single *proxied* wildcard CNAME ``*.<domain>`` → the tunnel,
created once via ``cloudflared tunnel route dns`` (authenticated by the existing
``~/.cloudflared/cert.pem`` — no API token). Cloudflare opened proxied wildcard
records to all plans in Oct 2025, so this no longer needs Enterprise. Because
the record already covers every subdomain, ``devbox add`` creates **no**
per-project DNS record and a new project's URL resolves immediately — there is
no per-subdomain propagation wait. The wildcard ingress likewise means the
tunnel itself never needs reconfiguring per project.
"""

from __future__ import annotations

import json
from pathlib import Path

from .config import CADDY_HTTP_PORT, TUNNEL_NAME
from .util import Result, run, which

CLOUDFLARED_DIR = Path.home() / ".cloudflared"
TUNNEL_CONFIG_PATH = CLOUDFLARED_DIR / "config.yml"


def cloudflared_bin() -> str | None:
    return which("cloudflared")


def _cf(*args: str, **kw) -> Result:
    bin = cloudflared_bin()
    if not bin:
        raise RuntimeError("cloudflared is not installed; run `devbox setup`")
    return run([bin, *args], **kw)


def list_tunnels() -> list[dict]:
    if not cloudflared_bin():
        return []
    r = _cf("tunnel", "list", "--output", "json")
    if not r.ok or not r.stdout.strip():
        return []
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError:
        return []
    return data or []  # cloudflared emits JSON `null` when there are no tunnels


def tunnel_uuid() -> str | None:
    for t in list_tunnels():
        if t.get("name") == TUNNEL_NAME:
            return t.get("id")
    return None


def get_or_create_tunnel() -> str:
    """Return the devbox tunnel's UUID, creating it if necessary."""
    uuid = tunnel_uuid()
    if uuid:
        return uuid
    r = _cf("tunnel", "create", TUNNEL_NAME, check=True)
    uuid = tunnel_uuid()
    if not uuid:
        raise RuntimeError(f"created tunnel but could not find its UUID:\n{r.stdout}")
    return uuid


def credentials_file(uuid: str) -> Path:
    return CLOUDFLARED_DIR / f"{uuid}.json"


def write_tunnel_config(uuid: str, domain: str) -> bool:
    """Write config.yml with a wildcard ingress to local Caddy. Returns changed."""
    CLOUDFLARED_DIR.mkdir(parents=True, exist_ok=True)
    content = (
        f"tunnel: {uuid}\n"
        f"credentials-file: {credentials_file(uuid)}\n"
        "ingress:\n"
        f'  - hostname: "*.{domain}"\n'
        f"    service: http://localhost:{CADDY_HTTP_PORT}\n"
        "  - service: http_status:404\n"
    )
    if TUNNEL_CONFIG_PATH.exists() and TUNNEL_CONFIG_PATH.read_text() == content:
        return False
    TUNNEL_CONFIG_PATH.write_text(content)
    return True


# A subdomain that no project will ever use, for probing whether the wildcard
# DNS record is live (any label resolves once ``*.<domain>`` exists).
WILDCARD_PROBE = "devbox-wildcard-probe"


def route_wildcard_dns(domain: str) -> Result:
    """Create the single proxied wildcard CNAME ``*.<domain>`` → the devbox tunnel.

    One record covers every project subdomain, so ``devbox add`` never creates
    (or waits on the propagation of) a per-subdomain record. Idempotent: if the
    wildcard already points at this tunnel, cloudflared treats it as success; a
    conflicting record surfaces as an error.
    """
    return _cf("tunnel", "route", "dns", TUNNEL_NAME, f"*.{domain}")


def route_dns_ok(result: Result) -> bool:
    """True if the record now points at our tunnel (incl. 'already exists')."""
    if result.ok:
        return True
    blob = (result.stdout + result.stderr).lower()
    return "already" in blob and "exists" in blob


def wildcard_dns_resolves(domain: str) -> bool:
    """Best-effort: does an arbitrary subdomain resolve? (i.e. is the wildcard live)."""
    import socket

    try:
        socket.getaddrinfo(f"{WILDCARD_PROBE}.{domain}", 443)
        return True
    except OSError:
        return False
