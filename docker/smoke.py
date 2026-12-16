"""Exercise the published TCP and UDP ports of a disposable Compose stack."""

import http.cookiejar
import json
import os
import socket
import struct
import time
import urllib.request


origin = os.environ["SMARTNOC_PUBLIC_ORIGIN"]
client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def request(path, body=None):
    payload = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(origin + path, data=payload, headers={"Content-Type": "application/json"})
    with client.open(req, timeout=10) as response:
        if response.headers.get_content_type() == "application/json":
            return json.load(response)
        return response.read()


def eventually(check, label, seconds=45):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(1)
    raise AssertionError(f"Timed out waiting for {label}")


def udp_send(port, packet):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as connection:
        connection.sendto(packet, ("127.0.0.1", int(os.environ[port])))


def check_tftp():
    port = int(os.environ["SNOC_TFTP_PORT"])
    payload = b"SNOC Compose smoke test\n" * 32
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as connection:
        connection.settimeout(5)
        connection.sendto(b"\0\2compose-smoke.cfg\0octet\0", ("127.0.0.1", port))
        ack, peer = connection.recvfrom(516)
        assert ack == struct.pack("!HH", 4, 0), ack
        for block, start in enumerate(range(0, len(payload), 512), start=1):
            connection.sendto(struct.pack("!HH", 3, block) + payload[start:start + 512], peer)
            assert connection.recvfrom(516)[0] == struct.pack("!HH", 4, block)
    stored = eventually(lambda: next(
        (entry for entry in request("/api/tftp/files") if entry.get("filename") == "compose-smoke.cfg"), None
    ), "TFTP backup")
    assert request(f"/api/tftp/download/{stored['id']}") == payload


def check_collectors():
    def syslog_pending():
        udp_send("SNOC_SYSLOG_PORT", b"<134>Dec 16 12:00:00 compose-smoke Uplink-port 0/2 Up")
        return next((item for item in request("/api/syslog/pending-senders")
                     if item["hostname"] == "compose-smoke"), None)

    sender = eventually(syslog_pending, "UDP Syslog sender discovery")
    assert request("/api/syslog/pending-senders", {
        "hostname": sender["hostname"], "source_ip": sender["source_ip"], "action": "accept",
    })["success"]
    assert request("/api/alerts/rules/add", {
        "name": "Compose Syslog smoke", "host_match": "compose-smoke",
        "text_match": "Uplink-port", "notify_via": "",
    })["success"]

    def syslog_event():
        udp_send("SNOC_SYSLOG_PORT", b"<134>Dec 16 12:00:00 compose-smoke Uplink-port 0/2 Down")
        return any("Down" in event["message"] for event in request("/api/syslog?olt_hostname=compose-smoke"))

    eventually(syslog_event, "stored Syslog event")

    # SNMPv2c notification containing sysUpTime.0 and snmpTrapOID.0.
    packet = bytes.fromhex(
        "304002010104067075626c6963a7330201010201000201003028"
        "300d06082b06010201010300430101"
        "3017060a2b06010603010104010006092b0601060301010501"
    )
    udp_send("SNOC_SNMP_PORT", packet)
    eventually(lambda: request("/api/traps"), "stored SNMP trap")

    check_tftp()
    def collectors_ready():
        services = request("/api/system/health_detailed")["services"]
        return all(services[name]["running"] for name in ("snmp", "syslog", "tftp"))
    eventually(collectors_ready, "collector health")


def login():
    assert request("/api/auth/login", {
        "username": "admin", "password": os.environ["SMARTNOC_INITIAL_ADMIN_PASSWORD"],
    })["success"]


if __name__ == "__main__":
    assert request("/api/ready")["ready"]
    assert request("/api/health")["version"] == os.environ["SNOC_EXPECTED_VERSION"]
    login()
    assert request("/api/auth/me")["username"] == "admin"
    assert b"Smart NOC" in request("/")
    assert "nodes" in request("/api/network_map")
    assert request("/api/settings/ports")["managed_by_compose"]
    if os.environ.get("SNOC_VERIFY_PERSISTENCE"):
        assert any(row.get("filename") == "compose-smoke.cfg" for row in request("/api/tftp/files"))
        assert any(row.get("olt_hostname") == "compose-smoke" for row in request("/api/syslog/devices"))
        print("PASS: login and collector data persist after recreating Compose services")
    else:
        assert request("/api/ping/add", {"ip": "db", "name": "Compose ICMP smoke"})["success"]
        eventually(lambda: any(row["ip"] == "db" and row["status"] == "online" and row["latency_ms"] is not None
                               for row in request("/api/ping/targets")), "Ping Monitor ICMP result")
        check_collectors()
        print("PASS: dashboard, database, Network Map, Syslog, SNMP and TFTP work through the published ports")
