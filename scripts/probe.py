"""Local rehearsal only. Launch the checkout in cwd on a private loopback socket."""

import json
import socket
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from statistics import quantiles
from typing import Any

version, mode = sys.argv[1:]
with socket.socket() as sock, tempfile.TemporaryFile() as log:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]

    def get(path: str, expected: int = 200) -> Any:
        connection = HTTPConnection("127.0.0.1", port, timeout=8)
        try:
            connection.request("GET", path)
            response = connection.getresponse()
            assert response.status == expected, (path, response.status)
            return json.loads(response.read())
        finally:
            connection.close()

    def hit(i: int) -> float:
        start = time.perf_counter()
        if i % 4 == 0:
            assert get("/health/ready") == {"status": "ok"}
        else:
            rows = get("/api/v1/outlets/drill/engagement/published")
            assert len(rows) == 10 and all(r["state"] == "published" for r in rows)
        return (time.perf_counter() - start) * 1000

    with subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:create_app",
            "--factory",
            "--no-access-log",
            "--fd",
            str(sock.fileno()),
        ],
        pass_fds=(sock.fileno(),),
        stdout=log,
        stderr=log,
    ) as server:
        try:
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("staging API exited")
                try:
                    if get("/health/live")["status"] == "ok":
                        break
                except ConnectionError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("liveness timeout")
            assert get("/openapi.json")["info"]["version"] == version
            get("/health/ready", 503 if mode == "pending" else 200)
            if mode == "load":
                total = 0
                for phase, workers in [
                    ("baseline", 4),
                    ("load", 12),
                    ("burst", 24),
                    ("recovery", 4),
                ]:
                    start = time.perf_counter()
                    with ThreadPoolExecutor(max_workers=workers) as pool:
                        times = list(pool.map(hit, range(workers * 20)))
                    elapsed = time.perf_counter() - start
                    total += len(times)
                    q = quantiles(times, n=100, method="inclusive")
                    print(
                        f"{phase}: {len(times)} requests at {workers} workers, "
                        f"{len(times) / elapsed:.1f} req/s, p50 {q[49]:.1f} ms, "
                        f"p95 {q[94]:.1f} ms, p99 {q[98]:.1f} ms, max {max(times):.1f} ms"
                    )
            elif mode == "smoke":
                hit(1)
        finally:
            if server.poll() is None:
                server.terminate()
            try:
                server.wait(10)
            except subprocess.TimeoutExpired:
                server.kill()
    if version in (
        "0.18.0",
        "0.19.0",
        "0.20.0",
        "0.21.0",
        "0.22.0",
        "0.23.0",
        "0.24.0",
        "0.25.0",
        "0.26.0",
        "0.27.0",
        "0.28.0",
        "0.29.0",
        "0.30.0",
        "0.31.0",
        "0.32.0",
        "0.33.0",
        "0.34.0",
        "0.35.0",
        "0.36.0",
        "0.37.0",
        "0.38.0",
        "0.39.0",
        "0.40.0",
        "0.41.0",
        "0.42.0",
        "0.43.0",
        "0.44.0",
        "0.45.0",
        "0.46.0",
        "0.47.0",
        "0.48.0",
        "0.49.0",
        "0.50.0",
        "0.51.0",
        "0.52.0",
        "0.53.0",
        "0.54.0",
    ):
        log.seek(0)
        events = [
            json.loads(line[line.index(b'{"event"') :])
            for line in log
            if b'{"event": "api_response"' in line
        ]
        assert events and all("drill" not in event["route"] for event in events)
        if mode == "pending":
            assert any(e["status"] == 503 for e in events)
        if mode == "load":
            assert len(events) >= total + 3 and all(e["status"] == 200 for e in events)
    print(version, mode, "passed")
