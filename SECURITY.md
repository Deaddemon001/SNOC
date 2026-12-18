# Security Policy

## Supported Versions

| Version | Supported |
| :--- | :--- |
| `0.6.x` | :white_check_mark: Active |
| `< 0.6.0` | :x: End of life |

## Reporting a Vulnerability

If you discover a security vulnerability in **Smart NOC**, please **do not** open a public issue with exploit details.

Instead, report it privately to **Smartgem Technologies** via GitHub Security Advisories (the **Security → Report a vulnerability** tab on this repository).

Please include:
- Affected version and component (e.g., `api.py`, `syslog_server.py`, `tftp_server.py`, `frontend/`).
- Steps to reproduce or proof of concept.
- Potential impact and any suggested remediation.

## Deployment Hardening Checklist

- Change the default `admin` password immediately after first login (or set `SMARTNOC_INITIAL_ADMIN_PASSWORD` on fresh proxy-mode installs).
- Keep **Syslog (`5141/udp`)**, **SNMP Traps (`162/udp`)**, **TFTP (`69/udp`)**, and **PostgreSQL (`5432/tcp`)** on private networks or VPN tunnels only.
- Use HTTPS (`5443/tcp`) or terminate TLS with a reverse proxy (`SMARTNOC_PROXY_MODE=1`).
- Keep Syslog sender approval enabled and review pending senders in the dashboard before approving.
- Protect your AES-256-GCM configuration backup passphrase separately from your administrator login password.
