"""Offline geolocation reader, local-scope guard and DB-IP builder tests."""

from __future__ import annotations

from pathlib import Path

from app.network.lookup.geolocation import (
    GEOIP_ATTRIBUTION,
    GeoIpRecord,
    GeoIpRegistry,
)
from scripts.build_geoip_data import convert_csv_rows
from scripts.build_geoip_data import main as build_geoip_main


def test_private_and_loopback_addresses_are_classified_locally() -> None:
    registry = GeoIpRegistry(
        records=[GeoIpRecord(4, 0, 0xFFFFFFFF, "ZZ", "Region", "City", "AS1", "Test")]
    )
    for address in ("127.0.0.1", "10.0.0.1", "192.168.1.10", "169.254.1.1"):
        result = registry.lookup(address)
        assert result.available is True
        assert result.scope != "public"
        assert result.country is None
        assert "not sent to external" in (result.reason or "")


def test_absent_database_yields_reason_and_attribution_without_exception() -> None:
    registry = GeoIpRegistry(path=None)
    result = registry.lookup("8.8.8.8")
    assert result.available is False
    assert result.scope == "public"
    assert "no geolocation database" in (result.reason or "")
    assert result.attribution == GEOIP_ATTRIBUTION


def test_tsv_binary_search_resolves_range(tmp_path: Path) -> None:
    tsv = tmp_path / "geoip.tsv"
    # 8.8.8.0 - 8.8.8.255 -> US, California, Mountain View
    tsv.write_text(
        "8.8.8.0\t8.8.8.255\tUS\tCalifornia\tMountain View\tAS15169\tGoogle LLC\n", encoding="utf-8"
    )
    registry = GeoIpRegistry(path=tsv)
    hit = registry.lookup("8.8.8.8")
    assert hit.available is True
    assert hit.country == "US"
    assert hit.region == "California"
    assert hit.city == "Mountain View"
    assert hit.asn == "AS15169"
    assert hit.isp == "Google LLC"

    miss = registry.lookup("1.1.1.1")
    assert miss.available is True
    assert miss.country is None
    assert "not found" in (miss.reason or "").lower()


def test_build_geoip_data_converts_dbip_csv(tmp_path: Path) -> None:
    csv_file = tmp_path / "dbip.csv"
    csv_file.write_text(
        '"1.1.1.0","1.1.1.255","OC","AU","Queensland","South Brisbane"\n',
        encoding="utf-8",
    )
    out_tsv = tmp_path / "geoip.tsv"
    out_meta = tmp_path / "geoip.meta.json"
    exit_code = build_geoip_main(
        ["--input-file", str(csv_file), "--output", str(out_tsv), "--meta", str(out_meta)]
    )
    assert exit_code == 0
    assert len(convert_csv_rows(csv_file.read_text(encoding="utf-8"))) == 1
    assert "CC BY 4.0" in out_meta.read_text(encoding="utf-8")
    loaded = GeoIpRegistry(path=out_tsv).lookup("1.1.1.1")
    assert loaded.country == "AU"
    assert loaded.city == "South Brisbane"
