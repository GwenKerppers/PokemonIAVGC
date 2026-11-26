"""Fórmula de stats, naturezas e recalc_stats."""
import unittest

from vgc_ai.engine.pokemon import BattlePokemon
from vgc_ai.engine.stats import (MAX_TOTAL_EV, NATURES, STAT_IDS, calc_hp, calc_stat, compute_stats)

GARCHOMP = {"hp": 108, "atk": 130, "def": 95, "spa": 80, "spd": 85, "spe": 102}
CHIEN_PAO = {"hp": 80, "atk": 120, "def": 80, "spa": 90, "spd": 65, "spe": 135}


class TestFormula(unittest.TestCase):
    def test_garchomp_jolly_252_atk_252_spe(self):
        evs = {"hp": 4, "atk": 252, "spe": 252}
        self.assertEqual(compute_stats(GARCHOMP, evs=evs, nature="Jolly"),
                         {"hp": 184, "atk": 182, "def": 115, "spa": 90, "spd": 105, "spe": 169})

    def test_chien_pao_jolly(self):
        evs = {"atk": 252, "spe": 252}
        s = compute_stats(CHIEN_PAO, evs=evs, nature="Jolly")
        self.assertEqual((s["atk"], s["spe"]), (172, 205))

    def test_defaults_are_iv31_ev0_neutral(self):
        s = compute_stats(GARCHOMP)
        self.assertEqual((s["hp"], s["atk"], s["spe"]), (
            calc_hp(108, 31, 0, 50), calc_stat(130, 31, 0, 50), calc_stat(102, 31, 0, 50)))
        self.assertEqual(s["hp"], 183)

    def test_level_changes_stats(self):
        self.assertGreater(compute_stats(GARCHOMP, level=100)["atk"], compute_stats(GARCHOMP, level=50)["atk"])

    def test_shedinja_has_one_hp(self):
        self.assertEqual(calc_hp(1, 31, 252, 50), 1)
        self.assertEqual(compute_stats({"hp": 1, "atk": 90, "def": 45, "spa": 30, "spd": 30, "spe": 40})["hp"], 1)

    def test_ev_floor_division_by_four(self):
        self.assertEqual(calc_stat(100, 31, 3), calc_stat(100, 31, 0))
        self.assertGreater(calc_stat(100, 31, 252), calc_stat(100, 31, 0))
        self.assertEqual(calc_stat(100, 31, 252), calc_stat(100, 31, 255))

    def test_nature_rounds_down(self):
        self.assertEqual(calc_stat(100, 31, 0, 50, 11), (((200 + 31) * 50) // 100 + 5) * 11 // 10)
        self.assertEqual(calc_stat(100, 31, 0, 50, 9), (((200 + 31) * 50) // 100 + 5) * 9 // 10)

    def test_validation(self):
        with self.assertRaises(ValueError):
            compute_stats(GARCHOMP, evs={"atk": 253})
        with self.assertRaises(ValueError):
            compute_stats(GARCHOMP, evs={"hp": 252, "atk": 252, "def": 252})
        with self.assertRaises(ValueError):
            compute_stats(GARCHOMP, ivs={"spe": 32})
        with self.assertRaises(ValueError):
            compute_stats(GARCHOMP, nature="Grumpy")
        compute_stats(GARCHOMP, evs={"hp": 252, "atk": 252, "def": 6})   # 510: permitido
        self.assertEqual(MAX_TOTAL_EV, 510)


class TestNatures(unittest.TestCase):
    def test_table_is_complete_and_consistent(self):
        self.assertEqual(len(NATURES), 25)
        neutral = [n for n, (u, d) in NATURES.items() if u is None]
        self.assertEqual(sorted(neutral), ["Bashful", "Docile", "Hardy", "Quirky", "Serious"])
        pairs = [v for v in NATURES.values() if v[0] is not None]
        self.assertEqual(len(set(pairs)), 20)
        for up, down in pairs:
            self.assertNotEqual(up, down)
            self.assertIn(up, STAT_IDS[1:])
            self.assertIn(down, STAT_IDS[1:])

    def test_known_natures(self):
        self.assertEqual(NATURES["Adamant"], ("atk", "spa"))
        self.assertEqual(NATURES["Timid"], ("spe", "atk"))
        self.assertEqual(NATURES["Bold"], ("def", "atk"))
        self.assertEqual(NATURES["Modest"], ("spa", "atk"))
        self.assertEqual(NATURES["Careful"], ("spd", "spa"))

    def test_nature_effect_on_stats(self):
        neutral = compute_stats(GARCHOMP, nature="Hardy")
        adamant = compute_stats(GARCHOMP, nature="Adamant")
        self.assertGreater(adamant["atk"], neutral["atk"])
        self.assertLess(adamant["spa"], neutral["spa"])
        self.assertEqual(adamant["hp"], neutral["hp"])
        self.assertEqual(adamant["def"], neutral["def"])


class TestRecalcStats(unittest.TestCase):
    def build(self):
        evs = {"atk": 252, "spe": 252}
        stats = compute_stats(GARCHOMP, evs=evs, nature="Jolly")
        return BattlePokemon("Garchomp", ("Dragon", "Ground"), stats, base_stats=GARCHOMP,
                             ivs={}, evs=evs, nature="Jolly")

    def test_recalc_with_new_base_stats_keeps_hp_by_default(self):
        p = self.build()
        p.hp = 100
        form = dict(GARCHOMP, atk=170, hp=200)
        p.recalc_stats(form)
        self.assertEqual(p.stats["atk"], compute_stats(form, evs={"atk": 252, "spe": 252}, nature="Jolly")["atk"])
        self.assertEqual((p.max_hp, p.hp), (183, 100))
        self.assertEqual(p.base_stats["atk"], 170)

    def test_recalc_with_hp_scales_current_hp(self):
        p = self.build()
        old_max = p.max_hp
        p.hp = 90
        p.recalc_stats(dict(GARCHOMP, hp=208), hp=True)
        self.assertEqual(p.max_hp, calc_hp(208, 31, 0, 50))
        self.assertEqual(p.hp, 90 * p.max_hp // old_max)

    def test_recalc_without_stored_spread_uses_defaults(self):
        p = BattlePokemon("X", ("Normal",), compute_stats(GARCHOMP), base_stats=GARCHOMP)
        before = dict(p.stats)
        p.recalc_stats(GARCHOMP)
        self.assertEqual(p.stats, before)

    def test_fainted_pokemon_stays_at_zero(self):
        p = self.build()
        p.hp = 0
        p.recalc_stats(dict(GARCHOMP, hp=208), hp=True)
        self.assertEqual(p.hp, 0)


if __name__ == "__main__":
    unittest.main()
