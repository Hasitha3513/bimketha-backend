"""Offline preparation only. Never writes to a register or enables a policy."""

import argparse
import csv
import io
import json
import re
from datetime import date
from html import escape
from pathlib import Path
from typing import TextIO

ROOT = Path(__file__).resolve().parents[1] / "resource"
IDS = tuple(f"D{i:02}" for i in range(1, 15))
FIELDS = [
    "Decision",
    "Subject",
    "Exact scope",
    "Approver reference",
    "Evidence reference",
    "Effective date",
    "Policy revision",
    "Owner decision",
]
REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,79}")


def register() -> dict[str, dict[str, str]]:
    with (ROOT / "production-decisions.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, strict=True))
    if tuple(r["Decision"] for r in rows) != IDS:
        raise ValueError("Unexpected register")
    return {r["Decision"]: r for r in rows}


def template() -> str:
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(FIELDS)
    for code, r in register().items():
        writer.writerow([code, r["Subject"], "", "", "", "", "", "Open"])
    return output.getvalue()


def check(source: TextIO, as_of: date) -> dict[str, object]:
    rows = csv.reader(source, strict=True)
    if next(rows, None) != FIELDS:
        raise ValueError("Expected worksheet header")
    known = register()
    pending = []
    future: list[str] = []
    complete: list[str] = []
    for index, row in enumerate(rows, 2):
        if len(row) != len(FIELDS):
            raise ValueError(f"Check column count in row {index}")
        code, title, scope, who, proof, start, revision, state = row
        if code not in known or known.pop(code)["Subject"] != title:
            raise ValueError(f"Unknown, repeated or mismatched decision in row {index}")
        if state == "Open" and not any(row[2:7]):
            pending.append(code)
            continue
        if state != "Approved":
            raise ValueError(
                f"{code} requires an empty Open row or a complete Approved record"
            )
        if not (
            scope.strip() == scope
            and 1 <= len(scope) <= 180
            and scope.isprintable()
            and scope[0] not in "=+-@"
        ):
            raise ValueError(f"{code} requires an exact scope")
        if not all(REF.fullmatch(v) for v in (who, proof, revision)):
            raise ValueError(
                f"{code} requires approver, evidence and revision references"
            )
        try:
            effective = date.fromisoformat(start)
            if effective.isoformat() != start:
                raise ValueError
        except ValueError:
            raise ValueError(f"{code} requires YYYY-MM-DD") from None
        (future if effective > as_of else complete).append(code)
    if known:
        raise ValueError("Missing decision rows")
    return {
        "as_of": as_of.isoformat(),
        "open": sorted(pending),
        "future": sorted(future),
        "dated_records": sorted(complete),
        "total": len(IDS),
        "authority_verified": False,
        "release_authorized": False,
        "live_enabled": False,
    }


def worksheet() -> str:
    prompts = {}
    for line in (ROOT / "decisions.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("| D"):
            _, key, prompt, _, _ = line.split("|")
            prompts[key.strip().split()[0]] = prompt.strip()
    if set(prompts) != set(IDS):
        raise ValueError("Missing owner prompts")
    cards = []
    for code, row in register().items():
        items = "".join(
            f"<li>{escape(x)}</li>" for x in row["Required evidence"].split(" | ")
        )
        cards.append(f"""<article><small>{code} · {escape(row["Proposed scope"])}</small>
<h2>{escape(row["Subject"])}</h2><p>{escape(prompts[code])}</p>
<ul>{items}</ul></article>""")
    return (
        (ROOT / "owner-review.template.html")
        .read_text(encoding="utf-8")
        .replace("<!-- QUESTIONS -->", "\n".join(cards))
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--template", action="store_true")
    actions.add_argument("--worksheet", action="store_true")
    actions.add_argument("--check", type=Path)
    parser.add_argument("--as-of", type=date.fromisoformat)
    args = parser.parse_args()
    if args.template:
        print(template(), end="")
    elif args.worksheet:
        print(worksheet(), end="")
    elif not args.as_of:
        parser.error("Provide --as-of YYYY-MM-DD for an explicit review date")
    else:
        try:
            with args.check.open(encoding="utf-8-sig", newline="") as source:
                result = check(source, args.as_of)
        except OSError, UnicodeError, csv.Error:
            raise SystemExit("Cannot read the worksheet as UTF-8 CSV") from None
        except ValueError as error:
            raise SystemExit(str(error)) from None
        print(json.dumps(result))


if __name__ == "__main__":
    main()
