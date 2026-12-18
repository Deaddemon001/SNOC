# Graph Report - SNOC  (2026-12-11)

## Corpus Check
- 52 files · ~87,299 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 10 file(s) not represented in the graph (top: .bat 8, (none) 1, .pyw 1)

## Summary
- 869 nodes · 2146 edges · 53 communities (43 shown, 10 thin omitted)
- Extraction: 98% EXTRACTED · 2% INFERRED · 0% AMBIGUOUS · INFERRED: 53 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `1fc08058`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- App.tsx
- route
- olt_connector.py
- setup.py
- trap_receiver.py
- alert_engine.py
- package.json
- api.py
- add_user
- compilerOptions
- noc_config.py
- HealthDashboardView
- _session_is_current
- api_system_service_action
- apiPost
- Smart NOC v0.6.2
- apiFetch
- poll_onu_config
- update_olt_job
- AppLayout.tsx
- OntLookupView
- onu_pppoe_lookup
- AuthContext.tsx
- useTheme
- OltConnectView
- syslog_server.py
- OnuModal
- Smart NOC - Changelog
- PingMonitorView
- Smart NOC Troubleshooting FAQ
- olt_job_scheduler
- Core Features
- Troubleshooting
- time
- OnuModal.tsx
- Project Documentation Pre-Check & Auto-Update Workflow
- re
- datetime
- backup_restore
- api_health_detailed
- get_discord_config
- api_security_settings
- api_storage_stats
- test_email
- api_port_settings
- get_olt_poll_progress_route
- heartbeat_worker
- Workspace Rules & Policy
- Install and Run
- _run_http
- validate_browser_origin

## God Nodes (most connected - your core abstractions)
1. `login_required()` - 103 edges
2. `query_db()` - 92 edges
3. `apiPost()` - 66 edges
4. `execute_db()` - 62 edges
5. `apiFetch()` - 52 edges
6. `Smart NOC v0.6.2` - 27 edges
7. `react` - 26 edges
8. `useAuth()` - 23 edges
9. `usePolling()` - 21 edges
10. `OltConnectView()` - 21 edges

## Surprising Connections (you probably didn't know these)
- `Added` --references--> `alert_log()`  [INFERRED]
  CHANGELOG.md → api.py
- `Current v0.6.2 Highlights` --references--> `fetch_single_onu_live()`  [INFERRED]
  README.md → olt_connector.py
- `OLT and ONU Operations` --references--> `olt_job_scheduler()`  [INFERRED]
  README.md → api.py
- `Fixed` --references--> `update_olt_job()`  [INFERRED]
  CHANGELOG.md → api.py
- `Added` --references--> `fetch_single_onu_live()`  [INFERRED]
  CHANGELOG.md → olt_connector.py

## Import Cycles
- None detected.

## Communities (53 total, 10 thin omitted)

### Community 0 - "App.tsx"
Cohesion: 0.19
Nodes (19): ApiFetchOptions, StatusMessage(), StatusMessageProps, Theme, ThemeContext, ThemeContextType, useTheme(), usePolling() (+11 more)

### Community 1 - "route"
Cohesion: 0.07
Nodes (76): get_telegram_config(), init_alert_db(), add_alert_rule(), add_mac_mapping(), add_olt_profile(), alert_stats(), all_events(), all_syslog() (+68 more)

### Community 2 - "olt_connector.py"
Cohesion: 0.06
Nodes (46): run_olt_job(), Added, Changed, Fixed, Removed, v0.6.2 - ONT Lookup History, VLAN Lookup & Bug Fixes, clean_output(), connect_and_run() (+38 more)

### Community 3 - "setup.py"
Cohesion: 0.13
Nodes (28): copy_files(), create_control_bat(), create_install_dir(), create_launcher(), create_logs_dir(), create_shortcuts(), find_nssm(), find_real_python() (+20 more)

### Community 4 - "trap_receiver.py"
Cohesion: 0.11
Nodes (14): db_writer(), heartbeat_worker(), init_db(), offline_checker(), start(), trap_callback(), write_task(), bytes_to_mac() (+6 more)

### Community 5 - "alert_engine.py"
Cohesion: 0.12
Nodes (18): build_alert_email(), build_alert_payloads(), detect_status_indicator(), _discord_request(), generate_html_email(), get_email_config(), get_rules(), process_alert() (+10 more)

### Community 6 - "package.json"
Cohesion: 0.07
Nodes (36): dependencies, chart.js@^4.4.1, clsx@^2.1.1, lucide-react@^0.475.0, react@^18.3.1, react-chartjs-2@^5.3.0, react-dom@^18.3.1, tailwind-merge@^2.6.0 (+28 more)

### Community 7 - "api.py"
Cohesion: 0.09
Nodes (7): get_email_template(), save_email_template(), ensure_mac_mapping_table(), ensure_olt_job_table(), get_template(), save_template(), init_olt_db()

### Community 8 - "add_user"
Cohesion: 0.15
Nodes (22): _account_marker(), add_user(), change_password(), _default_visible_tabs_for_role(), do_login(), do_logout(), edit_user(), _effective_visible_tabs() (+14 more)

### Community 9 - "compilerOptions"
Cohesion: 0.11
Nodes (17): compilerOptions, allowImportingTsExtensions, isolatedModules, jsx, lib, module, moduleResolution, noEmit (+9 more)

### Community 10 - "noc_config.py"
Cohesion: 0.09
Nodes (12): Added, Changed, [Unreleased], CollectorWriter, database_ready(), DatabaseUnavailable, get_db_connection(), _get_log_lock() (+4 more)

### Community 11 - "HealthDashboardView"
Cohesion: 1.00
Nodes (3): HealthDashboardView(), handleRestartService(), loadData()

### Community 12 - "_session_is_current"
Cohesion: 0.38
Nodes (7): auth_me(), index(), is_logged_in(), login_page(), decorated(), render_vue_index(), _session_is_current()

### Community 13 - "api_system_service_action"
Cohesion: 0.29
Nodes (6): api_system_restart(), api_system_service_action(), api_system_shutdown(), _restart_all_app(), _restart_single_service(), _shutdown_all_app()

### Community 14 - "apiPost"
Cohesion: 0.11
Nodes (30): apiPost(), SettingsModal(), changePassword(), loadData(), savePorts(), saveRetention(), saveTabs(), saveTimeout() (+22 more)

### Community 15 - "Smart NOC v0.6.2"
Cohesion: 0.08
Nodes (24): Accessing the Dashboard, Configuration, Current v0.6.2 Highlights, Data Storage, Database, Default Login, Default Services and Ports, Git Upload Notes (+16 more)

### Community 16 - "apiFetch"
Cohesion: 0.11
Nodes (18): apiFetch(), loadConfigs(), LogsView(), loadContent(), loadList(), loadData(), TftpBackupsView(), addMapping() (+10 more)

### Community 17 - "poll_onu_config"
Cohesion: 0.33
Nodes (4): poll_olt_now(), poll_onu_config(), poll_onu_only(), set_olt_poll_progress()

### Community 18 - "update_olt_job"
Cohesion: 0.27
Nodes (10): add_olt_job(), alert_log(), _compute_job_next_run(), _now_iso(), olt_job_scheduler(), _parse_dt(), tftp_files(), toggle_olt_job() (+2 more)

### Community 19 - "AppLayout.tsx"
Cohesion: 0.12
Nodes (21): App(), appVersion, AppLayout(), handleOpenNotifications(), markNotificationsSeen(), AppLayoutProps, TAB_ICONS, deliveryLabels (+13 more)

### Community 20 - "OntLookupView"
Cohesion: 0.20
Nodes (13): OntLookupView(), handleClear(), handleDirectPollConfig(), handleGetLiveStatus(), handlePppoeSearch(), handleSerialSearch(), handleVlanSearch(), loadOltProfiles() (+5 more)

### Community 22 - "AuthContext.tsx"
Cohesion: 0.16
Nodes (14): setUnauthorizedHandler(), PORT_KEYS, RETENTION_KEYS, SettingsModalProps, ALL_TABS, AuthContext, AuthContextType, AuthProvider() (+6 more)

### Community 23 - "useTheme"
Cohesion: 0.40
Nodes (8): SyslogView(), flash(), handleDeleteDevice(), handleRename(), handleSetAuth(), loadAll(), loadPending(), reviewSender()

### Community 24 - "OltConnectView"
Cohesion: 0.18
Nodes (12): OltConnectView(), handleDeleteJob(), handleDeleteProfile(), handlePollConfig(), handlePollOnu(), handlePollUplink(), handleSaveJob(), handleSaveProfile() (+4 more)

### Community 25 - "syslog_server.py"
Cohesion: 0.15
Nodes (18): match_rule(), db_writer(), detect_event(), extract_onu(), extract_uplink(), heartbeat_worker(), init_db(), init_retention() (+10 more)

### Community 26 - "OnuModal"
Cohesion: 0.17
Nodes (8): OnuModal(), fetchOnus(), fetchOnusForTime(), fetchPollDates(), fetchPollTimes(), formatPonLabel(), handleExportCsv(), isOnline()

### Community 27 - "Smart NOC - Changelog"
Cohesion: 0.05
Nodes (44): Added, Added, Added, Added, Added, Added, Added, Added (+36 more)

### Community 28 - "PingMonitorView"
Cohesion: 0.24
Nodes (6): PingMonitorView(), handleAdd(), handleRemove(), handleRename(), loadData(), showHistory()

### Community 31 - "Smart NOC Troubleshooting FAQ"
Cohesion: 0.22
Nodes (7): My current password is rejected when I try to change it. What can I do?, Smart NOC Troubleshooting FAQ, The dashboard is down. What should I check first?, The dashboard loads locally but fails remotely. What should I check?, The dashboard works but Syslog, SNMP, or TFTP is empty. What should I check?, The launcher says Database unavailable or login fails during an outage. What now?, What should I capture before escalating an outage?

### Community 32 - "olt_job_scheduler"
Cohesion: 0.33
Nodes (5): 1. Executive Summary & System Overview, 3. Frontend Architecture (React 19 + Watermelon UI), 4. Security & Role-Based Access Control (RBAC), 5. Directory Layout & Storage Hierarchy, Smart NOC — Software Architecture Document

### Community 33 - "Core Features"
Cohesion: 0.22
Nodes (9): 24x7 Power Controls & Application Lifecycle, Access & User Management, Alerts, Core Features, Modern Watermelon UI & System Health Dashboard, Monitoring and Collection, OLT and ONU Operations, Settings and Runtime Control (+1 more)

### Community 34 - "Troubleshooting"
Cohesion: 0.25
Nodes (8): Dashboard loads but collectors are not running, HTTPS does not start, Installer cannot find Python, PostgreSQL setup fails, Production recovery by restarting Windows, SNMP, syslog, or TFTP listeners do not bind, The launcher reports Database unavailable, Troubleshooting

### Community 35 - "time"
Cohesion: 0.25
Nodes (9): extract_mac_from_filename(), get_backup_dir(), heartbeat_worker(), log_file(), lookup_olt(), lookup_olt_by_mac(), make_stored_name(), session_timeout_watcher() (+1 more)

### Community 36 - "OnuModal.tsx"
Cohesion: 0.33
Nodes (5): ColumnFilters, EMPTY_COL_FILTERS, OnuModalProps, OnuSortKey, SortDir

### Community 37 - "Project Documentation Pre-Check & Auto-Update Workflow"
Cohesion: 0.40
Nodes (4): Phase 1: Pre-Change Context Gathering (Token & Context Optimization), Phase 2: Implementation, Phase 3: Post-Change Documentation Synchronization, Project Documentation Pre-Check & Auto-Update Workflow

### Community 38 - "re"
Cohesion: 0.40
Nodes (4): _host_excluded(), _parse_rule_terms(), analyze_gaps(), parse_syslog()

### Community 40 - "backup_restore"
Cohesion: 0.10
Nodes (20): _backup_cipher(), backup_download(), _backup_request(), backup_restore(), build_full_backup(), _decrypt_field(), _derive_backup_key(), ping_db_writer() (+12 more)

### Community 41 - "api_health_detailed"
Cohesion: 0.29
Nodes (7): api_health_detailed(), _collect_system_metrics(), _find_script_processes(), _get_dir_size_bytes(), _get_postgres_db_size(), _get_service_heartbeats(), _metrics_collector_worker()

### Community 42 - "get_discord_config"
Cohesion: 0.67
Nodes (3): get_discord_config(), get_discord_cfg(), test_discord()

### Community 43 - "api_security_settings"
Cohesion: 0.33
Nodes (6): api_security_settings(), api_ui_settings(), get_noc_setting(), _get_session_timeout_minutes(), _normalize_session_timeout(), set_noc_setting()

### Community 44 - "api_storage_stats"
Cohesion: 0.50
Nodes (4): api_storage_stats(), get_retention_policies(), retention_cleanup_worker(), run_retention_cleanup()

### Community 45 - "test_email"
Cohesion: 0.67
Nodes (3): email_diag(), _fetch_one(), test_email()

### Community 50 - "Install and Run"
Cohesion: 0.67
Nodes (3): Install and Run, Option 1: Windows menu flow, Option 2: Run from source

## Knowledge Gaps
- **10 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Smart NOC - Changelog` connect `Smart NOC - Changelog` to `noc_config.py`, `olt_connector.py`, `alert_engine.py`, `Smart NOC Troubleshooting FAQ`?**
  _High betweenness centrality (0.060) - this node is a cross-community bridge._
- **Should `route` be split into smaller, more focused modules?**
  _Cohesion score 0.0654320987654321 - nodes in this community are weakly interconnected._
- **Why does `Smart NOC v0.6.2` connect `Smart NOC v0.6.2` to `Core Features`, `Install and Run`, `Troubleshooting`, `Smart NOC Troubleshooting FAQ`?**
  _High betweenness centrality (0.053) - this node is a cross-community bridge._
- **Should `olt_connector.py` be split into smaller, more focused modules?**
  _Cohesion score 0.060641627543035995 - nodes in this community are weakly interconnected._
- **Why does `query_db()` connect `route` to `olt_connector.py`, `time`, `alert_engine.py`, `api.py`, `add_user`, `api_health_detailed`, `get_discord_config`, `api_security_settings`, `api_storage_stats`, `test_email`, `backup_restore`, `_session_is_current`, `noc_config.py`, `poll_onu_config`, `update_olt_job`, `onu_pppoe_lookup`, `syslog_server.py`?**
  _High betweenness centrality (0.036) - this node is a cross-community bridge._
- **Should `setup.py` be split into smaller, more focused modules?**
  _Cohesion score 0.12626262626262627 - nodes in this community are weakly interconnected._
- **Should `trap_receiver.py` be split into smaller, more focused modules?**
  _Cohesion score 0.11264367816091954 - nodes in this community are weakly interconnected._