import hmac
import time
from typing import Literal
from uuid import uuid5

from fastapi import Header, HTTPException, Request

from .models import Payment
from .schemas import ProviderEvent


def simulate(
    payment: Payment, outcome: Literal["success", "failed"] = "success"
) -> ProviderEvent:
    return ProviderEvent(
        id=uuid5(payment.id, "simulate" if outcome == "success" else "decline"),
        payment_id=payment.id,
        order_id=payment.order_id,
        amount=payment.amount,
        currency="LKR",
        outcome=outcome,
    )


async def verify(
    request: Request,
    x_timestamp: str = Header(pattern="^[0-9]{10}$"),
    x_signature: str = Header(pattern="^[a-f0-9]{64}$"),
) -> None:
    secret = request.app.state.config.sandbox_callback_secret
    if not secret:
        raise HTTPException(503)
    expected = hmac.digest(
        secret.get_secret_value().encode(),
        x_timestamp.encode() + b"." + await request.body(),
        "sha256",
    ).hex()
    if abs(time.time() - int(x_timestamp)) > 300 or not hmac.compare_digest(
        expected, x_signature
    ):
        raise HTTPException(401)
