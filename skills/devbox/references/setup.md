# Host setup

devbox runs on a single Linux machine with systemd. One-time bootstrap:

```bash
bash scripts/install.sh   # installs the `devbox` CLI (via uv)
devbox setup              # installs daemons, tunnel, units; enables boot start
```

## Prerequisites

- **systemd** (user services). devbox runs everything as *user* services and
  enables `loginctl enable-linger` so they start at boot without a login.
- **A Cloudflare account managing your apex domain** (default
  `waywardlane.com`). The first time, authorize cloudflared:
  ```bash
  cloudflared tunnel login
  ```
  This writes `~/.cloudflared/cert.pem`. `devbox setup` refuses to continue
  until that exists.
- Outbound HTTPS only — no inbound ports, no public IP, NAT is fine.

## What `devbox setup` does

1. Downloads `caddy` and `cloudflared` into `~/.local/bin` (no sudo).
2. Creates the `devbox` Cloudflare tunnel (if absent) and writes
   `~/.cloudflared/config.yml` with a single wildcard ingress
   (`*.<domain>` → local Caddy on `127.0.0.1:8080`).
3. Writes the Caddyfile and three systemd user units:
   - `devbox-caddy.service` — the local HTTP router.
   - `devbox-tunnel.service` — `cloudflared tunnel run`.
   - `devbox@.service` — template; one instance per command project.
4. Enables + starts the daemons and enables linger.

Enabling linger may prompt for sudo once. If it can't, run:
```bash
sudo loginctl enable-linger "$USER"
```

## DNS model

`devbox setup` creates a single *proxied* wildcard CNAME `*.<domain>` → the
tunnel via `cloudflared tunnel route dns` (authenticated by `cert.pem`, no API
token). Cloudflare opened proxied wildcard records to all plans in Oct 2025, so
this no longer needs Enterprise.

Because that one record already covers every subdomain, `devbox add` creates
**no** per-project DNS record — a new project's URL resolves immediately, with
no per-subdomain DNS propagation wait. (`devbox add` re-asserts the wildcard
idempotently, so installs created before this was the default self-heal on the
next add.) The tunnel's wildcard *ingress* likewise means the tunnel never needs
reconfiguring when you add projects.

`devbox doctor` includes a `wildcard DNS` row that confirms an arbitrary
subdomain resolves. If it ever reads FAIL, re-run `devbox setup` (or add the
proxied `*.<domain>` CNAME in the Cloudflare dashboard).

## Verifying

```bash
devbox doctor
```

All rows should read `ok`. If a daemon is failed, inspect it:
```bash
systemctl --user status devbox-caddy.service
systemctl --user status devbox-tunnel.service
journalctl --user-unit devbox-tunnel.service -n 100
```
