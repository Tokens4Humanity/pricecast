"""Offline tests for tools/monthly_brazil.py. Every price here is invented."""

import contextlib
import csv
import io
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import basket_forecast as basket
import dieese_forecast as v2
import forecast_history
import monthly_brazil as monthly
import scoreboard

PINK = "https://thedocs.worldbank.org/en/doc/abc/related/CMO-Historical-Data-Monthly.xlsx"
CITIES = sorted(basket.CITIES)


def page(city, months):
    """A DIEESE page where every food costs R$ 1, so the total is the sum of the quantities."""
    total = sum(basket.quantities(city).values())
    rows = [f"<tr><td>{m[5:]}-{m[:4]}</td> <td>{total:.2f}</td>{' <td>1,00</td>' * 13}</tr>" for m in months]
    return "\n".join(rows).replace(f"{total:.2f}", f"{total:.2f}".replace(".", ",")) + "\n"


def deral(label="NOV/26", price=10.0):
    """The two Deral files with one column for one month."""
    names = {"pmrp": 1, "pmva": 3}
    return {
        file: [["Produto", "Unit", label]] + [[c[i], "kg", price] for c in basket.CHAIN.values() if c[i]]
        for file, i in names.items()
    }


class Record(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.forecasts = self.root / "forecasts"
        self.data = self.root / "data"
        self.today = date(2026, 12, 12)
        self.months = {city: ["2026-10", "2026-11"] for city in CITIES}
        self.deral = deral()
        self.price = "5.00"
        self.fail_at = None
        self.v2_rows = lambda rows: rows  # A test may spoil what a forecaster answers.
        self.basket_rows = lambda rows: rows
        self.empty_pages = 0  # How many DIEESE pages come back without prices.
        self.ends = []
        self.basket = mock.Mock(side_effect=self.fake_basket)
        self.v2 = mock.Mock(side_effect=self.fake_v2)
        self.upstream = mock.Mock()
        self.get = mock.Mock(side_effect=self.fake_get)
        for patch in (
            mock.patch.object(monthly, "FORECASTS", self.forecasts),
            mock.patch.object(monthly, "WAIT", 0),
            mock.patch.object(monthly, "utc_today", lambda: self.today),
            mock.patch.object(monthly, "get", self.get),
            mock.patch.object(monthly, "read_deral", lambda folder: self.deral),
            mock.patch.object(basket, "main", self.basket),
            mock.patch.object(v2, "list_dieese_capitals", self.fake_list),
            mock.patch.object(v2, "fetch_city_html", self.fake_city),
            mock.patch.object(v2, "fetch_upstream", self.upstream),
            mock.patch.object(v2, "forecast_city_v2", self.v2),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    # Stand-ins for the downloads and the two forecasters.

    def fake_list(self, only_pre2005=True):
        return [(str(i), basket.CITIES[city][0], "2005-01") for i, city in enumerate(CITIES)], ["1"]

    def fake_city(self, city_id, products, out_path, start="012005", end=None):
        self.ends.append(end)
        city = CITIES[int(city_id)]
        months = self.months[city]
        if self.empty_pages:
            self.empty_pages, months = self.empty_pages - 1, []
        Path(out_path).write_text(page(city, months), encoding="utf-8")
        return Path(out_path)

    def fake_get(self, url):
        if url == monthly.WORLD_BANK_PAGE:
            return f'<a href="{PINK}">Monthly prices</a>'.encode()
        return b"PK made up"

    def fake_basket(self, argv):
        out, made = Path(argv[argv.index("--out") + 1]), argv[argv.index("--made") + 1]
        target = out.name.split("-basket")[0].removeprefix("brazil-")
        rows = []
        for path in argv[1 : argv.index("--data-dir")]:
            product = f"Basic basket, {basket.CITIES[Path(path).stem][0]}"
            rows.append(dict(zip(basket.FIELDS, [made, target, product, "900.00", "no", "850", "950", "0.1"])))
        with open(out, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=basket.FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(self.basket_rows(rows))
        return 0

    def fake_v2(self, city_html, data_dir, made_date, out_csv=None):
        if Path(city_html).stem == self.fail_at:
            raise ValueError("the model failed")
        target = scoreboard.shift(self.months[Path(city_html).stem][-1], 3)
        rows = [
            {
                "made": made_date, "month": target, "product": v2.ENGLISH[food], "price": self.price,
                "warning": "no", "prob_jump_10pct": "0.100", "q10": "4.00", "q50": "5.00", "q90": "6.00",
            }
            for food in v2.MAIN  # The order the model answers in.
        ]
        return self.v2_rows(rows)

    def run_tool(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as said, contextlib.redirect_stderr(io.StringIO()):
            code = monthly.main([*argv, "--data-dir", str(self.data)])
        return code, said.getvalue()

    def refused(self, message, *argv):
        with self.assertRaises(SystemExit) as stop:
            self.run_tool(*argv)
        self.assertIn(message, str(stop.exception.code))
        self.assertNotIn(stop.exception.code, (0, None))
        self.assertFalse(self.forecasts.exists() and any(self.forecasts.iterdir()))

    def written(self, folder):
        return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}

    # Tests.

    def test_records_the_basket_and_every_capital(self):
        self.assertEqual(self.run_tool()[0], 0)
        expected = {"brazil-2027-02-basket.csv"} | {f"brazil-2027-02/{city}.csv" for city in CITIES}
        self.assertEqual(set(self.written(self.forecasts)), expected)
        self.assertEqual(self.ends, ["122026"] * 16)
        argv = self.basket.call_args[0][0]
        self.assertEqual(argv[0], "forecast")
        self.assertEqual(argv[argv.index("--made") + 1], "2026-12-12")
        self.assertEqual(self.v2.call_count, 16)
        self.assertEqual((self.data / "worldbank-pink-sheet-2026-12.xlsx").read_bytes(), b"PK made up")
        self.assertEqual([p for p in self.data.iterdir() if p.is_dir()], [])
        with open(self.forecasts / "brazil-2027-02" / "natal.csv", encoding="utf-8", newline="") as handle:
            foods = [row["product"] for row in csv.DictReader(handle)]
        self.assertEqual(foods, ["Rice", "Beef", "Soybean oil", "Sugar", "Coffee"])

    def test_every_row_is_found_by_the_scoreboard(self):
        self.run_tool()
        sources, rows = scoreboard.read_sources(), 0
        for name, data in self.written(self.forecasts).items():
            for values in csv.DictReader(io.StringIO(data.decode("utf-8"))):
                row = forecast_history.Row(f"forecasts/{name}", (), values)
                _, source, place, product = scoreboard.locate(row, "forecasts", sources)
                self.assertEqual(source, "dieese")
                if name.endswith("-basket.csv"):
                    city = values["product"].removeprefix("Basic basket, ")
                    self.assertEqual((place, product), (v2.slugify(city), "Cesta"))
                else:
                    self.assertEqual(place, Path(name).stem)
                    self.assertIn(product, v2.MAIN)
                rows += 1
        self.assertEqual(rows, 16 + 16 * 5)

    def test_a_second_run_changes_nothing(self):
        self.run_tool()
        before = self.written(self.forecasts)
        self.basket.reset_mock()
        self.v2.reset_mock()
        self.upstream.reset_mock()
        self.price = "9.00"
        self.today = date(2027, 1, 5)  # Too late to record, but there is nothing to record.
        code, said = self.run_tool()
        self.assertEqual(code, 0)
        self.assertIn("already recorded", said)
        self.assertEqual(self.written(self.forecasts), before)
        self.basket.assert_not_called()
        self.v2.assert_not_called()
        self.upstream.assert_not_called()

    def test_a_folder_or_a_basket_alone_is_an_error(self):
        for name in ("brazil-2027-02", "brazil-2027-02-basket.csv"):
            with self.subTest(name):
                self.forecasts.mkdir()
                path = self.forecasts / name
                path.mkdir() if path.suffix == "" else path.write_text("kept")
                with self.assertRaises(SystemExit) as stop:
                    self.run_tool()
                self.assertIn("incomplete", str(stop.exception.code))
                self.assertEqual(list(self.forecasts.iterdir()), [path])
                self.basket.assert_not_called()
                path.rmdir() if path.is_dir() else path.unlink()
                self.forecasts.rmdir()

    def test_capitals_in_different_months_write_nothing(self):
        self.months["natal"] = ["2026-10"]
        self.refused("different months")
        self.basket.assert_not_called()

    def test_a_missing_price_in_the_latest_month_is_refused(self):
        real = page

        def with_gap(city, months):
            text = real(city, months)
            return text.replace("<td>1,00</td>", "<td>-</td>") if city == "recife" else text

        with mock.patch(f"{__name__}.page", with_gap):
            with self.assertRaises(SystemExit) as stop:
                self.run_tool()
        self.assertIn("recife for 2026-11 has no price", str(stop.exception.code))
        self.basket.assert_not_called()

    def test_a_failure_partway_leaves_forecasts_untouched(self):
        self.forecasts.mkdir()
        (self.forecasts / "older.csv").write_text("kept")
        self.fail_at = "fortaleza"
        with self.assertRaises(SystemExit) as stop:
            self.run_tool()
        self.assertIn("the model failed", str(stop.exception.code))
        self.assertEqual(self.written(self.forecasts), {"older.csv": b"kept"})
        self.assertEqual([p for p in self.data.iterdir() if p.is_dir()], [])

    def test_the_folder_moves_first_and_a_failed_second_move_takes_both_back(self):
        real, moves = monthly.shutil.move, []

        def move(source, destination):
            moves.append(Path(destination).name)
            if len(moves) == 2:
                Path(destination).write_text("half a file")
                raise OSError("disk full")
            return real(source, destination)

        with mock.patch.object(monthly.shutil, "move", move):
            self.refused("disk full")
        self.assertEqual(moves, ["brazil-2027-02", "brazil-2027-02-basket.csv"])

    def test_a_record_that_appears_while_computing_is_not_touched(self):
        for name in ("brazil-2027-02", "brazil-2027-02-basket.csv"):
            with self.subTest(name):
                theirs = self.forecasts / name / "theirs.csv" if "." not in name else self.forecasts / name

                def meanwhile(rows):
                    theirs.parent.mkdir(parents=True, exist_ok=True)
                    theirs.write_text("theirs")
                    return rows

                self.v2_rows = meanwhile
                with self.assertRaises(SystemExit) as stop:
                    self.run_tool()
                self.assertIn("appeared while computing", str(stop.exception.code))
                self.assertEqual(self.written(self.forecasts), {theirs.relative_to(self.forecasts).as_posix(): b"theirs"})
                monthly.shutil.rmtree(self.forecasts)

    def test_prices_that_are_not_positive_numbers_are_refused(self):
        for price in ("0.00", "-1.00", "nan", "inf"):
            with self.subTest(price):
                self.price = price
                self.refused("has price")

    def test_a_basket_file_with_a_fault_is_refused(self):
        faults = {
            "has 15 forecasts instead of 16": lambda rows: rows[:-1],
            "forecasts 2027-03 instead of 2027-02": lambda rows: [*rows[:-1], {**rows[-1], "month": "2027-03"}],
            **{
                f"has {column} 'nan'": lambda rows, column=column: [*rows[:-1], {**rows[-1], column: "nan"}]
                for column in ("price", "q10", "q90")
            },
        }
        for message, fault in faults.items():
            with self.subTest(message):
                self.basket_rows = fault
                self.refused(message)
        self.v2.assert_not_called()

    def test_a_city_file_with_a_fault_is_refused(self):
        faults = {
            "has 4 forecasts instead of 5": lambda rows: rows[:-1],
            "forecasts 2027-03 instead of 2027-02": lambda rows: [*rows[:-1], {**rows[-1], "month": "2027-03"}],
            **{
                f"has {column} '0'": lambda rows, column=column: [*rows[:-1], {**rows[-1], column: "0"}]
                for column in ("price", "q10", "q50", "q90")
            },
        }
        for message, fault in faults.items():
            with self.subTest(message):
                self.v2_rows = fault
                self.refused(message)

    def test_each_deral_series_is_checked_on_its_own(self):
        series = [(name, row[0]) for name, rows in deral().items() for row in rows[1:]]
        self.assertEqual({name for name, _ in series}, {"pmrp", "pmva"})
        for name, product in series:
            with self.subTest(f"{product} in {name}"):
                tables = deral()
                for row in tables[name][1:]:
                    if row[0] == product:
                        row[2] = None
                self.assertEqual(monthly.stale_series(tables, "2026-11"), [f"{product} ({name}.xls)"])
                self.deral = tables
                self.refused(f"{product} ({name}.xls)")
        self.basket.assert_not_called()

    def test_a_deral_series_without_the_latest_month_is_refused(self):
        for tables in (deral("OUT/26"), deral(price=None), deral(price=float("nan"))):
            self.deral = tables
            self.refused("Deral has no price for 2026-11")
        self.basket.assert_not_called()

    def test_too_early_for_the_scoreboard(self):
        self.today = date(2026, 12, 11)
        self.refused("Run again from 2026-12-12")
        self.upstream.assert_not_called()
        self.basket.assert_not_called()
        with mock.patch.dict(scoreboard.RELEASE_DAY, {"dieese": 15}):
            self.today = date(2026, 12, 14)
            self.refused("Run again from 2026-12-15")

    def test_the_last_day_of_the_month_is_not_too_late(self):
        self.today = date(2026, 12, 31)
        self.assertEqual(self.run_tool()[0], 0)

    def test_a_record_is_reported_before_the_day_is_checked(self):
        self.run_tool()
        self.today = date(2026, 12, 3)
        code, said = self.run_tool()
        self.assertEqual(code, 0)
        self.assertIn("already recorded", said)

    def test_a_rehearsal_may_be_early(self):
        self.today = date(2026, 12, 1)
        self.assertEqual(self.run_tool("--rehearse", str(self.root / "rehearsal"))[0], 0)

    def test_too_late_to_be_90_days_ahead(self):
        self.today = date(2027, 1, 1)
        self.refused("would not be 90 days ahead")
        self.basket.assert_not_called()
        self.upstream.assert_not_called()

    def test_a_rehearsal_may_be_late_and_stays_out_of_forecasts(self):
        self.today = date(2027, 1, 1)
        self.months = {city: ["2026-10"] for city in CITIES}
        self.deral = deral("OUT/26")
        out = self.root / "rehearsal"
        self.assertEqual(self.run_tool("--rehearse", str(out), "--through", "2026-10")[0], 0)
        self.assertEqual(self.ends, ["102026"] * 16)
        self.assertTrue((out / "brazil-2027-01-basket.csv").is_file())
        self.assertEqual(len(list((out / "brazil-2027-01").glob("*.csv"))), 16)
        self.assertFalse(self.forecasts.exists())

    def test_through_needs_rehearse(self):
        with self.assertRaises(SystemExit) as stop:
            self.run_tool("--through", "2026-11")
        self.assertEqual(stop.exception.code, 2)
        self.assertEqual(self.ends, [])

    def test_a_rehearsal_cannot_write_under_forecasts(self):
        for folder in (self.forecasts, self.forecasts / "try", self.root / "x" / ".." / "forecasts"):
            with self.assertRaises(SystemExit) as stop:
                self.run_tool("--rehearse", str(folder))
            self.assertEqual(stop.exception.code, 2)
        self.assertEqual(self.ends, [])

    def test_a_network_error_is_tried_again(self):
        self.upstream.side_effect = [OSError("reset"), None]
        self.assertEqual(self.run_tool()[0], 0)
        self.assertEqual(self.upstream.call_count, 2)

    def test_a_download_that_keeps_failing_writes_nothing(self):
        self.upstream.side_effect = OSError("reset")
        self.refused("reset")
        self.assertEqual(self.upstream.call_count, 3)

    def test_a_dieese_page_without_prices_is_tried_again_then_refused(self):
        self.empty_pages = 2
        self.assertEqual(self.run_tool()[0], 0)
        self.assertEqual(len(self.ends), 18)
        monthly.shutil.rmtree(self.forecasts)
        self.empty_pages = 3
        self.refused("DIEESE sent a page without prices for aracaju")

    def test_a_pink_sheet_that_is_not_a_spreadsheet_is_refused(self):
        self.get.side_effect = lambda url: self.fake_get(url) if url == monthly.WORLD_BANK_PAGE else b"<html>"
        self.refused("did not send a spreadsheet")
        self.basket.assert_not_called()

    def test_a_pink_sheet_that_would_be_read_instead_is_refused(self):
        self.data.mkdir()
        (self.data / "worldbank-pink-sheet-2027-05.xlsx").write_bytes(b"PK older work")
        self.refused("would be read instead")
        self.basket.assert_not_called()

    def test_the_pink_sheet_link_comes_from_the_page(self):
        self.run_tool()
        self.assertEqual([c[0][0] for c in self.get.call_args_list], [monthly.WORLD_BANK_PAGE, PINK])

    def test_a_page_without_the_link_falls_back_to_the_last_known_one(self):
        self.get.side_effect = lambda url: b"<html></html>" if url == monthly.WORLD_BANK_PAGE else b"PK made up"
        with mock.patch.dict(sys.modules, {"world_inputs": mock.Mock(PINK="https://example.invalid/old.xlsx")}):
            self.assertEqual(self.run_tool()[0], 0)
        self.assertEqual(self.get.call_args[0][0], "https://example.invalid/old.xlsx")


if __name__ == "__main__":
    unittest.main()
