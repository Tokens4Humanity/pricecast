"""Offline tests for tools/basket_forecast.py. Every price here is invented."""

import contextlib
import csv
import io
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import basket_forecast as bf
import dieese_forecast as df
import score_forecasts as score


class Quantities(unittest.TestCase):
    def test_the_16_cities_match_the_v2_capitals_and_sao_paulo(self):
        files = (ROOT / "forecasts" / "brazil-2027-02").glob("*.csv")
        self.assertEqual(set(bf.CITIES), {p.stem for p in files} | {"sao-paulo"})

    def test_every_food_has_a_quantity_and_one_group(self):
        for region in bf.QUANTITIES.values():
            self.assertEqual(len(region), len(bf.FOODS))
        self.assertCountEqual([f for group, _ in bf.GROUPS for f in group], bf.FOODS)

    def test_northeast_basket_has_no_potato(self):
        self.assertNotIn("Batata", bf.quantities("natal"))
        self.assertEqual(len(bf.quantities("natal")), 12)
        self.assertEqual(len(bf.quantities("sao-paulo")), 13)
        self.assertEqual(bf.quantities("curitiba")["Carne"], 6.6)

    def test_unknown_city_is_refused(self):
        with self.assertRaises(SystemExit):
            bf.quantities("manaus")


class SeasonalGuess(unittest.TestCase):
    def test_repeats_the_usual_change_for_the_same_months(self):
        prices = [110.0 if m % 12 == 3 else 100.0 for m in range(73)]
        self.assertAlmostEqual(bf.seasonal_guess(prices, 60), 110.0)
        self.assertAlmostEqual(bf.seasonal_guess(prices, 61), 100.0)

    def test_ignores_prices_after_the_forecast_month(self):
        prices = [100.0 + m % 7 for m in range(80)]
        changed = prices[:62] + [999.0] * 18
        self.assertEqual(bf.seasonal_guess(prices, 61), bf.seasonal_guess(changed, 61))

    def test_needs_five_earlier_years(self):
        self.assertIsNone(bf.seasonal_guess([100.0] * 60, 59))
        self.assertIsNotNone(bf.seasonal_guess([100.0] * 61, 60))


class Simulate(unittest.TestCase):
    def test_errors_of_one_month_stay_together(self):
        up, down = math.log(1.1), math.log(0.9)
        opposite = [{"a": up, "b": down}, {"a": down, "b": up}]
        for total in bf.simulate({"a": 10.0, "b": 5.0}, opposite, {"a": 1.0, "b": 2.0}):
            self.assertAlmostEqual(total, 20.0)
        together = bf.simulate({"a": 10.0, "b": 5.0}, [{"a": up, "b": up}], {"a": 1.0, "b": 2.0})
        self.assertAlmostEqual(together[0], 22.0)


class ForecastDate(unittest.TestCase):
    def test_date_must_follow_the_last_month_of_prices(self):
        bf.check_made("2026-12-01", "2026-11")
        for early in ("2026-11-30", "2020-01-01"):
            with self.subTest(early=early), self.assertRaises(SystemExit):
                bf.check_made(early, "2026-11")

    def test_impossible_date_is_refused_before_any_work(self):
        with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
            bf.main(["forecast", "natal.html", "--made", "2026-02-30"])
        self.assertIn("--made", err.getvalue())


class NextMonth(unittest.TestCase):
    """The --next-month option, with invented prices."""

    def libraries(self):
        try:
            import numpy as np
            import pandas as pd
        except ImportError:
            self.skipTest("needs requirements-v2.txt")
        return {"np": np, "pd": pd}

    def test_date_must_reach_day_25_of_the_following_month(self):
        bf.check_made_next_month("2026-12-25", "2026-11")
        bf.check_made_next_month("2027-01-25", "2026-12")
        for made, last in (("2026-12-24", "2026-11"), ("2026-12-31", "2026-12"), ("2026-11-30", "2026-11")):
            with self.assertRaises(SystemExit):
                bf.check_made_next_month(made, last)

    def test_change_to_the_next_month_uses_no_later_month(self):
        ml = self.libraries()
        np, pd = ml["np"], ml["pd"]
        months = pd.period_range("2026-01", "2026-06", freq="M")
        prices = pd.Series([1.0, 3.0, np.nan, 2.0, 5.0, 9.0], index=months)
        changes = bf.next_changes(prices, months[:4])
        self.assertEqual(changes[0], 2.0)
        self.assertTrue(np.isnan(changes[1]) and np.isnan(changes[2]))
        self.assertEqual(changes[3], 3.0)
        prices.iloc[5] = -99.0
        self.assertEqual(bf.next_changes(prices, months[:4])[3], 3.0)

    def test_command_checks_the_date_and_the_new_prices(self):
        row = dict.fromkeys(["today", "forecast", "q10", "q90", "prob"], 1.0)
        row |= {"made": "2026-11", "target": "2027-02", "actual": None, "changes": {}, "gaps": []}
        command = ["forecast", "natal.html", "--made"]
        with mock.patch.object(bf, "run_city", return_value=[row]) as run, contextlib.redirect_stdout(io.StringIO()):
            bf.main([*command, "2026-12-24"])
            self.assertFalse(run.call_args.kwargs["next_month"])
            bf.main([*command, "2026-12-25", "--next-month"])
            self.assertTrue(run.call_args.kwargs["next_month"])
            with self.assertRaisesRegex(SystemExit, "2026-12-25"):
                bf.main([*command, "2026-12-24", "--next-month"])
            row["gaps"] = ["Batata"]  # off-season
            bf.main([*command, "2026-12-25", "--next-month"])
            row["gaps"] = ["Batata", "Tomate"]
            with self.assertRaisesRegex(SystemExit, "Tomate"):
                bf.main([*command, "2026-12-25", "--next-month"])
            bf.main(["backtest", "natal.html", "--next-month"])

    def test_option_only_adds_the_change_to_the_next_month(self):
        ml = self.libraries()
        np, pd = ml["np"], ml["pd"]
        idx = pd.period_range("2020-01", "2026-11", freq="M")

        def upstream(data_dir, months, ml, world_bank, chain, fill_last):
            last = ("2026-11", False, True) if len(months) == len(idx) else ("2026-12", True, False)
            self.assertEqual((str(months[-1]), "Batata" in chain, fill_last), last)
            farm = {f: pd.Series(np.exp(0.01 * np.arange(len(months))), index=months) for f in chain}
            whole = {f: farm[f] ** 2 if chain[f][2] else farm[f] for f in chain}
            if not fill_last:
                farm["Tomate"].iloc[-1] = np.nan
            return pd.DataFrame({f: farm["Leite"] for f in bf.WORLD_BANK}), farm, whole, farm["Leite"]

        shelf, qty = pd.DataFrame(10.0, index=idx, columns=bf.FOODS), bf.quantities("sao-paulo")
        with mock.patch.object(bf.v2, "_load_upstream_ml", upstream):
            plain, _ = bf._features(shelf, qty, "", ml)
            late, _ = bf._features(shelf, qty, "", ml, next_month=True)
        new = ["farm_next", "whole_next"]
        for food in qty:
            pd.testing.assert_frame_equal(late[food].drop(columns=new), plain[food])
        for food, farm, whole in (("Feijão", 0.01, 0.02), ("Batata", 0.01, 0.0)):
            np.testing.assert_allclose(late[food][new].iloc[-1], [farm, whole])
        self.assertTrue(np.isnan(late["Tomate"]["farm_next"].iloc[-1]))

    def test_potato_prices_are_for_one_package_size(self):
        ml = self.libraries()
        pd = ml["pd"]
        history = [["ANO", *range(12)], [2023, *[80.0] * 6, *[40.0] * 6]]  # 50 kg until June, then 25 kg
        recent = [
            ["Produto", "", "Unid.", "FEV/24", "JAN/24", "DEZ/23"],
            ["", "Batata lisa", "50 kg", "-", 120.0, 100.0],
            ["", "Batata lisa", "25 kg", "-", 60.0, 50.0],
        ]
        books = {"sh95recebido": {"BATATA LISA": history}, "pmrp": {"a": recent}, "sh95atacado": {}, "pmva": {"a": []}}
        world = [["", ""]] * 4 + [["", "Coffee, Robusta"], ["", ""], ["2023M01", 1.0]]

        def read(path, sheet_name=None, header=None):
            if path.stem not in books:
                return pd.DataFrame(world)
            return {sheet: pd.DataFrame(rows) for sheet, rows in books[path.stem].items()}

        months = pd.period_range("2023-01", "2024-02", freq="M")
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(pd, "read_excel", read):
            (Path(folder) / "worldbank-pink-sheet-2026-12.xlsx").touch()
            (Path(folder) / "bcb-3698-usdbrl.json").write_text('[{"data": "01/01/2023", "valor": "5"}]')
            filled = df._load_upstream_ml(folder, months, ml, {}, bf.POTATO)[1]["Batata"]
            empty = df._load_upstream_ml(folder, months, ml, {}, bf.POTATO, fill_last=False)[1]["Batata"]
        self.assertEqual(filled.tolist(), [40.0] * 12 + [60.0, 60.0])
        self.assertEqual(empty.tolist()[:-1], filled.tolist()[:-1])
        self.assertTrue(pd.isna(empty.iloc[-1]))


class LatestMonth(unittest.TestCase):
    def setUp(self):
        self.qty = bf.quantities("natal")
        self.row = dict.fromkeys(bf.FOODS, 10.0) | {"Cesta": 10.0 * sum(self.qty.values())}

    def test_complete_month_is_accepted(self):
        bf.check_latest_month({**self.row, "Batata": None}, self.qty, "natal")

    def test_missing_price_or_total_is_refused(self):
        for gap in ("Tomate", "Cesta"):
            with self.subTest(gap=gap), self.assertRaisesRegex(SystemExit, gap):
                bf.check_latest_month({**self.row, gap: None}, self.qty, "natal")

    def test_table_of_another_region_is_refused(self):
        with self.assertRaisesRegex(SystemExit, "right city"):
            bf.check_latest_month(self.row, bf.quantities("sao-paulo"), "natal")


class Report(unittest.TestCase):
    row = {"today": 90.0, "year_ago": 80.0, "seasonal": 95.0, "forecast": 98.0, "actual": 100.0}
    row |= {"q10": 90.0, "q90": 105.0, "prob": 0.6}

    def test_latest_year_is_12_calendar_months_even_with_a_gap(self):
        months = [f"{y}-{m:02d}" for y in (2024, 2025) for m in range(1, 13)]
        rows = [{**self.row, "target": m} for m in months if m != "2025-06"]
        self.assertIn("| Latest year (2025-01 to 2025-12) | 11 |", bf.backtest_report(rows))
        self.assertIn("| Latest year (2024-06 to 2025-05) | 12 |", bf.backtest_report(rows[:17]))

    def test_short_histories_do_not_crash(self):
        self.assertEqual(bf.backtest_report([]), "No past forecasts to score.")
        text = bf.backtest_report([{**self.row, "target": "2016-12"}])
        self.assertIn("Too few past forecasts to score the range", text)

    def test_scores_all_guesses_on_the_same_months(self):
        row = self.row
        rows = [{**row, "target": f"2026-{m:02d}"} for m in range(1, 13)]
        rows += [{**row, "target": "2027-01", "seasonal": None}, {**row, "target": "2027-02", "actual": None}]
        text = bf.backtest_report(rows)
        self.assertIn("| All (2026-01 to 2026-12) | 12 | 2.00% | 10.00% | 5.00% | 20.00% |", text)
        self.assertIn("80% range covered 100.0% of 12 baskets.", text)
        self.assertIn("| P >= 50% | 12 | 12 | 12 |", text)


class CommittedForecast(unittest.TestCase):
    def test_file_can_be_scored_and_ranges_are_ordered(self):
        path = ROOT / "forecasts" / "brazil-2027-02-basket.csv"
        self.assertEqual(len(score.read_forecasts(str(path))), 16)
        with open(path, encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        names = sorted(name for name, _ in bf.CITIES.values())
        self.assertEqual(sorted(r["product"].removeprefix("Basic basket, ") for r in rows), names)
        for r in rows:
            self.assertEqual((r["made"], r["month"]), ("2026-12-29", "2027-02"))
            self.assertLess(float(r["q10"]), float(r["price"]))
            self.assertLess(float(r["price"]), float(r["q90"]))
            self.assertTrue(0 <= float(r["prob_rise_5pct"]) <= 1)
            self.assertEqual(r["warning"], "yes" if float(r["prob_rise_5pct"]) >= bf.WARN_AT else "no")


if __name__ == "__main__":
    unittest.main()
