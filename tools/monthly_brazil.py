"""Record each new month's Brazil forecasts with one command.

    python tools/monthly_brazil.py
    python tools/monthly_brazil.py --rehearse DIR [--through YYYY-MM]

Downloads every source again. If DIEESE has published a month without a record, writes the
whole-basket forecast of 16 capitals and the v2 forecast of five foods in each of them,
three months ahead. A record is written once and never changed. It works from the 12th to
the end of the month after the last month of prices. --rehearse does the same work under
DIR on any day. Needs `requirements-v2.txt`.
"""

import argparse
import csv
import math
import os
import re
import shutil
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

import basket_forecast as basket
import dieese_forecast as v2
import scoreboard

ROOT = Path(__file__).resolve().parents[1]
FORECASTS = ROOT / "forecasts"
WORLD_BANK_PAGE = "https://www.worldbank.org/en/research/commodity-markets"
PINK_LINK = r"https://thedocs\.worldbank\.org/[^\"'\s<>]*CMO-Historical-Data-Monthly\.xlsx"
AGENT = {"User-Agent": "Mozilla/5.0 (compatible; PriceCast)"}  # The World Bank refuses Python's own.
WAIT = 5  # Seconds between tries of a download.


def utc_today():
    return datetime.now(timezone.utc).date()


# --- Downloads --------------------------------------------------------------


def attempt(action):
    return scoreboard.attempt(action, wait=WAIT)


def download_cities(data_dir, end):
    """Return {city: (file, {month: prices})} with a fresh DIEESE page for each capital."""
    listed, products = attempt(lambda: v2.list_dieese_capitals(only_pre2005=False))
    ids = {v2.slugify(name): city_id for city_id, name, _ in listed}
    if missing := sorted(set(basket.CITIES) - set(ids)):
        raise ValueError(f"DIEESE does not list: {', '.join(missing)}")
    pages = {}
    for city in sorted(basket.CITIES):

        def download():
            path = v2.fetch_city_html(ids[city], products, data_dir / f"{city}.html", end=end)
            prices = v2.parse_dieese_html(path.read_text(encoding="utf-8", errors="replace"))
            if not prices:
                raise ValueError(f"DIEESE sent a page without prices for {city}")
            return path, prices

        pages[city] = attempt(download)
    return pages


def get(url):
    with urlopen(Request(url, headers=AGENT), timeout=120) as reply:
        return reply.read()


def download_pink_sheet(data_dir, today):
    """Save the World Bank's monthly prices under the name dieese_forecast.py looks for."""
    try:
        link = attempt(lambda: re.search(PINK_LINK, get(WORLD_BANK_PAGE).decode("utf-8", "replace"))[0])
    except ValueError as error:
        from world_inputs import PINK as link  # Needs numpy and pandas.

        print(f"warning: no link on the World Bank page ({error}), using the last known one", file=sys.stderr)

    def download():
        data = get(link)
        if not data.startswith(b"PK"):
            raise ValueError("the World Bank did not send a spreadsheet")
        return data

    path = data_dir / f"worldbank-pink-sheet-{today:%Y-%m}.xlsx"
    path.write_bytes(attempt(download))
    newest = max(data_dir.glob("worldbank-pink-sheet-*.xlsx"))
    if newest != path:
        raise ValueError(f"{newest} would be read instead of the file just downloaded. Remove it")


# --- Checks -----------------------------------------------------------------


def data_month(pages):
    """The latest month with prices, which must be the same in every capital."""
    months = {}
    for city, (_, prices) in pages.items():
        months.setdefault(max(prices), []).append(city)
    if len(months) > 1:
        found = "; ".join(f"{month}: {', '.join(cities)}" for month, cities in sorted(months.items()))
        raise ValueError(f"the capitals end in different months ({found}). Nothing was written")
    return next(iter(months))


def read_deral(data_dir):
    """Return the cells of the two Deral files with this year's prices."""
    import pandas as pd

    return {
        name: next(iter(pd.read_excel(data_dir / f"{name}.xls", sheet_name=None, header=None).values())).values.tolist()
        for name in ("pmrp", "pmva")
    }


def positive(value):
    try:
        return 0 < float(value) < math.inf
    except (TypeError, ValueError):
        return False


def stale_series(tables, month):
    """Return the Deral series without a price for `month`.

    The forecasters fill such a gap with an older price and say nothing.
    """
    label = f"{v2.MES[int(month[5:]) - 1]}/{month[2:4]}"
    wanted = {
        "pmrp": {chain[1] for chain in basket.CHAIN.values()},
        "pmva": {chain[3] for chain in basket.CHAIN.values() if chain[3]},
    }
    stale = []
    for name, products in wanted.items():
        rows = tables[name]
        header = next((r for r in rows if "Produto" in [str(x).strip() for x in r]), [])
        cells = [str(x).strip() for x in header]
        for product in sorted(products):
            row = next((r for r in rows if any(str(x).strip().startswith(product) for x in r[:3])), None)
            if row is None or label not in cells or not positive(row[cells.index(label)]):
                stale.append(f"{product} ({name}.xls)")
    return stale


def check_output(path, target, count):
    """Refuse a file that is incomplete or holds a price that is not a positive number."""
    with open(path, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != count:
        raise ValueError(f"{path.name} has {len(rows)} forecasts instead of {count}")
    for row in rows:
        if row["month"] != target:
            raise ValueError(f"{path.name} forecasts {row['month']} instead of {target}")
        for column in ("price", "q10", "q50", "q90"):
            if column in row and not positive(row[column]):
                raise ValueError(f"{path.name}: {row['product']} has {column} {row[column]!r}")


# --- Recording --------------------------------------------------------------


def publish(work, out, names):
    """Move the finished files into place. Take them back if one cannot be moved."""
    out.mkdir(parents=True, exist_ok=True)
    if taken := [name for name in names if os.path.lexists(out / name)]:
        raise ValueError(f"{out / taken[0]} appeared while computing. Nothing was written")
    moved = []
    try:
        for name in names:
            moved.append(out / name)
            shutil.move(work / name, out / name)
    except BaseException:
        for path in moved:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)
        raise


def record(out, data_dir, today, through=None, rehearsal=False):
    data_dir.mkdir(parents=True, exist_ok=True)
    pages = download_cities(data_dir, through or f"{today:%m%Y}")
    month = data_month(pages)
    target = scoreboard.shift(month, v2.H)
    basket_name, folder_name = f"brazil-{target}-basket.csv", f"brazil-{target}"
    found = [out / name for name in (folder_name, basket_name) if os.path.lexists(out / name)]
    if len(found) == 1:
        raise ValueError(
            f"the record for {target} is incomplete: only {found[0]} exists. "
            "If it was never committed, remove it and run again"
        )
    if found:
        print(f"{out / basket_name} exists. {target} is already recorded, so nothing to do.")
        return
    following = scoreboard.shift(month, 1)
    release = date.fromisoformat(f"{following}-{scoreboard.RELEASE_DAY['dieese']:02}")
    if not rehearsal and today < release:
        raise ValueError(
            f"today is {today}. The scoreboard dates the prices for {month} to {release}, "
            f"so a forecast made earlier could not be scored fairly. Run again from {release}"
        )
    if not rehearsal and f"{today:%Y-%m}" > following:
        raise ValueError(
            f"the latest prices are for {month} and today is {today}. "
            f"A forecast for {target} made now would not be 90 days ahead"
        )
    for city, (_, prices) in pages.items():
        basket.check_latest_month(prices[month], basket.quantities(city), f"{city} for {month}")

    attempt(lambda: v2.fetch_upstream(data_dir))
    download_pink_sheet(data_dir, today)
    if stale := stale_series(read_deral(data_dir), month):
        raise ValueError(f"Deral has no price for {month} yet: {', '.join(stale)}. Nothing was written")

    made = today.isoformat()
    with tempfile.TemporaryDirectory(dir=data_dir) as temporary:
        work = Path(temporary)
        files = [str(path) for path, _ in pages.values()]
        arguments = ["forecast", *files, "--data-dir", str(data_dir), "--made", made]
        basket.main([*arguments, "--out", str(work / basket_name)])
        check_output(work / basket_name, target, len(pages))
        (work / folder_name).mkdir()
        for city, (path, _) in pages.items():
            print(f"v2 forecast for {city}", flush=True)
            csv_path = work / folder_name / f"{city}.csv"
            rows = v2.forecast_city_v2(path, data_dir, made_date=made)
            # The records on file list the foods in this order, not the order of the model.
            v2.write_score_csv(csv_path, sorted(rows, key=lambda row: list(v2.ENGLISH.values()).index(row["product"])))
            check_output(csv_path, target, len(v2.MAIN))
        # The folder goes first. The basket file is the last sign of a complete record.
        publish(work, out, [folder_name, basket_name])
    print(f"Recorded the forecasts for {target} in {out}, from prices up to {month}.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rehearse", type=Path, metavar="DIR", help="write under DIR instead of forecasts/")
    parser.add_argument(
        "--through", type=v2.dieese_month, metavar="YYYY-MM", help="with --rehearse: last month of shelf prices"
    )
    parser.add_argument("--data-dir", type=Path, default=ROOT / "prices/monthly-brazil", help="download folder")
    args = parser.parse_args(argv)
    if args.through and args.rehearse is None:
        parser.error("--through only works with --rehearse")
    out = FORECASTS
    if args.rehearse is not None:
        out = args.rehearse.resolve()
        if out.is_relative_to(FORECASTS.resolve()):
            parser.error("--rehearse cannot write under forecasts/")
    try:
        record(out, args.data_dir, utc_today(), args.through, rehearsal=args.rehearse is not None)
    except (OSError, ValueError) as error:
        sys.exit(f"error: {error}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
