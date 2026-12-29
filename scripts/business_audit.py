"""Reconcile local pytest JUnit results with business evidence. Read-only."""

import argparse
import csv
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "resource"
# Each scenario has one primary audit area. Cross-feature tests may overlap.
AREAS = {
    "M.01": [1, 2, 3, 18, 19, 20, 21, 22, 23, 26, 29, 46, 47, 48, 49, 53],
    "M.02": [9, 10, 11, 28, 34, 35, 36],
    "M.03": [7, 8, 24, 37, 54],
    "M.04": [4, 5, 6, 25, 27, 31, 32, 33, 42, 43, 44, 52],
    "M.05": [12, 13, 14, 15, 16, 17, 40, 41, 55, 56],
    "M.06": [30, 38, 39, 57, 60],
    "M.07": [45, 50, 58, 59],
    "M.08": [51],
}
GROUP = {f"INT-{n:02}": area for area, nums in AREAS.items() for n in nums}
CASES = {
    "coverage",
    "observations",
    "scenarios",
    "evidence",
    "stage-i",
    "stage-f",
    "stage-e",
    "stage-e-firefox",
    "stage-e-webkit",
    "followups",
    "stage-d",
    "stage-c",
    "stage-b",
    "stage-a",
    "information",
    "information-firefox",
    "information-webkit",
    "collections",
    "rewards",
    "club",
    "workspaces",
    "network",
    "register",
    "delivery",
    "chromium-None",
    "firefox-None",
    "webkit-None",
    "chromium-0",
    "chromium-1",
}


def index(path: Path, field: str) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as source:
        records = list(csv.DictReader(source))
    rows = {r[field]: r for r in records}
    if not all(rows) or len(rows) != len(records):
        raise ValueError(f"Duplicate or blank IDs in {path.name}")
    return rows


def results(paths: list[Path]) -> set[str]:
    passed = set()
    for path in paths:
        root = ET.parse(path)
        cases = root.findall(".//testcase")
        if any(c.get("name") == "test_storefront[workspaces]" for c in cases):
            counts = [
                p.get("value")
                for p in root.findall(".//property[@name='workspace_sql_count']")
            ]
            if counts != ["310"]:
                raise ValueError("Expected SQL evidence for 310 workspaces")
        if not cases:
            raise ValueError(f"Empty test report {path.name}")
        for case in cases:
            key = case.attrib["classname"] + "::" + case.attrib["name"]
            if any(
                case.find(tag) is not None for tag in ("failure", "error", "skipped")
            ):
                raise ValueError("Nonpassing test " + key)
            if key in passed:
                raise ValueError("Duplicate result " + key)
            passed.add(key)
    return passed


def evidence(text: str, passed: set[str]) -> None:
    module = ""
    count = 0
    for file, name in re.findall(r"tests/(\w+)\.py|\b(test_\w+)\b", text):
        if file:
            module = "tests." + file
            if module not in passed:
                raise ValueError("Unverified suite " + file)
        elif name:
            if module + "::" + name not in passed:
                raise ValueError("Unverified case " + module + "::" + name)
            count += 1
    if not count:
        raise ValueError("No named business check")


def audit(frontend: Path, paths: list[Path]) -> list[list[str]]:
    raw = results(paths)
    browser = {f"tests.browser_catalog::test_storefront[{c}]" for c in CASES}
    if not browser <= raw:
        raise ValueError(
            "Missing browser journeys: " + ", ".join(sorted(browser - raw))
        )
    passed = {k.split("[", 1)[0] for k in raw}
    passed.update({k.split("::")[0] for k in raw})
    evidence("tests/test_stage_m.py::test_sale_through_return", passed)
    evidence("tests/test_workspace_outcomes.py::test_business_register", passed)
    req = index(frontend / "docs/FINAL-FRONTEND-REQUIREMENTS.csv", "ID")
    mapping = index(ROOT / "system-audit-screens.csv", "ID")
    acceptance = index(ROOT / "acceptance-evidence.csv", "ID")
    admin = index(ROOT / "backend-business.csv", "ID")
    flows = index(ROOT / "integrations.csv", "id")
    if (
        len(req) != 391
        or req.keys() != mapping.keys()
        or req.keys() != acceptance.keys()
    ):
        raise ValueError("Requirement register mismatch")
    if (
        len(admin) != 310
        or not admin.keys() <= req.keys()
        or flows.keys() != GROUP.keys()
    ):
        raise ValueError("Business scope mismatch")
    output = []
    for code, row in req.items():
        screen = mapping[code]
        proof = acceptance[code]
        if row["Name"] != screen["Requirement"] or row["Name"] != proof["Requirement"]:
            raise ValueError("Requirement name mismatch " + code)
        if code in admin:
            record = admin[code]
            evidence(record["Test"], passed)
            if record["Complete"] != "✓" or not record["Observed result"]:
                raise ValueError("Incomplete business record " + code)
            scope = record["Evidence class"]
            source = record["Test"]
        else:
            scope = screen["Evidence scope"]
            source = proof["Technical result"]
            if not source.startswith("Passed") or scope not in {
                "Browser and SQL",
                "Published UI",
                "Stage E",
            }:
                raise ValueError("Unknown public evidence " + code)
            if scope == "Stage E":
                source = "tests/browser_catalog.py [stage-e]"
        output.append(["✓", code, row["Name"], scope, source])
    for code, item in flows.items():
        evidence(item["evidence"], passed)
        if item["backend_status"] != "verified":
            raise ValueError("Unverified integration " + code)
        output.append(
            ["✓", code, item["frontend_scenario"], GROUP[code], item["evidence"]]
        )
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frontend", type=Path)
    parser.add_argument("reports", nargs="+", type=Path)
    args = parser.parse_args()
    records = audit(args.frontend, args.reports)
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        [
            "Evidence matched",
            "ID",
            "Requirement or scenario",
            "Scope",
            "Supporting checks",
        ]
    )
    writer.writerows(records)
