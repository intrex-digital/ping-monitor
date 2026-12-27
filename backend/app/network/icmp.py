"""ICMP echo through the Windows IP helper API.

This is the only module that calls `iphlpapi.dll`. It uses `IcmpSendEcho` rather than raw sockets,
which would need administrator rights, and rather than running `ping.exe`, which would start a
process for every ping. ADR-005 records that choice.

Each call opens and closes its own ICMP handle, so instances are safe to use from several threads
at once. `ctypes` releases the GIL for the duration of the call, which is what lets a thread pool
keep hundreds of echoes in flight.
"""

from __future__ import annotations

import ctypes
import ipaddress
import time
from ctypes import wintypes
from typing import Final

from app.network.addresses import parse_ipv4
from app.network.base import DEFAULT_TIMEOUT_MS
from app.network.ip_status import describe_status, outcome_for_status
from app.network.results import PingOutcome, PingResult

_REQUEST_PAYLOAD: Final = b"PulseMonitor"
# The reply buffer must hold the echo reply structure plus the returned payload and the 8 bytes of
# ICMP header, otherwise IcmpSendEcho has nowhere to write the answer.
_REPLY_HEADER_BYTES: Final = 8

_ERROR_TIMEOUT: Final = 1460
_INVALID_HANDLE_VALUE: Final = ctypes.c_void_p(-1).value


class _IpOptionInformation(ctypes.Structure):
    _fields_ = (
        ("ttl", ctypes.c_ubyte),
        ("tos", ctypes.c_ubyte),
        ("flags", ctypes.c_ubyte),
        ("options_size", ctypes.c_ubyte),
        ("options_data", ctypes.c_void_p),
    )


class _IcmpEchoReply(ctypes.Structure):
    """Mirrors ICMP_ECHO_REPLY from ipexport.h.

    The offsets matter: `address` sits at byte 0, `status` at 4 and `round_trip_time` at 8, which is
    what the reply buffer is read back with.
    """

    _fields_ = (
        ("address", wintypes.ULONG),
        ("status", wintypes.ULONG),
        ("round_trip_time", wintypes.ULONG),
        ("data_size", wintypes.USHORT),
        ("reserved", wintypes.USHORT),
        ("data", ctypes.c_void_p),
        ("options", _IpOptionInformation),
    )


def _load_library() -> ctypes.WinDLL:
    library = ctypes.WinDLL("iphlpapi.dll", use_last_error=True)

    library.IcmpCreateFile.argtypes = ()
    library.IcmpCreateFile.restype = wintypes.HANDLE

    library.IcmpCloseHandle.argtypes = (wintypes.HANDLE,)
    library.IcmpCloseHandle.restype = wintypes.BOOL

    library.IcmpSendEcho.argtypes = (
        wintypes.HANDLE,  # IcmpHandle
        wintypes.ULONG,  # DestinationAddress
        ctypes.c_void_p,  # RequestData
        wintypes.WORD,  # RequestSize
        ctypes.c_void_p,  # RequestOptions
        ctypes.c_void_p,  # ReplyBuffer
        wintypes.DWORD,  # ReplySize
        wintypes.DWORD,  # Timeout
    )
    library.IcmpSendEcho.restype = wintypes.DWORD
    return library


_library_cache: ctypes.WinDLL | None = None


def _library() -> ctypes.WinDLL:
    """Load iphlpapi.dll once, on first use, so importing this module has no side effects."""
    global _library_cache
    if _library_cache is None:
        _library_cache = _load_library()
    return _library_cache


def to_ipaddr(address: ipaddress.IPv4Address) -> int:
    """Return `address` in the network byte order the Windows API expects.

    `IcmpSendEcho` takes an `IPAddr`, which is a `ULONG` holding the address in network byte order.
    On a little-endian machine the integer handed over must therefore have the address bytes in
    memory order, so 127.0.0.1 is `0x0100007F` and not `0x7F000001`.
    """
    return int.from_bytes(address.packed, "little")


def _reply_from_buffer(buffer: ctypes.Array[ctypes.c_char]) -> _IcmpEchoReply:
    return ctypes.cast(buffer, ctypes.POINTER(_IcmpEchoReply)).contents


def _reply_address(value: int) -> str | None:
    """Return the responder address from the API's little-endian ULONG, or None for zero."""
    if not value:
        return None
    return str(ipaddress.IPv4Address(int(value).to_bytes(4, "little")))


def result_from_reply(
    destination: ipaddress.IPv4Address,
    reply: _IcmpEchoReply,
    *,
    measured_ms: float | None = None,
) -> PingResult:
    """Turn the echo reply structure into the result the rest of the application understands.

    `reply.address` is the responder, which for a hop-limited probe is the router rather than the
    destination. Traceroute needs that address, otherwise an expired-TTL response has no hop to
    show. Windows may report zero for the API round-trip field on an error reply; in that case the
    wall-clock measurement supplied by the caller is used.
    """
    status = reply.status
    outcome = outcome_for_status(status)
    responder = _reply_address(reply.address)
    reported_ms = float(reply.round_trip_time)
    rtt_ms = reported_ms if reported_ms > 0 else measured_ms

    if outcome is PingOutcome.REPLY:
        return PingResult.reply(
            rtt_ms if rtt_ms is not None else 0.0,
            address=responder or str(destination),
            status=status,
        )
    if outcome is PingOutcome.TIMEOUT:
        return PingResult.timeout()
    return PingResult.failed(
        f"{describe_status(status)} from {responder or destination}",
        address=responder,
        status=status,
        rtt_ms=rtt_ms if responder is not None else None,
    )


def result_after_failed_send(
    destination: ipaddress.IPv4Address,
    reply: _IcmpEchoReply,
    error: int,
    *,
    measured_ms: float | None = None,
) -> PingResult:
    """Interpret a send that returned no replies.

    `IcmpSendEcho` reports a timeout as zero replies while still writing `IP_REQ_TIMED_OUT` into
    the reply buffer, so the buffer is checked before the Win32 error. Only when the buffer was
    left untouched is the error the reason the request never went out.
    """
    if reply.status:
        return result_from_reply(destination, reply, measured_ms=measured_ms)

    if error == _ERROR_TIMEOUT:
        return PingResult.timeout()

    message = ctypes.FormatError(error).strip() or "the ICMP request failed"
    return PingResult.failed(message)


def send_echo(
    library: ctypes.WinDLL,
    handle: int,
    destination: ipaddress.IPv4Address,
    timeout_ms: int,
    ttl: int | None = None,
    payload_bytes: int = len(_REQUEST_PAYLOAD),
    df: bool = False,
) -> PingResult:
    """Send one echo request over an open ICMP `handle`.

    `ttl` sets the hop limit, which is what traceroute uses to make a router answer. `payload_bytes`
    and `df` are for path-MTU probes.
    """
    if payload_bytes < 0 or payload_bytes > 65500:
        return PingResult.failed("the payload size must be between 0 and 65500 bytes")
    payload = (
        _REQUEST_PAYLOAD * ((payload_bytes + len(_REQUEST_PAYLOAD) - 1) // len(_REQUEST_PAYLOAD))
    )[:payload_bytes]
    request = ctypes.create_string_buffer(payload, len(payload))
    reply_buffer = ctypes.create_string_buffer(
        ctypes.sizeof(_IcmpEchoReply) + len(payload) + _REPLY_HEADER_BYTES
    )

    options = None
    if ttl is not None or df:
        options = _IpOptionInformation(
            ttl=ttl if ttl is not None else 128,
            tos=0,
            flags=2 if df else 0,
            options_size=0,
            options_data=None,
        )

    started = time.perf_counter()
    replies = library.IcmpSendEcho(
        handle,
        to_ipaddr(destination),
        ctypes.byref(request),
        len(payload),
        ctypes.byref(options) if options is not None else None,
        ctypes.byref(reply_buffer),
        len(reply_buffer),
        timeout_ms,
    )
    measured_ms = round((time.perf_counter() - started) * 1000, 2)

    if replies == 0:
        return result_after_failed_send(
            destination,
            _reply_from_buffer(reply_buffer),
            ctypes.get_last_error(),
            measured_ms=measured_ms,
        )

    return result_from_reply(destination, _reply_from_buffer(reply_buffer), measured_ms=measured_ms)


class IcmpPinger:
    """Sends echo requests through the Windows ICMP API."""

    def ping(
        self,
        address: str,
        *,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        ttl: int | None = None,
        payload_bytes: int = len(_REQUEST_PAYLOAD),
        df: bool = False,
    ) -> PingResult:
        """Send one echo request to `address`.

        Returns an error result rather than raising, because a caller pinging hundreds of hosts
        needs one bad address to stay a data point, not to break the batch.
        """
        try:
            destination = parse_ipv4(address)
        except ValueError as exc:
            try:
                parsed = ipaddress.ip_address(address)
            except ValueError:
                return PingResult.failed(str(exc))
            if isinstance(parsed, ipaddress.IPv6Address):
                return PingResult.failed(
                    "ICMPv6 echo is not implemented by the Windows IPv4 ICMP helper; "
                    "use TCP/TCPv6 or add a native ICMPv6 implementation"
                )
            return PingResult.failed(str(exc))

        if timeout_ms < 1:
            return PingResult.failed("the timeout must be at least 1 millisecond")

        library = _library()
        handle = library.IcmpCreateFile()
        if handle is None or handle == _INVALID_HANDLE_VALUE:
            return PingResult.failed("Windows would not open an ICMP handle")

        try:
            return send_echo(
                library,
                handle,
                destination,
                timeout_ms,
                ttl=ttl,
                payload_bytes=payload_bytes,
                df=df,
            )
        finally:
            library.IcmpCloseHandle(handle)


__all__ = ["IcmpPinger", "result_after_failed_send", "result_from_reply", "send_echo", "to_ipaddr"]
