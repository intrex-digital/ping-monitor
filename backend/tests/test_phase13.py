"""Hermetic Phase 13 maintainability and release checks."""

from pathlib import Path


def test_large_frontend_modules_are_split_and_route_catalog_exists() -> None:
    root = Path(__file__).resolve().parents[2]
    catalog = root / "frontend" / "src" / "features" / "tools" / "toolCatalog.ts"
    app = root / "frontend" / "src" / "app" / "App.tsx"

    assert catalog.is_file()
    assert "lazy(" in app.read_text(encoding="utf-8")


def test_playwright_smoke_configuration_exists() -> None:
    root = Path(__file__).resolve().parents[2]
    config = root / "frontend" / "playwright.config.ts"
    spec = root / "frontend" / "e2e" / "smoke.spec.ts"

    assert config.is_file()
    assert spec.is_file()
