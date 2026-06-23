# devbox

Publish local dev projects to the public internet, each on its own subdomain
over HTTPS, kept running as system services. Built for a single Linux box:
**Cloudflare Tunnel** (public reach, no open ports) + **Caddy** (local routing &
static serving) + **systemd user services** (process lifecycle, boot start).

A project's **name is its subdomain** — `leo` → `https://leo.waywardlane.com`.

## First-time setup (agent-forward)

devbox is built to be driven by a coding agent (Claude Code, etc.). Setup has
three layers — install the skill, let the agent install the CLI, then do the
one-time host bootstrap yourself:

**1. Install the skill** — gives your agent the knowledge (and the bundled
installer):

```bash
npx skills add devontivona/devbox
```

**2. Ask the agent to install the CLI.** In your agent, say something like
*"install the devbox CLI"*. The skill ships a bundled installer the agent runs
for you — it installs `uv` if needed, then the `devbox` command:

```bash
bash skills/devbox/scripts/install.sh   # what the agent runs; safe + idempotent
```

**3. Do the one-time host bootstrap (you, not the agent).** This authorizes
Cloudflare and creates the tunnel/daemons — it needs a browser login, your apex
domain, and possibly one sudo prompt, so it's a deliberate human step:

```bash
cloudflared tunnel login                 # authorize your Cloudflare zone
devbox setup --domain your-domain.com    # binaries, tunnel, daemons, boot-start
devbox doctor                            # verify everything is green
```

See [skills/devbox/references/setup.md](skills/devbox/references/setup.md) for
prerequisites and what `setup` does. After this, just ask the agent to run,
host, or share a project — it will use `devbox` automatically.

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

Full reference: [skills/devbox/references/commands.md](skills/devbox/references/commands.md).
Design: [skills/devbox/references/architecture.md](skills/devbox/references/architecture.md).

## How it's packaged

One repo, two artifacts:

- **The agent skill** lives in [`skills/devbox/`](skills/devbox/) (`SKILL.md` +
  `references/` + the bundled `scripts/install.sh`) and is distributed with
  `npx skills add devontivona/devbox`. It teaches agents to use `devbox` instead
  of launching raw dev servers, and to run `devbox url` to check whether a
  project is already published.
- **The CLI** is the Python package at the repo root (`src/devbox`, installed
  via `uv tool install git+https://github.com/devontivona/devbox`). The skill's
  installer bootstraps it for you.

## Requirements

Linux with systemd, a Cloudflare-managed apex domain, and outbound HTTPS.
`uv`, `caddy`, and `cloudflared` are installed automatically (no root needed;
enabling boot-start linger may prompt for sudo once).

## Development

Working on devbox itself? See [AGENTS.md](AGENTS.md) for the architecture
invariant, repo layout, conventions, and gotchas.
