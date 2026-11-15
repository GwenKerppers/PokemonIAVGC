import unittest

from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine import typechart
from vgc_ai.engine.modifiers import chain, modify


class TestModifiers(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(modify(100, 3, 2), 150)
        self.assertEqual(modify(5, 1, 2), 2)          # .5 arredonda para baixo
        self.assertEqual(chain(chain(4096, 3, 2), 3, 2), 9216)   # 1.5 * 1.5 = 2.25
        self.assertEqual(modify(100, 4915, 4096), 120)
        self.assertEqual(modify(100, 5325, 4096), 130)


class TestTypeChart(unittest.TestCase):
    def test_values(self):
        self.assertEqual(typechart.effectiveness("Fire", ["Grass", "Steel"]), 4)
        self.assertEqual(typechart.effectiveness("Normal", ["Ghost"]), 0)
        self.assertEqual(typechart.effectiveness("Electric", ["Ground", "Water"]), 0)
        self.assertEqual(typechart.effectiveness("Dragon", ["Fairy"]), 0)
        self.assertEqual(typechart.effectiveness("Ice", ["Dragon", "Flying"]), 4)
        self.assertEqual(typechart.effectiveness("Fighting", ["Ghost", "Dark"]), 0)
        self.assertEqual(typechart.effectiveness("Fairy", ["Dragon", "Dark"]), 4)
        self.assertEqual(typechart.effectiveness("Poison", ["Steel"]), 0)

    def test_complete(self):
        for a in typechart.TYPES:
            self.assertIn(a, typechart._CHART)


class TestGroundedAndImmunity(unittest.TestCase):
    def test_levitate_and_flying(self):
        lev = mk("L", ability="Levitate")
        fly = mk("F", types=("Flying",))
        atk = mk("A")
        b = battle([atk], [lev])
        self.assertFalse(b.is_grounded(lev))
        self.assertEqual(b.type_effectiveness("Ground", lev), 0)
        b2 = battle([atk], [fly])
        self.assertEqual(b2.type_effectiveness("Ground", fly), 0)

    def test_gravity_and_ironball(self):
        fly = mk("F", types=("Flying",))
        b = battle([mk("A")], [fly])
        b.pseudo_weather["gravity"] = {}
        self.assertTrue(b.is_grounded(fly))
        self.assertEqual(b.type_effectiveness("Ground", fly), 1)   # Voador aterrado

    def test_mold_breaker_ignores_levitate(self):
        lev = mk("L", ability="Levitate")
        mb = mk("M", ability="Mold Breaker")
        b = battle([mb], [lev])
        self.assertEqual(b.type_effectiveness("Ground", lev, attacker=mb), 1)
        self.assertEqual(b.type_effectiveness("Ground", lev), 0)

    def test_prankster_vs_dark(self):
        pr = mk("P", ability="Prankster")
        dk = mk("D", types=("Dark",))
        b = battle([pr], [dk])
        m = b.prepare_move(pr, move("Will-O-Wisp", "Fire", "Status", 0))
        self.assertEqual(b.get_priority(pr, m), 1)
        self.assertFalse(b.check_move_immunity(m, pr, dk))
        ally_dark = mk("AD", types=("Dark",))
        b2 = battle([pr, ally_dark], [mk("X")], active=2)
        self.assertTrue(b2.check_move_immunity(m, pr, ally_dark))

    def test_status_moves_ignore_type_immunity(self):
        b = battle([mk("A")], [mk("G", types=("Ghost",))])
        sw = move("Swords Dance", "Normal", "Status", 0)
        self.assertTrue(b.check_move_immunity(sw, b.sides[0].active[0], b.sides[1].active[0]))


class TestStatsAndOrder(unittest.TestCase):
    def test_stage_then_ability(self):
        p = mk("H", ability="Huge Power")
        b = battle([p], [mk("O")])
        p.boosts["atk"] = 1
        self.assertEqual(b.get_stat(p, "atk"), 300)    # 100 * 1.5 * 2
        p.boosts["atk"] = -2
        self.assertEqual(b.get_stat(p, "atk"), 100)    # 100 / 2 = 50 * 2

    def test_paralysis_and_tailwind(self):
        p = mk("P", spe=100)
        b = battle([p], [mk("O")])
        p.status = "par"
        self.assertEqual(b.get_stat(p, "spe"), 50)
        p.side.conditions["tailwind"] = {}
        self.assertEqual(b.get_stat(p, "spe"), 100)

    def test_quick_feet(self):
        p = mk("Q", ability="Quick Feet", spe=100)
        b = battle([p], [mk("O")])
        p.status = "par"
        self.assertEqual(b.get_stat(p, "spe"), 150)     # sem a queda da paralisia

    def test_unaware(self):
        un = mk("U", ability="Unaware")
        atk = mk("A")
        atk.boosts["atk"] = 6
        b = battle([atk], [un])
        self.assertEqual(b.get_stat(atk, "atk", attacker=atk, defender=un, move=move()), 100)
        # sem Unaware, o estágio vale
        b2 = battle([atk], [mk("N")])
        self.assertEqual(b2.get_stat(atk, "atk", attacker=atk, defender=b2.sides[1].active[0],
                                     move=move()), 400)
        # Unaware atacando ignora a defesa aumentada do alvo
        tgt = mk("T")
        tgt.boosts["def"] = 6
        b3 = battle([un], [tgt])
        self.assertEqual(b3.get_stat(tgt, "def", attacker=un, defender=tgt, move=move()), 100)


class TestAccuracy(unittest.TestCase):
    def test_stages_and_keen_eye(self):
        a, d = mk("A"), mk("D")
        b = battle([a], [d])
        m = move("Thunder", accuracy=70)
        d.boosts["evasion"] = 1
        self.assertEqual(b.get_accuracy(m, a, d), int(70 / (4 / 3)))      # evasão +1: 70 * 3/4 = 52
        ke = mk("K", ability="Keen Eye")
        b2 = battle([ke], [d])
        self.assertEqual(b2.get_accuracy(m, ke, d), 70)

    def test_hustle_compound_noguard(self):
        h, d = mk("H", ability="Hustle"), mk("D")
        b = battle([h], [d])
        self.assertEqual(b.get_accuracy(move("Slam", accuracy=100), h, d), 80)
        self.assertEqual(b.get_accuracy(move("Beam", "Normal", "Special", 90, accuracy=100), h, d), 100)
        ce = mk("C", ability="Compound Eyes")
        b2 = battle([ce], [d])
        self.assertEqual(b2.get_accuracy(move("Thunder", accuracy=100), ce, d), 130)
        ng = mk("N", ability="No Guard")
        b3 = battle([mk("A")], [ng])
        self.assertIs(b3.get_accuracy(move("Thunder", accuracy=30), b3.sides[0].active[0], ng), True)

    def test_wonder_skin(self):
        ws = mk("W", ability="Wonder Skin")
        a = mk("A")
        b = battle([a], [ws])
        self.assertEqual(b.get_accuracy(move("Toxic", "Poison", "Status", 0, accuracy=90), a, ws), 50)
        mb = mk("M", ability="Mold Breaker")
        b2 = battle([mb], [ws])
        self.assertEqual(b2.get_accuracy(move("Toxic", "Poison", "Status", 0, accuracy=90), mb, ws), 90)


if __name__ == "__main__":
    unittest.main()
