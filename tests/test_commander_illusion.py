"""Commander + Order Up, Opportunist, Mirror Herb, Illusion e Comatose."""
import unittest

import vgc_ai.engine.items  # noqa: F401
from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine.executor import use_move
from vgc_ai.engine.registry import ABILITIES
from vgc_ai.engine.turn import Action, run_turn


def hit(name="Hit", type_="Normal", cat="Physical", bp=60, **kw):
    return move(name, type_, cat, bp, accuracy=kw.pop("accuracy", True), **kw)


def status(name, **kw):
    return move(name, "Normal", "Status", 0, accuracy=True, **kw)


def rng1():
    return FixedRng(1, roll=0)


def pair(tat_species="Tatsugiri-Curly", dondozo_species="Dondozo"):
    tat = mk("Tat", types=("Dragon", "Water"), ability="Commander", hp=100)
    don = mk("Don", types=("Water",), hp=300)
    tat.species, don.species = tat_species, dondozo_species
    return tat, don


class TestCommander(unittest.TestCase):
    def setUp(self):
        self.tat, self.don = pair()
        self.f1, self.f2 = mk("F1", hp=900), mk("F2", hp=900)
        self.b = battle([self.tat, self.don], [self.f1, self.f2], rng=rng1(), active=2)

    def test_tatsugiri_enters_dondozo_and_boosts_it(self):
        self.b.start()
        self.assertIn("commanding", self.tat.volatiles)
        self.assertIn("commanded", self.don.volatiles)
        self.assertEqual([self.don.boosts[s] for s in ("atk", "def", "spa", "spd", "spe")], [2] * 5)

    def test_tatsugiri_cannot_be_targeted_or_switched(self):
        self.b.start()
        use_move(self.b, self.f1, hit("Slam"), chosen_target=self.tat)
        self.assertEqual(self.tat.hp, 100)
        self.assertFalse(self.b.can_switch(self.tat))
        self.assertFalse(self.b.can_switch(self.don))

    def test_tatsugiri_does_not_act(self):
        self.b.start()
        res = run_turn(self.b, [Action("move", self.tat, move=hit("Slam")),
                                Action("move", self.don, move=hit("Wave Crash", "Water", bp=60), target=self.f1)])
        acted = [a.pokemon for a, _ in res.results]
        self.assertNotIn(self.tat, acted)
        self.assertIn(self.don, acted)

    def test_not_in_singles_or_with_other_species(self):
        t, d = pair()
        b = battle([t], [mk("F")], rng=rng1(), active=1)
        b.start()
        self.assertNotIn("commanding", t.volatiles)
        t2, d2 = pair(dondozo_species="Wailord")
        b2 = battle([t2, d2], [mk("F1"), mk("F2")], active=2)
        b2.start()
        self.assertNotIn("commanding", t2.volatiles)
        self.assertEqual(d2.boosts["atk"], 0)

    def test_commanding_ends_when_dondozo_faints(self):
        self.b.start()
        self.b.faint(self.don)
        self.b.update(self.tat)
        self.assertNotIn("commanding", self.tat.volatiles)

    def test_order_up_boost_depends_on_tatsugiri_form(self):
        for form, stat in (("Tatsugiri-Droopy", "def"), ("Tatsugiri-Stretchy", "spe"), ("Tatsugiri-Curly", "atk")):
            tat, don = pair(form)
            f1, f2 = mk("F1", hp=900), mk("F2", hp=900)
            b = battle([tat, don], [f1, f2], rng=rng1(), active=2)
            b.start()
            before = don.boosts[stat]
            use_move(b, don, hit("Order Up", "Dragon", bp=80), chosen_target=f1)
            self.assertEqual(don.boosts[stat], before + 1, form)

    def test_order_up_without_commander_gives_nothing(self):
        don = mk("Don", hp=300)
        don.species = "Dondozo"
        f = mk("F", hp=900)
        b = battle([don], [f], rng=rng1(), active=1)
        use_move(b, don, hit("Order Up", "Dragon", bp=80))
        self.assertEqual(sum(don.boosts.values()), 0)


class TestBoostCopying(unittest.TestCase):
    def test_opportunist_copies_foe_boosts_not_drops(self):
        opp, foe = mk("Opp", ability="Opportunist"), mk("Foe")
        b = battle([opp], [foe])
        b.boost(foe, {"atk": 2, "spe": 1, "def": -1}, source=foe, effect="swordsdance")
        self.assertEqual((opp.boosts["atk"], opp.boosts["spe"], opp.boosts["def"]), (2, 1, 0))

    def test_two_opportunists_do_not_loop(self):
        o1, o2 = mk("O1", ability="Opportunist"), mk("O2", ability="Opportunist")
        b = battle([o1], [o2])
        b.boost(o2, {"atk": 1}, source=o2, effect="x")
        self.assertEqual((o1.boosts["atk"], o2.boosts["atk"]), (1, 1))

    def test_mirror_herb_copies_after_the_action(self):
        holder, foe = mk("H", item="Mirror Herb"), mk("F")
        b = battle([holder], [foe])
        b.boost(foe, {"atk": 2}, source=foe, effect="swordsdance")
        b.boost(foe, {"spe": 1, "def": -1}, source=foe, effect="x")
        self.assertEqual(holder.boosts["atk"], 0)
        b.update(holder)
        self.assertEqual((holder.boosts["atk"], holder.boosts["spe"], holder.boosts["def"]), (2, 1, 0))
        self.assertEqual(holder.item, "")

    def test_mirror_herb_ignores_drops_only(self):
        holder, foe = mk("H", item="Mirror Herb"), mk("F")
        b = battle([holder], [foe])
        b.boost(foe, {"atk": -1}, source=holder, effect="growl")
        b.update(holder)
        self.assertEqual(holder.item, "mirrorherb")


class TestIllusion(unittest.TestCase):
    def test_disguises_as_last_reserve(self):
        z = mk("Zoroark", ability="Illusion")
        r1, r2 = mk("Res1"), mk("Res2")
        b = battle([z, r1, r2], [mk("F")])
        b.start()
        self.assertEqual(b.apparent_name(z), "Res2")
        self.assertEqual(b.apparent_name(r1), "Res1")

    def test_breaks_when_hit_by_a_move(self):
        z = mk("Zoroark", ability="Illusion", hp=900)
        a = mk("A")
        b = battle([z, mk("Res")], [a], rng=rng1())
        b.start()
        use_move(b, a, hit("Slam"))
        self.assertEqual(b.apparent_name(z), "Zoroark")

    def test_no_illusion_without_reserves(self):
        z = mk("Zoroark", ability="Illusion")
        b = battle([z], [mk("F")])
        b.start()
        self.assertEqual(b.apparent_name(z), "Zoroark")


class TestComatose(unittest.TestCase):
    def test_comatose_is_complete(self):
        self.assertFalse(ABILITIES["comatose"].pending)

    def test_comatose_uses_sleep_talk_and_resists_status(self):
        c = mk("C", ability="Comatose", hp=900)
        c.moves = [status("Sleep Talk"), hit("Tackle", bp=40)]
        foe = mk("F", hp=900)
        b = battle([c], [foe], rng=rng1())
        self.assertFalse(b.set_status(c, "par"))
        use_move(b, c, status("Sleep Talk"))
        self.assertLess(foe.hp, 900)                    # chamou Tackle: Comatose conta como dormindo


if __name__ == "__main__":
    unittest.main()
