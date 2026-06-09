"""Detect which TCP port a command-type project listens on.

A dev command is usually a wrapper chain (``npm`` → ``node`` → ``next-server``),
so we can't just look at the unit's MainPID. Instead we read the *cgroup* of the
``devbox@<name>`` unit — which contains every process the service spawned — and
match those PIDs against the listening sockets reported by ``ss``.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

from . import systemd
from .config import project_unit

CGROUP_ROOT = Path("/sys/fs/cgroup")
_PID_RE = re.compile(r"pid=(\d+)")


def _cgroup_path(name: str) -> Path | None:
    r = systemd.systemctl_user("show", project_unit(name), "-p", "ControlGroup")
    val = r.stdout.strip().split("=", 1)[-1] if "=" in r.stdout else ""
    if not val:
        return None
    return CGROUP_ROOT / val.lstrip("/")


def cgroup_pids(name: str) -> set[int]:
    """All PIDs belonging to the project's service (recursively)."""
    base = _cgroup_path(name)
    pids: set[int] = set()
    if not base or not base.exists():
        return pids
    for procs in base.rglob("cgroup.procs"):
        try:
            for line in procs.read_text().split():
                pids.add(int(line))
        except (OSError, ValueError):
            continue
    return pids


def _listening_ports() -> list[tuple[int, int]]:
    """Return (port, pid) for every listening TCP socket with a known PID."""
    from .util import run

    out = run(["ss", "-tlnHp"]).stdout
    results: list[tuple[int, int]] = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        local = parts[3]  # e.g. 0.0.0.0:3000 or [::]:3000
        try:
            port = int(local.rsplit(":", 1)[1])
        except (IndexError, ValueError):
            continue
        for m in _PID_RE.finditer(line):
            results.append((port, int(m.group(1))))
    return results


def detect_port(name: str, timeout: float = 25.0, interval: float = 0.4) -> int | None:
    """Poll until the service opens a listening port, or time out.

    Returns the lowest matching port (dev servers occasionally open an extra
    debug port; the primary one is usually the lowest), or None on timeout.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        pids = cgroup_pids(name)
        if pids:
            matches = sorted({port for port, pid in _listening_ports() if pid in pids})
            if matches:
                return matches[0]
        time.sleep(interval)
    return None
