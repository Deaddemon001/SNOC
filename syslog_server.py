"""
Smart NOC v0.6.0 - Syslog Server
Listens on UDP port defined in noc_config.py (default 514)
Change SYSLOG_PORT in noc_config.py to use a custom port
"""
import socket, datetime, threading, re, time, sys
import noc_config as cfg
from noc_config import execute_db, query_db
from network_map import init_map_schema, record_port_state

DB_PATH     = cfg.SYSLOG_DB
SYSLOG_PORT = cfg.SYSLOG_PORT
OFFLINE_S   = cfg.OFFLINE_AFTER_SECS
writer = cfg.CollectorWriter("Syslog")

# Measure the UTF-8 data represented by each live row, independently of table and index bloat.
EVENT_BYTES = "octet_length(convert_to(s::text, 'UTF8'))"
RETENTION_BATCH = 1000

# ── SYSLOG PARSING ────────────────────────────────────────────────────────────
SEVERITY = {0:'Emergency',1:'Alert',2:'Critical',3:'Error',4:'Warning',5:'Notice',6:'Info',7:'Debug'}
FACILITY = {0:'kernel',1:'user',2:'mail',3:'system',4:'auth',5:'syslog',6:'lpr',7:'news',
            8:'uucp',9:'cron',10:'authpriv',11:'ftp',16:'local0',17:'local1',18:'local2',
            19:'local3',20:'local4',21:'local5',22:'local6',23:'local7'}
SEVERITY_LABEL = {0:'Emergency',1:'Alert',2:'Critical',3:'Major',4:'Warning',5:'Notice',6:'Info',7:'Debug'}

# Order matters — specific patterns before general ones
EVENT_PATTERNS = [
    # ── OLT UPLINK PORT (all ports: 0/9, 0/10, 0/11, 1/0 etc.) ─────────────
    ('uplink-port',                    'UPLINK'),      # parsed further below

    # ── OLT USER LOGIN/LOGOUT (web and vty) ──────────────────────────────────
    ('logged out from',                'USER_LOGOUT'), # must be before logged in
    ('logged in from',                 'USER_LOGIN'),
    ('login failed',                   'LOGIN_FAILED'),

    # ── OLT SYSTEM ───────────────────────────────────────────────────────────
    ('cold start',                     'OLT_COLD_START'),
    ('warm start',                     'OLT_WARM_START'),
    ('reboot',                         'OLT_REBOOT'),

    # ── ONU (stored but filtered from OLT events view) ───────────────────────
    ('onu offline',                    'ONU_OFFLINE'),
    ('onu online',                     'ONU_ONLINE'),
    ('onu dying gasp',                 'ONU_DYING_GASP'),
    ('onu register',                   'ONU_REGISTER'),
    ('onu deregist',                   'ONU_DEREGISTER'),
    ('onu bip8',                       'ONU_BIP8_ERR'),
    ('onu los',                        'ONU_LOS'),
]

# OLT-level events shown in main events dashboard
OLT_EVENTS = {
    'UPLINK_UP', 'UPLINK_DOWN',
    'USER_LOGIN', 'USER_LOGOUT', 'LOGIN_FAILED',
    'OLT_COLD_START', 'OLT_WARM_START', 'OLT_REBOOT',
}

ONU_PATTERN = re.compile(r'PON\s+(\d+/\d+)\s+ONU\s+(\d+)(?:\s+sn\s+(\S+))?', re.IGNORECASE)

def detect_event(msg):
    ml = msg.lower()
    for pat, tag in EVENT_PATTERNS:
        if pat in ml:
            if tag == 'UPLINK':
                # Determine up or down from message
                return 'UPLINK_DOWN' if 'down' in ml else 'UPLINK_UP'
            return tag
    return 'GENERAL'

UPLINK_PATTERN = re.compile(
    r'\buplink[- ]port\s+([a-z0-9][a-z0-9/_.:-]{0,39})\s+(?:is\s+)?(up|down)\b',
    re.IGNORECASE,
)
LOGIN_PATTERN  = re.compile(r'User\s+(\S+)\s+logged\s+(in|out)\s+from\s+([\d.]+)(?:\s+on\s+(\S+))?', re.IGNORECASE)
FAIL_PATTERN   = re.compile(r'User\s+(\S+)\s+login\s+failed\s+from\s+([\d.]+)', re.IGNORECASE)

def extract_onu(msg):
    m = ONU_PATTERN.search(msg)
    if m:
        return m.group(1), m.group(2), m.group(3) or ''
    return '', '', ''

def extract_uplink(msg):
    m = UPLINK_PATTERN.search(msg)
    if m:
        return m.group(1), m.group(2).upper()  # port, state
    return '', ''

def extract_login(msg):
    m = LOGIN_PATTERN.search(msg)
    if m:
        return m.group(1), m.group(3)  # username, from_ip
    return '', ''

def parse_syslog(data, source_ip):
    raw  = data.decode('utf-8', errors='replace').strip()
    out  = dict(source_ip=source_ip, timestamp=datetime.datetime.now().isoformat(),
                facility='system', severity='Info', severity_num=6,
                hostname=source_ip, process='', message=raw, raw=raw)
    m = re.match(r'<(\d+)>(.*)', raw, re.DOTALL)
    if not m:
        return out
    pri  = int(m.group(1))
    rest = m.group(2).strip()
    out['facility']     = FACILITY.get(pri >> 3, str(pri >> 3))
    out['severity']     = SEVERITY_LABEL.get(pri & 7, 'Info')
    out['severity_num'] = pri & 7

    # RFC 3164: "MMM DD HH:MM:SS HOSTNAME PROCESS[PID]: MSG"
    ts = re.match(r'(\w{3}\s+\d{1,2}\s+[\d:]+)\s+(.*)', rest, re.DOTALL)
    if ts:
        rest = ts.group(2).strip()
    parts = rest.split(None, 1)
    if parts:
        out['hostname'] = parts[0]
        remainder = parts[1] if len(parts) > 1 else ''
        pm = re.match(r'(\S+?)(?:\[\d+\])?:\s*(.*)', remainder, re.DOTALL)
        if pm:
            out['process'] = pm.group(1)
            out['message'] = pm.group(2).strip()
        else:
            out['message'] = remainder.strip()
    return out

# ── DATABASE ──────────────────────────────────────────────────────────────────
def init_db(cur):
    init_map_schema(cur)
    pk = "SERIAL"
    
    # Ensure tables exist
    cur.execute(f'''CREATE TABLE IF NOT EXISTS syslog (
        id {pk},
        timestamp TEXT, source_ip TEXT, olt_hostname TEXT, olt_id TEXT,
        facility TEXT, severity TEXT, severity_num INTEGER,
        hostname TEXT, process TEXT, message TEXT, event_tag TEXT,
        onu_pon TEXT, onu_id TEXT, onu_sn TEXT, raw TEXT)''')
    
    cur.execute('''CREATE TABLE IF NOT EXISTS syslog_devices (
        olt_hostname TEXT PRIMARY KEY, source_ip TEXT, olt_id TEXT,
        name TEXT, last_seen TEXT, status TEXT DEFAULT 'unknown',
        olt_mac TEXT DEFAULT '',
        authorized INTEGER DEFAULT 0)''')

    cur.execute(cfg.SYSLOG_AUTHORIZATION_MIGRATION)
    cur.execute(cfg.SYSLOG_PENDING_SENDERS)

    cur.execute('''CREATE TABLE IF NOT EXISTS mac_mapping (
        olt_mac      TEXT PRIMARY KEY,
        olt_hostname TEXT,
        description  TEXT DEFAULT '',
        created_at   TEXT)''')

    # Add indexes for performance
    cur.execute("CREATE INDEX IF NOT EXISTS idx_syslog_timestamp ON syslog (timestamp DESC)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_syslog_olt ON syslog (olt_hostname)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_syslog_tag ON syslog (event_tag)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_syslog_retention ON syslog (timestamp NULLS FIRST, id)")
    init_retention(cur)


def init_retention(cur):
    # Serialize the one-time baseline with ingestion and other table writers.
    cur.execute("SELECT pg_advisory_xact_lock(71460, 1)")
    cur.execute("""CREATE TABLE IF NOT EXISTS syslog_retention_state (
        singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
        live_bytes BIGINT NOT NULL, rotating BOOLEAN NOT NULL)""")
    cur.execute("SELECT 1 FROM syslog_retention_state WHERE singleton")
    if cur.fetchone():
        return
    cur.execute("LOCK TABLE syslog IN SHARE ROW EXCLUSIVE MODE")
    cur.execute(f"""INSERT INTO syslog_retention_state (live_bytes, rotating)
        SELECT total, total >= %s FROM (
            SELECT COALESCE(SUM({EVENT_BYTES}), 0) AS total FROM syslog s
        ) baseline""", (cfg.SYSLOG_ROTATE_AT_BYTES,))
    cur.execute("""CREATE OR REPLACE FUNCTION update_syslog_retention_bytes() RETURNS trigger
    LANGUAGE plpgsql AS $$
    DECLARE
        added_bytes BIGINT := 0;
        removed_bytes BIGINT := 0;
        change_bytes BIGINT;
    BEGIN
        IF TG_OP = 'TRUNCATE' THEN
            UPDATE syslog_retention_state SET live_bytes=0, rotating=FALSE WHERE singleton;
            RETURN NULL;
        END IF;
        IF TG_OP IN ('INSERT', 'UPDATE') THEN
            SELECT COALESCE(SUM(octet_length(convert_to(s::text, 'UTF8'))), 0) INTO added_bytes FROM new_events s;
        END IF;
        IF TG_OP IN ('DELETE', 'UPDATE') THEN
            SELECT COALESCE(SUM(octet_length(convert_to(s::text, 'UTF8'))), 0) INTO removed_bytes FROM old_events s;
        END IF;
        change_bytes := added_bytes - removed_bytes;
        IF change_bytes = 0 THEN RETURN NULL; END IF;
        UPDATE syslog_retention_state SET live_bytes=live_bytes + change_bytes,
            rotating=rotating OR live_bytes + change_bytes >= TG_ARGV[0]::bigint
            WHERE singleton;
        RETURN NULL;
    END $$""")
    for operation, tables in (
        ('INSERT', 'NEW TABLE AS new_events'),
        ('UPDATE', 'OLD TABLE AS old_events NEW TABLE AS new_events'),
        ('DELETE', 'OLD TABLE AS old_events'),
    ):
        cur.execute(f"""CREATE TRIGGER syslog_retention_{operation.lower()} AFTER {operation} ON syslog
            REFERENCING {tables} FOR EACH STATEMENT EXECUTE FUNCTION update_syslog_retention_bytes(%s)""",
            (str(cfg.SYSLOG_ROTATE_AT_BYTES),))
    cur.execute("""CREATE TRIGGER syslog_retention_truncate AFTER TRUNCATE ON syslog
        FOR EACH STATEMENT EXECUTE FUNCTION update_syslog_retention_bytes()""")


# ── DB WRITER ─────────────────────────────────────────────────────────────────
def write_task(cur, task):
    t = task[0]

    if t == 'pending':
        _, source, hostname = task
        cur.execute("""INSERT INTO syslog_pending_senders (source_ip, hostname)
            SELECT %s, %s
            WHERE NOT EXISTS (
                SELECT 1 FROM syslog_devices WHERE source_ip=%s AND olt_hostname=%s AND authorized IN (1,2)
            ) AND (
                EXISTS (SELECT 1 FROM syslog_pending_senders WHERE source_ip=%s AND hostname=%s)
                OR (SELECT COUNT(*) FROM syslog_pending_senders) < 500
            )
            ON CONFLICT (source_ip, hostname) DO UPDATE SET last_seen=NOW()""",
            (source, hostname, source, hostname, source, hostname))
    elif t == 'log':
        from alert_engine import match_rule, process_alert

        p = task[1]
        cur.execute("""SELECT 1 FROM syslog_devices
            WHERE olt_hostname=%s AND source_ip=%s AND authorized=1 FOR SHARE""",
            (p['olt_hostname'], p['source_ip']))
        if cur.fetchone() is None:
            return
        cur.execute("""UPDATE syslog_devices SET last_seen=GREATEST(last_seen,%s), status='receiving'
            WHERE olt_hostname=%s AND source_ip=%s""", (p['timestamp'], p['olt_hostname'], p['source_ip']))
        port, state = extract_uplink(p['message'])
        if port:
            record_port_state(cur, p['source_ip'], p['olt_hostname'], port.lower(), state.lower(), p['timestamp'])
        cur.execute("""SELECT to_jsonb(r) FROM alert_rules r
            WHERE enabled=1 AND COALESCE(NULLIF(source_type,''),'syslog')='syslog'""")
        matching_rules = [rule for (rule,) in cur.fetchall()
                          if match_rule(rule, p['olt_hostname'], p['message'], 'syslog', p['source_ip'])]
        if not matching_rules:
            return
        sql = """INSERT INTO syslog
            (timestamp,source_ip,olt_hostname,olt_id,facility,severity,severity_num,
             hostname,process,message,event_tag,onu_pon,onu_id,onu_sn,raw)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"""

        cur.execute(sql, (p['timestamp'], p['source_ip'], p['olt_hostname'], p['olt_id'],
             p['facility'], p['severity'], p['severity_num'],
             p['hostname'], p['process'], p['message'], p['event_tag'],
             p['onu_pon'], p['onu_id'], p['onu_sn'], p['raw']))
        def after_insert():
            log_matching_event(p)
            process_alert(p['olt_hostname'], p['message'], p['timestamp'], matching_rules)

        return after_insert

    elif t == 'offline':
        now_dt = datetime.datetime.now()
        standby_threshold = (now_dt - datetime.timedelta(seconds=OFFLINE_S)).isoformat()
        offline_threshold = (now_dt - datetime.timedelta(hours=1)).isoformat()

        q1 = "UPDATE syslog_devices SET status='offline' WHERE last_seen < %s AND status != 'offline'"
        q2 = "UPDATE syslog_devices SET status='standby' WHERE last_seen >= %s AND last_seen < %s AND status IN ('receiving','online')"

        cur.execute(q1, (offline_threshold,))
        cur.execute(q2, (offline_threshold, standby_threshold))


def log_matching_event(event):
    hostname, sev, tag, msg, src = (event[key] for key in ('olt_hostname', 'severity', 'event_tag', 'message', 'source_ip'))
    if tag not in OLT_EVENTS:
        return
    if 'UPLINK' in tag:
        port, state = extract_uplink(msg)
        print(f"[{hostname}] [{sev}] [{tag}] Uplink-port {port} is {state} | {src}")
    elif 'LOGIN' in tag or 'LOGOUT' in tag:
        lm = LOGIN_PATTERN.search(msg)
        if lm:
            via = lm.group(4) or 'unknown'
            print(f"[{hostname}] [{sev}] [{tag}] User:{lm.group(1)} From:{lm.group(3)} Via:{via.upper()} | {src}")
        else:
            fm = FAIL_PATTERN.search(msg)
            if fm:
                print(f"[{hostname}] [{sev}] [{tag}] FAILED User:{fm.group(1)} From:{fm.group(2)} | {src}")
    else:
        print(f"[{hostname}] [{sev}] [{tag}] {src} | {msg[:60]}")


def db_writer():
    writer.run(DB_PATH, init_db, write_task)


def retention_cutoff():
    days = cfg.SYSLOG_RETENTION_DAYS
    return (datetime.datetime.now() - datetime.timedelta(days=days)).isoformat() if days > 0 else None


def prune_syslog_batch(cur, cutoff, bytes_to_remove):
    if bytes_to_remove is None:
        cur.execute("""DELETE FROM syslog WHERE ctid = ANY(ARRAY(
            SELECT ctid FROM syslog WHERE timestamp < %s
            ORDER BY timestamp NULLS FIRST, id LIMIT %s))""", (cutoff, RETENTION_BATCH))
        return cur.rowcount
    cur.execute(f"""WITH oldest AS MATERIALIZED (
        SELECT s.ctid AS row_location, s.timestamp, s.id, {EVENT_BYTES} AS bytes
        FROM syslog s ORDER BY s.timestamp NULLS FIRST, s.id LIMIT %s
    ), batch AS (
        SELECT row_location, SUM(bytes) OVER (ORDER BY timestamp NULLS FIRST, id) - bytes AS earlier_bytes
        FROM oldest
    ) DELETE FROM syslog WHERE ctid = ANY(ARRAY(SELECT row_location FROM batch WHERE earlier_bytes < %s))""",
        (RETENTION_BATCH, bytes_to_remove))
    return cur.rowcount


def run_syslog_retention(conn, cutoff):
    with conn.cursor() as cur:
        cur.execute("SELECT pg_try_advisory_lock(71460, 2)")
        if not cur.fetchone()[0]:
            return
        cur.execute("SELECT to_regclass('syslog_retention_state')")
        if cur.fetchone()[0] is None:
            return
        cur.execute("SELECT live_bytes, rotating FROM syslog_retention_state WHERE singleton")
        before, rotating = cur.fetchone()
        conn.commit()

        if rotating:
            deleted = 0
            current = before
            while current > cfg.SYSLOG_KEEP_BYTES and not writer.stopping.is_set():
                count = prune_syslog_batch(cur, None, current - cfg.SYSLOG_KEEP_BYTES)
                cur.execute("SELECT live_bytes FROM syslog_retention_state WHERE singleton")
                current = cur.fetchone()[0]
                conn.commit()
                deleted += count
                if not count:
                    break
            cur.execute("""UPDATE syslog_retention_state SET rotating=FALSE
                WHERE singleton AND live_bytes <= %s""", (cfg.SYSLOG_KEEP_BYTES,))
            conn.commit()
            print(f"[SYSLOG RETENTION] Size rotation: removed {deleted} events, {before:,} -> {current:,} live bytes.")

        if cutoff:
            deleted = 0
            while not writer.stopping.is_set():
                count = prune_syslog_batch(cur, cutoff, None)
                conn.commit()
                deleted += count
                if count < RETENTION_BATCH:
                    break
            if deleted:
                print(f"[SYSLOG RETENTION] Removed {deleted} expired events older than {cutoff}.")


def retention_worker():
    next_age_check = 0
    while not writer.stopping.wait(5):
        now = time.monotonic()
        check_age = now >= next_age_check
        conn = cfg.get_db_connection(DB_PATH)
        if conn is not None:
            try:
                run_syslog_retention(conn, retention_cutoff() if check_age else None)
                if check_age and execute_db(DB_PATH, "DELETE FROM syslog_pending_senders WHERE last_seen < NOW() - INTERVAL '7 days'"):
                    next_age_check = now + 3600
            except Exception as exc:
                print(f"[SYSLOG RETENTION] Cleanup error: {exc}")
            finally:
                conn.close()


def preview_retention():
    rows = query_db(DB_PATH, f"""WITH measured AS (
        SELECT s.timestamp, s.id, {EVENT_BYTES} AS bytes FROM syslog s
    ), totals AS (
        SELECT timestamp, bytes, SUM(bytes) OVER () AS total,
            SUM(bytes) OVER (ORDER BY timestamp NULLS FIRST, id) - bytes AS older_bytes
        FROM measured
    ) SELECT COUNT(*) AS events, COALESCE(MAX(total), 0) AS live_bytes,
        COUNT(*) FILTER (WHERE (total >= %s AND older_bytes < total - %s) OR timestamp < %s) AS events_to_remove,
        pg_total_relation_size('syslog') AS allocated_bytes FROM totals""",
        (cfg.SYSLOG_ROTATE_AT_BYTES, cfg.SYSLOG_KEEP_BYTES, retention_cutoff()), raise_on_error=True)
    print("Syslog retention preview (read-only):")
    for key, value in rows[0].items():
        print(f"  {key}: {value:,}")


def offline_checker():
    while True:
        time.sleep(30)
        writer.enqueue(('offline',))

def heartbeat_worker(service_name):
    """Log a heartbeat message every 5 minutes."""
    while True:
        try:
            now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            print(f"[{now}] [HEARTBEAT] {service_name} is running healthy.")
        except Exception:
            pass
        time.sleep(300)

def start():
    threading.Thread(target=db_writer,       daemon=True).start()
    threading.Thread(target=retention_worker, daemon=True).start()
    threading.Thread(target=offline_checker,  daemon=True).start()
    threading.Thread(target=heartbeat_worker, args=("Syslog Server",), daemon=True).start()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((cfg.COLLECTOR_BIND_HOST, SYSLOG_PORT))
    print(f"Syslog server listening on UDP port {SYSLOG_PORT}...")

    known_senders = {}
    next_refresh = 0
    discovery_window = 0
    discoveries = set()
    while True:
        try:
            data, addr = sock.recvfrom(4096)
            src     = addr[0]
            parsed  = parse_syslog(data, src)
            hostname = parsed['hostname']
            now = time.monotonic()
            if now >= next_refresh:
                known_senders = {
                    (row['source_ip'], row['olt_hostname']): row['authorized']
                    for row in query_db(DB_PATH, """SELECT source_ip, olt_hostname, authorized
                        FROM syslog_devices WHERE authorized IN (1,2)""")
                }
                next_refresh = now + 5
            sender = (src, hostname)
            if known_senders.get(sender) != 1:
                if now >= discovery_window:
                    discoveries.clear()
                    discovery_window = now + 30
                if known_senders.get(sender) != 2 and len(discoveries) < 30 and sender not in discoveries:
                    discoveries.add(sender)
                    writer.enqueue(('pending', src, hostname))
                continue
            onu_pon, onu_id, onu_sn = extract_onu(parsed['message'])
            parsed['olt_hostname'] = hostname
            parsed['olt_id']       = hostname
            parsed['event_tag']    = detect_event(parsed['message'])
            parsed['onu_pon']      = onu_pon
            parsed['onu_id']       = onu_id
            parsed['onu_sn']       = onu_sn

            # Recheck approval in the writer before storing or evaluating alerts.
            writer.enqueue(('log',    parsed))
        except KeyboardInterrupt:
            writer.stop()
            break
        except Exception as e:
            print(f"Syslog error: {e}")

if __name__ == '__main__':
    if sys.argv[1:] == ['--retention-preview']:
        preview_retention()
    else:
        start()
