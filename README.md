# Smart NOC v0.6.3

Smart NOC is a network monitoring application for home networks, small ISPs, and OLT environments. It combines a web dashboard, PostgreSQL-backed monitoring, Ping Monitor, Network Map, OLT polling, and optional Syslog, SNMP trap, and TFTP collectors. Run it on Windows or deploy the Linux x86-64 Docker Compose preview.

This repository contains the full desktop/server application used by SNOC v0.6.3.

## Linux Docker Compose preview

Use Docker Engine with the Compose plugin on an x86-64 Linux host. Start from a checkout or a GitHub release archive that includes `compose.yaml` and `docker/init-db.sh`.

1. Copy `.env.example` to `.env` and set three independent passwords. The first Smart NOC admin password must contain at least 12 characters.
2. Choose an image. When the GHCR package is available, Compose uses the published version by default. To build this checkout locally, run `docker build --platform linux/amd64 -t snoc:0.6.3 .` and set `SNOC_IMAGE=snoc:0.6.3` in `.env`.
3. Run `docker compose up -d --wait`. Open `http://localhost:8080` on the host and sign in as `admin`. Add an IP in **Ping Monitor**, or add devices and links in **Network Map**.

For LAN access, set `SNOC_WEB_BIND_IP` to the host LAN IP and `SMARTNOC_PUBLIC_ORIGIN` to the exact address used by your browser, including the port if applicable. For HTTPS, put a reverse proxy in front of the loopback dashboard port and set the public origin to the proxy's HTTPS URL. An HTTPS origin enables secure session cookies and allows encrypted backups through the proxy.

### Collectors and OLTs

Set `SNOC_COLLECTOR_BIND_IP` to the host's management-LAN IP and run `docker compose --profile collectors up -d --wait`. Point devices at that IP with the applicable UDP port.

| Collector | Default host UDP port |
| --- | ---: |
| Syslog | 5141 |
| SNMP traps | 162 |
| TFTP upload | 69 |

Approve new Syslog senders in SNOC. Configure OLT polling under **OLT Connect** using addresses the container can reach. Restrict collector access to trusted device networks, especially TFTP, which has no authentication.

Use `docker compose --profile collectors ps` and `docker compose --profile collectors logs -f` to inspect the stack. Docker Compose manages service lifecycle and published ports. Named volumes retain PostgreSQL data, received TFTP files, and application logs when containers are recreated.

### Migration and release validation

- Use an encrypted SNOC settings export for configuration migration. For historical samples and events, migrate PostgreSQL using `pg_dump` and `pg_restore` into the SNOC database with ownership assigned to the `snoc` role. Copy archived files into the backup volume using their stored filenames. Verify both on a staging stack before moving production devices.
- On an x86-64 Linux host, build `snoc:smoke` and run `sh docker/smoke.sh` to validate a disposable stack. It covers the dashboard, database, Ping Monitor, Syslog, SNMP trap intake, TFTP transfer, and data persistence after recreation.
- Push a matching version tag such as `v0.6.3` to run the GitHub Actions release workflow. The publish job uploads the tested image as `ghcr.io/deaddemon001/snoc:0.6.3` only after the Linux smoke job succeeds. Package visibility is configured in GitHub Packages.

## What the App Does

Smart NOC is built around one main dashboard and several background services:

- A Flask-based HTTPS dashboard and API
- SNMP trap collection
- Syslog ingestion and device/event tracking
- TFTP backup intake
- Ping monitoring with online/offline state tracking
- Alerting through email, Telegram, and Discord
- OLT profile management and ONU/uplink polling
- User login, role-based access, and tab-level permissions

## Major Modules

- `frontend/`
  Modern Single-Page Application (SPA) built with React 19, TypeScript, Tailwind CSS 3.4, Lucide icons, and Watermelon UI design system ([ui.watermelon.sh](https://ui.watermelon.sh)). Features dark studio glassmorphism, responsive sidebar layout, and Chart.js 4 telemetry graphs.

- `api.py`
  Main Flask server, authentication, settings APIs, ping engine, dashboard endpoints, backup/restore, OLT APIs, retention helpers, and static bundle delivery (`frontend/dist/`).

- `alert_engine.py`
  Alert rule storage, matching, email sending, Telegram sending, Discord webhooks, template rendering, and alert logging.

- `launcher.pyw`
  Windows launcher GUI that starts all runtime services together.

- `trap_receiver.py`
  SNMP trap receiver (UDP 162) and trap/event ingestion.

- `syslog_server.py`
  Syslog receiver (UDP 5141) and syslog device/event processing.

- `tftp_server.py`
  TFTP receive server (UDP 69) used for OLT backup/config uploads.

- `olt_connector.py`
  OLT connection logic, SSH/Telnet polling, ONU parsing, uplink collection, and OLT database initialization.

- `noc_config.py`
  Central configuration for ports, paths, PostgreSQL, SSL, and retention defaults.

- `setup.py`
  Installer/uninstaller flow for Windows deployment.

- `setup_postgres.bat`
  PostgreSQL bootstrap helper.

- `init_postgres.sql`
  Database/user initialization SQL for PostgreSQL.

## Core Features

### Modern Watermelon UI & System Health Dashboard

- **Watermelon UI Studio Aesthetics**: Dark studio surface (`#030712` / `slate-950`), translucent cards with subtle borders (`#1e293b` / `slate-800`), glassmorphism backdrop blur, and glowing neon accents.
- **Diagnostic Health Engine**: Automated diagnostic banner evaluating database connectivity, process liveness, port changes, and 24/7 uptime milestones with 1-click remediation.
- **Precision Megabyte & Kbps Telemetry**:
  - **5-Way Storage Distribution Doughnut**: PostgreSQL Database, TFTP Backups, Data directory, Logs, and Free Disk Space in exact Megabytes (MB).
  - **3-Way Memory Allocation Doughnut**: Smart NOC App RSS, Other Processes, and Free System Memory in exact Megabytes (MB).
  - **Network Throughput Rate**: Measured and visualized in Kilobits per second (Kbps) across charts and KPI cards.
- **Background Services Matrix**: Real-time status badges, PIDs, memory usage, CPU load, uptime, heartbeats, and per-service restart triggers for API, SNMP, Syslog, TFTP, and PostgreSQL.

### 24x7 Power Controls & Application Lifecycle

- In-app **Restart Smart NOC** and **Shutdown Smart NOC** from Dashboard and Settings
- Individual background daemon restarts (SNMP, Syslog, TFTP, API)
- 6-second auto-reconnection countdown with health polling during restarts
- Admin-gated lifecycle management without requiring host terminal access

### Syslog Device Access Control & Live Monitoring

- **Real-Time Status Engine**: Live device status calculation (<60s Receiving, 1–5m Standby, >5m Offline).
- **Sender approval**: Administrators see a pending count beside **Syslog** and can review the source IP, reported hostname, and first and last seen times in **Pending Syslog Senders**. Existing approved source and hostname pairs carry over. A different source claiming the same hostname requires review.
- Only approved source and hostname pairs can create new Syslog events and trigger Syslog alert rules. Pending metadata is capped at 500 records and expires after seven days of inactivity. Restrict UDP Syslog to trusted networks or a private tunnel.
- The collector stores a Syslog event when it matches an enabled Syslog alert rule. Approved devices still update their receiving status when an event is skipped. Use a port up/down rule for each device or group you want to monitor.
- Syslog keeps up to seven days by default. At 200 MB of live event data, background cleanup removes the oldest events in batches until 100 MB or less remains. The collector logs the event count and before/after live bytes for each size rotation.
- Before upgrading a populated instance, run `python syslog_server.py --retention-preview` from the updated source with the instance's database configuration. It reports live event bytes, physical PostgreSQL allocation, and the estimated number of events to remove. PostgreSQL can reuse space from deleted rows, so physical allocation may stay higher than live event data.

### Access & User Management

- Login-protected dashboard with session timeout control
- Admin and read-only user roles
- Admin accounts retain unconditional access to all product tabs
- Per-user visible tab permissions for non-admin viewers
- Global tab enable/disable controls from Settings
- Signed-in users can change their password in **Settings → Change Password**.
- The header bell displays an unread notification count badge and opens **Recent notifications**. It shows failed sign-ins and password changes for the signed-in account, or account activity across SNOC for administrators. Users with access to **Alert Rules** also see recent network alerts and their delivery status, including events recorded in the app when no external channel was used.
- Admins can export and restore configuration in **User Admin** after entering their current password. New exports use AES-256-GCM with a separate backup passphrase. Save that passphrase for recovery. Old configuration exports remain readable under the original PostgreSQL password if their credential fields were encrypted.

### Monitoring and Collection

- SNMP trap receiver (UDP 162)
- Syslog receiver with event summaries (UDP 5141)
- Ping monitor with online/offline/high-latency view and latency history curves
  - **Reachability detection**: Hosts are checked via ICMP ping every 10s with a 5s timeout. If ICMP times out or is blocked, the monitor falls back to probing common TCP ports (80/443/22/8080) so that reachable services are not falsely reported offline when ICMP is deprioritized/blocked. A single successful check is enough to recover a host from `offline` (preventing flap-dampening lockout on flaky links).
  - **Alert labels**: Offline/unreachable alerts include the target's label alongside its IP (`Label (ip)`) across Email, Telegram, and Discord, falling back to the bare IP when no label is set.
- TFTP backup receiver with MAC mapping for NAT gateways
- Log viewer for local service logs with tail, search, and automatic 50 MB per-file size capping (`logs/*.log` retain the newest 25 MB on trim)
- ONT lookup by GPON serial number, subscriber phone/PPPoE username, or OLT VLAN ID (`POST /api/onu/pppoe_lookup`, `POST /api/onu/vlan_lookup`) with full serial display, optical distance formatting (m/km), and Rx power curves
- ONT Lookup keeps the 10 most recent distinct searches per signed-in account in the current browser profile. Select a recent search to run it again, or use **Clear history** to remove the saved searches.
- Partial serial searches list the full serial and OLT for each match. Use **Filter by OLT** and select an ONT to see its optical history or run a live query. **Open OLT** uses the website URL saved on the matching Ping Monitor target and opens it in a new tab in the same browser window.
- **Database-First PPPoE / Subscriber ONT Search** accepts `{ppoe_username}` or a numeric service number. It queries PostgreSQL `onu_configs` with optical telemetry.
- **Real-time Live ONT status interrogation**: Query live hardware directly from the ONT Lookup tab via `POST /api/onu/live_status` for real-time link status, optical Rx/Tx power, distance, uptime, and firmware
- **ONT Search via OLT VLAN**: Select an OLT profile and query OLT MAC address table by VLAN ID (`show mac address-table vlan <vlan>`) to correlate learned MACs on GPON ports with ONU inventory, optical levels, and display the Learned MAC in results. Supports standard 2-char MAC formats, VSOL 4-char MAC formats (`14a7:2b41:38fb`), and bare GPON port correlation.


### OLT and ONU Operations

- OLT connection profiles with SSH and Telnet auto-failover
- Live interactive ONU inventory polling with real-time stage progress and animated spinners
- **Running-Configuration Polling (PPPoE / Landline / VLAN)**: On-demand "Poll Config" button in Registered OLTs and automated background collection (`poll_type: config`, defaulting to daily) pulls `show running-config onu <N>` across all PON ports and stores extracted credentials, WAN VLANs, descriptions, and profiles to PostgreSQL `onu_configs`.
- **Targeted Real-Time ONU Diagnostic Inspector (ONT Lookup)**:
  - Query specific ONUs on demand directly through OLT CLI (`POST /api/onu/live_status` via `fetch_single_onu_live`) without initiating full OLT discovery or bulk inventory polling.
  - Returns real-time link state (Online, Offline, Dying Gasp), optical Rx/Tx power (dBm), fiber distance, device uptime, and firmware version.
  - Interactive "Get Live Status" action with instant status badge indicator, animated loading indicator, and inline enrichment of the latest historical lookup record.
- **Enhanced ONU Modal & Historical Poll Snapshot Inspector (View ONUs)**: Summary statistics cards (Total ONUs, Online ONUs count & %, Offline ONUs, Dying Gasp, Avg/Min Rx Power, Max Fiber Span), Poll Date and Poll Time dropdown selectors to view any historical poll snapshot (`/api/olt/poll_dates` & `/api/olt/poll_times`), clickable ascending/descending sorting and per-column filtering across all 9 headings (PON, ONU ID, Status, Serial No, Name / Model, Rx Power, Tx Power, Distance, State), and 1-click CSV snapshot export.
- **Uplink Traffic Interface Telemetry & Bandwidth Curve Visualizer**: Real-time and historical throughput charting (Mbps / Gbps / Kbps) with multi-interface line/dash rendering for all configured ports, live Peak & Low bandwidth rate metrics banner, and on-demand "Poll Uplink Now" live triggers.
- **High-Resilience API Polling Client**: 180s (3-minute) timeout management with signal chaining for long-running SSH/Telnet polling operations and targeted live ONT diagnostics, eliminating premature abort errors.
- Automatic background polling scheduler (`olt_job_scheduler` daemon) supporting configurable recurring intervals (5 to 1440 min) and one-time execution for ONU list, uplink traffic, and running-config collection
- Multi-threaded hardware polling with per-job fault isolation
- ONU inventory history, optical Rx/Tx dBm diagnostics, distance (meters), and state breakdown (Online, Offline, Dying Gasp)
- Interface uplink bandwidth statistics collection and charting
- Historical ONT lookup by serial number with CSV export capabilities

### Network Map (Beta)

- As an administrator, open **Network Map → Add device** and select a registered OLT. The V1600G1 layout supplies PON1–PON8 and GE1–GE16. The V1600G1B layout supplies PON1–PON8 and GE1–GE8. For other equipment, select the PON count if applicable and add the Ethernet ports individually. The physical port list is independent of the OLT's uplink polling list.
- For an existing OLT, open **Edit device → Apply model layout** to add missing ports. Existing links and VLAN assignments are retained. If an old interface label is already linked, use **Reassign cable to a physical GE port** to select the correct jack. Review the port roles and Syslog aliases, select **Apply device**, then **Save map**.
- You can also add switches, edge or customer routers, ONTs, ISP handoffs, and **Other** devices. Other devices start with editable WAN and LAN ports. Drag devices within their sites and use **Save map** to publish changes.
- In the **Site** picker, search for an existing site or enter a name and select **Create site**. Saved sites remain available even when empty. To remove a device, review its attached cables in the confirmation and select **Remove from map**. Apply the removal with **Save map**.
- Use **Add link** to connect one named port on each device. Parallel cables are drawn separately and can be selected individually. Add VLAN IDs with their ISP labels and mark each endpoint tagged or untagged. Select a VLAN or ISP to highlight its recorded links.
- For link monitoring, select the device's approved Syslog sender and set its port aliases to match the actual `Uplink-port` messages. For example, set GE2's **Syslog alias** to `0/2` if that port produces `Uplink-port 0/2 Down`. Before the first mapped event, the map can use an unambiguous reading from the last 30 minutes of saved uplink polls for that OLT and interface. Port details show the source and time.
- Green moving dots indicate an up cable. A red line with an × indicates a down cable. Gray dots mean the map is awaiting port status. The green animation represents link state and respects reduced-motion settings.
- OLT cards show Ping Monitor reachability and the total, online, and offline ONT counts from the last successful inventory poll. The map reads existing data and does not initiate OLT polling. A VLAN highlight shows the documented path and tagging, while the link color shows physical port state.
- Map configuration is included in the encrypted system backup. To grant a viewer access, enable **Network Map** in global UI settings and in the viewer's tab permissions. Only administrators can edit the map.

### Alerts

- **Direct Multi-Channel Alert Dispatch**: Syslog and ping monitoring alerts are evaluated and dispatched unconditionally to all configured and rule-selected channels (**Discord Webhooks**, **SMTP Email**, and **Telegram**) without user binding lookup bottlenecks.
- **Color-Coded Visual Status Indicators**: Alerts sent across Discord, Telegram, and Email feature instant status indicators for fast visual understanding:
  - 🔴 **Red Indication**: Sent for **DOWN / OFFLINE / CRITICAL** incidents (loss-of-signal, link down, host unreachable, PON port down) with red dots, red badges, and `#dc3545` Discord sidebar embeds.
  - 🟢 **Green Indication**: Sent for **UP / ONLINE / RESTORED** incidents (service recovery, host reachable, link restored, PON port up) with green dots, green badges, and `#28a745` Discord sidebar embeds.
  - 🟡 **Yellow Indication**: Sent for **WARNING / DEGRADED** states (latency spikes, configuration changes).
- **Discord Rich Embeds & Webhooks**: Structured Discord embeds with color-coded sidebars (Red for DOWN, Green for UP), formatted parameter fields, and timestamp footers.
- **Multipart HTML Email Alerts**: Responsive HTML email templates with prominent color-coded status badges, structured details tables, and message highlight boxes alongside plain-text fallbacks.
- **Telegram Alerts**: Formatted Telegram notifications with bold headers and unicode visual status dots (🔴 for DOWN, 🟢 for UP).
- **Word-Boundary Regex Matching & Compound Tag Handling**: Accurately differentiates UP and DOWN events even when compound phrases like `Updown` or `Port_Updown` appear in OLT syslog headers.
- **Alert Rules Engine**: Syslog-based alert rules, ping offline alert rules, host matching, and excluded-host filters.

### Settings and Runtime Control

- Retention visibility and cleanup settings
- Configurable server ports
- Session timeout control
- HTTPS support with generated certificate files

## Current v0.6.3 Highlights

This version includes:

- **ONT Lookup History** provides one-click replay for the last 10 distinct searches in the current browser profile for each signed-in account.
- **Real-Time Live ONT Status & Diagnostic Inspector**: On-demand real-time OLT hardware interrogation directly from the ONT Lookup tab (`POST /api/onu/live_status` & `fetch_single_onu_live`). Provides live online/offline state, optical Rx/Tx dBm attenuation, fiber distance, and firmware info with instant visual feedback.
- **Extended Polling & Live Query Resilience**: 180s timeout handling with proper AbortSignal chaining for long-running OLT SSH/Telnet operations and targeted ONT live queries.
- **Ping Monitor Reachability & Reliability Upgrades**: 5-second ICMP ping timeout, automatic TCP reachability fallback (probing ports 80/443/22/8080) for hosts with ICMP blocked/deprioritized, and 1-ping recovery from flap dampening lockout.
- **Context-Rich Alert Labels**: Target labels and IPs formatted together (`Label (ip)`) across Discord embeds, Telegram notifications, and HTML emails.
- **React 19 + TypeScript + Watermelon UI Frontend**: High-performance single page application with modern glassmorphism aesthetic, responsive collapsible sidebar, role badges, and seamless route transitions.
- **Comprehensive Light & Dark Theme Engine**: System-wide theme switcher with full class-based CSS token overrides for high-contrast visibility.
- **Enhanced ONU Modal & Live Telemetry Inspector (View ONUs)**: Dynamic KPI summary header (Total, Online, Offline, Dying Gasp, Avg/Min Rx Power, Max Distance), dynamic PON port dropdown filter, multi-criteria filtering, and CSV export.
- **Uplink Traffic Interface Telemetry & Bandwidth Visualizer**: Multi-interface solid/dashed bandwidth curves, live Peak & Low rate metrics, interface cards, and on-demand live polling.
- **Syslog Device Security & Status Parity**: Active message streams show "Receiving" status with admin authorization controls (Accept, Deny, Delete, Rename).
- **OLT Automatic Polling Scheduler Daemon**: Reliable background daemon worker executing recurring polls (5–240 min) with past-date self-correction on job resume and per-job fault isolation.
- **Interactive OLT Polling Progress**: Live animated spinners and elapsed counters across both React SPA and legacy web interfaces during OLT ONU/uplink polls.
- **Direct Multi-Channel Alert Engine**: Global direct delivery to Discord, Email, and Telegram for all matched Syslog rules and Ping state transitions with full cross-platform encoding compatibility.
- **System Health Dashboard**: Dedicated primary monitoring dashboard tab with live PC resource graphs (CPU, RAM, Disk, Network) and 24/7 uptime tracking.
- **Diagnostic Engine**: "Does it need a restart?" automated health analyzer with 1-click remediation actions.
- **24/7 Power Controls**: In-app restart and shutdown capabilities in Dashboard and Settings with automated reconnection timers.
- **Visual Alert Color Indications**: Instant visual indicators across Discord, Telegram, and Email (🔴 Red for DOWN / 🟢 Green for UP / 🟡 Yellow for Warning) with Discord rich embeds and multipart HTML email templates.
- **Word-Boundary Regex Status Detection**: Whole-word regex parsing and compound tag stripping preventing false-positive DOWN alerts on PON port UP messages.
- **Admin Tab Visibility Guarantee**: Permanent access to all 11 tabs for administrators with resilient tab persistence.
- **Auto-Restart System**: Launcher automatically detects and restarts unresponsive API processes (Self-Healing).
- **Service Heartbeats**: Background services log "Healthy" status every 5 minutes for troubleshooting.
- **Downtime Audit Tool**: Scan logs for historical downtime gaps (`check_downtime.py`).
- **Threaded Backend Architecture**: Multi-threaded API to ensure UI responsiveness.
- **Performance Optimized SQL**: High-performance indexes on syslog and trap tables.
- **Pure PostgreSQL Architecture**: Standardized PostgreSQL implementation across all modules.

See [CHANGELOG.md](CHANGELOG.md) for release details.

## Runtime Architecture

Typical runtime flow:

1. `launcher.pyw` starts the application stack.
2. `api.py` serves the dashboard/API and runs supporting background workers.
3. `trap_receiver.py`, `syslog_server.py`, and `tftp_server.py` collect network data.
4. `olt_connector.py` is used by dashboard/API flows to poll OLTs and store ONU/uplink data.
5. `alert_engine.py` evaluates rules and sends notifications.
6. PostgreSQL stores users, events, alert rules/logs, ping status/history, OLT data, and TFTP metadata.

## Technology Stack

- React 19 + TypeScript + Tailwind CSS 3.4 + Chart.js 4 (Modern Frontend)
- Python 3
- Flask & Flask-CORS
- PostgreSQL 12+
- Paramiko (SSH/Telnet OLT communication)
- PySNMP
- Tkinter launcher

## Supported Environment

- Windows 10 / 11
- Windows Server deployments
- Linux x86-64 with Docker Compose
- PostgreSQL 12+
- Python 3.10+
- Node.js 18+ (for frontend development)

The Windows installer and direct bindings to privileged ports such as `69/udp` and `162/udp` typically require administrator rights. Docker maps these host ports to unprivileged ports inside the collectors.

## Default Services and Ports

Defaults come from [`noc_config.py`](noc_config.py):

- Dashboard HTTP: `5000`
- Dashboard HTTPS: `5443`
- Modern Frontend (Dev): `3000`
- SNMP trap listener: `162/udp`
- Syslog listener: `5141/udp`
- TFTP listener: `69/udp`
- PostgreSQL: `5432`

The dashboard can update listener ports from Settings, and a restart is required after changing them.

## Database

Smart NOC v0.6.3 is purely PostgreSQL-based.

Default app DB values:

- Database: `simplenoc`
- User: `adminsql`
- Password: `adminsql`
- Host: `localhost`
- Port: `5432`

Supported environment variable overrides:

- `SMARTNOC_PGHOST`
- `SMARTNOC_PGPORT`
- `SMARTNOC_PGUSER`
- `SMARTNOC_PGPASSWORD`
- `SMARTNOC_PGDBNAME`

The corresponding legacy `SIMPLENOC_PG*` variables are still accepted.

## Install and Run

### Option 1: Windows menu flow

Use the bundled menu:

```bat
run.bat
```

For a new installation:

1. `Install or Update Smart NOC`
2. `Setup PostgreSQL Database`
3. Start the app with the launcher or installed scripts

For an existing installation, stop Smart NOC before updating, keep the same PostgreSQL database, and run **Install or Update Smart NOC** without running database setup. The installer preserves supported runtime settings from the installed `noc_config.py`, including port overrides, database settings, and certificate paths. Review site-specific Python customizations before a manual source-file update. The update uses an additive Syslog registry and does not rewrite OLT profile or poll job rows. Verify existing profiles and approved Syslog sources on a staging copy before production rollout.

### Option 2: Run from source

Install dependencies:

```powershell
python -m pip install flask flask-cors pysnmp paramiko psycopg2-binary cryptography
```

Initialize PostgreSQL:

```bat
setup_postgres.bat
```

Start the full stack:

```powershell
python launcher.pyw
```

Start only dashboard/API:

```powershell
python api.py
```

## Repository Layout

```text
Smart NOC/
â”œâ”€â”€ api.py
â”œâ”€â”€ alert_engine.py
â”œâ”€â”€ frontend/
â”œâ”€â”€ launcher.pyw
â”œâ”€â”€ noc_config.py
â”œâ”€â”€ olt_connector.py
â”œâ”€â”€ setup.py
â”œâ”€â”€ setup_postgres.bat
â”œâ”€â”€ init_postgres.sql
â”œâ”€â”€ trap_receiver.py
â”œâ”€â”€ syslog_server.py
â”œâ”€â”€ tftp_server.py
â”œâ”€â”€ CHANGELOG.md
â””â”€â”€ data/ logs/ backups/
```

## Security and Permissions Model

- Admin users can manage settings, users, alert rules, ping targets, backup/restore, and OLT profiles/jobs.
- Read-only users can view assigned tabs and operational data.
- Tab access is controlled at two levels:
  - global enabled tabs
  - per-user visible tabs

## Known Scope of This Release

The Windows launcher and Linux Compose deployment provide the same PostgreSQL-backed dashboard for home-network monitoring, small NOCs, OLT monitoring, and device backup intake.

## Upcoming Updates

Planned next-step items:

- Android app to display ONT details
- Limit users to specific OLT profiles so they cannot view ONU information from other OLTs

## Notes for GitHub

- The Windows installer and launcher use the batch and desktop entry points below.
- The Docker build compiles the React dashboard from `frontend/` and packages it with the Flask API.

## License / Project Status

This repository currently reflects an active in-house operational application build, versioned as Smart NOC v0.6.3.

- `START_NOC.bat` starts SNMP, syslog, and API in background console windows
- `STOP_NOC.bat` stops the console-window processes
- `STATUS_NOC.bat` shows a basic status message

Important note:

- `launcher.pyw` is the more complete runtime entrypoint because it starts the TFTP server too.

## Accessing the Dashboard

Default dashboard URL:

- [https://localhost:5443](https://localhost:5443)

If HTTPS certificate generation fails, check logs and try:

- [http://localhost:5000](http://localhost:5000)

On first HTTPS access, the browser may warn about the self-signed certificate. This is expected unless you replace it with a trusted cert.

## Default Login

If no users exist, the application creates this default user automatically:

- Username: `admin`
- Password: `admin123`

Change the password after first login.

User management notes:

- The `viewer` role is shown as `read-only` in the dashboard UI.
- Admins can assign visible tabs per user when creating or editing accounts.
- Per-user tab permissions are stored in the authentication database and applied after login.

## Configuration

The main configuration file is [noc_config.py](noc_config.py).

Key settings include:

- HTTP and HTTPS ports
- SNMP, syslog, and TFTP ports
- PostgreSQL connection details
- retention periods
- SSL certificate paths
- The Settings modal also includes configurable server ports, storage retention, session timeout, and visible-tab controls.

For a deployment behind an HTTPS reverse proxy on the same Windows host, install Waitress in the Smart NOC Python environment and set `SMARTNOC_PROXY_MODE=1`, `SMARTNOC_WEB_BIND_HOST=127.0.0.1`, and `SMARTNOC_PUBLIC_ORIGIN` to the exact public HTTPS origin, including any non-default port. Route HTTPS requests to the existing API HTTP port on loopback. Configure the proxy to overwrite `X-Forwarded-For` and `X-Forwarded-Proto`. The launcher opens the public URL and checks API health on loopback. An HTTPS origin enables secure session cookies and limits browser write requests to that origin.

For a fresh installation in proxy mode, set `SMARTNOC_INITIAL_ADMIN_PASSWORD` to a unique password of at least 12 characters before launching. Existing accounts keep their passwords. Set `SMARTNOC_COLLECTOR_BIND_HOST` to a private IPv4 interface only after confirming existing devices can reach that interface. Without these options the installer keeps the existing listener behavior. Keep Syslog, SNMP, TFTP, and PostgreSQL on private paths.

The API also auto-generates a self-signed certificate under:

```text
data\ssl\cert.pem
data\ssl\key.pem
```

You can replace these with your own certificate and key by setting `SSL_CERT` and `SSL_KEY` in `noc_config.py`.

## OLT Connection Profiles

In the `OLT Connect` section:

- OLT profiles store login credentials, OLT model, connection mode, and uplink port definitions.
- Supported connection modes are `auto`, `ssh`, and `telnet`.
- The same OLT IP can be added more than once if the ports differ.
- OLT profile uniqueness is based on `IP address + SSH port + Telnet port`.
- Exact duplicates of the same `IP + SSH port + Telnet port` are rejected.

This behavior is enforced in both the API and the database schema.

## Services and Runtime Behavior

Main runtime components:

- `api.py` - dashboard, API, authentication, polling routes, reports, and HTTPS
- `trap_receiver.py` - UDP listener for SNMP traps
- `syslog_server.py` - UDP syslog listener and state tracker
- `tftp_server.py` - receives TFTP backup uploads
- `alert_engine.py` - stores alert rules and email settings

The launcher writes service logs into the `logs` directory.

Typical log files:

- `logs\API_and_Dashboard.log`
- `logs\SNMP_Trap_Receiver.log`
- `logs\Syslog_Server.log`
- `logs\TFTP_Server.log`

The batch startup scripts also write logs such as:

- `logs\api.log`
- `logs\snmp.log`
- `logs\syslog.log`

## Data Storage

Application data is kept under the working directory or installed directory:

- `data\` - app data, SSL files, and local storage paths
- `backups\` - backup exports and retained files
- `logs\` - runtime logs

Although some variable names still reference legacy `.db` file paths, the active database engine in this version is PostgreSQL.

## Uninstall

Using the menu:

```bat
run.bat
```

Then choose:

- `3. Uninstall Smart NOC`

The uninstaller:

- stops and removes Smart NOC services if present
- removes scheduled tasks
- stops running Smart NOC processes
- removes shortcuts
- optionally preserves `data`, `backups`, and `logs`
- schedules removal of `C:\Smart NOC`

## Troubleshooting

See the [Troubleshooting FAQ](TROUBLESHOOTING_FAQ.md) for outage triage, database recovery, and collector checks.

### Installer cannot find Python

- Install Python from [python.org](https://www.python.org/downloads/)
- enable `Add Python to PATH`
- avoid the Windows Store stub-only install

### PostgreSQL setup fails

- confirm PostgreSQL Server is installed and running
- confirm `psql.exe` exists
- verify the PostgreSQL superuser password
- verify port `5432` is reachable locally

### The launcher reports Database unavailable

The Database Connection row tests PostgreSQL directly. The API and Dashboard row checks the HTTP process. Login returns HTTP 503 when the account lookup fails because the database is unavailable.

1. On the production Windows host, check the PostgreSQL service and listener. Run PowerShell as an administrator for service changes.

   ```powershell
   Get-CimInstance Win32_Service | Where-Object Name -like 'postgresql*' | Select-Object Name, State, StartMode, PathName
   Get-NetTCPConnection -LocalPort 5432 -State Listen -ErrorAction SilentlyContinue
   ```

2. If the service fails to start, use its `PathName` to locate the data directory and check the latest PostgreSQL server log and Windows System and Application events around the failure. For an out-of-memory incident, check Windows Resource Exhaustion Detector event 2004 and host memory commit and pagefile usage. Preserve the existing data directory while diagnosing startup.
3. Once the listener is up, verify the configured database and role. Run these from PostgreSQL's `bin` directory if the tools are absent from PATH. Substitute the production settings if they differ from the defaults. Enter the password at the prompt.

   ```powershell
   pg_isready -h localhost -p 5432
   psql -h localhost -p 5432 -U adminsql -d simplenoc -W -c 'SELECT 1;'
   psql -h localhost -p 5432 -U adminsql -d simplenoc -W -c 'SELECT 1 FROM users LIMIT 1;'
   ```

4. Restart SNOC after recovering an existing installation, then check dashboard login and verify fresh Syslog and SNMP records. The collectors reconnect automatically during an outage and each can hold up to 5,000 pending writes in memory. Check their logs for discarded writes and commits whose outcome could not be confirmed.

#### Production recovery by restarting Windows

On 27 November 2026, Smart NOC resumed working after an immediate Windows restart. If PostgreSQL is still unavailable and a host restart is acceptable, save open work and run this from a Windows terminal:

```powershell
shutdown /r /t 0
```

After Windows comes back up, confirm the PostgreSQL service is running, check dashboard login, and verify fresh Syslog and SNMP records. If the problem recurs, capture the PostgreSQL and Windows event logs before restarting if possible so the cause can be investigated.

### HTTPS does not start

- install `cryptography`
- check whether `data\ssl\cert.pem` and `data\ssl\key.pem` can be created
- verify port `5443` is free
- inspect the API log for `[SSL]` errors

### SNMP, syslog, or TFTP listeners do not bind

- run as Administrator
- verify ports `162`, `5141`, and `69` are not already in use
- allow inbound rules in Windows Firewall

### Dashboard loads but collectors are not running

- start the app with `launcher.pyw` instead of `api.py`
- if using installed scripts, prefer `launcher.pyw` over `START_NOC.bat` when you need TFTP too

## Git Upload Notes

Before pushing this repository to GitHub or another remote:

- make sure secrets are not hardcoded for production use
- review default PostgreSQL credentials in `noc_config.py`
- review the default `admin/admin123` login behavior
- decide whether to commit generated logs, backups, or runtime data
- add a `.gitignore` if you do not want `logs/`, `data/ssl/`, or generated files tracked

Suggested exclusions for Git:

```gitignore
logs/
data/ssl/
__pycache__/
*.pyc
```

## Summary

For a clean Windows install:

1. Install Python 3.10+ and PostgreSQL.
2. Run `run.bat` as Administrator.
3. Choose `Install or Update Smart NOC`.
4. Choose `Setup PostgreSQL Database`.
5. Start the app with `launcher.pyw`.
6. Open `https://localhost:5443`.
7. Log in with `admin / admin123` and change the password.
