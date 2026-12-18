# Smart NOC Troubleshooting FAQ

Use this guide on the Windows machine that runs Smart NOC. If you normally access the dashboard remotely, first check it from the production machine to distinguish an app outage from a network access problem.

## The dashboard is down. What should I check first?

1. Open the Smart NOC Launcher and check **API and Dashboard**, **Database Connection**, and the collector indicators. Use the dashboard URL shown by the launcher. The default local HTTPS URL is `https://localhost:5443`.
2. If the API is unreachable, check `logs/API_and_Dashboard.log` for the first error near the failure. If the dashboard still responds, use the **Background Services & Processes Matrix** on the **Dashboard** to inspect service status and restart the affected Smart NOC service if needed.
3. If PostgreSQL is unavailable, follow the database recovery steps below. A successful `/api/health` response or a recent heartbeat only confirms that the relevant process responded. Confirm dashboard login and new collector records after recovery.

See the release history for [health and recovery features](CHANGELOG.md#v0564---system-health-dashboard-24x7-power-controls-discord-alerts--app-rebranding) and [launcher watchdog and heartbeat changes](CHANGELOG.md#v0563---self-healing--ui-resilience).

## The launcher says Database unavailable or login fails during an outage. What now?

Check the PostgreSQL Windows service and listener on the production host.

```powershell
Get-CimInstance Win32_Service |
  Where-Object { $_.Name -like 'postgresql*' -or $_.PathName -match 'pg_ctl' } |
  Select-Object Name, State, StartMode, PathName
Get-NetTCPConnection -LocalPort 5432 -State Listen -ErrorAction SilentlyContinue
```

- If there is no listener, check the PostgreSQL startup log and Windows System and Application events. The service's `PathName` can help locate the data directory. If the logs mention memory allocation failures, check Windows Resource Exhaustion Detector event `2004` and memory commit and pagefile usage.
- If the listener responds, confirm that the configured Smart NOC role can query its existing database. The [README database runbook](README.md#the-launcher-reports-database-unavailable) lists the verification commands. Preserve the existing PostgreSQL data directory and leave the setup script for new installations.
- On 27 November 2026, an immediate Windows restart with `shutdown /r /t 0` restored production. Save open work and capture logs first if possible. Run it only when the production host can be restarted. After Windows comes back up, confirm PostgreSQL is accepting connections, open the launcher if needed, and verify login and fresh collector records.

## The dashboard loads locally but fails remotely. What should I check?

Check the URL, HTTPS certificate, and the configured firewall rules or private network path. For HTTPS startup failures, inspect the `[SSL]` messages in the API log and check for a port conflict. If the page says **Frontend Build Required**, verify the deployed release includes `frontend/dist/index.html` and its matching `assets` files. Deploy those files together from the same build. [HTTPS troubleshooting](README.md#https-does-not-start)

## The dashboard works but Syslog, SNMP, or TFTP is empty. What should I check?

- Start the stack with `launcher.pyw` and check the corresponding `Syslog_Server.log`, `SNMP_Trap_Receiver.log`, or `TFTP_Server.log`. Confirm PostgreSQL is reachable and look for connection errors, queue drops, or listener bind failures.
- Confirm that devices use the configured destination and UDP port. Defaults are Syslog `5141`, SNMP traps `162`, and TFTP `69`. Use the private network path or firewall rules for known device sources. Test using a fresh event or backup from a known device.
- If a known Syslog device is missing from the Events view, check **Pending Syslog Senders** and **Syslog OLT Devices**. Verify the source address against your inventory before accepting it. If a device legitimately changed addresses, deny the old registry entry before accepting a pending sender with the same hostname. Confine UDP Syslog to trusted sources or a private tunnel because the hostname in a packet is supplied by the sender.
- If older Syslog records disappeared, check retention settings and collector logs. Older releases cleared the table when its size check reached 150 MB. This release prunes expired records in batches. Configuration exports exclude high-volume history. [Storage and backup changes](CHANGELOG.md)

## My current password is rejected when I try to change it. What can I do?

On this release, use **Settings → Change Password** and verify the change by signing in again. On older dashboard builds, a valid current password could be rejected during self-service. If an update is unavailable and another administrator can sign in, ask them to reset the affected account from **User Admin → Edit User**. If no administrator can sign in, contact the deployment owner for account recovery.

## What should I capture before escalating an outage?

Record the local timestamp and time zone, Smart NOC version, affected services, launcher status, and the exact error. Save the relevant Smart NOC, PostgreSQL, and Windows log excerpts. If one service is affected, include its latest heartbeat and the timestamp of the last known successful event. Redact credentials, tokens, and subscriber details before sharing logs.
