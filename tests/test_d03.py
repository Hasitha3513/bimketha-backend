from decimal import Decimal
from typing import Any

import pytest
from test_catalog import shop as shop  # noqa: PLC0414
from test_d05 import init
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import PACK, cart, key, send
from test_payments import get
from test_pos import bill, path, setup

from app.features.governance import tax

RATE = {
    "scope": "category",
    "slug": "tea",
    "rate": "10",
    "treatment": "taxable",
    "evidence": "Sample",
}
RULES = {
    "mode": "exclusive",
    "registration": "Test",
    "verification": "Sample",
    "effective": "2020-01-01",
    "schedule": [RATE],
}


def policy(f: Flow, **kw: Any) -> None:
    url = f"outlets/{f.src}/tax-policy"
    v = get(f, url)["version"]
    data = {
        "action": "propose",
        "version": v,
        "reason": "Sample",
        "rules": {**RULES, **kw},
    }
    send(f, url, 1, 403, **data)
    rev = send(f, url, **data)
    send(f, url, 0, 409, **data)
    args = {"action": "approve", "revision": rev["id"], "reason": "Sample"}
    send(f, url, 0, 403, **args)
    send(f, url, 1, **args)
    send(f, url, 1, 409, **args)


def test_invoice(flow: Flow) -> None:
    f = flow
    f.release()
    init(f)
    url = f"outlets/{f.src}/tax-policy"
    get(f, url, 2, 403)
    assert not get(f, url)["current"]
    basket = send(
        f, "cart/line", outlet=f.src, version=cart(f, 0)["version"], units=2, **PACK
    )

    def quote(status: int = 200) -> Any:
        return send(
            f,
            "quotes",
            status=status,
            key=key(),
            outlet=f.src,
            version=basket["version"],
        )

    old = quote()
    policy(f, schedule=[{**RATE, "slug": "other"}])
    quote(409)
    policy(f)
    send(f, "orders", status=409, key=key(), quote_id=old["id"])
    q = quote()
    assert q["total"] == "3520.00"
    order = send(f, "orders", status=201, key=key(), quote_id=q["id"])
    p = send(
        f, "payments", status=201, order_id=order["id"], method="sandbox", key=key()
    )
    u = "payments/" + p["id"]
    send(f, u + "/simulate")
    policy(f, mode="disabled")
    assert get(f, u + "/invoice")["snapshot"]["lines"][0]["breakdown"]["version"] == 2
    r = send(f, u + "/refunds", line=0, units=1, reason="Test", key=key())
    assert r["amount"] == "1760.00" and r["tax_credit"] == "160.00"
    for action in ("approve_refund", "post_refund"):
        send(
            f,
            f"outlets/{f.src}/{u}/review",
            1,
            action=action,
            reason="Proof",
            refund_id=r["id"],
        )
    rest = send(f, u + "/refunds", reason="Test", key=key())
    assert rest["amount"] == "1760.00" and rest["tax_credit"] == "160.00"


def test_till(flow: Flow) -> None:
    f = flow
    shift = setup(f)
    init(f)
    policy(f, mode="inclusive")
    policy(f, effective="2099-01-01")
    assert get(f, path(f))["tax"]["version"] == 1
    url = path(f) + "/receipts"
    send(f, url, status=409, **bill(shift))
    send(f, url, status=409, **bill(shift, tax_version=1, tax_total="1"))
    sale = send(f, url, **bill(shift, tax_version=1, tax_total="3200"))["sale"]
    assert sale["lines"][0]["breakdown"]["tax"] == "290.91"
    policy(f)
    sale = send(f, url, **bill(shift, cash="3600", tax_version=3, tax_total="3520"))[
        "sale"
    ]
    assert sale["change"] == "80.00"


def test_schedule() -> None:
    for schedule in [
        [],
        [RATE, RATE],
        [{**RATE, "rate": "0"}],
        [{**RATE, "evidence": ""}],
    ]:
        with pytest.raises(ValueError):
            tax.Rules.model_validate({**RULES, "schedule": schedule})
    for rounding, expected in (("half_up", "0.01"), ("half_even", "0.00")):
        rev = tax.Revision.model_validate(
            {
                "id": key(),
                "author": key(),
                "approved_by": key(),
                "version": 1,
                "proposal": {
                    "action": "propose",
                    "reason": "Test",
                    "version": 0,
                    "rules": {
                        **RULES,
                        "rounding": rounding,
                        "schedule": [
                            RATE,
                            {
                                **RATE,
                                "scope": "product",
                                "slug": "black",
                                "rate": "0",
                                "treatment": "exempt",
                            },
                        ],
                    },
                },
            }
        )
        assert tax.calculate(rev, "black", "tea", Decimal(10)).tax == 0
        assert tax.calculate(rev, "green", "tea", Decimal(".05")).tax == Decimal(
            expected
        )


def test_exchange(flow: Flow) -> None:
    from test_d10_boundaries import change, post
    from test_exchange import request, sale, start
    from test_partners import mine
    from test_pos import act

    f = flow
    s = start(f)
    post(f, change(f, "super_admin"), 0, 204, kind="elevation", version=0, minutes=10)
    policy(f)
    receipt = sale(f, s, tax_version=1, tax_total="3520", cash="3520")
    assert Decimal(mine(f)["points"]) == 32
    policy(f, mode="disabled")
    a = request(f, s, receipt)
    row = act(f, "approve", 1, review=a)["review"]
    assert row["estimate"]["tax_credit"] == "160.00"
    act(f, "post", 1, review=a, reference="Proof")
    assert Decimal(mine(f)["points"]) == 16
