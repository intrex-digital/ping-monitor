"""Check GitHub releases and apply or stage application updates."""

from __future__ import annotations

import asyncio
import ctypes
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.version import APP_VERSION

logger = logging.getLogger(__name__)

GITHUB_REPO = "intrex-digital/ping-monitor"
GITHUB_LATEST_RELEASE_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
INSTALLER_ASSET_NAME = "PulseMonitor-Setup.exe"
REQUEST_TIMEOUT_SECONDS = 15
DOWNLOAD_TIMEOUT_SECONDS = 300


class UpdateError(RuntimeError):
    """Raised when checking for or applying an update fails."""


def parse_version_tuple(raw: str) -> tuple[int, ...]:
    """Parse a semantic version string such as 'v1.9.10' into a comparable integer tuple."""
    cleaned = raw.strip().lstrip("vV")
    parts = [int(match) for match in re.findall(r"\d+", cleaned)]
    return tuple(parts) if parts else (0,)


def detect_repo_root() -> Path | None:
    """Return the git repository root when running from source, or None when packaged."""
    if getattr(sys, "frozen", False):
        return None
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / ".git").exists():
            return parent
    return None


def resolve_updates_dir() -> Path:
    """Return a writable directory for staging downloaded installers."""
    config_dir = os.environ.get("PINGMONITOR_CONFIG_DIR", "").strip()
    if config_dir:
        target = Path(config_dir).parent / "updates"
    else:
        target = Path(tempfile.gettempdir()) / "pingmonitor-updates"
    target.mkdir(parents=True, exist_ok=True)
    return target


def _is_interactive_admin() -> bool:
    """Return True only when running elevated inside an interactive Windows user session."""
    if os.name != "nt":
        return False
    session_name = os.environ.get("SESSIONNAME", "").strip().lower()
    if session_name in ("", "services"):
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


@dataclass(frozen=True, slots=True)
class UpdateCheckResult:
    """Result of comparing the running version with the latest GitHub release."""

    current_version: str
    latest_version: str
    update_available: bool
    install_mode: str
    release_name: str
    release_url: str
    published_at: str | None
    release_notes: str
    installer_url: str | None
    installer_size_bytes: int | None
    installer_sha256: str | None
    checked_at: datetime


@dataclass(frozen=True, slots=True)
class UpdateApplyResult:
    """Result of applying or staging a GitHub update."""

    status: str
    install_mode: str
    current_version: str
    target_version: str
    message: str
    restart_required: bool = False
    download_url: str | None = None
    installer_filename: str | None = None


class UpdateService:
    """Checks GitHub releases for newer PulseMonitor versions and applies or stages updates."""

    def __init__(self, *, repo_root: Path | None = None) -> None:
        self._repo_root = repo_root if repo_root is not None else detect_repo_root()
        self._staged_installer: Path | None = None

    @property
    def install_mode(self) -> str:
        return "source" if self._repo_root is not None else "packaged"

    def _fetch_latest_release_sync(self) -> dict[str, object]:
        request = urllib.request.Request(
            GITHUB_LATEST_RELEASE_URL,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"PulseMonitor/{APP_VERSION}",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise UpdateError(
                f"GitHub returned HTTP {exc.code} while checking for updates."
            ) from exc
        except urllib.error.URLError as exc:
            raise UpdateError(f"Could not reach GitHub: {exc.reason}") from exc
        except Exception as exc:
            raise UpdateError(f"Could not check GitHub releases: {exc}") from exc

        if not isinstance(payload, dict):
            raise UpdateError("Unexpected response from GitHub releases API.")
        return payload

    def _fetch_sha_sync(self, url: str) -> str | None:
        request = urllib.request.Request(
            url,
            headers={"User-Agent": f"PulseMonitor/{APP_VERSION}"},
        )
        try:
            with urllib.request.urlopen(
                request,
                timeout=REQUEST_TIMEOUT_SECONDS,
            ) as response:
                text = response.read(1024 * 1024).decode("utf-8", "replace")
        except Exception:
            return None
        for line in text.splitlines():
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1].lstrip("*").strip() == INSTALLER_ASSET_NAME:
                candidate = parts[0].lower()
                if re.fullmatch(r"[0-9a-f]{64}", candidate):
                    return candidate
        return None

    async def check_for_updates(self) -> UpdateCheckResult:
        """Query GitHub for the latest release and compare it with APP_VERSION."""
        payload = await asyncio.to_thread(self._fetch_latest_release_sync)
        raw_tag = str(payload.get("tag_name") or "").strip()
        if not raw_tag:
            raise UpdateError("Latest GitHub release is missing a tag_name.")
        latest_version = raw_tag.lstrip("vV")
        update_available = parse_version_tuple(latest_version) > parse_version_tuple(APP_VERSION)

        installer_url: str | None = None
        installer_size_bytes: int | None = None
        installer_sha256: str | None = None
        assets = payload.get("assets")
        if isinstance(assets, list):
            for asset in assets:
                if not isinstance(asset, dict):
                    continue
                if asset.get("name") == INSTALLER_ASSET_NAME:
                    url = asset.get("browser_download_url")
                    size = asset.get("size")
                    installer_url = str(url) if url else None
                    installer_size_bytes = int(size) if isinstance(size, int) else None
                    break
            for asset in assets:
                if not isinstance(asset, dict):
                    continue
                name = str(asset.get("name") or "")
                if name not in {"SHA256SUMS", "PulseMonitor-Setup.exe.sha256"}:
                    continue
                url = asset.get("browser_download_url")
                if not isinstance(url, str):
                    continue
                installer_sha256 = await asyncio.to_thread(self._fetch_sha_sync, url)

        return UpdateCheckResult(
            current_version=APP_VERSION,
            latest_version=latest_version,
            update_available=update_available,
            install_mode=self.install_mode,
            release_name=str(payload.get("name") or raw_tag),
            release_url=str(
                payload.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases"
            ),
            published_at=str(payload["published_at"]) if payload.get("published_at") else None,
            release_notes=str(payload.get("body") or "").strip(),
            installer_url=installer_url,
            installer_size_bytes=installer_size_bytes,
            installer_sha256=installer_sha256,
            checked_at=datetime.now(UTC),
        )

    def _run_source_update_sync(self, target_version: str) -> UpdateApplyResult:
        assert self._repo_root is not None
        git_pull = subprocess.run(
            ["git", "pull", "--ff-only"],
            cwd=self._repo_root,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if git_pull.returncode != 0:
            detail = (git_pull.stderr or git_pull.stdout).strip() or "git pull failed"
            raise UpdateError(f"Could not pull latest code from GitHub: {detail}")

        frontend_dir = self._repo_root / "frontend"
        if (frontend_dir / "package.json").is_file():
            npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
            build = subprocess.run(
                [npm_cmd, "run", "build"],
                cwd=frontend_dir,
                capture_output=True,
                text=True,
                timeout=300,
            )
            if build.returncode != 0:
                detail = (build.stderr or build.stdout).strip() or "frontend build failed"
                raise UpdateError(f"Code pulled, but rebuilding the web UI failed: {detail}")

        return UpdateApplyResult(
            status="updated",
            install_mode="source",
            current_version=APP_VERSION,
            target_version=target_version,
            message=(
                f"Updated source code from GitHub and rebuilt the web UI for v{target_version}. "
                "Restart PulseMonitor to run the new version."
            ),
            restart_required=True,
        )

    def _download_installer_sync(
        self,
        installer_url: str,
        target_version: str,
        expected_sha256: str | None,
        expected_size: int | None,
    ) -> Path:
        updates_dir = resolve_updates_dir()
        filename = f"PulseMonitor-Setup-{target_version}.exe"
        target_path = updates_dir / filename
        temp_path = updates_dir / f"{filename}.part"
        if not installer_url.startswith(
            "https://github.com/intrex-digital/ping-monitor/releases/download/"
        ):
            raise UpdateError("Installer URL is not from the expected GitHub release origin.")
        if expected_sha256 is None:
            raise UpdateError(
                "The release does not publish a SHA-256 digest; the installer was not staged."
            )

        request = urllib.request.Request(
            installer_url,
            headers={"User-Agent": f"PulseMonitor/{APP_VERSION}"},
        )
        try:
            with (
                urllib.request.urlopen(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response,
                temp_path.open("wb") as out,
            ):
                while True:
                    chunk = response.read(65536)
                    if not chunk:
                        break
                    out.write(chunk)
            temp_path.replace(target_path)
        except Exception as exc:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)
            raise UpdateError(f"Failed to download installer from GitHub: {exc}") from exc

        size = target_path.stat().st_size
        if expected_size is not None and size != expected_size:
            target_path.unlink(missing_ok=True)
            raise UpdateError("Downloaded installer size does not match the GitHub release asset.")
        digest = hashlib.sha256(target_path.read_bytes()).hexdigest()
        if not hashlib.compare_digest(digest, expected_sha256):
            target_path.unlink(missing_ok=True)
            raise UpdateError("Downloaded installer SHA-256 verification failed.")

        return target_path

    @staticmethod
    def _launch_installer_sync(staged: Path) -> None:
        creationflags = 0
        if os.name == "nt":
            creationflags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(
            [str(staged), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
            creationflags=creationflags,
            close_fds=True,
        )

    async def apply_update(self) -> UpdateApplyResult:
        """Apply the latest GitHub update in source mode, or download/stage the installer."""
        check = await self.check_for_updates()
        if not check.update_available:
            return UpdateApplyResult(
                status="up_to_date",
                install_mode=check.install_mode,
                current_version=check.current_version,
                target_version=check.latest_version,
                message=f"PulseMonitor v{check.current_version} is already up to date.",
            )

        if check.install_mode == "source":
            return await asyncio.to_thread(self._run_source_update_sync, check.latest_version)

        if not check.installer_url:
            raise UpdateError(
                f"Release v{check.latest_version} does not include {INSTALLER_ASSET_NAME}."
            )

        staged = await asyncio.to_thread(
            self._download_installer_sync,
            check.installer_url,
            check.latest_version,
            check.installer_sha256,
            check.installer_size_bytes,
        )
        self._staged_installer = staged

        if _is_interactive_admin():
            await asyncio.to_thread(self._launch_installer_sync, staged)
            return UpdateApplyResult(
                status="installing",
                install_mode="packaged",
                current_version=check.current_version,
                target_version=check.latest_version,
                message=(
                    f"Downloaded PulseMonitor v{check.latest_version} "
                    "and started the silent upgrade. "
                    "The service will restart automatically."
                ),
                restart_required=True,
            )

        return UpdateApplyResult(
            status="download_ready",
            install_mode="packaged",
            current_version=check.current_version,
            target_version=check.latest_version,
            message=(
                f"Downloaded PulseMonitor v{check.latest_version} installer from GitHub. "
                "Run the downloaded PulseMonitor-Setup.exe to complete the upgrade."
            ),
            download_url="/api/system/update/installer",
            installer_filename=staged.name,
        )

    def get_staged_installer(self) -> Path | None:
        """Return the path to the most recently downloaded installer, if present."""
        if self._staged_installer is not None and self._staged_installer.is_file():
            return self._staged_installer
        return None
