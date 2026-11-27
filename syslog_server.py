"""
Smart NOC v0.6.0 - Syslog Server
Listens on UDP port defined in noc_config.py (default 514)
Change SYSLOG_PORT in noc_config.py to use a custom port
"""
import socket, datetime, threading, re, time
import noc_config as cfg
from noc_config import execute_db, query_db
from alert_engine import process_alert

DB_PATH     = cfg.SYSLOG_DB
SYSLOG_PORT = cfg.SYSLOG_PORT
OFFLINE_S   = cfg.OFFLINE_AFTER_SECS
writer = cfg.CollectorWriter("Syslog")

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

UPLINK_PATTERN = re.compile(r'Uplink-port\s+([\d/]+)\s+(Up|Down)', re.IGNORECASE)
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
        p = task[1]
        cur.execute("""SELECT 1 FROM syslog_devices
            WHERE olt_hostname=%s AND source_ip=%s AND authorized=1 FOR SHARE""",
            (p['olt_hostname'], p['source_ip']))
        if cur.fetchone() is None:
            return
        sql = """INSERT INTO syslog
            (timestamp,source_ip,olt_hostname,olt_id,facility,severity,severity_num,
             hostname,process,message,event_tag,onu_pon,onu_id,onu_sn,raw)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"""

        cur.execute(sql, (p['timestamp'], p['source_ip'], p['olt_hostname'], p['olt_id'],
             p['facility'], p['severity'], p['severity_num'],
             p['hostname'], p['process'], p['message'], p['event_tag'],
             p['onu_pon'], p['onu_id'], p['onu_sn'], p['raw']))
        cur.execute("""UPDATE syslog_devices SET last_seen=GREATEST(last_seen,%s), status='receiving'
            WHERE olt_hostname=%s AND source_ip=%s""", (p['timestamp'], p['olt_hostname'], p['source_ip']))
        return lambda: process_alert(p['olt_hostname'], p['message'], p['timestamp'])

    elif t == 'offline':
        now_dt = datetime.datetime.now()
        standby_threshold = (now_dt - datetime.timedelta(seconds=OFFLINE_S)).isoformat()
        offline_threshold = (now_dt - datetime.timedelta(hours=1)).isoformat()

        q1 = "UPDATE syslog_devices SET status='offline' WHERE last_seen < %s AND status != 'offline'"
        q2 = "UPDATE syslog_devices SET status='standby' WHERE last_seen >= %s AND last_seen < %s AND status IN ('receiving','online')"

        cur.execute(q1, (offline_threshold,))
        cur.execute(q2, (offline_threshold, standby_threshold))


def db_writer():
    last_rotate_check = time.monotonic()
    last_prune_check = last_rotate_check

    def maintain():
        nonlocal last_rotate_check, last_prune_check
        now_ts = time.monotonic()

        # Size Check (every 60s)
        if now_ts - last_rotate_check > 60:
            try:
                size_rows = query_db(DB_PATH, "SELECT pg_total_relation_size('syslog') AS size_bytes")
                if size_rows and size_rows[0].get('size_bytes') is not None:
                    size_mb = size_rows[0]['size_bytes'] / (1024 * 1024)
                    if size_mb >= 150:
                        print(f"Syslog table size is {size_mb:.1f}MB. Check the configured retention period.")
            except Exception as e:
                print(f"Postgres size check error: {e}")
            last_rotate_check = now_ts

        # PostgreSQL Pruning (every 1 hour)
        if now_ts - last_prune_check > 3600:
            retention_days = getattr(cfg, "SYSLOG_RETENTION_DAYS", 7)
            if retention_days > 0:
                cutoff = (datetime.datetime.now() - datetime.timedelta(days=retention_days)).isoformat()
                if execute_db(DB_PATH, """DELETE FROM syslog WHERE id IN (
                    SELECT id FROM syslog WHERE timestamp < ? ORDER BY timestamp LIMIT 10000)""", (cutoff,)):
                    print(f"Pruned syslogs older than {cutoff}")
            execute_db(DB_PATH, "DELETE FROM syslog_pending_senders WHERE last_seen < NOW() - INTERVAL '7 days'")
            last_prune_check = now_ts

    writer.run(DB_PATH, init_db, write_task, maintain)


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

            tag = parsed['event_tag']
            sev = parsed['severity']
            msg = parsed['message']

            # Console output — only show OLT-level events
            if tag in OLT_EVENTS:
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

            # Recheck approval in the writer before storing or evaluating alerts.
            writer.enqueue(('log',    parsed))
        except KeyboardInterrupt:
            writer.stop()
            break
        except Exception as e:
            print(f"Syslog error: {e}")

if __name__ == '__main__':
    start()
