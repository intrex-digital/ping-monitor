"""Failures from the lookup infrastructure.

These are deliberately small and message-safe: the text is shown in a tool result and written to the
audit log, so it never includes a credential, a full URL query string or a raw socket error.
"""


class LookupToolError(Exception):
    """Base class for a lookup that could not be completed."""


class LookupDisabledError(LookupToolError):
    """The operator has not enabled this source."""


class LookupRateLimitError(LookupToolError):
    """Too many lookups from one client in the window."""


class LookupTransportError(LookupToolError):
    """The endpoint could not be reached or did not reply in time."""


class LookupResponseError(LookupToolError):
    """A response was received but must be discarded (too large, too many redirects, malformed)."""


__all__ = [
    "LookupDisabledError",
    "LookupRateLimitError",
    "LookupResponseError",
    "LookupToolError",
    "LookupTransportError",
]
