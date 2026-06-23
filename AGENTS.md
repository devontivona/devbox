# AGENTS.md — working on the devbox codebase

Guidance for coding agents (and humans) **editing this repository**.

> Not to be confused with `SKILL.md`: that file teaches agents to *use* the
> `devbox` CLI inside *other* projects. This file is about *developing devbox
> itself*.

## What this is

`devbox` publishes local dev projects to the public internet, each at
`https://<name>.<domain>` (default `waywardlane.com`). It's a thin control layer
over three things on one Linux box:

- **Cloudflare Tunnel** (`cloudflared`) — public reach, no open ports, TLS at the
  edge. One named tunnel `devbox` with a single wildcard ingress.
- **Caddy** — local HTTP router on `127.0.0.1:47900`; serves static dirs or
  reverse-proxies to a project's port, matched by Host header.
- **systemd user services** — the two daemons plus one `devbox@<name>` instance
  per command project; `loginctl enable-linger` makes them start at boot.

Read `skills/devbox/references/architecture.md` for the full picture before
making structural changes.

## The one invariant

**`~/.config/devbox/projects.json` (the `Registry`) is the single source of
truth. Everything else is derived.** A mutating command must:

1. update the registry and `save()` it, then
2. call `reconcile(reg)` — which re-renders the Caddyfile, hot-reloads Caddy, and
   ensures each command project's unit is enabled/running.

Never hand-edit the Caddyfile, unit files, or tunnel config as the way to change
behavior — change the registry + rendering and let reconcile apply it. Unit
*removal* (`rm`) and *restart-after-edit* (`set`) are driven explicitly by those
commands because they know exactly which project changed.

## Repo layout

```
README.md           # human-facing overview
AGENTS.md           # this file
pyproject.toml      # Typer + Rich; entry point: devbox = devbox.cli:app
skills/devbox/       # the agent skill (its own dir so `npx skills add` ships it whole)
  SKILL.md          # skill for agents USING devbox elsewhere
  references/        # progressive-disclosure docs for the skill
  scripts/install.sh # installs uv, then `uv tool install` the CLI (from GitHub, or a local checkout if found)
src/devbox/
  cli.py            # Typer app — all subcommands; the only user interface
  config.py         # paths, constants, Project model, Registry (load/save/lookup)
  reconcile.py      # registry → Caddyfile + units → reload (the invariant)
  caddy.py          # render the Caddyfile
  systemd.py        # render unit files + systemctl --user operations
  tunnel.py         # cloudflared: tunnels, wildcard ingress config, route dns
  ports.py          # --detect-port: cgroup PIDs ∩ `ss` listening sockets
  bootstrap.py      # `devbox setup` (install/bootstrap) and `devbox doctor`
  util.py           # Rich console + subprocess wrappers + binary discovery
```

**Why the skill is in its own subdirectory:** `npx skills` only bundles a
skill's supporting files (`references/`, `scripts/`) when its `SKILL.md` lives in
its own directory. A `SKILL.md` at the repo root is treated as a *single-file*
skill — only `SKILL.md` ships — because the installer won't sweep an entire repo
(src, configs) into the skills dir. So `SKILL.md` stays under `skills/devbox/`,
separate from the CLI package at the root.

## Conventions

- **Python 3.10+, stdlib-first.** The only runtime deps are `typer` and `rich`
  (see `pyproject.toml`). Don't add dependencies without a strong reason — the
  tool shells out to system binaries rather than using SDKs.
- **Shell out via `util.run([...])` with an argv list, never a shell string.**
  No `shell=True`. `run()` returns a `Result(code, stdout, stderr)`; pass
  `check=True` to raise on failure, `capture=False` to stream.
- **User output** goes through `util.ok/warn/fail/info` and `console`/`Table`.
  Keep stdout machine-friendly where it matters (`url --json`, `info`); send
  diagnostics to stderr (`err_console`).
- **Idempotency.** `setup`, `reconcile`, and the render functions are safe to run
  repeatedly. Rendered files are compared before writing (return "changed").
- **Find binaries with `util.which`** (it falls back to `~/.local/bin`), since
  systemd user services and freshly downloaded binaries may not be on PATH.
- **systemd template indirection:** `devbox@.service` runs `devbox _exec <name>`,
  which reads the registry at launch and execs the project's command via a login
  shell (`bash -lc`) in its dir. This is why `set` never rewrites unit files —
  the command lives in the registry. Don't bake project specifics into the unit.

## Developing & testing changes

Install editable so edits take effect immediately:

```bash
bash skills/devbox/scripts/install.sh   # first time (installs uv + devbox; finds this checkout)
uv tool install --editable . --force    # re-link to this checkout
```

There is **no automated test suite yet.** Logic that doesn't touch the system
(registry round-trips, Caddyfile/unit rendering, `Registry.by_dir`) is easy to
unit-test and is the right place to add `pytest` tests under `tests/` — prefer
that for pure functions. Validate end-to-end manually with **disposable**
projects, never by disrupting real ones:

```bash
mkdir -p ~/tmp/dbx && echo hi > ~/tmp/dbx/index.html
devbox add dbx --dir ~/tmp/dbx --static
devbox doctor
devbox rm dbx && rm -rf ~/tmp/dbx
```

Inspect the daemons directly when debugging:

```bash
systemctl --user status devbox-caddy.service devbox-tunnel.service
journalctl --user-unit devbox-tunnel.service -n 100
```

## Gotchas (learned the hard way)

- **Caddy's local port is `47900`** (config.py `CADDY_HTTP_PORT`), deliberately
  high/uncommon because `:8080`/`:3000` collide with dev servers. If you change
  it, re-run `devbox setup` (rewrites tunnel config + Caddyfile) and restart both
  daemons.
- **`cloudflared tunnel route dns` is zone-bound to `~/.cloudflared/cert.pem`.**
  If the cert is authorized for the wrong zone it silently creates records in
  that zone (e.g. `x.waywardlane.com.juno.travel`). The tunnel and DNS must live
  in the **same Cloudflare account** as the target domain; `cert.pem` selects it.
- **`cloudflared tunnel list --output json` emits `null` (not `[]`)** when there
  are no tunnels — coerce to `[]`.
- **Testing public URLs from the host can fail** even when the service is live:
  this box's resolver returns only IPv6 and its IPv6 egress to Cloudflare is
  broken. Force IPv4: `curl --resolve <host>:443:104.21.x.x https://<host>/`.
- **Never commit `~/.cloudflared/*`** or any tunnel credentials. `skills-lock.json`
  and `.agents/` are gitignored — this repo is a skill, it doesn't consume skills.

## Distribution

The repo holds both the package and the skill:

- CLI: `uv tool install git+https://github.com/devontivona/devbox` (root `pyproject.toml`).
- Skill: `npx skills add devontivona/devbox` — discovers `skills/devbox/SKILL.md`
  and ships that whole folder (SKILL.md + references + scripts). Keep the skill's
  `SKILL.md` under `skills/devbox/`, **not** the repo root (see "Repo layout").

Keep `skills/devbox/scripts/install.sh`, `README.md`, and `skills/devbox/SKILL.md`
in sync with the actual GitHub owner/repo (`devontivona/devbox`). The installer
hardcodes the GitHub URL for the shipped-skill case; update it if the repo moves.
