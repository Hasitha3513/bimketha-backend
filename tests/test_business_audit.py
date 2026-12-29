from pathlib import Path

import pytest

from scripts.business_audit import AREAS, CASES, GROUP, ROOT, evidence, index, results


def test_business_scopes() -> None:
    assert sum(map(len, AREAS.values())) == len(GROUP) == 60
    assert set(GROUP) == set(index(ROOT / "integrations.csv", "id"))
    assert len(CASES) == 29
    assert len(index(ROOT / "backend-business.csv", "ID")) == 310


def test_evidence_requires_each_named_case() -> None:
    source = "tests/test_orders.py test_last_pack and test_concurrent_retry"
    checks = {"tests.test_orders", "tests.test_orders::test_last_pack"}
    with pytest.raises(ValueError, match="concurrent_retry"):
        evidence(source, checks)
    evidence(source, checks | {"tests.test_orders::test_concurrent_retry"})


@pytest.mark.parametrize("status", ["skipped", "failure", "error"])
def test_no_credit_for_incomplete_runs(tmp_path: Path, status: str) -> None:
    report = tmp_path / "results.xml"
    report.write_text(
        f'<testsuite><testcase classname="tests.a" name="test_a"><{status}/></testcase></testsuite>'
    )
    with pytest.raises(ValueError, match="Nonpassing"):
        results([report])


def test_sampled_workspaces_are_insufficient(tmp_path: Path) -> None:
    report = tmp_path / "workspaces.xml"
    sample = (
        '<testsuite><properties><property name="workspace_sql_count" value="48"/></properties>'
        '<testcase classname="tests.browser_catalog" name="test_storefront[workspaces]"/></testsuite>'
    )
    report.write_text(sample)
    with pytest.raises(ValueError, match="310"):
        results([report])
    report.write_text(sample.replace("48", "310"))
    assert len(results([report])) == 1
    with pytest.raises(ValueError, match="Duplicate"):
        results([report, report])
