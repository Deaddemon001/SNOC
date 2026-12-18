<div align="center">

# Smart NOC

![Status](https://img.shields.io/badge/Status-Active-brightgreen)
![Version](https://img.shields.io/badge/Version-0.6.3-0891b2)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-12%2B-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Ready-2496ED?logo=docker&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-yellow)

[![Star on GitHub](https://img.shields.io/github/stars/Deaddemon001/SNOC?style=social)](https://github.com/Deaddemon001/SNOC)

**Self-Hosted ISP & FTTH Network Operations Center Platform** — **Smartgem Technologies**.

A unified, PostgreSQL-backed monitoring and operations platform for ISPs and OLT deployments. Combines real-time **OLT/ONT optical telemetry**, **SNMP traps**, **Syslog ingestion**, **TFTP config backups**, **ICMP/TCP ping monitoring**, **multi-channel alerting** (Discord, Telegram, Email), and **in-app lifecycle management** in a single dark/light studio web dashboard.

</div>

---

## Screenshots

![Smart NOC Dashboard](docs/screenshots/dashboard.png)

| OLT Connect & Poll Sessions | View ONUs Inspector |
|---|---|
| ![OLT Connect](docs/screenshots/olt-connect.png) | ![View ONUs](docs/screenshots/view-onus.png) |

| ONT Lookup | Uplink Traffic |
|---|---|
| ![ONT Lookup](docs/screenshots/ont-lookup.png) | ![Uplink Traffic](docs/screenshots/uplink-traffic.png) |

---

## Key Features

- **Modern React 19 + Watermelon UI Dashboard** — 11 operational modules with Dark & Light themes, responsive sidebar, Chart.js 4 telemetry graphs, unread notification badge, and app-wide inline validation feedback.
- **System Health & 24x7 Power Controls** — Live CPU, RAM (3-way MB split), Storage (5-way MB split), Network throughput (Kbps), background daemon matrix, diagnostic verdict banner, and admin-gated restart/shutdown controls.
- **OLT & ONU Operations** — SSH/Telnet profiles with auto-failover (VSOL `V1600G1` / `V1600G1B`), live ONU inventory & optical Rx/Tx dBm polling, **sortable & per-column filterable ONU modal** with historical poll date/time pickers and CSV export, **running-config polling** (`onu_configs`), **automated background scheduler** (5–1440 min), and accurate **Poll Sessions History** error reporting.
- **ONT Lookup** — Database-first search by **PPPoE username / landline number**, **GPON serial number**, or **OLT VLAN ID** (supports standard 2-char and VSOL 4-char MAC correlation), plus on-demand **Live ONT Status** interrogation (`POST /api/onu/live_status`) and per-user recent search history.
- **Uplink Traffic Telemetry** — Multi-interface throughput curves (Mbps/Gbps/Kbps), Peak/Low rate metrics, and on-demand live uplink polling.
- **Syslog Ingestion & Sender Access Control** — UDP `5141` collector storing rule-matched events, live device status (`Receiving` / `Standby` / `Offline`), administrator **Pending Syslog Senders** approval inbox, and batch size rotation (200 MB → 100 MB).
- **SNMP Traps & TFTP Backups** — UDP `162` trap receiver with enterprise OID translation (`vsol_mib.py`) and UDP `69` TFTP backup server with NAT MAC mapping, compact truncated file table with sticky **DL / Del** actions, and fallback path resolution.
- **Ping Monitor** — ICMP checks every 10s (5s timeout) with TCP fallback (`80/443/22/8080`), 1-check recovery from flap lockout, latency history charts, and `Label (ip)` alert formatting.
- **Multi-Channel Alerting** — Direct dispatch to **Discord** (color-coded embeds), **Telegram** (HTML status dots), and **SMTP Email** (multipart HTML), with word-boundary regex UP/DOWN/WARNING detection.
- **Security, RBAC & Encrypted Backups** — PBKDF2-HMAC-SHA256 hashing (200k iterations), HttpOnly/SameSite=Lax sessions, admin vs. read-only roles, per-user tab permissions, live admin password verification (`/api/auth/verify_password`), and **AES-256-GCM** encrypted backup/restore (includes users, settings, alert rules, ping targets with automatic `ping_status` sync, TFTP config, and OLT profiles/jobs).
- **Bounded Runtime Logs** — Live log viewer with tail/search and automatic **50 MB per-file cap** (retaining the newest 25 MB on a clean newline boundary).

---

## Supported Stack & Default Ports

| Component | Default Port / Detail |
| :--- | :--- |
| **Dashboard / REST API (HTTP)** | `5000/tcp` |
| **Dashboard / REST API (HTTPS)** | `5443/tcp` |
| **SNMP Trap Receiver** | `162/udp` |
| **Syslog Server** | `5141/udp` |
| **TFTP Backup Server** | `69/udp` |
| **Database** | PostgreSQL 12+ (`5432/tcp`) |
| **Frontend Dev Server** | `3000/tcp` (Vite proxy) |

**Stack:** Python 3.10+ / Flask · React 19 / TypeScript / Tailwind CSS 3.4 / Chart.js 4 · PostgreSQL 12+ · Paramiko · PySNMP · Cryptography · Docker.

---

## Quick Start

### Option 1 — Docker Compose

```bash
cp .env.example .env      # configure PostgreSQL password and initial admin password
docker compose up -d --build
# open https://localhost:5443 (or your configured HTTP/HTTPS port)
```

### Option 2 — Windows Menu Flow

Run the bundled menu:

```bat
run.bat
```

1. **Install or Update Smart NOC**
2. **Setup PostgreSQL Database**
3. Start via **`launcher.pyw`** (recommended — supervises API, SNMP, Syslog, and TFTP with watchdog auto-restart)

> For existing installs, stop Smart NOC first and run **Install or Update Smart NOC** without re-running database setup. Supported runtime settings in `noc_config.py` are preserved automatically.

### Option 3 — Run from Source

```powershell
python -m pip install flask flask-cors pysnmp paramiko psycopg2-binary cryptography psutil
setup_postgres.bat
python launcher.pyw
```

Frontend build (when modifying `frontend/`):

```powershell
cd frontend
npm install
npm run build
```

### Default Login

If no users exist yet (and `SMARTNOC_INITIAL_ADMIN_PASSWORD` is unset), Smart NOC creates:
- **Username:** `admin`
- **Password:** `admin123`

**Change the password immediately after first login** under **Settings → Change Password**.

---

## Configuration & Hardening

Central settings live in [`noc_config.py`](noc_config.py). Supported environment overrides:

- **PostgreSQL:** `SMARTNOC_PGHOST`, `SMARTNOC_PGPORT`, `SMARTNOC_PGUSER`, `SMARTNOC_PGPASSWORD`, `SMARTNOC_PGDBNAME` (legacy `SIMPLENOC_PG*` also accepted).
- **Reverse Proxy Mode:** `SMARTNOC_PROXY_MODE=1`, `SMARTNOC_WEB_BIND_HOST=127.0.0.1`, `SMARTNOC_PUBLIC_ORIGIN=https://<your-host>:<port>`, and `SMARTNOC_INITIAL_ADMIN_PASSWORD` (12+ chars on fresh installs).
- **Collector Binding:** `SMARTNOC_COLLECTOR_BIND_HOST` to bind UDP collectors to a private IPv4 interface.
- **TLS Certificates:** Auto-generated under `data\ssl\cert.pem` and `data\ssl\key.pem`, or overridden via `SSL_CERT` / `SSL_KEY`.

Keep **Syslog (`5141/udp`)**, **SNMP (`162/udp`)**, **TFTP (`69/udp`)**, and **PostgreSQL (`5432/tcp`)** on private networks or VPN tunnels only.

---

## Documentation

- [`software_architecture.md`](software_architecture.md) — System architecture, component matrix, security model, and directory layout.
- [`SmartNOC_Software_Architecture_v0.6.2.pdf`](SmartNOC_Software_Architecture_v0.6.2.pdf) — Printable architecture specification PDF.
- [`CHANGELOG.md`](CHANGELOG.md) — Release history and recent changes.
- [`TROUBLESHOOTING_FAQ.md`](TROUBLESHOOTING_FAQ.md) — Outage triage, database recovery, and collector checks.
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — Contribution guidelines and hardware verification rule.
- [`SECURITY.md`](SECURITY.md) — Vulnerability reporting policy and hardening checklist.

---

## Repository Structure

```text
SNOC/
├── api.py                    # Flask Web & REST API, Ping Engine, Scheduler, Backup/Restore
├── launcher.pyw              # Windows Supervisor GUI & Watchdog (50 MB capped log piping)
├── alert_engine.py           # Discord / Telegram / Email Alert Dispatcher
├── syslog_server.py          # UDP 5141 Syslog Daemon (approval gate & size rotation)
├── trap_receiver.py          # UDP 162 SNMP Trap Daemon
├── tftp_server.py            # UDP 69 TFTP Backup Daemon
├── olt_connector.py          # SSH / Telnet OLT & ONU Polling Library
├── network_map.py            # Network Mapping Backend Module
├── noc_config.py             # Central Config, DB Pool & Log Cap Helpers
├── vsol_mib.py               # Enterprise MIB OID Translation Table
├── gen_cert.py               # Self-Signed TLS Certificate Generator
├── frontend/                 # React 19 + TypeScript + Tailwind CSS SPA
├── docker/                   # Docker Helper Scripts & Smoke Checks
├── Dockerfile & compose.yaml # Containerized Deployment
├── data/  backups/  logs/    # SSL Certs, TFTP Archives & 50 MB Capped Logs
├── LICENSE                   # MIT License (Smartgem Technologies)
├── CONTRIBUTING.md           # Contribution Guidelines
└── SECURITY.md               # Security Policy
```

---

## Roadmap

- Multi-vendor OLT driver architecture (ZTE C300/C320/C600, C-Data, HiOSO)
- Unconfigured ONU discovery & safe provisioning workflows
- Android companion app for ONT lookup and push alerts
- Per-OLT user access scoping

---

## Support & Feedback

- Report bugs or submit sanitized OLT CLI/`snmpwalk` output using the [GitHub Issue Templates](.github/ISSUE_TEMPLATE/).
- If Smart NOC helps your ISP or network operations, **give the repository a star ⭐**!

---

## License

MIT — **Smartgem Technologies**. See [`LICENSE`](LICENSE).
