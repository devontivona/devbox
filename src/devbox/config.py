"""Registry of devbox projects — the single source of truth.

Everything else (Caddyfile, systemd units, DNS records) is *derived* from this
registry by :mod:`devbox.reconcile`. The registry lives at
``~/.config/devbox/projects.json`` and is keyed by project name (which is also
the subdomain). Projects are additionally indexed by their absolute directory so
``devbox url`` can answer "is this project already published?" from any cwd.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Paths & constants
# ---------------------------------------------------------------------------

CONFIG_DIR = Path(
    os.environ.get("DEVBOX_CONFIG_DIR")
    or (Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "devbox")
)
REGISTRY_PATH = CONFIG_DIR / "projects.json"
CADDYFILE_PATH = CONFIG_DIR / "Caddyfile"
STATIC_404_ROOT = CONFIG_DIR / "404"  # served for the wildcard catch-all

SYSTEMD_USER_DIR = Path(
    os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")
) / "systemd" / "user"

# systemd unit names
TUNNEL_UNIT = "devbox-tunnel.service"
CADDY_UNIT = "devbox-caddy.service"
PROJECT_UNIT_TEMPLATE = "devbox@.service"  # instances: devbox@<name>.service

# Local HTTP port Caddy listens on; the Cloudflare tunnel forwards here.
# A high, uncommon port to avoid colliding with dev servers (e.g. :8080/:3000).
CADDY_HTTP_PORT = 47900

# Cloudflare tunnel name.
TUNNEL_NAME = "devbox"

DEFAULT_DOMAIN = "waywardlane.com"

# A project name must be a valid DNS label (it becomes a subdomain).
NAME_RE = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")


def project_unit(name: str) -> str:
    """systemd instance unit name for a command-type project."""
    return f"devbox@{name}.service"


def validate_name(name: str) -> str:
    if not NAME_RE.match(name):
        raise ValueError(
            f"invalid project name {name!r}: must be a DNS label "
            "(lowercase letters, digits, hyphens; not starting/ending with a hyphen)"
        )
    return name


# ---------------------------------------------------------------------------
# Project model
# ---------------------------------------------------------------------------


@dataclass
class Project:
    """A single published project.

    ``name`` is also the subdomain. ``kind`` is either ``"static"`` (Caddy serves
    ``root`` directly) or ``"command"`` (a systemd unit runs ``cmd`` in ``dir``
    listening on ``port``; Caddy reverse-proxies to it).
    """

    name: str
    kind: str  # "static" | "command"
    dir: str  # absolute project directory
    # static:
    root: Optional[str] = None  # absolute dir Caddy file_servers (defaults to dir)
    # command:
    cmd: Optional[str] = None
    port: Optional[int] = None
    env: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        validate_name(self.name)
        if self.kind not in ("static", "command"):
            raise ValueError(f"unknown project kind {self.kind!r}")
        self.dir = str(Path(self.dir).expanduser().resolve())
        if self.kind == "static":
            self.root = str(Path(self.root or self.dir).expanduser().resolve())
        else:
            if not self.cmd:
                raise ValueError("command projects require a --cmd")

    # -- derived -----------------------------------------------------------
    def hostname(self, domain: str) -> str:
        return f"{self.name}.{domain}"

    def url(self, domain: str) -> str:
        return f"https://{self.hostname(domain)}"

    def upstream(self) -> Optional[str]:
        """Local reverse-proxy target for command projects."""
        if self.kind == "command" and self.port:
            return f"127.0.0.1:{self.port}"
        return None

    def to_dict(self) -> dict:
        d = asdict(self)
        # Drop empty/irrelevant keys to keep the registry tidy.
        if self.kind == "static":
            for k in ("cmd", "port"):
                d.pop(k, None)
        else:
            d.pop("root", None)
        if not d.get("env"):
            d.pop("env", None)
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Project":
        return cls(
            name=d["name"],
            kind=d["kind"],
            dir=d["dir"],
            root=d.get("root"),
            cmd=d.get("cmd"),
            port=d.get("port"),
            env=d.get("env", {}) or {},
        )


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------


@dataclass
class Registry:
    domain: str = DEFAULT_DOMAIN
    projects: dict = field(default_factory=dict)  # name -> Project

    # -- persistence -------------------------------------------------------
    @classmethod
    def load(cls) -> "Registry":
        if not REGISTRY_PATH.exists():
            return cls()
        raw = json.loads(REGISTRY_PATH.read_text())
        projects = {
            name: Project.from_dict(p) for name, p in raw.get("projects", {}).items()
        }
        return cls(domain=raw.get("domain", DEFAULT_DOMAIN), projects=projects)

    def save(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        data = {
            "domain": self.domain,
            "projects": {n: p.to_dict() for n, p in sorted(self.projects.items())},
        }
        tmp = REGISTRY_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, indent=2) + "\n")
        tmp.replace(REGISTRY_PATH)

    # -- lookups -----------------------------------------------------------
    def get(self, name: str) -> Optional[Project]:
        return self.projects.get(name)

    def by_dir(self, path: str | Path) -> Optional[Project]:
        """Find a project whose directory contains (or equals) ``path``.

        Used by ``devbox url`` so an agent in a project tree can discover its
        publication without knowing the project name. Prefers the deepest match.
        """
        target = Path(path).expanduser().resolve()
        best: Optional[Project] = None
        best_len = -1
        for p in self.projects.values():
            pdir = Path(p.dir)
            if pdir == target or pdir in target.parents:
                depth = len(pdir.parts)
                if depth > best_len:
                    best, best_len = p, depth
        return best

    def add(self, project: Project) -> None:
        self.projects[project.name] = project

    def remove(self, name: str) -> Optional[Project]:
        return self.projects.pop(name, None)
