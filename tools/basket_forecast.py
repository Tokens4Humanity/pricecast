"""Forecast the cost of DIEESE's whole basic basket three months ahead.

Forecasts each of the 12 or 13 foods, multiplies by the official quantities and adds them
up. The range and the chance of a 5% rise come from the errors of past forecasts, taken
for all foods of the same month together, because foods rarely miss in the same direction.

With --next-month, it also uses Paraná's farm and wholesale prices of the month after the last
DIEESE price, which are public before DIEESE publishes that month.

Uses the downloads and helpers of tools/dieese_forecast.py. Needs `requirements-v2.txt`.
See docs/whole-basket.md.
"""

import argparse
import csv
from datetime import date, datetime, timezone
import math
from pathlib import Path
import statistics
import warnings

import dieese_forecast as v2

H = v2.H
FOODS = v2.COLS[1:]
FIELDS = ["made", "month", "product", "price", "warning", "q10", "q90", "prob_rise_5pct"]
MIN_PAST = 24
WARN_AT = 0.3  # chance of a 5% rise
SOURCES = ["bcb-3698-usdbrl.json", "sh95recebido.xls", "sh95atacado.xls", "pmrp.xls", "pmva.xls"]

# Official monthly quantities (Decree-Law 399 of 1938) in the units DIEESE prices:
# kg, litres of milk, dozens of bananas and 900 ml bottles of oil. Order follows FOODS.
QUANTITIES = {
    "southeast": (6.0, 7.5, 4.5, 3.0, 1.5, 6.0, 9.0, 6.0, 0.6, 7.5, 3.0, 1.0, 0.75),
    "northeast": (4.5, 6.0, 4.5, 3.6, 3.0, 0.0, 12.0, 6.0, 0.3, 7.5, 3.0, 1.0, 0.75),
    "south": (6.6, 7.5, 4.5, 3.0, 1.5, 6.0, 9.0, 6.0, 0.6, 7.5, 3.0, 1.2, 0.75),
}
REGIONS = {
    "southeast": ["Belo Horizonte", "Brasília", "Goiânia", "Rio de Janeiro", "São Paulo", "Vitória"],
    "northeast": ["Aracaju", "Belém", "Fortaleza", "João Pessoa", "Natal", "Recife", "Salvador"],
    "south": ["Curitiba", "Florianópolis", "Porto Alegre"],
}
CITIES = {v2.slugify(name): (name, region) for region, names in REGIONS.items() for name in names}

# Foods are fitted in groups that share the same inputs. The number is the ridge penalty.
GROUPS = (
    (v2.MAIN, 10.0),
    (["Feijão", "Tomate", "Batata", "Leite", "Banana"], 20.0),
    (["Pão", "Farinha", "Manteiga"], 15.0),
)
CHAIN = {
    **v2.CHAIN,
    "Feijão": ("FEIJÃO COR", "Feijao de cor", "FEIJÃO COR", "Feijao cores"),
    "Leite": ("LEITE", "Leite", None, None),
    "Tomate": ("TOMATE", "Tomate", None, None),
    "Banana": ("BANANA NANICA CATURRA", "Banana nanica", None, None),
    "Pão": ("TRIGO", "Trigo", None, None),
    "Farinha": ("TRIGO", "Trigo", None, None),
    "Manteiga": ("LEITE", "Leite", "MANTEIGA EXTRA", "Manteiga extra"),
}
POTATO = {"Batata": ("BATATA LISA", "Batata lisa", None, None)}  # read only with --next-month
WORLD_BANK = {**v2.WORLD_BANK, "Pão": "Wheat, US HRW", "Farinha": "Wheat, US HRW"}


def quantities(city):
    """Return {food: quantity} for one city, without the foods its basket leaves out."""
    if city not in CITIES:
        raise SystemExit(f"error: no basket for {city!r}. Choose one of: {', '.join(sorted(CITIES))}")
    return {f: q for f, q in zip(FOODS, QUANTITIES[CITIES[city][1]]) if q}


def seasonal_guess(prices, i):
    """Today's price plus the average change over the same three months in earlier years."""
    changes = [
        math.log(prices[k + H] / prices[k]) for k in range(i - 12, -1, -12) if prices[k] and prices[k + H]
    ]
    if len(changes) < 5 or not prices[i]:
        return None
    return prices[i] * math.exp(statistics.fmean(changes))


def check_made(made, last_month):
    """Refuse a forecast date from before the last month of prices was complete."""
    if str(made)[:7] <= last_month:
        raise SystemExit(f"error: --made {made} is too early for a forecast that uses prices of {last_month}")


def check_made_next_month(made, last_month):
    """Refuse a --next-month forecast dated before the following month was nearly complete."""
    year, month = map(int, last_month.split("-"))
    first = f"{year + month // 12}-{month % 12 + 1:02d}-25"
    if str(made) < first:
        raise SystemExit(f"error: --next-month needs Paraná's prices of {first[:7]}. Run it from {first} on")


def check_next_prices(gaps, last_month):
    """Refuse a --next-month forecast without the new prices. Potato often has none from August to October."""
    if set(gaps) - {"Batata"}:
        raise SystemExit(
            f"error: Paraná's files have no price after {last_month} for {', '.join(gaps)}. "
            "Download them again, or run without --next-month"
        )
    if gaps:
        print(f"Paraná's files do not show how potato changed after {last_month}. The forecast takes it as unchanged")


def check_latest_month(row, qty, where):
    """Refuse a last month with a missing price, or whose foods do not add up to DIEESE's total."""
    gaps = [f for f in [*qty, "Cesta"] if not row[f]]
    if gaps:
        raise SystemExit(f"error: {where} has no price for: {', '.join(gaps)}")
    total = sum(q * row[f] for f, q in qty.items())
    if abs(total - row["Cesta"]) > 0.10:
        raise SystemExit(
            f"error: the foods in {where} add up to R$ {total:.2f}, but DIEESE's total is R$ {row['Cesta']:.2f}. "
            "Is the file named after the right city?"
        )


def simulate(foods, past_errors, qty):
    """Basket totals if each past month's food errors, kept together, happened again."""
    return [sum(qty[f] * foods[f] * math.exp(errors[f]) for f in qty) for errors in past_errors]


def next_changes(prices, idx):
    """Change of a log price from each month to the next, missing where either month is missing."""
    return prices.reindex(idx + 1).to_numpy() - prices.reindex(idx).to_numpy()


def _features(shelf, qty, data_dir, ml, next_month=False):
    np, pd = ml["np"], ml["pd"]
    idx = shelf.index
    months = pd.period_range(idx[0], idx[-1] + 1, freq="M") if next_month else idx
    chain = CHAIN | POTATO if next_month and "Batata" in qty else CHAIN
    com, farm, whole, robusta = v2._load_upstream_ml(data_dir, months, ml, WORLD_BANK, chain, not next_month)
    angle = 2 * np.pi * idx.month.values / 12
    z, log = v2._rolling_z_series, np.log
    inputs, target = {}, {}
    for food in qty:
        p = log(shelf[food].ffill(limit=2))
        x = {"own1": p.diff(), "own3": p.diff(3)}
        if food not in v2.MAIN:
            x |= {"own_z": z(p), "sin": np.sin(angle), "cos": np.cos(angle)}
        if food == "Batata":  # Paraná has no potato price in the off-season
            x |= dict.fromkeys(["farm1", "farm3", "farmgap", "whole1", "whole3", "wholegap"], 0.0)
        else:
            f, w = log(farm[food]), log(whole[food])
            x |= {"farm1": f.diff(), "farm3": f.diff(3), "farmgap": z(p - f)}
            if food in GROUPS[2][0]:
                up = w if food == "Manteiga" else log(com[food])
                x |= {"up3": up.diff(3), "upgap": z(p - up)}
            elif food in v2.MAIN or CHAIN[food][2]:
                x |= {"whole1": w.diff(), "whole3": w.diff(3), "wholegap": z(p - w)}
            else:
                x |= dict.fromkeys(["whole1", "whole3", "wholegap"], 0.0)
        if food in v2.MAIN:
            c = log(com[food])
            if food == "Café":
                c = 0.5 * c + 0.5 * log(robusta)
            x |= {"com3": c.diff(3), "gap": z(p - c)}
        if next_month:
            x["farm_next"] = next_changes(log(farm[food].astype(float)), idx)
            x["whole_next"] = next_changes(log(whole[food].astype(float)), idx) if chain[food][2] else 0.0
        inputs[food] = pd.DataFrame(x, index=idx)
        target[food] = log(shelf[food]).shift(-H) - log(shelf[food])
    return inputs, target


def _ridge(X, y, x0, penalty, np):
    mu, sd = X.mean(0), np.maximum(X.std(0), 1e-12)
    Z = (X - mu) / sd
    b = np.linalg.solve(Z.T @ Z + penalty * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
    return y.mean() + ((x0 - mu) / sd) @ b


def _forecast_month(i, prices, inputs, target, ml):
    """Forecast every food from month i, trained only on outcomes known by then."""
    warnings.filterwarnings("ignore")
    np, pd = ml["np"], ml["pd"]
    out = {}
    for group, penalty in GROUPS:
        foods = [f for f in inputs if f in group]  # the row order changes the random forest
        train = {f: inputs[f].assign(y=target[f]).iloc[: i - H + 1].dropna() for f in foods}
        own = {}
        for f in foods:
            cols = [c for c in inputs[f] if train[f][c].std() > 1e-9]
            X, y, x0 = train[f][cols].values, train[f].y.values, inputs[f][cols].iloc[i].values
            mu, sd = X.mean(0), np.maximum(X.std(0), 1e-12)
            median = ml["QuantileRegressor"](quantile=0.5, alpha=0.01, solver="highs").fit((X - mu) / sd, y)
            own[f] = [_ridge(X, y, x0, penalty, np), median.predict(((x0 - mu) / sd)[None])[0]]
        pooled = pd.concat(train.values())
        X, y = pooled.drop(columns="y").values, pooled.y.values
        now = np.array([inputs[f].iloc[i].values for f in foods])
        forest = ml["RandomForestRegressor"](150, min_samples_leaf=5, max_features=1 / 3, random_state=0)
        boosted = ml["HistGradientBoostingRegressor"](
            max_iter=100, learning_rate=0.05, max_leaf_nodes=8, min_samples_leaf=30, random_state=0
        )
        for f, a, b in zip(foods, forest.fit(X, y).predict(now), boosted.fit(X, y).predict(now)):
            out[f] = float(prices[f].iloc[i] * math.exp(np.mean([*own[f], a, b])))
    return out


def run_city(city_html, data_dir, city=None, n_jobs=-1, next_month=False):
    """Repeat past basket forecasts and add the next one, whose `actual` is None.

    Months are target months. Upstream series are as published today, so later revisions
    are not undone. The range needs two years of earlier errors and is None before that.
    With `next_month`, each forecast also knows Paraná's prices of the month after `made`.
    """
    ml = v2._require_ml()
    np, pd = ml["np"], ml["pd"]
    qty = quantities(city or Path(city_html).stem)
    for path in (Path(city_html), *(Path(data_dir) / name for name in SOURCES)):
        if not path.is_file():
            raise SystemExit(f"error: {path} not found. Run `python tools/dieese_forecast.py fetch` first.")
    parsed = v2.parse_dieese_html(Path(city_html).read_text(encoding="utf-8", errors="replace"))
    # DIEESE lists a month before publishing it, with '-' in every column.
    parsed = {m: row for m, row in parsed.items() if any(v is not None for v in row.values())}
    if not parsed:
        raise SystemExit(f"No DIEESE price rows found in {city_html}")
    check_latest_month(parsed[max(parsed)], qty, f"{city_html} for {max(parsed)}")
    shelf = pd.DataFrame.from_dict(parsed, orient="index").astype(float)
    shelf.index = pd.PeriodIndex(shelf.index, freq="M")
    shelf = shelf.reindex(pd.period_range(shelf.index[0], shelf.index[-1], freq="M"))
    idx = shelf.index
    inputs, target = _features(shelf, qty, data_dir, ml, next_month)
    gaps = []
    if next_month:  # a month without a price counts as no change
        new = ["farm_next", "whole_next"]
        gaps = [food for food in qty if inputs[food][new].iloc[-1].isna().any()]
        for x in inputs.values():
            x[new] = x[new].fillna(0.0)
    prices = shelf.ffill(limit=2)

    def missing(i):
        return [f for f in qty if inputs[f].iloc[i].isna().any()]

    if missing(len(idx) - 1):
        raise SystemExit(
            f"error: {city_html} ends in {idx[-1]}, but the prices behind these foods are incomplete "
            f"for that month: {', '.join(missing(len(idx) - 1))}. A source file may be out of date."
        )
    # Outcomes known at month i, for the food with the fewest.
    known = [inputs[f].notna().all(axis=1) & target[f].notna() for f in qty]
    known = pd.concat(known, axis=1).cumsum().min(axis=1).shift(H, fill_value=0)
    todo = [i for i in range(len(idx)) if (idx[i] + H).year >= 2009 and not missing(i) and known.iloc[i] >= MIN_PAST]
    if not todo or todo[-1] != len(idx) - 1:
        raise SystemExit(f"error: {city_html} has too little history for a forecast")
    forecasts = ml["joblib"].Parallel(n_jobs=n_jobs)(
        ml["joblib"].delayed(_forecast_month)(i, prices, inputs, target, ml) for i in todo
    )
    total = [None if math.isnan(v) else float(v) for v in shelf["Cesta"]]
    rows, errors = [], {}
    for i, foods in zip(todo, forecasts):
        # Errors are known only once the target month has been published.
        past = [e for k, e in errors.items() if k <= i]
        if i + H < len(idx) and total[i] and total[i + H]:
            e = {f: math.log(shelf[f].iloc[i + H] / foods[f]) for f in qty}
            if not any(math.isnan(v) for v in e.values()):
                errors[i + H] = e
        row = {
            "made": str(idx[i]),
            "target": str(idx[i] + H),
            "today": total[i],
            "year_ago": total[i + H - 12] if i + H >= 12 else None,
            "seasonal": seasonal_guess(total, i),
            "forecast": sum(qty[f] * foods[f] for f in qty),
            "actual": total[i + H] if i + H < len(idx) else None,
            "q10": None,
            "q90": None,
            "prob": None,
            "changes": {f: qty[f] * (foods[f] - float(prices[f].iloc[i])) for f in qty},
        }
        if len(past) >= MIN_PAST and total[i]:
            totals = simulate(foods, past, qty)
            row["q10"], row["q90"] = (float(q) for q in np.quantile(totals, [0.1, 0.9]))
            row["prob"] = statistics.fmean(t >= 1.05 * total[i] for t in totals)
        rows.append(row)
    rows[-1]["gaps"] = gaps
    return rows


def backtest_report(rows, first="2015-01", first_range="2017-01"):
    """Compare past forecasts with three simple guesses on the same months, as Markdown."""
    rows = [r for r in rows if r["target"] >= first and r["actual"] and r["today"] and r["seasonal"] and r["year_ago"]]
    if not rows:
        return "No past forecasts to score."
    year, month = map(int, rows[-1]["target"].split("-"))
    start = f"{year - 1}-{month + 1:02d}" if month < 12 else f"{year}-01"
    recent = [r for r in rows if r["target"] >= start]
    out = [
        "| Average miss | Months | This forecast | Today's basket | Usual seasonal change | Same month last year |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for label, part in (("All", rows), ("Latest year", recent)):
        misses = (
            f"{statistics.fmean(abs(r[k] / r['actual'] - 1) for r in part) * 100:.2f}%"
            for k in ("forecast", "today", "seasonal", "year_ago")
        )
        out.append(f"| {label} ({part[0]['target']} to {part[-1]['target']}) | {len(part)} | {' | '.join(misses)} |")
    out.append("")
    for label, part in (("All", rows), ("Latest year", recent)):
        low, high = v2.bootstrap_gain(part)
        out.append(f"{label}: gain over today's basket, 90% interval {low:+.2f} to {high:+.2f} points.")
    scored = [r for r in rows if r["prob"] is not None and r["target"] >= first_range]
    if not scored:
        return "\n".join([*out, "Too few past forecasts to score the range and the warnings."])
    inside = statistics.fmean(r["q10"] <= r["actual"] <= r["q90"] for r in scored) * 100
    out.append(f"80% range covered {inside:.1f}% of {len(scored)} baskets.")
    rises = [v2.exact_jump(r["actual"], r["today"], "5") for r in scored]
    out += ["", "| Warning rule | Warnings | Right | Rises of 5% or more |", "| --- | ---: | ---: | ---: |"]
    for threshold in (0.3, 0.5):
        warned = [rise for r, rise in zip(scored, rises) if r["prob"] >= threshold]
        out.append(f"| P >= {threshold:.0%} | {len(warned)} | {sum(warned)} | {sum(rises)} |")
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("cmd", choices=["forecast", "backtest"])
    parser.add_argument("city_html", nargs="+", help="Files saved by `dieese_forecast.py fetch`, named after the city")
    parser.add_argument("--data-dir", default="prices/dieese-v2", help="Folder with Deral/BCB/World Bank files")
    today = datetime.now(timezone.utc).date()
    parser.add_argument("--made", type=date.fromisoformat, default=today, help="Date of the forecast, YYYY-MM-DD")
    parser.add_argument(
        "--next-month",
        action="store_true",
        help="Also use Paraná's prices of the month after the last DIEESE price (from day 25 of that month on)",
    )
    parser.add_argument("--out", help="CSV for the forecasts, readable by tools/score_forecasts.py")
    args = parser.parse_args(argv)
    if args.out and args.cmd == "backtest":
        parser.error("--out only works with forecast")
    output = []
    for path in args.city_html:
        name = CITIES[Path(path).stem][0] if Path(path).stem in CITIES else path
        rows = run_city(path, args.data_dir, next_month=args.next_month)
        if args.cmd == "backtest":
            print(f"## {name}\n\n{backtest_report(rows)}\n")
            continue
        r = rows[-1]
        check_made(args.made, r["made"])
        if args.next_month:
            check_made_next_month(args.made, r["made"])
            check_next_prices(r["gaps"], r["made"])
        if r["prob"] is None:
            raise SystemExit(f"error: {path} has too little history for a range")
        output.append(
            {
                "made": args.made,
                "month": r["target"],
                "product": f"Basic basket, {name}",
                "price": f"{r['forecast']:.2f}",
                "warning": "yes" if r["prob"] >= WARN_AT else "no",
                "q10": f"{r['q10']:.2f}",
                "q90": f"{r['q90']:.2f}",
                "prob_rise_5pct": f"{r['prob']:.3f}",
            }
        )
        top = sorted(r["changes"].items(), key=lambda c: -abs(c[1]))[:3]
        print(
            f"{name}: R$ {r['today']:.2f} in {r['made']}, R$ {r['forecast']:.2f} in {r['target']} "
            f"(80% range {r['q10']:.2f} to {r['q90']:.2f}, chance of a 5% rise {r['prob']:.0%}). "
            f"Largest changes: {', '.join(f'{f} {c:+.2f}' for f, c in top)}"
        )
    if args.out and output:
        with open(args.out, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
