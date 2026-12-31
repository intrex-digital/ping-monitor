"""End-to-end check of a running PulseMonitor.

Drives the real application over HTTP and the live WebSocket the way the browser does: sign in,
the live channel, run a tool, add and remove a host, read the statistics and the log, change the
settings and sign out. Every step prints PASS or FAIL, and the exit code is non-zero if any failed.

Run it against a packaged build or a development server:

    python scripts/qa_smoke.py --base-url http://127.0.0.1:8018 --password "..."
"""

import argparse
import asyncio
import json
import random
import ssl
import sys
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from http.cookies import SimpleCookie
from typing import Any, cast
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


@dataclass
class Result:
    """What happened, for the report at the end."""

    steps: list[tuple[str, bool, str]] = field(default_factory=list)

    def record(self, name: str, passed: bool, detail: str = "") -> None:
        self.steps.append((name, passed, detail))
        mark = "PASS" if passed else "FAIL"
        print(f"{mark}  {name}{(' — ' + detail) if detail else ''}")

    @property
    def failures(self) -> list[tuple[str, bool, str]]:
        return [step for step in self.steps if not step[1]]


def _tls_context(base_url: str) -> ssl.SSLContext | None:
    if not base_url.startswith("https://"):
        return None
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


class Client:
    """A tiny HTTP client that keeps the session cookie."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.cookie = ""
        self.ssl_context = _tls_context(self.base_url)

    def request(
        self, method: str, path: str, body: dict[str, Any] | None = None
    ) -> tuple[int, Any]:
        data = None if body is None else json.dumps(body).encode()
        request = Request(f"{self.base_url}{path}", data=data, method=method)
        request.add_header("Accept", "application/json")
        if data is not None:
            request.add_header("Content-Type", "application/json")
        return self._send(request)

    def request_raw(
        self, method: str, path: str, payload: bytes, content_type: str
    ) -> tuple[int, Any]:
        """Send a body that is not JSON, which is how the import upload is checked."""
        request = Request(f"{self.base_url}{path}", data=payload, method=method)
        request.add_header("Accept", "application/json")
        request.add_header("Content-Type", content_type)
        return self._send(request)

    def _send(self, request: Request) -> tuple[int, Any]:
        if self.cookie:
            request.add_header("Cookie", self.cookie)

        try:
            with urlopen(request, timeout=20, context=self.ssl_context) as response:
                self._remember(response.headers.get_all("Set-Cookie") or [])
                return response.status, _json_or_text(response.read())
        except HTTPError as error:
            self._remember(error.headers.get_all("Set-Cookie") or [])
            return error.code, _json_or_text(error.read())
        except URLError as error:
            raise SystemExit(f"cannot reach {self.base_url}: {error}") from error

    def _remember(self, headers: list[str]) -> None:
        for header in headers:
            jar = SimpleCookie()
            jar.load(header)
            for name, morsel in jar.items():
                self.cookie = f"{name}={morsel.value}"


def _json_or_text(raw: bytes) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return raw[:200].decode("utf-8", "replace")


def _multipart_csv(content: str, field_name: str = "file") -> tuple[bytes, str]:
    """Build the body the import screen sends, so the upload is checked as the browser sends it."""
    boundary = f"----pingmonitorqa{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{field_name}"; filename="qa.csv"\r\n'
        "Content-Type: text/csv\r\n\r\n"
        f"{content}\r\n"
        f"--{boundary}--\r\n"
    ).encode()

    return body, f"multipart/form-data; boundary={boundary}"


async def watch_live(
    base_url: str, cookie: str, seconds: float, *, start_tool: bool = True
) -> list[dict[str, Any]]:
    """Collect messages from the live channel, and optionally ask for a ping while watching."""
    from websockets.asyncio.client import connect

    host = base_url.split("://", 1)[1]
    scheme = "wss" if base_url.startswith("https") else "ws"
    ssl_ctx = _tls_context(base_url)
    messages: list[dict[str, Any]] = []

    async with connect(
        f"{scheme}://{host}/api/live",
        additional_headers={"Cookie": cookie},
        ssl=ssl_ctx,
    ) as ws:
        # The socket only publishes status while someone is subscribed, so a ping is started from
        # inside the connection to prove the tool output travels over the same channel. On a machine
        # that may not send ICMP (a Linux CI runner) the tool half is skipped; the status half still
        # proves the socket works.
        if start_tool:
            client = Client(base_url)
            client.cookie = cookie
            started = await asyncio.to_thread(
                client.request, "POST", "/api/tools/ping", {"address": "127.0.0.1", "count": 2}
            )
            run_id = started[1].get("run_id") if isinstance(started[1], dict) else None
            messages.append({"type": "run", "status": started[0], "run_id": run_id})

        deadline = asyncio.get_running_loop().time() + seconds
        while asyncio.get_running_loop().time() < deadline:
            try:
                raw = await asyncio.wait_for(
                    ws.recv(), timeout=deadline - asyncio.get_running_loop().time()
                )
            except TimeoutError:
                break
            message = json.loads(raw)
            messages.append(message)
            if (
                start_tool
                and message.get("type") == "tool"
                and message.get("event") == "finished"
            ):
                break

    return messages


def check(host: str, password: str, result: Result) -> None:
    """Everything that can be checked over HTTP."""
    client = Client(host)

    status, body = client.request("GET", "/api/auth/session")
    result.record("an anonymous visitor is refused", status == 401, f"{status}")

    status, body = client.request("POST", "/api/auth/login", {"password": password})
    result.record("the administrator can sign in", status == 200, f"{status} {body}")

    status, body = client.request("GET", "/api/auth/session")
    result.record("the session is then accepted", status == 200, f"{status}")

    # Earlier runs may have been interrupted before they cleaned up, and the address is unique, so
    # any host this check added before is removed first.
    raw_hosts = client.request("GET", "/api/hosts")[1]
    entries = cast("list[dict[str, Any]]", raw_hosts if isinstance(raw_hosts, list) else [])
    for entry in entries:
        if str(entry.get("name", "")).startswith("qa-smoke"):
            client.request("DELETE", f"/api/hosts/{entry['id']}")

    name = f"qa-smoke-{uuid.uuid4().hex[:8]}"
    address = f"127.0.0.{random.randint(2, 254)}"
    status, body = client.request(
        "POST",
        "/api/hosts",
        {"name": name, "address": address, "notes": "added by the QA check"},
    )
    created = body.get("id") if isinstance(body, dict) else None
    result.record("a host can be added", status == 201 and created is not None, f"{status}")

    status, body = client.request("GET", "/api/hosts")
    listed = [item for item in body if item["name"] == name] if isinstance(body, list) else []
    result.record("the host is listed", status == 200 and len(listed) >= 1, f"{status}")

    if created is not None:
        status, body = client.request("GET", f"/api/hosts/{created}/statistics?range=1h")
        has_numbers = isinstance(body, dict) and "sent" in body and "latency" in body
        result.record("the statistics answer", status == 200 and has_numbers, f"{status}")

        status, body = client.request("PATCH", f"/api/hosts/{created}", {"enabled": False})
        paused = isinstance(body, dict) and body.get("enabled") is False
        result.record("a host can be paused", status == 200 and paused, f"{status}")

    status, body = client.request("GET", "/api/events?limit=3")
    result.record("the event log answers", status == 200 and isinstance(body, list), f"{status}")

    status, current = client.request("GET", "/api/settings")
    if status == 200 and isinstance(current, dict):
        status, _saved = client.request("PUT", "/api/settings", current)
        result.record("the settings can be read and saved", status == 200, f"{status}")
    else:
        result.record("the settings can be read and saved", False, f"{status}")

    payload, content_type = _multipart_csv("name,address\nqa-two,127.0.0.2\n")
    status, body = client.request_raw("POST", "/api/hosts/import/preview", payload, content_type)
    previewed = isinstance(body, dict) and body.get("valid_count") == 1
    result.record("an import can be previewed", status == 200 and previewed, f"{status}")

    if created is not None:
        status, _ = client.request("DELETE", f"/api/hosts/{created}")
        result.record("the host can be removed", status in (204, 200), f"{status}")

    status, _ = client.request("POST", "/api/auth/logout")
    result.record("the session can be signed out", status in (204, 200), f"{status}")

    status, _ = client.request("GET", "/api/hosts")
    result.record("the old session no longer works", status == 401, f"{status}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="End-to-end check of a running PulseMonitor.")
    parser.add_argument("--base-url", default="http://127.0.0.1:59698")
    parser.add_argument("--password", required=True, help="the administrator password")
    parser.add_argument("--skip-live", action="store_true", help="do not open the WebSocket")
    parser.add_argument(
        "--skip-tool",
        action="store_true",
        help=(
            "watch the live status only; a machine that may not send ICMP cannot run the tool half"
        ),
    )
    parser.add_argument("--live-seconds", type=float, default=15.0)
    args = parser.parse_args(argv)

    result = Result()
    check(args.base_url, args.password, result)

    if not args.skip_live:
        client = Client(args.base_url)
        client.request("POST", "/api/auth/login", {"password": args.password})
        messages = asyncio.run(
            watch_live(
                args.base_url, client.cookie, args.live_seconds, start_tool=not args.skip_tool
            )
        )

        statuses = [message for message in messages if message.get("type") == "status"]
        tools = [message for message in messages if message.get("type") == "tool"]
        started = next((message for message in messages if message.get("type") == "run"), {})
        finished = [message for message in tools if message.get("event") == "finished"]

        result.record(
            "the live channel sends status snapshots",
            len(statuses) > 0,
            f"{len(statuses)} snapshot(s)",
        )
        if not args.skip_tool:
            result.record(
                "a ping can be started over the API",
                started.get("status") == 202 and bool(started.get("run_id")),
                f"{started.get('status')}",
            )
            result.record(
                "the ping output arrives on the same socket",
                len(tools) > 0 and len(finished) > 0,
                f"{len(tools)} event(s)",
            )
        client.request("POST", "/api/auth/logout")

    print()
    if result.failures:
        print(f"{len(result.failures)} check(s) failed:")
        for name, _passed, detail in result.failures:
            print(f"  - {name} ({detail})")
        return 1

    print(f"all {len(result.steps)} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
