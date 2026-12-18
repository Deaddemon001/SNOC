"""Persistent topology and event-driven link state."""

import datetime
import json
import math
import re
from collections import Counter

from noc_config import AUTH_DB, get_db_connection, DatabaseUnavailable, execute_db, query_db


UPLINK_FALLBACK_AGE = datetime.timedelta(minutes=30)
ETHERNET_INTERFACE = re.compile(
    r'(?P<family>gigabitethernet|ge|xgigabitethernet|xge|tengigabitethernet|te|ethernet|eth)'
    r'\s*(?P<number>\d+(?:/\d+)*)'
)
ETHERNET_FAMILY = {
    'gigabitethernet': 'ge', 'ge': 'ge', 'xgigabitethernet': 'xge', 'xge': 'xge',
    'tengigabitethernet': 'xge', 'te': 'xge', 'ethernet': 'eth', 'eth': 'eth',
}


class MapConflict(Exception):
    pass


def init_map_schema(cur=None):
    sql = """
        SELECT pg_advisory_xact_lock(663004512);
        CREATE TABLE IF NOT EXISTS network_map_config (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            version INTEGER NOT NULL,
            topology TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS network_map_port_state (
            source_ip TEXT NOT NULL,
            hostname TEXT NOT NULL,
            port TEXT NOT NULL,
            state TEXT NOT NULL CHECK (state IN ('up', 'down')),
            received_at TEXT NOT NULL,
            PRIMARY KEY (source_ip, hostname, port)
        )
    """
    if cur is None:
        execute_db(AUTH_DB, sql)
    else:
        cur.execute(sql)


def _fields(value, fields, label):
    if not isinstance(value, dict) or not set(fields).issubset(value):
        raise ValueError(f'Invalid {label}.')
    return {field: value[field] for field in fields}


def _text(value, label, limit=100, optional=False):
    if not isinstance(value, str) or len(value) > limit or (not optional and not value.strip()):
        raise ValueError(f'Invalid {label}.')
    return value.strip()


def _list(value, limit, label):
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError(f'Invalid {label} (maximum {limit}).')
    return value


def _site_inventory(names, nodes):
    if not isinstance(names, list):
        raise ValueError('Invalid site list.')
    sites = {}
    for name in names:
        name = _text(name, 'site')
        sites.setdefault(name.lower(), name)
    for node in nodes:
        name = node['site']
        node['site'] = sites.setdefault(name.lower(), name)
    return list(sites.values())


def validate_map(payload):
    data = _fields(payload, ('version', 'nodes', 'links'), 'map')
    if type(data['version']) is not int or data['version'] < 0:
        raise ValueError('Invalid map version.')
    nodes = {}
    monitored = set()
    profiles = set()
    for item in _list(data['nodes'], 250, 'devices'):
        node = _fields(item, ('id', 'name', 'kind', 'site', 'x', 'y', 'ip', 'profile_id',
                              'technology', 'pon_count', 'sender', 'ports'), 'device')
        identifier = _text(node['id'], 'device ID', 64)
        if identifier in nodes or node['kind'] not in (
            'olt', 'switch', 'edge_router', 'customer_router', 'ont', 'isp', 'other',
        ):
            raise ValueError('Duplicate device ID or invalid device type.')
        node['id'] = identifier
        for field in ('site', 'name', 'ip'):
            node[field] = _text(node[field], field, optional=field == 'ip')
        for field in ('x', 'y'):
            value = node[field]
            if type(value) not in (int, float) or not 0 <= value <= 20000 or not math.isfinite(value):
                raise ValueError('Invalid device position.')
        if node['kind'] == 'olt':
            profile = node['profile_id']
            if type(profile) is not int or profile < 1 or profile in profiles:
                raise ValueError('Select a registered OLT profile once per map.')
            profiles.add(profile)
            if node['technology'] not in ('GPON', 'EPON') or node['pon_count'] not in (4, 8, 16):
                raise ValueError('Select GPON or EPON and 4, 8, or 16 PON ports.')
        else:
            node.update(profile_id=None, technology='', pon_count=0)
        sender = node['sender']
        if sender is not None:
            sender = _fields(sender, ('source_ip', 'hostname'), 'Syslog sender')
            sender = {key: _text(value, key, 255) for key, value in sender.items()}
        node['sender'] = sender
        ports = []
        used_names = set()
        for item in _list(node['ports'], 64, 'ports'):
            port = _fields(item, ('name', 'alias'), 'port')
            name = _text(port['name'], 'port name', 40)
            alias = _text(port['alias'], 'Syslog port alias', 40, optional=True).lower()
            if name.lower() in used_names:
                raise ValueError(f'Duplicate port on {node["name"]}: {name}.')
            used_names.add(name.lower())
            if alias and not re.fullmatch(r'[a-z0-9][a-z0-9/_.:-]*', alias):
                raise ValueError(f'Invalid Syslog port alias: {alias}.')
            if sender and alias:
                key = (sender['source_ip'], sender['hostname'], alias)
                if key in monitored:
                    raise ValueError(f'Syslog alias {alias} is mapped more than once for this sender.')
                monitored.add(key)
            role = _text(item.get('role', ''), 'port role', 100, optional=True)
            ports.append({'name': name, 'alias': alias, 'role': role})
        node['ports'] = ports
        nodes[identifier] = node

    known_ports = {(node['id'], port['name']) for node in nodes.values() for port in node['ports']}
    occupied = set()
    link_ids = set()
    links = []
    for item in _list(data['links'], 500, 'links'):
        link = _fields(item, ('id', 'a', 'b', 'vlans'), 'link')
        link['id'] = _text(link['id'], 'link ID', 64)
        if link['id'] in link_ids:
            raise ValueError('Duplicate link ID.')
        link_ids.add(link['id'])
        for side in ('a', 'b'):
            endpoint = _fields(link[side], ('node', 'port'), 'link endpoint')
            key = (_text(endpoint['node'], 'device ID', 64), _text(endpoint['port'], 'port', 40))
            if key not in known_ports or key in occupied:
                raise ValueError('Each link needs two existing, unused ports.')
            occupied.add(key)
            link[side] = {'node': key[0], 'port': key[1]}
        if link['a']['node'] == link['b']['node']:
            raise ValueError('Choose two different devices for a link.')
        vlans = []
        vlan_ids = set()
        untagged = set()
        for item in _list(link['vlans'], 128, 'VLANs on one link'):
            vlan = _fields(item, ('id', 'isp', 'a', 'b'), 'VLAN')
            vlan_id = vlan['id']
            if type(vlan_id) is not int or not 1 <= vlan_id <= 4094 or vlan_id in vlan_ids:
                raise ValueError('VLAN IDs must be unique per link and between 1 and 4094.')
            vlan_ids.add(vlan_id)
            vlan['isp'] = _text(vlan['isp'], 'ISP name', optional=True)
            for side in ('a', 'b'):
                if vlan[side] not in ('tagged', 'untagged') or (vlan[side] == 'untagged' and side in untagged):
                    raise ValueError('Select tagged or untagged, with at most one untagged VLAN per port.')
                if vlan[side] == 'untagged':
                    untagged.add(side)
            vlans.append(vlan)
        link['vlans'] = vlans
        links.append(link)
    sites = _site_inventory(payload.get('sites', []), nodes.values())
    return {'version': data['version'], 'sites': sites, 'nodes': list(nodes.values()), 'links': links}


def save_map(payload):
    topology = validate_map(payload)
    version = topology.pop('version')
    profile_ids = [node['profile_id'] for node in topology['nodes'] if node['profile_id']]
    conn = get_db_connection()
    if conn is None:
        raise DatabaseUnavailable('PostgreSQL connection unavailable')
    try:
        with conn, conn.cursor() as cur:
            cur.execute('SELECT id FROM olt_profiles WHERE id=ANY(%s::integer[])', (profile_ids,))
            # A deleted profile remains visible on the map until the admin reassigns it.
            existing = {row[0] for row in cur.fetchall()}
            cur.execute('SELECT version, topology FROM network_map_config WHERE id=1 FOR UPDATE')
            previous = cur.fetchone()
            if version != (previous[0] if previous else 0):
                raise MapConflict()
            if previous:
                saved = json.loads(previous[1])
                existing.update(node['profile_id'] for node in saved['nodes'])
                if 'sites' not in payload:
                    sites = _site_inventory(saved.get('sites', []), saved['nodes'])
                    topology['sites'] = _site_inventory(sites, topology['nodes'])
            if set(profile_ids) - existing:
                raise ValueError('An OLT profile no longer exists. Choose a registered profile.')
            cur.execute("""
                INSERT INTO network_map_config (id, version, topology) VALUES (1, %s, %s)
                ON CONFLICT (id) DO UPDATE SET version=EXCLUDED.version, topology=EXCLUDED.topology
                WHERE network_map_config.version=%s
                RETURNING version
            """, (version + 1, json.dumps(topology, ensure_ascii=False), version))
            if cur.fetchone() is None:
                raise MapConflict()
            cur.execute("""
                DELETE FROM network_map_port_state s WHERE NOT EXISTS (
                    SELECT 1 FROM jsonb_array_elements(%s::jsonb -> 'nodes') n
                    CROSS JOIN LATERAL jsonb_array_elements(n -> 'ports') p
                    WHERE n -> 'sender' ->> 'source_ip'=s.source_ip
                      AND n -> 'sender' ->> 'hostname'=s.hostname AND p ->> 'alias'=s.port
                )
            """, (json.dumps(topology, ensure_ascii=False),))
    finally:
        conn.close()
    return version + 1


def record_port_state(cur, source_ip, hostname, port, state, received_at):
    cur.execute("""
        INSERT INTO network_map_port_state (source_ip, hostname, port, state, received_at)
        SELECT %s, %s, %s, %s, %s
        WHERE EXISTS (
            SELECT 1 FROM network_map_config c
            CROSS JOIN LATERAL jsonb_array_elements(c.topology::jsonb -> 'nodes') n
            CROSS JOIN LATERAL jsonb_array_elements(n -> 'ports') p
            WHERE n -> 'sender' ->> 'source_ip'=%s AND n -> 'sender' ->> 'hostname'=%s
              AND p ->> 'alias'=%s
        )
        ON CONFLICT (source_ip, hostname, port) DO UPDATE
        SET state=EXCLUDED.state, received_at=EXCLUDED.received_at
        WHERE EXCLUDED.received_at > network_map_port_state.received_at
    """, (source_ip, hostname, port, state, received_at, source_ip, hostname, port))


def _fresh_ping(row, now):
    checked = row.get('last_check')
    if checked:
        try:
            last_check = datetime.datetime.fromisoformat(checked)
            if abs((now - last_check).total_seconds()) <= 120:
                return row['status']
        except (TypeError, ValueError):
            pass
    return 'unknown'


def _interface_key(name):
    name = ' '.join(name.lower().split())
    match = ETHERNET_INTERFACE.fullmatch(name)
    if match:
        return ETHERNET_FAMILY[match['family']], match['number']
    return '', name


def _uplink_fallbacks(pending, now):
    if not pending:
        return {}
    targets = sorted({(profile['ip'], profile['name']) for _, _, profile in pending})
    rows = query_db(AUTH_DB, """
        SELECT DISTINCT ON (u.olt_ip, u.olt_name, LOWER(TRIM(u.interface)))
            u.olt_ip, u.olt_name, u.interface, u.link_status, u.poll_time, u.id
        FROM unnest(?::text[], ?::text[]) AS target(ip, name)
        JOIN uplink_stats u ON u.olt_ip=target.ip AND u.olt_name=target.name
        WHERE u.poll_time >= ? AND u.poll_time <= ? AND u.interface IS NOT NULL
        ORDER BY u.olt_ip, u.olt_name, LOWER(TRIM(u.interface)), u.poll_time DESC, u.id DESC
    """, (
        [ip for ip, _ in targets], [name for _, name in targets],
        (now - UPLINK_FALLBACK_AGE).isoformat(timespec='seconds'), now.isoformat(timespec='seconds'),
    ), raise_on_error=True)

    samples = {}
    for row in rows:
        interfaces = samples.setdefault((row['olt_ip'], row['olt_name']), {})
        key = _interface_key(row['interface'])
        previous = interfaces.get(key)
        if previous is None or (row['poll_time'], row['id']) > (previous['poll_time'], previous['id']):
            interfaces[key] = row

    states = {}
    for node_id, port, profile in pending:
        interfaces = samples.get((profile['ip'], profile['name']), {})
        alias = port['alias']
        name_key = _interface_key(port['name'])
        keys = {name_key}
        if alias:
            keys.add(_interface_key(alias))
        if re.fullmatch(r'\d+(?:/\d+)+', alias):
            # A confirmed numeric alias can match a CLI prefix. Never infer GE2 from slot path 0/2.
            keys.update(key for key in interfaces if key[1] == alias and key[0]
                        and (not name_key[0] or name_key[0] == key[0]))
        matches = [interfaces[key] for key in keys if key in interfaces]
        if len(matches) == 1 and matches[0]['link_status'] in ('up', 'down'):
            sample = matches[0]
            states[(node_id, port['name'])] = {
                'state': sample['link_status'], 'received_at': sample['poll_time'], 'source': 'uplink',
            }
    return states


def load_map(admin, include_options=False):
    rows = query_db(AUTH_DB, 'SELECT version, topology FROM network_map_config WHERE id=1', raise_on_error=True)
    data = json.loads(rows[0]['topology']) if rows else {'nodes': [], 'links': []}
    data['sites'] = _site_inventory(data.get('sites', []), data['nodes'])
    data['version'] = rows[0]['version'] if rows else 0
    profiles = query_db(AUTH_DB, 'SELECT id, name, ip, olt_model FROM olt_profiles ORDER BY name',
                        raise_on_error=True)
    by_id = {profile['id']: profile for profile in profiles}
    for node in data['nodes']:
        profile = by_id.get(node['profile_id'])
        if profile:
            node.update(ip=profile['ip'])
        node['profile_missing'] = node['kind'] == 'olt' and profile is None

    now = datetime.datetime.now()
    ip_counts = Counter(profile['ip'] for profile in profiles)
    targets = [node for node in data['nodes'] if node['ip'] and not node['profile_missing']]
    if targets:
        summaries = query_db(AUTH_DB, """
            SELECT target.id, p.status, p.last_check, o.poll_time, o.onu_count, o.online_count
            FROM unnest(?::text[], ?::text[], ?::text[]) AS target(id, ip, olt_name)
            LEFT JOIN ping_targets t ON t.ip=target.ip AND t.enabled=1
            LEFT JOIN ping_status p ON p.ip=t.ip
            LEFT JOIN LATERAL (
                SELECT poll_time, onu_count, online_count FROM olt_poll_sessions
                WHERE olt_ip=target.ip AND status='ok'
                  AND (target.olt_name IS NULL OR olt_name=target.olt_name)
                ORDER BY poll_time DESC, id DESC LIMIT 1
            ) o ON TRUE
        """, (
            [node['id'] for node in targets],
            [node['ip'] for node in targets],
            [by_id[node['profile_id']]['name'] if node['kind'] == 'olt' and ip_counts[node['ip']] > 1 else None
             for node in targets],
        ), raise_on_error=True)
        for row in summaries:
            row['status'] = _fresh_ping(row, now)
        data['monitoring'] = {row['id']: row for row in summaries}
    else:
        data['monitoring'] = {}

    has_syslog_registry = False
    if data['nodes'] or (admin and include_options):
        has_syslog_registry = query_db(AUTH_DB, "SELECT to_regclass('syslog_devices') IS NOT NULL AS ready",
                                       raise_on_error=True)[0]['ready']
    by_port = {}
    if data['nodes'] and has_syslog_registry:
        states = query_db(AUTH_DB, """
            SELECT s.* FROM network_map_port_state s
            JOIN syslog_devices d ON d.source_ip=s.source_ip AND d.olt_hostname=s.hostname
            WHERE d.authorized=1
        """, raise_on_error=True)
        by_port = {(row['source_ip'], row['hostname'], row['port']): row for row in states}
    data['port_states'] = {}
    profile_counts = Counter((profile['ip'], profile['name']) for profile in profiles)
    endpoints = {(endpoint['node'], endpoint['port']) for link in data['links'] for endpoint in (link['a'], link['b'])}
    pending = []
    for node in data['nodes']:
        states = {}
        if node['sender'] and not node['profile_missing']:
            sender = node['sender']
            states = {
                port['name']: {'state': event['state'], 'received_at': event['received_at'], 'source': 'syslog'}
                for port in node['ports']
                if (event := by_port.get((sender['source_ip'], sender['hostname'], port['alias'])))
            }
            data['port_states'][node['id']] = states
        profile = by_id.get(node['profile_id'])
        if profile and profile['ip'] and profile['name'] and profile_counts[(profile['ip'], profile['name'])] == 1:
            pending.extend((node['id'], port, profile) for port in node['ports']
                           if (node['id'], port['name']) in endpoints and port['name'] not in states)
        if not admin:
            node.pop('sender')
            node['ports'] = [{key: value for key, value in port.items() if key != 'alias'} for port in node['ports']]
    for (node_id, port), state in _uplink_fallbacks(pending, now).items():
        data['port_states'].setdefault(node_id, {})[port] = state
    if admin and include_options:
        data['profiles'] = profiles
        data['senders'] = query_db(AUTH_DB, """
            SELECT source_ip, olt_hostname AS hostname FROM syslog_devices
            WHERE authorized=1 ORDER BY olt_hostname, source_ip
        """, raise_on_error=True) if has_syslog_registry else []
    return data
