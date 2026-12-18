"""The bundled IEEE OUI registry and its longest-prefix reader."""

from pathlib import Path

import pytest

from app.core.config import Settings, get_settings
from app.network.lookup.oui import OuiMatch, OuiRegistry, OuiRegistryError, is_locally_administered
from app.network.lookup.validation import InvalidLookupInputError
from scripts.build_oui_data import parse_registry


def test_ma_l_rows_parse_to_a_six_digit_prefix() -> None:
    text = "28-6F-B9   (hex)\t\tNokia\n286FB9     (base 16)\t\tNokia\n"
    assert parse_registry(text, bits=24) == {"286fb9": "Nokia"}


def test_ma_m_rows_combine_the_parent_and_the_range_nibble() -> None:
    text = "C8-5C-E2   (hex)\t\tParent\n700000-7FFFFF     (base 16)\t\tMA-M Vendor\n"
    assert parse_registry(text, bits=28) == {"c85ce27": "MA-M Vendor"}


def test_ma_s_rows_combine_the_parent_and_three_range_digits() -> None:
    text = "8C-1F-64   (hex)\t\tParent\nAFA000-AFAFFF     (base 16)\t\tMA-S Vendor\n"
    assert parse_registry(text, bits=36) == {"8c1f64afa": "MA-S Vendor"}


def test_the_longest_registered_prefix_wins() -> None:
    entries = {
        "001122": "MA-L vendor",
        "0011223": "MA-M vendor",
        "001122334": "MA-S vendor",
    }
    registry = OuiRegistry(entries=entries)
    assert registry.lookup("00:11:22:33:44:55") == OuiMatch("MA-S vendor", "001122334", 36, "MA-S")


def test_a_shorter_block_is_used_when_no_longer_one_matches() -> None:
    registry = OuiRegistry(entries={"001122": "MA-L vendor", "0011223": "MA-M vendor"})
    assert registry.lookup("00:11:22:33:44:55") == OuiMatch("MA-M vendor", "0011223", 28, "MA-M")
    assert registry.lookup("00:11:22:12:34:56") == OuiMatch("MA-L vendor", "001122", 24, "MA-L")


def test_an_unassigned_prefix_returns_none() -> None:
    assert OuiRegistry(entries={}).lookup("00:11:22:33:44:55") is None


@pytest.mark.parametrize("mac", ["02:00:00:00:00:00", "06:00:00:00:00:00", "ae:00:00:00:00:00"])
def test_locally_administered_addresses_are_labelled(mac: str) -> None:
    assert is_locally_administered(mac)
    assert OuiRegistry(entries={"020000": "should not be used"}).lookup(mac) is None


def test_a_universally_administered_address_is_not_local() -> None:
    assert not is_locally_administered("00:11:22:33:44:55")


def test_an_invalid_mac_is_refused_before_lookup() -> None:
    with pytest.raises(InvalidLookupInputError):
        OuiRegistry(entries={}).lookup("not a mac")


def test_a_missing_registry_is_reported() -> None:
    with pytest.raises(OuiRegistryError):
        OuiRegistry().lookup("00:11:22:33:44:55")


def test_an_unreadable_file_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "missing.tsv"
    with pytest.raises(OuiRegistryError):
        OuiRegistry(path).lookup("00:11:22:33:44:55")


def test_the_bundled_registry_answers_a_real_assignment() -> None:
    bundled = get_settings().oui_db
    if bundled is None:
        pytest.skip("no bundled OUI data in this checkout")
    assert Settings().oui_db == bundled
    match = OuiRegistry(bundled).lookup("28:6F:B9:00:00:00")
    assert match is not None
    assert match.bits in {24, 28, 36}
