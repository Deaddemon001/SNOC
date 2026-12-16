# Smart NOC - Changelog

---

## [Unreleased]

## v0.6.3 - Linux Docker Preview and Network Map Beta

### Added
- **Linux x86-64 deployment**: Added a Docker Compose stack with the dashboard, PostgreSQL, and optional Syslog, SNMP trap, and TFTP collectors. The GitHub Actions release job publishes the tested image to GHCR.
- **Network Map cable status**: Up links show animated green dots and down links show a red ×. Recent stored uplink readings supply initial status for mapped OLT ports without a Syslog event. The map sends no additional OLT polls.
- **Network Map equipment and sites**: Added an Other device with editable WAN and LAN ports and a searchable site picker that can create and retain empty sites.
- **Network Map**: Map GPON and EPON OLTs, switches, routers, ONTs, and ISP handoffs across sites. Connect named ports, record VLAN tagging, highlight an ISP or VLAN, and see management reachability and the latest successful ONT inventory counts. Approved mapped Syslog port events update the corresponding cable without additional OLT polling. Encrypted system backups include the map configuration.
- **App-Wide Trigger Validation & Live Password Feedback**: Added `POST /api/auth/verify_password` in `api.py` for live administrator password validation on blur in `UsersView.tsx`, live passphrase/password match hints in `UsersView.tsx` and `SettingsModal.tsx`, and clickable trigger validation with inline `StatusMessage` guidance across `UsersView.tsx`, `SettingsModal.tsx`, `OntLookupView.tsx`, `UplinkTrafficView.tsx`, `AlertsView.tsx`, `OltConnectView.tsx`, `TftpBackupsView.tsx`, and `PingMonitorView.tsx`.
- **Header Notification Unread Badge**: Added live polling and per-user unread tracking to the header notification bell (`AppLayout.tsx`, `NotificationsModal.tsx`), displaying an unread count badge and highlighting newly arrived items when opened.
- **View ONUs Per-Column Sorting & Filtering**: Added clickable sort arrows (`↑` / `↓`) and per-heading filter controls across all 9 columns (`PON`, `ONU ID`, `Status`, `Serial No`, `Name / Model`, `Rx Power`, `Tx Power`, `Distance`, `State`) in `OnuModal.tsx` (e.g., sorting `Distance` from `0 m` to max meters).
- **50 MB System Log Size Cap**: Added `trim_log_file_if_needed()`, `trim_all_logs_in_dir()`, and `pipe_process_output_to_log()` in `noc_config.py` and wired them into `launcher.pyw` and `api.py` so `API_and_Dashboard.log` and other runtime `.log` files never exceed 50 MB (retaining the newest 25 MB on a clean line boundary).

### Changed
- **Software Architecture Documentation & PDF**: Updated `software_architecture.md`, `software_architecture.html`, and generated `SmartNOC_Software_Architecture_v0.6.2.pdf` to reflect the 50 MB log cap, `/api/auth/verify_password`, `ping_status` restore sync, unread notification badge, sortable/filterable ONU modal, Poll Sessions error reporting, TFTP sticky actions, and app-wide trigger validation.
- **OLT Connect Actions Layout**: Organized `Get ONU Info`, `View ONUs`, `Poll Config`, and `Uplink` into an aligned 2x2 action grid with matching icons and separated admin Edit/Delete buttons in `OltConnectView.tsx`.

### Fixed
- **Network Map cables and removal**: Parallel cables have separate paths and selection targets. Administrators can remove a connected device and review its affected links before saving the map.
- **Network Map OLT ports**: Marked the map Beta and populated physical ports from V1600G1 and V1600G1B model layouts. Added editable port roles and Syslog aliases, and preserved links and VLAN assignments when adding ports or reassigning an existing cable.
- **Partial ONT serial lookup**: Discover distinct full serial and OLT matches before loading the selected ONT's optical history. Filter by OLT and open its configured management URL from Ping Monitor.
- **Ping Targets Backup & Restore Sync**: Updated `restore_full_backup()` and `resume_ping_targets()` in `api.py` to seed/sync `ping_status` from restored `ping_targets` (`enabled=1`), remove stale `ping_status` rows, and immediately call `resume_ping_targets()` after `backup_restore()` so restored ping targets appear and resume monitoring on new devices. Updated `UsersView.tsx` to list the included tables in the backup panel and download confirmation.
- **TFTP Backup Table Layout & Download Reliability**: Combined `Filename` and `Stored As` into a width-capped, truncated **File / Archive** column and pinned the **Actions** (`DL` / `Del`) column sticky on the right in `TftpBackupsView.tsx` so buttons stay visible without swiping right. Replaced the raw `<a href>` download link with an in-app `fetch` download handler showing inline errors, and added a `BACKUP_DIR` / `tftp_config.backup_dir` fallback in `tftp_download()` (`api.py`).
- **System Encrypted Backup Download UX & Serialization**: Added passphrase requirement hints (`12+` chars), disabled styling, loading feedback, and DOM-attached anchor download in `UsersView.tsx`. Added `default=str` JSON serialization, `information_schema.tables` existence checks in `build_full_backup()`, and `X-Forwarded-Proto: https` support in `_backup_request()` (`api.py`).
- **Poll Sessions History Error Reporting**: Fixed field mismatches in `OltConnectView.tsx` (`status`, `duration_s`, computed `offline`, and `error` details) and updated `olt_connector.py` so failed or empty OLT polls record `last_status = 'failed'` and display `FAILED` with the error message instead of `0 / 0 / OK`.
- **Dashboard Light Mode Hero Banner Contrast**: Updated the System & Application Status Overview hero card and doughnut borders in `HealthDashboardView.tsx` and `index.css` so light mode uses high-contrast light gradients instead of dark slate gradients.

---

## v0.6.2 - ONT Lookup History, VLAN Lookup & Bug Fixes

### Added
- Added a dashboard notification bell for dispatched and in-app network alerts, failed sign-ins, and password changes. Account activity is scoped to the signed-in user or available across accounts to administrators.
- Added one-click replay for the last 10 distinct ONT searches across serial, PPPoE/phone, and OLT VLAN modes. History persists per account in the browser and can be cleared from ONT Lookup.
- Added an administrator Syslog sender approval inbox and pending count. New events and alerts require an approved source and hostname pair.
- Added opt-in Waitress hosting behind a same-host HTTPS reverse proxy, secure cookies and origin checks, and a configurable private collector interface.
- **Database-First PPPoE / Landline ONT Lookup (`POST /api/onu/pppoe_lookup`)**:
  - Search ONTs by `{ppoe_username}` or a numeric service number.
  - Queries strictly against the PostgreSQL `onu_configs` table with `LATERAL JOIN` to latest `onu_data` optical readings — zero live OLT CLI queries during search.
  - Added "By PPPoE / Phone" search mode in `OntLookupView.tsx` with detailed results table (Subscriber/PPPoE, Description, WAN VLAN, Optical Rx, Distance, OLT, PON/ONU, Serial, Profiles) and instant KPI cards.
- **Manual "Poll Config" Button in Registered OLTs**:
  - Added a dedicated "Poll Config" button next to "View ONUs" in `OltConnectView.tsx` and quick trigger in `OntLookupView.tsx`.
  - Connects to OLT via SSH/Telnet, iterates all configured PON ports, issues `show running-config onu <N>`, parses PPPoE credentials, WAN VLAN, profiles, description, and stores them into `onu_configs`.
  - Added backend route `POST /api/onu/poll_config` (and `POST /api/olt/poll_config`).
- **Automated Poll Scheduler "config" Poll Type**:
  - Added `config` (Running Config) option in the Automated Poll Scheduler dropdown in `OltConnectView.tsx`.
  - Defaults to daily (1440 min) background polling of running configurations.
  - Extended `run_olt_job()` in `api.py` to trigger `poll_onu_running_configs()` for scheduled config jobs.
- **`onu_configs` Database Table**:
  - Schema defined in `init_postgres.sql` and auto-created idempotently on startup via `init_onu_configs_table()` in `olt_connector.py`.
  - Stores `olt_id`, `onu_id`, `pon_port`, `serial_number`, `description`, `pppoe_id`, `landline`, `wan_vlan`, `line_profile`, `srv_profile`, `raw_config`, and `polled_at` with composite indexes.
- **ONT Lookup via OLT VLAN**:
  - Added OLT VLAN search mode in **ONT Lookup** tab (`OntLookupView.tsx`).
  - Implemented `lookup_onu_by_vlan` in `olt_connector.py` to query OLT MAC address table by VLAN ID (`show mac address-table vlan <vlan>`), parse connected GPON ports, and correlate learned MAC addresses with ONU inventory and optical levels.
  - Added `POST /api/onu/vlan_lookup` backend endpoint in `api.py`.
- **OLT Historical Poll Snapshot Picker in View ONUs Modal**:
  - Added Poll Date and Poll Time dropdown selectors in `OnuModal.tsx`.
  - Enables viewing any past historical poll snapshot for an OLT via `/api/olt/poll_dates` and `/api/olt/poll_times`.

### Changed
- Syslog stores events only when they match an enabled Syslog alert rule. Background retention preserves the configured age limit and trims the oldest live data from 200 MB to 100 MB. A read-only preview shows the first cleanup's estimated impact.
- **Deprecated and Retired Legacy UI Fallback**: The application now exclusively delivers the modern React 19 Single-Page Application (`frontend/dist/`). Cleaned up routing in `api.py` so `/` and `/login` serve the React SPA directly without dual-mode fallback logic, rendering a friendly administrator guidance page if assets are ever missing.
- **Top Bar & Settings Simplification**: Removed the `⏮ Legacy UI` switcher button from `AppLayout.tsx` and the legacy dashboard switcher block from `SettingsModal.tsx`.
- **Packaging Simplification**: Removed `dashboard.html` and `login.html` from `setup.py` copy list, relying purely on `frontend/dist/`.

### Removed
- **Legacy UI Static Files**: Permanently removed `dashboard.html` (~338 KB), `legacy_dashboard_js.js` (~222 KB), and `login.html` (~12 KB).
- **Legacy Route Flags**: Retired `/?legacy=1` URL query parameter handling and obsolete `render_versioned_html` helper in `api.py`.

### Fixed
- Corrected version rendering in the dashboard and login screen and removed subscriber identifiers from ONT Lookup examples.
- Fixed self-service password updates and made the form available in Settings to all signed-in users. Password or role changes invalidate older sessions.
- Restricted backup operations to reauthenticated administrators, encrypted new exports with a separate passphrase, and preserved OLT IDs and job references on restore.
- Preserved installed runtime settings when applying a Windows installer upgrade. Existing Syslog approvals and OLT configuration carry over.
- Replaced pure white light-mode panels with muted surfaces and improved text and status contrast. Syslog retention now deletes expired records in batches instead of clearing the table when it crosses a size threshold.
- Report PostgreSQL availability independently in the launcher and return HTTP 503 when the login database query fails. Suppress watchdog restarts while PostgreSQL is unavailable.
- Reconnect Syslog and SNMP database writers with backoff, cap their pending queues, and report discarded writes. Preserve existing Syslog device authorization when initializing the database.
- **PPPoE WAN VLAN Overwrite Fix**: In `olt_connector.py` `_parse_running_config()`, WAN parameters are now grouped by index (`wan_adv index <N>`), mapping the WAN VLAN to the specific index configuring PPPoE/Internet (e.g. VLAN 148), avoiding overwrite by later VoIP/DHCP services (e.g. VLAN 1831). Rejoined wrapped PPPoE usernames with whitespace collapsed and extracted phone numbers across standard prefixes.
- **Poll Config Timeout & Abort Fix**: In `olt_connector.py`, overhauled `poll_onu_running_configs` CLI execution to read prompt responses immediately in 50ms intervals instead of waiting static 2.0s sleeps per command, cutting polling time from ~4 minutes to ~15-25 seconds. Extended frontend request timeout to 300s in `api.ts` and improved abort error messaging.
- **Scheduler "config" Validation Fix**: Updated job creation and update routes in `api.py` (`save_olt_job`, `update_olt_job`) to accept `'config'` alongside `'full'`, `'uplink'`, and `'onu'`. Added `24 hrs (Daily)` (`1440` min) option to scheduler interval dropdown in `OltConnectView.tsx`.
- **Poll Config UI State & Real-Time Progress**: Separated `configPollingId` in `OltConnectView.tsx` so the spinner renders specifically on the Poll Config button, and added live stage progress polling (`/api/olt/poll_progress`) in both `OltConnectView.tsx` and `OntLookupView.tsx`.
- **Syslog Event Endless Scroll (Bug 1)**: Set default event limit to 10 events per page in `SyslogView.tsx` with page size selector dropdown (10, 25, 50) and page navigation controls.
- **TFTP Backups Stats Cards (Bug 2)**: Added `total_files` and `ok_files` keys to `/api/tftp/stats` response in `api.py` and updated `TftpBackupsView.tsx` fallback accessors so "Files Received", "Successful", and "Total Size" render correctly.
- **Full GPON Serial Number Display (Bug 4)**: Added dedicated GPON Serial Number summary metric card and table column in `OntLookupView.tsx` so the full serial number is always rendered.
- **VLAN ONU Lookup — VSOL 4-Char MAC Format Not Matched (Bug 5)**:
  - Root cause: VSOL/BSNL OLTs output MAC addresses in 4-char group format (`14a7:2b41:38fb`) but the parser regex only matched standard 2-char groups (`34:e6:ad:12:34:56`), causing zero results for valid GPON VLANs.
  - Root cause 2: When the OLT port column is bare `GPON` (no `0/slot:onu_id` locator), the existing regex produced no ONU match even if the MAC parsed correctly.
  - Root cause 3: Stale `key` loop variable in DB lookup caused `mac_mappings` to be checked with the wrong key.
  - **Fix**: Rewrote `lookup_onu_by_vlan` in `olt_connector.py` with three layered parse strategies:
    1. Standard 2-char MAC + full `slot/port:onu_id` locator — exact DB lookup (unchanged for other OLTs).
    2. VSOL 4-char MAC + bare `GPON` port — MAC→serial hex-overlap correlation via new `_match_serial_by_mac` helper.
    3. Standard 2-char MAC + bare `GPON` port — same correlation.
  - Added `_match_serial_by_mac(olt_ip, raw_mac, min_overlap=5)` helper: finds the `onu_data` serial whose hex representation shares a ≥5-char contiguous run with the learned MAC (VSOL GPON serial numbers embed the device MAC-derived identifier).
  - Added uplink GE/Ethernet interface filtering so VLAN search skips non-ONU entries.
  - Changed CLI command priority to try `show mac address-table vlan <N>` (spaced, VSOL native) before the hyphenated variant.
  - Fixed stale `key` variable: replaced `if key in mac_mappings` with `mac_mappings.get((pon_port, onu_id), '')`.
  - Added `/api/onu/vlan_lookup` to `isLongRunning` URL list in `api.ts` so OLT SSH + DB scan operations use the 180s timeout.
  - Added **Learned MAC** column to the VLAN results table in `OntLookupView.tsx` (violet, monospace), surfacing the OLT-learned MAC that was used to correlate to the GPON serial.

---

## v0.6.1 - Real-Time Live ONT Status, Ping Reliability & Alert Label Enhancements
**Release date:** 2026-09-07

### Added
- **Real-Time Live ONT Status & Hardware Diagnostic Inspector**:
  - Direct on-demand OLT query for individual ONUs right from the **ONT Lookup** tab (`POST /api/onu/live_status`).
  - Implemented `fetch_single_onu_live` in `olt_connector.py` to selectively interrogate OLT hardware (Telnet/SSH) for a targeted ONU rather than running a full, slow OLT-wide poll.
  - Queries real-time operational status (Online, Offline, Dying Gasp), optical power (Rx/Tx dBm), distance (meters/km), uptime/online duration, and firmware/software version.
  - Interactive **"Get Live Status"** button and rich live diagnostic summary panel in `OntLookupView.tsx` with animated polling states, live status pill badges, and real-time injection of current readings into historical result rows.
  - Extended frontend `isLongRunning` timeout to 180 seconds for `/api/onu/live_status` in `api.ts`, preventing premature `signal is aborted without reason` DOMException errors on high-latency or slow OLT CLI prompts.
- **Label + IP in offline/unreachable ping alerts**: Unreachable/offline alerts now include the target's label alongside its IP across Email, Telegram, and Discord. Payloads show `<label> (<ip>)` when a label exists, or fall back to the bare `ip` when the label is empty/missing (`process_ping_alert` / `build_alert_payloads` in `alert_engine.py`).
- **Consistent "Target Name / IP" labels in Discord embeds**: Ping alert Discord embeds now display a dedicated `Target Name / IP` field, and Telegram's `Host` line includes the IP alongside the label.

### Fixed
- **Ping Monitor false `offline` on reachable hosts**: Raised the ICMP ping timeout from 2s to 5s (`-w 2000` → `-w 5000`, subprocess timeout 5 → 8) so slow remote sites over the internet are not incorrectly marked offline while their services remain up.
- **TCP reachability fallback for ICMP-blocked targets**: When ICMP ping times out or is blocked, the monitor now probes common TCP ports (80, 443, 22, 8080) and treats a successful connection as reachable, preventing false `offline` states for hosts that respond to TCP but drop/deprioritize ICMP.
- **Flap-dampening recovery lockout**: Reduced the consecutive-success requirement for transitioning back to `online` from 2 to 1, so a flaky link that only occasionally replies is no longer permanently latched `offline`.
- **Client timeout on live OLT lookups**: Added `/api/onu/live_status` to `isLongRunning` list in `api.ts` to ensure 180s timeout window for SSH/Telnet hardware handshakes.
- **OLT Profile SSH & Telnet port editing in modern UI**: Restored the missing SSH Port and Telnet Port input fields in the OLT Connection Profiles form (`OltConnectView.tsx`). Users can now view and update custom SSH and Telnet ports when adding or editing profiles, and see configured ports at a glance in the Registered OLTs table.

---

## v0.6.0 - React 19 Frontend Suite, Studio Theme Engine, Pure PostgreSQL Telemetry & Production Stabilization
**Release date:** 2026-08-31 (Updated: 2026-09-01)

### Added
- **Modern React 19 + TypeScript + Watermelon UI Frontend (`frontend/`)**:
  - Full rewrite into a high-performance modern React 19 Single Page Application with TypeScript 5, Tailwind CSS 3.4, Lucide React icons, and Chart.js 4 (`react-chartjs-2`).
  - **Watermelon UI Design System ([ui.watermelon.sh](https://ui.watermelon.sh))**:
    - Cyber-dark studio palette (`#030712` / `slate-950`), translucent glassmorphism cards (`slate-900/80`), subtle slate borders (`#1e293b`), and glowing status accents (cyan `#00e5ff`, emerald `#10b981`, amber `#f59e0b`, rose `#f43f5e`).
    - Dynamic studio sidebar with route status pills, animated brand logo, user role badges (`ADMIN` / `READ-ONLY`), and direct session management.
    - Top studio navigation bar with live breadcrumbs, dark/light mode toggle, headless power controls, and a quick `⏮ Legacy UI` switcher (`/?legacy=1`).
- **Comprehensive Light & Dark Theme Engine**:
  - Class-based theme toggle applied at the root HTML element with persistent `localStorage` preference.
  - Complete `.light` CSS selector overrides across all navigation elements, modals, KPI metric cards, data tables, filter inputs, status badges, and chart legends for high-contrast visibility.
- **Enhanced ONU Modal & Live Telemetry Inspector (View ONUs)**:
  - **Summary Statistics Cards**: Dynamic KPI header calculating Total ONUs, Online count & online percentage, Offline count, Dying Gasp power outage count, Average & Minimum Rx Power (dBm), and Max Fiber Span distance.
  - **Dynamic PON Port Selector**: Automatic port discovery and count aggregation (e.g. `GPON 0/1 (14 ONUs)`, `GPON 0/2 (8 ONUs)`).
  - **Multi-Level Filtering**: Search filter by serial number, model, name, or ONU ID alongside Status dropdown filtering (`Online Only`, `Offline Only`, `Dying Gasp`).
  - **Direct CSV Export**: 1-click export of current filtered ONU snapshot data to formatted CSV.
- **Uplink Traffic Interface Telemetry & Bandwidth Curve Visualizer**:
  - **Multi-Interface Graphing**: Real-time and historical bandwidth curves with solid IN (Mbps) and dashed OUT (Mbps) series for all configured interfaces when "All Saved Ports" is selected.
  - **Live Peak & Low Metrics**: Real-time calculation of Peak IN, Peak OUT, Low IN, and Low OUT bandwidth metrics across aggregated timeframes (Last 5, Last 20, 24h, 7 Days, 30 Days).
  - **On-Demand Live Uplink Poll Trigger**: Dedicated "Poll Uplink Now" action to execute immediate hardware queries from the Uplink view.
- **Syslog Device Authorization & Real-Time Status Engine**:
  - Real-time device status calculation aligned with backend-authoritative status (`Receiving` for active streams, `Standby`, `Offline`).
  - Enforced syslog ingestion filtering and admin authorization controls (**Accept**, **Deny**, **Delete**, and inline **Rename**).
- **Precision MB & Kbps Telemetry on Health Dashboard**:
  - 5-way breakdown doughnut chart displaying exact Megabyte (MB) values for PostgreSQL Database, TFTP Backups, Data directory, Logs, and Free Disk Space.
  - 3-way breakdown doughnut chart in exact Megabytes (MB) for Smart NOC App RSS, Other Processes, and Free System Memory.
  - Network throughput explicitly measured and visualized in Kilobits per second (Kbps).
- **OLT Automatic Poll Scheduler Inline Editing**:
  - Added `@app.route('/api/olt/jobs/update')` endpoint supporting inline modification of poll type, schedule mode, start time, and interval.

### Changed & Fixed
- **OLT Long-Running Polling Timeout & Abort Controller Fix**:
  - Increased API client timeout from 12s to 180s (3 minutes) for all long-running SSH/Telnet polling operations (`/api/olt/poll_onu`, `/api/olt/poll_uplink`, `/api/olt/poll`, `/api/olt/test_connection`, `/api/olt/discover`, `/api/olt/raw_output`), backup archives, and service restarts.
  - Implemented proper `AbortSignal` chaining to prevent premature `"Request failed: signal is aborted without reason"` errors.
- **Syslog Receiving Status Parity**:
  - Resolved status mismatch where timezone offsets on raw timestamps caused active receiving devices to display as "Offline". Status is now derived directly from backend registration (`status === 'receiving' || status === 'online'`).
- **Uplink Traffic Chart Data Binding & Canvas Lifecycle**:
  - Fixed Chart.js dataset mapping to properly bind `in_mbps` / `out_mbps` / `in_bps` / `out_bps` API response fields.
  - Implemented reactive `useMemo` hooks and unique chart instance keys (`chartKey`) to ensure flawless canvas re-rendering across OLT, Port, and Range selector changes without context collisions.
- **Session Cookie & CORS Cross-Compatibility**:
  - Configured `SESSION_COOKIE_SECURE = False` and `SESSION_COOKIE_SAMESITE = 'Lax'` with explicit CORS origin headers so session authentication works seamlessly across both HTTP (port 5000 / Vite port 3000) and HTTPS (port 5443).
- **Pure PostgreSQL Storage Engine**:
  - Standardized all modules (SNMP Traps, Syslog, TFTP, Ping Monitor, OLT/ONU Telemetry, Auth, and Alerts) on PostgreSQL backend.
- **Legacy & Modern UI Dual Support**:
  - Classic single-file dashboard (`dashboard.html`) remains 100% functional and directly accessible via `/?legacy=1`.
- **Codebase Clean-Up**:
  - Removed all obsolete Vue components, Vue router/stores, and temporary test fixtures while maintaining clean zero-warning builds.

---

## v0.5.6.6 - React 19 + TypeScript + Watermelon UI Frontend Redesign, Syslog Access Control & Precision Health Telemetry

### Added
- **Modern React 19 + TypeScript + Tailwind CSS Single-Page Application (`frontend/`)**:
  - Re-architected frontend into a high-performance modern React 19 SPA with TypeScript, Tailwind CSS 3.4, Lucide icons, and Chart.js 4 (`react-chartjs-2`).
  - **Watermelon UI Design System ([ui.watermelon.sh](https://ui.watermelon.sh))**:
    - Cyber-dark studio palette (`#030712` / `slate-950`), translucent cards with subtle borders (`#1e293b` / `slate-800`), glassmorphism backdrop blur, and glowing neon accents (cyan `#00e5ff`, emerald `#10b981`, amber `#f59e0b`, rose `#f43f5e`).
    - Collapsible studio sidebar with route status pills, animated brand logo, user role badges (`ADMIN` / `READ-ONLY`), and direct session management.
    - Top studio navigation bar with live breadcrumbs, dark/light mode toggle, headless power controls, and a quick `⏮ Legacy UI` switcher (`/?legacy=1`).
- **Syslog Device Authorization & Real-Time Status Engine**:
  - **Device Status Calculation**: Real-time status based on last received timestamp (<60s Receiving, 1–5m Standby, >5m Offline).
  - **Access Control & Ingestion Enforcing**: New syslog devices default to pending authorization. Admin actions to **Accept**, **Deny**, **Delete**, and inline **Rename** devices.
  - Filter dropdowns dynamically filter only authorized devices to prevent unauthorized log flooding.
- **Precision MB & Kbps Telemetry on Health Dashboard**:
  - **Storage & Database Distribution**: 5-way breakdown doughnut chart displaying exact Megabyte (MB) values for PostgreSQL Database, TFTP Backups, Data directory, Logs, and Free Disk Space.
  - **System Memory Allocation**: 3-way breakdown doughnut chart in exact Megabytes (MB) for Smart NOC App RSS, Other Processes, and Free System Memory.
  - **Network Throughput**: Explicitly measured and visualized in Kilobits per second (Kbps) across all charts and stat cards.
- **OLT Automatic Poll Scheduler Inline Editing**:
  - Added `@app.route('/api/olt/jobs/update')` endpoint supporting inline modification of poll type, schedule mode, start time, and interval without recreating jobs.
- **Self-Healing SSL/TLS Validation**:
  - Enhanced `gen_cert.py` to validate certificate and private key consistency on startup, self-healing broken certificate chains automatically.

### Changed
- **Zero Backend Breaking Changes**: Preserved 100% of existing REST APIs, session cookies, database schemas, and background daemons.
- **Instant Legacy UI Switcher**: Classic single-file dashboard (`dashboard.html`) remains accessible anytime via `/?legacy=1` or top bar `⏮ Legacy UI` button.


---

## v0.5.6.4 - System Health Dashboard, 24x7 Power Controls, Discord Alerts & App Rebranding
**Release date:** 2026-06-22

### Added
- **Application Rebranding to Smart NOC**:
  - Rebranded the platform from **SimpleNOC / SNOC** to **Smart NOC** across all UI headers, logo assets, login templates, daemons, service wrappers, and documentation.
- **System Health & Diagnostics Dashboard**:
  - Introduced a primary **Dashboard** tab with a continuous diagnostic engine analyzing database connectivity, process liveness, port changes, memory thresholds, and continuous uptime milestones.
  - Added an automated "Does it need a restart?" verdict banner with actionable 1-click targeted recovery prompts.
  - 5 Real-Time KPI stat cards: App vs System CPU %, Smart NOC Process RSS vs System RAM Total, Free Disk Space vs App Storage breakdown, Live Network I/O throughput (RX/TX KB/s), and 24/7 continuous uptime counter with active PID and threads.
  - 4 Interactive Chart.js graphs & pie charts: CPU & RAM historical trend line chart, system RAM allocation doughnut chart, application storage distribution doughnut chart, and real-time network throughput line chart.
  - Background Services Status Matrix monitoring API, SNMP, Syslog, TFTP, and PostgreSQL processes with real-time status badges, PIDs, memory usage, CPU load, uptime, heartbeats, and per-service restart triggers.
- **In-App Power Controls (Restart & Shutdown)**:
  - Added `POST /api/system/restart`, `POST /api/system/shutdown`, and `POST /api/system/service_action` endpoints.
  - Added in-app **Restart Smart NOC** and **Shutdown Smart NOC** controls in both the Dashboard hero banner and Settings modal for headless 24/7 server management without terminal access.
  - Integrated a 6-second auto-reconnection countdown banner with health polling during application restarts.
- **Visual Alert Status Indicators (Color-Coded for Easy Understanding)**:
  - When alerts are dispatched across Discord, Telegram, Email, and other notification apps, incidents are instantly color-coded for fast recognition:
    - 🔴 **Red Indication**: Sent for **DOWN / OFFLINE / CRITICAL** states (loss of signal, unreachable targets, host down, link down, uplink down, PON port down) with red status dots, red badges, and `#dc3545` color-coded Discord sidebar embeds.
    - 🟢 **Green Indication**: Sent for **UP / ONLINE / RESTORED** states (service recovery, host reachable, link restored, ping restored, PON port up) with green status dots, green badges, and `#28a745` color-coded Discord sidebar embeds.
    - 🟡 **Yellow Indication**: Sent for **WARNING / DEGRADED** states (high latency, config changes, user logins/logouts).
- **Discord Rich Embeds**: Discord webhook notifications render structured embeds with color-coded sidebars (Red for DOWN, Green for UP), formatted field tables, and timestamp footers.
- **Multipart HTML Email Alerts**: Email alerts deliver responsive HTML templates with prominent color-coded status badges (Red for DOWN, Green for UP), structured details tables, and message highlight boxes alongside plain-text fallbacks.
- **Telegram HTML Formatting**: Telegram notifications send formatted bold headers with unicode visual status dots (🔴 for DOWN, 🟢 for UP).
- **Discord Integration**: Added Discord webhooks as a notification channel for Alert Rules. Users can broadcast syslog and ping monitor alerts to Email, Telegram, and Discord simultaneously.
- **Syslog Device Registration**: Added allow, deny, and delete actions for registered Syslog devices. Unregistered or denied devices will have their syslog messages ignored to prevent log flooding.

### Changed & Fixed
- **Whole-Word Regex Status Detection & Tag Stripping**:
  - Replaced naive substring checking in `alert_engine.py` with regex word boundaries (`\bup\b`, `\bdown\b`).
  - Added automated stripping of compound tags (`Updown`, `Up/Down`, `PORT_UPDOWN`) prior to status analysis, eliminating false-positive RED DOWN indicators on PON port UP syslog messages.
- **Direct Multi-Channel Alert Dispatch**:
  - Removed user assignment and binding lookup constraints from the alert engine (`alert_engine.py`). All triggered syslog events and ping state changes are now delivered directly to configured notification channels (**Discord**, **Email**, and **Telegram**) according to rule configuration.
  - Eliminated duplicate function declarations and runtime resolution dependencies that previously hindered notification dispatch.
  - Enhanced error handling in `syslog_server.py` to explicitly log alert evaluation exceptions to the console (`[SYSLOG ALERT ERROR]`) rather than silently suppressing errors.
  - Replaced Windows-unsupported unicode arrow characters with ASCII indicators (`->`) to eliminate `cp1252` charmap encoding crashes during console logging.
- **Admin Tab Visibility Guarantee**: Admin accounts now always retain full, permanent access to all 11 product tabs (`dashboard`, `syslog`, `snmp`, `tftp`, `ping`, `alerts`, `olt`, `uplink`, `logs`, `ont`, `users`) regardless of global user restrictions in Settings.
- **Tab Visibility Resilience**: Fixed tab persistence and panel switching to prevent active dashboard views from being hidden on initialization.
- **Centralized Version Alignment**: Synchronized all scripts, batch files, SQL initializers, and documentation to version `v0.5.6.4`.

---

## v0.5.6.3 - Self-Healing & UI Resilience
**Release date:** 2026-05-16

### Added
- **Auto-Restart System**: The Launcher now monitors API responsiveness. If the API hangs for more than 30 seconds, it is automatically restarted to ensure maximum uptime.
- **Service Heartbeats**: All background services now log a "Healthy" heartbeat every 5 minutes for easier troubleshooting and uptime tracking.
- **Log Analysis Utility**: Added `check_downtime.py` to allow administrators to audit logs for historical gaps and service interruptions.

### Changed
- **Dashboard Fault Tolerance**: Implemented a 10-second timeout on all API calls in the dashboard.
- **Resilient UI Loading**: Dashboard components now load independently. A slow query in one module (e.g. Syslog) will no longer prevent other modules (Traps, Ping, etc.) from updating.
- **Optimized Monitoring**: Increased launcher polling interval to 5 seconds to reduce background overhead.

### Fixed
- **Trap Receiver Stability**: Fixed a missing import in the SNMP Trap Receiver that caused service crashes upon receiving certain Vsol trap types.

---

## v0.5.6.2 - Reliability & Performance Hotfix
**Release date:** 2026-05-12

### Added
- **Database Indexing**: Implemented high-performance indexes on `timestamp` columns for `syslog`, `traps`, `events`, and `alert_log` tables to accelerate dashboard queries and background cleanup tasks.

### Changed
- **Threaded API Server**: Enabled multi-threading in the Flask/Werkzeug backend to prevent slow database operations or long-running requests from blocking the dashboard UI.
- **Improved Retention Stability**: Optimized the hourly retention worker to utilize new indexes, reducing table locking time and preventing dashboard hangs on high-volume systems.

### Fixed
- **SQL Syntax Error**: Resolved a PostgreSQL compatibility issue in the Syslog severity report (`GROUP BY` clause fix).

---

## v0.5.6.1 - Backup System Optimization & Stability
**Release date:** 2026-05-08

### Changed
- **Optimized Backup System**: Redesigned the backup engine to focus on operational configuration (settings, profiles, alert rules, users, ping targets).
- **Historical Data Exclusion**: High-volume historical data (syslog, traps, ping results) is now excluded from full backups to prevent memory-related application crashes and ensure stability.
- **Improved UI Clarity**: Updated the dashboard's Backup & Restore section with clearer descriptions regarding what is included in the backup snapshots.
- **Code Cleanup**: Removed redundant frontend backup/restore functions and unified the workflow for better reliability.

### Fixed
- Added missing `telegram_config` to the configuration backup set.
- Resolved application crashes during backup generation for systems with large event histories.

---

## v0.5.6.0 - Version Centralization, Ping Website Launch, OLT Profile Editing
**Release date:** 2026-04-28

### Added
- Website URL field for Ping Monitor targets.
- Launch button in Ping Monitor to open the configured website in a new browser tab.
- Edit action for existing OLT profiles so passwords, ports, and connection settings can be updated without recreating the profile.

### Changed
- Centralized the application version into a shared `APP_VERSION` setting used by `api.py`, `launcher.pyw`, `setup.py`, and the served dashboard/login pages.
- Backup metadata version now follows the centralized app version automatically.
- Dashboard and login HTML version labels are now injected by the API at render time.

### Fixed
- OLT profile updates now preserve the existing stored password and enable password if those fields are left blank during edit.

---

## v0.5.5.3 - Pure PostgreSQL & Storage Optimization
**Release date:** 2026-04-14

### Added
- Enforcement of a 150MB storage limit for Syslog via automatic PostgreSQL table truncation.

### Changed
- **Complete removal of SQLite**: The application now runs exclusively on PostgreSQL, removing all legacy fallback logic and `.db` file dependencies.
- Updated all backend services (`syslog_server`, `trap_receiver`, `tftp_server`, `alert_engine`, `olt_connector`) to use PostgreSQL-native SQL syntax and connection handling.

---

## v0.5.5.2 - User Access, Alerting, Settings, Logs/ONT

### Added
- User creation and editing from the **Users** tab.
- Role selection during user creation: **Admin** or **Read-only**.
- Per-user visible tab selection.
- Global tab enable/disable controls under **Settings > Admin Users**.
- **Logs** tab for viewing local service logs.
- **ONT** lookup tab for serial-based ONT history review.
- **Telegram** alert configuration and testing.
- Alert rule source type support for both **Syslog** and **Ping Monitor Offline** events.
- Alert rule support for **exclude hosts / IPs**.
- Ping monitor offline alert delivery when a monitored IP transitions to `offline`.
- Session timeout control in Settings.

### Changed
- Effective tab access now respects both globally enabled tabs and per-user assigned tabs.
- Users tab now correctly shows admin-only panels such as **Add New User**.
- Read-only users now see the Ping Monitor in view-only mode and cannot add, rename, or remove shared ping targets.
- Read-only users now see only the **Session timeout** section in Settings.
- Launcher and dashboard metadata aligned to `v0.5.5.2`.

### Fixed
- Fixed missing **Add New User** panel caused by incorrect Users tab element targeting in the dashboard.
- Fixed read-only users being able to modify ping targets shared across all users.
- Fixed inconsistent `v0.5.5.1` strings still present in some runtime UI and tooling surfaces.

### Upcoming
- Android app to display ONT details.
- Limit users to specific OLT profiles so they cannot view ONU information from other OLTs.

---

## v0.5.5.1 - UI / Appearance
**Pre-release:** 2026-04-04

### Added
- Settings modal for retention visibility and management.
- Stronger light/dark theme handling.
- Better dashboard refresh behavior for active tabs.

### Fixed / Improved
- TFTP startup crash caused by indentation issues.
- Settings retrieval/API behavior cleanup.
- Contrast, readability, and chart text improvements.

---

## v0.5.5 - OLT, ONU, Syslog, and TFTP Expansion
**Released:** 2026-03-25 to 2026-03-28

### Major Work
- OLT Connect profile management.
- SSH/Telnet OLT polling.
- ONU inventory/history collection.
- Uplink traffic monitoring.
- Syslog state tracking and event views.
- TFTP backup receiver and dashboard inventory.
- MAC-to-OLT mapping for NAT/multi-OLT scenarios.
- Alert template support.

---

## v0.5.4 - TFTP Server and Dashboard Improvements
**Released:** 2026-03-23

### Major Work
- TFTP receive service.
- Backup inventory UI.
- Download/delete actions.
- Storage configuration support.
- Ping Monitor redesign.

---

## v0.5.3 - Draggable Tabs and Backup/Restore
**Released:** 2026-03-22

### Major Work
- Draggable dashboard tabs.
- Persistent tab order.
- Backup and restore workflow.
- Windows task cleanup improvements.

---

## v0.5.2.1 - Remote Access Fix
**Released:** 2026-03-22

### Fixed
- Dashboard API URL now uses `window.location.host` dynamically.
