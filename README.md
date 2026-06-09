# devbox

Publish local dev projects to the public internet, each on its own subdomain
over HTTPS, kept running as system services. Built for a single Linux box:
**Cloudflare Tunnel** (public reach, no open ports) + **Caddy** (local routing &
static serving) + **systemd user services** (process lifecycle, boot start).

A project's **name is its subdomain** — `leo` → `https://leo.waywardlane.com`.

## Install

```bash
bash scripts/install.sh   # installs the `devbox` CLI via uv
devbox setup              # one-time host bootstrap (binaries, tunnel, daemons)
```

`devbox setup` needs your apex domain on a Cloudflare account; authorize once
with `cloudflared tunnel login`. See [references/setup.md](references/setup.md).

## Use

```bash
# static site
devbox add docs --dir ~/projects/docs --static

# a dev server + its port (or --detect-port to auto-find it)
devbox add leo  --dir ~/projects/leo  --cmd "npm run dev" --port 3000

devbox list                 # everything and its URLs
devbox url                  # public URL for the project in the current dir
devbox logs leo -f          # follow logs
devbox doctor               # health check
```

Full reference: [references/commands.md](references/commands.md).
Design: [references/architecture.md](references/architecture.md).

## As an agent skill

This repo is also a Claude/agent **skill** (`SKILL.md` at the root): it teaches
agents to use `devbox` instead of launching raw dev servers, and to run
`devbox url` to discover whether a project is already published.

```bash
npx skills add devontivona/devbox
```

## Requirements

Linux with systemd, a Cloudflare-managed apex domain, and outbound HTTPS.
`uv`, `caddy`, and `cloudflared` are installed automatically (no root needed;
enabling boot-start linger may prompt for sudo once).

## Development

Working on devbox itself? See [AGENTS.md](AGENTS.md) for the architecture
invariant, repo layout, conventions, and gotchas.
