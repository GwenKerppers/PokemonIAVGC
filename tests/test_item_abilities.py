"""Abilities que reagem a itens: Unburden, Pickup, Pickpocket, Magician, Symbiosis, Harvest,
Cud Chew, Ripen, Cheek Pouch."""
import unittest

import vgc_ai.engine.items  # noqa: F401
from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine.damage import calc_damage
from vgc_ai.engine.executor import use_move


def A(name="A", **kw):
    return mk(name, types=("Water",), **kw)


def hit(name="Hit", type_="Normal", cat="Physical", bp=40, **kw):
    return move(name, type_, cat, bp, accuracy=kw.pop("accuracy", True), **kw)


def rng1():
    return FixedRng(1, roll=0)


class TestUnburden(unittest.TestCase):
    def test_doubles_speed_after_item_is_used(self):
        p = mk("P", ability="Unburden", item="Sitrus Berry", hp=200)
        b = battle([p], [mk("O")])
        self.assertEqual(b.get_stat(p, "spe"), 100)
        p.hp = 50
        b.update(p)
        self.assertEqual(p.item, "")
        self.assertEqual(b.get_stat(p, "spe"), 200)

    def test_doubles_speed_when_item_is_knocked_off(self):
        p = mk("P", ability="Unburden", item="Leftovers", hp=900)
        a = A("A")
        b = battle([a], [p], rng=rng1())
        use_move(b, a, hit("Knock Off", bp=65))
        self.assertEqual(b.get_stat(p, "spe"), 200)

    def test_stops_when_a_new_item_arrives(self):
        p = mk("P", ability="Unburden", item="Leftovers")
        b = battle([mk("O")], [p])
        b.take_item(p)
        self.assertEqual(b.get_stat(p, "spe"), 200)
        b.set_item(p, "leftovers")
        self.assertEqual(b.get_stat(p, "spe"), 100)

    def test_trick_to_empty_target_activates_unburden(self):
        a = A("A", ability="Unburden", item="Choice Scarf")
        b = battle([a], [mk("D")], rng=rng1())
        use_move(b, a, hit("Trick", cat="Status", bp=0))
        self.assertEqual(b.get_stat(a, "spe"), 200)

    def test_no_boost_without_the_ability(self):
        p = mk("P", item="Sitrus Berry", hp=200)
        b = battle([mk("O")], [p])
        p.hp = 50
        b.update(p)
        self.assertEqual(b.get_stat(p, "spe"), 100)


class TestPickup(unittest.TestCase):
    def test_picks_item_used_this_turn_at_end_of_turn(self):
        p, q = mk("P", ability="Pickup"), mk("Q", item="Sitrus Berry", hp=200)
        b = battle([p], [q])
        q.hp = 50
        b.begin_turn()
        b.update(q)
        b.end_of_turn()
        self.assertEqual((p.item, q.last_item), ("sitrusberry", ""))

    def test_ignores_items_used_in_earlier_turns_or_when_holding_item(self):
        p, q = mk("P", ability="Pickup"), mk("Q", item="Sitrus Berry", hp=200)
        b = battle([p], [q])
        q.hp = 50
        b.update(q)
        b.begin_turn()                                       # novo turno: a marca é zerada
        b.end_of_turn()
        self.assertEqual(p.item, "")
        p2, q2 = mk("P2", ability="Pickup", item="Leftovers"), mk("Q2", item="Sitrus Berry", hp=200)
        b2 = battle([p2], [q2])
        q2.hp = 50
        b2.begin_turn()
        b2.update(q2)
        b2.end_of_turn()
        self.assertEqual(p2.item, "leftovers")


class TestThiefAbilities(unittest.TestCase):
    def test_pickpocket_steals_from_contact_attacker(self):
        a, d = A("A", item="Leftovers"), mk("D", ability="Pickpocket", hp=900)
        b = battle([a], [d], rng=rng1())
        use_move(b, a, hit("Slam", flags={"contact": 1}))
        self.assertEqual((a.item, d.item), ("", "leftovers"))

    def test_pickpocket_needs_contact_and_empty_hands(self):
        a, d = A("A", item="Leftovers"), mk("D", ability="Pickpocket", hp=900)
        b = battle([a], [d], rng=rng1())
        use_move(b, a, hit("Beam", cat="Special"))
        self.assertEqual((a.item, d.item), ("leftovers", ""))
        a2, d2 = A("A2", item="Leftovers"), mk("D2", ability="Pickpocket", item="Leftovers", hp=900)
        b2 = battle([a2], [d2], rng=rng1())
        use_move(b2, a2, hit("Slam", flags={"contact": 1}))
        self.assertEqual(a2.item, "leftovers")

    def test_pickpocket_blocked_by_sticky_hold(self):
        a = A("A", item="Leftovers", ability="Sticky Hold")
        d = mk("D", ability="Pickpocket", hp=900)
        b = battle([a], [d], rng=rng1())
        use_move(b, a, hit("Slam", flags={"contact": 1}))
        self.assertEqual((a.item, d.item), ("leftovers", ""))

    def test_magician_steals_from_target_hit(self):
        a, d = A("A", ability="Magician"), mk("D", item="Leftovers", hp=900)
        b = battle([a], [d], rng=rng1())
        use_move(b, a, hit("Beam", cat="Special"))
        self.assertEqual((a.item, d.item), ("leftovers", ""))

    def test_magician_conditions(self):
        a, d = A("A", ability="Magician", item="Choice Band"), mk("D", item="Leftovers", hp=900)
        b = battle([a], [d], rng=rng1())
        use_move(b, a, hit("Beam", cat="Special"))
        self.assertEqual(d.item, "leftovers")                # já tem item
        a2, d2 = A("A2", ability="Magician"), mk("D2", item="Leftovers", hp=900)
        b2 = battle([a2], [d2], rng=rng1())
        use_move(b2, a2, hit("Growl", cat="Status", bp=0, target="allAdjacentFoes"))
        self.assertEqual(d2.item, "leftovers")               # golpe de status não rouba


class TestSymbiosis(unittest.TestCase):
    def test_passes_item_to_ally_that_used_its_own(self):
        sym = A("Sym", ability="Symbiosis", item="Leftovers")
        ally = A("Ally", item="Sitrus Berry", hp=200)
        b = battle([sym, ally], [mk("D1"), mk("D2")], active=2)
        ally.hp = 50
        b.update(ally)
        self.assertEqual((ally.item, sym.item), ("leftovers", ""))

    def test_nothing_happens_without_own_item(self):
        sym = A("Sym", ability="Symbiosis")
        ally = A("Ally", item="Sitrus Berry", hp=200)
        b = battle([sym, ally], [mk("D1"), mk("D2")], active=2)
        ally.hp = 50
        b.update(ally)
        self.assertEqual((ally.item, sym.item), ("", ""))


class TestHarvestAndCudChew(unittest.TestCase):
    def test_harvest_always_in_sun(self):
        p = mk("P", ability="Harvest", item="Oran Berry", hp=200)
        b = battle([p], [mk("O")], rng=FixedRng(99))
        p.hp = 50
        b.update(p)
        self.assertEqual(p.item, "")
        p.hp = 200                                           # cheio: a berry colhida não é comida de novo
        b.set_weather("sunnyday", effect="test")
        b.end_of_turn()
        self.assertEqual(p.item, "oranberry")

    def test_harvest_is_a_coin_flip_otherwise(self):
        for rng, expected in ((FixedRng(99), ""), (FixedRng(0), "oranberry")):
            p = mk("P", ability="Harvest", item="Oran Berry", hp=200)
            b = battle([p], [mk("O")], rng=rng)
            p.hp = 50
            b.update(p)
            p.hp = 200
            b.end_of_turn()
            self.assertEqual(p.item, expected)

    def test_harvest_ignores_non_berries(self):
        p = mk("P", ability="Harvest", item="Focus Sash")
        b = battle([p], [mk("O")], rng=FixedRng(0))
        b.use_item(p)
        b.end_of_turn()
        self.assertEqual(p.item, "")

    def test_cud_chew_eats_again_one_turn_later(self):
        p = mk("P", ability="Cud Chew", item="Sitrus Berry", hp=200)
        b = battle([p], [mk("O")])
        p.hp = 100
        b.update(p)
        self.assertEqual(p.hp, 150)
        p.hp = 100
        b.end_of_turn()
        self.assertEqual(p.hp, 100)                          # mesmo turno: ainda não
        b.end_of_turn()
        self.assertEqual(p.hp, 150)                          # fim do turno seguinte: rumina
        b.end_of_turn()
        self.assertEqual(p.hp, 150)                          # só uma vez

    def test_cud_chew_not_for_bug_bite(self):
        p = A("P", ability="Cud Chew")
        d = mk("D", item="Sitrus Berry", hp=900)
        b = battle([p], [d], rng=rng1())
        p.hp = 100
        use_move(b, p, hit("Bug Bite", "Bug", bp=60))
        self.assertNotIn("cudchew", p.volatiles)


class TestRipenAndCheekPouch(unittest.TestCase):
    def test_ripen_doubles_healing_berries(self):
        for berry, base in (("Sitrus Berry", 50), ("Oran Berry", 10)):
            p = mk("P", ability="Ripen", item=berry, hp=200)
            b = battle([p], [mk("O")])
            p.hp = 50
            b.update(p)
            self.assertEqual(p.hp, 50 + base * 2, berry)

    def test_ripen_doubles_berry_boosts(self):
        p = mk("P", ability="Ripen", item="Liechi Berry", hp=200)
        b = battle([p], [mk("O")])
        p.hp = 40
        b.update(p)
        self.assertEqual(p.boosts["atk"], 2)

    def test_ripen_resist_berry_cuts_75_percent(self):
        a = A("A")
        d = mk("D", types=("Grass",), item="Occa Berry", ability="Ripen")
        b = battle([a], [d], rng=FixedRng(0))
        ref = battle([A("A2")], [mk("D2", types=("Grass",))], rng=FixedRng(0))
        full = calc_damage(ref, ref.sides[0].active[0], ref.sides[1].active[0], hit("Ember", "Fire", "Special", 100))[0]
        cut = calc_damage(b, a, d, hit("Ember", "Fire", "Special", 100))[0]
        self.assertLessEqual(abs(cut - full // 4), 1)

    def test_ripen_jaboca_hurts_double(self):
        a, d = A("A", hp=400), mk("D", item="Jaboca Berry", ability="Ripen", hp=900)
        b = battle([a], [d], rng=rng1())
        use_move(b, a, hit("Slam"))
        self.assertEqual(a.hp, 400 - 400 // 4)

    def test_cheek_pouch_heals_when_eating(self):
        p = mk("P", ability="Cheek Pouch", item="Oran Berry", hp=300)
        b = battle([p], [mk("O")])
        p.hp = 50
        b.update(p)
        self.assertEqual(p.hp, 50 + 10 + 100)

    def test_cheek_pouch_also_for_stolen_berry(self):
        a = A("A", ability="Cheek Pouch", hp=300)
        d = mk("D", item="Oran Berry", hp=900)
        b = battle([a], [d], rng=rng1())
        a.hp = 100
        use_move(b, a, hit("Bug Bite", "Bug", bp=60))
        self.assertEqual(a.hp, 100 + 10 + 100)


if __name__ == "__main__":
    unittest.main()
