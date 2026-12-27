"""Verify the ephemeral stack through TLS and its isolated test mailbox."""

import http.client
import json
import os
import re
import ssl
import subprocess
import time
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


def mailbox() -> str:
    # A new project has a single synthetic challenge. Do not publish a mail UI.
    result = subprocess.check_output(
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
            "python",
            "-c",
            "import urllib.request,json; print(json.load(urllib.request.urlopen('http://mail:8025/api/v1/message/latest', timeout=5))['Text'])",
        ],
        text=True,
    )
    match = re.search(r"One-time code: ([A-Za-z0-9_-]+)", result)
    assert match
    return match[1]


request("/", 302)
for page in (
    "catalog",
    "controls",
    "engagement",
    "offline",
    "operations",
    "partners",
    "pos",
):
    data, _ = request(f"/{page}.html", 200)
    paths = re.findall(rb'(?:href|src)="(/assets/[^"]+)"', data)
    assert paths
    for asset in paths:
        request(asset.decode(), 200)
for private in ("/.env", "/docs", "/openapi.json", "/admin.html", "/index.html"):
    request(private, 404)
request("/api/v1/auth/me", 401)
email = f"{uuid4().hex}@example.com"
registration = {"purpose": "register", "name": "Staging Tester", "email": email}
request("/api/v1/auth/challenge", 403, registration, source="https://untrusted.invalid")
request("/api/v1/auth/challenge", 202, registration)
time.sleep(0.5)
proof = {"email": email, "code": mailbox()}
content, cookie = request("/api/v1/auth/verify", 200, proof)
assert cookie.startswith("__Host-bimketha=")
assert all(flag in cookie.lower() for flag in ("secure", "httponly", "samesite=strict"))
request("/api/v1/auth/verify", 401, proof)
session = cookie.split(";")[0]
profile, _ = request("/api/v1/auth/me", 200, cookie=session)
assert json.loads(profile)["email"] == email
request("/api/v1/outlets/hq/controls?staff=true", 403, cookie=session)
request("/api/v1/auth/logout", 403, {}, session, source="https://untrusted.invalid")
request("/api/v1/auth/logout", 204, {}, session)
request("/api/v1/auth/me", 401, cookie=session)
print("TLS, assets, email challenge, replay, CSRF, permissions and logout passed")
