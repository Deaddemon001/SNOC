"""
Smart NOC - Central Configuration
Edit this file to change ports and paths.
All scripts read from this file - restart Smart NOC after any change.
"""
import os
import queue
import threading
import time

APP_VERSION = "0.6.3"

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except ImportError:
    psycopg2 = None
    RealDictCursor = None


class DatabaseUnavailable(Exception):
    """The application could not complete a database operation."""


def get_db_connection(db_path_or_name=None, *, connect_timeout=5, options=None, log_errors=True):
    """Return a PostgreSQL connection to the central Smart NOC database."""
    if not psycopg2:
        if log_errors:
            print("PostgreSQL driver not installed. Please install psycopg2-binary.")
        return None

    cfg = globals().get("POSTGRES_CONFIG", {})
    try:
        return psycopg2.connect(
            host=cfg.get("host", "localhost"),
            port=cfg.get("port", 5432),
            user=cfg.get("user", "postgres"),
            password=cfg.get("password", ""),
            dbname=cfg.get("dbname", "simplenoc"),
            connect_timeout=connect_timeout,
            options=options,
        )
    except Exception as e:
        if log_errors:
            print(f"PostgreSQL connection error: {e}")
        return None


def database_ready():
    conn = get_db_connection(connect_timeout=2, options="-c statement_timeout=2000", log_errors=False)
    if conn is None:
        return False
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            return cur.fetchone() == (1,)
    except psycopg2.Error:
        return False
    finally:
        conn.close()


def query_db(db, sql, params=(), *, raise_on_error=False, commit=False):
    conn = get_db_connection(db)
    if not conn:
        if raise_on_error:
            raise DatabaseUnavailable("PostgreSQL connection unavailable")
        return []
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(sql.replace("?", "%s"), params)
        rows = [dict(r) for r in cur.fetchall()]
        cur.close()
        if commit:
            conn.commit()
        return rows
    except Exception as e:
        print(f"Database query error: {e}\nSQL: {sql}")
        if raise_on_error:
            raise DatabaseUnavailable("PostgreSQL query failed") from e
        return []
    finally:
        conn.close()


def execute_db(db, sql, params=()):
    conn = get_db_connection(db)
    if not conn:
        return False
    try:
        cur = conn.cursor()
        cur.execute(sql.replace("?", "%s"), params)
        cur.close()
        conn.commit()
        return True
    except Exception as e:
        print(f"Database execution error: {e}\nSQL: {sql}")
        try:
            conn.rollback()
        except Exception:
            pass
        return False
    finally:
        conn.close()


# Backfill authorization once for databases created before this column existed.
# The lock serializes the migration if the API and collector start together.
SYSLOG_AUTHORIZATION_MIGRATION = """DO $$
BEGIN
    LOCK TABLE syslog_devices IN ACCESS EXCLUSIVE MODE;
    IF NOT EXISTS (
        SELECT 1 FROM pg_attribute WHERE attrelid = 'syslog_devices'::regclass
        AND attname = 'authorized' AND NOT attisdropped
    ) THEN
        ALTER TABLE syslog_devices ADD COLUMN authorized INTEGER DEFAULT 0;
        UPDATE syslog_devices SET authorized = 1;
    END IF;
END $$"""

SYSLOG_PENDING_SENDERS = """CREATE TABLE IF NOT EXISTS syslog_pending_senders (
    source_ip TEXT NOT NULL, hostname TEXT NOT NULL,
    first_seen TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    denied BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (source_ip, hostname)
)"""


class CollectorWriter:
    """Bound pending writes and reconnect to PostgreSQL after a disconnect."""

    def __init__(self, name, max_pending=5000):
        self.name = name
        self.pending = queue.Queue(maxsize=max_pending)
        self.stopping = threading.Event()
        self.drop_lock = threading.Lock()
        self.dropped = 0

    def enqueue(self, task):
        try:
            self.pending.put_nowait(task)
        except queue.Full:
            with self.drop_lock:
                self.dropped += 1
                if self.dropped == 1 or self.dropped % 1000 == 0:
                    print(f"{self.name} DB writer queue full. Dropped {self.dropped} pending writes.")

    def stop(self):
        self.stopping.set()

    def run(self, db, initialize, write, maintain=None):
        conn = None
        initialized = False
        task = None
        delay = 1
        try:
            while not self.stopping.is_set():
                if conn is None:
                    try:
                        conn = get_db_connection(db)
                        if conn is not None and not initialized:
                            with conn.cursor() as cur:
                                initialize(cur)
                            conn.commit()
                            initialized = True
                    except Exception as exc:
                        print(f"{self.name} DB initialization failed: {exc}")
                        conn.close()
                        conn = None
                    if conn is None:
                        self.stopping.wait(delay)
                        delay = min(delay * 2, 30)
                        continue
                    print(f"{self.name} DB writer connected. Queue overflow drops: {self.dropped}.")

                if maintain is not None:
                    maintain()
                if task is None:
                    try:
                        task = self.pending.get(timeout=1)
                    except queue.Empty:
                        delay = 1
                        continue

                committing = False
                try:
                    with conn.cursor() as cur:
                        on_commit = write(cur, task)
                    committing = True
                    conn.commit()
                except Exception as exc:
                    print(f"{self.name} DB writer error: {exc}")
                    code = getattr(exc, 'pgcode', None)
                    disconnected = (
                        conn.closed
                        or isinstance(exc, psycopg2.InterfaceError)
                        or (isinstance(exc, psycopg2.OperationalError) and code is None)
                        or (code or '').startswith('08')
                        or code in ('57P01', '57P02', '57P03')
                    )
                    if not disconnected:
                        try:
                            conn.rollback()
                        except psycopg2.Error:
                            disconnected = True
                    if disconnected:
                        conn.close()
                        conn = None
                        # An interrupted commit may already have succeeded on the server.
                        if not committing:
                            self.stopping.wait(delay)
                            delay = min(delay * 2, 30)
                            continue
                        print(f"{self.name} DB writer could not verify the commit. Write will not be replayed.")
                    self.stopping.wait(delay)
                    delay = min(delay * 2, 30)
                else:
                    delay = 1
                    if on_commit is not None:
                        try:
                            on_commit()
                        except Exception as exc:
                            print(f"{self.name} post-commit callback failed: {exc}")
                self.pending.task_done()
                task = None
        finally:
            if conn is not None:
                conn.close()


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
DASHBOARD = BASE_DIR

TRAP_DB = os.path.join(DATA_DIR, "traps.db")
SYSLOG_DB = os.path.join(DATA_DIR, "syslog.db")
PING_DB = os.path.join(DATA_DIR, "ping.db")
AUTH_DB = os.path.join(DATA_DIR, "auth.db")
TFTP_DB = os.path.join(DATA_DIR, "tftp.db")
OLT_DB = os.path.join(DATA_DIR, "olt.db")
BACKUP_DIR = os.path.join(BASE_DIR, "backups")

API_PORT = 5000
HTTPS_PORT = 5443
HTTP_REDIRECT = False
PROXY_MODE = os.getenv("SMARTNOC_PROXY_MODE") == "1"
WEB_BIND_HOST = os.getenv("SMARTNOC_WEB_BIND_HOST", "127.0.0.1" if PROXY_MODE else "0.0.0.0")
PUBLIC_ORIGIN = os.getenv("SMARTNOC_PUBLIC_ORIGIN", "").rstrip("/")
SECURE_SESSION_COOKIE = PUBLIC_ORIGIN.startswith("https://")

SSL_CERT = ""
SSL_KEY = ""

SNMP_PORT = 162
SYSLOG_PORT = 5141
TFTP_PORT = 69
COLLECTOR_BIND_HOST = os.getenv("SMARTNOC_COLLECTOR_BIND_HOST", "0.0.0.0")
CONTAINER_MODE = os.getenv("SMARTNOC_CONTAINER_MODE") == "1"
SERVICE_STATE_DIR = os.path.join(DATA_DIR, "service-state")
if CONTAINER_MODE:
    SNMP_PORT = 1162
    TFTP_PORT = 1069

# Smart NOC now runs only on PostgreSQL.
DB_TYPE = "postgres"

POSTGRES_CONFIG = {
    "host": os.getenv("SMARTNOC_PGHOST", os.getenv("SIMPLENOC_PGHOST", "localhost")),
    "port": int(os.getenv("SMARTNOC_PGPORT", os.getenv("SIMPLENOC_PGPORT", "5432"))),
    "user": os.getenv("SMARTNOC_PGUSER", os.getenv("SIMPLENOC_PGUSER", "adminsql")),
    "password": os.getenv("SMARTNOC_PGPASSWORD", os.getenv("SIMPLENOC_PGPASSWORD", "adminsql")),
    "dbname": os.getenv("SMARTNOC_PGDBNAME", os.getenv("SIMPLENOC_PGDBNAME", "simplenoc")),
}

OFFLINE_AFTER_SECS = 120
PING_INTERVAL_SECS = 10

# Retention limits in days for each PostgreSQL-backed module (defaults).
# Admins can override these from the dashboard Settings menu (stored in noc_settings).
TRAP_RETENTION_DAYS = 30
SYSLOG_RETENTION_DAYS = 7
SYSLOG_ROTATE_AT_BYTES = 200_000_000
SYSLOG_KEEP_BYTES = 100_000_000
PING_RETENTION_DAYS = 15
TFTP_RETENTION_DAYS = 90
ALERT_LOG_RETENTION_DAYS = 30
OLT_DATA_RETENTION_DAYS = 30
OLT_SESSION_RETENTION_DAYS = 30

# Maximum log file size (50 MB) and retained tail size on trim (25 MB).
MAX_LOG_FILE_BYTES = 50 * 1024 * 1024
LOG_TRIM_TARGET_BYTES = 25 * 1024 * 1024

_LOG_LOCKS_GUARD = threading.Lock()
_LOG_LOCKS = {}


def collector_heartbeat(service, label):
    interval = 10 if CONTAINER_MODE else 300
    while True:
        if CONTAINER_MODE:
            try:
                os.makedirs(SERVICE_STATE_DIR, exist_ok=True)
                with open(os.path.join(SERVICE_STATE_DIR, service), "w", encoding="ascii"):
                    pass
            except OSError as exc:
                print(f"[HEARTBEAT] Unable to record {label}: {exc}")
        else:
            print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] [HEARTBEAT] {label} is running healthy.")
        time.sleep(interval)


def _get_log_lock(log_path):
    key = os.path.abspath(log_path)
    with _LOG_LOCKS_GUARD:
        lock = _LOG_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _LOG_LOCKS[key] = lock
        return lock


def trim_log_file_if_needed(log_path, max_bytes=MAX_LOG_FILE_BYTES, keep_bytes=LOG_TRIM_TARGET_BYTES):
    """Trim a log file to its newest `keep_bytes` (on a newline boundary) if it exceeds `max_bytes`."""
    lock = _get_log_lock(log_path)
    with lock:
        try:
            if not os.path.exists(log_path):
                return False
            size = os.path.getsize(log_path)
            if size <= max_bytes:
                return False
            keep = min(max(1, keep_bytes), max_bytes)
            tmp_path = f"{log_path}.trim.tmp"
            with open(log_path, "rb") as src:
                offset = max(0, size - keep)
                src.seek(offset)
                tail = src.read()
                if offset > 0:
                    nl = tail.find(b"\n")
                    if nl != -1 and nl + 1 < len(tail):
                        tail = tail[nl + 1:]
            with open(tmp_path, "wb") as dst:
                dst.write(tail)
            os.replace(tmp_path, log_path)
            return True
        except Exception:
            try:
                tmp_path = f"{log_path}.trim.tmp"
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except Exception:
                pass
            return False


def trim_all_logs_in_dir(logs_dir, max_bytes=MAX_LOG_FILE_BYTES, keep_bytes=LOG_TRIM_TARGET_BYTES):
    """Enforce the size cap across all `.log` files in `logs_dir`."""
    if not logs_dir or not os.path.isdir(logs_dir):
        return
    try:
        for name in os.listdir(logs_dir):
            if name.lower().endswith(".log"):
                trim_log_file_if_needed(os.path.join(logs_dir, name), max_bytes=max_bytes, keep_bytes=keep_bytes)
    except Exception:
        pass


def pipe_process_output_to_log(proc, log_path, max_bytes=MAX_LOG_FILE_BYTES, keep_bytes=LOG_TRIM_TARGET_BYTES):
    """Stream a subprocess stdout/stderr pipe to `log_path` while keeping file size <= `max_bytes`."""
    os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
    trim_log_file_if_needed(log_path, max_bytes=max_bytes, keep_bytes=keep_bytes)

    def _pump():
        fh = None
        current_size = 0
        try:
            fh = open(log_path, "ab")
            try:
                current_size = os.path.getsize(log_path)
            except Exception:
                current_size = 0
            while True:
                line = proc.stdout.readline()
                if not line:
                    break
                if len(line) > max_bytes:
                    line = line[-min(keep_bytes, max_bytes):]
                if current_size + len(line) > max_bytes:
                    try:
                        fh.flush()
                        fh.close()
                    except Exception:
                        pass
                    fh = None
                    trim_threshold = max(0, max_bytes - len(line))
                    trim_log_file_if_needed(log_path, max_bytes=trim_threshold, keep_bytes=min(keep_bytes, trim_threshold))
                    fh = open(log_path, "ab")
                    try:
                        current_size = os.path.getsize(log_path)
                    except Exception:
                        current_size = 0
                fh.write(line)
                fh.flush()
                current_size += len(line)
        except Exception:
            pass
        finally:
            if fh is not None:
                try:
                    fh.flush()
                    fh.close()
                except Exception:
                    pass
            try:
                if proc.stdout is not None:
                    proc.stdout.close()
            except Exception:
                pass

    t = threading.Thread(target=_pump, daemon=True, name=f"log-pump-{os.path.basename(log_path)}")
    t.start()
    return t


os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(BACKUP_DIR, exist_ok=True)
