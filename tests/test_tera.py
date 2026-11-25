"""Terastalização: estado, STAB, defesa, piso de 60 de poder, ordem do turno, Tera Blast/Starstorm,
Teraform Zero e Embody Aspect."""
import unittest

import vgc_ai.engine.items  # noqa: F401
from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine.damage import calc_damage
from vgc_ai.engine.executor import use_move
from vgc_ai.engine.turn import Action, run_turn


def T(name="T", types=("Water",), tera="Fire", **kw):
    p = mk(name, types=types, **kw)
    p.tera_type = tera
    return p


def hit(name="Hit", type_="Normal", cat="Physical", bp=60, **kw):
    return move(name, type_, cat, bp, accuracy=kw.pop("accuracy", True), **kw)


def status(name, **kw):
    return move(name, "Normal", "Status", 0, accuracy=True, **kw)


def rng1():
    return FixedRng(1, roll=0)


class TestState(unittest.TestCase):
    def test_terastallize_sets_types_and_marks_side(self):
        a = T()
        b = battle([a], [mk("D")])
        self.assertTrue(b.can_terastallize(a))
        self.assertTrue(b.terastallize(a))
        self.assertEqual((a.terastallized, a.types, a.base_types), ("Fire", ["Fire"], ["Water"]))
        self.assertTrue(a.side.tera_used)
        self.assertFalse(b.terastallize(a))

    def test_once_per_side_and_needs_tera_type(self):
        a, a2 = T("A"), T("A2", tera="Grass")
        b = battle([a, a2], [mk("D1"), mk("D2")], active=2)
        b.terastallize(a)
        self.assertFalse(b.can_terastallize(a2))
        none = mk("N")
        self.assertFalse(battle([none], [mk("D")]).can_terastallize(none))

    def test_stellar_is_not_supported(self):
        p = T(tera="Stellar")
        self.assertFalse(battle([p], [mk("D")]).can_terastallize(p))

    def test_tera_persists_through_switching(self):
        a, a2 = T("A"), mk("A2")
        b = battle([a, a2], [mk("D")])
        b.terastallize(a)
        b.switch_out(a, replacement=a2)
        self.assertEqual(a.types, ["Fire"])
        self.assertEqual(a.terastallized, "Fire")

    def test_defensive_typing_is_the_tera_type_only(self):
        a = T(types=("Normal",), tera="Ghost")
        d = mk("D")
        b = battle([mk("O")], [a])
        self.assertGreater(b.type_effectiveness("Normal", a), 0)
        b.terastallize(a)
        self.assertEqual(b.type_effectiveness("Normal", a), 0)
        self.assertEqual(b.type_effectiveness("Ghost", a), 2.0)


class TestStab(unittest.TestCase):
    def stab(self, tera, base, move_type, ability=""):
        a = T(types=base, tera=tera, ability=ability)
        b = battle([a], [mk("D")])
        b.terastallize(a)
        return b.get_stab(a, hit("M", move_type))

    def test_stab_values(self):
        self.assertEqual(self.stab("Fire", ("Water",), "Fire"), 1.5)      # tipo Tera
        self.assertEqual(self.stab("Fire", ("Water",), "Water"), 1.5)     # tipo original continua
        self.assertEqual(self.stab("Fire", ("Water",), "Grass"), 1.0)
        self.assertEqual(self.stab("Water", ("Water",), "Water"), 2.0)    # Tera igual ao original
        self.assertEqual(self.stab("Water", ("Water", "Flying"), "Flying"), 1.5)

    def test_adaptability_with_tera(self):
        self.assertEqual(self.stab("Water", ("Water",), "Water", "Adaptability"), 2.25)
        self.assertEqual(self.stab("Fire", ("Water",), "Fire", "Adaptability"), 2.0)

    def test_no_tera_keeps_old_behaviour(self):
        a = T(types=("Water",))
        b = battle([a], [mk("D")])
        self.assertEqual(b.get_stab(a, hit("M", "Water")), 1.5)
        self.assertEqual(b.get_stab(a, hit("M", "Fire")), 1.0)


class TestTeraBasePowerFloor(unittest.TestCase):
    def dmg(self, move_, tera=True):
        a = T(types=("Water",), tera="Fire")
        d = mk("D", hp=900)
        b = battle([a], [d], rng=FixedRng(0))
        if tera:
            b.terastallize(a)
        return calc_damage(b, a, d, move_)[0]

    def test_weak_tera_type_moves_get_60(self):
        self.assertEqual(self.dmg(hit("Ember", "Fire", "Special", 40)),
                         self.dmg(hit("Flamethrower60", "Fire", "Special", 60)))

    def test_not_for_other_types_priority_multihit_or_without_tera(self):
        weak = hit("Ember", "Fire", "Special", 40)
        self.assertLess(self.dmg(weak, tera=False), self.dmg(weak))
        self.assertLess(self.dmg(hit("Bubble", "Water", "Special", 40)), self.dmg(hit("Bubble60", "Water", "Special", 60)))
        self.assertLess(self.dmg(hit("Quick", "Fire", "Special", 40, priority=1)),
                        self.dmg(hit("Quick60", "Fire", "Special", 60, priority=1)))
        self.assertLess(self.dmg(hit("Multi", "Fire", "Special", 40, multihit=2)),
                        self.dmg(hit("Multi60", "Fire", "Special", 60, multihit=2)))

    def test_strong_moves_are_untouched(self):
        self.assertEqual(self.dmg(hit("Fire Blast", "Fire", "Special", 110)),
                         self.dmg(hit("Fire Blast", "Fire", "Special", 110), tera=True))


class TestTurnOrder(unittest.TestCase):
    def test_terastallizes_before_moving(self):
        a = T("A", types=("Normal",), tera="Ghost")
        d = mk("D", types=("Fire",), hp=900)
        b = battle([a], [d], rng=rng1())
        run_turn(b, [Action("move", a, move=hit("Shadow", "Ghost", "Special", 40), terastallize=True)])
        self.assertEqual(a.terastallized, "Ghost")
        self.assertLess(d.hp, 900)

    def test_only_one_per_side(self):
        a, a2 = T("A"), T("A2", tera="Grass")
        d1, d2 = mk("D1", hp=900), mk("D2", hp=900)
        b = battle([a, a2], [d1, d2], rng=rng1(), active=2)
        run_turn(b, [Action("move", a, move=hit("M"), terastallize=True),
                     Action("move", a2, move=hit("M"), terastallize=True)])
        self.assertEqual((a.terastallized is not None) + (a2.terastallized is not None), 1)

    def test_each_side_can_terastallize(self):
        a, d = T("A"), T("D", tera="Grass", hp=900)
        b = battle([a], [d], rng=rng1())
        run_turn(b, [Action("move", a, move=hit("M"), terastallize=True),
                     Action("move", d, move=hit("M"), terastallize=True)])
        self.assertEqual((a.terastallized, d.terastallized), ("Fire", "Grass"))


    def test_switching_out_does_not_use_the_tera(self):
        a, a2, a3 = T("A", tera="Fire"), mk("A2"), T("A3", tera="Grass")
        d = mk("D", hp=900)
        b = battle([a, a3, a2], [d], rng=rng1())
        # a troca por a3; a3 entra e a Tera pedida por a (que saiu) é ignorada
        run_turn(b, [Action("switch", a, switch_to=a3),
                     Action("move", d, move=hit("M"))])
        self.assertIsNone(a.terastallized)
        self.assertFalse(a.side.tera_used)


class TestTypeChangesBlocked(unittest.TestCase):
    def test_soak_and_reflect_type_fail_on_tera_pokemon(self):
        a = mk("A")
        a.species = "Pikachu"
        d = T("D", types=("Fire",), tera="Grass")
        b = battle([a], [d], rng=rng1())
        b.terastallize(d)
        use_move(b, a, status("Soak"))
        self.assertEqual(d.types, ["Grass"])
        t = T("T", tera="Fire")
        t.species = "Pikachu"
        b2 = battle([t], [mk("O", types=("Ghost",))], rng=rng1())
        b2.terastallize(t)
        use_move(b2, t, status("Reflect Type"))
        self.assertEqual(t.types, ["Fire"])

    def test_protean_and_color_change_do_nothing_under_tera(self):
        p = T("P", types=("Normal",), tera="Fire", ability="Protean")
        b = battle([p], [mk("D", hp=900)], rng=rng1())
        b.terastallize(p)
        use_move(b, p, hit("Surf", "Water", "Special", 90))
        self.assertEqual(p.types, ["Fire"])

    def test_transform_fails_for_tera_user(self):
        a, d = T("A"), mk("D")
        d.species = "Gengar"
        b = battle([a], [d], rng=rng1())
        b.terastallize(a)
        self.assertFalse(b.transform_into(a, d))


class TestTeraMoves(unittest.TestCase):
    def prepare(self, b, a, mv):
        from vgc_ai.engine.special_moves import SPECIAL_MOVES
        m = b.prepare_move(a, mv)
        SPECIAL_MOVES[m.id].on_modify_move(b, a, m)
        return m

    def test_tera_blast_without_tera_stays_normal(self):
        a = T(atk=150, spa=50)
        b = battle([a], [mk("D")])
        m = self.prepare(b, a, hit("Tera Blast", "Normal", "Special", 80))
        self.assertEqual((m.type, m.category), ("Normal", "Special"))

    def test_tera_blast_takes_tera_type_and_best_attack(self):
        a = T(atk=150, spa=50, tera="Grass")
        b = battle([a], [mk("D")])
        b.terastallize(a)
        m = self.prepare(b, a, hit("Tera Blast", "Normal", "Special", 80))
        self.assertEqual((m.type, m.category), ("Grass", "Physical"))
        a2 = T("A2", atk=50, spa=150, tera="Grass")
        b2 = battle([a2], [mk("D2")])
        b2.terastallize(a2)
        m2 = self.prepare(b2, a2, hit("Tera Blast", "Normal", "Physical", 80))
        self.assertEqual(m2.category, "Special")

    def test_tera_starstorm_is_stellar_for_terapagos_stellar(self):
        a = T("TP", tera="Fire")
        a.species = "Terapagos-Stellar"
        b = battle([a], [mk("D1"), mk("D2")], active=1)
        m = self.prepare(b, a, hit("Tera Starstorm", "Normal", "Special", 120, target="normal"))
        self.assertEqual((m.type, m.target), ("Stellar", "allAdjacentFoes"))
        other = T("O")
        other.species = "Terapagos-Terastal"
        m2 = self.prepare(battle([other], [mk("D")]), other, hit("Tera Starstorm", "Normal", "Special", 120))
        self.assertEqual(m2.type, "Normal")

    def test_stellar_is_super_effective_only_against_terastallized(self):
        d = T("D", types=("Normal",), tera="Fire")
        b = battle([mk("A")], [d])
        self.assertEqual(b.type_effectiveness("Stellar", d), 1.0)
        b.terastallize(d)
        self.assertEqual(b.type_effectiveness("Stellar", d), 2.0)


class TestTeraAbilities(unittest.TestCase):
    def test_teraform_zero_clears_weather_and_terrain(self):
        a = T("TP", ability="Teraform Zero")
        a.species = "Terapagos-Terastal"
        b = battle([a], [mk("D")])
        b.set_weather("raindance", effect="test")
        b.set_terrain("grassyterrain", effect="test")
        b.terastallize(a)
        self.assertEqual((b.field_weather, b.terrain), ("", ""))

    def test_teraform_zero_only_for_terapagos(self):
        a = T("X", ability="Teraform Zero")
        b = battle([a], [mk("D")])
        b.set_weather("raindance", effect="test")
        b.terastallize(a)
        self.assertEqual(b.field_weather, "raindance")

    def test_embody_aspect_boosts_once_on_tera(self):
        for ability, stat in (("Embody Aspect (Teal)", "spe"), ("Embody Aspect (Hearthflame)", "atk"),
                              ("Embody Aspect (Wellspring)", "spd"), ("Embody Aspect (Cornerstone)", "def")):
            a = T("O", ability=ability, tera="Grass")
            a.species = "Ogerpon-Teal"
            b = battle([a], [mk("D")])
            self.assertEqual(a.boosts[stat], 0)
            b.terastallize(a)
            self.assertEqual(a.boosts[stat], 1, ability)
            b.run_event("switch_in", subject=a, only=a)          # não repete na mesma batalha
            self.assertEqual(a.boosts[stat], 1, ability)

    def test_embody_aspect_ignored_for_non_ogerpon(self):
        a = T("X", ability="Embody Aspect (Teal)")
        b = battle([a], [mk("D")])
        b.terastallize(a)
        self.assertEqual(a.boosts["spe"], 0)


if __name__ == "__main__":
    unittest.main()
