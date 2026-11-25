"""Mimic, Sketch, Transform, Imposter, Reflect Type, Struggle, Retaliate, Spite, Topsy-Turvy,
Tidy Up, Population Bomb, Uproar e Judgment."""
import unittest

import vgc_ai.engine.items  # noqa: F401
from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine.executor import use_move
from vgc_ai.engine.turn import Action, run_turn


def A(name="A", **kw):
    return mk(name, types=("Water",), **kw)


def status(name, **kw):
    return move(name, "Normal", "Status", 0, accuracy=kw.pop("accuracy", True), **kw)


def hit(name="Hit", type_="Normal", cat="Physical", bp=60, **kw):
    return move(name, type_, cat, bp, accuracy=kw.pop("accuracy", True), **kw)


def rng1():
    return FixedRng(1, roll=0)


def prepare(b, attacker, mv):
    """Como o use_move prepara o golpe: cópia + ganchos do item + on_modify_move do golpe."""
    from vgc_ai.engine.special_moves import SPECIAL_MOVES
    m = b.prepare_move(attacker, mv)
    handler = SPECIAL_MOVES.get(m.id)
    if handler is not None and hasattr(handler, "on_modify_move"):
        handler.on_modify_move(b, attacker, m)
    return m


def duel(atk_kw=None, def_kw=None, **kw):
    a, d = A("A", **(atk_kw or {})), mk("D", hp=900, **(def_kw or {}))
    return battle([a], [d], rng=rng1(), **kw), a, d


class TestMimicAndSketch(unittest.TestCase):
    def setUp(self):
        self.b, self.a, self.d = duel()
        self.mimic, self.sketch = status("Mimic", flags={}), status("Sketch", flags={})
        self.ember = hit("Ember", "Fire", "Special", 40, pp=25)
        self.d.moves, self.d.last_move = [self.ember], "ember"
        self.a.moves = [self.mimic, hit("Tackle", bp=40, pp=35)]

    def test_mimic_replaces_its_slot_until_switch_out(self):
        use_move(self.b, self.a, self.mimic)
        self.assertEqual([m.id for m in self.a.moves], ["ember", "tackle"])
        self.assertEqual(self.a.pp["ember"], 25)
        self.b.switch_out(self.a)
        self.assertEqual([m.id for m in self.a.moves], ["mimic", "tackle"])

    def test_mimic_fails_without_last_move_with_flag_or_known_move(self):
        self.d.last_move = None
        use_move(self.b, self.a, self.mimic)
        self.assertEqual(self.a.moves[0].id, "mimic")
        self.d.last_move = "ember"
        self.ember.flags["failmimic"] = 1
        use_move(self.b, self.a, self.mimic)
        self.assertEqual(self.a.moves[0].id, "mimic")
        self.ember.flags.clear()
        self.a.moves.append(hit("Ember", "Fire", "Special", 40))
        use_move(self.b, self.a, self.mimic)
        self.assertEqual(self.a.moves[0].id, "mimic")

    def test_sketch_is_permanent(self):
        self.a.moves = [self.sketch]
        use_move(self.b, self.a, self.sketch)
        self.assertEqual(self.a.moves[0].id, "ember")
        self.b.switch_out(self.a)
        self.assertEqual(self.a.moves[0].id, "ember")

    def test_sketch_fails_for_nosketch_moves(self):
        self.a.moves = [self.sketch]
        self.ember.flags["nosketch"] = 1
        use_move(self.b, self.a, self.sketch)
        self.assertEqual(self.a.moves[0].id, "sketch")

    def test_mimic_while_transformed_fails(self):
        self.b.transform_into(self.a, self.d)
        self.a.moves = [self.mimic]
        use_move(self.b, self.a, self.mimic)
        self.assertEqual(self.a.moves[0].id, "mimic")


class TestTransform(unittest.TestCase):
    def setUp(self):
        self.a = A("Ditto", hp=100, atk=50, spe=40)
        self.a.species = "Ditto"
        self.d = mk("Target", types=("Fire", "Flying"), ability="Blaze", hp=300, atk=120, spe=90)
        self.d.species, self.d.weight = "Charizard", 905
        self.d.base_stats = {"atk": 84}
        self.d.boosts["atk"] = 2
        self.d.moves = [hit("Ember", "Fire", "Special", 40, pp=25), hit("Slash", bp=70, pp=20)]
        self.a.moves = [status("Transform")]
        self.b = battle([self.a], [self.d], rng=rng1())

    def test_copies_everything_but_hp(self):
        use_move(self.b, self.a, status("Transform"))
        self.assertEqual((self.a.species, self.a.weight), ("Charizard", 905))
        self.assertEqual((self.a.stats["atk"], self.a.stats["spe"], self.a.max_hp), (120, 90, 100))
        self.assertEqual((self.a.types, self.a.ability, self.a.boosts["atk"]), (["Fire", "Flying"], "blaze", 2))
        self.assertEqual([(m.id, m.pp) for m in self.a.moves], [("ember", 5), ("slash", 5)])
        self.assertEqual(self.a.pp, {"ember": 5, "slash": 5})

    def test_reverts_on_switch_out(self):
        use_move(self.b, self.a, status("Transform"))
        self.b.switch_out(self.a)
        self.assertEqual((self.a.species, self.a.stats["atk"], self.a.types, self.a.ability),
                         ("Ditto", 50, ["Water"], ""))
        self.assertEqual([m.id for m in self.a.moves], ["transform"])
        self.assertEqual(self.a.boosts["atk"], 0)

    def test_fails_against_substitute_or_transformed(self):
        self.d.volatiles["substitute"] = {"hp": 50}
        use_move(self.b, self.a, status("Transform"))
        self.assertEqual(self.a.species, "Ditto")
        del self.d.volatiles["substitute"]
        use_move(self.b, self.a, status("Transform"))
        self.assertEqual(self.a.species, "Charizard")
        use_move(self.b, self.a, status("Transform"))            # já transformado: nada muda
        self.assertEqual(self.a.species, "Charizard")

    def test_imposter_transforms_on_switch_in(self):
        imp = mk("Imp", ability="Imposter", hp=100, atk=10)
        imp.moves = []
        foe = mk("Foe", types=("Ghost",), atk=130)
        foe.species = "Gengar"
        foe.moves = [hit("Shadow Ball", "Ghost", "Special", 80, pp=15)]
        b = battle([imp], [foe])
        b.start()
        self.assertEqual((imp.species, imp.types, imp.stats["atk"]), ("Gengar", ["Ghost"], 130))

    def test_imposter_picks_opposite_slot_in_doubles(self):
        imp, other = mk("Imp", ability="Imposter"), mk("Other")
        f1, f2 = mk("F1"), mk("F2")
        f1.species, f2.species = "Alpha", "Beta"
        f1.moves = f2.moves = []
        b = battle([imp, other], [f1, f2], active=2)
        b.start()
        self.assertEqual(imp.species, "Beta")                    # posição 0 vê o último da frente

    def test_reflect_type_and_type_reset(self):
        a = A("A")
        a.species = "Pikachu"
        d = mk("D", types=("Ghost", "Dragon"))
        b = battle([a], [d], rng=rng1())
        use_move(b, a, status("Reflect Type"))
        self.assertEqual(a.types, ["Ghost", "Dragon"])
        b.switch_out(a)
        self.assertEqual(a.types, ["Water"])

    def test_reflect_type_fails_for_arceus(self):
        a = A("A")
        a.species = "Arceus"
        b = battle([a], [mk("D", types=("Fire",))], rng=rng1())
        use_move(b, a, status("Reflect Type"))
        self.assertEqual(a.types, ["Water"])

    def test_soak_type_change_now_reverts_on_switch(self):
        a, d = A("A"), mk("D", types=("Fire",))
        b = battle([a], [d], rng=rng1())
        use_move(b, a, status("Soak"))
        self.assertEqual(d.types, ["Water"])
        b.switch_out(d)
        self.assertEqual(d.types, ["Fire"])


class TestSituationalMoves(unittest.TestCase):
    def test_struggle_is_typeless_and_recoils(self):
        a, d = mk("A", types=("Normal",), hp=400), mk("D", types=("Ghost",), hp=900)
        b = battle([a], [d], rng=rng1())
        struggle = hit("Struggle", bp=50, struggle_recoil=True, flags={"contact": 1})
        use_move(b, a, struggle)
        self.assertLess(d.hp, 900)                               # atinge Fantasma
        self.assertEqual(a.hp, 400 - 100)
        a2, d2 = mk("A2", types=("Normal",), hp=400), mk("D2", types=("Normal",), hp=900)
        b2 = battle([a2], [d2], rng=rng1())
        use_move(b2, a2, hit("Struggle", bp=50, struggle_recoil=True))
        b3 = battle([A("A3", hp=400)], [mk("D3", hp=900)], rng=rng1())
        use_move(b3, b3.sides[0].active[0], hit("Struggle", bp=50, struggle_recoil=True))
        self.assertEqual(900 - b2.sides[1].active[0].hp, 900 - b3.sides[1].active[0].hp)   # sem STAB

    def test_retaliate_doubles_after_ally_fainted_last_turn(self):
        a1, a2 = A("A1"), A("A2")
        d = mk("D", hp=900)
        b = battle([a1, a2], [d], rng=rng1(), active=1)
        use_move(b, a1, hit("Retaliate", bp=70))
        normal = 900 - d.hp
        d.hp = 900
        b.begin_turn()
        b.faint(a2)
        b.begin_turn()                                           # o desmaio vira "turno anterior"
        self.assertTrue(a1.side.fainted_last_turn)
        use_move(b, a1, hit("Retaliate", bp=70))
        self.assertGreater(900 - d.hp, normal * 1.9)
        b.begin_turn()
        self.assertFalse(a1.side.fainted_last_turn)

    def test_spite_drops_4_pp(self):
        b, a, d = duel()
        d.moves = [hit("Ember", "Fire", "Special", 40, pp=25)]
        d.last_move = "ember"
        use_move(b, a, status("Spite"))
        self.assertEqual(d.pp["ember"], 21)
        d.pp["ember"] = 0
        use_move(b, a, status("Spite"))
        self.assertEqual(d.pp["ember"], 0)
        d.last_move = None
        use_move(b, a, status("Spite"))

    def test_topsy_turvy_inverts_boosts(self):
        b, a, d = duel()
        d.boosts.update({"atk": 2, "spe": -1})
        use_move(b, a, status("Topsy-Turvy"))
        self.assertEqual((d.boosts["atk"], d.boosts["spe"], d.boosts["def"]), (-2, 1, 0))

    def test_tidy_up_removes_hazards_and_substitutes(self):
        a, d = A("A"), mk("D", hp=900)
        b = battle([a], [d], rng=rng1())
        b.add_side_condition(b.sides[0], "stealthrock", source=a)
        b.add_side_condition(b.sides[1], "spikes", source=a)
        b.add_side_condition(b.sides[1], "reflect", source=a)
        d.volatiles["substitute"] = {"hp": 40}
        use_move(b, a, status("Tidy Up", target="self", boosts={"atk": 1, "spe": 1}))
        self.assertNotIn("stealthrock", b.sides[0].conditions)
        self.assertNotIn("spikes", b.sides[1].conditions)
        self.assertIn("reflect", b.sides[1].conditions)          # telas ficam
        self.assertNotIn("substitute", d.volatiles)

    def test_population_bomb_with_loaded_dice(self):
        a = A("A", item="Loaded Dice")
        b = battle([a], [mk("D", hp=900)], rng=rng1())
        pb = hit("Population Bomb", bp=20, multihit=10, multiaccuracy=True)
        prepared = prepare(b, a, pb)
        self.assertFalse(prepared.multiaccuracy)
        self.assertEqual(prepared.multihit, 4)                   # FixedRng.randint devolve o mínimo
        plain = A("P")
        b2 = battle([plain], [mk("D2")], rng=rng1())
        prepared2 = prepare(b2, plain, pb)
        self.assertTrue(prepared2.multiaccuracy)
        self.assertEqual(prepared2.multihit, 10)

    def test_judgment_takes_type_from_plate(self):
        for plate, type_ in (("Flame Plate", "Fire"), ("Spooky Plate", "Ghost"), ("Pixie Plate", "Fairy")):
            a = A("A", item=plate)
            b = battle([a], [mk("D")], rng=rng1())
            self.assertEqual(prepare(b, a, hit("Judgment", "Normal", "Special", 100)).type, type_)
        a = A("A", item="Leftovers")
        b = battle([a], [mk("D")], rng=rng1())
        self.assertEqual(prepare(b, a, hit("Judgment", "Normal", "Special", 100)).type, "Normal")
        a = A("A", item="Flame Plate")
        a.volatiles["embargo"] = {"turns": 2}
        b = battle([a], [mk("D")], rng=rng1())
        self.assertEqual(prepare(b, a, hit("Judgment", "Normal", "Special", 100)).type, "Normal")


class TestUproar(unittest.TestCase):
    def uproar(self):
        return hit("Uproar", cat="Special", bp=90)

    def test_wakes_sleepers_and_blocks_sleep(self):
        b, a, d = duel()
        b.set_status(d, "slp")
        b.add_volatile(a, "uproar", source=a, effect="uproar")
        self.assertIsNone(d.status)
        self.assertFalse(b.set_status(d, "slp"))
        self.assertIsNone(d.status)
        b.set_status(d, "par")
        self.assertEqual(d.status, "par")

    def test_using_the_move_starts_it(self):
        b, a, d = duel()
        use_move(b, a, self.uproar())
        self.assertIn("uproar", a.volatiles)
        self.assertEqual(b.forced_move(a), "uproar")
        self.assertLess(d.hp, 900)

    def test_locks_the_move_for_three_turns(self):
        b, a, d = duel()
        b.add_volatile(a, "uproar", source=a, effect="uproar")
        self.assertEqual(b.forced_move(a), "uproar")
        for _ in range(3):
            b.end_of_turn()
        self.assertIsNone(b.forced_move(a))
        self.assertNotIn("uproar", a.volatiles)

    def test_ends_after_struggle(self):
        b, a, d = duel()
        b.add_volatile(a, "uproar", source=a, effect="uproar")
        a.last_move = "struggle"
        b.end_of_turn()
        self.assertNotIn("uproar", a.volatiles)


class TestCoverageIsUpdated(unittest.TestCase):
    def test_no_pending_move_among_the_ones_implemented(self):
        from vgc_ai.engine import catalog
        from vgc_ai.engine.move_coverage import classify_moves
        try:
            raw = catalog.load_json("moves")
        except FileNotFoundError:
            self.skipTest("catálogo ausente")
        cls = classify_moves(raw)
        pending = {n for names in cls["by_reason"].values() for n in names}
        for name in ("Knock Off", "Trick", "Fling", "Mimic", "Sketch", "Transform", "Struggle", "Retaliate",
                     "Spite", "Topsy-Turvy", "Tidy Up", "Reflect Type", "Judgment", "Population Bomb",
                     "Uproar", "Wonder Room"):
            self.assertNotIn(name, pending, name)


if __name__ == "__main__":
    unittest.main()
