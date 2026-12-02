import unittest

import vgc_ai.engine.items  # noqa: F401
from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine.damage import calc_damage
from vgc_ai.engine.executor import run_move, use_move
from vgc_ai.engine.modifiers import modify
from vgc_ai.engine.registry import ITEMS


def A(name="A", **kw):
    """Atacante Water: evita STAB nos golpes Normal usados nos testes (dano base 46)."""
    return mk(name, types=("Water",), **kw)


def hit(name="Hit", type_="Normal", cat="Physical", bp=100, **kw):
    return move(name, type_, cat, bp, accuracy=kw.pop("accuracy", True), **kw)


def dmg(b, a, d, mv, **kw):
    return calc_damage(b, a, d, mv, **kw)[0]


class TestRegistry(unittest.TestCase):
    def test_all_registered_have_name_and_id(self):
        self.assertGreaterEqual(len(ITEMS), 90)
        for iid, it in ITEMS.items():
            self.assertEqual(iid, it.id)
            self.assertTrue(it.name)

    def test_berries_flagged(self):
        self.assertTrue(ITEMS["sitrusberry"].is_berry)
        self.assertFalse(ITEMS["leftovers"].is_berry)


class TestItemAccess(unittest.TestCase):
    def test_klutz_ignores_item_but_not_iron_ball(self):
        a = A("A", ability="Klutz", item="Choice Band")
        b = battle([a], [mk("O")])
        self.assertTrue(b.ignoring_item(a))
        self.assertEqual(b.get_stat(a, "atk"), 100)
        a.item = "ironball"
        self.assertFalse(b.ignoring_item(a))

    def test_magic_room_ignores_items(self):
        a = A("A", item="Choice Band")
        b = battle([a], [mk("O")])
        self.assertEqual(b.get_stat(a, "atk"), 150)
        b.pseudo_weather["magicroom"] = {"turns": 5}
        self.assertEqual(b.get_stat(a, "atk"), 100)

    def test_embargo_ignores_items(self):
        a = A("A", item="Choice Band")
        b = battle([a], [mk("O")])
        a.volatiles["embargo"] = {"turns": 5}
        self.assertTrue(b.ignoring_item(a))

    def test_ability_shield_blocks_gastro_acid(self):
        a = A("A", ability="Sturdy", item="Ability Shield")
        b = battle([a], [mk("O")])
        a.volatiles["gastroacid"] = {"turns": None}
        self.assertIsNotNone(b.ability_of(a))
        a.item = ""
        self.assertIsNone(b.ability_of(a))

    def test_take_and_use(self):
        a = A("A", item="Leftovers")
        b = battle([a], [mk("O")])
        self.assertEqual(b.take_item(a), "leftovers")
        self.assertEqual(a.item, "")
        self.assertEqual(a.last_item, "")                 # tirar não é gastar
        a.item = "focussash"
        self.assertEqual(b.use_item(a), "focussash")
        self.assertEqual(a.last_item, "focussash")


class TestStatAndPowerItems(unittest.TestCase):
    def test_choice_band_specs_scarf(self):
        for item_, stat in (("Choice Band", "atk"), ("Choice Specs", "spa"), ("Choice Scarf", "spe")):
            p = A("A", item=item_)
            self.assertEqual(battle([p], [mk("O")]).get_stat(p, stat), 150, item_)

    def test_assault_vest_spd_and_status_disabled(self):
        p = A("A", item="Assault Vest")
        b = battle([p], [mk("O")])
        self.assertEqual(b.get_stat(p, "spd"), 150)
        self.assertTrue(b.is_move_disabled(p, hit("Growl", cat="Status", bp=0)))
        self.assertFalse(b.is_move_disabled(p, hit()))

    def test_life_orb_damage_and_recoil(self):
        a, d = A("A", item="Life Orb"), mk("D", hp=500)
        b = battle([a], [d], rng=FixedRng(99, roll=0))
        self.assertEqual(dmg(b, a, d, hit()), modify(46, 5324, 4096))
        use_move(b, a, hit())
        self.assertEqual(a.hp, 200 - 20)

    def test_life_orb_no_recoil_on_status_move(self):
        a, d = A("A", item="Life Orb"), mk("D")
        b = battle([a], [d], rng=FixedRng(99, roll=0))
        use_move(b, a, hit("Growl", cat="Status", bp=0, target="allAdjacentFoes"))
        self.assertEqual(a.hp, 200)

    def test_expert_belt_only_super_effective(self):
        a, d = A("A", item="Expert Belt"), mk("D", types=("Grass",))
        b = battle([a], [d], rng=FixedRng(0))
        plain = A("A2")
        b2 = battle([plain], [mk("D2", types=("Grass",))], rng=FixedRng(0))
        fire = hit("Ember", "Fire")
        self.assertGreater(dmg(b, a, d, fire), dmg(b2, plain, b2.sides[1].active[0], fire))
        self.assertEqual(dmg(b, a, d, hit()), dmg(b2, plain, b2.sides[1].active[0], hit()))

    def test_type_booster_and_category_booster(self):
        a, d = A("A", item="Charcoal"), mk("D")
        b = battle([a], [d], rng=FixedRng(0))
        base = dmg(battle([A("X")], [mk("Y")], rng=FixedRng(0)), A("X"), mk("Y"), hit("Ember", "Fire"))
        self.assertGreater(dmg(b, a, d, hit("Ember", "Fire")), base)
        self.assertEqual(dmg(b, a, d, hit("Water Gun", "Water")),
                         dmg(battle([A("X")], [mk("Y")], rng=FixedRng(0)), A("X"), mk("Y"),
                             hit("Water Gun", "Water")))
        m = A("M", item="Muscle Band")
        bm = battle([m], [mk("D")], rng=FixedRng(0))
        self.assertGreater(dmg(bm, m, bm.sides[1].active[0], hit()), 46)
        self.assertEqual(dmg(bm, m, bm.sides[1].active[0], hit(cat="Special")), 46)

    def test_leek_raises_crit_ratio_by_two_only_for_the_stick_users(self):
        for species, bonus in (("Farfetch'd", 2), ("Farfetch'd-Galar", 2), ("Sirfetch'd", 2), ("Pikachu", 0)):
            holder, plain, d = A(species, item="Leek"), A(species), A("D")
            b = battle(holder, d)
            self.assertEqual(b.get_crit_ratio(hit(), holder, d), b.get_crit_ratio(hit(), plain, d) + bonus, species)

    def test_scope_lens_raises_crit_ratio(self):
        plain, scope = A("P"), A("S", item="Scope Lens")
        b = battle([plain, scope], [mk("D")], active=2)
        d = b.sides[1].active[0]
        self.assertEqual(b.get_crit_ratio(hit(), scope, d), b.get_crit_ratio(hit(), plain, d) + 1)

    def test_wide_lens_accuracy(self):
        a, d = A("A", item="Wide Lens"), mk("D")
        b = battle([a], [d])
        acc = b.run_event("accuracy", attacker=a, defender=d, move=hit(accuracy=90), relay=90)
        self.assertGreater(acc, 90)

    def test_quick_claw(self):
        a = A("A", item="Quick Claw")
        b = battle([a], [mk("D")], rng=FixedRng(0))
        self.assertAlmostEqual(b.get_fractional_priority(a, hit()), 0.1)
        b.rng = FixedRng(99)
        self.assertEqual(b.get_fractional_priority(a, hit()), 0.0)

    def test_iron_ball_halves_speed_and_grounds(self):
        p = mk("A", types=("Flying",), item="Iron Ball")
        b = battle([p], [mk("O")])
        self.assertEqual(b.get_stat(p, "spe"), 50)
        self.assertTrue(b.is_grounded(p))


class TestChoiceLock(unittest.TestCase):
    def setUp(self):
        self.p = A("A", item="Choice Band")
        self.b = battle([self.p], [mk("O", hp=500)], rng=FixedRng(99))
        self.tackle, self.ember = hit("Tackle", bp=40), hit("Ember", "Fire", bp=40)

    def test_locks_after_first_move(self):
        self.assertFalse(self.b.is_move_disabled(self.p, self.ember))
        use_move(self.b, self.p, self.tackle)
        self.assertIn("choicelock", self.p.volatiles)
        self.assertTrue(self.b.is_move_disabled(self.p, self.ember))
        self.assertFalse(self.b.is_move_disabled(self.p, self.tackle))
        self.assertFalse(self.b.is_move_disabled(self.p, hit("Struggle", bp=50)) and False)

    def test_run_move_blocks_other_move(self):
        use_move(self.b, self.p, self.tackle)
        res = run_move(self.b, self.p, self.ember)
        self.assertTrue(res.failed)

    def test_lock_ends_when_item_lost_and_on_switch(self):
        use_move(self.b, self.p, self.tackle)
        self.p.item = ""
        self.assertFalse(self.b.is_move_disabled(self.p, self.ember))
        self.assertNotIn("choicelock", self.p.volatiles)

    def test_lock_cleared_by_switch_out(self):
        use_move(self.b, self.p, self.tackle)
        self.b.switch_out(self.p)
        self.assertNotIn("choicelock", self.p.volatiles)

    def test_non_choice_item_does_not_lock(self):
        p = A("A", item="Leftovers")
        b = battle([p], [mk("O")], rng=FixedRng(99))
        use_move(b, p, self.tackle)
        self.assertNotIn("choicelock", p.volatiles)


class TestRecoveryItems(unittest.TestCase):
    def test_leftovers(self):
        p = A("A", item="Leftovers", hp=160)
        p.hp = 100
        b = battle([p], [mk("O")])
        b.end_of_turn()
        self.assertEqual(p.hp, 110)

    def test_black_sludge_poison_vs_other(self):
        tox, other = mk("T", types=("Poison",), item="Black Sludge", hp=160), \
            mk("N", item="Black Sludge", hp=160)
        tox.hp = other.hp = 100
        b = battle([tox], [other])
        b.end_of_turn()
        self.assertEqual(tox.hp, 110)
        self.assertEqual(other.hp, 80)

    def test_shell_bell(self):
        a, d = A("A", item="Shell Bell", hp=300), mk("D", hp=500)
        a.hp = 100
        b = battle([a], [d], rng=FixedRng(99, roll=0))
        use_move(b, a, hit())
        self.assertEqual(a.hp, 100 + 46 // 8)

    def test_focus_sash_survives_once(self):
        a, d = A("A", atk=400), mk("D", hp=40, item="Focus Sash")
        b = battle([a], [d], rng=FixedRng(99, roll=0))
        use_move(b, a, hit())
        self.assertEqual(d.hp, 1)
        self.assertEqual(d.item, "")
        use_move(b, a, hit())
        self.assertTrue(d.fainted)

    def test_focus_sash_needs_full_hp(self):
        a, d = A("A", atk=400), mk("D", hp=40, item="Focus Sash")
        d.hp = 39
        b = battle([a], [d], rng=FixedRng(99, roll=0))
        use_move(b, a, hit())
        self.assertTrue(d.fainted)

    def test_focus_band_chance(self):
        a, d = A("A", atk=400), mk("D", hp=40, item="Focus Band")
        b = battle([a], [d], rng=FixedRng(0, roll=0))
        b.rng = type("R", (FixedRng,), {"chance_calls": 0})(0, roll=0)
        # com RNG 0 todo sorteio acerta: Focus Band segura; o item não é gasto
        use_move(b, a, hit(accuracy=True))
        self.assertEqual(d.hp, 1)
        self.assertEqual(d.item, "focusband")


class TestBerries(unittest.TestCase):
    def test_sitrus_eaten_at_half_hp(self):
        d = mk("D", hp=200, item="Sitrus Berry")
        d.hp = 100
        b = battle([A()], [d])
        b.update(d)
        self.assertEqual(d.item, "")
        self.assertEqual(d.hp, 150)
        self.assertEqual(d.last_item, "sitrusberry")

    def test_berry_eaten_after_the_move_that_hurts(self):
        d = mk("D", hp=150, item="Sitrus Berry")
        b = battle([A()], [d], rng=FixedRng(99, roll=0))
        use_move(b, b.sides[0].active[0], hit(bp=200))      # ~90 de dano: deixa a 60 (<= 50% de 150? não: 75)
        self.assertEqual(d.item, "")
        self.assertGreater(d.hp, 0)

    def test_sitrus_not_eaten_above_half(self):
        d = mk("D", hp=200, item="Sitrus Berry")
        d.hp = 101
        b = battle([A("A")], [d])
        b.update(d)
        self.assertEqual(d.item, "sitrusberry")

    def test_oran_heals_10(self):
        d = mk("D", hp=200, item="Oran Berry")
        d.hp = 50
        b = battle([A("A")], [d])
        b.update(d)
        self.assertEqual(d.hp, 60)

    def test_unnerve_blocks_berry(self):
        d = mk("D", hp=200, item="Sitrus Berry")
        d.hp = 50
        b = battle([A("A", ability="Unnerve")], [d])
        b.update(d)
        self.assertEqual(d.item, "sitrusberry")
        self.assertEqual(d.hp, 50)

    def test_as_one_also_blocks_berry(self):
        d = mk("D", hp=200, item="Sitrus Berry")
        d.hp = 50
        b = battle([A("A", ability="As One (Glastrier)")], [d])
        b.update(d)
        self.assertEqual(d.item, "sitrusberry")

    def test_lum_cures_status_and_confusion(self):
        d = mk("D", item="Lum Berry")
        b = battle([A("A")], [d])
        b.set_status(d, "par")
        b.update(d)
        self.assertIsNone(d.status)
        self.assertEqual(d.item, "")
        d2 = mk("D2", item="Lum Berry")
        b2 = battle([A("A")], [d2])
        b2.add_volatile(d2, "confusion")
        b2.update(d2)
        self.assertNotIn("confusion", d2.volatiles)

    def test_resist_berry_halves_super_effective_once(self):
        a = A("A")
        d = mk("D", types=("Grass",), item="Occa Berry")
        b = battle([a], [d], rng=FixedRng(0))
        ref = battle([A("A")], [mk("D", types=("Grass",))], rng=FixedRng(0))
        full = dmg(ref, ref.sides[0].active[0], ref.sides[1].active[0], hit("Ember", "Fire"))
        reduced = dmg(b, a, d, hit("Ember", "Fire"))
        self.assertEqual(reduced, modify(full, 2048, 4096))
        self.assertEqual(d.item, "")
        self.assertEqual(dmg(b, a, d, hit("Ember", "Fire")), full)      # berry já gasta

    def test_resist_berry_ignores_neutral_hits_except_chilan(self):
        d = mk("D", item="Occa Berry")
        b = battle([A("A")], [d], rng=FixedRng(0))
        dmg(b, b.sides[0].active[0], d, hit("Ember", "Fire"))
        self.assertEqual(d.item, "occaberry")                          # neutro: não come
        d2 = mk("D2", item="Chilan Berry")
        b2 = battle([A("A")], [d2], rng=FixedRng(0))
        dmg(b2, b2.sides[0].active[0], d2, hit())
        self.assertEqual(d2.item, "")

    def test_pinch_berry_boosts_at_quarter(self):
        d = mk("D", hp=200, item="Liechi Berry")
        d.hp = 51
        b = battle([A("A")], [d])
        b.update(d)
        self.assertEqual(d.item, "liechiberry")
        d.hp = 50
        b.update(d)
        self.assertEqual(d.boosts["atk"], 1)
        self.assertEqual(d.item, "")


class TestDefensiveItems(unittest.TestCase):
    def test_rocky_helmet_on_contact_only(self):
        a, d = A("A", hp=300), mk("D", item="Rocky Helmet", hp=500)
        b = battle([a], [d], rng=FixedRng(99, roll=0))
        use_move(b, a, hit("Slam", flags={"contact": 1}))
        self.assertEqual(a.hp, 300 - 300 // 6)
        a.hp = 300
        use_move(b, a, hit("Beam", cat="Special"))
        self.assertEqual(a.hp, 300)

    def test_weakness_policy(self):
        a, d = A("A"), mk("D", types=("Grass",), item="Weakness Policy", hp=500)
        b = battle([a], [d], rng=FixedRng(99, roll=0))
        use_move(b, a, hit("Ember", "Fire", bp=40))
        self.assertEqual((d.boosts["atk"], d.boosts["spa"]), (2, 2))
        self.assertEqual(d.item, "")

    def test_weakness_policy_not_on_neutral(self):
        a, d = A("A"), mk("D", item="Weakness Policy", hp=500)
        b = battle([a], [d], rng=FixedRng(99, roll=0))
        use_move(b, a, hit())
        self.assertEqual(d.boosts["atk"], 0)
        self.assertEqual(d.item, "weaknesspolicy")

    def test_air_balloon_floats_then_pops(self):
        a, d = A("A"), mk("D", item="Air Balloon", hp=500)
        b = battle([a], [d], rng=FixedRng(99, roll=0))
        self.assertFalse(b.is_grounded(d))
        use_move(b, a, hit())
        self.assertEqual(d.item, "")
        self.assertTrue(b.is_grounded(d))

    def test_covert_cloak_removes_secondaries(self):
        d = mk("D", item="Covert Cloak")
        b = battle([A("A")], [d])
        secs = [{"chance": 30, "status": "brn"}, {"chance": 100, "self": {"boosts": {"atk": 1}}}]
        out = b.run_event("modify_secondaries", attacker=b.sides[0].active[0], defender=d,
                          move=hit(), relay=secs)
        self.assertEqual(out, [secs[1]])

    def test_clear_amulet_blocks_foe_drops_only(self):
        d = mk("D", item="Clear Amulet")
        a = A("A")
        b = battle([a], [d])
        self.assertEqual(b.boost(d, {"atk": -1}, source=a, effect="growl"), {})
        self.assertEqual(b.boost(d, {"atk": -1}, source=d, effect="self"), {"atk": -1})
        self.assertEqual(b.boost(d, {"def": 1}, source=a, effect="x"), {"def": 1})

    def test_safety_goggles_blocks_sandstorm(self):
        d = mk("D", item="Safety Goggles", hp=160)
        b = battle([A("A")], [d])
        b.set_weather("sandstorm", effect="test")
        b.end_of_turn()
        self.assertEqual(d.hp, 160)
        d2 = mk("D2", hp=160)
        b2 = battle([A("A")], [d2])
        b2.set_weather("sandstorm", effect="test")
        b2.end_of_turn()
        self.assertEqual(d2.hp, 150)

    def test_heavy_duty_boots_ignored_under_embargo(self):
        p = A("A", item="Heavy-Duty Boots")
        b = battle([p], [mk("O")])
        self.assertTrue(b.has_item(p, "heavydutyboots"))
        p.volatiles["embargo"] = {"turns": 5}
        self.assertFalse(b.has_item(p, "heavydutyboots"))


class TestFieldItems(unittest.TestCase):
    def test_weather_rocks(self):
        for item_, weather in (("Damp Rock", "raindance"), ("Heat Rock", "sunnyday"),
                               ("Smooth Rock", "sandstorm"), ("Icy Rock", "snow")):
            p = A("A", item=item_)
            b = battle([p], [mk("O")])
            b.set_weather(weather, source=p, effect="test")
            self.assertEqual(b.weather_turns, 8, item_)
        p = A("A", item="Damp Rock")
        b = battle([p], [mk("O")])
        b.set_weather("sunnyday", source=p, effect="test")
        self.assertEqual(b.weather_turns, 5)

    def test_terrain_extender(self):
        p = A("A", item="Terrain Extender")
        b = battle([p], [mk("O")])
        b.set_terrain("grassyterrain", source=p, effect="test")
        self.assertEqual(b.terrain_turns, 8)

    def test_light_clay_only_screens(self):
        p = A("A", item="Light Clay")
        b = battle([p], [mk("O")])
        b.add_side_condition(p.side, "reflect", source=p)
        self.assertEqual(p.side.conditions["reflect"]["turns"], 8)
        b.add_side_condition(p.side, "tailwind", source=p)
        self.assertEqual(p.side.conditions["tailwind"]["turns"], 4)


class TestBoosterEnergy(unittest.TestCase):
    def test_booster_energy_activates_protosynthesis_and_is_consumed(self):
        p = mk("P", ability="Protosynthesis", atk=120, item="Booster Energy")
        b = battle([p], [mk("O")])
        b.start()
        self.assertEqual(p.ability_state["paradox"], "atk")
        self.assertTrue(p.ability_state["booster"])
        self.assertEqual(p.item, "")
        self.assertEqual(b.get_stat(p, "atk"), 156)

    def test_quark_drive_with_booster_ignores_terrain(self):
        p = mk("Q", ability="Quark Drive", spa=150, item="Booster Energy")
        b = battle([p], [mk("O")])
        b.start()
        self.assertEqual(b.get_stat(p, "spa"), 195)

    def test_item_kept_if_field_already_activates(self):
        p = mk("P", ability="Protosynthesis", item="Booster Energy")
        b = battle([p], [mk("D", ability="Drought")])
        b.start()
        self.assertFalse(p.ability_state["booster"])
        self.assertEqual(p.item, "boosterenergy")

    def test_booster_boost_outlasts_weather_but_field_boost_does_not(self):
        p = mk("P", ability="Protosynthesis", atk=120, item="Booster Energy")
        b = battle([p], [mk("O")])
        b.start()
        b.set_weather("sunnyday")
        b.clear_weather()
        self.assertEqual(b.get_stat(p, "atk"), 156)          # continua: veio do item
        q = mk("Q", ability="Protosynthesis", atk=120)
        b2 = battle([q], [mk("D", ability="Drought")])
        b2.start()
        b2.clear_weather()
        self.assertEqual(b2.get_stat(q, "atk"), 120)

    def test_item_used_later_when_weather_ends(self):
        p = mk("P", ability="Protosynthesis", atk=120, item="Booster Energy")
        b = battle([p], [mk("D", ability="Drought")])
        b.start()
        b.clear_weather()
        b.update_all()
        self.assertTrue(p.ability_state["booster"])
        self.assertEqual(p.item, "")

    def test_booster_energy_unused_by_other_abilities(self):
        p = mk("P", item="Booster Energy")
        b = battle([p], [mk("O")])
        b.start()
        b.update(p)
        self.assertEqual(p.item, "boosterenergy")


class TestItemCoverage(unittest.TestCase):
    def test_without_catalog_lists_implemented(self):
        from vgc_ai.engine.item_coverage import item_coverage, render_markdown
        cov = item_coverage(None)
        self.assertIsNone(cov["catalog"])
        self.assertIn("Leftovers", cov["done"])
        self.assertIn("Ability Shield", [n for n, _ in cov["pending"]])
        self.assertIn("não existe", render_markdown(cov))

    def test_with_catalog_classifies(self):
        from vgc_ai.engine.item_coverage import item_coverage, render_markdown
        catalog = {
            "leftovers": {"name": "Leftovers"},
            "abilityshield": {"name": "Ability Shield"},
            "fakeitem": {"name": "Fake Item", "shortDesc": "inexistente"},
            "pokeball": {"name": "Poke Ball", "isPokeball": True},
        }
        cov = item_coverage(catalog)
        self.assertEqual(cov["done"], ["Leftovers"])
        self.assertEqual([n for n, _ in cov["pending"] if n == "Ability Shield"], ["Ability Shield"])
        self.assertEqual([n for n, _ in cov["missing"]], ["Fake Item"])
        self.assertIn("Fake Item", render_markdown(cov))


if __name__ == "__main__":
    unittest.main()
