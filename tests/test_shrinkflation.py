"""Offline tests with a pack that shrinks and with the recorded Procon-SP prices."""
from decimal import Decimal
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import shrinkflation as sf  # noqa: E402

HEADER = "product,brand,store,address,collected,net_weight_g,pack_price,price_per_kg,source\n"


def write(text):
    f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8", newline="")
    f.write(HEADER + text)
    f.close()
    return Path(f.name)


class SmallerPack(unittest.TestCase):
    """The example from the issue: 500 g becomes 450 g at the same price."""

    def setUp(self):
        self.path = write(
            "Rice,Brand,Shop,Main St 1,2026-01,500,10.00,20.00,x\n"
            "Rice,Brand,Shop,Main St 1,2026-04,450,10.00,22.22,x\n"
        )

    def tearDown(self):
        self.path.unlink()

    def test_only_the_price_per_kilo_jumps(self):
        [(before, after)] = sf.pairs(sf.load(self.path))
        r = sf.compare(before, after)
        self.assertEqual(r["pack_change"], 0)
        self.assertEqual(round(r["kg_change"], 2), Decimal("11.11"))
        self.assertFalse(r["pack_jump"])
        self.assertTrue(r["kg_jump"])

    def test_a_smaller_cut_is_not_a_jump(self):
        path = write(
            "Rice,Brand,Shop,Main St 1,2026-01,500,10.00,20.00,x\n"
            "Rice,Brand,Shop,Main St 1,2026-04,460,10.00,21.74,x\n"
        )
        self.addCleanup(path.unlink)
        [(before, after)] = sf.pairs(sf.load(path))
        self.assertFalse(sf.compare(before, after)["kg_jump"])


class Matching(unittest.TestCase):
    def test_a_store_at_a_new_address_is_not_matched(self):
        path = write(
            "Rice,Brand,Shop,Old St 1,2026-01,500,10.00,20.00,x\n"
            "Rice,Brand,Shop,New St 2,2026-04,450,10.00,22.22,x\n"
        )
        self.addCleanup(path.unlink)
        self.assertEqual(sf.pairs(sf.load(path)), [])

    def test_the_same_weight_is_not_a_pack_change(self):
        path = write(
            "Rice,Brand,Shop,Main St 1,2026-01,500,10.00,20.00,x\n"
            "Rice,Brand,Shop,Main St 1,2026-04,500,11.00,22.00,x\n"
        )
        self.addCleanup(path.unlink)
        self.assertEqual(sf.pairs(sf.load(path)), [])

    def test_a_wrong_price_per_kilo_is_refused(self):
        path = write("Rice,Brand,Shop,Main St 1,2026-01,500,10.00,21.00,x\n")
        self.addCleanup(path.unlink)
        with self.assertRaisesRegex(ValueError, "expected 20.00"):
            sf.load(path)


class ProconPrices(unittest.TestCase):
    """The recorded prices give the numbers in docs/shrinkflation.md."""

    @classmethod
    def setUpClass(cls):
        cls.results = [sf.compare(b, a) for b, a in sf.pairs(sf.load())]
        cls.summary = sf.summary(cls.results)

    def test_counts(self):
        self.assertEqual(
            self.summary[("Caixa Amarela Sortidos", "Garoto")],
            {"stores": 8, "pack": 1, "kg": 5, "same_price": 2},
        )
        self.assertEqual(
            self.summary[("Especialidades Caixa", "Nestlé")],
            {"stores": 9, "pack": 1, "kg": 6, "same_price": 3},
        )

    def test_pao_de_acucar_moved_and_is_left_out(self):
        self.assertNotIn("Pão de Açúcar", {r["store"] for r in self.results})

    def test_same_sticker_price_hides_a_rise(self):
        sonda = [r for r in self.results if r["store"] == "Sonda" and r["brand"] == "Garoto"][0]
        self.assertEqual(sonda["pack_change"], 0)
        self.assertFalse(sonda["pack_jump"])
        self.assertTrue(sonda["kg_jump"])
        self.assertEqual(round(sonda["kg_change"], 1), Decimal("13.6"))


if __name__ == "__main__":
    unittest.main()
