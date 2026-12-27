"""Build the bundled IEEE OUI registry used by MAC Lookup (TASK-083, ADR-042).

The three IEEE registries are public text files. This script fetches them at build time, records the
source URL and SHA-256 in a companion metadata file, and writes a compact TSV that the installed
product reads offline. `--input-dir` uses already-downloaded files, so an offline build can
regenerate the bundle from the same pinned sources. If a fetch fails and a bundle already exists,
the existing bundle is kept and the build continues.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

SOURCES: tuple[tuple[str, str, str, int], ...] = (
    ("MA-L", "https://standards-oui.ieee.org/oui/oui.txt", "oui.txt", 24),
    ("MA-M", "https://standards-oui.ieee.org/oui28/mam.txt", "mam.txt", 28),
    ("MA-S", "https://standards-oui.ieee.org/oui36/oui36.txt", "oui36.txt", 36),
)
USER_AGENT = "Mozilla/5.0 (compatible; PulseMonitor build)"
MAX_VENDOR_CHARS = 100
_HEX = re.compile(r"[0-9a-f]+")
_PARENT = re.compile(r"^([0-9A-Fa-f]{2}(?:-[0-9A-Fa-f]{2}){2})")


def clean_vendor(value: str) -> str:
    """Normalise an IEEE organisation name to a single bounded line."""
    collapsed = " ".join(value.split())
    cleaned = "".join(character if character.isprintable() else " " for character in collapsed)
    return cleaned[:MAX_VENDOR_CHARS]


def parse_registry(text: str, *, bits: int) -> dict[str, str]:
    """Extract prefix -> vendor from one IEEE text registry.

    MA-L rows name the 24-bit block directly. MA-M and MA-S rows give a sub-range inside the last
    `(hex)` block: the leading nibble (MA-M) or three digits (MA-S) complete the prefix.
    """
    entries: dict[str, str] = {}
    parent = ""
    for line in text.splitlines():
        if "(hex)" in line:
            match = _PARENT.match(line.strip())
            if match is not None:
                parent = match.group(1).replace("-", "").lower()
            continue
        if "(base 16)" not in line:
            continue
        field = line.split()[0].split("-", 1)[0].strip().lower()
        vendor = clean_vendor(line.split("(base 16)", 1)[1])
        if not parent or not vendor or _HEX.fullmatch(field) is None:
            continue
        if bits == 24:
            prefix = field.zfill(6)[:6]
        elif bits == 28:
            prefix = (parent + field[:1]).zfill(7)[:7]
        else:
            prefix = (parent + field[:3]).zfill(9)[:9]
        if len(prefix) == bits // 4:
            entries.setdefault(prefix, vendor)
    return entries


def download(url: str) -> tuple[bytes, str]:
    """Fetch one pinned source with a browser-like user agent (IEEE refuses plain clients)."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        body = response.read()
    return body, hashlib.sha256(body).hexdigest()


def main(argv: list[str] | None = None) -> int:
    data_dir = Path(__file__).resolve().parents[1] / "app" / "data"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input-dir", type=Path, help="directory holding the three IEEE .txt files"
    )
    parser.add_argument("--output", type=Path, default=data_dir / "oui.tsv")
    parser.add_argument("--meta", type=Path, default=data_dir / "oui.meta.json")
    args = parser.parse_args(argv)

    entries: dict[str, str] = {}
    sources: list[dict[str, object]] = []
    for registry, url, filename, bits in SOURCES:
        local = args.input_dir / filename if args.input_dir is not None else None
        if local is not None and local.is_file():
            body = local.read_bytes()
            digest = hashlib.sha256(body).hexdigest()
        else:
            try:
                body, digest = download(url)
            except (OSError, urllib.error.URLError) as error:
                if args.output.is_file():
                    warning = f"warning: could not refresh {registry} ({error}); keeping bundle"
                    print(warning)
                    return 0
                print(f"refused: could not download {registry} and no bundle exists: {error}")
                return 1
        entries.update(parse_registry(body.decode("utf-8", "replace"), bits=bits))
        sources.append(
            {
                "registry": registry,
                "url": url,
                "sha256": digest,
                "bytes": len(body),
            }
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{prefix}\t{len(prefix) * 4}\t{entries[prefix]}" for prefix in sorted(entries)]
    args.output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    args.meta.write_text(
        json.dumps(
            {
                "generated_at": datetime.now(UTC).isoformat(),
                "entries": len(entries),
                "sources": sources,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"wrote {len(entries)} OUI assignments to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
