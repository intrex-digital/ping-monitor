"""Adds a host to a running installation and reports what the engine recorded.

A small throwaway used while checking an installed copy by hand:

    python scripts/check_installed.py --base-url http://127.0.0.1:59698 --password "..."
"""

import argparse
import json
import sys
import time
from http.cookies import SimpleCookie
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

COOKIE = "pingmonitor_session"


class Client:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self.cookie = ""

    def call(self, method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, Any]:
        data = None if body is None else json.dumps(body).encode()
        request = Request(f"{self.base}{path}", data=data, method=method)
        if data is not None:
            request.add_header("Content-Type", "application/json")
        if self.cookie:
            request.add_header("Cookie", self.cookie)
        try:
            with urlopen(request, timeout=20) as response:
                for header in response.headers.get_all("Set-Cookie") or []:
                    jar = SimpleCookie()
                    jar.load(header)
                    for name, morsel in jar.items():
                        self.cookie = f"{name}={morsel.value}"
                raw = response.read()
                return response.status, json.loads(raw) if raw else None
        except HTTPError as error:
            raw = error.read()
            return error.code, json.loads(raw) if raw else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:59698")
    parser.add_argument("--password", required=True)
    parser.add_argument("--name", default="installed-loopback")
    args = parser.parse_args()

    client = Client(args.base_url)

    status, _ = client.call("POST", "/api/auth/login", {"password": args.password})
    print(f"sign in:            {status}")
    if status != 200:
        return 1

    status, hosts = client.call("GET", "/api/hosts")
    for host in hosts or []:
        if host.get("name") == args.name:
            client.call("DELETE", f"/api/hosts/{host['id']}")
            print(f"removed the old {args.name}")

    status, created = client.call(
        "POST",
        "/api/hosts",
        {"name": args.name, "address": "127.0.0.1", "notes": "checking the install"},
    )
    print(f"add host:           {status} {created}")
    if status != 201:
        return 1

    host_id = created["id"]
    print("waiting 15 s for three rounds of the engine")
    time.sleep(15)

    status, hosts = client.call("GET", "/api/hosts")
    host = next((item for item in hosts or [] if item["id"] == host_id), None)
    print(f"host after pings:   {json.dumps(host)}")

    status, statistics = client.call("GET", f"/api/hosts/{host_id}/statistics?range=1h")
    print(f"statistics:         {json.dumps(statistics)}")

    status, events = client.call("GET", f"/api/events?host_id={host_id}&limit=5")
    print(f"events for host:    {json.dumps(events)}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
