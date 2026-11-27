# Graph Report - SNOC  (2026-11-27)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 586 nodes · 1662 edges · 31 communities (21 shown, 10 thin omitted)
- Extraction: 99% EXTRACTED · 1% INFERRED · 0% AMBIGUOUS · INFERRED: 19 edges (avg confidence: 0.85)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `e1589ee9`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- Community 0
- Community 1
- Community 2
- Community 3
- Community 4
- Community 5
- Community 6
- Community 7
- Community 8
- Community 9
- Community 10
- Community 11
- Community 12
- Community 13
- Community 14
- Community 15
- Community 16
- Community 17
- Community 18
- Community 19
- Community 20
- Community 21
- Community 22
- Community 23
- Community 24
- Community 25
- Community 26
- Community 27
- Community 28

## God Nodes (most connected - your core abstractions)
1. `login_required()` - 101 edges
2. `query_db()` - 90 edges
3. `execute_db()` - 60 edges
4. `apiFetch()` - 34 edges
5. `apiPost()` - 28 edges
6. `react` - 24 edges
7. `useAuth()` - 23 edges
8. `usePolling()` - 21 edges
9. `lucide-react` - 19 edges
10. `App()` - 18 edges

## Surprising Connections (you probably didn't know these)
- `ensure_mac_mapping_table()` --calls--> `execute_db()`  [EXTRACTED]
  api.py → noc_config.py
- `ensure_olt_job_table()` --calls--> `execute_db()`  [EXTRACTED]
  api.py → noc_config.py
- `ping_db_writer()` --indirect_call--> `process_ping_alert()`  [INFERRED]
  api.py → alert_engine.py
- `loadData()` --calls--> `apiFetch()`  [EXTRACTED]
  frontend/src/components/layout/SettingsModal.tsx → frontend/src/api.ts
- `loadConfigs()` --calls--> `apiFetch()`  [EXTRACTED]
  frontend/src/views/AlertsView.tsx → frontend/src/api.ts

## Import Cycles
- None detected.

## Communities (31 total, 10 thin omitted)

### Community 0 - "Community 0"
Cohesion: 0.11
Nodes (58): apiFetch(), ApiFetchOptions, apiPost(), setUnauthorizedHandler(), App(), AppLayout(), AppLayoutProps, TAB_ICONS (+50 more)

### Community 1 - "Community 1"
Cohesion: 0.07
Nodes (71): add_alert_rule(), add_mac_mapping(), add_olt_profile(), alert_log(), alert_stats(), all_events(), all_syslog(), all_traps() (+63 more)

### Community 2 - "Community 2"
Cohesion: 0.06
Nodes (41): _now_iso(), olt_job_scheduler(), run_olt_job(), clean_output(), connect_and_run(), count_rx_entries(), extract_hostname(), fetch_pon_onu_metrics() (+33 more)

### Community 3 - "Community 3"
Cohesion: 0.10
Nodes (30): ensure_ssl_cert(), generate_self_signed_cert(), copy_files(), create_control_bat(), create_install_dir(), create_launcher(), create_logs_dir(), create_shortcuts() (+22 more)

### Community 4 - "Community 4"
Cohesion: 0.08
Nodes (24): extract_mac_from_filename(), get_backup_dir(), heartbeat_worker(), init_tftp_db(), log_file(), lookup_olt(), lookup_olt_by_mac(), make_stored_name() (+16 more)

### Community 5 - "Community 5"
Cohesion: 0.09
Nodes (29): build_alert_email(), build_alert_payloads(), detect_status_indicator(), _discord_request(), generate_html_email(), get_discord_config(), get_email_config(), get_email_template() (+21 more)

### Community 6 - "Community 6"
Cohesion: 0.05
Nodes (36): dependencies, chart.js, clsx, lucide-react, react, react-chartjs-2, react-dom, tailwind-merge (+28 more)

### Community 7 - "Community 7"
Cohesion: 0.08
Nodes (8): email_diag(), ensure_mac_mapping_table(), ensure_olt_job_table(), favicon_svg(), _fetch_one(), health_check(), vue_assets(), init_olt_db()

### Community 8 - "Community 8"
Cohesion: 0.17
Nodes (21): _account_marker(), add_user(), _backup_request(), change_password(), _default_visible_tabs_for_role(), do_login(), do_logout(), edit_user() (+13 more)

### Community 9 - "Community 9"
Cohesion: 0.11
Nodes (17): compilerOptions, allowImportingTsExtensions, isolatedModules, jsx, lib, module, moduleResolution, noEmit (+9 more)

### Community 10 - "Community 10"
Cohesion: 0.13
Nodes (4): CollectorWriter, database_ready(), DatabaseUnavailable, get_db_connection()

### Community 11 - "Community 11"
Cohesion: 0.22
Nodes (11): db_writer(), maintain(), detect_event(), extract_onu(), extract_uplink(), heartbeat_worker(), init_db(), offline_checker() (+3 more)

### Community 12 - "Community 12"
Cohesion: 0.18
Nodes (13): api_security_settings(), api_ui_settings(), auth_me(), get_noc_setting(), _get_session_timeout_minutes(), index(), is_logged_in(), login_page() (+5 more)

### Community 13 - "Community 13"
Cohesion: 0.29
Nodes (6): api_system_restart(), api_system_service_action(), api_system_shutdown(), _restart_all_app(), _restart_single_service(), _shutdown_all_app()

### Community 14 - "Community 14"
Cohesion: 0.25
Nodes (6): ping_db_writer(), ping_once(), ping_supervisor(), ping_worker(), resume_ping_targets(), start_ping_thread()

### Community 15 - "Community 15"
Cohesion: 0.29
Nodes (7): api_health_detailed(), _collect_system_metrics(), _find_script_processes(), _get_dir_size_bytes(), _get_postgres_db_size(), _get_service_heartbeats(), _metrics_collector_worker()

### Community 16 - "Community 16"
Cohesion: 0.33
Nodes (4): _decrypt_field(), _derive_backup_key(), restore_full_backup(), _table_columns()

### Community 17 - "Community 17"
Cohesion: 0.33
Nodes (4): poll_olt_now(), poll_onu_config(), poll_onu_only(), set_olt_poll_progress()

### Community 18 - "Community 18"
Cohesion: 0.60
Nodes (5): add_olt_job(), _compute_job_next_run(), _parse_dt(), toggle_olt_job(), update_olt_job()

### Community 19 - "Community 19"
Cohesion: 0.40
Nodes (5): _backup_cipher(), backup_download(), backup_restore(), build_full_backup(), _table_rows()

### Community 20 - "Community 20"
Cohesion: 0.50
Nodes (4): api_storage_stats(), get_retention_policies(), retention_cleanup_worker(), run_retention_cleanup()

## Knowledge Gaps
- **8 isolated node(s):** `autoprefixer`, `clsx`, `postcss`, `tailwind-merge`, `tailwindcss` (+3 more)
  These have ≤1 connection - possible missing edges. (Counts symbols only; 180 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **10 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `query_db()` connect `Community 1` to `Community 2`, `Community 4`, `Community 5`, `Community 7`, `Community 8`, `Community 10`, `Community 11`, `Community 12`, `Community 14`, `Community 15`, `Community 17`, `Community 18`, `Community 20`, `Community 21`, `Community 26`?**
  _High betweenness centrality (0.052) - this node is a cross-community bridge._
- **What connects `autoprefixer`, `clsx`, `postcss` to the rest of the system?**
  _8 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Community 0` be split into smaller, more focused modules?**
  _Cohesion score 0.1063767264178666 - nodes in this community are weakly interconnected._
- **Why does `execute_db()` connect `Community 1` to `Community 2`, `Community 4`, `Community 5`, `Community 7`, `Community 8`, `Community 10`, `Community 11`, `Community 12`, `Community 14`, `Community 18`, `Community 20`, `Community 22`?**
  _High betweenness centrality (0.034) - this node is a cross-community bridge._
- **Should `Community 1` be split into smaller, more focused modules?**
  _Cohesion score 0.07387387387387387 - nodes in this community are weakly interconnected._
- **Why does `poll_onu_running_configs()` connect `Community 2` to `Community 17`, `Community 7`?**
  _High betweenness centrality (0.012) - this node is a cross-community bridge._
- **Should `Community 2` be split into smaller, more focused modules?**
  _Cohesion score 0.06433566433566433 - nodes in this community are weakly interconnected._