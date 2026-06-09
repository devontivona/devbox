"""Reconcile derived state (Caddyfile + systemd units) with the registry.

The registry is the desired state. After any mutation the CLI calls
:func:`reconcile`, which:

1. re-renders and writes the Caddyfile, then asks the running Caddy daemon to
   hot-reload it (zero downtime);
2. ensures every command-type project has its ``devbox@<name>`` unit enabled and
   started (idempotent).

Unit *removal* and *restart-after-edit* are driven explicitly by the ``rm`` and
``set`` commands, which know exactly which project changed.
"""

from __future__ import annotations

from . import systemd
from .caddy import render_caddyfile
from .config import CADDY_UNIT, CADDYFILE_PATH, CONFIG_DIR, Registry


def write_caddyfile(reg: Registry) -> bool:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    content = render_caddyfile(reg)
    if CADDYFILE_PATH.exists() and CADDYFILE_PATH.read_text() == content:
        return False
    CADDYFILE_PATH.write_text(content)
    return True


def reload_caddy() -> None:
    """Hot-reload Caddy if its daemon is running."""
    if systemd.is_active(CADDY_UNIT):
        systemd.systemctl_user("reload", CADDY_UNIT)


def ensure_project_units(reg: Registry) -> None:
    for p in reg.projects.values():
        if p.kind == "command":
            systemd.enable_project(p.name)


def reconcile(reg: Registry) -> None:
    write_caddyfile(reg)
    ensure_project_units(reg)
    reload_caddy()
