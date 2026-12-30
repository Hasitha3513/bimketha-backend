from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session
from test_catalog import Shop
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow

from app.features.governance.models import Grant
from app.features.governance.roles import ADMINS, AREAS, DEFAULTS, GATES
from app.features.identity.models import BrowserSession
from app.features.identity.service import digest


def prepare(f: Flow) -> UUID:
    with Session(f.engine) as db, db.begin():
        for i, role in enumerate(ADMINS):
            user = db.get(BrowserSession, digest(f.tokens[i]))
            assert user
            g = db.scalar(select(Grant).filter_by(account=user.account, outlet=f.src))
            assert g
            g.role = role
            g.assigned = [role]
        other = db.get(BrowserSession, digest(f.tokens[2]))
        assert other
        return other.account


def test_admin_matrix_and_permissions(shop: Shop) -> None:
    f = Flow(shop)
    target = prepare(f)
    path = f"/api/v1/outlets/{f.src}/"
    c = f.c

    def post(url: str, who: int = 0, /, **kwargs: object) -> int:
        return c.post(
            path + url, headers=f.headers(who), json={"reason": "D10 check", **kwargs}
        ).status_code

    def row() -> dict[str, str]:
        r = c.get(path + "roles", headers=f.headers(0))
        assert r.status_code == 200
        rows = r.json()["roles"]
        assert len(rows) == 20 and {k["role"] for k in rows} == set(DEFAULTS)
        return next(dict(k) for k in rows if k["role"] == "catalog_editor")

    for i in (0, 1):
        assert c.get(path + "roles", headers=f.headers(i)).status_code == 200
        assert (
            c.get(path + "catalog/categories", headers=f.headers(i)).status_code == 200
        )
    assert c.get(path + "roles", headers=f.headers(3)).status_code == 403
    assert c.get(f.path("roles", 2), headers=f.headers(0)).status_code == 403
    data = {
        "account": str(target),
        "expires": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
    }
    for bad in (*ADMINS, "manager", "unregistered"):
        assert post("staff", role=bad, **data) == 422
        assert post("staff", role="cashier", additional=[bad], **data) == 422
    assert post("staff", role="catalog_editor", additional=["cashier"], **data) == 201
    assert post("staff", role="cashier", **data) == 409
    url = "roles/catalog_editor/"
    assert post(url + "propose", 3, permissions={}, version=0) == 403
    assert post(url + "propose", permissions={"catalog": "driver"}, version=0) == 422
    assert post(url + "propose", permissions={"backdoor": "manager"}, version=0) == 422
    assert post(url + "propose", permissions={}, version=0) == 204
    assert post(url + "propose", permissions={}, version=0) == 409
    old = row()["revision"]
    assert post(url + "approve", revision=old) == 403
    assert post(url + "propose", permissions={"inventory": "view"}, version=1) == 204
    assert post(url + "approve", 1, revision=old) == 409
    assert c.get(path + "catalog/categories", headers=f.headers(2)).status_code == 200
    revision = row()["revision"]
    assert post(url + "approve", 1, revision=revision) == 204
    assert post(url + "approve", 1, revision=revision) == 409
    assert c.get(path + "catalog/categories", headers=f.headers(2)).status_code == 403
    assert c.get(path + "inventory", headers=f.headers(2)).status_code == 200
    assert post("switch-role", 2, role="manager") == 403
    assert post("switch-role", 2, role="cashier") == 204
    assert c.get(path + "inventory", headers=f.headers(2)).status_code == 403
    assert c.get(path + "pos", headers=f.headers(2)).status_code == 200
    members = c.get(path + "staff", headers=f.headers(0)).json()
    staff = next(m for m in members if m["account"] == str(target))
    assert post("staff/" + staff["id"] + "/revoke") == 204
    assert post("switch-role", 2, role="catalog_editor") == 403
    assert c.get(path + "pos", headers=f.headers(2)).status_code == 403
    audit = c.get(path + "audit", headers=f.headers(0)).json()
    assert {"role.approved.catalog_editor", "role.switch.catalog_editor.cashier"} <= {
        a["action"] for a in audit
    }


def test_default_contract() -> None:
    for role, areas in DEFAULTS.items():
        assert areas
        assert all(
            (k in GATES and v == "allow") or v in AREAS[k] or v == "view"
            for k, v in areas.items()
        ), role
    assert (
        DEFAULTS["business_owner"]
        == DEFAULTS["super_admin"]
        == dict.fromkeys(AREAS, "manager") | dict.fromkeys(GATES, "allow")
    )


def test_all_operational_profiles(shop: Shop) -> None:
    f = Flow(shop)
    account = prepare(f)
    base = f"/api/v1/outlets/{f.src}/"
    tests = {
        "general_manager": "catalog/categories",
        "branch_manager": "pos",
        "supervisor": "pos",
        "cashier": "pos",
        "inventory_manager": "inventory",
        "warehouse_manager": "warehouse",
        "storekeeper": "warehouse",
        "packing_officer": "packaging",
        "procurement_officer": "warehouse",
        "finance_officer": "finance",
        "hr_payroll_officer": "operations",
        "catalog_editor": "catalog/categories",
        "marketing_officer": "engagement/staff",
        "order_support_officer": "order-center",
        "dispatch_coordinator": "delivery",
        "driver": "delivery",
        "independent_reviewer": "records",
        "auditor": "audit",
    }
    assert set(tests) == set(DEFAULTS) - set(ADMINS)
    grant = f.c.post(
        base + "staff",
        headers=f.headers(0),
        json={
            "role": "general_manager",
            "additional": list(tests)[1:],
            "account": str(account),
            "reason": "Rotating duty",
            "expires": (datetime.now(UTC) + timedelta(hours=2)).isoformat(),
        },
    )
    assert grant.status_code == 201
    for role, path in tests.items():
        if role != "general_manager":
            assert (
                f.c.post(
                    base + "switch-role",
                    headers=f.headers(2),
                    json={"role": role, "reason": "Duty changed"},
                ).status_code
                == 204
            )
        assert f.c.get(base + path, headers=f.headers(2)).status_code == 200, role
        assert f.c.get(base + "roles", headers=f.headers(2)).status_code == 403
        if role == "catalog_editor":
            assert (
                f.c.post(
                    base + "catalog/products/black/publish",
                    headers=f.headers(2),
                    json={"version": 1, "reason": "Cannot publish"},
                ).status_code
                == 403
            )
        if role == "auditor":
            assert (
                f.c.post(
                    base + "inventory",
                    headers=f.headers(2),
                    json={
                        "key": str(account),
                        "action": "count",
                        "batch": str(account),
                        "counted": 1,
                        "version": 0,
                        "reason": "Read only",
                    },
                ).status_code
                == 403
            )


def test_expiry_and_workflow_boundary(shop: Shop) -> None:
    f = Flow(shop)
    prepare(f)
    base = f"/api/v1/outlets/{f.src}/"
    c = f.c
    request = {"reason": "Expiry case", "permissions": {}, "version": 0}
    assert (
        c.post(
            base + "roles/driver/propose", headers=f.headers(0), json=request
        ).status_code
        == 204
    )
    pending = next(
        item
        for item in c.get(base + "roles", headers=f.headers(1)).json()["roles"]
        if item["role"] == "driver"
    )
    body = {"reason": "Validate approver", "revision": pending["revision"]}
    assert (
        c.post(
            base + "policies/d10:driver/" + pending["revision"] + "/approve",
            headers=f.headers(1),
            json={"reason": "Bypass"},
        ).status_code
        == 422
    )
    with Session(f.engine) as db, db.begin():
        g = db.scalar(select(Grant).filter_by(outlet=f.src, role="business_owner"))
        assert g
        g.expires = datetime.now(UTC) - timedelta(minutes=1)
    assert c.get(base + "roles", headers=f.headers(0)).status_code == 403
    assert (
        c.post(
            base + "roles/driver/approve", headers=f.headers(1), json=body
        ).status_code
        == 403
    )


def test_storekeeper_cost_boundary(shop: Shop) -> None:
    from test_catalog import CAT

    shop.c.post(shop.cat, json=CAT).raise_for_status()
    shop.release()
    f = Flow(shop)
    f.setup()
    account = prepare(f)
    base = f"/api/v1/outlets/{f.src}/"
    f.c.post(
        base + "staff",
        headers=f.headers(0),
        json={
            "role": "storekeeper",
            "account": str(account),
            "reason": "Receiving duty",
            "expires": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        },
    ).raise_for_status()
    assert (
        f.c.get(base + "warehouse", headers=f.headers(2)).json()["purchases"][0]["cost"]
        is None
    )
    assert f.get("warehouse")["purchases"][0]["cost"] is not None


def test_every_profile_can_be_revised_and_restored(shop: Shop) -> None:
    f = Flow(shop)
    prepare(f)
    api = f"/api/v1/outlets/{f.src}/roles"
    for version in (0, 1):
        for key, initial in DEFAULTS.items():
            response = f.c.post(
                f"{api}/{key}/propose",
                headers=f.headers(0),
                json={
                    "reason": "Restore defaults" if version else "Restrict access",
                    "version": version,
                    "permissions": initial if version else {},
                },
            )
            assert response.status_code == 204, key
        panel = f.c.get(api, headers=f.headers(1)).json()
        for row in panel["roles"]:
            assert row["active"] == version
            assert row["permissions"] == ({} if version else DEFAULTS[row["role"]])
            confirmation = f.c.post(
                f"{api}/{row['role']}/approve",
                headers=f.headers(1),
                json={"reason": "Independent check", "revision": row["revision"]},
            )
            assert confirmation.status_code == 204, row["role"]
    final = f.c.get(api, headers=f.headers(0)).json()
    assert len(final["roles"]) == 20
    for row in final["roles"]:
        assert row["permissions"] == DEFAULTS[row["role"]]
        assert row["active"] == 2 and row["pending"] is None
        assert [r["version"] for r in row["history"]] == [2, 1]
