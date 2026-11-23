import unittest

from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine.executor import run_move, use_move
from vgc_ai.engine.special_moves import SPECIAL_MOVES
from vgc_ai.engine.turn import Action, run_turn


def am(name="Hit", type_="Normal", cat="Physical", bp=40, **kw):
    return move(name, type_, cat, bp, accuracy=kw.pop("accuracy", True), **kw)


def st(name="Status", type_="Normal", **kw):
    return move(name, type_, "Status", 0, accuracy=kw.pop("accuracy", True), **kw)


def rng1():
    return FixedRng(1, roll=0)


def duel(a_kw=None, d_kw=None, rng=None, **kw):
    a = mk("A", **{"types": ("Bug",), **(a_kw or {})})
    d = mk("D", **{"hp": 500, **(d_kw or {})})
    return battle([a], [d], rng=rng or rng1(), **kw), a, d


class TestChargeMoves(unittest.TestCase):
    def test_two_turn_flow_and_pp(self):
        b, a, d = duel()
        sb = am("Solar Beam", "Grass", "Special", 120, accuracy=100)
        a.moves = [sb]
        r = use_move(b, a, sb)
        self.assertFalse(r.failed)
        self.assertEqual((r.hits, d.hp), ([], 500))
        self.assertIn("twoturnmove", a.volatiles)
        self.assertEqual(b.forced_move(a), "solarbeam")
        r = use_move(b, a, sb)
        self.assertLess(d.hp, 500)
        self.assertNotIn("twoturnmove", a.volatiles)
        self.assertEqual(a.pp["solarbeam"], 4)                      # PP gasto uma vez só

    def test_weather_skips_charge_and_boosts(self):
        b, a, d = duel()
        b.field_weather = "sunnyday"
        use_move(b, a, am("Solar Beam", "Grass", "Special", 120))
        self.assertLess(d.hp, 500)
        b, a, d = duel()
        use_move(b, a, am("Skull Bash", "Normal", "Physical", 130))
        self.assertEqual((a.boosts["def"], d.hp), (1, 500))
        b, a, d = duel()
        use_move(b, a, am("Meteor Beam", "Rock", "Special", 120))
        self.assertEqual(a.boosts["spa"], 1)
        b, a, d = duel()
        b.field_weather = "raindance"
        use_move(b, a, am("Electro Shot", "Electric", "Special", 130))
        self.assertLess(d.hp, 500)
        self.assertEqual(a.boosts["spa"], 1)

    def test_semi_invulnerable(self):
        b, a, d = duel()
        fly = am("Fly", "Flying", "Physical", 90, accuracy=95)
        use_move(b, a, fly)
        self.assertIn("fly", a.volatiles)
        r = use_move(b, d, am("Tackle"), chosen_target=a)
        self.assertTrue(r.hits[0].blocked)
        self.assertEqual(a.hp, 200)
        use_move(b, d, am("Gust", "Flying", "Special", 40), chosen_target=a)
        self.assertLess(a.hp, 200)
        self.assertEqual(b.run_event("modify_damage", attacker=d, defender=a,
                                     move=am("Gust"), relay=100), 200)
        self.assertEqual(b.run_event("modify_damage", attacker=d, defender=a,
                                     move=am("Tackle"), relay=100), 100)
        use_move(b, a, fly)
        self.assertNotIn("fly", a.volatiles)
        self.assertLess(d.hp, 500)

    def test_dig_dive_and_bypasses(self):
        b, a, d = duel()
        use_move(b, a, am("Dig", "Ground", "Physical", 80))
        use_move(b, d, am("Earthquake", "Ground", "Physical", 100), chosen_target=a)
        self.assertLess(a.hp, 200)
        self.assertEqual(b.run_event("modify_damage", attacker=d, defender=a,
                                     move=am("Earthquake"), relay=100), 200)
        b, a, d = duel()
        use_move(b, a, am("Dive", "Water", "Physical", 80))
        use_move(b, d, am("Surf", "Water", "Special", 90), chosen_target=a)
        self.assertLess(a.hp, 200)
        a3 = mk("A3", types=("Bug",))
        ng = mk("NG", ability="No Guard", hp=500, types=("Bug",))
        b = battle([a3], [ng], rng=rng1())
        a3.volatiles["dig"] = {}
        use_move(b, ng, am("Tackle"), chosen_target=a3)
        self.assertLess(a3.hp, 200)                                 # No Guard acerta
        d2 = mk("D2", hp=500, types=("Bug",)); a2 = mk("A2", types=("Bug",))
        b = battle([a2], [d2], rng=rng1())
        use_move(b, d2, st("Lock-On", target="normal"), chosen_target=a2)   # antes de ele voar
        use_move(b, a2, am("Fly", "Flying", "Physical", 90))
        use_move(b, d2, am("Tackle"), chosen_target=a2)
        self.assertLess(a2.hp, 200)                                 # Lock-On também

    def test_interrupted_charge_clears_state(self):
        b, a, d = duel()
        use_move(b, a, am("Fly", "Flying", "Physical", 90))
        a.status = "slp"; a.status_state["turns"] = 3
        r = run_move(b, a, am("Fly", "Flying", "Physical", 90))
        self.assertTrue(r.failed)
        self.assertNotIn("twoturnmove", a.volatiles)
        self.assertNotIn("fly", a.volatiles)

    def test_in_a_real_turn(self):
        b, a, d = duel()
        sb = am("Solar Beam", "Grass", "Special", 120, accuracy=100)
        a.moves = [sb, am("Tackle")]
        run_turn(b, [Action("move", a, move=sb), Action("move", d, move=st("Splash", target="self"))])
        self.assertEqual(d.hp, 500)
        run_turn(b, [Action("move", a, move=am("Tackle")), Action("move", d, move=st("Splash", target="self"))])
        self.assertLess(d.hp, 500)                                  # o golpe obrigatório substituiu a escolha
        self.assertEqual(a.last_move, "solarbeam")


class TestSlotConditions(unittest.TestCase):
    def test_wish(self):
        a, bench, d = mk("A", types=("Bug",), hp=200), mk("B", hp=300), mk("D", hp=500)
        b = battle([a, bench], [d], rng=rng1())
        bench.hp = 50
        r = use_move(b, a, st("Wish", target="self"))
        self.assertFalse(r.failed)
        self.assertTrue(use_move(b, a, st("Wish", target="self")).failed)   # já há um pedido
        b.end_of_turn()
        b.switch_out(a, replacement=bench)
        b.end_of_turn()
        self.assertEqual(bench.hp, 150)                              # metade do HP de quem pediu (100)
        self.assertEqual(a.side.slot_conditions, {})

    def test_healing_wish(self):
        a, hurt, full, d = mk("A", types=("Bug",)), mk("H", hp=300), mk("F"), mk("D", hp=500)
        b = battle([a, hurt, full], [d], rng=rng1())
        hurt.hp = 10; hurt.status = "par"
        use_move(b, a, st("Healing Wish", "Psychic", target="self"))
        self.assertTrue(a.fainted)
        b.replace_fainted(a.side, 0, full)                           # não precisa de cura: fica guardado
        self.assertIn((0, "healingwish"), a.side.slot_conditions)
        b.switch_out(full, replacement=hurt)
        self.assertEqual((hurt.hp, hurt.status), (300, None))
        self.assertEqual(a.side.slot_conditions, {})
        solo = mk("S"); b2 = battle([solo], [mk("X")])
        self.assertTrue(use_move(b2, solo, st("Healing Wish", target="self")).failed)   # sem reserva

    def test_lunar_dance_restores_pp(self):
        a, hurt, d = mk("A", types=("Bug",)), mk("H", hp=300), mk("D", hp=500)
        tackle = am("Tackle")
        hurt.moves = [tackle]; hurt.pp = {"tackle": 1}
        b = battle([a, hurt], [d], rng=rng1())
        use_move(b, a, st("Lunar Dance", "Psychic", target="self"))
        b.replace_fainted(a.side, 0, hurt)
        self.assertEqual(hurt.pp["tackle"], tackle.pp)

    def test_revival_blessing(self):
        a, dead, d = mk("A", types=("Bug",)), mk("Dead", hp=300), mk("D", hp=500)
        b = battle([a, dead], [d], rng=rng1())
        self.assertTrue(use_move(b, a, st("Revival Blessing", "Normal", target="self")).failed)
        dead.fainted, dead.hp, dead.status = True, 0, "brn"
        use_move(b, a, st("Revival Blessing", "Normal", target="self"))
        self.assertEqual((dead.fainted, dead.hp, dead.status), (False, 150, None))

    def test_future_sight(self):
        a, d = mk("A", types=("Bug",)), mk("D", hp=500)
        b = battle([a], [d], rng=rng1())
        fs = am("Future Sight", "Psychic", "Special", 120, accuracy=100)
        r = use_move(b, a, fs)
        self.assertFalse(r.failed)
        self.assertTrue(use_move(b, a, fs).failed)                   # já há um golpe pendente
        b.end_of_turn(); b.end_of_turn()
        self.assertEqual(d.hp, 500)
        b.end_of_turn()
        self.assertLess(d.hp, 500)
        dark = mk("Dk", types=("Dark",), hp=500); b2 = battle([a], [dark], rng=rng1())
        use_move(b2, a, fs)
        for _ in range(3):
            b2.end_of_turn()
        self.assertEqual(dark.hp, 500)                               # Dark é imune a Psychic

    def test_future_sight_hits_replacement_and_ignores_protect(self):
        a, d, bench = mk("A", types=("Bug",)), mk("D", hp=500), mk("B", hp=500)
        b = battle([a], [d, bench], rng=rng1())
        use_move(b, a, am("Future Sight", "Psychic", "Special", 120, accuracy=100))
        b.switch_out(d, replacement=bench)
        b.add_volatile(bench, "protect", source=bench)
        for _ in range(3):
            b.end_of_turn()
        self.assertLess(bench.hp, 500)


class TestCallsMove(unittest.TestCase):
    def test_metronome(self):
        b, a, d = duel()
        b.catalog_moves = {"tackle": am("Tackle", bp=40), "metronome": st("Metronome"),
                           "banned": am("Banned", no_metronome=True)}
        use_move(b, a, st("Metronome"))
        self.assertLess(d.hp, 500)
        self.assertEqual(b.last_move_used, "metronome")
        b2, a2, d2 = duel()
        self.assertTrue(use_move(b2, a2, st("Metronome")).failed)    # sem catálogo

    def test_copycat(self):
        b, a, d = duel()
        b.catalog_moves = {"tackle": am("Tackle", bp=40)}
        b.last_move_used = "tackle"
        use_move(b, a, st("Copycat"))
        self.assertLess(d.hp, 500)
        b.last_move_used = "protect"
        self.assertTrue(use_move(b, a, st("Copycat")).failed)
        b.last_move_used = None
        self.assertTrue(use_move(b, a, st("Copycat")).failed)

    def test_sleep_talk_and_snore(self):
        b, a, d = duel()
        a.moves = [st("Sleep Talk", sleep_usable=True), am("Tackle")]
        self.assertTrue(use_move(b, a, a.moves[0]).failed)           # acordado: falha
        a.status = "slp"; a.status_state["turns"] = 3
        r = run_move(b, a, a.moves[0])
        self.assertFalse(r.failed)
        self.assertLess(d.hp, 500)
        self.assertEqual(a.status, "slp")                            # continua dormindo
        d.hp = 500
        self.assertFalse(use_move(b, a, am("Snore", "Normal", "Special", 50, sleep_usable=True)).failed)
        a.status = None
        self.assertTrue(use_move(b, a, am("Snore", "Normal", "Special", 50, sleep_usable=True)).failed)

    def test_instruct(self):
        a1, a2, foe = mk("A1", types=("Bug",)), mk("A2", types=("Bug",)), mk("F", hp=900)
        tackle = am("Tackle")
        a2.moves = [tackle]; a2.last_move = "tackle"
        b = battle([a1, a2], [foe], rng=rng1(), active=2)
        use_move(b, a1, st("Instruct", "Psychic", target="normal"), chosen_target=a2)
        self.assertLess(foe.hp, 900)
        a2.last_move = None
        self.assertTrue(use_move(b, a1, st("Instruct", "Psychic", target="normal"), chosen_target=a2).failed)


class TestSwitchFamily(unittest.TestCase):
    def test_baton_pass_and_shed_tail(self):
        a, bench, d = mk("A", types=("Bug",)), mk("B"), mk("D", hp=500)
        b = battle([a, bench], [d], rng=rng1())
        a.boosts["atk"] = 2
        a.volatiles["focusenergy"] = {"turns": None}
        a.volatiles["saltcure"] = {"turns": None}
        run_turn(b, [Action("move", a, move=st("Baton Pass", target="self", self_switch="copyvolatile"))])
        self.assertIs(b.sides[0].active[0], bench)
        self.assertEqual(bench.boosts["atk"], 2)
        self.assertIn("focusenergy", bench.volatiles)
        self.assertNotIn("saltcure", bench.volatiles)                # só o que é passável
        self.assertEqual(a.boosts["atk"], 0)
        a2, bench2 = mk("A2", types=("Bug",)), mk("B2")
        b = battle([a2, bench2], [d], rng=rng1())
        run_turn(b, [Action("move", a2, move=st("Shed Tail", target="self", self_switch="shedtail"))])
        self.assertEqual(a2.hp, 100)
        self.assertEqual(bench2.volatiles["substitute"]["hp"], 100)
        low = mk("Low", types=("Bug",)); low.hp = 100
        b = battle([low, mk("B3")], [d], rng=rng1())
        self.assertTrue(use_move(b, low, st("Shed Tail", target="self")).failed)
        solo = mk("Solo"); b = battle([solo], [d], rng=rng1())
        self.assertTrue(use_move(b, solo, st("Baton Pass", target="self", self_switch="copyvolatile")).failed)

    def test_court_change_and_ally_switch(self):
        a, d = mk("A"), mk("D", hp=500)
        b = battle([a], [d], rng=rng1())
        a.side.conditions["stealthrock"] = {"layers": 1}
        d.side.conditions["reflect"] = {"turns": 3}
        use_move(b, a, st("Court Change", "Normal", target="all"))
        self.assertEqual((list(a.side.conditions), list(d.side.conditions)), (["reflect"], ["stealthrock"]))
        a1, a2, foe = mk("A1"), mk("A2"), mk("F")
        b = battle([a1, a2], [foe], rng=rng1(), active=2)
        use_move(b, a1, st("Ally Switch", "Psychic", target="self"))
        self.assertEqual(b.sides[0].active, [a2, a1])
        b = battle([a1], [foe], rng=rng1())
        self.assertTrue(use_move(b, a1, st("Ally Switch", "Psychic", target="self")).failed)


class TestStateMoves2(unittest.TestCase):
    def test_stockpile_spit_up_swallow(self):
        b, a, d = duel()
        sp = st("Stockpile", target="self")
        self.assertTrue(use_move(b, a, am("Spit Up", "Normal", "Special", 0)).failed)
        for _ in range(3):
            use_move(b, a, sp)
        self.assertTrue(use_move(b, a, sp).failed)
        self.assertEqual((a.boosts["def"], a.boosts["spd"]), (3, 3))
        self.assertEqual(SPECIAL_MOVES["spitup"].base_power(b, a, d, am("Spit Up", bp=0)), 300)
        use_move(b, a, am("Spit Up", "Normal", "Special", 0))
        self.assertLess(d.hp, 500)
        self.assertEqual((a.boosts["def"], a.boosts["spd"], "stockpile" in a.volatiles), (0, 0, False))
        b, a, d = duel(); a.hp = 20
        use_move(b, a, sp); use_move(b, a, sp)
        use_move(b, a, st("Swallow", target="self"))
        self.assertEqual(a.hp, 120)                                  # 2 camadas: 50%
        self.assertEqual(a.boosts["def"], 0)

    def test_power_trick_wonder_room(self):
        b, a, d = duel(a_kw={"atk": 150, **{"def": 50}})
        self.assertEqual((b.get_stat(a, "atk"), b.get_stat(a, "def")), (150, 50))
        use_move(b, a, st("Power Trick", "Psychic", target="self"))
        self.assertEqual((b.get_stat(a, "atk"), b.get_stat(a, "def")), (50, 150))
        use_move(b, a, st("Power Trick", "Psychic", target="self"))
        self.assertEqual(b.get_stat(a, "atk"), 150)
        p = mk("P", spd=200)
        b = battle([p], [mk("O")])
        use_move(b, p, st("Wonder Room", "Psychic", target="all", pseudo_weather="wonderroom"))
        self.assertEqual((b.get_stat(p, "def"), b.get_stat(p, "spd")), (200, 100))

    def test_curse(self):
        gh, d = mk("G", types=("Ghost",), hp=200), mk("D", hp=400)
        b = battle([gh], [d], rng=rng1())
        use_move(b, gh, st("Curse", "Ghost", target="randomNormal"))
        self.assertEqual(gh.hp, 100)
        self.assertIn("curse", d.volatiles)
        b.end_of_turn()
        self.assertEqual(d.hp, 300)
        self.assertTrue(use_move(b, gh, st("Curse", "Ghost", target="randomNormal")).failed)
        n, d2 = mk("N"), mk("D2", hp=400)
        b = battle([n], [d2], rng=rng1())
        use_move(b, n, st("Curse", "Ghost", target="randomNormal"))
        self.assertEqual((n.boosts["atk"], n.boosts["def"], n.boosts["spe"]), (1, 1, -1))
        self.assertNotIn("curse", d2.volatiles)

    def test_throat_chop_perish_aria(self):
        b, a, d = duel()
        use_move(b, a, am("Throat Chop", "Dark", "Physical", 80))
        self.assertIn("throatchop", d.volatiles)
        self.assertFalse(b.before_move(d, am("Hyper Voice", flags={"sound": 1})))
        self.assertTrue(b.before_move(d, am("Tackle")))
        for _ in range(2):
            b.end_of_turn()
        self.assertNotIn("throatchop", d.volatiles)
        a2, sp = mk("A2"), mk("SP", ability="Soundproof", hp=300)
        b = battle([a2], [sp], rng=rng1())
        use_move(b, a2, st("Perish Song", "Normal", target="all"))
        self.assertIn("perishsong", a2.volatiles)
        self.assertNotIn("perishsong", sp.volatiles)
        for _ in range(3):
            b.end_of_turn()
        self.assertFalse(a2.fainted)
        b.end_of_turn()
        self.assertTrue(a2.fainted)
        b, a, d = duel(); d.status = "brn"
        use_move(b, a, am("Sparkling Aria", "Water", "Special", 90))
        self.assertIsNone(d.status)

    def test_beat_up_aura_wheel(self):
        a, h1, h2, sick, d = mk("A", types=("Bug",)), mk("H1"), mk("H2"), mk("S"), mk("D", hp=500)
        sick.status = "brn"
        b = battle([a, h1, h2, sick], [d], rng=rng1())
        r = use_move(b, a, am("Beat Up", "Dark", "Physical", 0))
        self.assertEqual(r.hits[0].hits, 3)                          # A, H1, H2 (S está com status)
        move_ = am("Aura Wheel", "Electric", "Physical", 110)
        for species, t in (("Morpeko", "Electric"), ("Morpeko-Hangry", "Dark")):
            a.species = species
            pm = b.prepare_move(a, move_)
            SPECIAL_MOVES["aurawheel"].on_modify_move(b, a, pm)
            self.assertEqual(pm.type, t)

    def test_tar_shot_glaive_rush_syrup_bomb(self):
        b, a, d = duel()
        self.assertEqual(b.type_effectiveness("Fire", d), 1)
        b.add_volatile(d, "tarshot", source=a)
        self.assertEqual(b.type_effectiveness("Fire", d), 2)
        self.assertEqual(b.type_effectiveness("Water", d), 1)
        b, a, d = duel()
        use_move(b, a, am("Glaive Rush", "Dragon", "Physical", 120, self_effect={"volatileStatus": "glaiverush"}))
        self.assertIn("glaiverush", a.volatiles)
        self.assertIs(b.get_accuracy(am("Thunder", accuracy=30), d, a), True)
        self.assertEqual(b.run_event("modify_damage", attacker=d, defender=a, move=am(), relay=100), 200)
        b.before_move(a, am())
        self.assertNotIn("glaiverush", a.volatiles)
        b, a, d = duel()
        b.add_volatile(d, "syrupbomb", source=a)
        for _ in range(4):
            b.end_of_turn()
        self.assertEqual(d.boosts["spe"], -3)                        # 3 turnos


class TestMoreAbilities(unittest.TestCase):
    def test_magic_coat_and_bounce(self):
        a, d = mk("A", types=("Bug",)), mk("D", hp=500, types=("Bug",))
        b = battle([a], [d], rng=rng1())
        b.add_volatile(d, "magiccoat", source=d)
        tw = st("Thunder Wave", "Electric", status="par", flags={"reflectable": 1}, accuracy=90)
        use_move(b, a, tw)
        self.assertEqual((a.status, d.status), ("par", None))
        a2, mb = mk("A2", types=("Bug",)), mk("MB", ability="Magic Bounce", hp=500, types=("Bug",))
        b = battle([a2], [mb], rng=rng1())
        use_move(b, a2, tw)
        self.assertEqual((a2.status, mb.status), ("par", None))
        use_move(b, a2, st("Swords Dance", target="self", boosts={"atk": 2}))   # sem a flag: não reflete
        a3, mb2 = mk("A3", ability="Magic Bounce", types=("Bug",)), mk("MB2", ability="Magic Bounce", types=("Bug",))
        b = battle([a3], [mb2], rng=rng1())
        use_move(b, a3, tw)                                           # sem ping-pong infinito
        mold = mk("M", ability="Mold Breaker", types=("Bug",))
        b = battle([mold], [mk("X", ability="Magic Bounce")], rng=rng1())
        use_move(b, mold, tw)
        self.assertEqual(b.sides[1].active[0].status, "par")          # Mold Breaker ignora

    def test_cursed_body(self):
        a, cb = mk("A", types=("Bug",)), mk("CB", ability="Cursed Body", hp=500)
        b = battle([a], [cb], rng=FixedRng(0, roll=0))
        use_move(b, a, am("Slam"))
        self.assertEqual(a.volatiles["disable"]["move"], "slam")
        self.assertTrue(b.is_move_disabled(a, am("Slam")))

    def test_dancer(self):
        a, dn = mk("A", types=("Bug",)), mk("DN", ability="Dancer", hp=500)
        b = battle([a], [dn], rng=rng1())
        dd = st("Dragon Dance", "Dragon", target="self", boosts={"atk": 1, "spe": 1}, flags={"dance": 1})
        use_move(b, a, dd)
        self.assertEqual((a.boosts["atk"], dn.boosts["atk"]), (1, 1))
        self.assertEqual(dn.boosts["spe"], 1)
        use_move(b, a, st("Swords Dance", target="self", boosts={"atk": 2}))
        self.assertEqual(dn.boosts["atk"], 1)                         # não é golpe de dança

    def test_mycelium_might(self):
        mm, volt = mk("MM", ability="Mycelium Might", types=("Bug",)), mk("V", ability="Volt Absorb", hp=500)
        b = battle([mm], [volt], rng=rng1())
        use_move(b, mm, st("Thunder Wave", "Electric", status="par", accuracy=90))
        self.assertEqual(volt.status, "par")                          # ignorou Volt Absorb
        self.assertEqual(b.get_fractional_priority(mm, st("Taunt")), -0.1)
        self.assertEqual(b.get_fractional_priority(mm, am()), 0.0)

    def test_disguise_and_ice_face(self):
        mimi, a = mk("Mimikyu", ability="Disguise", hp=160), mk("A", types=("Bug",))
        b = battle([a], [mimi], rng=rng1())
        use_move(b, a, am("Tackle", bp=100))
        self.assertEqual(mimi.hp, 160 - 20)                           # só o 1/8 de custo
        self.assertEqual(mimi.species, "Mimikyu-Busted")
        use_move(b, a, am("Tackle", bp=100))
        self.assertLess(mimi.hp, 140)                                 # agora toma dano
        mimi2 = mk("Mimikyu", ability="Disguise", hp=160)
        b = battle([a], [mimi2], rng=rng1()); b.field_weather = "sandstorm"; b.weather_turns = 5
        b.end_of_turn()
        self.assertEqual(mimi2.species, "Mimikyu")                    # dano de clima não quebra
        ice = mk("Eiscue", ability="Ice Face", hp=500)
        b = battle([a], [ice], rng=rng1())
        use_move(b, a, am("Water Gun", "Water", "Special", 40))
        self.assertLess(ice.hp, 500)                                  # golpe especial passa
        ice.hp = 500
        use_move(b, a, am("Tackle", bp=100))
        self.assertEqual((ice.hp, ice.species), (500, "Eiscue-Noice"))
        b.set_weather("snow")
        self.assertEqual(ice.species, "Eiscue")

    def test_hunger_switch(self):
        mo = mk("Morpeko", ability="Hunger Switch")
        b = battle([mo], [mk("D")])
        b.end_of_turn()
        self.assertEqual(mo.species, "Morpeko-Hangry")
        b.end_of_turn()
        self.assertEqual(mo.species, "Morpeko")


if __name__ == "__main__":
    unittest.main()
