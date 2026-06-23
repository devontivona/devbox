---
name: devbox
description: Use whenever running, testing, hosting, serving, or sharing a local dev project, starting a dev server, or exposing a project at a public URL, and for checking a project's URL or managing the devbox daemon. Always prefer the devbox CLI over running a raw dev server (npm run dev, vite, python -m http.server, next dev, etc.) or an ad-hoc static server when a project should run, be tested, or be reachable.
metadata:
  updatedAt: "2026-06-23"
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

A dev server you'd normally run by hand — give the command and a **unique,
non-default port** (never 3000 — see Gotchas):

```bash
devbox add leo --dir ~/projects/leo --cmd "npm run dev" --port 4137
```

Pick a unique high port per project (e.g. a random value in 4000–9000). Don't
reuse 3000 across projects — they will collide. Don't know the port the command
will pick? Let devbox detect it after launch:

```bash
devbox add leo --dir ~/projects/leo --cmd "npm run dev" --detect-port
```

devbox prints the public URL when done. The command runs under a systemd user
service (auto-restart, starts at boot). devbox sets `$PORT` for the command when
a port is known, so frameworks that honor `$PORT` (Next, Vite, etc.) bind to the
right port automatically — pass `--port` so devbox controls it rather than
letting the framework fall back to its 3000 default.

## Gotchas (read before running anything)

These are the mistakes that actually break things. Internalize them.

1. **Never run a raw dev server for a project devbox manages.** Do not run
   `npm run dev`, `yarn dev`, `next dev`, `next start`, `vite`, `python -m
   http.server`, etc. by hand in (or alongside) a devbox project. devbox is
   already running it under systemd. A second process is the #1 cause of
   breakage. **Always `devbox url` in the project dir first** — if it's
   configured, use the URL and `devbox restart`/`devbox logs`, never your own
   server.

2. **Two servers sharing one build dir corrupts it.** With Next.js, two
   processes writing the same `.next` (e.g. the devbox service + a manual `next
   dev`, or a manual `next build`/`rm -rf .next` against the live server)
   produce the browser error **"missing required error components,
   refreshing…"** and the page never loads. Recovery: stop the strays, then
   `devbox restart <name>` (for a truly clean rebuild: `systemctl --user stop
   devbox@<name>`, kill any leftover `next-server`, `rm -rf .next`, then `devbox
   restart <name>`). The same hazard applies to any framework with a shared
   build/cache dir (`dist/`, `.vite/`, `.svelte-kit/`).

3. **Always assign a unique, non-default port.** Frameworks default to 3000, so
   two projects collide — the second silently grabs 3001/3002, or the public URL
   routes to the wrong app. Give every command project an explicit unique high
   port via `--port` (random 4000–9000). Never leave it at 3000.

4. **Preview via the public URL, never an IP or `localhost:PORT`.** Share and
   open `https://<name>.<domain>` (from `devbox url`). Internal addresses like
   `192.168.x.x:3001` or `localhost:3200` are not reachable for the user and
   bypass the tunnel + TLS. Never hand someone an IP:port.

5. **Monorepos/workspaces share one build dir.** `yarn web:dev`, `yarn workspace
   x dev`, and a manual `yarn build` all write the same `apps/x/.next`. The
   project dir devbox runs is the single owner — never run a second command
   against it.

6. **To check if it's up, curl the URL or read logs — don't start a server.**
   `curl -sI https://<name>.<domain>` or `devbox logs <name> -f`. Spinning up a
   throwaway server to "test" reintroduces every collision above.

7. **Apply changes with devbox, not by hand.** After editing code, dependencies,
   or env, the systemd service already auto-reloads (dev servers watch files);
   if a hard reload is needed use `devbox restart <name>`. After changing
   dir/cmd/port use `devbox set <name> …`. Don't `systemctl` or kill PIDs ad hoc.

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

If `devbox` is not installed, run the bundled installer once — it lives in this
skill's directory (`scripts/install.sh`, alongside this `SKILL.md`) and installs
the CLI via uv, no repo checkout needed:

```bash
bash <this-skill-dir>/scripts/install.sh
```

If `devbox doctor` reports the host isn't set up, that's the one-time host
bootstrap — it needs the user (Cloudflare login, domain, possibly sudo), so
hand it back to them rather than running it unattended. See
[references/setup.md](references/setup.md).

## More

- Full command reference: [references/commands.md](references/commands.md)
- Host setup & prerequisites: [references/setup.md](references/setup.md)
- How it works (architecture): [references/architecture.md](references/architecture.md)
