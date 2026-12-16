# -*- coding: utf-8 -*-
from flask import Flask, jsonify, request, session, redirect, url_for, Response
from flask_cors import CORS
import os, json, datetime, threading, time, subprocess, re, platform, hashlib, hmac, secrets, sys, base64, socket
from collections import deque

# ── BACKUP ENCRYPTION (AES-256-GCM) ──────────────────────────────────────────
try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    from cryptography.hazmat.primitives import hashes as _crypto_hashes
    _CRYPTO_AVAILABLE = True
except ImportError:
    _CRYPTO_AVAILABLE = False

_BACKUP_SALT      = b"SmartNOC-Backup-v1"
_ENCRYPTED_MARKER = "ENC:"

def _derive_backup_key():
    """Derive a 32-byte AES key from the PostgreSQL password (machine-specific secret)."""
    if not _CRYPTO_AVAILABLE:
        return None
    import noc_config as _cfg_inner
    secret = _cfg_inner.POSTGRES_CONFIG.get("password", "").encode("utf-8")
    kdf = PBKDF2HMAC(
        algorithm=_crypto_hashes.SHA256(),
        length=32,
        salt=_BACKUP_SALT,
        iterations=200_000,
    )
    return kdf.derive(secret)

def _decrypt_field(ciphertext: str) -> str:
    """Read credentials from a legacy field-encrypted backup."""
    if not ciphertext or not ciphertext.startswith(_ENCRYPTED_MARKER):
        return ciphertext  # backward-compat: old unencrypted backups
    if not _CRYPTO_AVAILABLE:
        raise RuntimeError(
            "The 'cryptography' package is required to decrypt this backup. "
            "Run: pip install cryptography"
        )
    try:
        key  = _derive_backup_key()
        raw  = base64.b64decode(ciphertext[len(_ENCRYPTED_MARKER):])
        nonce, ct = raw[:12], raw[12:]
        aesgcm = AESGCM(key)
        return aesgcm.decrypt(nonce, ct, None).decode("utf-8")
    except Exception:
        raise ValueError(
            "Decryption failed. This backup was likely created on a different machine "
            "or with a different PostgreSQL password."
        )

import noc_config as _cfg
from noc_config import DatabaseUnavailable, query_db, execute_db, get_db_connection
from network_map import MapConflict, init_map_schema, load_map, save_map

APP_VERSION = _cfg.APP_VERSION

app = Flask(__name__)
app.secret_key    = secrets.token_hex(32)  # regenerated each restart
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SECURE']   = _cfg.SECURE_SESSION_COOKIE
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['PERMANENT_SESSION_LIFETIME'] = __import__('datetime').timedelta(hours=12)
CORS(app, supports_credentials=True, resources={r"/api/*": {"origins": ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:5000", "http://127.0.0.1:5000", "http://localhost", "http://127.0.0.1"]}})


@app.before_request
def validate_browser_origin():
    if not _cfg.PUBLIC_ORIGIN or not request.path.startswith('/api/') or request.method in ('GET', 'HEAD', 'OPTIONS'):
        return
    origin = request.headers.get('Origin')
    if origin and origin != _cfg.PUBLIC_ORIGIN:
        return jsonify({'error': 'Request origin is not allowed'}), 403

from alert_engine import send_email, get_email_template, save_email_template, get_telegram_config, send_telegram, get_discord_config, send_discord, process_ping_alert

try:
    import psutil
    _PSUTIL_AVAILABLE = True
except ImportError:
    _PSUTIL_AVAILABLE = False

APP_START_TIME = time.time()
_METRICS_HISTORY = deque(maxlen=60)
_LAST_NET_IO = None
_LAST_NET_TIME = None
INITIAL_PORTS = {
    'api_port': getattr(_cfg, 'API_PORT', 5000),
    'https_port': getattr(_cfg, 'HTTPS_PORT', 5443),
    'snmp_port': getattr(_cfg, 'SNMP_PORT', 162),
    'syslog_port': getattr(_cfg, 'SYSLOG_PORT', 5141),
    'tftp_port': getattr(_cfg, 'TFTP_PORT', 69),
}

HTTPS_PORT    = getattr(_cfg, 'HTTPS_PORT',    5443)
HTTP_REDIRECT = getattr(_cfg, 'HTTP_REDIRECT', True)
SSL_CERT      = getattr(_cfg, 'SSL_CERT',      '')
SSL_KEY       = getattr(_cfg, 'SSL_KEY',       '')
CONFIG_FILE   = os.path.join(BASE_DIR if 'BASE_DIR' in globals() else os.path.dirname(os.path.abspath(__file__)), 'noc_config.py')

def ensure_mac_mapping_table():
    execute_db(SYSLOG_DB, '''CREATE TABLE IF NOT EXISTS mac_mapping (
        olt_mac      TEXT PRIMARY KEY,
        olt_hostname TEXT,
        description  TEXT DEFAULT '',
        created_at   TEXT)''')
    # Add olt_mac to syslog_devices if missing
    execute_db(SYSLOG_DB, "ALTER TABLE IF EXISTS syslog_devices ADD COLUMN IF NOT EXISTS olt_mac TEXT DEFAULT ''")

BASE_DIR   = _cfg.BASE_DIR;   DATA_DIR  = _cfg.DATA_DIR
TRAP_DB    = _cfg.TRAP_DB;    SYSLOG_DB = _cfg.SYSLOG_DB
PING_DB    = _cfg.PING_DB;    AUTH_DB   = _cfg.AUTH_DB
DASHBOARD  = _cfg.DASHBOARD
TFTP_DB    = _cfg.TFTP_DB
OLT_DB     = _cfg.OLT_DB
BACKUP_DIR = _cfg.BACKUP_DIR
LOGS_DIR   = os.path.join(BASE_DIR, "logs")

DEFAULT_VISIBLE_TABS = ['dashboard', 'syslog', 'snmp', 'tftp', 'ping', 'alerts', 'olt', 'uplink', 'ont']
ALL_VISIBLE_TABS = ['dashboard', 'syslog', 'snmp', 'tftp', 'ping', 'alerts', 'olt', 'uplink', 'logs', 'ont', 'network_map', 'users']
GLOBAL_SETTINGS_TABS = ['dashboard', 'syslog', 'snmp', 'tftp', 'ping', 'alerts', 'olt', 'uplink', 'ont', 'network_map']

# Ensure all tables exist
try:
    ensure_mac_mapping_table()
except Exception:
    pass
try:
    from olt_connector import init_olt_db
    init_olt_db()
except Exception:
    pass

OLT_POLL_PROGRESS = {}
OLT_POLL_PROGRESS_LOCK = threading.Lock()

def set_olt_poll_progress(profile_id, stage, detail='', done=False, error=''):
    with OLT_POLL_PROGRESS_LOCK:
        OLT_POLL_PROGRESS[str(profile_id)] = {
            'stage': stage,
            'detail': detail,
            'done': bool(done),
            'error': error or '',
            'updated_at': datetime.datetime.now().isoformat()
        }

def get_olt_poll_progress(profile_id):
    with OLT_POLL_PROGRESS_LOCK:
        return dict(OLT_POLL_PROGRESS.get(str(profile_id), {
            'stage': 'Idle',
            'detail': '',
            'done': False,
            'error': '',
            'updated_at': datetime.datetime.now().isoformat()
        }))

def _now_iso():
    return datetime.datetime.now().replace(microsecond=0).isoformat()

def _parse_dt(value):
    if not value:
        return None
    try:
        return datetime.datetime.fromisoformat(value)
    except Exception:
        return None

def _compute_job_next_run(run_mode, interval_min, last_run=None):
    if run_mode != 'repeat':
        return None
    base = _parse_dt(last_run) or datetime.datetime.now()
    minutes = max(1, int(interval_min or 60))
    return (base + datetime.timedelta(minutes=minutes)).replace(microsecond=0).isoformat()

def ensure_olt_job_table():
    execute_db(OLT_DB, """CREATE TABLE IF NOT EXISTS olt_poll_jobs (
        id SERIAL PRIMARY KEY,
        profile_id INTEGER NOT NULL,
        profile_name TEXT DEFAULT '',
        profile_ip TEXT DEFAULT '',
        poll_type TEXT NOT NULL,
        run_mode TEXT NOT NULL,
        start_at TEXT,
        interval_min INTEGER DEFAULT 60,
        selected_ports TEXT DEFAULT '',
        next_run TEXT,
        last_run TEXT,
        last_status TEXT DEFAULT 'never',
        last_error TEXT DEFAULT '',
        enabled INTEGER DEFAULT 1,
        created_at TEXT
    )""")
    execute_db(OLT_DB, "ALTER TABLE olt_poll_jobs ADD COLUMN IF NOT EXISTS selected_ports TEXT DEFAULT ''")


ensure_olt_job_table()

def run_olt_job(job_id):
    jobs = query_db(OLT_DB, "SELECT * FROM olt_poll_jobs WHERE id=?", (job_id,))
    if not jobs or not jobs[0]['enabled']:
        return
    job = jobs[0]
    
    profiles = query_db(OLT_DB, "SELECT * FROM olt_profiles WHERE id=?", (job['profile_id'],))
    if not profiles:
        execute_db(OLT_DB, "UPDATE olt_poll_jobs SET last_status='failed', last_error=?, enabled=0 WHERE id=?",
                    ('Profile not found', job_id))
        return
    profile = profiles[0]

    profile_dict = dict(profile)
    set_olt_poll_progress(job['profile_id'], 'Scheduled poll started', f"{job['poll_type']} for {profile['name'] or profile['ip']}")

    try:
        if job['poll_type'] == 'onu':
            from olt_connector import poll_onu_only
            result = poll_onu_only(profile_dict, progress_callback=lambda stage, detail='': set_olt_poll_progress(job['profile_id'], stage, detail))
        elif job['poll_type'] == 'uplink':
            from olt_connector import poll_uplink_only
            interfaces = [p.strip() for p in (job['selected_ports'] or '').split(',') if p.strip()]
            result = poll_uplink_only(profile_dict, interfaces=interfaces or None)
        elif job['poll_type'] == 'config':
            from olt_connector import poll_onu_running_configs
            result = poll_onu_running_configs(profile_dict, progress_callback=lambda stage, detail='': set_olt_poll_progress(job['profile_id'], stage, detail))
        else:
            from olt_connector import poll_olt
            result = poll_olt(profile_dict, progress_callback=lambda stage, detail='': set_olt_poll_progress(job['profile_id'], stage, detail))
        success = bool(result.get('success'))
        error = result.get('error', '')
    except Exception as e:
        success = False
        error = str(e)

    now_iso = _now_iso()
    next_run = _compute_job_next_run(job['run_mode'], job['interval_min'], now_iso)
    enabled = 1 if success and job['run_mode'] == 'repeat' else (0 if job['run_mode'] == 'once' else 1)
    if not success and job['run_mode'] == 'repeat':
        next_run = _compute_job_next_run(job['run_mode'], job['interval_min'], now_iso)

    execute_db(OLT_DB, """UPDATE olt_poll_jobs
                    SET last_run=?, last_status=?, last_error=?, next_run=?, enabled=?
                    WHERE id=?""",
                 (now_iso, 'ok' if success else 'failed', error or '', next_run, enabled, job_id))

    set_olt_poll_progress(job['profile_id'],
                          'Scheduled poll completed' if success else 'Scheduled poll failed',
                          error or '',
                          done=True,
                          error=error or '')

def olt_job_scheduler():
    print("[OLT JOBS] Scheduler worker started.")
    while True:
        try:
            now_iso = _now_iso()
            due_jobs = query_db(OLT_DB, """SELECT * FROM olt_poll_jobs
                                       WHERE enabled=1 AND next_run IS NOT NULL AND next_run<=?
                                       ORDER BY next_run ASC, id ASC""", (now_iso,))
            for job in due_jobs:
                try:
                    run_olt_job(job['id'])
                except Exception as ex:
                    print(f"[OLT JOBS] Error running job {job.get('id')}: {ex}")
        except Exception as e:
            print(f"[OLT JOBS] Scheduler error: {e}")
        time.sleep(15)

threading.Thread(target=olt_job_scheduler, daemon=True, name="olt-job-scheduler").start()


# Database functions are now imported from noc_config


def hash_password(password, salt=None):
    if salt is None:
        salt = secrets.token_hex(16)
    hashed = hashlib.pbkdf2_hmac('sha256', password.encode(), salt.encode(), 200000)
    return hashed.hex(), salt

def verify_password(password, stored_hash, salt):
    hashed, _ = hash_password(password, salt)
    return secrets.compare_digest(hashed, stored_hash)


def _normalize_role(value):
    role = str(value or 'viewer').strip().lower()
    if role in ('readonly', 'read-only', 'read only'):
        return 'viewer'
    return 'admin' if role == 'admin' else 'viewer'

def is_logged_in():
    return session.get('logged_in') is True and bool(session.get('username'))

def _normalize_session_timeout(raw):
    try:
        m = int(raw)
        if m in (10, 30, 60):
            return m
    except Exception:
        pass
    # Default if not set: 30 minutes
    return 30


def _get_session_timeout_minutes():
    return _normalize_session_timeout(get_noc_setting('session_timeout_minutes', ''))


def _account_marker(username, password_hash, salt, role):
    state = json.dumps([username, password_hash, salt, role]).encode()
    return hmac.new(app.secret_key.encode(), state, hashlib.sha256).hexdigest()


def _session_is_current():
    if not is_logged_in():
        return False
    username = session['username']
    accounts = query_db(AUTH_DB, """SELECT password, salt, role,
        (SELECT value FROM noc_settings WHERE key='session_timeout_minutes') AS timeout
        FROM users WHERE username=?""", (username,), raise_on_error=True)
    if not accounts:
        return False
    account = accounts[0]
    expected = _account_marker(username, account['password'], account['salt'], account['role'])
    if not secrets.compare_digest(expected, session.get('account_marker', '')):
        return False
    try:
        login_time = float(session.get('login_time') or 0)
    except (ValueError, TypeError):
        return False
    timeout_s = _normalize_session_timeout(account['timeout']) * 60
    return login_time > 0 and (time.time() - login_time) <= timeout_s

def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        try:
            current = _session_is_current()
        except DatabaseUnavailable:
            return jsonify({'error': 'Database unavailable. Please try again shortly.'}), 503
        if not current:
            if is_logged_in():
                session.clear()
            if request.path.startswith('/api/'):
                return jsonify({'error': 'unauthorized', 'redirect': '/login'}), 401
            return redirect('/login')
        return f(*args, **kwargs)
    return decorated

# ── AUTH DB ───────────────────────────────────────────────────────────────────
def init_auth_db():
    pk = "SERIAL"
    execute_db(AUTH_DB, f'''CREATE TABLE IF NOT EXISTS users (
        id         {pk},
        username   TEXT UNIQUE NOT NULL,
        password   TEXT NOT NULL,
        salt       TEXT NOT NULL,
        role       TEXT DEFAULT 'viewer',
        visible_tabs TEXT DEFAULT '',
        created_at TEXT,
        last_login TEXT
    )''')
    execute_db(AUTH_DB, '''CREATE TABLE IF NOT EXISTS sessions (
        token      TEXT PRIMARY KEY,
        username   TEXT,
        created_at TEXT,
        expires_at TEXT
    )''')
    execute_db(AUTH_DB, '''CREATE TABLE IF NOT EXISTS noc_settings (
        key        TEXT PRIMARY KEY,
        value      TEXT DEFAULT '',
        updated_at TEXT
    )''')
    execute_db(AUTH_DB, """CREATE TABLE IF NOT EXISTS account_activity (
        id BIGSERIAL PRIMARY KEY, timestamp TEXT NOT NULL,
        username TEXT NOT NULL, event_type TEXT NOT NULL
    )""")
    execute_db(AUTH_DB, "CREATE INDEX IF NOT EXISTS idx_account_activity_time ON account_activity (timestamp DESC, id DESC)")
    execute_db(AUTH_DB, "CREATE INDEX IF NOT EXISTS idx_account_activity_user_time ON account_activity (username, timestamp DESC, id DESC)")
    execute_db(AUTH_DB, "ALTER TABLE users ADD COLUMN IF NOT EXISTS visible_tabs TEXT DEFAULT ''")
    try:
        execute_db(AUTH_DB, "ALTER TABLE users ADD COLUMN email TEXT DEFAULT ''")
    except Exception:
        pass
    try:
        execute_db(AUTH_DB, "ALTER TABLE users ADD COLUMN assigned_olts TEXT DEFAULT '[]'")
    except Exception:
        pass
    try:
        execute_db(AUTH_DB, "ALTER TABLE users ADD COLUMN assigned_ping_targets TEXT DEFAULT '[]'")
    except Exception:
        pass
    try:
        execute_db(AUTH_DB, "ALTER TABLE users ADD COLUMN notify_via TEXT DEFAULT 'email'")
    except Exception:
        pass
    execute_db(
        AUTH_DB,
        "UPDATE users SET visible_tabs=? WHERE COALESCE(visible_tabs, '')=''",
        (json.dumps(DEFAULT_VISIBLE_TABS),)
    )
    execute_db(
        AUTH_DB,
        "UPDATE users SET visible_tabs=? WHERE role='admin'",
        (json.dumps(ALL_VISIBLE_TABS),)
    )
    # Bootstrap only after confirming that the users table is empty.
    rows = query_db(AUTH_DB, "SELECT COUNT(*) as count FROM users")
    if rows and rows[0]['count'] == 0:
        initial_password = os.getenv('SMARTNOC_INITIAL_ADMIN_PASSWORD', '')
        if (_cfg.CONTAINER_MODE or _cfg.PUBLIC_ORIGIN or initial_password) and not 12 <= len(initial_password) <= 1024:
            print("Set SMARTNOC_INITIAL_ADMIN_PASSWORD to a unique password of 12 to 1024 characters before first launch.")
            if _cfg.CONTAINER_MODE:
                raise SystemExit(1)
            return
        hashed, salt = hash_password(initial_password or 'admin123')
        created = execute_db(AUTH_DB,
            "INSERT INTO users (username,password,salt,email,role,visible_tabs,assigned_olts,assigned_ping_targets,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
            ('admin', hashed, salt, '', 'admin', json.dumps(ALL_VISIBLE_TABS), json.dumps([]), json.dumps([]), datetime.datetime.now().isoformat()))
        if created:
            print("Administrator account created.")



init_auth_db()

def _normalize_json_list(value):
    if isinstance(value, list):
        return [str(x).strip() for x in value if str(x).strip()]
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return [str(x).strip() for x in parsed if str(x).strip()]
        except Exception:
            pass
        return [x.strip() for x in value.split(',') if x.strip()]
    return []

# ── ENSURE OTHER DBS ──────────────────────────────────────────────────────────
def ensure_dbs():
    pk = "SERIAL"
    
    # Trap DB
    execute_db(TRAP_DB, f"""CREATE TABLE IF NOT EXISTS traps (
        id {pk},
        timestamp TEXT, source_ip TEXT, olt_mac TEXT, olt_id TEXT,
        oid TEXT, oid_name TEXT, value TEXT)""")
    execute_db(TRAP_DB, """CREATE TABLE IF NOT EXISTS devices (
        olt_mac TEXT PRIMARY KEY, source_ip TEXT, olt_id TEXT,
        name TEXT, last_seen TEXT, status TEXT DEFAULT 'unknown')""")
    execute_db(TRAP_DB, f"""CREATE TABLE IF NOT EXISTS events (
        id {pk},
        timestamp TEXT, olt_mac TEXT, olt_id TEXT,
        alarm_type TEXT, alarm_name TEXT, severity TEXT,
        onu_id TEXT, pon_slot TEXT, alarm_port TEXT,
        description TEXT, status TEXT)""")
    execute_db(TRAP_DB, "CREATE INDEX IF NOT EXISTS idx_traps_timestamp ON traps (timestamp DESC)")
    execute_db(TRAP_DB, "CREATE INDEX IF NOT EXISTS idx_events_timestamp ON events (timestamp DESC)")

    # Syslog DB
    execute_db(SYSLOG_DB, f'''CREATE TABLE IF NOT EXISTS syslog (
        id {pk},
        timestamp TEXT, source_ip TEXT, olt_hostname TEXT, olt_id TEXT,
        facility TEXT, severity TEXT, severity_num INTEGER,
        hostname TEXT, process TEXT, message TEXT, event_tag TEXT,
        onu_pon TEXT, onu_id TEXT, onu_sn TEXT, raw TEXT)''')
    execute_db(SYSLOG_DB, "CREATE INDEX IF NOT EXISTS idx_syslog_timestamp ON syslog (timestamp DESC)")
    execute_db(SYSLOG_DB, "CREATE INDEX IF NOT EXISTS idx_syslog_tag ON syslog (event_tag)")

    execute_db(SYSLOG_DB, '''CREATE TABLE IF NOT EXISTS syslog_devices (
        olt_hostname TEXT PRIMARY KEY, source_ip TEXT, olt_id TEXT,
        name TEXT, last_seen TEXT, status TEXT DEFAULT 'unknown',
        olt_mac TEXT DEFAULT '',
        authorized INTEGER DEFAULT 0)''')

    execute_db(SYSLOG_DB, _cfg.SYSLOG_AUTHORIZATION_MIGRATION)


    # Ping DB
    execute_db(PING_DB, f'''CREATE TABLE IF NOT EXISTS ping_targets (
        id {pk},
        ip TEXT UNIQUE, name TEXT, website TEXT DEFAULT '',
        added_at TEXT, enabled INTEGER DEFAULT 1)''')
    execute_db(PING_DB, f'''CREATE TABLE IF NOT EXISTS ping_results (
        id {pk},
        timestamp TEXT, ip TEXT, latency_ms REAL, status TEXT)''')
    execute_db(PING_DB, '''CREATE TABLE IF NOT EXISTS ping_status (
        ip TEXT PRIMARY KEY, name TEXT, website TEXT DEFAULT '',
        status TEXT DEFAULT 'unknown',
        latency_ms REAL, last_seen TEXT, last_check TEXT,
        added_at TEXT, avg_latency REAL, loss_pct REAL,
        last_alert_status TEXT DEFAULT '',
        consecutive_success INTEGER DEFAULT 0)''')
    execute_db(PING_DB, "ALTER TABLE ping_targets ADD COLUMN IF NOT EXISTS website TEXT DEFAULT ''")
    execute_db(PING_DB, "ALTER TABLE ping_status ADD COLUMN IF NOT EXISTS website TEXT DEFAULT ''")
    execute_db(PING_DB, "ALTER TABLE ping_status ADD COLUMN IF NOT EXISTS last_alert_status TEXT DEFAULT ''")
    execute_db(PING_DB, "ALTER TABLE ping_status ADD COLUMN IF NOT EXISTS consecutive_success INTEGER DEFAULT 0")

    # TFTP DB
    execute_db(TFTP_DB, f'''CREATE TABLE IF NOT EXISTS tftp_files (
        id          {pk},
        timestamp   TEXT,
        source_ip   TEXT,
        olt_name    TEXT,
        olt_id      TEXT,
        filename    TEXT,
        stored_name TEXT,
        file_size   INTEGER,
        file_path   TEXT,
        status      TEXT DEFAULT 'ok',
        olt_mac     TEXT DEFAULT ''
    )''')
    execute_db(TFTP_DB, '''CREATE TABLE IF NOT EXISTS tftp_config (
        id         INTEGER PRIMARY KEY,
        backup_dir TEXT,
        enabled    INTEGER DEFAULT 1
    )''')
    cfg_rows = query_db(TFTP_DB, "SELECT COUNT(*) as count FROM tftp_config")
    if not cfg_rows or cfg_rows[0]['count'] == 0:
        execute_db(TFTP_DB, "INSERT INTO tftp_config (id, backup_dir, enabled) VALUES (1, ?, 1)", (BACKUP_DIR,))

ensure_dbs()

init_map_schema()

FULL_BACKUP_TABLES = [
    'users',
    'noc_settings',
    'email_config',
    'email_template',
    'telegram_config',
    'alert_rules',
    'mac_mapping',
    'ping_targets',
    'tftp_config',
    'olt_profiles',
    'olt_poll_jobs',
    'discord_config',
    'network_map_config',
]

# Fields that contain sensitive credentials and must be encrypted in backup files.
# Format: { table_name: [column, ...] }
SENSITIVE_BACKUP_FIELDS = {
    'olt_profiles':    ['password', 'enable_pass'],
    'email_config':    ['smtp_pass'],
    'telegram_config': ['bot_token'],
    'discord_config':  ['webhook_url'],
}

def _fetch_one(sql, params=()):
    rows = query_db(AUTH_DB, sql, params)
    return rows[0] if rows else None


def get_noc_setting(key, default_value=None):
    try:
        rows = query_db(AUTH_DB, "SELECT value FROM noc_settings WHERE key=?", (key,))
        if rows and rows[0].get('value') not in (None, ''):
            return rows[0]['value']
    except Exception:
        pass
    return default_value


def set_noc_setting(key, value):
    now = datetime.datetime.now().isoformat()
    try:
        execute_db(
            AUTH_DB,
            "INSERT INTO noc_settings (key,value,updated_at) VALUES (?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=EXCLUDED.value, updated_at=EXCLUDED.updated_at",
            (key, value if value is not None else '', now),
        )
        return True
    except Exception:
        return False


def _get_global_visible_tabs():
    raw = get_noc_setting('visible_tabs', '')
    tabs = raw
    if isinstance(raw, str):
        try:
            tabs = json.loads(raw)
        except Exception:
            tabs = []
    if not isinstance(tabs, list):
        tabs = []
    cleaned = []
    seen = set()
    for tab in tabs:
        tab = str(tab).strip()
        if tab in GLOBAL_SETTINGS_TABS and tab not in seen:
            cleaned.append(tab)
            seen.add(tab)
    return cleaned or list(DEFAULT_VISIBLE_TABS)


def _default_visible_tabs_for_role(role):
    if role == 'admin':
        return list(ALL_VISIBLE_TABS)
    base_tabs = _get_global_visible_tabs()
    return list(base_tabs)


def _normalize_visible_tabs(value, role='viewer'):
    if role == 'admin':
        return list(ALL_VISIBLE_TABS)
    tabs = value
    if isinstance(value, str):
        try:
            tabs = json.loads(value)
        except Exception:
            tabs = []
    if not isinstance(tabs, list):
        tabs = []
    cleaned = []
    seen = set()
    for tab in tabs:
        tab = str(tab).strip()
        if tab in ALL_VISIBLE_TABS and tab not in seen:
            cleaned.append(tab)
            seen.add(tab)
    defaults = _default_visible_tabs_for_role(role)
    if not cleaned:
        cleaned = defaults
    return cleaned


def _visible_tabs_json(value, role='viewer'):
    return json.dumps(_normalize_visible_tabs(value, role))


def _effective_visible_tabs(user_tabs, role='viewer'):
    if role == 'admin':
        return list(ALL_VISIBLE_TABS)
    allowed = set(_get_global_visible_tabs())
    tabs = [tab for tab in _normalize_visible_tabs(user_tabs, role) if tab in allowed]
    return tabs or _default_visible_tabs_for_role(role)


def _get_user_record(username, *, raise_on_error=False):
    users = query_db(AUTH_DB, "SELECT * FROM users WHERE username=?", (username,),
                     raise_on_error=raise_on_error)
    if not users:
        return None
    user = dict(users[0])
    user['visible_tabs'] = _normalize_visible_tabs(user.get('visible_tabs'), user.get('role', 'viewer'))
    user['email'] = user.get('email') or ''
    user['assigned_olts'] = _normalize_json_list(user.get('assigned_olts'))
    user['assigned_ping_targets'] = _normalize_json_list(user.get('assigned_ping_targets'))
    user['notify_via'] = user.get('notify_via') or 'email'
    return user


def _get_current_user_payload():
    username = session.get('username')
    role = session.get('role') or 'viewer'
    user = _get_user_record(username) if username else None
    if user:
        role = user.get('role', role)
    if role == 'admin':
        visible_tabs = list(ALL_VISIBLE_TABS)
    else:
        visible_tabs = user.get('visible_tabs', _default_visible_tabs_for_role(role)) if user else _default_visible_tabs_for_role(role)
    global_visible_tabs = _get_global_visible_tabs()
    return {
        'logged_in': True,
        'username': username,
        'role': role,
        'visible_tabs': visible_tabs,
        'global_visible_tabs': global_visible_tabs,
        'effective_visible_tabs': _effective_visible_tabs(visible_tabs, role),
    }


def _update_config_ports(port_values):
    try:
        with open(CONFIG_FILE, 'r', encoding='utf-8') as fh:
            content = fh.read()
    except Exception as e:
        raise RuntimeError(f'Unable to read noc_config.py: {e}')

    for key, value in port_values.items():
        pattern = rf"(?m)^({re.escape(key)}\s*=\s*)\d+\s*$"
        new_content, count = re.subn(pattern, rf"\g<1>{int(value)}", content, count=1)
        if count != 1:
            raise RuntimeError(f'Could not update {key} in noc_config.py')
        content = new_content

    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8', newline='') as fh:
            fh.write(content)
    except Exception as e:
        raise RuntimeError(f'Unable to write noc_config.py: {e}')

    for key, value in port_values.items():
        setattr(_cfg, key, int(value))
    global HTTPS_PORT
    HTTPS_PORT = int(port_values.get('HTTPS_PORT', HTTPS_PORT))


def _table_columns(conn, table_name):
    cur = conn.cursor()
    cur.execute(
        """SELECT column_name
           FROM information_schema.columns
           WHERE table_schema = 'public' AND table_name = %s
           ORDER BY ordinal_position""",
        (table_name,),
    )
    cols = [row[0] for row in cur.fetchall()]
    cur.close()
    return cols


def _table_rows(conn, table_name):
    cur = conn.cursor()
    cur.execute(f"SELECT * FROM {table_name}")
    cols = [desc[0] for desc in cur.description]
    rows = [dict(zip(cols, row)) for row in cur.fetchall()]
    cur.close()
    return rows


def build_full_backup():
    conn = get_db_connection()
    if not conn:
        raise RuntimeError("Unable to connect to PostgreSQL")
    try:
        conn.set_session(isolation_level='REPEATABLE READ', readonly=True)
        cur = conn.cursor()
        cur.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public'"
        )
        existing_tables = {row[0] for row in cur.fetchall()}
        cur.close()
        return {
            'version':    APP_VERSION,
            'database':   'postgres',
            'created_at': datetime.datetime.now().isoformat(),
            'tables':     {
                table: (_table_rows(conn, table) if table in existing_tables else [])
                for table in FULL_BACKUP_TABLES
            },
        }
    finally:
        conn.close()


def restore_full_backup(backup_payload, *, legacy=True):
    tables = backup_payload.get('tables')
    if not isinstance(tables, dict):
        raise ValueError("Backup file does not contain a valid tables section.")
    names = [name for name in FULL_BACKUP_TABLES if name in tables]
    if not names or any(not isinstance(tables[name], list) or
                        any(not isinstance(row, dict) for row in tables[name]) for name in names):
        raise ValueError("Backup file does not contain valid table rows.")
    if 'users' in tables and not any(row.get('role') == 'admin' for row in tables['users']):
        raise ValueError("The backup must contain an administrator account.")

    # Decrypt sensitive credential fields before inserting into the database
    for table, fields in (SENSITIVE_BACKUP_FIELDS.items() if legacy else ()):
        for row in tables.get(table, []):
            for field in fields:
                if row.get(field):
                    try:
                        row[field] = _decrypt_field(str(row[field]))
                    except ValueError as exc:
                        raise ValueError(
                            f"Failed to decrypt '{field}' in table '{table}'. "
                            f"{exc}"
                        ) from exc

    conn = get_db_connection()
    if not conn:
        raise RuntimeError("Unable to connect to PostgreSQL")

    restored_counts = {}
    try:
        cur = conn.cursor()
        cur.execute(f"TRUNCATE TABLE {', '.join(names)} RESTART IDENTITY")

        for table_name in names:
            rows = tables[table_name]
            columns = _table_columns(conn, table_name)
            if not rows:
                restored_counts[table_name] = 0
                continue

            insert_cols = [col for col in columns if any(col in row for row in rows)]
            if not insert_cols:
                restored_counts[table_name] = 0
                continue

            placeholders = ','.join(['%s'] * len(insert_cols))
            col_sql = ','.join(insert_cols)
            sql = f"INSERT INTO {table_name} ({col_sql}) VALUES ({placeholders})"
            values = [tuple(row.get(col) for col in insert_cols) for row in rows]
            cur.executemany(sql, values)
            restored_counts[table_name] = len(rows)

        if 'olt_profiles' in names or 'olt_poll_jobs' in names:
            cur.execute("""SELECT 1 FROM olt_poll_jobs AS job
                LEFT JOIN olt_profiles AS profile ON profile.id = job.profile_id
                WHERE profile.id IS NULL LIMIT 1""")
            if cur.fetchone() is not None:
                raise ValueError("The restore would leave an OLT poll job without its profile.")

        if 'ping_targets' in names:
            cur.execute(
                "DELETE FROM ping_status WHERE ip NOT IN (SELECT ip FROM ping_targets WHERE enabled=1)"
            )
            cur.execute(
                """INSERT INTO ping_status (ip, name, website, status, added_at)
                   SELECT ip, name, COALESCE(website, ''), 'unknown', COALESCE(added_at, %s)
                   FROM ping_targets
                   WHERE enabled=1
                   ON CONFLICT (ip) DO UPDATE SET
                       name = EXCLUDED.name,
                       website = EXCLUDED.website""",
                (datetime.datetime.now().isoformat(),),
            )

        for table_name in names:
            if 'id' in _table_columns(conn, table_name):
                cur.execute("SELECT pg_get_serial_sequence(%s, 'id')", (table_name,))
                sequence = cur.fetchone()[0]
                if sequence:
                    cur.execute(f"SELECT setval(%s, MAX(id)) FROM {table_name} HAVING MAX(id) > 0", (sequence,))
        conn.commit()
        return restored_counts
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_retention_policies():
    return [
        ("traps", "timestamp", getattr(_cfg, "TRAP_RETENTION_DAYS", 30)),
        ("events", "timestamp", getattr(_cfg, "TRAP_RETENTION_DAYS", 30)),
        ("syslog", "timestamp", getattr(_cfg, "SYSLOG_RETENTION_DAYS", 7)),
        ("ping_results", "timestamp", getattr(_cfg, "PING_RETENTION_DAYS", 15)),
        ("tftp_files", "timestamp", getattr(_cfg, "TFTP_RETENTION_DAYS", 90)),
        ("alert_log", "timestamp", getattr(_cfg, "ALERT_LOG_RETENTION_DAYS", 30)),
        ("account_activity", "timestamp", 30),
        ("onu_data", "poll_time", getattr(_cfg, "OLT_DATA_RETENTION_DAYS", 30)),
        ("onu_history", "poll_time", getattr(_cfg, "OLT_DATA_RETENTION_DAYS", 30)),
        ("uplink_stats", "poll_time", getattr(_cfg, "OLT_DATA_RETENTION_DAYS", 30)),
        ("olt_poll_sessions", "poll_time", getattr(_cfg, "OLT_SESSION_RETENTION_DAYS", 30)),
    ]

def run_retention_cleanup():
    for table_name, column_name, retention_days in get_retention_policies():
        if table_name == 'syslog':
            continue  # The Syslog collector handles both age and size in batches.
        try:
            days = int(retention_days or 0)
        except Exception:
            days = 0
        if days <= 0:
            continue
        cutoff = (datetime.datetime.now() - datetime.timedelta(days=days)).isoformat()
        execute_db(AUTH_DB, f"DELETE FROM {table_name} WHERE {column_name} < ?", (cutoff,))


def retention_cleanup_worker():
    while True:
        try:
            run_retention_cleanup()
        except Exception as e:
            print(f"[RETENTION] Cleanup error: {e}")
        try:
            _cfg.trim_all_logs_in_dir(LOGS_DIR)
        except Exception:
            pass
        time.sleep(3600)

def heartbeat_worker(service_name):
    """Log a heartbeat message every 5 minutes."""
    while True:
        try:
            now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            print(f"[{now}] [HEARTBEAT] {service_name} is running healthy.")
        except Exception:
            pass
        time.sleep(300)

threading.Thread(target=retention_cleanup_worker, daemon=True, name="retention-cleaner").start()
threading.Thread(target=heartbeat_worker, args=("API Server",), daemon=True, name="api-heartbeat").start()


# ─── React / Vite Frontend Serving ──────────────────────────────────────────
VUE_DIST = os.path.join(BASE_DIR, 'frontend', 'dist')


def _vue_built():
    return os.path.isfile(os.path.join(VUE_DIST, 'index.html'))


def render_vue_index():
    path = os.path.join(VUE_DIST, 'index.html')
    if not os.path.isfile(path):
        from flask import Response
        msg = (
            "<!DOCTYPE html><html><head><title>Smart NOC - Build Required</title></head>"
            "<body style='font-family:sans-serif;background:#030712;color:#f8fafc;padding:40px;text-align:center;'>"
            "<h2>Smart NOC Frontend Build Required</h2>"
            "<p>The frontend production bundle was not found in <code>frontend/dist/</code>.</p>"
            "<p>Please build the frontend by running: <code>npm run build</code> inside the <code>frontend/</code> directory.</p>"
            "</body></html>"
        )
        return Response(msg, mimetype='text/html', status=503)
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()
    content = content.replace('v__APP_VERSION__', f'v{APP_VERSION}')
    content = content.replace("'__APP_VERSION__'", f"'{APP_VERSION}'")
    from flask import Response
    resp = Response(content, mimetype='text/html')
    resp.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
    return resp


@app.route('/assets/<path:filename>')
def vue_assets(filename):
    from flask import send_from_directory
    resp = send_from_directory(os.path.join(VUE_DIST, 'assets'), filename)
    # Hashed filenames are content-addressed: safe to cache forever
    resp.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
    return resp


@app.route('/favicon.svg')
def favicon_svg():
    from flask import send_from_directory
    return send_from_directory(VUE_DIST, 'favicon.svg')


@app.route('/login')
def login_page():
    if is_logged_in():
        return redirect('/')
    return render_vue_index()


def log_user_auth(username, event_type, ip_address, status):
    import os, datetime
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
        log_path = os.path.join(LOGS_DIR, 'user_auth.log')
        _cfg.trim_log_file_if_needed(log_path)
        now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        with open(log_path, 'a') as f:
            f.write(f"[{now}] User: {username} | IP: {ip_address} | Event: {event_type} | Status: {status}\n")
    except Exception:
        pass

    if event_type == 'LOGIN' and status in ('FAILED - Invalid username', 'FAILED - Invalid password'):
        execute_db(AUTH_DB, "INSERT INTO account_activity (timestamp, username, event_type) VALUES (?, ?, 'login_failed')",
                   (datetime.datetime.now().isoformat(), username[:256]))

_login_attempts = {}

@app.route('/api/auth/login', methods=['POST'])
def do_login():
    import time as _time
    data     = request.json or {}
    username = (data.get('username') or '').strip().lower()
    password = data.get('password') or ''
    ip = request.remote_addr
    now = _time.time()

    if ip in _login_attempts:
        _login_attempts[ip] = [t for t in _login_attempts[ip] if now - t < 300]
        if len(_login_attempts[ip]) >= 5:
            log_user_auth(username, 'LOGIN', ip, 'FAILED - Rate limited')
            return jsonify({'success': False, 'error': 'Too many failed attempts. Please try again in 5 minutes.'}), 429

    if not username or not password:
        return jsonify({'success': False, 'error': 'Username and password required'}), 400

    try:
        user = _get_user_record(username, raise_on_error=True)
    except DatabaseUnavailable:
        log_user_auth(username, 'LOGIN', ip, 'UNAVAILABLE - Database query failed')
        return jsonify({'success': False, 'error': 'Database unavailable. Please try again shortly.'}), 503
    if not user:
        log_user_auth(username, 'LOGIN', ip, 'FAILED - Invalid username')
        _login_attempts.setdefault(ip, []).append(now)
        return jsonify({'success': False, 'error': 'Invalid username or password'}), 401

    if not verify_password(password, user['password'], user['salt']):
        log_user_auth(username, 'LOGIN', ip, 'FAILED - Invalid password')
        _login_attempts.setdefault(ip, []).append(now)
        return jsonify({'success': False, 'error': 'Invalid username or password'}), 401

    if ip in _login_attempts:
        del _login_attempts[ip]

    log_user_auth(username, 'LOGIN', ip, 'SUCCESS')

    # Update last login
    execute_db(AUTH_DB, "UPDATE users SET last_login=? WHERE username=?",
                 (datetime.datetime.now().isoformat(), username))

    # Set session
    import time as _time
    session.permanent    = True
    session['logged_in'] = True
    session['username']  = username
    session['role']      = user['role']
    session['login_time'] = _time.time()
    session['account_marker'] = _account_marker(username, user['password'], user['salt'], user['role'])

    return jsonify({
        'success':  True,
        'username': username,
        'role':     user['role'],
        'visible_tabs': user['visible_tabs'],
    })


@app.route('/api/auth/logout', methods=['POST'])
def do_logout():
    username = session.get('username', 'unknown')
    ip = request.remote_addr
    log_user_auth(username, 'LOGOUT', ip, 'SUCCESS')
    session.clear()
    return jsonify({'success': True})

@app.route('/api/auth/me')
def auth_me():
    try:
        current = _session_is_current()
    except DatabaseUnavailable:
        return jsonify({'error': 'Database unavailable. Please try again shortly.'}), 503
    if not current:
        if is_logged_in():
            session.clear()
        return jsonify({'logged_in': False}), 401
    payload = _get_current_user_payload()
    session['role'] = payload['role']
    return jsonify(payload)

@app.route('/api/auth/change_password', methods=['POST'])
@login_required
def change_password():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'error': 'Enter your current and new passwords'}), 400
    old_pass = data.get('current_password', data.get('old_password', ''))
    new_pass = data.get('new_password', '')
    username = session.get('username')

    if not isinstance(old_pass, str) or not old_pass:
        return jsonify({'error': 'Current password is required'}), 400
    if not isinstance(new_pass, str) or not 6 <= len(new_pass) <= 1024:
        return jsonify({'success': False, 'error': 'New password must be 6 to 1024 characters'}), 400

    try:
        users = query_db(AUTH_DB, "SELECT password, salt FROM users WHERE username=?", (username,),
                         raise_on_error=True)
    except DatabaseUnavailable:
        return jsonify({'error': 'Database unavailable. Please try again shortly.'}), 503
    if not users:
        return jsonify({'success': False, 'error': 'User not found'}), 404
    user = users[0]

    if not verify_password(old_pass, user['password'], user['salt']):
        return jsonify({'success': False, 'error': 'Current password is incorrect'}), 403

    new_hash, new_salt = hash_password(new_pass)
    try:
        changed = query_db(AUTH_DB, """WITH updated AS (
            UPDATE users SET password=?, salt=? WHERE username=? AND password=? AND salt=? RETURNING username
        ) INSERT INTO account_activity (timestamp, username, event_type)
          SELECT ?, username, 'password_changed' FROM updated RETURNING id""",
            (new_hash, new_salt, username, user['password'], user['salt'], datetime.datetime.now().isoformat()),
            raise_on_error=True, commit=True)
    except DatabaseUnavailable:
        return jsonify({'error': 'Could not save the password. Please try again shortly.'}), 503
    if not changed:
        return jsonify({'error': 'Password changed in another session. Sign in again and retry.'}), 409
    session['account_marker'] = _account_marker(username, new_hash, new_salt, session['role'])
    return jsonify({'success': True})


_verify_pw_attempts = {}


@app.route('/api/auth/verify_password', methods=['POST'])
@login_required
def verify_current_password():
    data = request.get_json(silent=True) or {}
    password = data.get('password', '')
    username = session.get('username')
    if not isinstance(password, str) or not password:
        return jsonify({'valid': False, 'error': 'Enter your administrator password'}), 400

    key = f"{username}:{request.remote_addr or ''}"
    now = time.time()
    recent = [t for t in _verify_pw_attempts.get(key, []) if now - t < 300]
    if len(recent) >= 15:
        return jsonify({'valid': False, 'error': 'Too many password verification attempts. Wait a few minutes.'}), 429

    try:
        users = query_db(AUTH_DB, "SELECT password, salt, role FROM users WHERE username=?", (username,), raise_on_error=True)
    except DatabaseUnavailable:
        return jsonify({'valid': False, 'error': 'Database unavailable. Please try again shortly.'}), 503

    if not users:
        return jsonify({'valid': False, 'error': 'User not found'}), 404
    user = users[0]
    if not verify_password(password, user['password'], user['salt']):
        recent.append(now)
        _verify_pw_attempts[key] = recent
        return jsonify({'valid': False, 'error': 'Administrator password is incorrect'})

    _verify_pw_attempts.pop(key, None)
    return jsonify({'valid': True})


# ── USER MANAGEMENT (admin only) ──────────────────────────────────────────────
@app.route('/api/auth/users')
@login_required
def list_users():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    rows = query_db(AUTH_DB,
        "SELECT id,username,email,role,visible_tabs,assigned_olts,assigned_ping_targets,notify_via,created_at,last_login FROM users ORDER BY id")
    for row in rows:
        row['visible_tabs'] = _normalize_visible_tabs(row.get('visible_tabs'), row.get('role', 'viewer'))
        row['email'] = row.get('email') or ''
        row['assigned_olts'] = _normalize_json_list(row.get('assigned_olts'))
        row['assigned_ping_targets'] = _normalize_json_list(row.get('assigned_ping_targets'))
        row['notify_via'] = row.get('notify_via') or 'email'
    return jsonify(rows)

@app.route('/api/auth/users/add', methods=['POST'])
@login_required
def add_user():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    data     = request.json or {}
    username = (data.get('username') or '').strip().lower()
    password = data.get('password') or ''
    email    = (data.get('email') or '').strip()
    role     = _normalize_role(data.get('role', 'viewer'))
    if not username or len(password) < 6:
        return jsonify({'error': 'Username required, password min 6 chars'}), 400
    
    # Check if user already exists
    existing = query_db(AUTH_DB, "SELECT id FROM users WHERE username=?", (username,))
    if existing:
        return jsonify({'error': f"User '{username}' already exists."}), 409

    visible_tabs = _normalize_visible_tabs(data.get('visible_tabs', []), role)
    assigned_olts = _normalize_json_list(data.get('assigned_olts', []))
    assigned_ping_targets = _normalize_json_list(data.get('assigned_ping_targets', []))
    notify_via = (data.get('notify_via') or 'email').strip()

    hashed, salt = hash_password(password)
    success = execute_db(AUTH_DB,
        "INSERT INTO users (username,password,salt,email,role,visible_tabs,assigned_olts,assigned_ping_targets,notify_via,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (username, hashed, salt, email, role, json.dumps(visible_tabs), json.dumps(assigned_olts), json.dumps(assigned_ping_targets), notify_via, datetime.datetime.now().isoformat()))
    if success:
        return jsonify({
            'success': True,
            'username': username,
            'email': email,
            'role': role,
            'visible_tabs': visible_tabs,
            'assigned_olts': assigned_olts,
            'assigned_ping_targets': assigned_ping_targets,
            'notify_via': notify_via
        })
    else:
        return jsonify({'error': 'Database error creating user. Please try again.'}), 500


@app.route('/api/auth/users/edit', methods=['POST'])
@login_required
def edit_user():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    data = request.json or {}
    username = (data.get('username') or '').strip().lower()
    email    = (data.get('email') or '').strip()
    role     = _normalize_role(data.get('role', 'viewer'))
    new_pass = data.get('new_password') or data.get('password') or ''
    if not username:
        return jsonify({'error': 'Username required'}), 400
    if username == session.get('username') and role != 'admin':
        return jsonify({'error': 'Cannot remove your own admin role'}), 400

    existing = _get_user_record(username)
    if not existing:
        return jsonify({'error': 'User not found'}), 404

    visible_tabs = _normalize_visible_tabs(data.get('visible_tabs', existing.get('visible_tabs', [])), role)
    assigned_olts = _normalize_json_list(data.get('assigned_olts', existing.get('assigned_olts', [])))
    assigned_ping_targets = _normalize_json_list(data.get('assigned_ping_targets', existing.get('assigned_ping_targets', [])))
    notify_via = (data.get('notify_via') or existing.get('notify_via') or 'email').strip()

    if new_pass:
        if len(new_pass) < 6:
            return jsonify({'error': 'Password must be at least 6 characters'}), 400
        hashed, salt = hash_password(new_pass)
        success = execute_db(AUTH_DB, """WITH updated AS (
            UPDATE users SET email=?, role=?, visible_tabs=?, assigned_olts=?, assigned_ping_targets=?,
                notify_via=?, password=?, salt=? WHERE username=? RETURNING username
        ) INSERT INTO account_activity (timestamp, username, event_type)
          SELECT ?, username, 'password_changed' FROM updated""",
            (email, role, json.dumps(visible_tabs), json.dumps(assigned_olts), json.dumps(assigned_ping_targets),
             notify_via, hashed, salt, username, datetime.datetime.now().isoformat()))
    else:
        success = execute_db(
            AUTH_DB,
            "UPDATE users SET email=?, role=?, visible_tabs=?, assigned_olts=?, assigned_ping_targets=?, notify_via=? WHERE username=?",
            (email, role, json.dumps(visible_tabs), json.dumps(assigned_olts), json.dumps(assigned_ping_targets), notify_via, username)
        )

    if not success:
        return jsonify({'error': 'Database error updating user'}), 500
    if username == session.get('username'):
        session['role'] = role
    return jsonify({
        'success': True,
        'username': username,
        'email': email,
        'role': role,
        'visible_tabs': visible_tabs,
        'assigned_olts': assigned_olts,
        'assigned_ping_targets': assigned_ping_targets,
        'notify_via': notify_via
    })


@app.route('/api/auth/users/delete', methods=['POST'])
@login_required
def delete_user():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    username = (request.json or {}).get('username')
    if username == session.get('username'):
        return jsonify({'error': 'Cannot delete yourself'}), 400
    execute_db(AUTH_DB, "DELETE FROM users WHERE username=?", (username,))
    return jsonify({'success': True})


@app.route('/api/auth/available_targets')
@login_required
def available_targets():
    # Fetch configured OLT profiles and syslog devices
    olts = []
    seen_olts = set()
    try:
        olt_rows = query_db(OLT_DB, "SELECT name, host FROM olt_profiles ORDER BY name")
        for r in olt_rows:
            name = r.get('name') or r.get('host')
            if name and name not in seen_olts:
                olts.append({'name': name, 'host': r.get('host', '')})
                seen_olts.add(name)
    except Exception:
        pass
    try:
        syslog_devs = query_db(SYSLOG_DB, "SELECT DISTINCT olt_hostname FROM syslog_devices WHERE olt_hostname IS NOT NULL AND olt_hostname != ''")
        for r in syslog_devs:
            name = r.get('olt_hostname')
            if name and name not in seen_olts:
                olts.append({'name': name, 'host': ''})
                seen_olts.add(name)
    except Exception:
        pass

    # Fetch Ping targets
    ping_targets_list = []
    try:
        p_rows = query_db(PING_DB, "SELECT ip, name FROM ping_targets WHERE enabled=1 ORDER BY name, ip")
        for r in p_rows:
            ping_targets_list.append({'name': r.get('name') or r.get('ip'), 'ip': r.get('ip')})
    except Exception:
        pass

    return jsonify({
        'olts': olts,
        'ping_targets': ping_targets_list
    })


@app.route('/api/settings/retention', methods=['GET', 'POST'], strict_slashes=False)
@login_required
def api_retention_settings():
    hardcoded_map = {
        "trap_retention_days": getattr(_cfg, "TRAP_RETENTION_DAYS", 30),
        "syslog_retention_days": getattr(_cfg, "SYSLOG_RETENTION_DAYS", 7),
        "ping_retention_days": getattr(_cfg, "PING_RETENTION_DAYS", 15),
        "tftp_retention_days": getattr(_cfg, "TFTP_RETENTION_DAYS", 90),
        "alert_log_retention_days": getattr(_cfg, "ALERT_LOG_RETENTION_DAYS", 30),
        "olt_data_retention_days": getattr(_cfg, "OLT_DATA_RETENTION_DAYS", 30),
        "olt_session_retention_days": getattr(_cfg, "OLT_SESSION_RETENTION_DAYS", 30),
    }
    if request.method == 'GET':
        return jsonify(hardcoded_map)
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    return jsonify({'success': True, **hardcoded_map})

@app.route('/api/settings/ui', methods=['GET', 'POST'], strict_slashes=False)
@login_required
def api_ui_settings():
    if request.method == 'GET':
        return jsonify({'visible_tabs': _get_global_visible_tabs()})

    # POST: admin only
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403

    data = request.json or {}
    tabs = data.get('visible_tabs', [])
    if not isinstance(tabs, list):
        return jsonify({'error': 'visible_tabs must be a list'}), 400

    allowed = set(GLOBAL_SETTINGS_TABS)
    tabs = [str(t) for t in tabs if str(t) in allowed]
    if not tabs:
        tabs = list(DEFAULT_VISIBLE_TABS)

    ok = set_noc_setting('visible_tabs', json.dumps(tabs))
    if not ok:
        return jsonify({'success': False, 'error': 'Database error'}), 500
    return jsonify({'success': True, 'visible_tabs': tabs})


@app.route('/api/settings/ports', methods=['GET', 'POST'], strict_slashes=False)
@login_required
def api_port_settings():
    port_map = {
        'api_port': int(getattr(_cfg, 'API_PORT', 5000)),
        'https_port': int(getattr(_cfg, 'HTTPS_PORT', 5443)),
        'snmp_port': int(getattr(_cfg, 'SNMP_PORT', 162)),
        'syslog_port': int(getattr(_cfg, 'SYSLOG_PORT', 5141)),
        'tftp_port': int(getattr(_cfg, 'TFTP_PORT', 69)),
    }
    if request.method == 'GET':
        return jsonify(port_map, managed_by_compose=_cfg.CONTAINER_MODE)

    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403

    if _cfg.CONTAINER_MODE:
        return jsonify({'error': 'Change published ports in the Compose configuration.'}), 409

    data = request.json or {}
    updates = {}
    field_to_cfg = {
        'api_port': 'API_PORT',
        'https_port': 'HTTPS_PORT',
        'snmp_port': 'SNMP_PORT',
        'syslog_port': 'SYSLOG_PORT',
        'tftp_port': 'TFTP_PORT',
    }
    for field, cfg_key in field_to_cfg.items():
        try:
            value = int(data.get(field, port_map[field]))
        except Exception:
            return jsonify({'error': f'Invalid value for {field}'}), 400
        if value < 1 or value > 65535:
            return jsonify({'error': f'{field} must be between 1 and 65535'}), 400
        updates[cfg_key] = value

    try:
        _update_config_ports(updates)
    except RuntimeError as e:
        return jsonify({'success': False, 'error': str(e)}), 500

    return jsonify({
        'success': True,
        'restart_required': True,
        'message': 'Ports saved to noc_config.py. Restart SimpleNOC to use the new ports.',
        'api_port': updates['API_PORT'],
        'https_port': updates['HTTPS_PORT'],
        'snmp_port': updates['SNMP_PORT'],
        'syslog_port': updates['SYSLOG_PORT'],
        'tftp_port': updates['TFTP_PORT'],
    })


@app.route('/api/settings/storage_stats', methods=['GET'])
@login_required
def api_storage_stats():
    # Row counts + oldest/newest timestamps for each retention-managed dataset.
    items = []
    for table_name, column_name, _retention_days in get_retention_policies():
        if table_name == 'account_activity' and session.get('role') != 'admin':
            continue
        try:
            rows = query_db(
                AUTH_DB,
                f"SELECT COUNT(*) AS count, MIN({column_name}) AS oldest, MAX({column_name}) AS newest FROM {table_name}",
            )
            size_rows = query_db(AUTH_DB, f"SELECT pg_total_relation_size('{table_name}') AS size_bytes")
            r = rows[0] if rows else {}
            s = size_rows[0] if size_rows else {}
            size_mb = f"{s.get('size_bytes', 0) / (1024 * 1024):.1f} MB" if s.get('size_bytes') is not None else "0.0 MB"
            items.append({
                'table': table_name,
                'column': column_name,
                'count': int(r.get('count') or 0),
                'size_mb': size_mb,
                'oldest': r.get('oldest'),
                'newest': r.get('newest'),
            })

        except Exception as e:
            items.append({
                'table': table_name,
                'column': column_name,
                'count': 0,
                'oldest': None,
                'newest': None,
                'error': str(e),
            })
    return jsonify({'items': items})

@app.route('/api/settings/security', methods=['GET', 'POST'], strict_slashes=False)
@login_required
def api_security_settings():
    if request.method == 'GET':
        return jsonify({'session_timeout_minutes': _get_session_timeout_minutes()})
    d = request.json or {}
    try:
        m = int(d.get('session_timeout_minutes') or 0)
    except Exception:
        m = 0
    if m not in (10, 30, 60):
        return jsonify({'error': 'Invalid session_timeout_minutes'}), 400
    ok = set_noc_setting('session_timeout_minutes', str(m))
    if not ok:
        return jsonify({'success': False, 'error': 'Database error'}), 500
    return jsonify({'success': True, 'session_timeout_minutes': m})


# ── SYSTEM MONITORING & HEALTH ───────────────────────────────────────────────
def _get_dir_size_bytes(path):
    total = 0
    try:
        if os.path.exists(path):
            for root, _, files in os.walk(path):
                for f in files:
                    fp = os.path.join(root, f)
                    try:
                        total += os.path.getsize(fp)
                    except Exception:
                        pass
    except Exception:
        pass
    return total

def _get_postgres_db_size():
    try:
        rows = query_db(AUTH_DB, "SELECT pg_database_size(current_database()) AS size_bytes")
        if rows and rows[0].get('size_bytes') is not None:
            return int(rows[0]['size_bytes'])
    except Exception:
        pass
    return 0

def _get_service_heartbeats():
    heartbeats = {}
    services_log_map = {
        'api': ['API_and_Dashboard.log', 'api.log'],
        'snmp': ['SNMP_Trap_Receiver.log', 'snmp.log'],
        'syslog': ['Syslog_Server.log', 'syslog.log'],
        'tftp': ['TFTP_Server.log', 'tftp.log'],
    }
    for svc, log_files in services_log_map.items():
        latest_hb = None
        for lf in log_files:
            lp = os.path.join(LOGS_DIR, lf)
            if os.path.exists(lp):
                try:
                    with open(lp, 'r', encoding='utf-8', errors='replace') as f:
                        lines = deque(f, maxlen=80)
                        for line in reversed(lines):
                            if '[HEARTBEAT]' in line or 'is running healthy' in line:
                                m = re.search(r'\[(.*?)\]', line)
                                latest_hb = m.group(1) if m else line.strip()
                                break
                except Exception:
                    pass
            if latest_hb:
                break
        heartbeats[svc] = latest_hb
    return heartbeats

def _find_script_processes():
    now = time.time()
    proc_info = {
        'api': {'running': True, 'pid': os.getpid(), 'cpu_percent': 0.0, 'memory_mb': 0.0, 'uptime_sec': int(now - APP_START_TIME)},
        'snmp': {'running': False, 'pid': None, 'cpu_percent': 0.0, 'memory_mb': 0.0, 'uptime_sec': 0},
        'syslog': {'running': False, 'pid': None, 'cpu_percent': 0.0, 'memory_mb': 0.0, 'uptime_sec': 0},
        'tftp': {'running': False, 'pid': None, 'cpu_percent': 0.0, 'memory_mb': 0.0, 'uptime_sec': 0},
    }
    if not _PSUTIL_AVAILABLE:
        return proc_info

    try:
        for p in psutil.process_iter(['pid', 'name', 'cmdline', 'create_time', 'memory_info']):
            try:
                cmd_list = p.info.get('cmdline') or []
                cmd = ' '.join(cmd_list).lower()
                pname = (p.info.get('name') or '').lower()
                if not cmd or ('python' not in pname and 'python' not in cmd):
                    continue
                ctime = p.info.get('create_time') or now
                up_sec = max(0, int(now - ctime))
                mem_info = p.info.get('memory_info')
                mem_mb = (mem_info.rss / (1024 * 1024)) if mem_info else 0.0
                
                if 'trap_receiver.py' in cmd:
                    proc_info['snmp'] = {'running': True, 'pid': p.pid, 'cpu_percent': round(p.cpu_percent(interval=None), 1), 'memory_mb': round(mem_mb, 1), 'uptime_sec': up_sec}
                elif 'syslog_server.py' in cmd:
                    proc_info['syslog'] = {'running': True, 'pid': p.pid, 'cpu_percent': round(p.cpu_percent(interval=None), 1), 'memory_mb': round(mem_mb, 1), 'uptime_sec': up_sec}
                elif 'tftp_server.py' in cmd:
                    proc_info['tftp'] = {'running': True, 'pid': p.pid, 'cpu_percent': round(p.cpu_percent(interval=None), 1), 'memory_mb': round(mem_mb, 1), 'uptime_sec': up_sec}
                elif p.pid == os.getpid() or ('api.py' in cmd and p.pid != proc_info['api']['pid']):
                    proc_info['api'] = {'running': True, 'pid': p.pid, 'cpu_percent': round(p.cpu_percent(interval=None), 1), 'memory_mb': round(mem_mb, 1), 'uptime_sec': int(now - APP_START_TIME)}
            except (psutil.NoSuchProcess, psutil.AccessDenied, Exception):
                continue
    except Exception as e:
        print(f"[SYSTEM] Process scan error: {e}")

    return proc_info

def _collect_system_metrics():
    global _LAST_NET_IO, _LAST_NET_TIME
    now = time.time()
    now_iso = datetime.datetime.now().strftime('%H:%M:%S')
    
    sys_cpu = 0.0
    app_cpu = 0.0
    sys_mem_pct = 0.0
    sys_mem_total_mb = 0.0
    sys_mem_used_mb = 0.0
    sys_mem_free_mb = 0.0
    app_mem_mb = 0.0
    
    if _PSUTIL_AVAILABLE:
        try:
            sys_cpu = round(psutil.cpu_percent(interval=None), 1)
            cur_proc = psutil.Process(os.getpid())
            app_cpu = round(cur_proc.cpu_percent(interval=None), 1)
            mem = psutil.virtual_memory()
            sys_mem_pct = round(mem.percent, 1)
            sys_mem_total_mb = round(mem.total / (1024 * 1024), 1)
            sys_mem_used_mb = round(mem.used / (1024 * 1024), 1)
            sys_mem_free_mb = round(mem.available / (1024 * 1024), 1)
            app_mem_mb = round(cur_proc.memory_info().rss / (1024 * 1024), 1)
        except Exception:
            pass
            
    net_in_rate_kb = 0.0
    net_out_rate_kb = 0.0
    net_bytes_sent = 0
    net_bytes_recv = 0
    net_packets_sent = 0
    net_packets_recv = 0
    
    if _PSUTIL_AVAILABLE:
        try:
            net_io = psutil.net_io_counters()
            net_bytes_sent = net_io.bytes_sent
            net_bytes_recv = net_io.bytes_recv
            net_packets_sent = net_io.packets_sent
            net_packets_recv = net_io.packets_recv
            
            if _LAST_NET_IO and _LAST_NET_TIME and (now - _LAST_NET_TIME) > 0:
                dt = now - _LAST_NET_TIME
                net_in_rate_kb = round(max(0, (net_io.bytes_recv - _LAST_NET_IO.bytes_recv) / (1024 * dt)), 1)
                net_out_rate_kb = round(max(0, (net_io.bytes_sent - _LAST_NET_IO.bytes_sent) / (1024 * dt)), 1)
            _LAST_NET_IO = net_io
            _LAST_NET_TIME = now
        except Exception:
            pass
            
    sample = {
        'time': now_iso,
        'timestamp': now,
        'sys_cpu': sys_cpu,
        'app_cpu': app_cpu,
        'sys_mem_pct': sys_mem_pct,
        'sys_mem_total_mb': sys_mem_total_mb,
        'sys_mem_used_mb': sys_mem_used_mb,
        'sys_mem_free_mb': sys_mem_free_mb,
        'app_mem_mb': app_mem_mb,
        'app_ram_mb': app_mem_mb,
        'net_in_rate': net_in_rate_kb,
        'net_out_rate': net_out_rate_kb,
        'net_in_rate_kb': net_in_rate_kb,
        'net_out_rate_kb': net_out_rate_kb,
        'net_bytes_sent': net_bytes_sent,
        'net_bytes_recv': net_bytes_recv,
        'net_packets_sent': net_packets_sent,
        'net_packets_recv': net_packets_recv,
    }
    _METRICS_HISTORY.append(sample)
    return sample

def _metrics_collector_worker():
    if _PSUTIL_AVAILABLE:
        try:
            psutil.cpu_percent(interval=None)
            cur_proc = psutil.Process(os.getpid())
            cur_proc.cpu_percent(interval=None)
        except Exception:
            pass
    time.sleep(1)
    while True:
        try:
            _collect_system_metrics()
        except Exception:
            pass
        time.sleep(5)

threading.Thread(target=_metrics_collector_worker, daemon=True, name="metrics-collector").start()

def _restart_single_service(service_name):
    script_map = {
        'snmp': 'trap_receiver.py',
        'syslog': 'syslog_server.py',
        'tftp': 'tftp_server.py'
    }
    script = script_map.get(service_name)
    if not script:
        return False, "Unknown service name"
    
    if _PSUTIL_AVAILABLE:
        for p in psutil.process_iter(['pid', 'cmdline']):
            try:
                cmd = ' '.join(p.info.get('cmdline') or []).lower()
                if script.lower() in cmd:
                    p.terminate()
                    try:
                        p.wait(timeout=2)
                    except Exception:
                        try: p.kill()
                        except Exception: pass
            except Exception:
                pass
    
    py_exe = sys.executable
    script_path = os.path.join(BASE_DIR, script)
    log_file = os.path.join(LOGS_DIR, f"{service_name}.log")
    os.makedirs(LOGS_DIR, exist_ok=True)
    _cfg.trim_log_file_if_needed(log_file)
    kwargs = {}
    if sys.platform == 'win32':
        kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW
    proc = subprocess.Popen(
        [py_exe, '-u', script_path], cwd=BASE_DIR,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kwargs
    )
    _cfg.pipe_process_output_to_log(proc, log_file)
    return True, f"{service_name.upper()} service restarted successfully."

def _restart_all_app():
    def _do_restart():
        time.sleep(1.5)
        launcher_path = os.path.join(BASE_DIR, 'launcher.pyw')
        start_bat = os.path.join(BASE_DIR, 'START_NOC.bat')
        api_path = os.path.join(BASE_DIR, 'api.py')
        
        if _PSUTIL_AVAILABLE:
            for p in psutil.process_iter(['pid', 'cmdline']):
                try:
                    if p.pid == os.getpid():
                        continue
                    cmd = ' '.join(p.info.get('cmdline') or []).lower()
                    if any(s in cmd for s in ('trap_receiver.py', 'syslog_server.py', 'tftp_server.py', 'launcher.pyw')):
                        p.terminate()
                except Exception:
                    pass
        
        kwargs = {}
        if sys.platform == 'win32':
            flags = subprocess.CREATE_NO_WINDOW
            if hasattr(subprocess, 'DETACHED_PROCESS'):
                flags |= subprocess.DETACHED_PROCESS
            kwargs['creationflags'] = flags
        
        if os.path.exists(launcher_path):
            subprocess.Popen([sys.executable, launcher_path], cwd=BASE_DIR, **kwargs)
        elif os.path.exists(start_bat):
            subprocess.Popen(['cmd.exe', '/c', start_bat], cwd=BASE_DIR, **kwargs)
        else:
            subprocess.Popen([sys.executable, api_path], cwd=BASE_DIR, **kwargs)
            for sc in ['trap_receiver.py', 'syslog_server.py', 'tftp_server.py']:
                p_path = os.path.join(BASE_DIR, sc)
                if os.path.exists(p_path):
                    subprocess.Popen([sys.executable, p_path], cwd=BASE_DIR, **kwargs)
        
        time.sleep(0.5)
        os._exit(0)
        
    threading.Thread(target=_do_restart, daemon=False).start()

def _shutdown_all_app():
    def _do_shutdown():
        time.sleep(1.2)
        if _PSUTIL_AVAILABLE:
            for p in psutil.process_iter(['pid', 'cmdline']):
                try:
                    if p.pid == os.getpid():
                        continue
                    cmd = ' '.join(p.info.get('cmdline') or []).lower()
                    if any(s in cmd for s in ('trap_receiver.py', 'syslog_server.py', 'tftp_server.py', 'launcher.pyw', 'api.py')):
                        p.terminate()
                except Exception:
                    pass
        time.sleep(0.5)
        os._exit(0)
    threading.Thread(target=_do_shutdown, daemon=False).start()

@app.route('/api/health')
def health_check():
    return jsonify({'status': 'ok', 'version': APP_VERSION, 'timestamp': datetime.datetime.now().isoformat()})

@app.route('/api/ready')
def readiness_check():
    ready = _cfg.database_ready()
    return jsonify({'ready': ready}), 200 if ready else 503

@app.route('/api/system/metrics_history')
@login_required
def api_metrics_history():
    return jsonify(list(_METRICS_HISTORY))

@app.route('/api/system/health_detailed')
@login_required
def api_health_detailed():
    latest_sample = _collect_system_metrics()
    proc_info = _find_script_processes()
    heartbeats = _get_service_heartbeats()
    if _cfg.CONTAINER_MODE:
        for service in ('snmp', 'syslog', 'tftp'):
            try:
                checked_at = os.path.getmtime(os.path.join(_cfg.SERVICE_STATE_DIR, service))
            except OSError:
                continue
            proc_info[service]['running'] = time.time() - checked_at <= 35
            heartbeats[service] = datetime.datetime.fromtimestamp(checked_at).isoformat()
    
    # Check DB Connection
    db_conn = get_db_connection()
    db_connected = bool(db_conn)
    if db_conn:
        try: db_conn.close()
        except Exception: pass
        
    # Check Disk & App Storage
    import shutil
    drive_total_gb = 0.0; drive_used_gb = 0.0; drive_free_gb = 0.0; drive_free_pct = 0.0
    try:
        dt, du, df = shutil.disk_usage(BASE_DIR)
        drive_total_gb = round(dt / (1024**3), 2)
        drive_used_gb = round(du / (1024**3), 2)
        drive_free_gb = round(df / (1024**3), 2)
        drive_free_pct = round((df / dt) * 100, 1) if dt > 0 else 0.0
    except Exception:
        pass
        
    db_size_bytes = _get_postgres_db_size()
    logs_size_bytes = _get_dir_size_bytes(LOGS_DIR)
    backups_size_bytes = _get_dir_size_bytes(BACKUP_DIR)
    data_size_bytes = _get_dir_size_bytes(DATA_DIR)
    total_app_storage_mb = round((db_size_bytes + logs_size_bytes + backups_size_bytes + data_size_bytes) / (1024 * 1024), 2)
    
    # Port changes detection
    current_ports = {
        'api_port': int(getattr(_cfg, 'API_PORT', 5000)),
        'https_port': int(getattr(_cfg, 'HTTPS_PORT', 5443)),
        'snmp_port': int(getattr(_cfg, 'SNMP_PORT', 162)),
        'syslog_port': int(getattr(_cfg, 'SYSLOG_PORT', 5141)),
        'tftp_port': int(getattr(_cfg, 'TFTP_PORT', 69)),
    }
    ports_changed = any(current_ports[k] != INITIAL_PORTS.get(k) for k in current_ports)
    
    # Services status breakdown
    services = [
        {
            'key': 'api',
            'name': 'API and Dashboard Server',
            'script': 'api.py',
            'port': f"HTTP {current_ports['api_port']}" if _cfg.CONTAINER_MODE else
                    f"HTTP {current_ports['api_port']} / HTTPS {current_ports['https_port']}",
            'protocol': 'TCP',
            'running': proc_info['api']['running'],
            'pid': proc_info['api']['pid'],
            'cpu_percent': proc_info['api']['cpu_percent'],
            'memory_mb': proc_info['api']['memory_mb'],
            'uptime_sec': proc_info['api']['uptime_sec'],
            'last_heartbeat': heartbeats.get('api'),
            'status': 'healthy' if proc_info['api']['running'] else 'stopped',
        },
        {
            'key': 'snmp',
            'name': 'SNMP Trap Receiver',
            'script': 'trap_receiver.py',
            'port': str(current_ports['snmp_port']),
            'protocol': 'UDP',
            'running': proc_info['snmp']['running'],
            'pid': proc_info['snmp']['pid'],
            'cpu_percent': proc_info['snmp']['cpu_percent'],
            'memory_mb': proc_info['snmp']['memory_mb'],
            'uptime_sec': proc_info['snmp']['uptime_sec'],
            'last_heartbeat': heartbeats.get('snmp'),
            'status': 'healthy' if proc_info['snmp']['running'] else 'stopped',
        },
        {
            'key': 'syslog',
            'name': 'Syslog Server',
            'script': 'syslog_server.py',
            'port': str(current_ports['syslog_port']),
            'protocol': 'UDP',
            'running': proc_info['syslog']['running'],
            'pid': proc_info['syslog']['pid'],
            'cpu_percent': proc_info['syslog']['cpu_percent'],
            'memory_mb': proc_info['syslog']['memory_mb'],
            'uptime_sec': proc_info['syslog']['uptime_sec'],
            'last_heartbeat': heartbeats.get('syslog'),
            'status': 'healthy' if proc_info['syslog']['running'] else 'stopped',
        },
        {
            'key': 'tftp',
            'name': 'TFTP Server',
            'script': 'tftp_server.py',
            'port': str(current_ports['tftp_port']),
            'protocol': 'UDP',
            'running': proc_info['tftp']['running'],
            'pid': proc_info['tftp']['pid'],
            'cpu_percent': proc_info['tftp']['cpu_percent'],
            'memory_mb': proc_info['tftp']['memory_mb'],
            'uptime_sec': proc_info['tftp']['uptime_sec'],
            'last_heartbeat': heartbeats.get('tftp'),
            'status': 'healthy' if proc_info['tftp']['running'] else 'stopped',
        },
        {
            'key': 'postgres',
            'name': 'PostgreSQL Database',
            'script': 'PostgreSQL Server',
            'port': str(_cfg.POSTGRES_CONFIG.get('port', 5432)),
            'protocol': 'TCP',
            'running': db_connected,
            'pid': None,
            'cpu_percent': 0.0,
            'memory_mb': 0.0,
            'uptime_sec': int(time.time() - APP_START_TIME),
            'last_heartbeat': 'Database Connected' if db_connected else 'Connection Failed',
            'status': 'healthy' if db_connected else 'down',
        }
    ]
    
    # Entity Counts
    counts = {}
    try:
        t_row = query_db(TRAP_DB, "SELECT COUNT(*) as count FROM traps")
        counts['traps'] = t_row[0]['count'] if t_row else 0
        s_row = query_db(SYSLOG_DB, "SELECT COUNT(*) as count FROM syslog")
        counts['syslog'] = s_row[0]['count'] if s_row else 0
        p_row = query_db(PING_DB, "SELECT COUNT(*) as count FROM ping_targets WHERE enabled=1")
        counts['ping_targets'] = p_row[0]['count'] if p_row else 0
        tf_row = query_db(TFTP_DB, "SELECT COUNT(*) as count FROM tftp_files")
        counts['tftp_files'] = tf_row[0]['count'] if tf_row else 0
        olt_row = query_db(OLT_DB, "SELECT COUNT(*) as count FROM olt_profiles")
        counts['olt_profiles'] = olt_row[0]['count'] if olt_row else 0
        al_row = query_db(AUTH_DB, "SELECT COUNT(*) as count FROM alert_rules WHERE enabled=1")
        counts['alert_rules'] = al_row[0]['count'] if al_row else 0
    except Exception:
        pass

    # Diagnostic Analyzer
    issues = []
    advisories = []
    needs_restart = False
    restart_target = None
    
    if not db_connected:
        issues.append("PostgreSQL database connection is down. Verify PostgreSQL service status.")
        needs_restart = True
        restart_target = "all"
        
    stopped_svcs = [
        s['name'] for s in services
        if s['key'] != 'postgres' and not s['running']
        and (not _cfg.CONTAINER_MODE or s['key'] == 'api' or s['last_heartbeat'])
    ]
    if stopped_svcs:
        issues.append(f"{', '.join(stopped_svcs)} {'is' if len(stopped_svcs) == 1 else 'are'} currently stopped.")
        if not needs_restart:
            needs_restart = True
            restart_target = 'all' if len(stopped_svcs) > 1 else services[[s['name'] for s in services].index(stopped_svcs[0])]['key']
            
    if ports_changed:
        issues.append("Server ports were modified in Settings. An application restart is required to bind to the new ports.")
        needs_restart = True
        restart_target = "all"
        
    app_mem = latest_sample.get('app_mem_mb', 0)
    if app_mem > 1500:
        issues.append(f"Elevated memory usage detected ({app_mem:.0f} MB). App restart recommended.")
        if not needs_restart:
            needs_restart = True
            restart_target = "all"
            
    uptime_days = int((time.time() - APP_START_TIME) / 86400)
    if uptime_days >= 30:
        advisories.append(f"Continuous 24/7 uptime active ({uptime_days} days). System is operating normally.")
        
    if not issues:
        verdict = ("The dashboard, PostgreSQL, and active collectors are healthy." if _cfg.CONTAINER_MODE
                   else "All SimpleNOC background services, collectors, and PostgreSQL database are running optimally. No restart required.")
        overall_health = "optimal"
    else:
        verdict = " | ".join(issues)
        overall_health = "critical" if not db_connected else "warning"
        
    uptime_sec = int(time.time() - APP_START_TIME)
    uptime_days = uptime_sec // 86400
    uptime_hours = (uptime_sec % 86400) // 3600
    uptime_mins = (uptime_sec % 3600) // 60
    uptime_formatted = f"{uptime_days}d {uptime_hours}h {uptime_mins}m" if uptime_days > 0 else f"{uptime_hours}h {uptime_mins}m"

    headline = "System Optimal" if overall_health == "optimal" else ("System Warning" if overall_health == "warning" else "Action Required")
    
    diagnostics = {
        'headline': headline,
        'overall_health': overall_health,
        'overall_status': overall_health,
        'needs_restart': needs_restart and not _cfg.CONTAINER_MODE,
        'restart_target': restart_target or 'all',
        'verdict': verdict,
        'issues': issues,
        'advisories': advisories,
        'ports_changed': ports_changed,
    }
    
    # Total App Process Memory
    total_app_mem_mb = sum(s['memory_mb'] for s in services if s.get('memory_mb'))
    if total_app_mem_mb < app_mem:
        total_app_mem_mb = app_mem

    services_dict = {}
    for s in services:
        k = s['key']
        services_dict[k] = {
            'key': k,
            'name': s['name'],
            'script': s['script'],
            'port': s['port'],
            'protocol': s['protocol'],
            'running': s['running'],
            'pids': [s['pid']] if s.get('pid') else [],
            'cpu_percent': s.get('cpu_percent', 0.0),
            'memory_rss_mb': s.get('memory_mb', 0.0),
            'memory_mb': s.get('memory_mb', 0.0),
            'uptime_sec': s.get('uptime_sec', 0),
            'uptime_formatted': f"{s.get('uptime_sec', 0)//60}m" if s.get('uptime_sec') else ('Active' if s['running'] else '—'),
            'last_heartbeat': s.get('last_heartbeat'),
            'last_heartbeat_ago': str(s.get('last_heartbeat') or '—'),
            'status': s.get('status', 'healthy')
        }

    counts_formatted = {
        'traps': counts.get('traps', 0),
        'syslog': counts.get('syslog', 0),
        'ping_targets': counts.get('ping_targets', 0),
        'tftp_files': counts.get('tftp_files', 0),
        'tftp_backups': counts.get('tftp_files', 0),
        'olt_profiles': counts.get('olt_profiles', 0),
        'alert_rules': counts.get('alert_rules', 0),
    }
        
    return jsonify({
        'version': APP_VERSION,
        'managed_by_compose': _cfg.CONTAINER_MODE,
        'uptime_sec': uptime_sec,
        'uptime': {
            'seconds': uptime_sec,
            'formatted': uptime_formatted,
        },
        'hostname': platform.node(),
        'os': f"{platform.system()} {platform.release()}",
        'python_version': platform.python_version(),
        'threads_active': threading.active_count(),
        'overall_status': overall_health,
        'diagnostic': diagnostics,
        'diagnostics': diagnostics,
        'system': {
            'hostname': platform.node(),
            'os': f"{platform.system()} {platform.release()}",
            'cpu_count': os.cpu_count() or 1,
            'cpu_percent': latest_sample.get('sys_cpu', 0.0),
            'memory_percent': latest_sample.get('sys_mem_pct', 0.0),
            'memory_total_mb': latest_sample.get('sys_mem_total_mb', 0.0),
            'memory_used_mb': latest_sample.get('sys_mem_used_mb', 0.0),
            'memory_available_mb': latest_sample.get('sys_mem_free_mb', 0.0),
        },
        'process': {
            'pid': os.getpid(),
            'python_version': platform.python_version(),
            'threads_count': threading.active_count(),
            'cpu_percent': latest_sample.get('app_cpu', 0.0),
            'memory_rss_mb': round(total_app_mem_mb, 1),
        },
        'disk': {
            'drive_total_gb': drive_total_gb,
            'drive_used_gb': drive_used_gb,
            'drive_free_gb': drive_free_gb,
            'drive_percent_free': drive_free_pct,
            'postgres_db_mb': round(db_size_bytes / (1024 * 1024), 2),
            'logs_size_mb': round(logs_size_bytes / (1024 * 1024), 2),
            'backups_size_mb': round(backups_size_bytes / (1024 * 1024), 2),
            'data_size_mb': round(data_size_bytes / (1024 * 1024), 2),
            'app_total_mb': total_app_storage_mb,
            'app_storage_mb': total_app_storage_mb,
        },
        'network': {
            'net_in_rate_kb': latest_sample.get('net_in_rate_kb', 0.0),
            'net_out_rate_kb': latest_sample.get('net_out_rate_kb', 0.0),
            'bytes_sent': latest_sample.get('net_bytes_sent', 0),
            'bytes_recv': latest_sample.get('net_bytes_recv', 0),
            'packets_sent': latest_sample.get('net_packets_sent', 0),
            'packets_recv': latest_sample.get('net_packets_recv', 0),
        },
        'resources': {
            'cpu': {
                'system_percent': latest_sample.get('sys_cpu', 0.0),
                'app_percent': latest_sample.get('app_cpu', 0.0),
            },
            'memory': {
                'system_percent': latest_sample.get('sys_mem_pct', 0.0),
                'system_total_mb': latest_sample.get('sys_mem_total_mb', 0.0),
                'system_used_mb': latest_sample.get('sys_mem_used_mb', 0.0),
                'system_free_mb': latest_sample.get('sys_mem_free_mb', 0.0),
                'app_rss_mb': round(total_app_mem_mb, 1),
                'app_percent': round((total_app_mem_mb / latest_sample['sys_mem_total_mb'] * 100), 2) if latest_sample.get('sys_mem_total_mb') else 0.0,
            },
            'disk': {
                'drive_total_gb': drive_total_gb,
                'drive_used_gb': drive_used_gb,
                'drive_free_gb': drive_free_gb,
                'drive_free_pct': drive_free_pct,
                'app_db_size_mb': round(db_size_bytes / (1024 * 1024), 2),
                'app_logs_size_mb': round(logs_size_bytes / (1024 * 1024), 2),
                'app_backups_size_mb': round(backups_size_bytes / (1024 * 1024), 2),
                'app_data_size_mb': round(data_size_bytes / (1024 * 1024), 2),
                'total_app_storage_mb': total_app_storage_mb,
            },
            'network': {
                'bytes_sent': latest_sample.get('net_bytes_sent', 0),
                'bytes_recv': latest_sample.get('net_bytes_recv', 0),
                'packets_sent': latest_sample.get('net_packets_sent', 0),
                'packets_recv': latest_sample.get('net_packets_recv', 0),
                'in_rate_kb': latest_sample.get('net_in_rate_kb', 0.0),
                'out_rate_kb': latest_sample.get('net_out_rate_kb', 0.0),
            }
        },
        'services': services_dict,
        'services_list': services,
        'counts': counts_formatted,
        'latest_metrics': latest_sample,
        'metrics_history': list(_METRICS_HISTORY),
    })

@app.route('/api/system/restart', methods=['POST'])
@login_required
def api_system_restart():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    if _cfg.CONTAINER_MODE:
        return jsonify({'error': 'Restart services with Docker Compose.'}), 409
    d = request.json or {}
    target = (d.get('target') or 'all').strip().lower()
    
    if target in ('all', 'api', 'app'):
        _restart_all_app()
        return jsonify({
            'success': True,
            'target': 'all',
            'reconnecting_in': 6,
            'message': 'SimpleNOC application stack is restarting. Automatic reconnection will occur shortly.'
        })
    elif target in ('snmp', 'syslog', 'tftp'):
        ok, msg = _restart_single_service(target)
        if ok:
            return jsonify({'success': True, 'target': target, 'message': msg})
        else:
            return jsonify({'success': False, 'error': msg}), 400
    else:
        return jsonify({'error': f'Invalid restart target: {target}'}), 400

@app.route('/api/system/shutdown', methods=['POST'])
@login_required
def api_system_shutdown():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    if _cfg.CONTAINER_MODE:
        return jsonify({'error': 'Stop services with Docker Compose.'}), 409
    _shutdown_all_app()
    return jsonify({
        'success': True,
        'message': 'SimpleNOC application is shutting down all services.'
    })

@app.route('/api/system/service_action', methods=['POST'])
@login_required
def api_system_service_action():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    if _cfg.CONTAINER_MODE:
        return jsonify({'error': 'Manage services with Docker Compose.'}), 409
    d = request.json or {}
    action = (d.get('action') or '').strip().lower()
    service = (d.get('service') or '').strip().lower()
    
    if service not in ('snmp', 'syslog', 'tftp', 'api', 'all'):
        return jsonify({'error': 'Invalid service'}), 400
        
    if action == 'restart':
        if service in ('all', 'api'):
            _restart_all_app()
            return jsonify({'success': True, 'target': 'all', 'reconnecting_in': 6, 'message': 'Restarting SimpleNOC...'})
        else:
            ok, msg = _restart_single_service(service)
            return jsonify({'success': ok, 'message': msg})
    elif action == 'stop':
        if service in ('all', 'api'):
            _shutdown_all_app()
            return jsonify({'success': True, 'message': 'Shutting down SimpleNOC...'})
        else:
            script_map = {'snmp': 'trap_receiver.py', 'syslog': 'syslog_server.py', 'tftp': 'tftp_server.py'}
            script = script_map.get(service)
            if _PSUTIL_AVAILABLE and script:
                for p in psutil.process_iter(['pid', 'cmdline']):
                    try:
                        cmd = ' '.join(p.info.get('cmdline') or []).lower()
                        if script.lower() in cmd:
                            p.terminate()
                    except Exception: pass
            return jsonify({'success': True, 'message': f'{service.upper()} service stopped.'})
    else:
        return jsonify({'error': 'Invalid action'}), 400

# ── DASHBOARD ─────────────────────────────────────────────────────────────────
@app.route('/')
@login_required
def index():
    return render_vue_index()

# ── LOGS (Dashboard viewer) ───────────────────────────────────────────────────
@app.route('/api/logs/list')
@login_required
def api_logs_list():
    try:
        os.makedirs(LOGS_DIR, exist_ok=True)
    except Exception:
        pass

    items = []
    try:
        for name in os.listdir(LOGS_DIR):
            if not name.lower().endswith('.log'):
                continue
            safe = os.path.basename(name)
            path = os.path.join(LOGS_DIR, safe)
            try:
                st = os.stat(path)
            except Exception:
                continue
            items.append({
                'name': safe,
                'size': int(getattr(st, 'st_size', 0) or 0),
                'mtime': datetime.datetime.fromtimestamp(getattr(st, 'st_mtime', time.time())).isoformat()
            })
    except Exception:
        items = []

    items.sort(key=lambda x: x.get('mtime', ''), reverse=True)
    return jsonify(items)


@app.route('/api/logs/read')
@login_required
def api_logs_read():
    name = (request.args.get('name') or '').strip()
    try:
        tail = int(request.args.get('tail') or 500)
    except Exception:
        tail = 500
    tail = min(max(tail, 50), 5000)

    if not name:
        return jsonify({'error': 'name required'}), 400
    safe = os.path.basename(name)
    if safe != name or not safe.lower().endswith('.log'):
        return jsonify({'error': 'invalid log name'}), 400

    path = os.path.abspath(os.path.join(LOGS_DIR, safe))
    logs_root = os.path.abspath(LOGS_DIR)
    if not path.startswith(logs_root):
        return jsonify({'error': 'invalid path'}), 400
    if not os.path.exists(path):
        return jsonify({'error': 'log not found'}), 404

    lines = deque(maxlen=tail)
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            for line in f:
                lines.append(line.rstrip('\n'))
    except Exception as e:
        return jsonify({'error': str(e)}), 500

    try:
        st = os.stat(path)
        meta = {
            'name': safe,
            'size': int(getattr(st, 'st_size', 0) or 0),
            'mtime': datetime.datetime.fromtimestamp(getattr(st, 'st_mtime', time.time())).isoformat()
        }
    except Exception:
        meta = {'name': safe}

    return jsonify({'meta': meta, 'tail': tail, 'lines': list(lines)})

# ── SNMP TRAPS ────────────────────────────────────────────────────────────────
@app.route('/api/traps')
@login_required
def all_traps():
    return jsonify(query_db(TRAP_DB,
        "SELECT * FROM traps ORDER BY timestamp DESC LIMIT 200"))

@app.route('/api/traps/summary')
@login_required
def trap_summary():
    return jsonify(query_db(TRAP_DB,
        "SELECT olt_mac,olt_id,COUNT(*) as count FROM traps GROUP BY olt_mac ORDER BY count DESC"))

# ── SNMP DEVICES ──────────────────────────────────────────────────────────────
@app.route('/api/devices')
@login_required
def get_devices():
    return jsonify(query_db(TRAP_DB,
        "SELECT * FROM devices ORDER BY status,last_seen DESC"))

@app.route('/api/devices/rename', methods=['POST'])
@login_required
def rename_device():
    d = request.json
    if not d.get('olt_mac') or not d.get('name'):
        return jsonify({'error': 'olt_mac and name required'}), 400
    execute_db(TRAP_DB, "UPDATE devices SET name=? WHERE olt_mac=?", (d['name'], d['olt_mac']))
    return jsonify({'success': True})

# ── EVENTS ────────────────────────────────────────────────────────────────────
@app.route('/api/events')
@login_required
def all_events():
    return jsonify(query_db(TRAP_DB,
        "SELECT * FROM events ORDER BY timestamp DESC LIMIT 200"))

@app.route('/api/events/summary')
@login_required
def events_summary():
    return jsonify(query_db(TRAP_DB,
        "SELECT alarm_name,COUNT(*) as count FROM events GROUP BY alarm_name ORDER BY count DESC"))

# ── SYSLOG ────────────────────────────────────────────────────────────────────
@app.route('/api/syslog')
@login_required
def all_syslog():
    h = request.args.get('olt_hostname')
    if h:
        return jsonify(query_db(SYSLOG_DB,
            "SELECT * FROM syslog WHERE olt_hostname=? AND olt_hostname IN (SELECT olt_hostname FROM syslog_devices WHERE authorized=1) ORDER BY timestamp DESC LIMIT 200", (h,)))
    return jsonify(query_db(SYSLOG_DB,
        "SELECT * FROM syslog WHERE olt_hostname IN (SELECT olt_hostname FROM syslog_devices WHERE authorized=1) ORDER BY timestamp DESC LIMIT 200"))

@app.route('/api/syslog/events')
@login_required
def syslog_events():
    # Only OLT-level events — uplink port changes and user logins
    sql = """SELECT * FROM syslog WHERE event_tag IN (
        'UPLINK_UP','UPLINK_DOWN',
        'USER_LOGIN','USER_LOGOUT','LOGIN_FAILED',
        'OLT_COLD_START','OLT_WARM_START','OLT_REBOOT',
        'CONFIG_CHANGE','CONFIG_SAVE')
        AND olt_hostname IN (SELECT olt_hostname FROM syslog_devices WHERE authorized=1)"""
    params = ()
    h = request.args.get('olt_hostname')
    if h:
        sql += " AND olt_hostname=?"
        params = (h,)
    try:
        limit = int(request.args.get('limit') or 200)
    except Exception:
        limit = 200
    try:
        offset = int(request.args.get('offset') or 0)
    except Exception:
        offset = 0
    limit = min(max(limit, 1), 500)
    offset = max(offset, 0)
    sql += " ORDER BY timestamp DESC LIMIT ? OFFSET ?"
    params = tuple(list(params) + [limit, offset])
    return jsonify(query_db(SYSLOG_DB, sql, params))

@app.route('/api/syslog/onu_events')
@login_required
def syslog_onu_events():
    # ONU-level events — kept separate
    sql = """SELECT * FROM syslog WHERE event_tag IN (
        'ONU_ONLINE','ONU_OFFLINE','ONU_DYING_GASP',
        'ONU_REGISTER','ONU_DEREGISTER','ONU_BIP8_ERR','ONU_LOS')
        AND olt_hostname IN (SELECT olt_hostname FROM syslog_devices WHERE authorized=1)"""
    params = ()
    h = request.args.get('olt_hostname')
    if h:
        sql += " AND olt_hostname=?"
        params = (h,)
    sql += " ORDER BY timestamp DESC LIMIT 200"
    return jsonify(query_db(SYSLOG_DB, sql, params))

@app.route('/api/syslog/summary')
@login_required
def syslog_summary():
    return jsonify(query_db(SYSLOG_DB,
        "SELECT event_tag,COUNT(*) as count FROM syslog WHERE olt_hostname IN (SELECT olt_hostname FROM syslog_devices WHERE authorized=1) GROUP BY event_tag ORDER BY count DESC"))

@app.route('/api/syslog/severity')
@login_required
def syslog_severity():
    return jsonify(query_db(SYSLOG_DB,
        "SELECT severity,severity_num,COUNT(*) as count FROM syslog WHERE olt_hostname IN (SELECT olt_hostname FROM syslog_devices WHERE authorized=1) GROUP BY severity,severity_num ORDER BY severity_num"))

# ── ONU HISTORY ───────────────────────────────────────────────────────────────
@app.route('/api/onu/history')
@login_required
def onu_history():
    sn = request.args.get('serial_no')
    if not sn:
        return jsonify({'error': 'serial_no required'}), 400
    if request.args.get('exact') == '1':
        ip = request.args.get('olt_ip', '')
        name = request.args.get('olt_name', '')
        return jsonify(query_db(OLT_DB, """
            SELECT * FROM onu_data
            WHERE LOWER(serial_no)=LOWER(?)
              AND COALESCE(olt_ip, '')=?
              AND COALESCE(olt_name, '')=?
            ORDER BY poll_time DESC NULLS LAST, id DESC LIMIT 100
        """, (sn, ip, name), raise_on_error=True))
    # Return last 100 snapshots for this ONU (case-insensitive partial match)
    sn_like = f"%{sn}%"
    return jsonify(query_db(OLT_DB,
        "SELECT * FROM onu_data WHERE serial_no ILIKE ? ORDER BY poll_time DESC LIMIT 100", (sn_like,)))

@app.route('/api/onu/serial_matches')
@login_required
def onu_serial_matches():
    serial = request.args.get('serial_no', '').strip()
    if not serial or len(serial) > 128:
        return jsonify({'error': 'Enter a serial or serial fragment up to 128 characters.'}), 400
    # Group before limiting so a frequently polled ONT cannot crowd out another OLT.
    matches = query_db(OLT_DB, """
        WITH matches AS (
            SELECT DISTINCT ON (LOWER(serial_no), COALESCE(olt_ip, ''), COALESCE(olt_name, ''))
                id, serial_no, olt_ip, olt_name, pon_port, onu_id, rx_power, poll_time
            FROM onu_data WHERE STRPOS(LOWER(serial_no), LOWER(?)) > 0
            ORDER BY LOWER(serial_no), COALESCE(olt_ip, ''), COALESCE(olt_name, ''),
                poll_time DESC NULLS LAST, id DESC
        )
        SELECT matches.*, p.website
        FROM matches LEFT JOIN ping_targets p ON p.ip=matches.olt_ip
        ORDER BY (LOWER(serial_no)=LOWER(?)) DESC, poll_time DESC NULLS LAST, id DESC LIMIT 201
    """, (serial, serial), raise_on_error=True)
    return jsonify({'matches': matches[:200], 'truncated': len(matches) > 200})

@app.route('/api/onu/live_status', methods=['POST'])
@login_required
def onu_live_status():
    """Fetch real-time status for a single ONT directly from the OLT.

    Payload:
        {
            "olt_name": "OLT_Mettur_RS_1",   # optional — used for profile lookup
            "olt_ip":   "192.168.0.20",       # optional — used if olt_name not found
            "pon_port": "1",                  # required
            "onu_id":   "23",                 # required
            "serial_no": "GPON0054d7b8"       # optional — written into onu_data row
        }
    """
    d = request.json or {}
    olt_name  = (d.get('olt_name') or '').strip()
    olt_ip    = (d.get('olt_ip')   or '').strip()
    pon_port  = str(d.get('pon_port') or '').strip()
    onu_id    = str(d.get('onu_id')   or '').strip()
    serial_no = (d.get('serial_no')   or '').strip()

    if not pon_port or not onu_id:
        return jsonify({'error': 'pon_port and onu_id are required'}), 400

    # A selected serial match is scoped to its OLT, even when profiles share a name.
    strict_olt = d.get('strict_olt') is True
    profile_rows = []
    if olt_name and (not strict_olt or not olt_ip):
        profile_rows = query_db(OLT_DB, "SELECT * FROM olt_profiles WHERE name=?", (olt_name,))
    if not profile_rows and olt_ip:
        profile_rows = query_db(OLT_DB, "SELECT * FROM olt_profiles WHERE ip=?", (olt_ip,))
        if strict_olt and len(profile_rows) > 1 and olt_name:
            profile_rows = [row for row in profile_rows if row['name'] == olt_name]
    if strict_olt and len(profile_rows) > 1:
        return jsonify({'error': 'More than one OLT profile matches this ONT.'}), 409

    if not profile_rows:
        return jsonify({'error': f'OLT profile not found for name="{olt_name}" ip="{olt_ip}"'}), 404

    profile = dict(profile_rows[0])

    try:
        from olt_connector import fetch_single_onu_live
        result = fetch_single_onu_live(profile, pon_port, onu_id, serial_no=serial_no)
        status_code = 200 if result.get('success') else 502
        return jsonify(result), status_code
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/onu/vlan_lookup', methods=['POST'])
@login_required
def onu_vlan_lookup():
    """Look up ONUs connected to a specific VLAN on an OLT.
    Payload: { "olt_id": 1, "olt_name": "OLT_1", "olt_ip": "192.168.0.20", "vlan_id": "100" }
    """
    d = request.json or {}
    olt_id   = d.get('olt_id')
    olt_name = (d.get('olt_name') or '').strip()
    olt_ip   = (d.get('olt_ip') or '').strip()
    vlan_id  = str(d.get('vlan_id') or '').strip()

    if not vlan_id:
        return jsonify({'error': 'vlan_id is required'}), 400

    profile_rows = []
    if olt_id:
        profile_rows = query_db(OLT_DB, "SELECT * FROM olt_profiles WHERE id=?", (olt_id,))
    if not profile_rows and olt_name:
        profile_rows = query_db(OLT_DB, "SELECT * FROM olt_profiles WHERE name=?", (olt_name,))
    if not profile_rows and olt_ip:
        profile_rows = query_db(OLT_DB, "SELECT * FROM olt_profiles WHERE ip=?", (olt_ip,))

    if not profile_rows:
        return jsonify({'error': 'OLT profile not found. Please select a valid OLT.'}), 440

    profile = dict(profile_rows[0])
    try:
        from olt_connector import lookup_onu_by_vlan
        res = lookup_onu_by_vlan(profile, vlan_id)
        status_code = 200 if res.get('success') else 502
        return jsonify(res), status_code
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/onu/pppoe_lookup', methods=['POST'])
@login_required
def onu_pppoe_lookup():
    """Look up ONUs from PostgreSQL onu_configs by PPPoE subscriber ID or landline.
    Strictly DB-only, does not trigger live OLT queries.
    Payload: { "pppoe": "{ppoe_username}" } or { "query": "service number" }
    """
    d = request.get_json(silent=True) or {}
    q = str(d.get('pppoe', '') or d.get('query', '')).strip()
    if not q:
        return jsonify({'error': 'Search query (PPPoE ID or phone number) is required'}), 400
    try:
        from olt_connector import pppoe_lookup_from_db
        results = pppoe_lookup_from_db(q)
        return jsonify({'success': True, 'results': results, 'count': len(results)})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/onu/poll_config', methods=['POST'])
@app.route('/api/olt/poll_config', methods=['POST'])
@login_required
def poll_onu_config():
    """Trigger running-config polling on an OLT to populate onu_configs table (PPPoE/Landline).
    Accepts: { "id": <profile_id> } or { "profile_id": <profile_id> }
    """
    d = request.get_json(silent=True) or {}
    pid = d.get('profile_id') or d.get('id')
    if not pid:
        return jsonify({'error': 'id or profile_id required'}), 400
    rows = query_db(OLT_DB, "SELECT * FROM olt_profiles WHERE id=?", (pid,))
    if not rows:
        return jsonify({'error': 'Profile not found'}), 404
    row = rows[0]

    try:
        from olt_connector import poll_onu_running_configs
        set_olt_poll_progress(pid, 'Queued', row['name'] or row['ip'])
        result = poll_onu_running_configs(
            dict(row),
            progress_callback=lambda stage, detail='': set_olt_poll_progress(pid, stage, detail)
        )
        set_olt_poll_progress(
            pid,
            'Completed' if result.get('success') else 'Failed',
            f"{result.get('saved', 0)} configs saved" if result.get('success') else (result.get('error', '') or 'Config poll failed'),
            done=True,
            error=result.get('error', '')
        )
        return jsonify(result)
    except Exception as e:
        set_olt_poll_progress(pid, 'Failed', str(e), done=True, error=str(e))
        return jsonify({'success': False, 'error': str(e)}), 500

# ── SYSLOG DEVICES ────────────────────────────────────────────────────────────

@app.route('/api/syslog/devices')
@login_required
def syslog_devices():
    return jsonify(query_db(SYSLOG_DB,
        "SELECT * FROM syslog_devices ORDER BY status,last_seen DESC"))

@app.route('/api/syslog/pending-senders', methods=['GET', 'POST'])
@login_required
def syslog_pending_senders():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    try:
        if request.method == 'GET':
            pending = """FROM syslog_pending_senders p
                WHERE NOT p.denied AND p.last_seen >= NOW() - INTERVAL '7 days'
                AND NOT EXISTS (SELECT 1 FROM syslog_devices d
                    WHERE d.source_ip=p.source_ip AND d.olt_hostname=p.hostname AND d.authorized IN (1,2))"""
            if request.args.get('count') == '1':
                return jsonify(query_db(SYSLOG_DB, "SELECT COUNT(*) AS count " + pending, raise_on_error=True)[0])
            return jsonify(query_db(SYSLOG_DB, "SELECT source_ip, hostname, first_seen, last_seen " +
                                    pending + " ORDER BY first_seen DESC LIMIT 500", raise_on_error=True))
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({'error': 'Sender and action required'}), 400
        source_ip, hostname, action = (data.get(key) for key in ('source_ip', 'hostname', 'action'))
        if not all(isinstance(value, str) and value for value in (source_ip, hostname, action)):
            return jsonify({'error': 'Sender and action required'}), 400
        if action == 'deny':
            changed = query_db(SYSLOG_DB, """UPDATE syslog_pending_senders SET denied=TRUE
                WHERE source_ip=? AND hostname=? AND NOT denied AND last_seen >= NOW() - INTERVAL '7 days'
                RETURNING hostname""", (source_ip, hostname), raise_on_error=True, commit=True)
        elif action == 'accept':
            changed = query_db(SYSLOG_DB, """WITH sender AS (
                    SELECT source_ip, hostname FROM syslog_pending_senders
                    WHERE source_ip=? AND hostname=? AND NOT denied AND last_seen >= NOW() - INTERVAL '7 days'
                    FOR UPDATE
                ), approved AS (
                    INSERT INTO syslog_devices (olt_hostname, source_ip, olt_id, name, authorized)
                    SELECT hostname, source_ip, hostname, hostname, 1 FROM sender
                    ON CONFLICT (olt_hostname) DO UPDATE SET
                        source_ip=EXCLUDED.source_ip, authorized=1
                    WHERE syslog_devices.source_ip=EXCLUDED.source_ip OR syslog_devices.authorized=2
                    RETURNING source_ip, olt_hostname
                )
                DELETE FROM syslog_pending_senders p USING approved a
                WHERE p.source_ip=a.source_ip AND p.hostname=a.olt_hostname RETURNING p.hostname""",
                (source_ip, hostname), raise_on_error=True, commit=True)
        else:
            return jsonify({'error': 'Invalid sender action'}), 400
    except DatabaseUnavailable:
        return jsonify({'error': 'Syslog sender registry is unavailable'}), 503
    if not changed:
        return jsonify({'error': 'Request expired, was already reviewed, or conflicts with an existing device. Review the device registry first.'}), 409
    return jsonify({'success': True})

@app.route('/api/syslog/devices/rename', methods=['POST'])
@login_required
def rename_syslog_device():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d   = request.json
    key = d.get('olt_hostname') or d.get('olt_mac')
    if not key or not d.get('name'):
        return jsonify({'error': 'olt_hostname and name required'}), 400
    execute_db(SYSLOG_DB,
        "UPDATE syslog_devices SET name=? WHERE olt_hostname=?", (d['name'], key))
    return jsonify({'success': True})

@app.route('/api/syslog/devices/authorize', methods=['POST'])
@login_required
def authorize_syslog_device():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d = request.json or {}
    hostname = d.get('olt_hostname')
    status = d.get('authorized')
    if not hostname or status is None:
        return jsonify({'error': 'olt_hostname and authorized status required'}), 400
    try:
        status_val = int(status)
    except (ValueError, TypeError):
        return jsonify({'error': 'Invalid authorized status'}), 400
    if status_val not in (0, 1, 2):
        return jsonify({'error': 'Invalid authorized status'}), 400
    if not execute_db(SYSLOG_DB,
        "UPDATE syslog_devices SET authorized=? WHERE olt_hostname=?", (status_val, hostname)):
        return jsonify({'error': 'Could not save sender approval'}), 503
    return jsonify({'success': True})

@app.route('/api/syslog/devices/delete', methods=['POST'])
@login_required
def delete_syslog_device():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d = request.json or {}
    hostname = d.get('olt_hostname')
    if not hostname:
        return jsonify({'error': 'olt_hostname required'}), 400
    # Delete from syslog_devices
    execute_db(SYSLOG_DB, "DELETE FROM syslog_devices WHERE olt_hostname=?", (hostname,))
    # Delete associated logs from syslog table
    execute_db(SYSLOG_DB, "DELETE FROM syslog WHERE olt_hostname=?", (hostname,))
    return jsonify({'success': True})

# ── PING ENGINE ───────────────────────────────────────────────────────────────
PING_INTERVAL = 10
OFFLINE_SECS  = getattr(_cfg, 'OFFLINE_AFTER_SECS', 120)
ping_threads  = {}
active_ping_ips = set()
ping_write_q  = __import__('queue').Queue()

def ping_once(ip):
    """Returns latency ms on reachability, else None. Falls back to TCP checks
    (ports 80/443/22/8080) when ICMP ping is blocked or timed out.""" 
    try:
        if platform.system().lower() == 'windows':
            cmd = ['ping', '-n', '1', '-w', '5000', ip]
        else:
            cmd = ['ping', '-c', '1', '-W', '5', ip]
        kwargs = {}
        if platform.system().lower() == 'windows':
            kwargs['creationflags'] = subprocess.CREATE_NO_WINDOW
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=8, **kwargs)
        out = result.stdout + result.stderr
        m = re.search(r'[Aa]verage\s*=\s*(\d+)ms', out)
        if not m: m = re.search(r'[Tt]ime[=<](\d+)ms', out)
        if not m: m = re.search(r'time=(\d+\.?\d*)\s*ms', out)
        if m and result.returncode == 0:
            return float(m.group(1))
    except Exception:
        pass

    # ICMP failed -> fall back to TCP reachability so a reachable service
    # is not falsely marked offline when ICMP is blocked/too slow
    for port in (80, 443, 22, 8080):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(3)
                s.connect((ip, port))
                return 0.0  # reachable via TCP
        except Exception:
            continue
    return None

def ping_worker(ip):
    while ip in active_ping_ips:
        try:
            latency = ping_once(ip)
            status  = 'online' if latency is not None else 'timeout'
            ping_write_q.put(('result', ip, latency, status))
        except Exception as e:
            print(f"[Ping] Worker error for {ip}: {e}")
        time.sleep(PING_INTERVAL)


def ping_db_writer():
    while True:
        try:
            task = ping_write_q.get(timeout=2)
            if task is None: break
            t = task[0]
            if t == 'result':
                _, ip, latency, status = task
                now_dt = datetime.datetime.now()
                now_iso = now_dt.isoformat()

                prev_rows = query_db(PING_DB, "SELECT status, name, last_seen, last_alert_status, consecutive_success FROM ping_status WHERE ip=?", (ip,))
                if prev_rows:
                    prev_status = prev_rows[0].get('status') or 'unknown'
                    target_name = prev_rows[0].get('name') or ip
                    last_seen_str = prev_rows[0].get('last_seen')
                    last_alert_status = (prev_rows[0].get('last_alert_status') or '').strip().lower()
                    consecutive_success = int(prev_rows[0].get('consecutive_success') or 0)
                else:
                    prev_status = 'unknown'
                    target_name = ip
                    last_seen_str = None
                    last_alert_status = ''
                    consecutive_success = 0

                # ── State Evaluation & Flap Dampening ─────────────────────────
                if status == 'online':
                    consecutive_success += 1
                    last_seen = now_iso
                    current_lat = latency
                    # Flap dampening: If previously offline, require 2 consecutive successes to declare online
                    if prev_status == 'offline':
                        if consecutive_success >= 1:
                            new_status = 'online'
                        else:
                            new_status = 'offline'  # Confirming stability
                    else:
                        new_status = 'online'
                else:
                    consecutive_success = 0
                    current_lat = None
                    last_seen = last_seen_str
                    is_offline = False
                    if last_seen_str:
                        try:
                            clean_ts = str(last_seen_str).replace('Z', '').strip()
                            if clean_ts:
                                last_seen_dt = datetime.datetime.fromisoformat(clean_ts)
                                diff_sec = (now_dt - last_seen_dt).total_seconds()
                                if diff_sec >= OFFLINE_SECS:
                                    is_offline = True
                            else:
                                is_offline = True
                        except Exception:
                            is_offline = True
                    else:
                        is_offline = True

                    if is_offline:
                        new_status = 'offline'
                    else:
                        new_status = prev_status if prev_status in ('online', 'offline') else 'timeout'

                # ── Strict Alert State Latching (Exactly 1 Alert on DOWN, 1 on UP) ──
                should_alert = False
                new_alert_status = last_alert_status

                if new_status == 'offline':
                    # Only send DOWN alert if not already in alerted offline state
                    if last_alert_status != 'offline':
                        should_alert = True
                        new_alert_status = 'offline'
                elif new_status == 'online':
                    # Only send UP/recovery alert if previously alerted as offline
                    if last_alert_status == 'offline':
                        should_alert = True
                        new_alert_status = 'online'
                    elif not last_alert_status:
                        # Baseline initialization on startup: mark as online without alert spam
                        new_alert_status = 'online'

                # Record ping result
                execute_db(PING_DB,
                    "INSERT INTO ping_results (timestamp, ip, latency_ms, status) VALUES (?, ?, ?, ?)",
                    (now_iso, ip, latency, status))

                # Calculate avg latency and packet loss over last 20 results
                rows = query_db(PING_DB,
                    "SELECT latency_ms, status FROM ping_results WHERE ip=? ORDER BY id DESC LIMIT 20",
                    (ip,))
                online_lat = [r['latency_ms'] for r in rows if r['status'] == 'online' and r['latency_ms'] is not None]
                avg = (sum(online_lat) / len(online_lat)) if online_lat else None
                loss = (len([r for r in rows if r['status'] != 'online']) / len(rows) * 100) if rows else 0

                # Update ping_status in DB
                execute_db(PING_DB,
                    "UPDATE ping_status SET status=?, latency_ms=?, last_seen=?, last_check=?, avg_latency=?, loss_pct=?, last_alert_status=?, consecutive_success=? WHERE ip=?",
                    (new_status, current_lat, last_seen, now_iso, avg, loss, new_alert_status, consecutive_success, ip))

                # Non-blocking alert dispatch (strictly 1 time per state transition)
                if should_alert:
                    print(f"[PING ALERT] Target {ip} ({target_name}) state changed -> Dispatching {new_alert_status.upper()} alert")
                    threading.Thread(target=process_ping_alert, args=(target_name, ip, new_alert_status, now_iso), daemon=True).start()

        except __import__('queue').Empty:
            continue
        except Exception as e:
            print(f"Ping DB writer error: {e}")


def start_ping_thread(ip):
    active_ping_ips.add(ip)
    if ip not in ping_threads or not ping_threads[ip].is_alive():
        t = threading.Thread(target=ping_worker, args=(ip,), daemon=True)
        t.start()
        ping_threads[ip] = t

def resume_ping_targets():
    try:
        execute_db(
            PING_DB,
            """INSERT INTO ping_status (ip, name, website, status, added_at)
               SELECT ip, name, COALESCE(website, ''), 'unknown', COALESCE(added_at, ?)
               FROM ping_targets
               WHERE enabled=1
               ON CONFLICT (ip) DO NOTHING""",
            (datetime.datetime.now().isoformat(),),
        )
        rows = query_db(PING_DB, "SELECT ip FROM ping_targets WHERE enabled=1")
        enabled_ips = {r['ip'] for r in rows if r.get('ip')}
        for ip in enabled_ips:
            start_ping_thread(ip)
        stale_ips = set(active_ping_ips) - enabled_ips
        for ip in stale_ips:
            active_ping_ips.discard(ip)
    except Exception as e:
        print(f"Resume ping error: {e}")

def ping_supervisor():
    """Background watchdog that ensures ping writer and worker threads never die."""
    global ping_writer_thread
    while True:
        try:
            time.sleep(30)
            if not ping_writer_thread.is_alive():
                print("[Ping Watchdog] Writer thread died. Restarting...")
                ping_writer_thread = threading.Thread(target=ping_db_writer, daemon=True)
                ping_writer_thread.start()
            resume_ping_targets()
        except Exception as e:
            print(f"[Ping Watchdog] Error: {e}")

ping_writer_thread = threading.Thread(target=ping_db_writer, daemon=True)
ping_writer_thread.start()
resume_ping_targets()
threading.Thread(target=ping_supervisor, daemon=True).start()

# ── PING ROUTES ───────────────────────────────────────────────────────────────
@app.route('/api/ping/targets')
@login_required
def ping_targets():
    return jsonify(query_db(PING_DB,
        "SELECT * FROM ping_status ORDER BY status, name"))

@app.route('/api/ping/add', methods=['POST'])
@login_required
def ping_add():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d    = request.json or {}
    ip   = (d.get('ip') or '').strip()
    name = (d.get('name') or ip).strip()
    website = (d.get('website') or '').strip()
    if not ip:
        return jsonify({'error': 'ip required'}), 400
    try:
        now  = datetime.datetime.now().isoformat()
        execute_db(PING_DB, "INSERT INTO ping_targets (ip,name,website,added_at,enabled) VALUES (?,?,?,?,1) ON CONFLICT(ip) DO UPDATE SET name=EXCLUDED.name, website=EXCLUDED.website, enabled=1",
                     (ip, name, website, now))
        execute_db(PING_DB, "INSERT INTO ping_status (ip,name,website,status,added_at) VALUES (?,?,?,'unknown',?) ON CONFLICT(ip) DO UPDATE SET name=EXCLUDED.name, website=EXCLUDED.website",
                     (ip, name, website, now))
        start_ping_thread(ip)
        return jsonify({'success': True, 'ip': ip, 'name': name, 'website': website})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/ping/remove', methods=['POST'])
@login_required
def ping_remove():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    ip = (request.json or {}).get('ip')
    if not ip:
        return jsonify({'error': 'ip required'}), 400
    active_ping_ips.discard(ip)
    execute_db(PING_DB, "UPDATE ping_targets SET enabled=0 WHERE ip=?", (ip,))
    execute_db(PING_DB, "DELETE FROM ping_status WHERE ip=?", (ip,))
    return jsonify({'success': True})

@app.route('/api/ping/rename', methods=['POST'])
@login_required
def ping_rename():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d    = request.json or {}
    ip   = d.get('ip')
    name = d.get('name')
    website = d.get('website')
    if not ip:
        return jsonify({'error': 'ip required'}), 400
    if name is None and website is None:
        return jsonify({'error': 'name or website required'}), 400
    if name is not None:
        execute_db(PING_DB, "UPDATE ping_status SET name=? WHERE ip=?", (name, ip))
        execute_db(PING_DB, "UPDATE ping_targets SET name=? WHERE ip=?", (name, ip))
    if website is not None:
        website = (website or '').strip()
        execute_db(PING_DB, "UPDATE ping_status SET website=? WHERE ip=?", (website, ip))
        execute_db(PING_DB, "UPDATE ping_targets SET website=? WHERE ip=?", (website, ip))
    return jsonify({'success': True})

@app.route('/api/ping/history/<path:ip>')
@login_required
def ping_history(ip):
    return jsonify(query_db(PING_DB,
        "SELECT timestamp,latency_ms,status FROM ping_results WHERE ip=? ORDER BY id DESC LIMIT 60",
        (ip,)))

# ── ALERT ENGINE ROUTES ───────────────────────────────────────────────────────
@app.route('/api/alerts/email_config', methods=['GET'])
@login_required
def get_email_cfg():
    rows = query_db(AUTH_DB, "SELECT id,smtp_host,smtp_port,smtp_user,from_addr,use_tls,enabled FROM email_config WHERE id=1")
    return jsonify(rows[0] if rows else {})


@app.route('/api/alerts/email_config', methods=['POST'])
@login_required
def save_email_cfg():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d = request.json or {}
    execute_db(
        AUTH_DB,
        "UPDATE email_config SET smtp_host=?,smtp_port=?,smtp_user=?,smtp_pass=?,from_addr=?,use_tls=?,enabled=? WHERE id=1",
        (d.get('smtp_host', ''), int(d.get('smtp_port', 587)),
         d.get('smtp_user', ''), d.get('smtp_pass', ''),
         d.get('from_addr', ''), 1 if d.get('use_tls') else 0,
         1 if d.get('enabled') else 0),
    )
    return jsonify({'success': True})

@app.route('/api/alerts/test_email', methods=['POST'])
@login_required
def test_email():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d  = request.json or {}
    to = d.get('to_email', '')
    if not to:
        return jsonify({'error': 'to_email required'}), 400
    ec = _fetch_one("SELECT * FROM email_config WHERE id=1") or {}
    if not ec.get('smtp_host'):
        return jsonify({'success': False, 'error': 'SMTP host is empty. Save email config first.'})
    if not ec.get('smtp_user'):
        return jsonify({'success': False, 'error': 'SMTP username is empty. Save email config first.'})
    if not ec.get('smtp_pass'):
        return jsonify({'success': False, 'error': 'SMTP password is empty. Save email config first.'})
    if not ec.get('enabled'):
        return jsonify({'success': False, 'error': 'Email is DISABLED. Check the Enabled box and save config.'})
    
    from alert_engine import generate_html_email
    status_info = {
        'dot': '🟢',
        'status': 'ONLINE / TEST',
        'color_hex': '#28a745',
        'badge_bg': '#d4edda',
        'badge_color': '#155724',
        'is_healthy': True,
    }
    now_str = datetime.datetime.now().isoformat()
    html_body = generate_html_email(
        'Test Alert Rule', 'Smart NOC Server', '127.0.0.1', now_str,
        'This is a test alert from Smart NOC. Email alerts and status dot indicators are working correctly.',
        'info', status_info
    )
    plain_body = f"🟢 Smart NOC Test Alert\nStatus: ONLINE\nTime: {now_str}\nMessage: Email alerts and status dot indicators are working correctly."
    sent, err = send_email(to, '🟢 [Smart NOC] Test Alert - System Online', plain_body, html_body=html_body)
    return jsonify({'success': sent, 'error': err if not sent else 'Email sent! Check your inbox.'})

@app.route('/api/alerts/email_diag')
@login_required
def email_diag():
    ec = _fetch_one("SELECT * FROM email_config WHERE id=1") or {}
    issues = []
    if not ec.get('smtp_host'): issues.append('smtp_host is empty')
    if not ec.get('smtp_user'): issues.append('smtp_user is empty')
    if not ec.get('smtp_pass'): issues.append('smtp_pass is empty')
    if not ec.get('enabled'):   issues.append('Email DISABLED - check Enabled box')
    return jsonify({
        'smtp_host': ec.get('smtp_host','') or '(empty)',
        'smtp_port': ec.get('smtp_port', 587),
        'smtp_user': ec.get('smtp_user','') or '(empty)',
        'from_addr': ec.get('from_addr','') or '(empty)',
        'use_tls':   bool(ec.get('use_tls')),
        'enabled':   bool(ec.get('enabled')),
        'pass_set':  bool(ec.get('smtp_pass','')),
        'issues':    issues
    })

@app.route('/api/alerts/telegram_config', methods=['GET'])
@login_required
def get_telegram_cfg():
    d = get_telegram_config() or {}
    # Never echo token in full if present
    token = d.get('bot_token', '') or ''
    safe = token[:6] + '...' + token[-4:] if len(token) > 12 else token
    return jsonify({
        'bot_token': safe if token else '',
        'chat_id': d.get('chat_id', '') or '',
        'enabled': bool(d.get('enabled')),
        'token_set': bool(token),
    })


@app.route('/api/alerts/telegram_config', methods=['POST'])
@login_required
def save_telegram_cfg():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d = request.json or {}
    bot_token = (d.get('bot_token') or '').strip()
    chat_id = (d.get('chat_id') or '').strip()
    enabled = 1 if d.get('enabled') else 0

    # Allow UI to send masked token; keep existing if looks masked
    if '...' in bot_token:
        cur = get_telegram_config() or {}
        bot_token = cur.get('bot_token', '') or ''

    execute_db(
        AUTH_DB,
        "UPDATE telegram_config SET bot_token=?, chat_id=?, enabled=? WHERE id=1",
        (bot_token, chat_id, enabled),
    )
    return jsonify({'success': True})


@app.route('/api/alerts/test_telegram', methods=['POST'])
@login_required
def test_telegram():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    cur = get_telegram_config() or {}
    if not cur.get('enabled'):
        return jsonify({'success': False, 'error': 'Telegram is DISABLED. Enable it and save config.'})
    if not cur.get('bot_token'):
        return jsonify({'success': False, 'error': 'Bot token is empty. Save Telegram config first.'})
    if not cur.get('chat_id'):
        return jsonify({'success': False, 'error': 'Chat ID is empty. Save Telegram config first.'})

    text = f"<b>🟢 [ONLINE] Smart NOC Test Alert</b>\n\nTelegram notifications and status indicators are working correctly.\n<b>Time:</b> {datetime.datetime.now().isoformat()}"
    sent, err = send_telegram(cur.get('bot_token', ''), cur.get('chat_id', ''), text)
    return jsonify({'success': sent, 'error': err if not sent else 'Telegram message sent!'})

@app.route('/api/alerts/discord_config', methods=['GET'])
@login_required
def get_discord_cfg():
    d = get_discord_config() or {}
    webhook = d.get('webhook_url', '') or ''
    safe = webhook[:15] + '...' + webhook[-10:] if len(webhook) > 30 else webhook
    return jsonify({
        'webhook_url': safe if webhook else '',
        'enabled': bool(d.get('enabled')),
        'webhook_set': bool(webhook),
    })


@app.route('/api/alerts/discord_config', methods=['POST'])
@login_required
def save_discord_cfg():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d = request.json or {}
    webhook_url = (d.get('webhook_url') or '').strip()
    enabled = 1 if d.get('enabled') else 0

    if '...' in webhook_url:
        cur = get_discord_config() or {}
        webhook_url = cur.get('webhook_url', '') or ''

    execute_db(
        AUTH_DB,
        "UPDATE discord_config SET webhook_url=?, enabled=? WHERE id=1",
        (webhook_url, enabled),
    )
    return jsonify({'success': True})


@app.route('/api/alerts/test_discord', methods=['POST'])
@login_required
def test_discord():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    cur = get_discord_config() or {}
    if not cur.get('enabled'):
        return jsonify({'success': False, 'error': 'Discord is DISABLED. Enable it and save config.'})
    if not cur.get('webhook_url'):
        return jsonify({'success': False, 'error': 'Webhook URL is empty. Save Discord config first.'})

    now_str = datetime.datetime.now().isoformat()
    embed = {
        "title": "🟢 [ONLINE] Smart NOC Test Alert",
        "description": "Discord webhook notifications and visual status indicators are working correctly.",
        "color": 0x28A745,
        "fields": [
            {"name": "Status", "value": "🟢 ONLINE / HEALTHY", "inline": True},
            {"name": "Severity", "value": "INFO", "inline": True},
            {"name": "Timestamp", "value": now_str, "inline": True}
        ],
        "footer": {"text": "Smart NOC Network Operations Center"}
    }
    sent, err = send_discord(cur.get('webhook_url', ''), "", embed=embed)
    return jsonify({'success': sent, 'error': err if not sent else 'Discord message sent!'})

@app.route('/api/alerts/rules', methods=['GET'])
@login_required
def get_alert_rules():
    return jsonify(query_db(AUTH_DB,
        "SELECT * FROM alert_rules ORDER BY id"))

@app.route('/api/alerts/rules/add', methods=['POST'])
@login_required
def add_alert_rule():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d = request.json or {}
    source_type = (d.get('source_type') or 'syslog').strip().lower()
    if source_type not in ('syslog', 'ping'):
        source_type = 'syslog'
    if not d.get('name'):
        return jsonify({'error': 'name required'}), 400
    if source_type == 'syslog' and not d.get('text_match'):
        return jsonify({'error': 'text_match required for syslog alerts'}), 400
    notify_via = d.get('notify_via', 'both')
    execute_db(AUTH_DB,
        "INSERT INTO alert_rules (name,source_type,host_match,exclude_hosts,text_match,to_email,notify_via,enabled,created_at) VALUES (?,?,?,?,?,?,?,1,?)",
        (d['name'], source_type, d.get('host_match',''), d.get('exclude_hosts',''), d.get('text_match',''),
         d.get('to_email',''), notify_via, datetime.datetime.now().isoformat()))
    return jsonify({'success': True})


@app.route('/api/alerts/rules/delete', methods=['POST'])
@login_required
def delete_alert_rule():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    rule_id = (request.json or {}).get('id')
    if not rule_id:
        return jsonify({'error': 'id required'}), 400
    execute_db(AUTH_DB, "DELETE FROM alert_rules WHERE id=?", (rule_id,))
    return jsonify({'success': True})

@app.route('/api/alerts/rules/edit', methods=['POST'])
@login_required
def edit_alert_rule():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d = request.json or {}
    rule_id = d.get('id')
    name = (d.get('name') or '').strip()
    source_type = (d.get('source_type') or 'syslog').strip()
    host_match = (d.get('host_match') or '').strip()
    exclude_hosts = (d.get('exclude_hosts') or '').strip()
    text_match = (d.get('text_match') or '').strip()
    to_email = (d.get('to_email') or '').strip()
    notify_via = (d.get('notify_via') or 'both').strip()

    if not rule_id:
        return jsonify({'error': 'id required'}), 400
    if not name:
        return jsonify({'error': 'Name is required'}), 400
    if source_type == 'syslog' and not text_match:
        return jsonify({'error': 'text_match required for syslog alerts'}), 400

    execute_db(AUTH_DB, """UPDATE alert_rules SET
        name=?, source_type=?, host_match=?, exclude_hosts=?, text_match=?, to_email=?, notify_via=?
        WHERE id=?""", (name, source_type, host_match, exclude_hosts, text_match, to_email, notify_via, rule_id))
    return jsonify({'success': True})

@app.route('/api/alerts/rules/toggle', methods=['POST'])
@login_required
def toggle_alert_rule():
    rule_id = (request.json or {}).get('id')
    if not rule_id:
        return jsonify({'error': 'id required'}), 400
    execute_db(AUTH_DB,
        "UPDATE alert_rules SET enabled=CASE WHEN enabled=1 THEN 0 ELSE 1 END WHERE id=?",
        (rule_id,))
    return jsonify({'success': True})

@app.route('/api/alerts/log')
@login_required
def alert_log():
    return jsonify(query_db(AUTH_DB,
        "SELECT * FROM alert_log ORDER BY timestamp DESC LIMIT 100"))


@app.route('/api/notifications')
@login_required
def notifications():
    user = _get_current_user_payload()
    admin = user['role'] == 'admin'
    can_see_alerts = admin or 'alerts' in user['effective_visible_tabs']
    account_filter = '' if admin else 'WHERE username=?'
    params = () if admin else (user['username'],)
    try:
        rows = query_db(AUTH_DB, f"""WITH account_events AS (
            SELECT id, timestamp, event_type AS kind, username AS subject,
                NULL::text AS host, NULL::text AS message, NULL::text AS delivery
            FROM account_activity {account_filter} ORDER BY timestamp DESC, id DESC LIMIT 30
        ), network_alerts AS (
            SELECT id, timestamp, 'alert' AS kind, rule_name AS subject, host, message,
                CASE WHEN in_app_only THEN 'in_app_only' WHEN sent=1 THEN 'sent' ELSE 'failed' END AS delivery
            FROM alert_log WHERE ? ORDER BY timestamp DESC NULLS LAST, id DESC LIMIT 30
        ) SELECT * FROM (SELECT * FROM account_events UNION ALL SELECT * FROM network_alerts) AS feed
          ORDER BY timestamp DESC NULLS LAST, kind, id DESC LIMIT 30""", (*params, can_see_alerts), raise_on_error=True)
    except DatabaseUnavailable:
        return jsonify({'error': 'Notifications are temporarily unavailable.'}), 503
    response = jsonify(rows)
    response.headers['Cache-Control'] = 'no-store'
    return response

@app.route('/api/alerts/stats')
@login_required
def alert_stats():
    rules = query_db(AUTH_DB,
        "SELECT id,name,source_type,host_match,exclude_hosts,text_match,to_email,notify_via,hit_count,last_hit,enabled FROM alert_rules ORDER BY hit_count DESC")
    
    total_sent_rows = query_db(AUTH_DB, "SELECT COUNT(*) as count FROM alert_log WHERE sent=1")
    total_failed_rows = query_db(AUTH_DB, "SELECT COUNT(*) as count FROM alert_log WHERE sent=0 AND NOT in_app_only")
    
    total_sent = total_sent_rows[0]['count'] if total_sent_rows else 0
    total_failed = total_failed_rows[0]['count'] if total_failed_rows else 0
    
    return jsonify({'rules': rules, 'total_sent': total_sent, 'total_failed': total_failed})


# ── EMAIL TEMPLATE ROUTES ────────────────────────────────────────────────────
@app.route('/api/alerts/template', methods=['GET'])
@login_required
def get_template():
    subject, body = get_email_template()
    return jsonify({'subject': subject, 'body': body})

@app.route('/api/alerts/template', methods=['POST'])
@login_required
def save_template():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d    = request.json or {}
    subj = d.get('subject', '').strip()
    body = d.get('body', '').strip()
    if not subj or not body:
        return jsonify({'error': 'Subject and body required'}), 400
    save_email_template(subj, body)
    return jsonify({'success': True})

# ── MAC MAPPING ROUTES ───────────────────────────────────────────────────────
@app.route('/api/tftp/mac_mapping', methods=['GET'])
@login_required
def get_mac_mapping():
    return jsonify(query_db(SYSLOG_DB,
        "SELECT * FROM mac_mapping ORDER BY olt_hostname"))

@app.route('/api/tftp/mac_mapping/add', methods=['POST'])
@login_required
def add_mac_mapping():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d        = request.json or {}
    mac      = d.get('olt_mac', '').strip().upper()
    hostname = d.get('olt_hostname', '').strip()
    desc     = d.get('description', '').strip()
    if not mac or not hostname:
        return jsonify({'error': 'olt_mac and olt_hostname required'}), 400
    # Normalize MAC format to XX:XX:XX:XX:XX:XX
    clean = mac.replace(':', '').replace('-', '').replace('.', '')
    if len(clean) != 12:
        return jsonify({'error': 'Invalid MAC address format'}), 400
    mac_fmt = ':'.join(clean[i:i+2] for i in range(0, 12, 2)).upper()
    
    success = execute_db(
        SYSLOG_DB,
        "INSERT INTO mac_mapping (olt_mac,olt_hostname,description,created_at) VALUES (?,?,?,?) "
        "ON CONFLICT(olt_mac) DO UPDATE SET olt_hostname=EXCLUDED.olt_hostname, description=EXCLUDED.description",
        (mac_fmt, hostname, desc, datetime.datetime.now().isoformat()),
    )

    if success:
        return jsonify({'success': True, 'mac': mac_fmt})
    else:
        return jsonify({'error': 'Database error'}), 400


@app.route('/api/tftp/mac_mapping/delete', methods=['POST'])
@login_required
def delete_mac_mapping():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    mac = (request.json or {}).get('olt_mac', '')
    execute_db(SYSLOG_DB, "DELETE FROM mac_mapping WHERE olt_mac=?", (mac,))
    return jsonify({'success': True})

@app.route('/api/tftp/syslog_devices', methods=['GET'])
@login_required
def tftp_syslog_devices():
    # Return syslog devices for hostname dropdown in MAC mapping
    return jsonify(query_db(SYSLOG_DB,
        "SELECT olt_hostname, name, source_ip FROM syslog_devices WHERE authorized=1 ORDER BY olt_hostname"))

# ── BACKUP & RESTORE ──────────────────────────────────────────────────────────
_BACKUP_FORMAT = 'smartnoc-backup-v2'


def _backup_cipher(passphrase, salt):
    key = hashlib.pbkdf2_hmac('sha256', passphrase.encode(), salt, 600000)
    return AESGCM(key)


def _backup_request():
    forwarded_https = (
        _cfg.PROXY_MODE
        and request.remote_addr in ('127.0.0.1', '::1')
        and request.headers.get('X-Forwarded-Proto', '').lower() == 'https'
    )
    if not request.is_secure and not forwarded_https and request.remote_addr not in ('127.0.0.1', '::1'):
        return None, (jsonify({'error': 'Use HTTPS for remote backup operations'}), 400)
    if not _CRYPTO_AVAILABLE:
        return None, (jsonify({'error': 'Backup encryption is unavailable'}), 503)
    if request.content_length is not None and request.content_length > 20 * 1024 * 1024:
        return None, (jsonify({'error': 'Backup request exceeds 20 MB'}), 413)
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get('current_password'), str):
        return None, (jsonify({'error': 'Enter your current password'}), 400)
    try:
        user = _get_user_record(session['username'], raise_on_error=True)
    except DatabaseUnavailable:
        return None, (jsonify({'error': 'Database unavailable'}), 503)
    if not user or user['role'] != 'admin' or not verify_password(data['current_password'], user['password'], user['salt']):
        return None, (jsonify({'error': 'Administrator password is incorrect'}), 403)
    return data, None


@app.route('/api/backup/download', methods=['GET', 'POST'])
@login_required
def backup_download():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    if request.method != 'POST':
        return jsonify({'error': 'Use the backup form to reauthenticate'}), 405
    data, error = _backup_request()
    if error:
        return error
    passphrase = data.get('passphrase')
    if not isinstance(passphrase, str) or not 12 <= len(passphrase) <= 1024 or passphrase == data['current_password']:
        return jsonify({'error': 'Use a separate backup passphrase of 12 to 1024 characters'}), 400
    try:
        salt, nonce = os.urandom(16), os.urandom(12)
        ciphertext = _backup_cipher(passphrase, salt).encrypt(
            nonce, json.dumps(build_full_backup(), default=str).encode(), _BACKUP_FORMAT.encode())
    except Exception:
        app.logger.exception('Backup export failed')
        return jsonify({'error': 'Unable to create an encrypted backup'}), 503
    return jsonify({'format': _BACKUP_FORMAT,
                    'data': base64.b64encode(salt + nonce + ciphertext).decode()})


@app.route('/api/backup/restore', methods=['POST'])
@login_required
def backup_restore():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    data, error = _backup_request()
    if error:
        return error
    payload = data.get('backup')
    if not isinstance(payload, dict):
        return jsonify({'error': 'Invalid backup file'}), 400
    legacy = payload.get('format') != _BACKUP_FORMAT
    if not legacy:
        passphrase = data.get('passphrase')
        if not isinstance(passphrase, str) or not 12 <= len(passphrase) <= 1024:
            return jsonify({'error': 'Enter the backup passphrase'}), 400
        try:
            raw = base64.b64decode(payload['data'], validate=True)
            plain = _backup_cipher(passphrase, raw[:16]).decrypt(raw[16:28], raw[28:], _BACKUP_FORMAT.encode())
            payload = json.loads(plain)
        except Exception:
            return jsonify({'error': 'Incorrect backup passphrase or damaged backup file'}), 400
    if not isinstance(payload, dict) or not payload.get('version'):
        return jsonify({'error': 'Invalid backup file'}), 400
    try:
        restored = restore_full_backup(payload, legacy=legacy)
        resume_ping_targets()
        session.clear()
        return jsonify({'success': True, 'restored': restored})
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception:
        app.logger.exception('Backup restore failed')
        return jsonify({'error': 'Restore failed. Check the server log for details.'}), 503


# ── TFTP ROUTES ──────────────────────────────────────────────────────────────
@app.route('/api/tftp/files')
@login_required
def tftp_files():
    return jsonify(query_db(TFTP_DB,
        "SELECT * FROM tftp_files ORDER BY timestamp DESC LIMIT 200"))

@app.route('/api/tftp/stats')
@login_required
def tftp_stats():
    total_rows = query_db(TFTP_DB, "SELECT COUNT(*) as count FROM tftp_files")
    ok_count_rows = query_db(TFTP_DB, "SELECT COUNT(*) as count FROM tftp_files WHERE status='ok'")
    total_sz_rows = query_db(TFTP_DB, "SELECT SUM(file_size) as total_size FROM tftp_files WHERE status='ok'")
    recent = query_db(TFTP_DB, "SELECT * FROM tftp_files ORDER BY timestamp DESC LIMIT 5")
    cfg_rows = query_db(TFTP_DB, "SELECT * FROM tftp_config WHERE id=1")
    
    total = total_rows[0]['count'] if total_rows else 0
    ok_count = ok_count_rows[0]['count'] if ok_count_rows else 0
    total_sz = total_sz_rows[0]['total_size'] if total_sz_rows and total_sz_rows[0]['total_size'] else 0
    cfg = cfg_rows[0] if cfg_rows else {}
    
    return jsonify({
        'total': total,
        'ok': ok_count,
        'total_files': total,
        'ok_files': ok_count,
        'total_size': total_sz,
        'recent': recent,
        'config': cfg
    })


@app.route('/api/tftp/config', methods=['GET'])
@login_required
def get_tftp_config():
    rows = query_db(TFTP_DB, "SELECT * FROM tftp_config WHERE id=1")
    if rows and _cfg.CONTAINER_MODE:
        rows[0]['backup_dir'] = BACKUP_DIR
    return jsonify(rows[0] if rows else {})


@app.route('/api/tftp/config', methods=['POST'])
@login_required
def save_tftp_config():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d = request.json or {}
    backup_dir = BACKUP_DIR if _cfg.CONTAINER_MODE else d.get('backup_dir', '').strip()
    if not backup_dir:
        return jsonify({'error': 'backup_dir required'}), 400
    try:
        os.makedirs(backup_dir, exist_ok=True)
    except Exception as e:
        return jsonify({'error': f'Cannot create directory: {e}'}), 400
    execute_db(TFTP_DB, "UPDATE tftp_config SET backup_dir=?, enabled=? WHERE id=1",
                 (backup_dir, 1 if d.get('enabled', True) else 0))
    return jsonify({'success': True})


def _resolve_tftp_file_path(row):
    if _cfg.CONTAINER_MODE:
        stored_name = str(row.get('stored_name') or '').strip()
        path = os.path.realpath(os.path.join(BACKUP_DIR, stored_name))
        root = os.path.realpath(BACKUP_DIR)
        return path if os.path.dirname(path) == root and os.path.isfile(path) else None

    raw_path = (row.get('file_path') or '').strip()
    if raw_path and os.path.isfile(raw_path):
        return raw_path

    stored_name = os.path.basename(str(row.get('stored_name') or '').strip())
    if not stored_name:
        return None

    candidate_dirs = []
    try:
        cfg_rows = query_db(TFTP_DB, "SELECT backup_dir FROM tftp_config WHERE id=1")
        if cfg_rows and cfg_rows[0].get('backup_dir'):
            candidate_dirs.append(cfg_rows[0]['backup_dir'])
    except Exception:
        pass
    candidate_dirs.append(BACKUP_DIR)

    for base_dir in candidate_dirs:
        if not base_dir:
            continue
        base_abs = os.path.abspath(base_dir)
        candidate = os.path.abspath(os.path.join(base_abs, stored_name))
        try:
            if os.path.commonpath([base_abs, candidate]) == base_abs and os.path.isfile(candidate):
                return candidate
        except ValueError:
            continue
    return None


@app.route('/api/tftp/download/<int:file_id>')
@login_required
def tftp_download(file_id):
    rows = query_db(TFTP_DB, "SELECT * FROM tftp_files WHERE id=?", (file_id,))
    if not rows:
        return jsonify({'error': 'File not found'}), 404
    row = rows[0]

    file_path = _resolve_tftp_file_path(row)
    if not file_path:
        return jsonify({'error': 'File missing from disk'}), 404
    from flask import send_file
    dl_name = os.path.basename(str(row.get('stored_name') or row.get('filename') or f'backup_{file_id}'))
    return send_file(file_path, as_attachment=True, download_name=dl_name)

@app.route('/api/tftp/delete/<int:file_id>', methods=['POST'])
@login_required
def tftp_delete(file_id):
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    rows = query_db(TFTP_DB, "SELECT * FROM tftp_files WHERE id=?", (file_id,))
    if rows:
        row = rows[0]
        try:
            if os.path.exists(row['file_path']):
                os.remove(row['file_path'])
        except Exception:
            pass
        execute_db(TFTP_DB, "DELETE FROM tftp_files WHERE id=?", (file_id,))
    return jsonify({'success': True})



# ── OLT MANAGEMENT ROUTES ─────────────────────────────────────────────────────
@app.route('/api/network_map', methods=['GET', 'PUT'])
@login_required
def network_map():
    admin = session.get('role') == 'admin'
    if request.method == 'PUT':
        if not admin:
            return jsonify({'error': 'Admin only'}), 403
        if request.content_length and request.content_length > 1024 * 1024:
            return jsonify({'error': 'Map is too large'}), 413
        try:
            return jsonify({'version': save_map(request.get_json(silent=True))})
        except ValueError as exc:
            return jsonify({'error': str(exc)}), 400
        except MapConflict:
            return jsonify({'error': 'The map changed in another session. Reload before editing.'}), 409
    if not admin and 'network_map' not in _get_current_user_payload()['effective_visible_tabs']:
        return jsonify({'error': 'Network Map access is disabled'}), 403
    return jsonify(load_map(admin, include_options=request.args.get('options') == '1'))


@app.route('/api/olt/profiles', methods=['GET'])
@login_required
def get_olt_profiles():
    return jsonify(query_db(OLT_DB,
        "SELECT id,name,ip,ssh_port,telnet_port,conn_type,olt_model,username,uplink_ports,last_poll,last_status FROM olt_profiles ORDER BY name"))

@app.route('/api/olt/profiles/add', methods=['POST'])
@login_required
def add_olt_profile():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d = request.json or {}
    if not d.get('ip') or not d.get('username') or not d.get('password'):
        return jsonify({'error': 'ip, username and password required'}), 400
    ip = d['ip'].strip()
    ssh_port = int(d.get('ssh_port', 22))
    telnet_port = int(d.get('telnet_port', 23))
    existing = query_db(
        OLT_DB,
        "SELECT id FROM olt_profiles WHERE ip=? AND ssh_port=? AND telnet_port=?",
        (ip, ssh_port, telnet_port)
    )
    if existing:
        return jsonify({'error': 'OLT profile already exists for this IP and port combination'}), 409
    success = execute_db(OLT_DB,
        "INSERT INTO olt_profiles (name,ip,ssh_port,telnet_port,conn_type,olt_model,username,password,enable_pass,uplink_ports,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (d.get('name', ip), ip,
            ssh_port, telnet_port,
            d.get('conn_type', d.get('conn_method', 'auto')),
            (d.get('olt_model') or 'V1600G1').strip().upper(),
            d['username'], d['password'], d.get('enable_pass', d['password']),
            d.get('uplink_ports', 'gigabitethernet 0/10'),
            datetime.datetime.now().isoformat()))
    if success:
        return jsonify({'success': True})
    else:
        return jsonify({'error': 'Database error while saving OLT profile'}), 500


@app.route('/api/olt/profiles/update', methods=['POST'])
@login_required
def update_olt_profile():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d = request.json or {}
    pid = d.get('id')
    if not pid:
        return jsonify({'error': 'id required'}), 400
    rows = query_db(OLT_DB, "SELECT password, enable_pass FROM olt_profiles WHERE id=?", (pid,))
    if not rows:
        return jsonify({'error': 'Profile not found'}), 404
    current = rows[0]
    ip = d.get('ip', '').strip()
    ssh_port = int(d.get('ssh_port', 22))
    telnet_port = int(d.get('telnet_port', 23))
    password = d.get('password')
    enable_pass = d.get('enable_pass')
    if password is None:
        password = ''
    if enable_pass is None:
        enable_pass = ''
    password = password if password != '' else current.get('password', '')
    enable_pass = enable_pass if enable_pass != '' else (password or current.get('enable_pass', ''))
    existing = query_db(
        OLT_DB,
        "SELECT id FROM olt_profiles WHERE ip=? AND ssh_port=? AND telnet_port=? AND id<>?",
        (ip, ssh_port, telnet_port, pid)
    )
    if existing:
        return jsonify({'error': 'Another OLT profile already uses this IP and port combination'}), 409
    success = execute_db(OLT_DB,
        "UPDATE olt_profiles SET name=?,ip=?,ssh_port=?,telnet_port=?,conn_type=?,olt_model=?,username=?,password=?,enable_pass=?,uplink_ports=? WHERE id=?",
        (d.get('name',''), ip,
         ssh_port, telnet_port,
         d.get('conn_type', d.get('conn_method', 'auto')),
         (d.get('olt_model') or 'V1600G1').strip().upper(),
         d.get('username',''), password, enable_pass,
         d.get('uplink_ports', 'gigabitethernet 0/10'), pid))
    if not success:
        return jsonify({'error': 'Database error while updating OLT profile'}), 500
    return jsonify({'success': True})


@app.route('/api/olt/profiles/delete', methods=['POST'])
@login_required
def delete_olt_profile():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    pid = (request.json or {}).get('id')
    execute_db(OLT_DB, "DELETE FROM olt_profiles WHERE id=?", (pid,))
    execute_db(OLT_DB, "DELETE FROM olt_poll_jobs WHERE profile_id=?", (pid,))
    return jsonify({'success': True})

@app.route('/api/olt/jobs', methods=['GET'])
@login_required
def get_olt_jobs():
    return jsonify(query_db(OLT_DB, "SELECT * FROM olt_poll_jobs ORDER BY enabled DESC, next_run ASC, id DESC"))

@app.route('/api/olt/jobs/add', methods=['POST'])
@login_required
def add_olt_job():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d = request.json or {}
    profile_id = d.get('profile_id')
    poll_type = (d.get('poll_type') or 'full').strip().lower()
    run_mode = (d.get('run_mode') or 'repeat').strip().lower()
    start_at = (d.get('start_at') or '').strip()
    interval_min = int(d.get('interval_min', 60) or 60)
    selected_ports = (d.get('selected_ports') or '').strip()
    if not profile_id:
        return jsonify({'error': 'profile_id required'}), 400
    if poll_type not in ('full', 'uplink', 'onu', 'config'):
        return jsonify({'error': 'invalid poll_type'}), 400
    if run_mode not in ('once', 'repeat'):
        return jsonify({'error': 'invalid run_mode'}), 400
    
    profiles = query_db(OLT_DB, "SELECT id,name,ip FROM olt_profiles WHERE id=?", (profile_id,))
    if not profiles:
        return jsonify({'error': 'Profile not found'}), 404
    profile = profiles[0]
    
    start_dt = _parse_dt(start_at) or datetime.datetime.now()
    next_run = start_dt.replace(microsecond=0).isoformat()
    execute_db(OLT_DB, """INSERT INTO olt_poll_jobs
                    (profile_id,profile_name,profile_ip,poll_type,run_mode,start_at,interval_min,selected_ports,next_run,last_status,last_error,enabled,created_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                 (profile['id'], profile['name'] or profile['ip'], profile['ip'], poll_type, run_mode,
                  start_dt.replace(microsecond=0).isoformat(), interval_min, selected_ports, next_run, 'scheduled', '', 1, _now_iso()))
    return jsonify({'success': True})


@app.route('/api/olt/jobs/toggle', methods=['POST'])
@login_required
def toggle_olt_job():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    job_id = (request.json or {}).get('id')
    if not job_id:
        return jsonify({'error': 'id required'}), 400
    rows = query_db(OLT_DB, "SELECT enabled,run_mode,interval_min,last_run,start_at FROM olt_poll_jobs WHERE id=?", (job_id,))
    if not rows:
        return jsonify({'error': 'Job not found'}), 404
    row = rows[0]
    enabled = 0 if row['enabled'] else 1
    next_run = None
    if enabled:
        now = datetime.datetime.now()
        start_dt = _parse_dt(row['start_at'])
        if row['run_mode'] == 'once':
            if start_dt and start_dt > now:
                next_run = start_dt.replace(microsecond=0).isoformat()
            else:
                next_run = now.replace(microsecond=0).isoformat()
        else:
            calc_next = None
            if row.get('last_run'):
                calc_next = _parse_dt(_compute_job_next_run('repeat', row['interval_min'], row['last_run']))
            elif start_dt and start_dt > now:
                calc_next = start_dt

            if calc_next and calc_next > now:
                next_run = calc_next.replace(microsecond=0).isoformat()
            else:
                next_run = now.replace(microsecond=0).isoformat()
    execute_db(OLT_DB, "UPDATE olt_poll_jobs SET enabled=?, next_run=? WHERE id=?", (enabled, next_run, job_id))
    return jsonify({'success': True})


@app.route('/api/olt/jobs/delete', methods=['POST'])
@login_required
def delete_olt_job():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    job_id = (request.json or {}).get('id')
    if not job_id:
        return jsonify({'error': 'id required'}), 400
    execute_db(OLT_DB, "DELETE FROM olt_poll_jobs WHERE id=?", (job_id,))
    return jsonify({'success': True})


@app.route('/api/olt/jobs/update', methods=['POST'])
@login_required
def update_olt_job():
    if session.get('role') != 'admin':
        return jsonify({'error': 'Admin only'}), 403
    d = request.json or {}
    job_id = d.get('id')
    if not job_id:
        return jsonify({'error': 'id required'}), 400
    rows = query_db(OLT_DB, "SELECT * FROM olt_poll_jobs WHERE id=?", (job_id,))
    if not rows:
        return jsonify({'error': 'Job not found'}), 404
    job = rows[0]

    profile_id = d.get('profile_id', job['profile_id'])
    poll_type = (d.get('poll_type') or job['poll_type']).strip().lower()
    run_mode = (d.get('run_mode') or job['run_mode']).strip().lower()
    start_at = (d.get('start_at') or job['start_at'] or '').strip()
    interval_min = int(d.get('interval_min', job['interval_min']) or 60)
    selected_ports = (d.get('selected_ports') if 'selected_ports' in d else job['selected_ports'] or '').strip()

    if poll_type not in ('full', 'uplink', 'onu', 'config'):
        return jsonify({'error': 'invalid poll_type'}), 400
    if run_mode not in ('once', 'repeat'):
        return jsonify({'error': 'invalid run_mode'}), 400

    profiles = query_db(OLT_DB, "SELECT id,name,ip FROM olt_profiles WHERE id=?", (profile_id,))
    if not profiles:
        return jsonify({'error': 'Profile not found'}), 404
    profile = profiles[0]

    next_run = job['next_run']
    if job['enabled']:
        if run_mode == 'once':
            start_dt = _parse_dt(start_at) or datetime.datetime.now()
            next_run = start_dt.replace(microsecond=0).isoformat()
        else:
            base = job['last_run'] or start_at or _now_iso()
            next_run = _compute_job_next_run('repeat', interval_min, base)

    execute_db(OLT_DB, """UPDATE olt_poll_jobs
                    SET profile_id=?, profile_name=?, profile_ip=?, poll_type=?, run_mode=?, start_at=?, interval_min=?, selected_ports=?, next_run=?
                    WHERE id=?""",
                 (profile['id'], profile['name'] or profile['ip'], profile['ip'], poll_type, run_mode,
                  start_at, interval_min, selected_ports, next_run, job_id))
    return jsonify({'success': True})


@app.route('/api/olt/poll', methods=['POST'])
@login_required
def poll_olt_now():
    d  = request.json or {}
    pid = d.get('id')
    if not pid:
        return jsonify({'error': 'id required'}), 400
    rows = query_db(OLT_DB, "SELECT * FROM olt_profiles WHERE id=?", (pid,))
    if not rows:
        return jsonify({'error': 'Profile not found'}), 404
    row = rows[0]

    try:
        from olt_connector import poll_olt
        set_olt_poll_progress(pid, 'Queued', row['name'] or row['ip'])
        result = poll_olt(dict(row), progress_callback=lambda stage, detail='': set_olt_poll_progress(pid, stage, detail))
        set_olt_poll_progress(pid, 'Completed' if result.get('success') else 'Failed',
                              result.get('error', '') or result.get('detail', ''),
                              done=True, error=result.get('error', ''))
        return jsonify(result)
    except Exception as e:
        set_olt_poll_progress(pid, 'Failed', str(e), done=True, error=str(e))
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/olt/poll_onu', methods=['POST'])
@login_required
def poll_onu_only():
    """Poll ONU info only - fast, no uplink commands."""
    d   = request.json or {}
    pid = d.get('id')
    if not pid:
        return jsonify({'error': 'id required'}), 400
    rows = query_db(OLT_DB, "SELECT * FROM olt_profiles WHERE id=?", (pid,))
    if not rows:
        return jsonify({'error': 'Profile not found'}), 404
    row = rows[0]

    try:
        from olt_connector import poll_onu_only
        set_olt_poll_progress(pid, 'Queued', row['name'] or row['ip'])
        result = poll_onu_only(dict(row), progress_callback=lambda stage, detail='': set_olt_poll_progress(pid, stage, detail))
        set_olt_poll_progress(pid, 'Completed' if result.get('success') else 'Failed',
                              result.get('error', '') or result.get('detail', ''),
                              done=True, error=result.get('error', ''))
        return jsonify(result)
    except Exception as e:
        set_olt_poll_progress(pid, 'Failed', str(e), done=True, error=str(e))
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/olt/poll_progress', methods=['GET'])
@login_required
def get_olt_poll_progress_route():
    pid = request.args.get('id', '')
    if not pid:
        return jsonify({'error': 'id required'}), 400
    return jsonify(get_olt_poll_progress(pid))

@app.route('/api/olt/poll_uplink', methods=['POST'])
@login_required
def poll_uplink_only():
    """Poll one or more uplink interfaces only.
    Body: { id: <profile_id>, interfaces: ['gigabitethernet 0/1', ...] }
    If interfaces is omitted, uses the profiles saved uplink_ports.
    """
    d   = request.json or {}
    pid = d.get('id')
    if not pid:
        return jsonify({'error': 'id required'}), 400
    rows = query_db(OLT_DB, "SELECT * FROM olt_profiles WHERE id=?", (pid,))
    if not rows:
        return jsonify({'error': 'Profile not found'}), 404
    row = rows[0]

    interfaces = d.get('interfaces')   # list or None
    if isinstance(interfaces, str):
        interfaces = [i.strip() for i in interfaces.split(',') if i.strip()]
    try:
        from olt_connector import poll_uplink_only
        result = poll_uplink_only(dict(row), interfaces=interfaces)
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/olt/raw_output', methods=['POST'])
@login_required
def raw_output():
    """Diagnostic: connect to OLT, run a single command, return raw text output.
    Body: { id: <profile_id>, command: 'show interface gigabitethernet 0/1' }
    """
    d   = request.json or {}
    pid = d.get('id')
    cmd = (d.get('command') or '').strip()
    if not pid or not cmd:
        return jsonify({'error': 'id and command required'}), 400
    rows = query_db(OLT_DB, "SELECT * FROM olt_profiles WHERE id=?", (pid,))
    if not rows:
        return jsonify({'error': 'Profile not found'}), 404
    row = rows[0]

    try:
        from olt_connector import connect_and_run
        outputs, method, error = connect_and_run(dict(row), [cmd])
        if error:
            return jsonify({'success': False, 'error': error, 'method': method})
        raw = outputs.get(cmd, '') if outputs else ''
        return jsonify({'success': True, 'method': method, 'command': cmd,
                        'raw_output': raw, 'length': len(raw)})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/olt/onus', methods=['GET'])
@login_required
def get_onus():
    ip        = request.args.get('ip', '')
    pon_port  = request.args.get('pon_port', '')
    poll_time = request.args.get('poll_time', '')
    if ip and not poll_time:
        rows = query_db(OLT_DB,
            "SELECT MAX(poll_time) as pt FROM onu_data WHERE olt_ip=?", (ip,))
        if rows and rows[0]['pt']:
            poll_time = rows[0]['pt']
    sql    = "SELECT * FROM onu_data WHERE 1=1"
    params = []
    if ip:
        sql += " AND olt_ip=?";        params.append(ip)
    if poll_time:
        sql += " AND poll_time=?";     params.append(poll_time)
    if pon_port:
        sql += " AND pon_port=?";      params.append(pon_port)
    sql += " ORDER BY CAST(pon_port AS INT), CAST(onu_id AS INT)"
    return jsonify(query_db(OLT_DB, sql, params))

@app.route('/api/olt/sessions', methods=['GET'])
@login_required
def get_olt_sessions():
    ip = request.args.get('ip', '')
    if ip:
        return jsonify(query_db(OLT_DB,
            "SELECT * FROM olt_poll_sessions WHERE olt_ip=? ORDER BY poll_time DESC LIMIT 20", (ip,)))
    return jsonify(query_db(OLT_DB,
        "SELECT * FROM olt_poll_sessions ORDER BY poll_time DESC LIMIT 50"))

@app.route('/api/olt/poll_times', methods=['GET'])
@login_required
def get_poll_times():
    ip = request.args.get('ip', '')
    poll_date = request.args.get('date', '')
    limit = min(max(int(request.args.get('limit', 50)), 1), 500)
    sql = "SELECT DISTINCT poll_time FROM onu_data WHERE olt_ip=?"
    params = [ip]
    if poll_date:
        sql += " AND substr(poll_time, 1, 10)=?"
        params.append(poll_date)
    sql += " ORDER BY poll_time DESC LIMIT ?"
    params.append(limit)
    return jsonify(query_db(OLT_DB,
        sql, params))

@app.route('/api/olt/poll_dates', methods=['GET'])
@login_required
def get_poll_dates():
    ip = request.args.get('ip', '')
    limit = min(max(int(request.args.get('limit', 180)), 1), 365)
    return jsonify(query_db(OLT_DB,
        """SELECT substr(poll_time, 1, 10) AS poll_date, COUNT(DISTINCT poll_time) AS polls
           FROM onu_data
           WHERE olt_ip=?
           GROUP BY substr(poll_time, 1, 10)
           ORDER BY poll_date DESC
           LIMIT ?""",
        (ip, limit)))

@app.route('/api/olt/pon_ports', methods=['GET'])
@login_required
def get_pon_ports():
    ip = request.args.get('ip', '')
    return jsonify(query_db(OLT_DB,
        "SELECT DISTINCT pon_port, COUNT(*) as onu_count FROM onu_data WHERE olt_ip=? GROUP BY pon_port ORDER BY CAST(pon_port AS INT)",
        (ip,)))




@app.route('/api/olt/uplink_stats', methods=['GET'])
@login_required
def get_uplink_stats():
    ip    = request.args.get('ip', '')
    iface = request.args.get('interface', '')
    limit = int(request.args.get('limit', 5))
    sql = "SELECT * FROM uplink_stats WHERE olt_ip=?"
    params = [ip]
    if iface:
        sql += " AND interface=?"
        params.append(iface)
    sql += " ORDER BY poll_time DESC LIMIT ?"
    params.append(limit)
    return jsonify(query_db(OLT_DB, sql, params))

@app.route('/api/olt/uplink_aggregate', methods=['GET'])
@login_required
def get_uplink_aggregate():
    ip = request.args.get('ip', '')
    iface = request.args.get('interface', '')
    rng = (request.args.get('range') or 'day').strip().lower()
    if rng not in ('day', 'week', 'month'):
        rng = 'day'

    now = datetime.datetime.now()
    if rng == 'day':
        cutoff = now - datetime.timedelta(days=1)
        bucket = 'hour'
    elif rng == 'week':
        cutoff = now - datetime.timedelta(days=7)
        bucket = 'day'
    else:
        cutoff = now - datetime.timedelta(days=30)
        bucket = 'day'

    sql = f"""SELECT
        DATE_TRUNC('{bucket}', poll_time::timestamp) AS poll_time,
        olt_ip,
        COALESCE(interface, '') AS interface,
        AVG(COALESCE(in_mbps,0))  AS in_mbps,
        AVG(COALESCE(out_mbps,0)) AS out_mbps,
        COUNT(*) AS samples
      FROM uplink_stats
      WHERE olt_ip=? AND poll_time >= ?"""
    params = [ip, cutoff.replace(microsecond=0).isoformat()]
    if iface:
        sql += " AND interface=?"
        params.append(iface)
    sql += " GROUP BY poll_time, olt_ip, interface ORDER BY poll_time ASC"
    rows = query_db(OLT_DB, sql, params)
    # Normalize poll_time into ISO strings (pg may return datetime)
    for r in rows:
        pt = r.get('poll_time')
        if hasattr(pt, 'isoformat'):
            r['poll_time'] = pt.replace(microsecond=0).isoformat()
    return jsonify(rows)

@app.route('/api/olt/uplink_latest', methods=['GET'])
@login_required
def get_uplink_latest():
    ip = request.args.get('ip', '')
    # Get latest row per interface for this OLT.
    rows = query_db(OLT_DB, "SELECT * FROM uplink_stats WHERE olt_ip=? ORDER BY poll_time DESC LIMIT 50", (ip,))
    
    # Keep only latest per interface
    seen = {}
    result = []
    for r in rows:
        iface = r.get('interface','')
        if iface not in seen:
            seen[iface] = True
            result.append(r)
    return jsonify(result)


@app.route('/api/olt/onu_summary', methods=['GET'])
@login_required
def get_onu_summary():
    ip = request.args.get('ip', '')
    if ip:
        rows = query_db(OLT_DB, "SELECT COUNT(*) as total, SUM(CASE WHEN online=1 THEN 1 ELSE 0 END) as online FROM onu_data WHERE olt_ip=?", (ip,))
    else:
        rows = query_db(OLT_DB, "SELECT COUNT(*) as total, SUM(CASE WHEN online=1 THEN 1 ELSE 0 END) as online FROM onu_data")
    total = rows[0]['total'] if rows else 0
    online = rows[0]['online'] if rows and rows[0]['online'] is not None else 0
    return jsonify({'total': total, 'online': online, 'offline': max(0, total - online)})


if __name__ == '__main__':
    import ssl as _ssl
    from datetime import timedelta
    from werkzeug.serving import make_server

    app.permanent_session_lifetime = timedelta(hours=12)

    http_port  = _cfg.API_PORT
    https_port = HTTPS_PORT

    if _cfg.CONTAINER_MODE:
        from urllib.parse import urlsplit
        from waitress import serve

        origin = urlsplit(_cfg.PUBLIC_ORIGIN)
        if _cfg.PUBLIC_ORIGIN and (
            origin.scheme not in ('http', 'https') or not origin.hostname
            or origin.username is not None or origin.path or origin.query or origin.fragment
        ):
            sys.exit('SMARTNOC_PUBLIC_ORIGIN must be an HTTP or HTTPS origin.')
        serve(app, host=_cfg.WEB_BIND_HOST, port=http_port, threads=8,
              max_request_body_size=20 * 1024 * 1024, url_scheme=origin.scheme or 'http')
        sys.exit(0)

    if _cfg.PROXY_MODE:
        from urllib.parse import urlsplit
        origin = urlsplit(_cfg.PUBLIC_ORIGIN)
        if (_cfg.WEB_BIND_HOST != '127.0.0.1' or origin.scheme != 'https' or not origin.hostname
                or origin.path or origin.query or origin.fragment or origin.username is not None):
            sys.exit('Proxy mode requires a loopback API listener and a valid HTTPS public origin.')
        try:
            from waitress import serve
        except ImportError:
            sys.exit('Proxy mode requires Waitress. Install it in the Smart NOC Python environment.')
        print(f"[HTTP] Smart NOC proxy backend on http://127.0.0.1:{http_port}")
        serve(app, host='127.0.0.1', port=http_port, threads=8,
              max_request_body_size=20 * 1024 * 1024, trusted_proxy='127.0.0.1',
              trusted_proxy_headers={'x-forwarded-for', 'x-forwarded-proto'})
        sys.exit(0)

    # ── Resolve SSL certificate ────────────────────────────────────────────────
    cert_path = SSL_CERT or ''
    key_path  = SSL_KEY  or ''

    if https_port:
        if not cert_path or not key_path:
            try:
                from gen_cert import ensure_ssl_cert
                cert_path, key_path = ensure_ssl_cert(BASE_DIR)
            except Exception as e:
                print(f"[SSL] Certificate generation failed: {e}")
                print("[SSL] HTTPS disabled — fix the error above and restart.")
                https_port = 0

    # ── Build SSL context ──────────────────────────────────────────────────────
    ssl_ctx = None
    if https_port and cert_path and key_path:
        try:
            ssl_ctx = _ssl.SSLContext(_ssl.PROTOCOL_TLS_SERVER)
            ssl_ctx.load_cert_chain(certfile=cert_path, keyfile=key_path)
            ssl_ctx.minimum_version = _ssl.TLSVersion.TLSv1_2
            print(f"[SSL] TLS context ready  — cert: {cert_path}")
        except Exception as e:
            print(f"[SSL] Failed to load certificate: {e}")
            print("[SSL] HTTPS disabled.")
            ssl_ctx = None
            https_port = 0

    def _run_http():
        import socket as _socket
        target_app = None
        label = ""

        if HTTP_REDIRECT and https_port:
            from flask import Flask as _Flask, redirect as _redir, request as _req
            redir_app = _Flask("__redirect__")

            @redir_app.route("/", defaults={"path": ""})
            @redir_app.route("/<path:path>")
            def _do_redirect(path):
                host = _req.host.split(":")[0]
                target = f"https://{host}:{https_port}/{path}"
                qs = _req.query_string.decode()
                if qs:
                    target += "?" + qs
                return _redir(target, code=301)

            target_app = redir_app
            label = f"[HTTP]  Redirect  http://localhost:{http_port}  ->  https://localhost:{https_port}"
        else:
            target_app = app
            label = f"[HTTP]  Dashboard http://localhost:{http_port}"

        # Retry loop — old process may still hold the port for a few seconds
        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                srv = make_server(_cfg.WEB_BIND_HOST, http_port, target_app, threaded=True)
                print(label)
                srv.serve_forever()
                return
            except OSError as e:
                if "address" in str(e).lower() or e.errno in (98, 10048, 10049):
                    print(f"[HTTP]  Port {http_port} busy, retrying in 2s...")
                    time.sleep(2)
                else:
                    print(f"[HTTP]  Error: {e}")
                    return
        print(f"[HTTP]  Could not bind to port {http_port} after 30s — HTTP redirect disabled.")

    # ── HTTPS server — with port-busy retry ────────────────────────────────────
    def _run_https():
        if not ssl_ctx:
            return
        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                srv = make_server(_cfg.WEB_BIND_HOST, https_port, app, ssl_context=ssl_ctx, threaded=True)
                print(f"[HTTPS] Dashboard https://localhost:{https_port}")
                srv.serve_forever()
                return
            except OSError as e:
                if "address" in str(e).lower() or e.errno in (98, 10048, 10049):
                    print(f"[HTTPS] Port {https_port} busy, retrying in 2s...")
                    time.sleep(2)
                else:
                    print(f"[HTTPS] Error: {e}")
                    return
        print(f"[HTTPS] Could not bind to port {https_port} after 30s.")

    print("=" * 55)
    print(f"  Smart NOC v{APP_VERSION}  –  Starting servers")
    print("=" * 55)

    if https_port and ssl_ctx:
        t_http  = threading.Thread(target=_run_http,  daemon=True, name="http-server")
        t_https = threading.Thread(target=_run_https, daemon=True, name="https-server")
        t_http.start()
        t_https.start()
        print("=" * 55)
        try:
            while t_https.is_alive():
                t_https.join(timeout=1)
        except KeyboardInterrupt:
            print("\n[NOC] Shutting down.")
    else:
        # HTTPS disabled — run plain HTTP on main thread (with retry)
        print(f"  Dashboard : http://localhost:{http_port}")
        print("=" * 55)
        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                app.run(host=_cfg.WEB_BIND_HOST, port=http_port, debug=False)
                break
            except OSError:
                print(f"[HTTP]  Port {http_port} busy, retrying in 2s...")
                time.sleep(2)
