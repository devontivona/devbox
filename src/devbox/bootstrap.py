"""One-time host bootstrap (``devbox setup``) and health check (``devbox doctor``).

Installs the ``caddy`` and ``cloudflared`` binaries into ``~/.local/bin`` (no
sudo), creates the Cloudflare tunnel + wildcard ingress, installs the three
systemd user units, and enables linger so everything starts at boot.
"""

from __future__ import annotations

import platform
import stat
import urllib.request
from pathlib import Path

from . import systemd, tunnel
from .caddy import render_caddyfile
from .config import (
    CADDY_UNIT,
    CADDYFILE_PATH,
    CONFIG_DIR,
    PROJECT_UNIT_TEMPLATE,
    TUNNEL_UNIT,
    Registry,
)
from .util import LOCAL_BIN, ok, run, warn, which

CADDY_DOWNLOAD = "https://caddyserver.com/api/download?os=linux&arch={arch}"
CLOUDFLARED_DOWNLOAD = (
    "https://github.com/cloudflare/cloudflared/releases/latest/download/"
    "cloudflared-linux-{arch}"
)


def _arch() -> str:
    return {"x86_64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(
        platform.machine(), "amd64"
    )


def _download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".download")
    urllib.request.urlretrieve(url, tmp)  # noqa: S310 (trusted vendor URLs)
    tmp.chmod(tmp.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    tmp.replace(dest)
    return dest


def ensure_caddy() -> str:
    found = which("caddy")
    if found:
        return found
    dest = LOCAL_BIN / "caddy"
    _download(CADDY_DOWNLOAD.format(arch=_arch()), dest)
    ok(f"installed caddy → {dest}")
    return str(dest)


def ensure_cloudflared() -> str:
    found = tunnel.cloudflared_bin()
    if found:
        return found
    dest = LOCAL_BIN / "cloudflared"
    _download(CLOUDFLARED_DOWNLOAD.format(arch=_arch()), dest)
    ok(f"installed cloudflared → {dest}")
    return str(dest)


def cloudflare_authenticated() -> bool:
    return (tunnel.CLOUDFLARED_DIR / "cert.pem").exists()


def is_setup() -> tuple[bool, str]:
    """Cheap check used to guard project commands. Returns (ok, reason)."""
    if not which("caddy"):
        return False, "caddy not installed"
    if not tunnel.cloudflared_bin():
        return False, "cloudflared not installed"
    if not (systemd.SYSTEMD_USER_DIR / PROJECT_UNIT_TEMPLATE).exists():
        return False, "systemd units not installed"
    if not tunnel.TUNNEL_CONFIG_PATH.exists():
        return False, "cloudflare tunnel not configured"
    return True, ""


def setup(domain: str) -> None:
    """Idempotent host bootstrap."""
    LOCAL_BIN.mkdir(parents=True, exist_ok=True)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)

    caddy_bin = ensure_caddy()
    ensure_cloudflared()

    if not cloudflare_authenticated():
        raise RuntimeError(
            "Cloudflare login required. Run:\n"
            "    cloudflared tunnel login\n"
            "(opens a browser to authorize a zone), then re-run `devbox setup`."
        )

    uuid = tunnel.get_or_create_tunnel()
    ok(f"tunnel '{tunnel.TUNNEL_NAME}' = {uuid}")
    tunnel.write_tunnel_config(uuid, domain)
    ok(f"wrote {tunnel.TUNNEL_CONFIG_PATH} (ingress *.{domain} → local Caddy)")

    # One proxied wildcard CNAME covers every project, so `devbox add` never has
    # to create a per-subdomain record — new project URLs resolve immediately.
    res = tunnel.route_wildcard_dns(domain)
    if tunnel.route_dns_ok(res):
        ok(f"DNS → *.{domain} (proxied wildcard; subdomains resolve instantly)")
    else:
        warn(
            f"could not create wildcard DNS for *.{domain}: "
            f"{(res.stderr or res.stdout).strip()}\n"
            "  Add a proxied CNAME *.<domain> → the devbox tunnel in Cloudflare, "
            "or re-run `devbox setup` once DNS access is available."
        )

    # Render an initial Caddyfile from whatever is already in the registry.
    reg = Registry.load()
    reg.domain = domain
    reg.save()
    CADDYFILE_PATH.write_text(render_caddyfile(reg))

    # Install units.
    systemd.write_unit(CADDY_UNIT, systemd.render_caddy_unit(caddy_bin, CADDYFILE_PATH))
    systemd.write_unit(
        TUNNEL_UNIT,
        systemd.render_tunnel_unit(tunnel.cloudflared_bin(), tunnel.TUNNEL_CONFIG_PATH),
    )
    systemd.write_unit(PROJECT_UNIT_TEMPLATE, systemd.render_project_template())
    systemd.daemon_reload()
    ok("installed systemd user units")

    systemd.enable_now(CADDY_UNIT)
    systemd.enable_now(TUNNEL_UNIT)
    ok("enabled + started devbox-caddy and devbox-tunnel")

    if not systemd.linger_enabled():
        r = systemd.enable_linger()
        if r.ok:
            ok("enabled linger (services start at boot)")
        else:
            warn(
                "could not enable linger automatically; run:\n"
                f"    sudo loginctl enable-linger {Path.home().name}"
            )
    else:
        ok("linger already enabled")


def doctor(domain: str) -> bool:
    """Print a health report. Returns True if everything looks healthy."""
    from rich.table import Table

    from .util import console

    reg = Registry.load()
    table = Table(title="devbox doctor")
    table.add_column("check")
    table.add_column("status")

    all_ok = True

    def row(label: str, good: bool, detail: str = "") -> None:
        nonlocal all_ok
        all_ok = all_ok and good
        mark = "[green]ok[/green]" if good else "[red]FAIL[/red]"
        table.add_row(label, f"{mark} {detail}".strip())

    row("caddy installed", bool(which("caddy")), which("caddy") or "")
    row(
        "cloudflared installed",
        bool(tunnel.cloudflared_bin()),
        tunnel.cloudflared_bin() or "",
    )
    row("cloudflare authenticated", cloudflare_authenticated())
    row("tunnel exists", bool(tunnel.tunnel_uuid()), tunnel.tunnel_uuid() or "")
    row("tunnel config", tunnel.TUNNEL_CONFIG_PATH.exists(), str(tunnel.TUNNEL_CONFIG_PATH))
    row(
        "wildcard DNS",
        tunnel.wildcard_dns_resolves(domain),
        f"*.{domain} resolves",
    )
    row("caddyfile", CADDYFILE_PATH.exists(), str(CADDYFILE_PATH))
    row("caddy daemon", systemd.is_active(CADDY_UNIT), systemd.active_state(CADDY_UNIT))
    row("tunnel daemon", systemd.is_active(TUNNEL_UNIT), systemd.active_state(TUNNEL_UNIT))
    row("linger enabled", systemd.linger_enabled())

    for p in sorted(reg.projects.values(), key=lambda x: x.name):
        if p.kind == "command":
            from .config import project_unit

            unit = project_unit(p.name)
            row(f"project {p.name}", systemd.is_active(unit), systemd.active_state(unit))
        else:
            root_ok = Path(p.root).is_dir()
            row(f"project {p.name} (static)", root_ok, p.root or "")

    console.print(table)
    return all_ok
