# Contributing to Smart NOC

Thank you for contributing to **Smart NOC** by **Smartgem Technologies**!

## Ways to Contribute

- **Bug reports** — Use the Bug Report issue template and include steps to reproduce, version, and redacted logs.
- **OLT hardware & firmware reports** — Submit sanitized raw CLI output or `snmpwalk` dumps using the OLT Hardware Support template.
- **Code & documentation improvements** — Open a pull request against the active development branch.

## Hardware Validation Rule

No vendor OID or OLT CLI command should be added to production polling or provisioning code until it has been verified against real equipment output (with credentials, public IPs, subscriber IDs, and phone numbers redacted).

## Local Development Setup

### Backend (Python 3.10+ / Flask / PostgreSQL)
```powershell
python -m pip install flask flask-cors pysnmp paramiko psycopg2-binary cryptography psutil
python api.py
```

### Frontend (React 19 / TypeScript / Vite)
```powershell
cd frontend
npm install
npm run dev      # local dev server with API proxy
npm run build    # outputs production bundle to frontend/dist/
```

## Pull Request Guidelines

1. Keep changes focused and minimal.
2. Verify Python syntax (`python -m py_compile ...`) and frontend build (`npx tsc --noEmit && npm run build` inside `frontend/`).
3. Update `CHANGELOG.md` (and `README.md` if features, configuration, or endpoints change).
4. Never commit real credentials, TLS private keys, database dumps, public IPs, or subscriber personal data (PPPoE IDs, phone/landline numbers).
