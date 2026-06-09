# devbox command reference

`NAME` is always the subdomain. A project named `leo` is published at
`https://leo.<domain>` (default domain `waywardlane.com`).

## Project management

### `devbox add NAME [options]`
Add and publish a project.

| Option | Meaning |
| --- | --- |
| `--dir, -d PATH` | Project directory (default: current dir) |
| `--static` | Serve a static directory (no command runs) |
| `--root PATH` | For `--static`, the subdir to serve (default: `--dir`) |
| `--cmd, -c "…"` | Command to run, e.g. `"npm run dev"` |
| `--port, -p N` | Port the command listens on |
| `--detect-port` | Launch the command, then auto-detect its listening port |

Exactly one of `--static` or `--cmd` is required. Command projects need either
`--port` or `--detect-port`. Command projects run as `devbox@NAME.service`
(systemd user unit, `Restart=always`, starts at boot) and get `$PORT` exported
when a port is known.

Examples:
```bash
devbox add docs --dir ~/projects/docs --static
devbox add leo  --dir ~/projects/leo  --cmd "npm run dev" --port 3000
devbox add api  --dir ~/projects/api  --cmd "uvicorn app:app" --detect-port
```

### `devbox set NAME [--dir|--cmd|--port|--root …]`
Edit an existing project. Re-renders Caddy config, reloads it with zero
downtime, and restarts the service (for command projects) so changes take
effect. To change a project's subdomain, `rm` it and `add` it under the new name.

### `devbox rm NAME [--purge-dns]`
Unpublish and remove. Disables the systemd unit and drops the Caddy route.
`--purge-dns` prints how to remove the (otherwise harmless) DNS record.

### `devbox list`
Table of all projects: name, kind, target, URL, and runtime state.

### `devbox status [NAME]`
systemd status for project `NAME`, or for the `devbox-caddy` / `devbox-tunnel`
daemons when no name is given.

### `devbox restart NAME`
Restart a command project's service.

### `devbox logs NAME [-f] [-n N]`
Show a project's logs (`journalctl --user-unit`). `-f` follows; `-n` sets history.

## Introspection (for agents and projects)

### `devbox url [DIR]`
Print the public URL for the project rooted at `DIR` (default: cwd). Exits
non-zero if the directory is not a published devbox project — use this to check
"is devbox already configured here?" before starting a dev server.

```bash
devbox url            # https://leo.waywardlane.com
devbox url --json     # {"configured": true, "name": "leo", "url": "...", "port": 3000, ...}
```

### `devbox info [DIR]`
Full JSON configuration for the project rooted at `DIR`.

## Host lifecycle

### `devbox setup [--domain DOMAIN]`
One-time bootstrap: installs `caddy` + `cloudflared`, creates the Cloudflare
tunnel and wildcard ingress, installs the systemd user units, and enables
linger. Idempotent. See [setup.md](setup.md).

### `devbox doctor`
Health check: binaries, Cloudflare auth, tunnel, daemons, linger, and each
project's state. Exit code is non-zero if anything is unhealthy.
