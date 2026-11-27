"""
Smart NOC v0.6.0 - SNMP Trap Receiver
Listens on UDP port 162 for SNMP v1/v2c traps from OLTs.py (default 162)
Identifies OLTs by MAC address from Vsol trap varbinds
"""
from pysnmp.carrier.asyncio.dgram import udp
from pysnmp.entity import engine
from pysnmp.entity import config as snmp_config
from pysnmp.entity.rfc3413 import ntfrcv
import re, socket, datetime, threading, time
import noc_config as cfg
from vsol_mib import translate_trap, get_olt_mac, mac_to_olt_id, is_heartbeat

DB_PATH    = cfg.TRAP_DB
SNMP_PORT  = cfg.SNMP_PORT
OFFLINE_S  = cfg.OFFLINE_AFTER_SECS
writer = cfg.CollectorWriter("Trap")

# ── DATABASE ──────────────────────────────────────────────────────────────────
def init_db(cur):
    pk = "SERIAL"
    
    cur.execute(f'''CREATE TABLE IF NOT EXISTS traps (
        id        {pk},
        timestamp TEXT, source_ip TEXT, olt_mac TEXT,
        olt_id TEXT, oid TEXT, oid_name TEXT, value TEXT)''')
    
    cur.execute('''CREATE TABLE IF NOT EXISTS devices (
        olt_mac   TEXT PRIMARY KEY, source_ip TEXT, olt_id TEXT,
        name TEXT, last_seen TEXT, status TEXT DEFAULT 'unknown')''')
    
    cur.execute(f'''CREATE TABLE IF NOT EXISTS events (
        id        {pk},
        timestamp TEXT, olt_mac TEXT, olt_id TEXT,
        alarm_type TEXT, alarm_name TEXT, severity TEXT,
        onu_id TEXT, pon_slot TEXT, alarm_port TEXT,
        description TEXT, status TEXT)''')

    cur.execute("CREATE INDEX IF NOT EXISTS idx_traps_timestamp ON traps (timestamp DESC)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_events_timestamp ON events (timestamp DESC)")


# ── DB WRITER ─────────────────────────────────────────────────────────────────
def write_task(cur, task):
    t = task[0]

    if t == 'trap':
        _, src, mac, oid_id, oid, name, val = task
        sql = "INSERT INTO traps (timestamp,source_ip,olt_mac,olt_id,oid,oid_name,value) VALUES (%s,%s,%s,%s,%s,%s,%s)"
        params = (datetime.datetime.now().isoformat(), src, mac, oid_id, oid, name, val)

        cur.execute(sql, params)

    elif t == 'device':
        _, src, mac, oid_id = task
        now = datetime.datetime.now().isoformat()
        sql = """INSERT INTO devices (olt_mac,source_ip,olt_id,name,last_seen,status)
            VALUES (%s,%s,%s,%s,%s,'online') ON CONFLICT(olt_mac) DO UPDATE SET
            source_ip=EXCLUDED.source_ip, last_seen=EXCLUDED.last_seen,
            status='online', olt_id=EXCLUDED.olt_id"""

        cur.execute(sql, (mac, src, oid_id, oid_id, now))

    elif t == 'event':
        _, mac, oid_id, atype, aname, sev, onu, slot, port, desc, sta = task
        if atype or aname:
            sql = """INSERT INTO events
                (timestamp,olt_mac,olt_id,alarm_type,alarm_name,severity,
                 onu_id,pon_slot,alarm_port,description,status)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"""
            params = (datetime.datetime.now().isoformat(), mac, oid_id,
                      atype, aname, sev, onu, slot, port, desc, sta)

            cur.execute(sql, params)

    elif t == 'offline':
        threshold = (datetime.datetime.now() - datetime.timedelta(seconds=OFFLINE_S)).isoformat()
        sql = "UPDATE devices SET status='offline' WHERE last_seen < %s AND status='online'"

        cur.execute(sql, (threshold,))


def db_writer():
    writer.run(DB_PATH, init_db, write_task)


def offline_checker():
    while True:
        threading.Event().wait(30)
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

# ── TRAP HANDLER ──────────────────────────────────────────────────────────────
def trap_callback(snmpEngine, stateReference, contextEngineId, contextName, varBinds, cbCtx):
    _, addr = snmpEngine.message_dispatcher.get_transport_info(stateReference)
    source_ip = addr[0]
    translated = translate_trap(varBinds)
    olt_mac = get_olt_mac(translated) or f"IP-{source_ip}"
    olt_id  = mac_to_olt_id(olt_mac)  or f"OLT-{source_ip.split('.')[-1]}"

    if not is_heartbeat(translated):
        desc  = translated.get('alarmDescription', {}).get('value', '')
        aname = translated.get('alarmName',        {}).get('value', '')
        sev   = translated.get('alarmSeverity',    {}).get('value', '')
        print(f"[{olt_id}] {source_ip} | {desc or aname or 'alarm'} | {sev}")

    writer.enqueue(('device', source_ip, olt_mac, olt_id))
    for name, data in translated.items():
        writer.enqueue(('trap', source_ip, olt_mac, olt_id, data['oid'], name, data['value']))
    if not is_heartbeat(translated):
        writer.enqueue(('event', olt_mac, olt_id,
            translated.get('alarmType',        {}).get('value', ''),
            translated.get('alarmName',        {}).get('value', ''),
            translated.get('alarmSeverity',    {}).get('value', ''),
            translated.get('onuId',            {}).get('value', ''),
            translated.get('ponSlot',          {}).get('value', ''),
            translated.get('alarmPort',        {}).get('value', ''),
            translated.get('alarmDescription', {}).get('value', ''),
            translated.get('alarmStatus',      {}).get('value', ''),
        ))

def start():
    threading.Thread(target=db_writer,      daemon=True).start()
    threading.Thread(target=offline_checker, daemon=True).start()
    threading.Thread(target=heartbeat_worker, args=("SNMP Trap Receiver",), daemon=True).start()

    snmpEngine = engine.SnmpEngine()
    snmp_config.add_transport(snmpEngine, udp.DOMAIN_NAME,
        udp.UdpTransport().open_server_mode((cfg.COLLECTOR_BIND_HOST, SNMP_PORT)))
    snmp_config.add_v1_system(snmpEngine, 'my-area', 'public')
    snmp_config.add_vacm_user(snmpEngine, 1, 'my-area', 'noAuthNoPriv', (1,3,6), (1,3,6))
    snmp_config.add_vacm_user(snmpEngine, 2, 'my-area', 'noAuthNoPriv', (1,3,6), (1,3,6))
    ntfrcv.NotificationReceiver(snmpEngine, trap_callback)
    snmpEngine.transport_dispatcher.job_started(1)

    print(f"SNMP Trap Receiver listening on UDP port {SNMP_PORT}...")
    try:
        snmpEngine.transport_dispatcher.run_dispatcher()
    except KeyboardInterrupt:
        writer.stop()
        snmpEngine.transport_dispatcher.close_dispatcher()

if __name__ == '__main__':
    start()
