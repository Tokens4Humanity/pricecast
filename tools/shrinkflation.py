"""Check whether the 10% jump rule sees a price rise hidden by a smaller pack.

Reads shelf prices of the same product in the same store before and after its net
weight changed, and runs the rule on the pack price and on the price per kilo.
Standard library only. See docs/shrinkflation.md for the source, results and limits.
"""

import argparse
import csv
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dieese_forecast import exact_jump  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PRICES = ROOT / "docs" / "shrinkflation-prices.csv"
JUMP = "10"
CENT = Decimal("0.01")


def per_kg(price, grams):
    """Price of one kilogram, unrounded."""
    return price * 1000 / grams


def load(path=PRICES):
    """Read the price rows and check the price-per-kilo column."""
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            row["net_weight_g"] = Decimal(row["net_weight_g"])
            row["pack_price"] = Decimal(row["pack_price"])
            row["price_per_kg"] = Decimal(row["price_per_kg"])
            if row["net_weight_g"] <= 0 or row["pack_price"] <= 0:
                raise ValueError(f"{row['product']} at {row['store']}: weight and price must be positive")
            expected = per_kg(row["pack_price"], row["net_weight_g"]).quantize(CENT, ROUND_HALF_UP)
            if row["price_per_kg"] != expected:
                raise ValueError(
                    f"{row['product']} at {row['store']} on {row['collected']}: "
                    f"price per kilo is {row['price_per_kg']}, expected {expected}"
                )
            rows.append(row)
    return rows


def pairs(rows):
    """Match each product in the same store and address before and after a weight change.

    A store that moved to another address is left out, because it is not the same seller.
    """
    groups = {}
    for row in rows:
        key = (row["product"], row["brand"], row["store"], row["address"])
        groups.setdefault(key, []).append(row)
    matched = []
    for key, found in groups.items():
        found.sort(key=lambda r: r["collected"])
        for before, after in zip(found, found[1:]):
            if before["net_weight_g"] != after["net_weight_g"]:
                matched.append((before, after))
    return sorted(matched, key=lambda p: (p[0]["product"], p[0]["store"]))


def compare(before, after, jump=JUMP):
    """Change in pack price and in price per kilo, and whether each one counts as a jump."""
    kg_before = per_kg(before["pack_price"], before["net_weight_g"])
    kg_after = per_kg(after["pack_price"], after["net_weight_g"])
    return {
        "product": before["product"],
        "brand": before["brand"],
        "store": before["store"],
        "weight": f"{before['net_weight_g']} g to {after['net_weight_g']} g",
        "pack_change": 100 * (after["pack_price"] / before["pack_price"] - 1),
        "kg_change": 100 * (kg_after / kg_before - 1),
        "pack_jump": exact_jump(after["pack_price"], before["pack_price"], jump),
        "kg_jump": exact_jump(kg_after, kg_before, jump),
    }


def summary(results):
    """Count the jumps each series shows, per product."""
    out = {}
    for r in results:
        s = out.setdefault((r["product"], r["brand"]), {"stores": 0, "pack": 0, "kg": 0, "same_price": 0})
        s["stores"] += 1
        s["pack"] += r["pack_jump"]
        s["kg"] += r["kg_jump"]
        s["same_price"] += r["pack_change"] == 0
    return out


def pct(value):
    value = value.quantize(Decimal("0.1"), ROUND_HALF_UP)
    return "0.0%" if value == 0 else f"{value:+}%"


def report(results):
    lines = [
        "| Product | Store | Weight | Pack price | Price per kilo | Jump on pack | Jump per kilo |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in results:
        lines.append(
            f"| {r['product']} ({r['brand']}) | {r['store']} | {r['weight']} | {pct(r['pack_change'])} "
            f"| {pct(r['kg_change'])} | {'yes' if r['pack_jump'] else 'no'} | {'yes' if r['kg_jump'] else 'no'} |"
        )
    lines.append("")
    for (product, brand), s in summary(results).items():
        lines.append(
            f"{product} ({brand}): {s['stores']} stores, price unchanged in {s['same_price']}. "
            f"Jumps of {JUMP}% or more: {s['pack']} on the pack price, {s['kg']} per kilo."
        )
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--prices", type=Path, default=PRICES, help="CSV of shelf prices")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    print(report([compare(b, a) for b, a in pairs(load(args.prices))]))


if __name__ == "__main__":
    main()
