"""Audit records for actions a person would want accounted for.

`SECURITY.md` asks for logins, failed logins, password changes, host changes, imports and tool use
to be recorded with a time and a source address. They go to a dedicated logger so an operator can
filter
them from ordinary engine chatter:

    logger name: pulsemonitor.audit

The record is a single line of `key=value` pairs. It never contains a password, a session token or a
database credential.
"""

import logging
from typing import Any

logger = logging.getLogger("pulsemonitor.audit")


def audit(event: str, *, client: str | None = None, **fields: Any) -> None:
    """Write one audit record.

    `event` is a short stable name (`login.succeeded`, `host.created`) so the log can be searched
    without depending on prose. `client` is the address the request came from.
    """
    parts = [f"event={event}"]
    if client:
        parts.append(f"client={client}")
    for key, value in fields.items():
        if value is None:
            continue
        text = str(value).replace("\n", " ").replace("\r", " ")
        parts.append(f"{key}={text!r}")

    logger.info(" ".join(parts))


__all__ = ["audit"]
