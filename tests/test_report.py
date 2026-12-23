import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
import accuracy  # noqa: E402
import make_data  # noqa: E402
import report  # noqa: E402

EXPECTED = {"burnout": "вигорання", "scale": "масштабувати", "loss": "збиток", "small": "мало даних"}


def save(path: Path, rows: list[dict[str, str]]) -> Path:
    lines = [",".join(make_data.FIELDS)] + [",".join(r[f] for f in make_data.FIELDS) for r in rows]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


@pytest.fixture(params=range(11, 17))
def month(request, tmp_path):
    rows = make_data.build(request.param)
    groups, skipped = report.load(save(tmp_path / "c.csv", rows))
    assert not skipped
    return rows, {v.name: v for v in report.analyse(groups)}


def test_planted_answers_in_the_published_example():
    groups, _ = report.load(ROOT / "campaigns.csv")
    found = {v.name: v.status for v in report.analyse(groups)}
    assert {n: found[n] for n, k in accuracy.KINDS.items() if k in EXPECTED} == {
        n: EXPECTED[k] for n, k in accuracy.KINDS.items() if k in EXPECTED}


def test_rules_are_right_in_98_percent_of_other_months():
    total, wrong = accuracy.measure(range(500, 525))
    assert wrong.total() / total <= 0.02, wrong


def test_traffic_direction_ignores_a_one_day_spike(month):
    _, found = month
    want = {"traffic up": "росте", "traffic down": "падає"}
    for offer, geo, source, *_, kind in make_data.OFFERS:
        if kind != "small":
            assert found[f"{offer} · {geo} · {source}"].traffic == want.get(kind, "рівно"), kind


def test_weekly_totals_match_the_file(month):
    rows, found = month
    last_week = sorted({r["date"] for r in rows})[-7:]
    spend = sum(float(r["spend"]) for r in rows if r["date"] in last_week)
    assert sum(v.spend for v in found.values()) == pytest.approx(spend)


def test_unreadable_row_is_listed_and_not_counted(tmp_path):
    rows = make_data.build()
    rows[5] = {**rows[5], "leads": "n/a"}
    groups, skipped = report.load(save(tmp_path / "c.csv", rows))
    assert len(skipped) == 1 and skipped[0].startswith("рядок 7:")
    assert sum(len(d) for d in groups.values()) == len(rows) - 1


def test_missing_column_is_named(tmp_path, capsys):
    path = tmp_path / "c.csv"
    path.write_text("date,offer\n2026-12-01,X\n", encoding="utf-8")
    assert report.main(path) == 1
    assert "revenue" in capsys.readouterr().err


def test_late_conversions_look_like_burnout_until_the_last_days_are_skipped(tmp_path):
    rows = make_data.build()
    late = sorted({r["date"] for r in rows})[-3:]
    rows = [{**r, "leads": str(int(r["leads"]) // 10)} if r["date"] in late and r["offer"] == "Crash Rocket" and r["geo"] == "DE" else r for r in rows]
    groups, _ = report.load(save(tmp_path / "c.csv", rows))
    status = lambda g: {v.name: v.status for v in report.analyse(g)}["Crash Rocket · DE · TikTok"]
    assert status(groups) == "вигорання"
    assert status(report.without_last(groups, 3)) != "вигорання"
