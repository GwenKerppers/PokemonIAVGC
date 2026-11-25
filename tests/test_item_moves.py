"""Golpes que dependem de itens (Knock Off, Trick, Thief, Bug Bite, Fling...) e itens de espécie."""
import unittest

import vgc_ai.engine.items  # noqa: F401
from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine.damage import calc_damage
from vgc_ai.engine.executor import use_move


def A(name="A", **kw):
    return mk(name, types=("Water",), **kw)


def hit(name, type_="Normal", cat="Physical", bp=60, **kw):
    return move(name, type_, cat, bp, accuracy=kw.pop("accuracy", True), **kw)


def rng1():
    return FixedRng(1, roll=0)


def setup(atk_kw=None, def_kw=None):
    a, d = A("A", **(atk_kw or {})), mk("D", hp=900, **(def_kw or {}))
    return battle([a], [d], rng=rng1()), a, d


class TestKnockOff(unittest.TestCase):
    def test_removes_item_and_gets_power_boost(self):
        b, a, d = setup(def_kw={"item": "Leftovers"})
        b0, a0, d0 = setup()
        mv = hit("Knock Off", bp=65)
        use_move(b, a, mv)
        use_move(b0, a0, hit("Knock Off", bp=65))
        self.assertEqual(d.item, "")
        self.assertEqual(d.last_item, "")                      # derrubar não é gastar
        self.assertGreater(900 - d.hp, 900 - d0.hp)

    def test_item_less_target_takes_normal_damage_and_nothing_happens(self):
        b, a, d = setup()
        use_move(b, a, hit("Knock Off", bp=65))
        self.assertEqual(d.item, "")

    def test_sticky_hold_blocks_removal_and_boost(self):
        b, a, d = setup(def_kw={"item": "Leftovers", "ability": "Sticky Hold"})
        use_move(b, a, hit("Knock Off", bp=65))
        self.assertEqual(d.item, "leftovers")

    def test_booster_energy_cannot_be_knocked_off_paradox_holder(self):
        b, a, d = setup(def_kw={"item": "Booster Energy", "ability": "Protosynthesis"})
        b.set_weather("sunnyday", effect="test")             # o campo ativa a ability: o item fica
        b.update_all()
        self.assertEqual(d.item, "boosterenergy")
        use_move(b, a, hit("Knock Off", bp=65))
        self.assertEqual(d.item, "boosterenergy")
        d2 = mk("D2", item="Booster Energy")                 # sem a ability, pode ser derrubado
        b2 = battle([A("A2")], [d2], rng=rng1())
        use_move(b2, b2.sides[0].active[0], hit("Knock Off", bp=65))
        self.assertEqual(d2.item, "")

    def test_species_bound_item_is_kept(self):
        b, a, d = setup(def_kw={"item": "Adamant Orb"})
        d.species = "Dialga"
        use_move(b, a, hit("Knock Off", bp=65))
        self.assertEqual(d.item, "adamantorb")


class TestTrick(unittest.TestCase):
    def trick(self):
        return hit("Trick", cat="Status", bp=0)

    def test_swaps_items(self):
        b, a, d = setup({"item": "Choice Scarf"}, {"item": "Leftovers"})
        use_move(b, a, self.trick())
        self.assertEqual((a.item, d.item), ("leftovers", "choicescarf"))
        self.assertEqual(b.get_stat(d, "spe"), 150)

    def test_works_when_only_one_has_item(self):
        b, a, d = setup({"item": "Choice Scarf"}, {})
        use_move(b, a, hit("Switcheroo", cat="Status", bp=0))
        self.assertEqual((a.item, d.item), ("", "choicescarf"))

    def test_fails_without_items_or_with_sticky_hold(self):
        b, a, d = setup()
        use_move(b, a, self.trick())
        self.assertEqual((a.item, d.item), ("", ""))
        b, a, d = setup({"item": "Choice Scarf"}, {"item": "Leftovers", "ability": "Sticky Hold"})
        use_move(b, a, self.trick())
        self.assertEqual((a.item, d.item), ("choicescarf", "leftovers"))

    def test_fails_if_own_item_is_stuck(self):
        b, a, d = setup({"item": "Booster Energy", "ability": "Quark Drive"}, {"item": "Leftovers"})
        b.set_terrain("electricterrain", effect="test")      # o campo ativa a ability: o item fica
        b.update_all()
        use_move(b, a, self.trick())
        self.assertEqual((a.item, d.item), ("boosterenergy", "leftovers"))


class TestStealingMoves(unittest.TestCase):
    def test_thief_steals_only_when_attacker_has_no_item(self):
        b, a, d = setup(def_kw={"item": "Leftovers"})
        use_move(b, a, hit("Thief"))
        self.assertEqual((a.item, d.item), ("leftovers", ""))
        b, a, d = setup({"item": "Choice Band"}, {"item": "Leftovers"})
        use_move(b, a, hit("Covet"))
        self.assertEqual((a.item, d.item), ("choiceband", "leftovers"))

    def test_thief_blocked_by_sticky_hold(self):
        b, a, d = setup(def_kw={"item": "Leftovers", "ability": "Sticky Hold"})
        use_move(b, a, hit("Thief"))
        self.assertEqual((a.item, d.item), ("", "leftovers"))

    def test_bug_bite_eats_target_berry(self):
        b, a, d = setup({"hp": 400}, {"item": "Sitrus Berry"})
        a.hp = 100
        use_move(b, a, hit("Bug Bite"))
        self.assertEqual(d.item, "")
        self.assertEqual(a.hp, 200)                     # 100 + 1/4 de 400
        self.assertTrue(a.ate_berry)

    def test_pluck_ignores_non_berries(self):
        b, a, d = setup(def_kw={"item": "Leftovers"})
        use_move(b, a, hit("Pluck"))
        self.assertEqual(d.item, "leftovers")

    def test_bug_bite_not_stopped_by_unnerve(self):
        b, a, d = setup({"ability": "Unnerve", "hp": 400}, {"item": "Sitrus Berry"})
        a.hp = 100
        use_move(b, a, hit("Bug Bite"))
        self.assertEqual(a.hp, 200)

    def test_incinerate_burns_berries_only(self):
        b, a, d = setup(def_kw={"item": "Oran Berry"})
        use_move(b, a, hit("Incinerate", "Fire", "Special"))
        self.assertEqual((d.item, d.last_item), ("", ""))
        b, a, d = setup(def_kw={"item": "Leftovers"})
        use_move(b, a, hit("Incinerate", "Fire", "Special"))
        self.assertEqual(d.item, "leftovers")


class TestRecycleAndBerryMoves(unittest.TestCase):
    def test_recycle_returns_used_item(self):
        a = A("A", item="Sitrus Berry", hp=200)
        a.hp = 90                                            # come e sobe para 140 (acima de 50%)
        b = battle([a], [mk("D")], rng=rng1())
        b.update(a)
        self.assertEqual((a.item, a.hp), ("", 140))
        use_move(b, a, hit("Recycle", cat="Status", bp=0, target="self"))
        self.assertEqual((a.item, a.last_item), ("sitrusberry", ""))

    def test_recycle_fails_without_last_item_or_with_item(self):
        a = A("A", item="Leftovers")
        a.last_item = "sitrusberry"
        b = battle([a], [mk("D")], rng=rng1())
        use_move(b, a, hit("Recycle", cat="Status", bp=0, target="self"))
        self.assertEqual(a.item, "leftovers")
        a2 = A("A2")
        b2 = battle([a2], [mk("D2")], rng=rng1())
        use_move(b2, a2, hit("Recycle", cat="Status", bp=0, target="self"))
        self.assertEqual(a2.item, "")

    def test_poltergeist_needs_target_item(self):
        b, a, d = setup()
        d.types = ["Fire"]                                   # Normal seria imune a Ghost
        use_move(b, a, hit("Poltergeist", "Ghost", bp=110))
        self.assertEqual(d.hp, 900)
        b, a, d = setup(def_kw={"item": "Leftovers"})
        d.types = ["Fire"]
        use_move(b, a, hit("Poltergeist", "Ghost", bp=110))
        self.assertLess(d.hp, 900)

    def test_stuff_cheeks_needs_berry_and_eats_it(self):
        a = A("A", item="Sitrus Berry", hp=200)
        a.hp = 100
        b = battle([a], [mk("D")], rng=rng1())
        use_move(b, a, hit("Stuff Cheeks", cat="Status", bp=0, target="self"))
        self.assertEqual((a.boosts["def"], a.item, a.hp), (2, "", 150))
        a2 = A("A2", item="Leftovers")
        b2 = battle([a2], [mk("D2")], rng=rng1())
        use_move(b2, a2, hit("Stuff Cheeks", cat="Status", bp=0, target="self"))
        self.assertEqual((a2.boosts["def"], a2.item), (0, "leftovers"))

    def test_stuff_cheeks_ignores_unnerve(self):
        a = A("A", item="Sitrus Berry", hp=200)
        a.hp = 100
        b = battle([a], [mk("D", ability="Unnerve")], rng=rng1())
        use_move(b, a, hit("Stuff Cheeks", cat="Status", bp=0, target="self"))
        self.assertEqual(a.item, "")

    def test_teatime_everyone_eats_unless_unnerve(self):
        a, d = A("A", item="Sitrus Berry", hp=200), mk("D", item="Sitrus Berry", hp=200)
        a.hp = d.hp = 100
        b = battle([a], [d], rng=rng1())
        use_move(b, a, hit("Teatime", cat="Status", bp=0, target="all"))
        self.assertEqual((a.item, d.item), ("", ""))
        a, d = A("A", item="Sitrus Berry", ability="Unnerve"), mk("D", item="Sitrus Berry")
        b = battle([a], [d], rng=rng1())
        use_move(b, a, hit("Teatime", cat="Status", bp=0, target="all"))
        self.assertEqual((a.item, d.item), ("", "sitrusberry"))     # Unnerve só protege contra o rival

    def test_belch_requires_having_eaten_a_berry(self):
        a = A("A", item="Oran Berry")
        d = mk("D", hp=900)
        b = battle([a], [d], rng=rng1())
        use_move(b, a, hit("Belch", cat="Special", bp=120))
        self.assertEqual(d.hp, 900)
        b.eat_item(a)
        use_move(b, a, hit("Belch", cat="Special", bp=120))
        self.assertLess(d.hp, 900)

    def test_ate_berry_resets_when_switching_out(self):
        a, a2 = A("A", item="Oran Berry"), A("A2")
        b = battle([a, a2], [mk("D")], rng=rng1())
        b.eat_item(a)
        self.assertTrue(a.ate_berry)
        b.switch_out(a, replacement=a2)
        self.assertFalse(a.ate_berry)


class TestFling(unittest.TestCase):
    CATALOG = {
        "flameorb": {"fling": {"basePower": 30, "status": "brn"}},
        "kingsrock": {"fling": {"basePower": 30, "volatileStatus": "flinch"}},
        "sitrusberry": {"fling": {"basePower": 10}},
        "whiteherb": {"fling": {"basePower": 10}},
        "ironball": {"fling": {"basePower": 130}},
        "leftovers": {"fling": {"basePower": 10}},
    }

    def fling(self, **kw):
        return hit("Fling", "Dark", bp=0, **kw)

    def setup(self, item, **def_kw):
        b, a, d = setup({"item": item}, def_kw)
        b.catalog_items = self.CATALOG
        return b, a, d

    def test_status_item_applies_status_and_is_consumed(self):
        b, a, d = self.setup("Flame Orb")
        use_move(b, a, self.fling())
        self.assertEqual(d.status, "brn")
        self.assertLess(d.hp, 900)
        self.assertEqual((a.item, a.last_item), ("", "flameorb"))

    def test_power_comes_from_item_data(self):
        b, a, d = self.setup("Iron Ball")
        b2, a2, d2 = self.setup("Leftovers")
        use_move(b, a, self.fling())
        use_move(b2, a2, self.fling())
        self.assertGreater(900 - d.hp, 900 - d2.hp)

    def test_berry_is_eaten_by_target(self):
        b, a, d = self.setup("Sitrus Berry")
        d.hp = 300
        use_move(b, a, self.fling())
        self.assertGreater(d.hp, 300 - 20)                # recuperou 25% do máx. depois do dano

    def test_white_herb_resets_target_drops(self):
        b, a, d = self.setup("White Herb")
        d.boosts["atk"] = -2
        use_move(b, a, self.fling())
        self.assertEqual(d.boosts["atk"], 0)

    def test_flinch_item(self):
        b, a, d = self.setup("King's Rock")
        use_move(b, a, self.fling())
        self.assertIn("flinch", d.volatiles)

    def test_item_consumed_even_if_move_misses(self):
        a, d = A("A", item="Leftovers"), mk("D", hp=900)
        b = battle([a], [d], rng=FixedRng(99, roll=0))
        b.catalog_items = self.CATALOG
        use_move(b, a, self.fling(accuracy=50))
        self.assertEqual(d.hp, 900)
        self.assertEqual(a.item, "")

    def test_fails_without_item_data_or_item(self):
        b, a, d = self.setup("Choice Band")                 # sem entrada no catálogo
        use_move(b, a, self.fling())
        self.assertEqual((a.item, d.hp), ("choiceband", 900))
        b, a, d = setup()
        b.catalog_items = self.CATALOG
        use_move(b, a, self.fling())
        self.assertEqual(d.hp, 900)

    def test_fails_when_item_is_ignored(self):
        b, a, d = self.setup("Leftovers")
        a.volatiles["embargo"] = {"turns": 3}
        use_move(b, a, self.fling())
        self.assertEqual((a.item, d.hp), ("leftovers", 900))


class TestSpeciesItems(unittest.TestCase):
    def boosted(self, item_, species, type_="Steel", cat="Physical"):
        a = A("A", item=item_)
        a.species = species
        d = mk("D")
        b = battle([a], [d], rng=FixedRng(0))
        plain = A("P")
        plain.species = species
        b2 = battle([plain], [mk("D2")], rng=FixedRng(0))
        mv = hit("M", type_, cat, bp=100)
        return (calc_damage(b, a, d, mv)[0],
                calc_damage(b2, plain, b2.sides[1].active[0], mv)[0])

    def test_orbs_boost_matching_species_and_types(self):
        for item_, species, type_ in (("Adamant Orb", "Dialga", "Steel"), ("Adamant Crystal", "Dialga-Origin", "Dragon"),
                                      ("Lustrous Orb", "Palkia", "Water"), ("Griseous Orb", "Giratina-Origin", "Dragon"),
                                      ("Soul Dew", "Latios", "Psychic")):
            with_item, without = self.boosted(item_, species, type_)
            self.assertGreater(with_item, without, item_)

    def test_orb_does_nothing_for_other_species_or_types(self):
        with_item, without = self.boosted("Adamant Orb", "Pikachu", "Steel")
        self.assertEqual(with_item, without)
        with_item, without = self.boosted("Adamant Orb", "Dialga", "Fire")
        self.assertEqual(with_item, without)

    def test_light_ball_doubles_pikachu_only(self):
        p, o = mk("P", item="Light Ball"), mk("O", item="Light Ball")
        p.species, o.species = "Pikachu", "Raichu"
        b = battle([p], [o])
        self.assertEqual((b.get_stat(p, "atk"), b.get_stat(p, "spa")), (200, 200))
        self.assertEqual(b.get_stat(o, "atk"), 100)

    def test_ogerpon_masks_boost_and_stick(self):
        for item_, form in (("Wellspring Mask", "Wellspring"), ("Hearthflame Mask", "Hearthflame"),
                            ("Cornerstone Mask", "Cornerstone")):
            with_item, without = self.boosted(item_, f"Ogerpon-{form}", "Water")
            self.assertGreater(with_item, without, item_)
            a = A("A", item=item_)
            a.species = f"Ogerpon-{form}"
            b = battle([a], [mk("D")])
            self.assertFalse(b.item_removable(a))
            other = A("O", item=item_)
            self.assertTrue(battle([other], [mk("D")]).item_removable(other))

    def test_rusted_items_stick_to_zacian_and_zamazenta(self):
        z = A("Z", item="Rusted Sword")
        z.species = "Zacian-Crowned"
        self.assertFalse(battle([z], [mk("D")]).item_removable(z))


if __name__ == "__main__":
    unittest.main()
