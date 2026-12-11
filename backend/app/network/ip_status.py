"""ICMP status codes used by the Windows IP helper API, and what they mean for us.

The mapping lives apart from the `ctypes` plumbing so it can be tested without touching the
network or the operating system.
"""

from typing import Final

from app.network.results import PingOutcome

IP_SUCCESS: Final = 0
IP_REQ_TIMED_OUT: Final = 11010
#: A router on the way answered because the hop limit ran out, which is what traceroute uses.
IP_TTL_EXPIRED_TRANSIT: Final = 11013

_STATUS_NAMES: Final[dict[int, str]] = {
    0: "IP_SUCCESS",
    11001: "IP_BUF_TOO_SMALL",
    11002: "IP_DEST_NET_UNREACHABLE",
    11003: "IP_DEST_HOST_UNREACHABLE",
    11004: "IP_DEST_PROT_UNREACHABLE",
    11005: "IP_DEST_PORT_UNREACHABLE",
    11006: "IP_NO_RESOURCES",
    11007: "IP_BAD_OPTION",
    11008: "IP_HW_ERROR",
    11009: "IP_PACKET_TOO_BIG",
    11010: "IP_REQ_TIMED_OUT",
    11011: "IP_BAD_REQ",
    11012: "IP_BAD_ROUTE",
    11013: "IP_TTL_EXPIRED_TRANSIT",
    11014: "IP_TTL_EXPIRED_REASSEM",
    11015: "IP_PARAM_PROBLEM",
    11016: "IP_SOURCE_QUENCH",
    11017: "IP_OPTION_TOO_BIG",
    11018: "IP_BAD_DESTINATION",
    11050: "IP_GENERAL_FAILURE",
}


def describe_status(status: int) -> str:
    """Return the Windows name for `status`, or a readable fallback when it is unknown."""
    return _STATUS_NAMES.get(status, f"an unknown ICMP status ({status})")


def outcome_for_status(status: int) -> PingOutcome:
    """Map a status code to the outcome the rest of the application understands.

    A timeout is the host staying quiet, which is different from a request that failed, so the two
    are kept apart: the state tracker treats them differently and the log shows the reason.
    """
    if status == IP_SUCCESS:
        return PingOutcome.REPLY
    if status == IP_REQ_TIMED_OUT:
        return PingOutcome.TIMEOUT
    return PingOutcome.ERROR
