"""Verify the ephemeral stack through TLS and its isolated test mailbox."""

import http.client
import json
import os
import re
import ssl
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

home = os.environ["STAGE_HOME"]
origin = os.environ["STAGE_ORIGIN"]
project = os.environ["STAGE_PROJECT"]
assert re.fullmatch(r"bimketha_fixture_[a-f0-9]{12}", project)
context = ssl.create_default_context(cafile=f"{home}/cert.pem")
port = int(os.environ["STAGE_PORT"])
assert origin == f"https://localhost:{port}"


def request(
    path: str,
    status: int,
    body: dict[str, str] | None = None,
    cookie: str = "",
    source: str = origin,
) -> tuple[bytes, str]:
    conn = http.client.HTTPSConnection("localhost", port, context=context, timeout=10)
    try:
        conn.request(
            "GET" if body is None else "POST",
            path,
            json.dumps(body) if body is not None else None,
            {
                "Content-Type": "application/json",
                "Origin": source,
                "X-Bimketha-CSRF": "1",
                "Cookie": cookie,
            },
        )
        response = conn.getresponse()
        assert response.status == status, (path, response.status)
        assert response.getheader("X-Frame-Options") == "DENY"
        if path.startswith("/api/"):
            assert "no-store" in str(response.getheader("Cache-Control"))
            assert response.getheader("X-Request-ID")
        return response.read(), response.getheader("Set-Cookie") or ""
    finally:
        conn.close()


def api_command(*args: str) -> str:
    return subprocess.check_output(
        [
            "docker",
            "compose",
            "--env-file",
            "/dev/null",
            "-p",
            project,
            "-f",
            "compose.staging.yaml",
            "exec",
            "-T",
            "api",
            *args,
        ],
        text=True,
    )


def mailbox(expected: int) -> str:
    # Wait for the right message without exposing the internal mailbox to the host.
    result = api_command(
        "python",
        "-c",
        """
import json, sys, time, urllib.request
def read(path):
    with urllib.request.urlopen('http://mail:8025/api/v1/' + path, timeout=5) as response:
        return json.load(response)
for attempt in range(40):
    if read('messages')['total'] == int(sys.argv[1]):
        print(read('message/latest')['Text'])
        break
    time.sleep(0.2)
""",
        str(expected),
    )
    match = re.search(r"One-time code: ([A-Za-z0-9_-]+)", result)
    assert match
    return match[1]


if sys.argv[1:] == ["--browser-code"]:
    print(mailbox(2))
    sys.exit()

for route in (
    "/",
    "/admin",
    "/admin/",
    "/si",
    "/ta/shop/",
    "/en/offers",
    "/category/tea",
    "/product/tea",
    "/guide/tea/",
    "/si/guide/tea/",
):
    assert b"/assets/api-entry-" in request(route, 200)[0]
for resource in ("/app.webmanifest", "/qr-license.txt"):
    request(resource, 200)
assert b'"api":true' in request("/bk-sw.js", 200)[0].splitlines()[0]
for page in (
    "index",
    "admin",
    "catalog",
    "controls",
    "engagement",
    "offline",
    "operations",
    "partners",
    "pos",
):
    data, _ = request(f"/{page}.html", 200)
    if page in ("index", "admin"):
        assert b"/assets/api-entry-" in data
    paths = re.findall(rb'(?:href|src)="(/assets/[^"]+)"', data)
    assert paths
    for asset in paths:
        request(asset.decode(), 200)
for private in (
    "/.env",
    "/docs",
    "/openapi.json",
    "/layouts.html",
    "/admin/unknown",
    "/product/a/b",
    "/src/main.tsx",
    "/api/v1/unknown",
):
    request(private, 404)
request("/api/v1/auth/me", 401)
email = f"{uuid4().hex}@example.com"
registration = {"purpose": "register", "name": "Staging Tester", "email": email}
request("/api/v1/auth/challenge", 403, registration, source="https://untrusted.invalid")
started = time.monotonic()
request("/api/v1/auth/challenge", 202, registration)
request("/api/v1/auth/challenge", 429, registration)
proof = {"email": email, "code": mailbox(1)}
content, cookie = request("/api/v1/auth/verify", 200, proof)
assert cookie.startswith("__Host-bimketha=")
assert all(flag in cookie.lower() for flag in ("secure", "httponly", "samesite=strict"))
request("/api/v1/auth/verify", 401, proof)
session = cookie.split(";")[0]
profile, _ = request("/api/v1/auth/me", 200, cookie=session)
assert json.loads(profile)["email"] == email
request("/api/v1/outlets/hq/controls?staff=true", 403, cookie=session)
request("/api/v1/outlets/hq/workspaces", 403, cookie=session)
request("/api/v1/auth/logout", 403, {}, session, source="https://untrusted.invalid")
request("/api/v1/auth/logout", 204, {}, session)
request("/api/v1/auth/me", 401, cookie=session)
print("TLS, assets, email challenge, replay, CSRF, permissions and logout passed")

# Only this disposable account receives a short-lived HQ grant.
api_command(
    "sh",
    "/srv/entrypoint.sh",
    "python",
    "-m",
    "app.features.governance.bootstrap",
    json.loads(profile)["id"],
    "hq",
    (datetime.now(UTC) + timedelta(minutes=10)).isoformat(),
)
Path(home, "fixture-email").write_text(email)
# Respect the one-minute per-address limit for the subsequent browser sign-in.
time.sleep(max(0, started + 61 - time.monotonic()))
