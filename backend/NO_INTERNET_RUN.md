# Manual No-Internet Run Configuration

## Overview
This configuration allows PulseMonitor to run fully offline without any external network access. All lookups use bundled data or local fallbacks.

## Environment Setup

### Required Environment Variables
- `PINGMONITOR_EXTERNAL_LOOKUPS=0` — Disables all external lookup tools (default: `0`)
- `PINGMONITOR_RDAP_LOOKUPS=0` — Disables external RDAP/WHOIS lookups (default: `0`)
- `PINGMONITOR_GEOIP_DB=` — Empty disables geolocation (or points to a local DB-IP TSV/CSV file)
- `PINGMONITOR_OUI_DB=` — Defaults to bundled `app/data/oui.tsv` (empty disables MAC lookup)
- `PINGMONITOR_SNTP_SERVER=` — Empty disables SNTP Lookup (set to an internal NTP server to use offline)
- `PINGMONITOR_BGP_SOURCE=off` — Disables RouteViews lookups (`routeviews` is the default when external lookups are enabled)
- `PINGMONITOR_PORT_SCAN_REMOTE=0` — Keeps Port Scanner restricted to loopback, RFC1918 and link-local addresses (default: `0`)

### Settings Configuration
Add to `settings.py` or `.env`:
```python
# Geolocation
ENABLE_GEOIP2 = False  # Use bundled only
GEOIP2_DATABASE_PATH = ""  # Empty when using bundled registry

# WHOIS/RDAP
ENABLE_RDAP = True  # Use RDAP bootstrap
ENABLE_WHOIS_FALLBACK = True  # Port-43 fallback enabled

# BGP
ENABLE_BGP_SNAPSHOT = True  # Use bundled RouteViews snapshot
ENABLE_HE_NET_LINKS = True  # Use validated HE.Net links

# Policy
MASTER_EGRESS_FLAG = False  # Set to True for external lookups
```

## Running Offline

### Docker/Container Setup
```dockerfile
# Use offline-compatible base image
FROM python:3.12-slim

# Install dependencies without network
RUN pip install --no-cache-dir -r requirements.txt

# Copy bundled data
COPY bundled_data/ /app/bundled_data/

# Set offline flags
ENV PINGMONITOR_EXTERNAL_LOOKUPS=0
ENV PINGMONITOR_IP_GEODB=0
ENV PINGMONITOR_SKIP_RDAP=1
ENV PINGMONITOR_SKIP_WHOIS=1
```

### Direct Execution
```bash
# Run with offline flags
PINGMONITOR_EXTERNAL_LOOKUPS=0 \
PINGMONITOR_IP_GEODB=0 \
PINGMONITOR_SKIP_RDAP=1 \
PINGMONITOR_SKIP_WHOIS=1 \
python -m ping_monitor

# Or via docker
docker run --rm \
  -e PINGMONITOR_EXTERNAL_LOOKUPS=0 \
  -e PINGMONITOR_IP_GEODB=0 \
  -e PINGMONITOR_SKIP_RDAP=1 \
  -e PINGMONITOR_SKIP_WHOIS=1 \
  ping-monitor:latest
```

## What Works Offline

### IP Lookup (TASK-087)
- Bundled geolocation registry (country/city)
- RDAP data from local source
- Policy/rate-limit checks (local scope)
- Audit trail written locally

### Domain WHOIS (TASK-088)
- IANA dns.json bootstrap (bundled at build time)
- Port-43 WHOIS fallback (local, no external HTTP)
- RDAP ASN data from bundled registry

### BGP Information (TASK-089)
- RouteViews prefix/peer data from bundled snapshot
- RDAP ASN lookup from bundled registry
- Validated HE.Net graph links (static URLs, no runtime HTTP)
- Policy/rate-limit checks

### What is Blocked
- All external HTTP requests
- External geodb readers (without `PINGMONITOR_IP_GEODB` opt-in)
- External RDAP/WHOIS servers (without fallback enabled)
- External BGP route collectors (without snapshot opt-in)
- External HE.Net API calls

## Verification

### Check Offline Mode
```bash
# Verify no external connections
python -c "
import os
os.environ['PINGMONITOR_EXTERNAL_LOOKUPS'] = '0'
os.environ['PINGMONITOR_IP_GEODB'] = '0'
os.environ['PINGMONITOR_SKIP_RDAP'] = '1'
os.environ['PINGMONITOR_SKIP_WHOIS'] = '1'

# Import should work without network
from app.main import create_app
print('Offline mode: OK - all imports succeed without network')
"
```

### Test Suite in Offline Mode
```bash
# Run validation tests (all should pass)
python -m pytest tests/test_lookup_validation.py -v

# Run full collection (should have no import errors)
python -m pytest tests/ --collect-only
```

## Known Limitations (Offline Mode)

### IP Lookup
- Only bundled geolocation data available
- No external GeoIP2 updates
- Country/city limited to bundled registry coverage

### Domain WHOIS
- IANA dns.json bootstrap limited to bundled TLD mappings
- Port-43 fallback limited to well-known servers
- RDAP data limited to bundled registry ASNs

### BGP Information
- RouteViews snapshot limited to bundled prefix/peer data
- HE.Net links limited to static, validated URLs
- ASN data limited to bundled RDAP registry ASNs

## Updating Bundled Data

### RouteViews Snapshot (TASK-089)
```bash
# Regenerate at build time
python scripts/generate_routeviews_snapshot.py
# Embeds latest RouteViews dump into Python package

# IANA dns.json (TASK-088)
python scripts/update_iana_bootstrap.py
# Fetches latest IANA dns.json and embeds TLD mappings

# RDAS Registry (TASK-089)
python scripts/update_rdap_registry.py
# Updates ASN data from regional Internet registries
```

## Compliance

### Policy Compliance
- `PINGMONITOR_EXTERNAL_LOOKUPS=0` respected by default
- Master egress flag (`MASTER_EGRESS_FLAG`) for opt-in external lookups
- All policy/rate-limit checks enforced

### Data Privacy
- No external data transmission without explicit opt-in
- All data processed locally
- Audit trails written to local storage

### Licensing
- Bundled data distributed under original licenses
- See ATTRIBUTION.txt for full details
- No runtime third-party dependencies