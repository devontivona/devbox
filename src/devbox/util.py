"""Shared helpers: a Rich console and thin subprocess wrappers.

devbox is mostly a control layer that shells out to ``systemctl``, ``caddy``,
``cloudflared`` and ``ss``. These helpers keep that consistent: structured
results, no shell injection, and clear errors that an agent can act on.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from rich.console import Console

# Where uv/pip user installs and where devbox downloads caddy/cloudflared.
LOCAL_BIN = Path.home() / ".local" / "bin"

console = Console()
err_console = Console(stderr=True)


def info(msg: str) -> None:
    console.print(msg)


def ok(msg: str) -> None:
    console.print(f"[green]✓[/green] {msg}")


def warn(msg: str) -> None:
    err_console.print(f"[yellow]![/yellow] {msg}")


def fail(msg: str) -> None:
    err_console.print(f"[red]✗[/red] {msg}")


@dataclass
class Result:
    code: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.code == 0


def run(
    cmd: Sequence[str],
    *,
    check: bool = False,
    capture: bool = True,
    input: str | None = None,
) -> Result:
    """Run ``cmd`` (a list — never a shell string) and return a :class:`Result`.

    When ``capture`` is False, stdout/stderr stream to the terminal (used for
    ``logs -f`` and long bootstrap steps).
    """
    proc = subprocess.run(
        list(cmd),
        capture_output=capture,
        text=True,
        input=input,
    )
    result = Result(
        code=proc.returncode,
        stdout=(proc.stdout or "") if capture else "",
        stderr=(proc.stderr or "") if capture else "",
    )
    if check and not result.ok:
        detail = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"command failed ({result.code}): {' '.join(cmd)}\n{detail}")
    return result


def which(name: str) -> str | None:
    """Find an executable on PATH, falling back to ``~/.local/bin``.

    systemd user services and freshly downloaded binaries may live in
    ``~/.local/bin`` even when it isn't on the current PATH.
    """
    found = shutil.which(name)
    if found:
        return found
    candidate = LOCAL_BIN / name
    if candidate.is_file():
        return str(candidate)
    return None


def systemctl_user(*args: str, **kw) -> Result:
    return run(["systemctl", "--user", *args], **kw)
