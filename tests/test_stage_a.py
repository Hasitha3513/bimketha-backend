"""Stage A outcomes against real grants, journals and account sessions."""

from typing import Any

import pytest
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import API, key
from test_payments import get
from test_records import approve, base, find, op, post, write

PERIOD = {"month": "2026-01", "centre": "Desk"}


def quotation(f: Flow, code: str) -> Any:
    opts = {
        "slug": "black",
        "sku": "TEA1",
        "valid": "2099-12-31",
        "discount": "0",
        "freight": "0",
        "consent": "Confirmed",
    }
    price = {"Quote amount": "16000"} if code == "05-031" else {"Quoted rate": "1600"}
    return find(f, post(f, code, opts, None, Product="Tea", **price))


@pytest.mark.parametrize("code", ["05-031", "10-005"])
def test_quotation(flow: Flow, code: str) -> None:
    f = flow
    draft = quotation(f, code)
    path = base(f) + "quotations"
    buyer = get(f, "auth/me", 2)["id"]
    op(f, "address_quote", draft, status=403, buyer=get(f, "auth/me", 1)["id"])
    addressed = op(f, "address_quote", draft, buyer=buyer)
    op(f, "approve_quote", addressed, status=403)
    rejected = op(f, "reject_quote", addressed, 1)
    assert not rejected["details"].get("buyer")
    addressed = op(f, "address_quote", rejected, buyer=buyer)
    cleared = op(f, "approve_quote", addressed, 1)
    assert not get(f, path, 2)
    op(f, "issue_quote", addressed, status=409)
    issued = op(f, "issue_quote", cleared)
    assert not get(f, path, 3)
    (quote,) = get(f, path, 2)
    assert quote["workflow"] == "UX-" + code and "buyer" not in quote
    receipt = path + "/" + issued["id"] + "/receive"
    write(f, receipt, 3, 404, version=issued["version"])
    write(f, receipt, 2, 409, version=cleared["version"])
    k = key()
    for _ in range(2):
        assert (
            write(f, receipt, 2, key=k, version=issued["version"])["state"]
            == "received"
        )
    assert find(f, draft["id"])["state"] == "received"


def hire(f: Flow) -> Any:
    employee = post(
        f,
        "06-009",
        {"rate": "100"},
        None,
        Outlet=f.src,
        Role="warehouse",
        **{"Assigned outlet": f.src},
    )
    return op(f, "hire", find(f, employee))


def test_roles(flow: Flow) -> None:
    f = flow
    person = hire(f)
    employee = person["id"]
    worker = get(f, "auth/me", 3)["id"]
    op(
        f,
        "bind",
        employee=employee,
        version=person["version"],
        account=get(f, "auth/me", 1)["id"],
        status=422,
    )
    op(f, "bind", employee=employee, version=person["version"], account=worker)
    assert find(f, employee)["details"]["Grant status"] == "Matched"
    assert get(f, base(f) + "workforce/mine", 3)
    staff = next(g for g in get(f, base(f) + "staff") if g["account"] == worker)
    response = f.c.post(
        API + base(f) + "staff/" + staff["id"] + "/revoke",
        headers=f.headers(0),
        json={"reason": "Removed assignment"},
    )
    assert response.status_code == 204
    get(f, base(f) + "workforce/mine", 3, 403)
    assert find(f, employee)["details"]["Grant status"] == "Revoked"


def asset(f: Flow) -> Any:
    return approve(
        f,
        find(
            f,
            post(
                f,
                "13-010",
                PERIOD,
                None,
                **{
                    "Useful life months": "3",
                    "Cost": "11",
                    "Amount": "11",
                    "Residual value": "1",
                },
            ),
        ),
    )


def test_charges(flow: Flow) -> None:
    f = flow
    a = asset(f)
    for month in ["2025-12", "2026-04"]:
        op(f, "depreciate", a, month=month, status=422)
    for month, value in zip(
        ["2026-01", "2026-02", "2026-03"], ["3.33", "3.34", "3.33"], strict=True
    ):
        charge = op(f, "depreciate", a, month=month)
        assert charge["amount"] == value
        op(f, "depreciate", a, month=month, status=409)
        posted = approve(f, charge)
    offset = op(f, "offset_charge", posted)
    approve(f, offset)
    op(f, "offset_charge", posted, status=409)
    assert op(f, "depreciate", a, month="2026-03")["amount"] == "3.33"


def journal(f: Flow, options: dict[str, str]) -> Any:
    return find(
        f,
        post(
            f,
            "13-004",
            options,
            None,
            **{
                "Reference": key(),
                "Debit account": "Operating expense",
                "Credit account": "Bank",
            },
        ),
    )


def test_budget(flow: Flow) -> None:
    f = flow
    budget = post(f, "13-012", PERIOD)

    def balance(actual: str, left: str) -> None:
        d = find(f, budget)["details"]
        assert (d["Posted spending"], d["Remaining budget"]) == (actual, left)

    approve(f, journal(f, {**PERIOD, "centre": "Other"}))
    approve(f, journal(f, {**PERIOD, "month": "2025-12"}))
    pending = journal(f, {**PERIOD, "centre": "DESK"})
    balance("0.00", "10.00")
    approve(f, pending)
    balance("10.00", "0.00")
    posted = approve(f, op(f, "depreciate", asset(f), month="2026-01"))
    balance("13.33", "-3.33")
    approve(f, op(f, "offset_charge", posted))
    balance("10.00", "0.00")


def test_budget_reversal(flow: Flow) -> None:
    from test_workspace_controls import apply_record, reverse

    f = flow
    budget = post(f, "13-012", PERIOD)
    entry = apply_record(
        f,
        "13-004",
        PERIOD,
        None,
        **{"Debit account": "Operating expense", "Credit account": "Bank"},
    )
    approve(f, find(f, entry["result"]))
    assert find(f, budget)["details"]["Posted spending"] == "10.00"
    reverse(f, entry)
    assert find(f, budget)["details"]["Posted spending"] == "0.00"
