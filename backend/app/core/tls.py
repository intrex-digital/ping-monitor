"""Self-signed TLS certificate provisioning and resolution for HTTPS (ADR-048).

PulseMonitor serves HTTPS by default. Operators can supply their own PEM files via
`PINGMONITOR_SSL_CERTFILE` and `PINGMONITOR_SSL_KEYFILE`; otherwise PulseMonitor automatically
generates a 2048-bit RSA self-signed certificate under `%ProgramData%\\PulseMonitor\\certs` using
built-in Windows `.NET` cryptography so no extra Python dependency or internet access is required.
"""

from __future__ import annotations

import ipaddress
import os
import socket
import ssl
import subprocess
from collections.abc import Callable
from pathlib import Path

from app.core.credentials import CONFIG_DIR_ENV

CERT_DIR_ENV = "PINGMONITOR_CERT_DIR"
CERT_FILE_NAME = "cert.pem"
KEY_FILE_NAME = "key.pem"

_PWSH_CERT_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$certPath = $env:PM_TLS_CERT_PATH
$keyPath = $env:PM_TLS_KEY_PATH
$dnsRaw = $env:PM_TLS_DNS_NAMES
$ipRaw = $env:PM_TLS_IP_ADDRESSES

$cng = 'System.Security.Cryptography.Cng'
$x509 = 'System.Security.Cryptography.X509Certificates'
$creationParams = [System.Security.Cryptography.CngKeyCreationParameters]::new()
$creationParams.ExportPolicy =
    [System.Security.Cryptography.CngExportPolicies]::AllowPlaintextExport
$creationParams.KeyCreationOptions =
    [System.Security.Cryptography.CngKeyCreationOptions]::OverwriteExistingKey
$creationParams.KeyUsage = [System.Security.Cryptography.CngKeyUsages]::AllUsages
$creationParams.Parameters.Add(
    [System.Security.Cryptography.CngProperty]::new(
        'Length',
        [BitConverter]::GetBytes([int]2048),
        [System.Security.Cryptography.CngPropertyOptions]::None
    )
)
$cngKey = [System.Security.Cryptography.CngKey]::Create(
    [System.Security.Cryptography.CngAlgorithm]::Rsa,
    ("PulseMonitor-" + [Guid]::NewGuid().ToString('N')),
    $creationParams
)
try {
    $rsa = [System.Security.Cryptography.RSACng]::new($cngKey)
    try {
        $req = [System.Security.Cryptography.X509Certificates.CertificateRequest]::new(
            'CN=PulseMonitor',
            $rsa,
            [System.Security.Cryptography.HashAlgorithmName]::SHA256,
            [System.Security.Cryptography.RSASignaturePadding]::Pkcs1
        )
        $req.CertificateExtensions.Add(
            [System.Security.Cryptography.X509Certificates.X509BasicConstraintsExtension]::new(
                $false, $false, 0, $false
            )
        )
        $kuFlags =
            [System.Security.Cryptography.X509Certificates.X509KeyUsageFlags]::DigitalSignature -bor
            [System.Security.Cryptography.X509Certificates.X509KeyUsageFlags]::KeyEncipherment
        $req.CertificateExtensions.Add(
            [System.Security.Cryptography.X509Certificates.X509KeyUsageExtension]::new(
                $kuFlags,
                $false
            )
        )
        $san = [System.Security.Cryptography.X509Certificates.SubjectAlternativeNameBuilder]::new()
        foreach ($name in ($dnsRaw -split ',' | Where-Object { $_ -and $_.Trim() })) {
            $san.AddDnsName($name.Trim())
        }
        foreach ($addr in ($ipRaw -split ',' | Where-Object { $_ -and $_.Trim() })) {
            $san.AddIpAddress([System.Net.IPAddress]::Parse($addr.Trim()))
        }
        $req.CertificateExtensions.Add($san.Build())

        $notBefore = [DateTimeOffset]::UtcNow.AddMinutes(-5)
        $notAfter = [DateTimeOffset]::UtcNow.AddDays(825)
        $cert = $req.CreateSelfSigned($notBefore, $notAfter)

        $certPem = "-----BEGIN CERTIFICATE-----`n" +
            [Convert]::ToBase64String($cert.RawData, [Base64FormattingOptions]::InsertLineBreaks) +
            "`n-----END CERTIFICATE-----`n"
        $pkcs8 = $cngKey.Export(
            [System.Security.Cryptography.CngKeyBlobFormat]::Pkcs8PrivateBlob
        )
        $keyPem = "-----BEGIN PRIVATE KEY-----`n" +
            [Convert]::ToBase64String($pkcs8, [Base64FormattingOptions]::InsertLineBreaks) +
            "`n-----END PRIVATE KEY-----`n"

        $enc = [System.Text.UTF8Encoding]::new($false)
        [System.IO.File]::WriteAllText($certPath, $certPem, $enc)
        [System.IO.File]::WriteAllText($keyPath, $keyPem, $enc)
    } finally {
        $rsa.Dispose()
    }
} finally {
    $cngKey.Delete()
}
""".strip()


class TlsError(Exception):
    """TLS certificate files are missing, invalid or could not be generated."""


def cert_directory() -> Path:
    """Where PulseMonitor keeps its auto-generated TLS certificate and key."""
    override = os.environ.get(CERT_DIR_ENV)
    if override:
        return Path(override)

    config_override = os.environ.get(CONFIG_DIR_ENV)
    if config_override:
        return Path(config_override).parent / "certs"

    program_data = Path(os.environ.get("PROGRAMDATA") or r"C:\ProgramData") / "PulseMonitor"
    prod_certs = program_data / "certs"
    if prod_certs.is_dir() and os.access(prod_certs, os.W_OK):
        return prod_certs
    if program_data.is_dir() and os.access(program_data, os.W_OK):
        return prod_certs

    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        return Path(local_app) / "PulseMonitorDev" / "certs"
    return prod_certs


def _validate_pair(cert_file: Path, key_file: Path) -> bool:
    if not cert_file.is_file() or not key_file.is_file():
        return False
    try:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(certfile=str(cert_file), keyfile=str(key_file))
    except (ssl.SSLError, OSError):
        return False
    return True


def _collect_sans(configured_host: str) -> tuple[list[str], list[str]]:
    dns_names: list[str] = ["localhost"]
    for getter in (socket.gethostname, socket.getfqdn):
        try:
            name = getter().strip().lower()
        except OSError:
            continue
        if name:
            for candidate in (name, name.split(".")[0]):
                if candidate and candidate not in dns_names:
                    dns_names.append(candidate)

    ip_addresses: list[str] = ["127.0.0.1", "::1"]
    for candidate in (configured_host,):
        try:
            parsed = ipaddress.ip_address(candidate.strip())
        except ValueError:
            continue
        if not parsed.is_unspecified and str(parsed) not in ip_addresses:
            ip_addresses.append(str(parsed))

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            raw_addr = str(info[4][0]).split("%", 1)[0]
            try:
                parsed = ipaddress.ip_address(raw_addr)
            except ValueError:
                continue
            if not parsed.is_unspecified and str(parsed) not in ip_addresses:
                ip_addresses.append(str(parsed))
    except OSError:
        pass

    return dns_names, ip_addresses


def _run_powershell_generator(
    cert_file: Path,
    key_file: Path,
    dns_names: list[str],
    ip_addresses: list[str],
) -> None:
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    env = {
        **os.environ,
        "PM_TLS_CERT_PATH": str(cert_file),
        "PM_TLS_KEY_PATH": str(key_file),
        "PM_TLS_DNS_NAMES": ",".join(dns_names),
        "PM_TLS_IP_ADDRESSES": ",".join(ip_addresses),
    }
    try:
        completed = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", _PWSH_CERT_SCRIPT],
            capture_output=True,
            text=True,
            env=env,
            creationflags=creation_flags,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise TlsError(
            f"could not start PowerShell to generate TLS certificate: {error}"
        ) from error

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip().splitlines()
        raise TlsError(
            f"TLS certificate generation failed: {detail[-1] if detail else completed.returncode}"
        )


def ensure_tls_certificate(
    *,
    host: str = "0.0.0.0",
    directory: Path | None = None,
    generator: Callable[[Path, Path, list[str], list[str]], None] | None = None,
) -> tuple[Path, Path]:
    """Return `(cert_file, key_file)`, generating a local self-signed cert when absent."""
    target_dir = directory if directory is not None else cert_directory()
    cert_file = target_dir / CERT_FILE_NAME
    key_file = target_dir / KEY_FILE_NAME

    if _validate_pair(cert_file, key_file):
        return cert_file, key_file

    try:
        target_dir.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise TlsError(f"cannot create TLS certificate directory {target_dir}: {error}") from error

    dns_names, ip_addresses = _collect_sans(host)
    run_gen = _run_powershell_generator if generator is None else generator
    run_gen(cert_file, key_file, dns_names, ip_addresses)

    if not _validate_pair(cert_file, key_file):
        raise TlsError(f"generated TLS certificate in {target_dir} could not be loaded")

    return cert_file, key_file


def resolve_tls_files(
    *,
    tls_enabled: bool,
    ssl_certfile: Path | None,
    ssl_keyfile: Path | None,
    host: str = "0.0.0.0",
    directory: Path | None = None,
) -> tuple[Path, Path] | None:
    """Return `(cert_file, key_file)` when TLS is active, or `None` when disabled."""
    if not tls_enabled:
        return None

    if ssl_certfile is not None or ssl_keyfile is not None:
        if ssl_certfile is None or ssl_keyfile is None:
            raise TlsError(
                "Both PINGMONITOR_SSL_CERTFILE and PINGMONITOR_SSL_KEYFILE must be set together"
            )
        if not _validate_pair(ssl_certfile, ssl_keyfile):
            raise TlsError(
                "Configured TLS certificate/key pair "
                f"({ssl_certfile}, {ssl_keyfile}) could not be loaded"
            )
        return ssl_certfile, ssl_keyfile

    return ensure_tls_certificate(host=host, directory=directory)


__all__ = [
    "CERT_DIR_ENV",
    "CERT_FILE_NAME",
    "KEY_FILE_NAME",
    "TlsError",
    "cert_directory",
    "ensure_tls_certificate",
    "resolve_tls_files",
]
