"""Create an invented month of campaign statistics with known answers planted in it (fixed seed)."""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

START, DAYS = date(2026, 11, 25), 28
FIELDS = ["date", "offer", "geo", "source", "clicks", "leads", "spend", "revenue"]
# offer, geo, source, clicks per day, conversion, cost per click, payout, planted behaviour
OFFERS = [
    ("Slots Nova", "PL", "Facebook", 900, 0.050, 0.55, 18, "burnout"),
    ("Lucky Wheel", "DE", "TikTok", 650, 0.046, 0.70, 24, "burnout"),
    ("Crash Rocket", "ES", "Google UAC", 420, 0.060, 0.60, 17, "scale"),
    ("Mega Bingo", "IT", "Facebook", 380, 0.055, 0.62, 19, "scale"),
    ("Fruit Spin", "PL", "TikTok", 500, 0.040, 0.45, 13, "spike"),
    ("Royal Cards", "FR", "Google UAC", 40, 0.045, 0.80, 25, "small"),
    ("Dice Club", "PT", "Push", 1400, 0.010, 0.12, 9, "loss"),
    ("Slots Nova", "PT", "Facebook", 700, 0.048, 0.58, 14, "traffic up"),
    ("Mega Bingo", "FR", "Push", 1600, 0.012, 0.11, 11, "traffic down"),
    ("Lucky Wheel", "ES", "Facebook", 620, 0.044, 0.56, 15, "flat"),
    ("Crash Rocket", "DE", "TikTok", 540, 0.042, 0.66, 18, "flat"),
    ("Fruit Spin", "IT", "Google UAC", 480, 0.047, 0.59, 14, "flat"),
]


def shape(kind: str, day: int) -> tuple[float, float]:
    """Return multipliers for clicks and conversion on the given day."""
    if kind == "burnout":
        return 1.0, 1.0 if day < 12 else max(0.4, 1 - 0.045 * (day - 11))
    if kind == "spike":
        return (3.5 if day == 24 else 1.0), 1.0
    if kind == "traffic up":
        return 1.0 if day < 14 else 1 + 0.06 * (day - 13), 1.0
    if kind == "traffic down":
        return 1.0 if day < 14 else 1 - 0.045 * (day - 13), 1.0
    return 1.0, 1.0


def build(seed: int = 11) -> list[dict[str, str]]:
    rng = random.Random(seed)
    rows = []
    for day in range(DAYS):
        for offer, geo, source, clicks, conversion, cpc, payout, kind in OFFERS:
            volume, quality = shape(kind, day)
            n = round(clicks * volume * rng.uniform(0.9, 1.1))
            leads = sum(rng.random() < conversion * quality for _ in range(n))
            rows.append({"date": (START + timedelta(days=day)).isoformat(), "offer": offer, "geo": geo, "source": source,
                         "clicks": str(n), "leads": str(leads), "spend": f"{n * cpc * rng.uniform(0.95, 1.05):.2f}",
                         "revenue": f"{leads * payout:.2f}"})
    return rows


if __name__ == "__main__":
    with (Path(__file__).parent / "campaigns.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(build())
