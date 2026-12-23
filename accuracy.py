"""Measure how often the rules name the planted answers, on months the rules were not tuned on."""
from collections import Counter
from datetime import date

import make_data
from report import Day, analyse

EXPECTED = {"burnout": {"вигорання"}, "scale": {"масштабувати"}, "loss": {"збиток"}, "small": {"мало даних"}}
KINDS = {f"{o} · {g} · {s}": k for o, g, s, *_, k in make_data.OFFERS}


def measure(seeds: range) -> tuple[int, Counter]:
    """Return the number of decisions and the wrong ones by kind."""
    total, wrong = 0, Counter()
    for seed in seeds:
        groups: dict[str, list[Day]] = {name: [] for name in KINDS}
        for r in make_data.build(seed):
            groups[f"{r['offer']} · {r['geo']} · {r['source']}"].append(
                Day(date.fromisoformat(r["date"]), int(r["clicks"]), int(r["leads"]), float(r["spend"]), float(r["revenue"])))
        for v in analyse(groups):
            total += 1
            if v.status not in EXPECTED.get(KINDS[v.name], {"без змін", "масштабувати"}):
                wrong[f"{KINDS[v.name]} → {v.status}"] += 1
    return total, wrong


if __name__ == "__main__":
    months = range(1000, 1150)
    decisions, errors = measure(months)
    print(f"{len(months)} місяців, {decisions} рішень, правильних {1 - errors.total() / decisions:.1%}")
    for kind, count in errors.most_common():
        print(f"  {kind}: {count}")
