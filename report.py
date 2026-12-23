"""Turn a CSV of campaign statistics into a report: what grows, what burns out, what can be scaled.

Usage: python report.py campaigns.csv [--skip-last DAYS]
"""
import argparse
import csv
import math
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import median

COLUMNS = {"date", "offer", "geo", "source", "clicks", "leads", "spend", "revenue"}
TRAFFIC_CHANGE = 0.20      # median daily clicks, last week against the week before
BURNOUT_DROP = 0.25        # conversion, last week against two weeks before
BURNOUT_Z = 3.0            # how far the drop must be outside of chance
LOSS_ROI = -0.10           # over two weeks, so that one weak week does not stop an offer
SCALE_ROI = 0.30
SCALE_PROFIT_DAYS = 6      # of the last 7
MIN_LEADS = 30             # below this a week is too small to judge
BARS = "▁▂▃▄▅▆▇█"
ORDER = ["вигорання", "масштабувати", "збиток", "без змін", "мало даних"]
STEPS = {
    "вигорання": "змінити креативи або знизити бюджет, перевірити за 3 дні",
    "масштабувати": "підняти бюджет на 20 %, стежити за ROI щодня",
    "збиток": "зупинити або переглянути ставку",
    "без змін": "не чіпати",
    "мало даних": "висновків не робити, добрати трафік",
}


@dataclass(frozen=True)
class Day:
    day: date
    clicks: int
    leads: int
    spend: float
    revenue: float


@dataclass(frozen=True)
class Verdict:
    name: str
    status: str
    traffic: str
    spend: float
    profit: float
    roi: float
    conversion: float
    change: float
    line: str


def load(path: Path) -> tuple[dict[str, list[Day]], list[str]]:
    """Group days by offer, country and source. Rows that cannot be read are returned, not guessed."""
    groups, skipped = defaultdict(list), []
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = COLUMNS - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"немає колонок: {', '.join(sorted(missing))}")
        for number, row in enumerate(reader, 2):
            try:
                day = Day(date.fromisoformat(row["date"]), int(row["clicks"]), int(row["leads"]),
                          float(row["spend"]), float(row["revenue"]))
            except (TypeError, ValueError) as err:
                skipped.append(f"рядок {number}: {err}")
                continue
            groups[f"{row['offer']} · {row['geo']} · {row['source']}"].append(day)
    return dict(groups), skipped


def conversion(days: list[Day]) -> float:
    clicks = sum(d.clicks for d in days)
    return sum(d.leads for d in days) / clicks if clicks else 0.0


def return_on(days: list[Day]) -> float:
    spend = sum(d.spend for d in days)
    return sum(d.revenue for d in days) / spend - 1 if spend else 0.0


def z_score(before: list[Day], after: list[Day]) -> float:
    """Two-proportion z-score: negative when conversion went down."""
    n1, n2 = sum(d.clicks for d in before), sum(d.clicks for d in after)
    if not n1 or not n2:
        return 0.0
    pooled = conversion(before + after)
    spread = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    return (conversion(after) - conversion(before)) / spread if spread else 0.0


def traffic_trend(before: list[Day], after: list[Day]) -> str:
    """Medians, so that a single day with a spike does not look like growth."""
    if not before or not after:
        return "невідомо"
    ratio = median(d.clicks for d in after) / max(1, median(d.clicks for d in before)) - 1
    return "росте" if ratio >= TRAFFIC_CHANGE else "падає" if ratio <= -TRAFFIC_CHANGE else "рівно"


def sparkline(values: list[float]) -> str:
    top = max(values, default=0) or 1
    return "".join(BARS[min(7, int(v / top * 7.99))] for v in values)


def without_last(groups: dict[str, list[Day]], days: int) -> dict[str, list[Day]]:
    """Drop the most recent days, whose conversions have not all arrived yet."""
    if days <= 0 or not groups:
        return groups
    end = max(d.day for g in groups.values() for d in g) - timedelta(days=days)
    kept = {name: [d for d in g if d.day <= end] for name, g in groups.items()}
    return {name: g for name, g in kept.items() if g}


def judge(name: str, days: list[Day], last: date) -> Verdict:
    week = lambda back: [d for d in days if last - timedelta(days=7 * back + 6) <= d.day <= last - timedelta(days=7 * back)]
    w4, w3, w2 = week(0), week(1), week(2)
    spend, revenue, roi = sum(d.spend for d in w4), sum(d.revenue for d in w4), return_on(w4)
    change = conversion(w4) / conversion(w2) - 1 if conversion(w2) else 0.0
    if sum(d.leads for d in w4) < MIN_LEADS:
        status = "мало даних"
    elif change <= -BURNOUT_DROP and z_score(w2, w4) <= -BURNOUT_Z and conversion(w4) < conversion(w3) < conversion(w2):
        status = "вигорання"
    elif return_on(w3 + w4) <= LOSS_ROI:
        status = "збиток"
    elif roi >= SCALE_ROI and sum(d.revenue > d.spend for d in w4) >= SCALE_PROFIT_DAYS:
        status = "масштабувати"
    else:
        status = "без змін"
    daily = [conversion([d]) for d in sorted(days, key=lambda d: d.day)]
    return Verdict(name, status, traffic_trend(w3, w4), spend, revenue - spend, roi, conversion(w4), change, sparkline(daily))


def analyse(groups: dict[str, list[Day]]) -> list[Verdict]:
    if not groups:
        raise ValueError("немає жодного придатного рядка")
    last = max(d.day for days in groups.values() for d in days)
    found = [judge(name, days, last) for name, days in groups.items()]
    return sorted(found, key=lambda v: (ORDER.index(v.status), -v.spend))


def money(value: float) -> str:
    return f"{value:,.0f}".replace(",", " ")


def render(groups: dict[str, list[Day]], found: list[Verdict], skipped: list[str]) -> str:
    last = max(d.day for days in groups.values() for d in days)
    named = lambda s: ", ".join(v.name for v in found if v.status == s) or "немає"
    spend, profit = sum(v.spend for v in found), sum(v.profit for v in found)
    lines = [f"# Звіт по оферах, {last - timedelta(days=6):%d.%m}–{last:%d.%m.%Y}", "",
             f"Витрати за тиждень {money(spend)}, прибуток {money(profit)}, ROI {profit / spend if spend else 0:.0%}.", "",
             f"- **Вигорають:** {named('вигорання')}.", f"- **Можна масштабувати:** {named('масштабувати')}.",
             f"- **У збитку:** {named('збиток')}.", f"- **Мало даних для висновку:** {named('мало даних')}.", "",
             "| Офер · країна · джерело | Стан | Трафік | Витрати | Прибуток | ROI | CR | CR до позаминулого тижня | CR по днях | Що робити |",
             "|---|---|---|--:|--:|--:|--:|--:|---|---|"]
    lines += [f"| {v.name} | {v.status} | {v.traffic} | {money(v.spend)} | {money(v.profit)} | {v.roi:.0%} | {v.conversion:.1%} | "
              f"{v.change:+.0%} | {v.line} | {STEPS[v.status]} |" for v in found]
    lines += ["", "## За яким правилом", "",
              f"- **Вигорання:** CR падає два тижні поспіль, разом на {BURNOUT_DROP:.0%} або більше, і це не випадковість (z нижче −{BURNOUT_Z:.0f}).",
              f"- **Збиток:** ROI за два тижні {LOSS_ROI:.0%} або нижче; один слабкий тиждень збитком не вважається.",
              f"- **Масштабувати:** ROI від {SCALE_ROI:.0%}, у плюсі щонайменше {SCALE_PROFIT_DAYS} із 7 днів, ознак вигорання немає.",
              f"- **Трафік росте або падає:** медіана кліків за день змінилась на {TRAFFIC_CHANGE:.0%} або більше; один день зі сплеском за ріст не рахується.",
              f"- **Мало даних:** менше {MIN_LEADS} лідів за тиждень.", "",
              "Пороги стоять на початку `report.py`; на справжніх даних їх треба погодити з командою.", ""]
    if skipped:
        lines += [f"## Непрочитані рядки: {len(skipped)}", "", *[f"- {s}" for s in skipped[:20]], ""]
    return "\n".join(lines)


def main(source: Path, skip_last: int = 0) -> int:
    try:
        groups, skipped = load(source)
        groups = without_last(groups, skip_last)
        found = analyse(groups)
    except (OSError, ValueError) as err:
        print(f"Не вдалося зробити звіт: {err}", file=sys.stderr)
        return 1
    text = render(groups, found, skipped)
    source.with_name("report.md").write_text(text, encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Звіт по оферах з одного CSV")
    parser.add_argument("source", type=Path, nargs="?", default=Path("campaigns.csv"))
    parser.add_argument("--skip-last", type=int, default=0, help="скільки останніх днів відкинути, якщо конверсії доходять із затримкою")
    args = parser.parse_args()
    sys.exit(main(args.source, args.skip_last))
