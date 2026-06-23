"""devbox command-line interface.

NAME is also the subdomain: a project ``leo`` is published at
``https://leo.<domain>``. Static projects are served straight from disk by
Caddy; command projects run under a systemd user service and are reverse-proxied.
"""

from __future__ import annotations

import json as jsonlib
import os
from pathlib import Path
from typing import Optional

import typer
from rich.table import Table

from . import bootstrap, ports, systemd, tunnel
from .config import Project, Registry, project_unit, validate_name
from .reconcile import reconcile
from .util import console, err_console, fail, ok, warn

app = typer.Typer(
    help="Publish local dev projects to the public internet "
    "(Cloudflare Tunnel + Caddy + systemd).",
    no_args_is_help=True,
    add_completion=False,
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _require_setup() -> None:
    good, reason = bootstrap.is_setup()
    if not good:
        fail(f"devbox is not set up ({reason}). Run: devbox setup")
        raise typer.Exit(2)


def _publish_dns(reg: Registry) -> None:
    """Ensure the proxied wildcard ``*.<domain>`` CNAME exists.

    A single wildcard covers every project, so adding one needs no per-subdomain
    record and incurs no propagation wait — the new URL resolves immediately.
    Creating it is idempotent, so this also self-heals installs that predate the
    wildcard (e.g. set up before this was the default).
    """
    res = tunnel.route_wildcard_dns(reg.domain)
    if tunnel.route_dns_ok(res):
        ok(f"DNS → *.{reg.domain} (wildcard)")
    else:
        warn(
            f"could not ensure wildcard DNS for *.{reg.domain}: "
            f"{(res.stderr or res.stdout).strip()}\n"
            "  The project is live locally; add a proxied CNAME *.<domain> → the "
            "devbox tunnel in Cloudflare, or re-run once DNS access is available."
        )


# ---------------------------------------------------------------------------
# project management
# ---------------------------------------------------------------------------


@app.command()
def add(
    name: str = typer.Argument(..., help="Project name (also the subdomain)"),
    dir: Optional[Path] = typer.Option(
        None, "--dir", "-d", help="Project directory (default: current dir)"
    ),
    static: bool = typer.Option(
        False, "--static", help="Serve a static directory instead of running a command"
    ),
    root: Optional[Path] = typer.Option(
        None, "--root", help="Static subdir to serve (default: --dir)"
    ),
    cmd: Optional[str] = typer.Option(
        None, "--cmd", "-c", help='Command to run, e.g. "npm run dev"'
    ),
    port: Optional[int] = typer.Option(
        None, "--port", "-p", help="Port the command listens on"
    ),
    detect_port: bool = typer.Option(
        False, "--detect-port", help="Auto-detect the listening port after launch"
    ),
) -> None:
    """Add and publish a project at https://<name>.<domain>."""
    validate_name(name)
    _require_setup()
    project_dir = (dir or Path.cwd()).expanduser().resolve()
    if not project_dir.is_dir():
        fail(f"directory not found: {project_dir}")
        raise typer.Exit(1)

    reg = Registry.load()
    if reg.get(name):
        fail(f"project '{name}' already exists; use `devbox set` to edit it")
        raise typer.Exit(1)

    if static and cmd:
        fail("choose either --static or --cmd, not both")
        raise typer.Exit(1)

    if static:
        project = Project(
            name=name, kind="static", dir=str(project_dir),
            root=str((root or project_dir).expanduser().resolve()),
        )
        reg.add(project)
        reg.save()
        reconcile(reg)

    else:  # command project
        if not cmd:
            fail("command projects need --cmd (or use --static)")
            raise typer.Exit(1)
        if not port and not detect_port:
            fail("specify --port N or pass --detect-port")
            raise typer.Exit(1)
        project = Project(
            name=name, kind="command", dir=str(project_dir), cmd=cmd, port=port
        )
        reg.add(project)
        reg.save()
        # Start the service so it (a) runs and (b) opens its port for detection.
        systemd.enable_project(name)
        if detect_port:
            console.print(f"detecting port for '{name}' …")
            detected = ports.detect_port(name)
            if not detected:
                fail(
                    "could not detect a listening port. The service is running but "
                    "opened no TCP port within the timeout. Re-add with --port N."
                )
                raise typer.Exit(1)
            project.port = detected
            reg.save()
            ok(f"detected port {detected}")
        reconcile(reg)  # render upstream + reload caddy

    _publish_dns(reg)
    ok(f"published {project.url(reg.domain)}")


@app.command(name="set")
def set_cmd(
    name: str = typer.Argument(..., help="Project to edit"),
    dir: Optional[Path] = typer.Option(None, "--dir", "-d"),
    cmd: Optional[str] = typer.Option(None, "--cmd", "-c"),
    port: Optional[int] = typer.Option(None, "--port", "-p"),
    root: Optional[Path] = typer.Option(None, "--root"),
) -> None:
    """Edit an existing project's directory, command, port, or static root."""
    _require_setup()
    reg = Registry.load()
    p = reg.get(name)
    if not p:
        fail(f"no such project: {name}")
        raise typer.Exit(1)

    if dir is not None:
        p.dir = str(dir.expanduser().resolve())
    if root is not None and p.kind == "static":
        p.root = str(root.expanduser().resolve())
    if cmd is not None and p.kind == "command":
        p.cmd = cmd
    if port is not None and p.kind == "command":
        p.port = port

    reg.save()
    reconcile(reg)
    if p.kind == "command":
        systemd.restart_project(name)  # pick up new cmd/port/dir
    ok(f"updated {name} → {p.url(reg.domain)}")


@app.command()
def rm(
    name: str = typer.Argument(..., help="Project to remove"),
    purge_dns: bool = typer.Option(
        False, "--purge-dns", help="Also show how to remove the DNS record"
    ),
) -> None:
    """Unpublish and remove a project."""
    reg = Registry.load()
    p = reg.remove(name)
    if not p:
        fail(f"no such project: {name}")
        raise typer.Exit(1)
    if p.kind == "command":
        systemd.disable_project(name)
    reg.save()
    reconcile(reg)
    ok(f"removed {name}")
    if purge_dns:
        warn(
            f"DNS record {p.hostname(reg.domain)} was left in place "
            "(harmless; the tunnel now returns 404). Delete it in the Cloudflare "
            "dashboard if you want it gone."
        )


@app.command(name="list")
def list_cmd() -> None:
    """List all projects."""
    reg = Registry.load()
    if not reg.projects:
        console.print("[dim]no projects yet — add one with `devbox add`[/dim]")
        return
    table = Table(title=f"devbox projects (*.{reg.domain})")
    table.add_column("name")
    table.add_column("kind")
    table.add_column("target")
    table.add_column("url")
    table.add_column("state")
    for p in sorted(reg.projects.values(), key=lambda x: x.name):
        if p.kind == "command":
            target = f"{p.cmd}  :{p.port}"
            state = systemd.active_state(project_unit(p.name))
        else:
            target = p.root or p.dir
            state = "static"
        table.add_row(p.name, p.kind, target, p.url(reg.domain), state)
    console.print(table)


@app.command()
def status(
    name: Optional[str] = typer.Argument(None, help="Project (omit for daemons)")
) -> None:
    """Show systemd status for a project or for the devbox daemons."""
    from .config import CADDY_UNIT, TUNNEL_UNIT

    if name:
        console.print(systemd.status_text(project_unit(name)))
    else:
        for unit in (CADDY_UNIT, TUNNEL_UNIT):
            console.print(systemd.status_text(unit))


@app.command()
def restart(name: str = typer.Argument(..., help="Project to restart")) -> None:
    """Restart a command project's service."""
    reg = Registry.load()
    p = reg.get(name)
    if not p or p.kind != "command":
        fail(f"no such command project: {name}")
        raise typer.Exit(1)
    systemd.restart_project(name)
    ok(f"restarted {name}")


@app.command()
def logs(
    name: str = typer.Argument(..., help="Project whose logs to show"),
    follow: bool = typer.Option(False, "-f", "--follow", help="Stream new logs"),
    lines: int = typer.Option(200, "-n", "--lines", help="Lines of history"),
) -> None:
    """Show a command project's logs (journalctl)."""
    raise typer.Exit(systemd.journal(name, follow=follow, lines=lines))


# ---------------------------------------------------------------------------
# introspection
# ---------------------------------------------------------------------------


@app.command()
def url(
    dir: Optional[Path] = typer.Argument(
        None, help="Project directory (default: current dir)"
    ),
    json: bool = typer.Option(False, "--json", help="Emit JSON"),
) -> None:
    """Print the public URL for the project rooted at a directory.

    Exits non-zero if the directory isn't a published devbox project — so agents
    can use it to check 'is devbox already configured here?'.
    """
    reg = Registry.load()
    target = (dir or Path.cwd()).expanduser().resolve()
    p = reg.by_dir(target)
    if not p:
        if json:
            console.print(jsonlib.dumps({"configured": False, "dir": str(target)}))
        else:
            err_console.print("not a devbox project")
        raise typer.Exit(1)
    if json:
        console.print(
            jsonlib.dumps(
                {
                    "configured": True,
                    "name": p.name,
                    "hostname": p.hostname(reg.domain),
                    "url": p.url(reg.domain),
                    "kind": p.kind,
                    "port": p.port,
                    "dir": p.dir,
                }
            )
        )
    else:
        console.print(p.url(reg.domain))


@app.command()
def info(
    dir: Optional[Path] = typer.Argument(
        None, help="Project directory (default: current dir)"
    ),
) -> None:
    """Show full configuration for the project rooted at a directory."""
    reg = Registry.load()
    target = (dir or Path.cwd()).expanduser().resolve()
    p = reg.by_dir(target)
    if not p:
        err_console.print("not a devbox project")
        raise typer.Exit(1)
    data = p.to_dict()
    data["url"] = p.url(reg.domain)
    console.print(jsonlib.dumps(data, indent=2))


# ---------------------------------------------------------------------------
# host lifecycle
# ---------------------------------------------------------------------------


@app.command()
def setup(
    domain: str = typer.Option(
        None, "--domain", help="Apex domain for subdomains (default: keep existing)"
    ),
) -> None:
    """One-time host bootstrap: install binaries, tunnel, daemons, linger."""
    reg = Registry.load()
    chosen = domain or reg.domain
    try:
        bootstrap.setup(chosen)
    except RuntimeError as e:
        fail(str(e))
        raise typer.Exit(1)
    ok("devbox is ready. Add a project with `devbox add`.")


@app.command()
def doctor() -> None:
    """Health-check the devbox installation and projects."""
    reg = Registry.load()
    healthy = bootstrap.doctor(reg.domain)
    raise typer.Exit(0 if healthy else 1)


# ---------------------------------------------------------------------------
# internal (used by the systemd template unit)
# ---------------------------------------------------------------------------


@app.command(name="_exec", hidden=True)
def _exec(name: str = typer.Argument(...)) -> None:
    """Exec a command project's process (invoked by devbox@<name>.service)."""
    reg = Registry.load()
    p = reg.get(name)
    if not p or p.kind != "command" or not p.cmd:
        err_console.print(f"_exec: no runnable command project '{name}'")
        raise typer.Exit(1)
    os.chdir(p.dir)
    env = os.environ.copy()
    env.update(p.env or {})
    if p.port:
        env.setdefault("PORT", str(p.port))
    # Login shell so PATH / version managers (nvm, etc.) are available.
    os.execvpe("bash", ["bash", "-lc", p.cmd], env)


if __name__ == "__main__":
    app()
