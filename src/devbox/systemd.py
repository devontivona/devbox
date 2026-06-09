"""systemd *user* service management.

Three kinds of units, all under ``~/.config/systemd/user`` and started at boot
via ``loginctl enable-linger``:

* ``devbox-caddy.service`` / ``devbox-tunnel.service`` — the long-running daemons.
* ``devbox@.service`` — a template; one instance per command-type project. The
  instance's ExecStart is ``devbox _exec <name>``, which reads the registry and
  execs the project's command in its directory. Keeping the command in the
  registry (not baked into the unit) means ``devbox set`` never has to rewrite
  unit files.
"""

from __future__ import annotations

from pathlib import Path

from . import config
from .config import CADDY_UNIT, SYSTEMD_USER_DIR, TUNNEL_UNIT, project_unit
from .util import Result, run, systemctl_user, which


# ---------------------------------------------------------------------------
# Unit file rendering
# ---------------------------------------------------------------------------


def devbox_bin() -> str:
    """Absolute path to the installed ``devbox`` entry point.

    systemd user services don't inherit an interactive PATH, so the unit must
    reference the binary by absolute path.
    """
    found = which("devbox")
    if found:
        return found
    # Fallback to the conventional uv/pip user install location.
    return str(Path.home() / ".local" / "bin" / "devbox")


def render_project_template() -> str:
    return f"""[Unit]
Description=devbox project %i
After=network-online.target {CADDY_UNIT}
Wants=network-online.target

[Service]
Type=simple
ExecStart={devbox_bin()} _exec %i
Restart=always
RestartSec=3
TimeoutStartSec=0

[Install]
WantedBy=default.target
"""


def render_caddy_unit(caddy_bin: str, caddyfile: Path) -> str:
    return f"""[Unit]
Description=devbox Caddy router
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart={caddy_bin} run --config {caddyfile} --adapter caddyfile
ExecReload={caddy_bin} reload --config {caddyfile} --adapter caddyfile --force
Restart=always
RestartSec=3

[Install]
WantedBy=default.target
"""


def render_tunnel_unit(cloudflared_bin: str, tunnel_config: Path) -> str:
    return f"""[Unit]
Description=devbox Cloudflare tunnel
After=network-online.target {CADDY_UNIT}
Wants=network-online.target

[Service]
Type=simple
ExecStart={cloudflared_bin} tunnel --no-autoupdate --config {tunnel_config} run
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
"""


# ---------------------------------------------------------------------------
# File + daemon operations
# ---------------------------------------------------------------------------


def write_unit(name: str, content: str) -> bool:
    """Write a unit file; return True if the content changed."""
    SYSTEMD_USER_DIR.mkdir(parents=True, exist_ok=True)
    path = SYSTEMD_USER_DIR / name
    if path.exists() and path.read_text() == content:
        return False
    path.write_text(content)
    return True


def daemon_reload() -> Result:
    return systemctl_user("daemon-reload")


def enable_now(unit: str) -> Result:
    return systemctl_user("enable", "--now", unit)


def disable_now(unit: str) -> Result:
    return systemctl_user("disable", "--now", unit)


def start(unit: str) -> Result:
    return systemctl_user("start", unit)


def stop(unit: str) -> Result:
    return systemctl_user("stop", unit)


def restart(unit: str) -> Result:
    return systemctl_user("restart", unit)


def is_active(unit: str) -> bool:
    return systemctl_user("is-active", unit).stdout.strip() == "active"


def active_state(unit: str) -> str:
    """e.g. 'active (running)', 'failed', 'inactive'."""
    r = systemctl_user("show", unit, "-p", "ActiveState", "-p", "SubState")
    props = dict(
        line.split("=", 1) for line in r.stdout.splitlines() if "=" in line
    )
    active = props.get("ActiveState", "unknown")
    sub = props.get("SubState", "")
    return f"{active} ({sub})" if sub else active


def main_pid(unit: str) -> int | None:
    r = systemctl_user("show", unit, "-p", "MainPID")
    val = r.stdout.strip().split("=", 1)[-1] if "=" in r.stdout else "0"
    pid = int(val or "0")
    return pid or None


def status_text(unit: str) -> str:
    return systemctl_user("status", "--no-pager", unit).stdout


# -- project (template instance) helpers -----------------------------------


def enable_project(name: str) -> Result:
    return enable_now(project_unit(name))


def disable_project(name: str) -> Result:
    return disable_now(project_unit(name))


def restart_project(name: str) -> Result:
    return restart(project_unit(name))


def journal(name: str, follow: bool = False, lines: int = 200) -> int:
    """Stream a project's logs. Returns the exit code."""
    args = ["journalctl", "--user-unit", project_unit(name), "-n", str(lines)]
    if follow:
        args.append("-f")
    return run(args, capture=False).code


def enable_linger() -> Result:
    """Make user services start at boot (and survive logout)."""
    import getpass

    return run(["loginctl", "enable-linger", getpass.getuser()])


def linger_enabled() -> bool:
    import getpass

    r = run(["loginctl", "show-user", getpass.getuser(), "-p", "Linger"])
    return "Linger=yes" in r.stdout
