import csv
import io
import json
import sys
from datetime import date
from pathlib import Path

import pytest

from scripts.owner_review import IDS, ROOT, check, main, template, worksheet

DAY = date(2026, 12, 29)


def filled() -> list[list[str]]:
    rows = list(csv.reader(io.StringIO(template())))
    for row in rows[1:]:
        row[2:] = [
            "Sample outlet",
            "owner-01",
            "private-proof-" + row[0],
            DAY.isoformat(),
            "v1",
            "Approved",
        ]
    return rows


def encode(rows: list[list[str]]) -> io.StringIO:
    data = io.StringIO()
    csv.writer(data).writerows(rows)
    data.seek(0)
    return data


def test_public_files_are_unfilled_and_current() -> None:
    assert (ROOT / "owner-review-blank.csv").read_text() == template()
    page = worksheet()
    assert (ROOT / "owner-review.html").read_text() == page
    assert page.count("<article>") == 14
    result = check(io.StringIO(template()), DAY)
    assert result["open"] == list(IDS)
    assert not result["release_authorized"]


def test_dates_and_redaction() -> None:
    rows = filled()
    rows[1][5] = "2026-12-30"
    result = check(encode(rows), DAY)
    assert result["dated_records"] == list(IDS[1:])
    assert result["future"] == ["D01"]
    assert "private-proof" not in json.dumps(result)
    result = check(encode(filled()), DAY)
    assert result["dated_records"] == list(IDS)
    for key in ("release_authorized", "authority_verified", "live_enabled"):
        assert result[key] is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        (0, "D02"),
        (0, "D15"),
        (1, "Wrong"),
        (2, "  "),
        (2, "=expression"),
        (3, ""),
        (4, ""),
        (5, "2026-02-29"),
        (5, "20261229"),
        (6, ""),
        (7, "Open"),
        (7, "Enabled"),
    ],
)
def test_bad_evidence(field: int, value: str) -> None:
    rows = filled()
    rows[1][field] = value
    with pytest.raises(ValueError):
        check(encode(rows), DAY)


def test_incomplete_files() -> None:
    for rows in (filled()[:-1], filled()[1:], filled() + [["D01"]]):
        with pytest.raises(ValueError):
            check(encode(rows), DAY)


def test_private_copy_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "private.csv"
    data = encode(filled()).getvalue().encode("utf-8-sig")
    path.write_bytes(data)
    monkeypatch.setattr(
        sys, "argv", ["review", "--check", str(path), "--as-of", DAY.isoformat()]
    )
    main()
    assert path.read_bytes() == data
    assert not json.loads(capsys.readouterr().out)["live_enabled"]
    path.write_bytes(data.replace(b"private-proof-D01", b"private-proof-D01 bad"))
    with pytest.raises(SystemExit) as error:
        main()
    assert "private-proof" not in str(error.value)
