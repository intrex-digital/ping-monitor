"""Build the optional offline GeoIP TSV used by IP Lookup (TASK-087, ADR-041).

Converts a DB-IP Lite CSV (``ip_start,ip_end,continent,country[,stateprov,city]``) or compressed
``.csv.gz`` into a compact TSV sorted by range start for dependency-free binary search, and writes
SHA-256 + CC BY 4.0 attribution metadata. If no local input is given and the network download fails,
any existing bundle is kept and the build continues.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import ipaddress
import json
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

from app.network.lookup.geolocation import GEOIP_ATTRIBUTION
from app.network.lookup.validation import clean_text

DEFAULT_DBIP_URL = "https://download.db-ip.com/free/dbip-country-lite-2026-12.csv.gz"
USER_AGENT = "Mozilla/5.0 (compatible; PulseMonitor build)"


def convert_csv_rows(text: str) -> list[str]:
    """Convert DB-IP Lite CSV text into compact TSV rows."""
    rows: list[str] = []
    reader = csv.reader(io.StringIO(text))
    for parts in reader:
        if len(parts) < 4:
            continue
        try:
            start_ip = ipaddress.ip_address(parts[0].strip())
            end_ip = ipaddress.ip_address(parts[1].strip())
        except ValueError:
            continue
        if start_ip.version != end_ip.version:
            continue
        country = clean_text(parts[3].strip(), 80)
        region = clean_text(parts[4].strip(), 80) if len(parts) > 4 else ""
        city = clean_text(parts[5].strip(), 80) if len(parts) > 5 else ""
        rows.append(f"{int(start_ip)}\t{int(end_ip)}\t{country}\t{region}\t{city}\t\t")
    return rows


def main(argv: list[str] | None = None) -> int:
    data_dir = Path(__file__).resolve().parents[1] / "app" / "data"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-file", type=Path, help="local DB-IP .csv or .csv.gz file")
    parser.add_argument("--url", default=DEFAULT_DBIP_URL, help="DB-IP Lite CSV.GZ download URL")
    parser.add_argument("--output", type=Path, default=data_dir / "geoip.tsv")
    parser.add_argument("--meta", type=Path, default=data_dir / "geoip.meta.json")
    args = parser.parse_args(argv)

    source_label: str
    if args.input_file is not None and args.input_file.is_file():
        body = args.input_file.read_bytes()
        source_label = str(args.input_file)
    else:
        request = urllib.request.Request(args.url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                body = response.read()
        except (OSError, urllib.error.URLError) as error:
            print(f"warning: could not refresh GeoIP data ({error}); keeping current state")
            return 0
        source_label = args.url

    digest = hashlib.sha256(body).hexdigest()
    raw_text = (
        gzip.decompress(body).decode("utf-8", "replace")
        if body[:2] == b"\x1f\x8b"
        else body.decode("utf-8", "replace")
    )
    rows = convert_csv_rows(raw_text)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(rows) + ("\n" if rows else ""), encoding="utf-8")
    args.meta.write_text(
        json.dumps(
            {
                "generated_at": datetime.now(UTC).isoformat(),
                "entries": len(rows),
                "source": source_label,
                "sha256": digest,
                "attribution": GEOIP_ATTRIBUTION,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(rows)} GeoIP ranges to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
