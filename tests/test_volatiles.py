import unittest

from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine.executor import run_move, use_move


def am(name="Hit", type_="Normal", cat="Physical", bp=100, **kw):
    return move(name, type_, cat, bp, accuracy=kw.pop("accuracy", True), **kw)


def st(name="Status", type_="Normal", **kw):
    return move(name, type_, "Status", 0, accuracy=kw.pop("accuracy", True), **kw)


def duel(a_kw=None, d_kw=None, rng=None, **kw):
    a = mk("A", types=("Bug",), **(a_kw or {}))
    d = mk("D", **{"hp": 500, **(d_kw or {})})
    return battle([a], [d], rng=rng or FixedRng(1, roll=0), **kw), a, d


class TestStatusBeforeMove(unittest.TestCase):
    def test_paralysis(self):
        b, a, d = duel(rng=FixedRng(0))
        a.status = "par"
        self.assertFalse(b.before_move(a, am()))                    # 1/4 de chance: rng 0 => paralisa
        b.rng = FixedRng(99)
        self.assertTrue(b.before_move(a, am()))

    def test_sleep_countdown_and_early_bird(self):
        b, a, d = duel()
        b.set_status(a, "slp", source=d)
        self.assertEqual(a.status_state["turns"], 2)
        self.assertFalse(b.before_move(a, am()))                    # 2 -> 1: dorme
        self.assertTrue(b.before_move(a, am()))                     # 1 -> 0: acorda e age
        self.assertIsNone(a.status)
        eb = mk("EB", ability="Early Bird"); b2 = battle([eb], [mk("D")])
        b2.set_status(eb, "slp", source=b2.sides[1].active[0])
        self.assertTrue(b2.before_move(eb, am()))                   # 2 -> 0 de uma vez

    def test_sleep_usable(self):
        b, a, d = duel()
        b.set_status(a, "slp", source=d)
        self.assertTrue(b.before_move(a, am("Snore", sleep_usable=True)))
        self.assertEqual(a.status, "slp")

    def test_freeze_thaw(self):
        b, a, d = duel(rng=FixedRng(0))
        a.status = "frz"
        self.assertTrue(b.before_move(a, am()))                     # 1/5: descongela
        self.assertIsNone(a.status)
        b, a, d = duel(rng=FixedRng(99))
        a.status = "frz"
        self.assertFalse(b.before_move(a, am()))
        self.assertTrue(b.before_move(a, am("Flame Wheel", "Fire", flags={"defrost": 1})))
        self.assertIsNone(a.status)

    def test_fire_hit_thaws_target(self):
        b, a, d = duel()
        d.status = "frz"
        use_move(b, a, am("Ember", "Fire", "Special", 40))
        self.assertIsNone(d.status)
        d.status = "frz"
        use_move(b, a, am("Scald", "Water", "Special", 80, thaws_target=True))
        self.assertIsNone(d.status)
        d.status = "frz"
        use_move(b, a, am("Tackle"))
        self.assertEqual(d.status, "frz")


class TestVolatiles(unittest.TestCase):
    def test_confusion(self):
        b, a, d = duel(rng=FixedRng(0, roll=0))
        self.assertTrue(b.add_volatile(a, "confusion", source=d))
        self.assertEqual(a.volatiles["confusion"]["turns"], 2)
        self.assertFalse(b.before_move(a, am()))                    # 2 -> 1, 1/3: bate em si
        self.assertEqual(a.hp, 200 - 19)                            # 40 de poder, Atk/Def 100
        self.assertTrue(b.before_move(a, am()))                     # 1 -> 0: sai da confusão
        self.assertNotIn("confusion", a.volatiles)

    def test_confusion_blocks(self):
        b, a, d = duel()
        ot = mk("OT", ability="Own Tempo"); b2 = battle([ot], [mk("X")])
        self.assertFalse(b2.add_volatile(ot, "confusion"))
        b.terrain = "mistyterrain"
        self.assertFalse(b.add_volatile(a, "confusion", source=d))
        b.terrain = ""
        a.side.conditions["safeguard"] = {}
        self.assertFalse(b.add_volatile(a, "confusion", source=d))

    def test_confusion_damage_ignores_magic_guard(self):
        b, a, d = duel(a_kw={"ability": "Magic Guard"}, rng=FixedRng(0, roll=0))
        b.add_volatile(a, "confusion", source=d)
        b.before_move(a, am())
        self.assertLess(a.hp, 200)                                  # é dano de golpe

    def test_flinch_and_steadfast(self):
        b, a, d = duel()
        b.add_volatile(a, "flinch", source=d)
        self.assertFalse(b.before_move(a, am()))
        b.end_of_turn()
        self.assertNotIn("flinch", a.volatiles)
        sf = mk("SF", ability="Steadfast"); b2 = battle([sf], [mk("X")])
        b2.add_volatile(sf, "flinch")
        b2.before_move(sf, am())
        self.assertEqual(sf.boosts["spe"], 1)

    def test_attract(self):
        b, a, d = duel(rng=FixedRng(0))
        a.gender, d.gender = "F", "M"
        self.assertTrue(b.add_volatile(a, "attract", source=d))
        self.assertFalse(b.before_move(a, am()))
        d.fainted = True
        self.assertTrue(b.before_move(a, am()))
        self.assertNotIn("attract", a.volatiles)
        b, a, d = duel()
        a.gender = d.gender = "M"
        self.assertFalse(b.add_volatile(a, "attract", source=d))
        a.gender, d.gender = "M", "N"
        self.assertFalse(b.add_volatile(a, "attract", source=d))

    def test_taunt_torment_disable(self):
        b, a, d = duel()
        b.add_volatile(a, "taunt", source=d)
        self.assertFalse(b.before_move(a, st()))
        self.assertTrue(b.before_move(a, am()))
        self.assertTrue(b.is_move_disabled(a, st()))
        for _ in range(3):
            b.end_of_turn()
        self.assertNotIn("taunt", a.volatiles)
        a.last_move = "tackle"
        b.add_volatile(a, "torment", source=d)
        self.assertFalse(b.before_move(a, am("Tackle")))
        self.assertTrue(b.before_move(a, am("Slam")))
        b.add_volatile(a, "disable", source=d)
        self.assertEqual(a.volatiles["disable"]["move"], "tackle")
        self.assertTrue(b.is_move_disabled(a, am("Tackle")))
        self.assertFalse(b.is_move_disabled(a, am("Slam")))

    def test_encore_needs_last_move(self):
        b, a, d = duel()
        self.assertFalse(b.add_volatile(a, "encore", source=d))
        a.last_move = "tackle"
        self.assertTrue(b.add_volatile(a, "encore", source=d))
        self.assertEqual(b.forced_move(a), "tackle")
        for _ in range(3):
            b.end_of_turn()
        self.assertIsNone(b.forced_move(a))

    def test_leech_seed(self):
        b, a, d = duel()
        a.hp = 100
        self.assertFalse(b.add_volatile(mk("G", types=("Grass",)), "leechseed"))
        b.add_volatile(d, "leechseed", source=a)
        b.end_of_turn()
        self.assertEqual(d.hp, 500 - 62)
        self.assertEqual(a.hp, 100 + 62)
        lo = mk("LO", ability="Liquid Ooze", hp=160)
        b2 = battle([mk("S", hp=200)], [lo]); src = b2.sides[0].active[0]
        b2.add_volatile(lo, "leechseed", source=src)
        b2.end_of_turn()
        self.assertEqual(src.hp, 200 - 20)                          # Liquid Ooze inverte

    def test_leech_seed_stops_without_source(self):
        b, a, d = duel()
        b.add_volatile(d, "leechseed", source=a)
        a.fainted = True
        b.end_of_turn()
        self.assertEqual(d.hp, 500)

    def test_partially_trapped(self):
        b, a, d = duel(rng=FixedRng(0))
        b.add_volatile(d, "partiallytrapped", source=a)
        self.assertEqual(d.volatiles["partiallytrapped"]["turns"], 4)
        self.assertFalse(b.can_switch(d))
        b.end_of_turn()
        self.assertEqual(d.hp, 500 - 62)
        g = mk("Gh", types=("Ghost",)); g.volatiles["partiallytrapped"] = {}
        self.assertTrue(battle([a], [g]).can_switch(g))
        for _ in range(3):
            b.end_of_turn()
        self.assertNotIn("partiallytrapped", d.volatiles)

    def test_crit_volatiles(self):
        b, a, d = duel()
        b.add_volatile(a, "focusenergy")
        self.assertEqual(b.get_crit_ratio(am(), a, d), 3)
        dr = mk("Dr", types=("Dragon",)); b2 = battle([dr], [mk("X")])
        b2.add_volatile(dr, "dragoncheer")
        self.assertEqual(b2.get_crit_ratio(am(), dr, b2.sides[1].active[0]), 3)
        b2.sides[0].active[0].types = ["Fire"]
        self.assertEqual(b2.get_crit_ratio(am(), dr, b2.sides[1].active[0]), 2)

    def test_charge(self):
        b, a, d = duel()
        b.add_volatile(a, "charge", source=a)
        self.assertEqual(b.run_event("base_power", attacker=a, defender=d,
                                     move=am(type_="Electric"), relay=50), 100)
        self.assertEqual(b.run_event("base_power", attacker=a, defender=d, move=am(), relay=50), 50)
        use_move(b, a, am(type_="Fire"))
        self.assertIn("charge", a.volatiles)
        use_move(b, a, am(type_="Electric"))
        self.assertNotIn("charge", a.volatiles)

    def test_yawn(self):
        b, a, d = duel()
        b.add_volatile(d, "yawn", source=a)
        b.end_of_turn()
        self.assertIsNone(d.status)
        b.end_of_turn()
        self.assertEqual(d.status, "slp")
        self.assertFalse(b.add_volatile(d, "yawn", source=a))       # já tem status

    def test_locked_move_ends_in_confusion(self):
        b, a, d = duel(rng=FixedRng(0))
        r = use_move(b, a, am("Outrage", "Dragon", bp=120, self_effect={"volatileStatus": "lockedmove"}))
        self.assertEqual(b.forced_move(a), "outrage")
        for _ in range(2):
            b.end_of_turn()
        self.assertNotIn("lockedmove", a.volatiles)
        self.assertIn("confusion", a.volatiles)

    def test_truant(self):
        b, a, d = duel(a_kw={"ability": "Truant"})
        self.assertTrue(b.before_move(a, am()))
        self.assertFalse(b.before_move(a, am()))
        self.assertTrue(b.before_move(a, am()))


class TestSubstitute(unittest.TestCase):
    def setUp(self):
        self.b, self.a, self.d = duel(d_kw={"hp": 400})
        self.sub = am("Substitute", "Normal", "Status", 0, target="self", volatile_status="substitute")
        use_move(self.b, self.d, self.sub)

    def test_creation(self):
        self.assertEqual(self.d.hp, 300)
        self.assertEqual(self.d.volatiles["substitute"]["hp"], 100)
        self.assertTrue(use_move(self.b, self.d, self.sub).failed)  # já tem
        weak = mk("W", hp=100); weak.hp = 25
        b = battle([mk("A")], [weak])
        self.assertTrue(use_move(b, weak, self.sub).failed)         # HP <= 1/4

    def test_absorbs_damage_and_blocks_effects(self):
        r = use_move(self.b, self.a, am(secondary={"chance": 100, "status": "brn"}, bp=50))
        self.assertEqual(self.d.hp, 300)                            # o dano foi para o substituto
        self.assertLess(self.d.volatiles["substitute"]["hp"], 100)
        self.assertIsNone(self.d.status)
        r = use_move(self.b, self.a, st("Thunder Wave", "Electric", status="par"))
        self.assertTrue(r.hits[0].blocked)
        self.assertIsNone(self.d.status)

    def test_breaks_and_stops_absorbing(self):
        use_move(self.b, self.a, am(bp=300))                         # 134 de dano contra 100 de substituto
        self.assertNotIn("substitute", self.d.volatiles)
        self.assertEqual(self.d.hp, 300)                            # sem sobra para o Pokémon
        use_move(self.b, self.a, am(bp=100))
        self.assertLess(self.d.hp, 300)

    def test_multihit_continues_after_break(self):
        use_move(self.b, self.a, am(bp=150, multihit=3))            # 68 por golpe: o 2º quebra, o 3º acerta
        self.assertNotIn("substitute", self.d.volatiles)
        self.assertEqual(self.d.hp, 300 - 68)

    def test_bypass(self):
        use_move(self.b, self.a, am("Hyper Voice", bp=50, flags={"bypasssub": 1, "sound": 1}))
        self.assertLess(self.d.hp, 300)
        self.assertEqual(self.d.volatiles["substitute"]["hp"], 100)
        inf = mk("Inf", types=("Bug",), ability="Infiltrator"); b = battle([inf], [self.d])
        use_move(b, inf, am(bp=50))
        self.assertEqual(self.d.volatiles["substitute"]["hp"], 100)

    def test_drain_rounds_up_on_substitute(self):
        self.a.hp = 100
        use_move(self.b, self.a, am(bp=40, drain=[1, 2]))
        self.assertGreater(self.a.hp, 100)


class TestProtect(unittest.TestCase):
    def protect(self, b, p, name="Protect", vs="protect"):
        return use_move(b, p, st(name, target="self", stalling_move=True, volatile_status=vs))

    def test_blocks_and_expires(self):
        b, a, d = duel()
        self.protect(b, d)
        r = use_move(b, a, am(flags={"protect": 1}))
        self.assertTrue(r.hits[0].blocked)
        self.assertEqual(d.hp, 500)
        use_move(b, a, am(flags={}))                                # sem a flag, passa
        self.assertLess(d.hp, 500)
        b.end_of_turn()
        d.hp = 500
        use_move(b, a, am(flags={"protect": 1}))
        self.assertLess(d.hp, 500)

    def test_breaks_protect_and_unseen_fist(self):
        b, a, d = duel()
        self.protect(b, d)
        use_move(b, a, am("Feint", breaks_protect=True, flags={"protect": 1}))
        self.assertLess(d.hp, 500)
        b, a, d = duel(a_kw={"ability": "Unseen Fist"})
        self.protect(b, d)
        use_move(b, a, am(flags={"protect": 1, "contact": 1}))
        self.assertLess(d.hp, 500)
        d.hp = 500
        use_move(b, a, am(flags={"protect": 1}))                    # sem contato, bloqueia
        self.assertEqual(d.hp, 500)

    def test_stall_chain(self):
        b, a, d = duel(rng=FixedRng(99))
        self.assertFalse(self.protect(b, d).failed)                 # 1º uso sempre funciona
        b.end_of_turn()
        self.assertTrue(self.protect(b, d).failed)                  # 2º: 1/3 e o RNG falha
        self.assertNotIn("stall", d.volatiles)
        b.end_of_turn()
        self.assertFalse(self.protect(b, d).failed)                 # cadeia reiniciada
        b2, a2, d2 = duel(rng=FixedRng(0))
        self.protect(b2, d2); b2.end_of_turn()
        self.assertFalse(self.protect(b2, d2).failed)
        self.assertEqual(d2.volatiles["stall"]["counter"], 9)
        b2.end_of_turn(); b2.end_of_turn()                          # não usou por um turno
        self.assertNotIn("stall", d2.volatiles)

    def test_contact_punishments(self):
        cases = [("King's Shield", "kingsshield", lambda a: a.boosts["atk"] == -1),
                 ("Spiky Shield", "spikyshield", lambda a: a.hp == 200 - 25),
                 ("Baneful Bunker", "banefulbunker", lambda a: a.status == "psn"),
                 ("Obstruct", "obstruct", lambda a: a.boosts["def"] == -2),
                 ("Silk Trap", "silktrap", lambda a: a.boosts["spe"] == -1),
                 ("Burning Bulwark", "burningbulwark", lambda a: a.status == "brn")]
        for name, vs, check in cases:
            b, a, d = duel()
            self.protect(b, d, name, vs)
            use_move(b, a, am(flags={"protect": 1, "contact": 1}))
            self.assertTrue(check(a), name)
            self.assertEqual(d.hp, 500, name)

    def test_damaging_only_shields(self):
        for name, vs in (("King's Shield", "kingsshield"), ("Obstruct", "obstruct"), ("Silk Trap", "silktrap")):
            b, a, d = duel()
            self.protect(b, d, name, vs)
            r = use_move(b, a, st("Growl", flags={"protect": 1}, boosts={"atk": -1}, accuracy=100))
            self.assertEqual(d.boosts["atk"], -1, name)             # golpe de status passa
        b, a, d = duel()
        self.protect(b, d, "Protect", "protect")
        use_move(b, a, st("Growl", flags={"protect": 1}, boosts={"atk": -1}, accuracy=100))
        self.assertEqual(d.boosts["atk"], 0)

    def test_protect_beats_absorb_ability(self):
        b, a, d = duel(d_kw={"ability": "Volt Absorb"})
        d.hp = 300
        self.protect(b, d)
        use_move(b, a, am(type_="Electric", flags={"protect": 1}))
        self.assertEqual(d.hp, 300)                                 # não curou

    def test_endure(self):
        b, a, d = duel(d_kw={"hp": 40})
        use_move(b, d, st("Endure", target="self", stalling_move=True, volatile_status="endure"))
        use_move(b, a, am(bp=200))
        self.assertEqual(d.hp, 1)

    def test_side_guards(self):
        a, d1, d2 = mk("A", types=("Bug",)), mk("D1", hp=500), mk("D2", hp=500)
        b = battle([a], [d1, d2], rng=FixedRng(1, roll=0), active=2)
        use_move(b, d1, st("Wide Guard", "Rock", target="allySide", side_condition="wideguard"))
        use_move(b, a, am("Rock Slide", bp=80, target="allAdjacentFoes"))
        self.assertEqual((d1.hp, d2.hp), (500, 500))
        use_move(b, a, am("Tackle", bp=40, target="normal"), chosen_target=d1)
        self.assertLess(d1.hp, 500)
        b.end_of_turn()
        self.assertNotIn("wideguard", d1.side.conditions)
        use_move(b, d1, st("Quick Guard", "Fighting", target="allySide", side_condition="quickguard"))
        use_move(b, a, am("Quick Attack", bp=40, priority=1, target="normal"), chosen_target=d2)
        self.assertEqual(d2.hp, 500)
        d1.hp = 500
        use_move(b, d1, st("Mat Block", "Fighting", target="allySide", side_condition="matblock"))
        use_move(b, a, am("Tackle", bp=40, target="normal"), chosen_target=d2)
        self.assertEqual(d2.hp, 500)
        b.end_of_turn()
        use_move(b, d1, st("Crafty Shield", "Fairy", target="allySide", side_condition="craftyshield"))
        r = use_move(b, a, st("Growl", boosts={"atk": -1}, accuracy=100), chosen_target=d2)
        self.assertEqual(d2.boosts["atk"], 0)


class TestRunMoveAndFields(unittest.TestCase):
    def test_run_move_respects_before_move(self):
        b, a, d = duel(rng=FixedRng(0))
        a.status = "par"
        r = run_move(b, a, am())
        self.assertTrue(r.failed)
        self.assertEqual(d.hp, 500)
        b.rng = FixedRng(99)
        r = run_move(b, a, am())
        self.assertFalse(r.failed)

    def test_ignore_ability_moves(self):
        b, a, d = duel(d_kw={"ability": "Volt Absorb", "hp": 500})
        d.hp = 300
        use_move(b, a, am("Photon Geyser", "Electric", ignore_ability=True))
        self.assertLess(d.hp, 300)                                  # ignorou Volt Absorb
        d.hp = 300
        use_move(b, a, am("Shock", "Electric"))
        self.assertEqual(d.hp, 300 + 125)

    def test_recoil_variants(self):
        b, a, d = duel()
        use_move(b, a, am("Mind Blown", "Fire", mind_blown_recoil=True))
        self.assertEqual(a.hp, 100)
        mg = mk("MG", types=("Bug",), ability="Magic Guard"); b2 = battle([mg], [mk("D", hp=500)])
        use_move(b2, mg, am("Mind Blown", "Fire", mind_blown_recoil=True))
        self.assertEqual(mg.hp, 100)                                # Magic Guard não evita
        b3, a3, d3 = duel()
        use_move(b3, a3, am("Struggle", bp=50, struggle_recoil=True))
        self.assertEqual(a3.hp, 150)

    def test_multiaccuracy_and_triple_axel(self):
        b, a, d = duel()
        r = use_move(b, a, am("Triple Axel", "Ice", bp=20, multihit=3, multiaccuracy=True, accuracy=90))
        self.assertEqual(r.hits[0].hits, 3)
        dmg3 = r.total_damage
        b2, a2, d2 = duel(rng=FixedRng(1, roll=0))
        b2.rng = _ScriptedAcc()
        r2 = use_move(b2, a2, am("Triple Axel", "Ice", bp=20, multihit=3, multiaccuracy=True, accuracy=90))
        self.assertEqual(r2.hits[0].hits, 1)                        # errou o 2º teste de precisão
        self.assertLess(r2.total_damage, dmg3)

    def test_self_boost_after_multihit(self):
        b, a, d = duel()
        use_move(b, a, am("Scale Shot", "Dragon", bp=25, multihit=[2, 5],
                          self_boost={"boosts": {"def": -1, "spe": 1}}))
        self.assertEqual((a.boosts["def"], a.boosts["spe"]), (-1, 1))

    def test_ignore_evasion(self):
        b, a, d = duel()
        d.boosts["evasion"] = 6
        m = am("Sacred Sword", "Fighting", accuracy=90, ignore_evasion=True)
        self.assertEqual(b.get_accuracy(m, a, d), 90)
        self.assertLess(b.get_accuracy(am(accuracy=90), a, d), 90)

    def test_tracks_target_ignores_redirect(self):
        a, d1, lr = mk("A", types=("Bug",)), mk("D1", hp=500), mk("LR", ability="Lightning Rod", hp=500)
        b = battle([a], [d1, lr], rng=FixedRng(1, roll=0), active=2)
        use_move(b, a, am("Snipe Shot", "Water", "Special", 80, target="normal", tracks_target=True),
                 chosen_target=d1)
        self.assertEqual(lr.boosts["spa"], 0)


class _ScriptedAcc:
    """RNG: acerta o primeiro teste de precisão e erra o segundo."""

    def __init__(self):
        self.calls = 0

    def randrange(self, n):
        if n == 16:
            return 0
        if n == 100:
            self.calls += 1
            return 0 if self.calls == 1 else 99
        return min(1, n - 1)

    def randint(self, a, b):
        return a

    def choice(self, seq):
        return seq[0]


if __name__ == "__main__":
    unittest.main()
