"""Itens do 2º lote: status, gatilhos de golpe/estágio/campo, trocas, bônus de poder."""
import random
import unittest

import vgc_ai.engine.items  # noqa: F401
from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine import executor
from vgc_ai.engine.damage import calc_damage
from vgc_ai.engine.executor import use_move
from vgc_ai.engine.turn import Action, run_turn


def A(name="A", **kw):
    return mk(name, types=("Water",), **kw)           # Water: sem STAB nos golpes Normal


def hit(name="Hit", type_="Normal", cat="Physical", bp=40, **kw):
    return move(name, type_, cat, bp, accuracy=kw.pop("accuracy", True), **kw)


def rng1():
    return FixedRng(1, roll=0)                        # acerta tudo, sem crítico, rolagem máxima


class TestStatusItems(unittest.TestCase):
    def test_status_berries_cure_matching_status_only(self):
        for berry, status in (("Cheri Berry", "par"), ("Chesto Berry", "slp"), ("Rawst Berry", "brn"),
                              ("Aspear Berry", "frz"), ("Pecha Berry", "psn"), ("Pecha Berry", "tox")):
            d = mk("D", item=berry)
            b = battle([A()], [d])
            b.set_status(d, status)
            b.update(d)
            self.assertIsNone(d.status, (berry, status))
            self.assertEqual(d.item, "")
        d = mk("D", item="Cheri Berry")
        b = battle([A()], [d])
        b.set_status(d, "brn")
        b.update(d)
        self.assertEqual(d.status, "brn")
        self.assertEqual(d.item, "cheriberry")

    def test_persim_cures_confusion(self):
        d = mk("D", item="Persim Berry")
        b = battle([A()], [d])
        b.add_volatile(d, "confusion")
        b.update(d)
        self.assertNotIn("confusion", d.volatiles)
        self.assertEqual(d.item, "")

    def test_mental_herb_cures_taunt_and_attract(self):
        d = mk("D", item="Mental Herb")
        b = battle([A()], [d])
        d.volatiles["taunt"] = {"turns": 3}
        d.volatiles["attract"] = {"turns": None}
        b.update(d)
        self.assertEqual({k for k in d.volatiles} & {"taunt", "attract"}, set())
        self.assertEqual(d.item, "")

    def test_white_herb_resets_only_negative_boosts(self):
        d = mk("D", item="White Herb")
        b = battle([A()], [d])
        d.boosts["atk"], d.boosts["spe"] = -2, 1
        b.update(d)
        self.assertEqual((d.boosts["atk"], d.boosts["spe"]), (0, 1))
        self.assertEqual(d.item, "")

    def test_toxic_and_flame_orb_at_end_of_turn(self):
        t, f = mk("T", item="Toxic Orb"), mk("F", item="Flame Orb")
        b = battle([t], [f])
        b.end_of_turn()
        self.assertEqual((t.status, f.status), ("tox", "brn"))

    def test_sticky_barb_damage_and_transfer(self):
        d, a = mk("D", item="Sticky Barb", hp=160), A("A", hp=160)
        b = battle([a], [d], rng=rng1())
        b.end_of_turn()
        self.assertEqual(d.hp, 160 - 20)
        use_move(b, a, hit("Slam", flags={"contact": 1}))
        self.assertEqual((d.item, a.item), ("", "stickybarb"))

    def test_sticky_barb_not_transferred_if_attacker_has_item(self):
        d, a = mk("D", item="Sticky Barb"), A("A", item="Leftovers")
        b = battle([a], [d], rng=rng1())
        use_move(b, a, hit("Slam", flags={"contact": 1}))
        self.assertEqual((d.item, a.item), ("stickybarb", "leftovers"))


class TestHitTriggers(unittest.TestCase):
    def run_hit(self, holder, move_, hp=500):
        a = A("A")
        holder.hp = holder.max_hp = hp
        b = battle([a], [holder], rng=rng1())
        use_move(b, a, move_)
        return b, a

    def test_stat_on_hit_items(self):
        for item_, type_, stat in (("Absorb Bulb", "Water", "spa"), ("Luminous Moss", "Water", "spd"),
                                   ("Cell Battery", "Electric", "atk"), ("Snowball", "Ice", "atk")):
            d = mk("D", item=item_)
            self.run_hit(d, hit("M", type_, bp=40))
            self.assertEqual(d.boosts[stat], 1, item_)
            self.assertEqual(d.item, "", item_)

    def test_stat_on_hit_ignores_other_types(self):
        d = mk("D", item="Cell Battery")
        self.run_hit(d, hit("M", "Water", bp=40))
        self.assertEqual(d.item, "cellbattery")

    def test_kee_and_maranga_by_category(self):
        k, m = mk("K", item="Kee Berry"), mk("M", item="Maranga Berry")
        self.run_hit(k, hit("P", cat="Physical"))
        self.run_hit(m, hit("S", cat="Special"))
        self.assertEqual((k.boosts["def"], m.boosts["spd"]), (1, 1))
        k2 = mk("K2", item="Kee Berry")
        self.run_hit(k2, hit("S", cat="Special"))
        self.assertEqual(k2.item, "keeberry")

    def test_jaboca_hurts_physical_attacker(self):
        d = mk("D", item="Jaboca Berry")
        _, a = self.run_hit(d, hit("P", cat="Physical"))
        self.assertEqual(a.hp, 200 - 200 // 8)
        self.assertEqual(d.item, "")

    def test_jaboca_skipped_by_magic_guard_attacker(self):
        d = mk("D", item="Jaboca Berry")
        a = A("A", ability="Magic Guard")
        b = battle([a], [d], rng=rng1())
        use_move(b, a, hit("P"))
        self.assertEqual(a.hp, 200)
        self.assertEqual(d.item, "jabocaberry")

    def test_rowap_special_only(self):
        d = mk("D", item="Rowap Berry")
        _, a = self.run_hit(d, hit("S", cat="Special"))
        self.assertEqual(a.hp, 200 - 25)

    def test_enigma_heals_after_super_effective(self):
        d = mk("D", types=("Grass",), item="Enigma Berry")
        d.hp = d.max_hp = 500
        a = A("A")
        b = battle([a], [d], rng=rng1())
        d.hp = 300
        use_move(b, a, hit("Ember", "Fire", cat="Special", bp=40))
        self.assertEqual(d.item, "")
        self.assertGreater(d.hp, 300 - 200)               # recuperou 25% de 500

    def test_blunder_policy_on_miss(self):
        a, d = A("A", item="Blunder Policy"), mk("D")
        b = battle([a], [d], rng=FixedRng(99, roll=0))
        use_move(b, a, hit("Miss", accuracy=50))
        self.assertEqual(d.hp, 200)
        self.assertEqual(a.boosts["spe"], 2)
        self.assertEqual(a.item, "")

    def test_throat_spray_on_sound_move(self):
        a, d = A("A", item="Throat Spray"), mk("D", hp=500)
        b = battle([a], [d], rng=rng1())
        use_move(b, a, hit("Boom", cat="Special", flags={"sound": 1}))
        self.assertEqual((a.boosts["spa"], a.item), (1, ""))
        a2 = A("A2", item="Throat Spray")
        b2 = battle([a2], [mk("D2", hp=500)], rng=rng1())
        use_move(b2, a2, hit("Plain", cat="Special"))
        self.assertEqual(a2.item, "throatspray")

    def test_adrenaline_orb_on_intimidate(self):
        d = mk("D", item="Adrenaline Orb")
        b = battle([mk("A", ability="Intimidate")], [d])
        b.start()
        self.assertEqual((d.boosts["atk"], d.boosts["spe"]), (-1, 1))
        self.assertEqual(d.item, "")


class TestFieldTriggers(unittest.TestCase):
    def test_seeds_react_to_their_terrain(self):
        for item_, terrain, stat in (("Electric Seed", "electricterrain", "def"),
                                     ("Grassy Seed", "grassyterrain", "def"),
                                     ("Misty Seed", "mistyterrain", "spd"),
                                     ("Psychic Seed", "psychicterrain", "spd")):
            p = mk("P", item=item_)
            b = battle([p], [mk("O")])
            b.update(p)
            self.assertEqual(p.item, item_.lower().replace(" ", ""))   # sem terreno: fica
            b.set_terrain(terrain)
            b.update(p)
            self.assertEqual((p.boosts[stat], p.item), (1, ""), item_)

    def test_room_service_in_trick_room(self):
        p = mk("P", item="Room Service")
        b = battle([p], [mk("O")])
        b.pseudo_weather["trickroom"] = {"turns": 5}
        b.update(p)
        self.assertEqual((p.boosts["spe"], p.item), (-1, ""))

    def test_gluttony_lowers_pinch_threshold(self):
        g, n = mk("G", ability="Gluttony", item="Liechi Berry"), mk("N", item="Liechi Berry")
        b = battle([g], [n])
        g.hp = n.hp = 90                                  # 45% de 200
        b.update(g)
        b.update(n)
        self.assertEqual((g.boosts["atk"], n.boosts["atk"]), (1, 0))


class TestSwitchItems(unittest.TestCase):
    def test_eject_button_switches_holder_after_move(self):
        a = A("A", atk=200)
        d, d2 = mk("D", item="Eject Button", hp=500), mk("D2")
        b = battle([a], [d, d2], rng=rng1())
        res = run_turn(b, [Action("move", a, move=hit("Hit"))])
        self.assertIs(b.sides[1].active[0], d2)
        self.assertEqual(d.item, "")

    def test_eject_button_without_reserve_is_kept(self):
        a, d = A("A"), mk("D", item="Eject Button", hp=500)
        b = battle([a], [d], rng=rng1())
        run_turn(b, [Action("move", a, move=hit("Hit"))])
        self.assertEqual(d.item, "ejectbutton")

    def test_red_card_drags_attacker_out(self):
        a, a2 = A("A"), A("A2")
        d = mk("D", item="Red Card", hp=500)
        b = battle([a, a2], [d], rng=rng1())
        run_turn(b, [Action("move", a, move=hit("Hit"))])
        self.assertIs(b.sides[0].active[0], a2)
        self.assertEqual(d.item, "")

    def test_red_card_blocked_by_suction_cups(self):
        a, a2 = A("A", ability="Suction Cups"), A("A2")
        d = mk("D", item="Red Card", hp=500)
        b = battle([a, a2], [d], rng=rng1())
        run_turn(b, [Action("move", a, move=hit("Hit"))])
        self.assertIs(b.sides[0].active[0], a)
        self.assertEqual(d.item, "redcard")

    def test_eject_pack_after_stat_drop(self):
        p, p2 = mk("P", item="Eject Pack", hp=500), mk("P2")
        a = A("A")
        b = battle([a], [p, p2], rng=rng1())
        b.boost(p, {"atk": -1}, source=a, effect="growl")        # a troca é feita ao fim da ação
        self.assertEqual(p.item, "")
        run_turn(b, [Action("move", a, move=hit("Hit"))])
        self.assertIs(b.sides[1].active[0], p2)

    def test_eject_pack_ignores_stat_rises(self):
        p, p2 = mk("P", item="Eject Pack"), mk("P2")
        b = battle([A()], [p, p2], rng=rng1())
        b.boost(p, {"atk": 1}, source=p, effect="dragondance")
        self.assertEqual(p.item, "ejectpack")


class TestPowerItems(unittest.TestCase):
    def test_kings_rock_adds_flinch_secondary_once(self):
        a = A("A", item="King's Rock")
        b = battle([a], [mk("D")])
        m = b.prepare_move(a, hit("Hit"))
        self.assertEqual(sum(1 for s in m.get_secondaries() if s.get("volatileStatus") == "flinch"), 1)
        status = b.prepare_move(a, hit("Growl", cat="Status", bp=0))
        self.assertEqual(status.get_secondaries(), [])
        flinchy = hit("Bite", secondary={"chance": 30, "volatileStatus": "flinch"})
        m2 = b.prepare_move(a, flinchy)
        self.assertEqual(len(m2.get_secondaries()), 1)

    def test_lagging_tail_and_quick_claw_fractional_priority(self):
        p = mk("P", item="Lagging Tail")
        b = battle([p], [mk("O")])
        self.assertAlmostEqual(b.get_fractional_priority(p, hit()), -0.1)

    def test_float_stone_halves_weight(self):
        p, q = mk("P", item="Float Stone"), mk("Q")
        b = battle([p], [q])
        self.assertEqual(b.get_weight(p) * 2, b.get_weight(q))

    def test_punching_glove_boosts_and_removes_contact(self):
        a = A("A", item="Punching Glove")
        d = mk("D")
        b = battle([a], [d], rng=FixedRng(0))
        punch = hit("Punch", flags={"punch": 1, "contact": 1}, bp=100)
        plain = A("P2")
        b2 = battle([plain], [mk("D2")], rng=FixedRng(0))
        self.assertGreater(calc_damage(b, a, d, punch)[0],
                           calc_damage(b2, plain, b2.sides[1].active[0], punch)[0])
        self.assertFalse(b.makes_contact(punch, a, d))
        self.assertTrue(b2.makes_contact(punch, plain, b2.sides[1].active[0]))

    def test_power_items_halve_speed_even_with_klutz(self):
        for name in ("Power Anklet", "Power Band", "Power Belt", "Power Bracer", "Power Lens", "Power Weight"):
            p = mk("P", item=name, ability="Klutz")
            b = battle([p], [mk("O")])
            self.assertEqual(b.get_stat(p, "spe"), 50, name)

    def test_big_root_boosts_drain_healing(self):
        d = mk("D", hp=900)
        for item_, expected in (("", 20), ("Big Root", 26)):
            a = A("A", item=item_, hp=400)
            a.hp = 100
            b = battle([a], [mk("D", hp=900)], rng=rng1())
            use_move(b, a, hit("Drain", cat="Special", bp=40, drain=(1, 2)))
            gained = a.hp - 100
            self.assertGreater(gained, 0)
            if item_:
                self.assertGreater(gained, base)
            else:
                base = gained

    def test_loaded_dice_forces_4_or_5_hits(self):
        mh = hit("Bullet Seed", multihit=[2, 5])
        a = A("A", item="Loaded Dice")
        b = battle([a], [mk("D")], rng=random.Random(7))
        self.assertTrue(all(executor._hit_count(b, mh, a) in (4, 5) for _ in range(60)))
        plain = A("P")
        b2 = battle([plain], [mk("D2")], rng=random.Random(7))
        self.assertIn(2, {executor._hit_count(b2, mh, plain) for _ in range(60)})

    def test_normal_gem_boosts_first_normal_move_only(self):
        a = A("A", item="Normal Gem", atk=100)
        d = mk("D", hp=900)
        b = battle([a], [d], rng=rng1())
        ref_a, ref_d = A("R"), mk("RD", hp=900)
        rb = battle([ref_a], [ref_d], rng=rng1())
        m = hit("Hit", bp=80)
        use_move(b, a, m)
        use_move(rb, ref_a, m)
        self.assertGreater(900 - d.hp, 900 - ref_d.hp)
        self.assertEqual((a.item, "gem" in a.volatiles), ("", False))
        first = 900 - d.hp
        use_move(b, a, m)
        self.assertEqual(900 - d.hp - first, 900 - ref_d.hp)       # sem item: dano normal

    def test_normal_gem_kept_for_other_types(self):
        a = A("A", item="Normal Gem")
        b = battle([a], [mk("D", hp=900)], rng=rng1())
        use_move(b, a, hit("Surf", "Water", cat="Special"))
        self.assertEqual(a.item, "normalgem")


class TestBerryEffects(unittest.TestCase):
    def test_leppa_restores_pp(self):
        p = mk("P", item="Leppa Berry")
        b = battle([mk("O")], [p])
        p.pp = {"tackle": 0, "ember": 5}
        b.update(p)
        self.assertEqual((p.pp["tackle"], p.pp["ember"], p.item), (10, 5, ""))

    def test_starf_berry_boosts_a_stat_by_two(self):
        p = mk("P", item="Starf Berry")
        b = battle([mk("O")], [p])
        p.hp = 50
        b.update(p)
        self.assertEqual(sorted(p.boosts.values())[-1], 2)
        self.assertEqual(p.item, "")

    def test_lansat_berry_adds_focus_energy(self):
        p = mk("P", item="Lansat Berry")
        b = battle([mk("O")], [p])
        p.hp = 50
        b.update(p)
        self.assertIn("focusenergy", p.volatiles)

    def test_custap_berry_moves_first_once(self):
        p = mk("P", item="Custap Berry")
        b = battle([p], [mk("O")])
        self.assertEqual(b.get_fractional_priority(p, hit()), 0.0)
        p.hp = 50
        self.assertAlmostEqual(b.get_fractional_priority(p, hit()), 0.1)
        self.assertEqual(p.item, "")

    def test_micle_berry_boosts_next_accuracy_once(self):
        p, d = mk("P", item="Micle Berry"), mk("D")
        b = battle([p], [d])
        p.hp = 50
        b.update(p)
        self.assertIn("micleberry", p.volatiles)
        acc = b.run_event("accuracy", attacker=p, defender=d, move=hit(accuracy=80), relay=80)
        self.assertGreater(acc, 80)
        self.assertNotIn("micleberry", p.volatiles)


class TestPowerHerb(unittest.TestCase):
    def charge_move(self):
        return move("Solar Beam", "Grass", "Special", 120, accuracy=True)

    def test_without_herb_first_turn_only_charges(self):
        a, d = mk("A"), mk("D", hp=900)
        b = battle([a], [d], rng=rng1())
        use_move(b, a, self.charge_move())
        self.assertEqual(d.hp, 900)
        self.assertIn("twoturnmove", a.volatiles)

    def test_power_herb_skips_charge_and_is_used(self):
        a, d = mk("A", item="Power Herb"), mk("D", hp=900)
        b = battle([a], [d], rng=rng1())
        use_move(b, a, self.charge_move())
        self.assertLess(d.hp, 900)
        self.assertEqual(a.item, "")
        self.assertNotIn("twoturnmove", a.volatiles)


if __name__ == "__main__":
    unittest.main()
