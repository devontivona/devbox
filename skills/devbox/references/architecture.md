# Architecture

```
Internet
  → Cloudflare edge (TLS; proxied *.<domain> DNS records)
    → cloudflared tunnel "devbox"   (outbound only; wildcard ingress)
      → Caddy on 127.0.0.1:8080     (plain HTTP; routes by Host header)
        → static dir (file_server)  OR  reverse_proxy 127.0.0.1:<port>
                                           ↑ run by devbox@<name>.service
```

## Components

- **Cloudflare Tunnel** provides public reachability with no open ports and TLS
  at the edge. One wildcard ingress rule routes every `*.<domain>` host to local
  Caddy, so adding a project never touches the tunnel. DNS is a single proxied
  wildcard CNAME `*.<domain>` → the tunnel (created once at `setup`), so adding a
  project creates no per-subdomain record and its URL resolves immediately — no
  DNS propagation wait.
- **Caddy** is the local router. It listens on plain HTTP `:8080` (TLS is already
  handled upstream) and, per Host header, either serves a static directory or
  reverse-proxies to a project's local port. `caddy reload` applies changes with
  zero downtime.
- **systemd user services** run the long-lived processes: the two daemons plus
  one `devbox@<name>` instance per command project. `loginctl enable-linger`
  makes them start at boot.

## Source of truth

`~/.config/devbox/projects.json` is the only authoritative state. Every mutation
rewrites it, then `reconcile()` derives the rest:

1. render `~/.config/devbox/Caddyfile` and hot-reload Caddy;
2. ensure each command project's `devbox@<name>` unit is enabled and running.

The `devbox@.service` template's `ExecStart` is `devbox _exec <name>`, which
reads the registry at launch and execs the project's command (via a login shell,
so version managers like nvm resolve) in its directory. Because the command
lives in the registry — not baked into the unit — `devbox set` never rewrites
unit files; it just updates the registry and restarts the instance.

## Port detection

`--detect-port` starts the service, then reads the unit's cgroup
(`systemctl --user show -p ControlGroup` → `cgroup.procs`) to find every PID the
service spawned, and matches them against listening sockets from `ss -tlnHp`.
This works through wrapper chains (`npm` → `node` → `next-server`) where the
MainPID isn't the listener.

## Files

| Path | Purpose |
| --- | --- |
| `~/.config/devbox/projects.json` | registry (source of truth) |
| `~/.config/devbox/Caddyfile` | rendered router config |
| `~/.cloudflared/config.yml` | tunnel ingress |
| `~/.cloudflared/cert.pem`, `<uuid>.json` | Cloudflare credentials |
| `~/.config/systemd/user/devbox-*.service`, `devbox@.service` | units |
