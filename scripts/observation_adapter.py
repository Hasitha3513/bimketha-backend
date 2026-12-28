"""Send one normalized sandbox observation over verified HTTPS, without redirects."""

import argparse
import hmac
import json
import os
import ssl
import sys
import time
from http.client import HTTPSConnection
from urllib.parse import urlsplit
from uuid import UUID


def deliver(
    origin: str, secret: str, payload: bytes, ca_file: str | None = None
) -> dict[str, str]:
    url = urlsplit(origin)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username is not None
        or url.path not in ("", "/")
        or url.query
        or url.fragment
        or len(secret) < 32
    ):
        raise ValueError("Expected an HTTPS origin and a scoped signing key")
    data = json.loads(payload)
    if not isinstance(data, dict):
        raise TypeError("Expected one event")
    operation = UUID(data["operation"])
    event = UUID(data["event"])
    connection = HTTPSConnection(
        url.hostname,
        url.port,
        context=ssl.create_default_context(cafile=ca_file),
        timeout=10,
    )
    stamp = str(int(time.time()))
    mac = hmac.digest(secret.encode(), stamp.encode() + b"." + payload, "sha256").hex()
    try:
        connection.request(
            "POST",
            "/api/v1/observations/callback",
            body=payload,
            headers={
                "Content-Type": "application/json",
                "X-Timestamp": stamp,
                "X-Signature": mac,
            },
        )
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Observation HTTP {response.status}")
        result = json.loads(response.read(2048))
        if (
            result["operation"] != str(operation)
            or result["event"] != str(event)
            or result["status"] not in ("recorded", "delayed")
        ):
            raise RuntimeError("Mismatched observation receipt")
        return {
            "operation": str(operation),
            "event": str(event),
            "status": result["status"],
        }
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument("--ca-file")
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                deliver(
                    args.origin,
                    os.environ["OBSERVATION_SECRET"],
                    sys.stdin.buffer.read(),
                    args.ca_file,
                )
            )
        )
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise SystemExit(
            "Check the event, HTTPS origin, receipt and adapter settings."
        ) from exc
