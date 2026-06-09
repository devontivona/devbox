"""Render the Caddyfile from the registry.

Caddy runs locally in plain HTTP on :CADDY_HTTP_PORT — TLS is terminated at the
Cloudflare edge, and the tunnel forwards the original Host header here. Caddy
matches on that Host header and either serves a static directory or
reverse-proxies to the project's local port. ``caddy reload`` applies changes
with zero downtime via the admin API.
"""

from __future__ import annotations

from .config import CADDY_HTTP_PORT, Registry


def render_caddyfile(reg: Registry) -> str:
    lines: list[str] = []

    # Global options. auto_https off because the tunnel handles TLS; http_port
    # makes bare http:// sites listen on our local port. The admin API stays at
    # its default (localhost:2019) so `caddy reload` works.
    lines += [
        "{",
        "\tauto_https off",
        f"\thttp_port {CADDY_HTTP_PORT}",
        "}",
        "",
    ]

    for name in sorted(reg.projects):
        p = reg.projects[name]
        host = p.hostname(reg.domain)
        lines.append(f"http://{host} {{")
        if p.kind == "static":
            lines.append(f"\troot * {p.root}")
            lines.append("\tencode gzip")
            lines.append("\tfile_server")
        else:  # command
            lines.append(f"\treverse_proxy {p.upstream()}")
        lines.append("}")
        lines.append("")

    # Catch-all for any hostname without a configured project.
    lines += [
        "http:// {",
        '\trespond "devbox: no project configured for {host}" 404',
        "}",
        "",
    ]

    return "\n".join(lines)
