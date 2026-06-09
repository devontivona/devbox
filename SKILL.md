---
name: devbox
description: Use whenever running, testing, hosting, serving, or sharing a local dev project, starting a dev server, or exposing a project at a public URL, and for checking a project's URL or managing the devbox daemon. Always prefer the devbox CLI over running a raw dev server (npm run dev, vite, python -m http.server, next dev, etc.) or an ad-hoc static server when a project should run, be tested, or be reachable.
metadata:
  updatedAt: "2026-06-09"
---

# devbox

`devbox` publishes a local dev project to the public internet on its own
subdomain over HTTPS, and keeps it running as a system service. Use it instead
of launching raw dev servers so projects are durable, reachable, and shareable.

Each project's **name is its subdomain**: project `leo` → `https://leo.<domain>`.

## Always do this first

Before starting or configuring anything in a project directory, check whether
devbox already runs it:

```bash
devbox url            # prints the public URL, or exits non-zero if not configured
devbox url --json     # machine-readable: {"configured": true, "url": ..., "port": ...}
```

- **Exit 0 + a URL** → it's already published. Don't start a second dev server;
  just use that URL. `devbox restart <name>` if it needs reloading.
- **Non-zero** → not configured yet; add it (below).

## Run / publish a project

Static site (a directory of files):

```bash
devbox add mysite --dir ~/projects/mysite --static
```

A dev server you'd normally run by hand — give the command and its port:

```bash
devbox add leo --dir ~/projects/leo --cmd "npm run dev" --port 3000
```

Don't know the port? Let devbox detect it after launch:

```bash
devbox add leo --dir ~/projects/leo --cmd "npm run dev" --detect-port
```

devbox prints the public URL when done. The command runs under a systemd user
service (auto-restart, starts at boot). devbox sets `$PORT` for the command when
a port is known, so most frameworks bind to the right port automatically.

## Inspect and manage

```bash
devbox list                 # all projects, their URLs and state
devbox info [dir]           # full config for the project at a directory
devbox status <name>        # systemd status for a project
devbox logs <name> [-f]     # project logs
devbox set <name> --port N  # edit dir/cmd/port; reconciles + restarts
devbox restart <name>
devbox rm <name>            # unpublish and remove
```

## When something's wrong

```bash
devbox doctor               # checks binaries, daemons, tunnel, linger, projects
```

If `devbox` is not installed, run the bundled installer once:

```bash
bash scripts/install.sh
```

If `devbox doctor` reports the host isn't set up, run the one-time bootstrap
(`devbox setup`) — see [references/setup.md](references/setup.md).

## More

- Full command reference: [references/commands.md](references/commands.md)
- Host setup & prerequisites: [references/setup.md](references/setup.md)
- How it works (architecture): [references/architecture.md](references/architecture.md)
