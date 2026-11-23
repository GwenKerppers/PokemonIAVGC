import unittest

from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine.executor import use_move
from vgc_ai.engine.special_moves import SPECIAL_MOVES
from vgc_ai.engine.turn import Action, order_actions, run_turn


def am(name="Hit", type_="Normal", cat="Physical", bp=40, **kw):
    return move(name, type_, cat, bp, accuracy=kw.pop("accuracy", True), **kw)


def st(name="Status", type_="Normal", **kw):
    return move(name, type_, "Status", 0, accuracy=kw.pop("accuracy", True), **kw)


def mv(p, m, target=None):
    return Action("move", p, move=m, target=target)


def rng1():
    return FixedRng(1, roll=0)           # acerta tudo, sem crítico, rolagem máxima


class TestOrder(unittest.TestCase):
    def test_speed_priority_and_trick_room(self):
        fast, slow = mk("F", spe=200), mk("S", spe=50)
        b = battle([fast], [slow], rng=rng1())
        acts = [mv(slow, am()), mv(fast, am())]
        self.assertEqual([a.pokemon for a in order_actions(b, acts)], [fast, slow])
        qa = am("Quick Attack", priority=1)
        acts = [mv(fast, am()), mv(slow, qa)]
        self.assertEqual(order_actions(b, acts)[0].pokemon, slow)          # prioridade vence velocidade
        b.pseudo_weather["trickroom"] = {"turns": 5}
        acts = [mv(fast, am()), mv(slow, am())]
        self.assertEqual(order_actions(b, acts)[0].pokemon, slow)          # Trick Room inverte
        acts = [mv(fast, am()), mv(slow, qa)]
        self.assertEqual(order_actions(b, acts)[0].pokemon, slow)          # prioridade ainda conta

    def test_switch_goes_first(self):
        fast, slow, bench = mk("F", spe=200), mk("S", spe=50), mk("B")
        b = battle([slow, bench], [fast], rng=rng1())
        acts = [mv(fast, am(priority=3)), Action("switch", slow, switch_to=bench)]
        self.assertEqual(order_actions(b, acts)[0].kind, "switch")

    def test_tailwind_paralysis_speed(self):
        a, d = mk("A", spe=100), mk("D", spe=150)
        b = battle([a], [d], rng=rng1())
        a.side.conditions["tailwind"] = {"turns": 4}
        self.assertEqual(order_actions(b, [mv(d, am()), mv(a, am())])[0].pokemon, a)    # 100 x2 = 200
        d.status = "par"
        a.side.conditions.clear()
        self.assertEqual(order_actions(b, [mv(d, am()), mv(a, am())])[0].pokemon, a)    # 150 x0.5 = 75

    def test_stall_quick_draw_prankster_gale_wings(self):
        st_, normal = mk("St", spe=300, ability="Stall"), mk("N", spe=100)
        b = battle([st_], [normal], rng=rng1())
        self.assertEqual(order_actions(b, [mv(st_, am()), mv(normal, am())])[0].pokemon, normal)
        qd, other = mk("Q", spe=100, ability="Quick Draw"), mk("O", spe=200)
        b = battle([qd], [other], rng=FixedRng(0))                                       # chance 3/10 acerta
        self.assertEqual(order_actions(b, [mv(other, am()), mv(qd, am())])[0].pokemon, qd)
        b = battle([qd], [other], rng=FixedRng(99))
        self.assertEqual(order_actions(b, [mv(other, am()), mv(qd, am())])[0].pokemon, other)
        pr, fast = mk("P", spe=10, ability="Prankster"), mk("F", spe=300)
        b = battle([pr], [fast], rng=rng1())
        self.assertEqual(order_actions(b, [mv(fast, am()), mv(pr, st("Taunt"))])[0].pokemon, pr)
        gw = mk("G", spe=10, ability="Gale Wings")
        b = battle([gw], [fast], rng=rng1())
        flying = am("Brave Bird", "Flying", bp=120)
        self.assertEqual(order_actions(b, [mv(fast, am()), mv(gw, flying)])[0].pokemon, gw)
        gw.hp = 100
        self.assertEqual(order_actions(b, [mv(fast, am()), mv(gw, flying)])[0].pokemon, fast)

    def test_ordering_does_not_dirty_the_catalog_move(self):
        pr = mk("P", ability="Prankster")
        b = battle([pr], [mk("D")], rng=rng1())
        m = st("Taunt")
        order_actions(b, [mv(pr, m)])
        self.assertFalse(m.prankster_boosted)


class TestRunTurn(unittest.TestCase):
    def test_basic_turn_and_faint_skip(self):
        a, d = mk("A", spe=200, types=("Bug",)), mk("D", spe=50, hp=40)
        b = battle([a], [d], rng=rng1())
        r = run_turn(b, [mv(d, am(bp=100)), mv(a, am(bp=300))])
        self.assertTrue(d.fainted)
        self.assertEqual(a.hp, 200)                                       # D morreu antes de agir
        self.assertEqual(len(r.results), 1)
        self.assertEqual(r.winner, 0)

    def test_end_of_turn_runs(self):
        a, d = mk("A"), mk("D")
        d.status = "brn"
        b = battle([a], [d], rng=rng1())
        run_turn(b, [mv(a, st("Splash", target="self")), mv(d, st("Splash", target="self"))])
        self.assertEqual(d.hp, 200 - 12)
        self.assertEqual(b.turn, 1)

    def test_self_switch_and_force_switch(self):
        a, bench = mk("A", types=("Bug",)), mk("B")
        d, d2 = mk("D", hp=500), mk("D2", hp=500)
        b = battle([a, bench], [d, d2], rng=rng1())
        run_turn(b, [mv(a, am("U-turn", "Bug", bp=70, self_switch=True))])
        self.assertIs(b.sides[0].active[0], bench)
        b = battle([a, bench], [d, d2], rng=rng1())
        run_turn(b, [mv(a, am("Dragon Tail", "Dragon", bp=60, force_switch=True, priority=-6))])
        self.assertIs(b.sides[1].active[0], d2)

    def test_forced_switch_blocked_by_suction_cups(self):
        a = mk("A", types=("Bug",))
        d, d2 = mk("D", hp=500, ability="Suction Cups"), mk("D2")
        b = battle([a], [d, d2], rng=rng1())
        run_turn(b, [mv(a, am("Dragon Tail", "Dragon", bp=60, force_switch=True))])
        self.assertIs(b.sides[1].active[0], d)

    def test_needs_switch_and_replace_with_hazards(self):
        a, d, d2 = mk("A", types=("Bug",), spe=200), mk("D", hp=10, spe=50), mk("D2", hp=160)
        b = battle([a], [d, d2], rng=rng1())
        b.add_side_condition(d.side, "stealthrock")
        r = run_turn(b, [mv(a, am(bp=100))])
        self.assertEqual(r.needs_switch, [(1, 0)])
        self.assertIsNone(r.winner)
        with self.assertRaises(ValueError):
            b.replace_fainted(a.side, 0, d2)                             # slot ainda ocupado
        b.replace_fainted(d.side, 0, d2)
        self.assertIs(b.sides[1].active[0], d2)
        self.assertEqual(d2.hp, 160 - 20)                                 # Stealth Rock (Normal: 1/8)

    def test_winner_draw_and_none(self):
        a, d = mk("A"), mk("D")
        b = battle([a], [d])
        self.assertIsNone(b.winner())
        a.fainted = True
        self.assertEqual(b.winner(), 1)
        d.fainted = True
        self.assertEqual(b.winner(), -1)

    def test_trapped_cannot_switch(self):
        a, bench, foe = mk("A"), mk("B"), mk("F", ability="Arena Trap")
        b = battle([a, bench], [foe], rng=rng1())
        run_turn(b, [Action("switch", a, switch_to=bench), mv(foe, st("Splash", target="self"))])
        self.assertIs(b.sides[0].active[0], a)

    def test_forced_move_overrides_choice(self):
        a, d = mk("A", types=("Bug",)), mk("D", hp=500)
        outrage = am("Outrage", "Dragon", bp=120)
        a.moves = [outrage, am("Tackle")]
        b = battle([a], [d], rng=rng1())
        a.volatiles["lockedmove"] = {"move": "outrage", "turns": 2, "source": a}
        run_turn(b, [mv(a, am("Tackle"))])
        self.assertEqual(a.last_move, "outrage")

    def test_before_move_blocks_in_turn(self):
        a, d = mk("A"), mk("D", hp=500)
        a.status = "slp"; a.status_state["turns"] = 3
        b = battle([a], [d], rng=rng1())
        r = run_turn(b, [mv(a, am())])
        self.assertTrue(r.results[0][1].failed)
        self.assertEqual(d.hp, 500)


class TestHistoryMoves(unittest.TestCase):
    def setUp(self):
        self.a = mk("A", types=("Bug",), spe=50, hp=400)      # lento
        self.d = mk("D", types=("Bug",), spe=200, hp=400)     # rápido
        self.b = battle([self.a], [self.d], rng=rng1())

    def test_sucker_punch(self):
        sp = am("Sucker Punch", "Dark", bp=70, priority=1)
        run_turn(self.b, [mv(self.a, sp), mv(self.d, am("Tackle", bp=40))])
        self.assertLess(self.d.hp, 400)
        self.d.hp = 400
        run_turn(self.b, [mv(self.a, sp), mv(self.d, st("Swords Dance", target="self", boosts={"atk": 2}))])
        self.assertEqual(self.d.hp, 400)                                  # alvo escolheu golpe de status
        run_turn(self.b, [mv(self.a, sp)])
        self.assertEqual(self.d.hp, 400)                                  # alvo não age

    def test_sucker_punch_fails_if_target_moved(self):
        sp = am("Sucker Punch", "Dark", bp=70, priority=1)
        fast_sp = mk("F", types=("Bug",), spe=10)
        b = battle([fast_sp], [self.d], rng=rng1())
        b.turn_pending = set()                                             # alvo já agiu
        self.assertTrue(use_move(b, fast_sp, sp).failed)

    def test_counter_mirror_coat_metal_burst(self):
        for name, cat, factor, t in (("Counter", "Physical", 2, "Fighting"),
                                     ("Mirror Coat", "Special", 2, "Psychic"),
                                     ("Metal Burst", "Physical", 1.5, "Steel")):
            a = mk("A", types=("Bug",), spe=50, hp=400)
            d = mk("D", types=("Bug",), spe=200, hp=400)
            b = battle([a], [d], rng=rng1())
            counter = am(name, t, cat, 0, priority=-5, target="scripted")
            run_turn(b, [mv(d, am("Hit", "Normal", cat, 60)), mv(a, counter)])
            taken = 400 - a.hp
            self.assertGreater(taken, 0, name)
            self.assertEqual(400 - d.hp, int(taken * factor), name)
        # categoria errada: falha
        a = mk("A", types=("Bug",), spe=50, hp=400); d = mk("D", types=("Bug",), spe=200, hp=400)
        b = battle([a], [d], rng=rng1())
        r = run_turn(b, [mv(d, am("Hit", "Normal", "Special", 60)),
                         mv(a, am("Counter", "Fighting", "Physical", 0, priority=-5, target="scripted"))])
        self.assertEqual(d.hp, 400)

    def test_avalanche_assurance_payback_revenge(self):
        h = am("Hit", bp=40)
        for name, hit_first in (("Avalanche", True), ("Revenge", True)):
            a = mk("A", types=("Bug",), spe=50, hp=400); d = mk("D", types=("Bug",), spe=200, hp=400)
            b = battle([a], [d], rng=rng1())
            run_turn(b, [mv(d, h), mv(a, am(name, "Ice", bp=60, priority=-4))])
            doubled = 400 - d.hp
            a2 = mk("A", types=("Bug",), spe=50, hp=400); d2 = mk("D", types=("Bug",), spe=200, hp=400)
            b2 = battle([a2], [d2], rng=rng1())
            run_turn(b2, [mv(a2, am(name, "Ice", bp=60, priority=-4))])
            self.assertGreater(doubled, 400 - d2.hp, name)
        # Assurance: alvo machucado neste turno
        a = mk("A", types=("Bug",), spe=50, hp=400); d = mk("D", types=("Bug",), spe=200, hp=400)
        b = battle([a], [d], rng=rng1())
        h2 = SPECIAL_MOVES["assurance"]
        self.assertEqual(h2.base_power(b, a, d, am("Assurance", bp=60)), 60)
        d.hurt_this_turn = 5
        self.assertEqual(h2.base_power(b, a, d, am("Assurance", bp=60)), 120)
        pb = SPECIAL_MOVES["payback"]
        self.assertEqual(pb.base_power(b, a, d, am("Payback", bp=50)), 50)
        d.moved_this_turn = True
        self.assertEqual(pb.base_power(b, a, d, am("Payback", bp=50)), 100)

    def test_round_fusion_stomping(self):
        a, d = self.a, self.d
        rd = SPECIAL_MOVES["round"]
        self.assertEqual(rd.base_power(self.b, a, d, am("Round", bp=60)), 60)
        self.b.turn_moves.append("round")
        self.assertEqual(rd.base_power(self.b, a, d, am("Round", bp=60)), 120)
        fb = SPECIAL_MOVES["fusionbolt"]
        self.assertEqual(fb.base_power(self.b, a, d, am("Fusion Bolt", bp=100)), 100)
        self.b.turn_moves.append("fusionflare")
        self.assertEqual(fb.base_power(self.b, a, d, am("Fusion Bolt", bp=100)), 200)
        stomp = SPECIAL_MOVES["stompingtantrum"]
        self.assertEqual(stomp.base_power(self.b, a, d, am("Stomping Tantrum", bp=75)), 75)
        a.last_move_failed = True
        self.assertEqual(stomp.base_power(self.b, a, d, am("Stomping Tantrum", bp=75)), 150)

    def test_echoed_voice_stack(self):
        a, d = mk("A", types=("Bug",)), mk("D", hp=900)
        b = battle([a], [d], rng=rng1())
        ev = am("Echoed Voice", "Normal", "Special", 40)
        dmgs = []
        for _ in range(3):
            d.hp = 900
            use_move(b, a, ev)
            dmgs.append(900 - d.hp)
            b.end_of_turn()
        self.assertTrue(dmgs[0] < dmgs[1] < dmgs[2])
        self.assertEqual(b.pseudo_weather["echoedvoice"]["mult"], 3)
        b.end_of_turn(); b.end_of_turn()                                  # um turno sem usar zera
        self.assertNotIn("echoedvoice", b.pseudo_weather)

    def test_fury_cutter_and_rollout(self):
        a, d = mk("A", types=("Bug",)), mk("D", hp=900)
        b = battle([a], [d], rng=rng1())
        fc = am("Fury Cutter", "Bug", bp=40, accuracy=95)
        out = []
        for _ in range(3):
            d.hp = 900
            use_move(b, a, fc)
            out.append(900 - d.hp)
        self.assertTrue(out[0] < out[1] < out[2])
        b.rng = FixedRng(99, roll=0)
        use_move(b, a, fc)                                                # erra: perde a sequência
        self.assertNotIn("furycutter", a.volatiles)
        b.rng = rng1()
        ro = am("Rollout", "Rock", bp=30, accuracy=90)
        a2 = mk("A2", types=("Bug",)); b2 = battle([a2], [mk("D", hp=900)], rng=rng1())
        a2.moves = [ro]
        use_move(b2, a2, ro)
        self.assertEqual(b2.forced_move(a2), "rollout")
        self.assertEqual(SPECIAL_MOVES["rollout"].base_power(b2, a2, b2.sides[1].active[0], ro), 60)
        a2.volatiles["defensecurl"] = {}
        self.assertEqual(SPECIAL_MOVES["rollout"].base_power(b2, a2, b2.sides[1].active[0], ro), 120)
        for _ in range(4):
            use_move(b2, a2, ro)
        self.assertNotIn("rollout", a2.volatiles)                         # 5 usos: fim da sequência

    def test_last_respects_rage_fist_hard_press_parade(self):
        a, d = self.a, self.d
        bench1, bench2 = mk("B1"), mk("B2")
        b = battle([a, bench1, bench2], [d], rng=rng1())
        bench1.fainted = bench2.fainted = True
        self.assertEqual(SPECIAL_MOVES["lastrespects"].base_power(b, a, d, am("Last Respects", bp=50)), 150)
        a.times_attacked = 3
        self.assertEqual(SPECIAL_MOVES["ragefist"].base_power(b, a, d, am("Rage Fist", bp=50)), 200)
        a.times_attacked = 20
        self.assertEqual(SPECIAL_MOVES["ragefist"].base_power(b, a, d, am("Rage Fist", bp=50)), 350)
        d.hp = 200
        self.assertEqual(SPECIAL_MOVES["hardpress"].base_power(b, a, d, am("Hard Press", bp=100)), 50)
        self.assertEqual(SPECIAL_MOVES["infernalparade"].base_power(b, a, d, am("Infernal Parade", bp=60)), 60)
        d.status = "brn"
        self.assertEqual(SPECIAL_MOVES["infernalparade"].base_power(b, a, d, am("Infernal Parade", bp=60)), 120)

    def test_terrain_power_moves(self):
        a, d = self.a, self.d
        b = self.b
        rv = SPECIAL_MOVES["risingvoltage"]
        self.assertEqual(rv.base_power(b, a, d, am("Rising Voltage", bp=70)), 70)
        b.terrain = "electricterrain"
        self.assertEqual(rv.base_power(b, a, d, am("Rising Voltage", bp=70)), 140)
        self.assertEqual(SPECIAL_MOVES["psyblade"].base_power(b, a, d, am("Psyblade", bp=80)), 120)
        b.terrain = "psychicterrain"
        self.assertEqual(SPECIAL_MOVES["expandingforce"].base_power(b, a, d, am("Expanding Force", bp=80)), 120)

    def test_magnitude_and_salts(self):
        a, d = self.a, self.d
        mg = SPECIAL_MOVES["magnitude"]
        for roll, bp in ((0, 10), (10, 30), (30, 50), (50, 70), (70, 90), (90, 110), (99, 150)):
            self.b.rng = FixedRng(roll)
            self.assertEqual(mg.base_power(self.b, a, d, am("Magnitude", bp=0)), bp, roll)
        self.b.rng = rng1()
        d.status = "slp"
        use_move(self.b, a, am("Wake-Up Slap", "Fighting", bp=70))
        self.assertIsNone(d.status)
        d.status = "par"
        use_move(self.b, a, am("Smelling Salts", "Normal", bp=70))
        self.assertIsNone(d.status)
        d.status = "par"
        use_move(self.b, a, am("Wake-Up Slap", "Fighting", bp=70))
        self.assertEqual(d.status, "par")

    def test_false_swipe(self):
        a, d = self.a, mk("D", hp=50)
        b = battle([a], [d], rng=rng1())
        use_move(b, a, am("False Swipe", bp=200))
        self.assertEqual(d.hp, 1)
        use_move(b, a, am("False Swipe", bp=200))
        self.assertEqual(d.hp, 1)
        self.assertFalse(d.fainted)

    def test_double_shock_burn_up(self):
        e = mk("E", types=("Electric", "Flying")); d = mk("D", hp=500)
        b = battle([e], [d], rng=rng1())
        use_move(b, e, am("Double Shock", "Electric", "Physical", 120))
        self.assertEqual(e.types, ["Flying"])
        self.assertTrue(use_move(b, e, am("Double Shock", "Electric", "Physical", 120)).failed)

    def test_after_you_and_quash(self):
        a1, a2 = mk("A1", spe=100), mk("A2", spe=10)
        d1, d2 = mk("D1", spe=60, hp=500), mk("D2", spe=200, hp=500)
        b = battle([a1, a2], [d1, d2], rng=rng1(), active=2)
        splash = st("Splash", target="self")
        r = run_turn(b, [mv(a1, st("After You", target="adjacentAlly"), a2), mv(a2, splash),
                         mv(d1, splash), mv(d2, splash)])
        order = [act.pokemon.name for act, _ in r.results]
        self.assertEqual(order, ["D2", "A1", "A2", "D1"])                 # A2 age logo depois de A1
        b = battle([a1, a2], [d1, d2], rng=rng1(), active=2)
        r = run_turn(b, [mv(a1, st("Quash", target="normal"), d1), mv(a2, splash),
                         mv(d1, splash), mv(d2, splash)])
        order = [act.pokemon.name for act, _ in r.results]
        self.assertEqual(order, ["D2", "A1", "A2", "D1"])                 # D1 foi para o fim

    def test_focus_punch_beak_blast_shell_trap(self):
        a = mk("A", types=("Bug",), spe=50, hp=400)
        d = mk("D", types=("Bug",), spe=200, hp=400)
        b = battle([a], [d], rng=rng1())
        fp = am("Focus Punch", "Fighting", bp=150, priority=-3)
        run_turn(b, [mv(d, am("Tackle", bp=40)), mv(a, fp)])
        self.assertEqual(d.hp, 400)                                       # perdeu a concentração
        a2 = mk("A2", types=("Bug",), spe=50, hp=400); d2 = mk("D2", types=("Bug",), spe=200, hp=400)
        b = battle([a2], [d2], rng=rng1())
        run_turn(b, [mv(d2, st("Splash", target="self")), mv(a2, fp)])
        self.assertLess(d2.hp, 400)                                       # sem ser atingido, acerta
        a3 = mk("A3", types=("Bug",), spe=50, hp=400); d3 = mk("D3", types=("Bug",), spe=200, hp=400)
        b = battle([a3], [d3], rng=rng1())
        bb = am("Beak Blast", "Flying", bp=100, priority=-3, flags={"contact": 1})
        run_turn(b, [mv(d3, am("Tackle", bp=40, flags={"contact": 1})), mv(a3, bb)])
        self.assertEqual(d3.status, "brn")
        a4 = mk("A4", types=("Bug",), spe=50, hp=400); d4 = mk("D4", types=("Bug",), spe=200, hp=400)
        b = battle([a4], [d4], rng=rng1())
        stp = am("Shell Trap", "Fire", "Special", 150, priority=-3)
        run_turn(b, [mv(d4, am("Tackle", bp=40)), mv(a4, stp)])
        self.assertLess(d4.hp, 400)
        a5 = mk("A5", types=("Bug",), spe=50, hp=400); d5 = mk("D5", types=("Bug",), spe=200, hp=400)
        b = battle([a5], [d5], rng=rng1())
        run_turn(b, [mv(d5, st("Splash", target="self")), mv(a5, stp)])
        self.assertEqual(d5.hp, 400)                                      # ninguém o atingiu: falha


class TestMoreConditions(unittest.TestCase):
    def test_mustrecharge(self):
        a, d = mk("A", types=("Bug",), spe=200), mk("D", hp=900)
        b = battle([a], [d], rng=rng1())
        hb = am("Hyper Beam", "Normal", "Special", 150, self_effect={"volatileStatus": "mustrecharge"})
        r = run_turn(b, [mv(a, hb)])
        self.assertIn("mustrecharge", a.volatiles)
        hp = d.hp
        r = run_turn(b, [mv(a, hb)])
        self.assertTrue(r.results[0][1].failed)
        self.assertEqual(d.hp, hp)
        r = run_turn(b, [mv(a, hb)])
        self.assertLess(d.hp, hp)

    def test_follow_me_rage_powder_helping_hand(self):
        a, d1, d2 = mk("A", types=("Bug",)), mk("D1", hp=500), mk("D2", hp=500)
        b = battle([a], [d1, d2], rng=rng1(), active=2)
        b.add_volatile(d2, "followme", source=d2)
        use_move(b, a, am("Tackle", bp=40, target="normal"), chosen_target=d1)
        self.assertEqual(d1.hp, 500)
        self.assertLess(d2.hp, 500)
        d2.hp = 500
        lr = mk("LR", ability="Lightning Rod", hp=500)
        b2 = battle([a], [d1, lr], rng=rng1(), active=2)
        b2.add_volatile(d1, "followme", source=d1)
        use_move(b2, a, am("Thunderbolt", "Electric", "Special", 90, target="normal"), chosen_target=lr)
        self.assertEqual(lr.boosts["spa"], 0)                             # Follow Me vence Lightning Rod
        b3 = battle([a], [d1, d2], rng=rng1(), active=2)
        b3.add_volatile(d2, "ragepowder", source=d2)
        grass = mk("G", types=("Grass",))
        b4 = battle([grass], [d1, d2], rng=rng1(), active=2)
        b4.add_volatile(d2, "ragepowder", source=d2)
        use_move(b4, grass, am("Tackle", bp=40, target="normal"), chosen_target=d1)
        self.assertLess(d1.hp, 500)                                       # Grama ignora Rage Powder
        a1, a2, foe = mk("A1", types=("Bug",)), mk("A2", types=("Bug",)), mk("F", hp=900)
        b5 = battle([a1, a2], [foe], rng=rng1(), active=2)
        use_move(b5, a1, am("Tackle", bp=40))
        base = 900 - foe.hp
        foe.hp = 900
        b5.add_volatile(a2, "helpinghand", source=a1)
        use_move(b5, a2, am("Tackle", bp=40))
        self.assertGreater(900 - foe.hp, base - 1)
        self.assertEqual(b5.run_event("base_power", attacker=a2, defender=foe, move=am(), relay=40), 60)

    def test_destiny_bond(self):
        a, d = mk("A", types=("Bug",)), mk("D", hp=10)
        b = battle([a], [d], rng=rng1())
        b.add_volatile(d, "destinybond", source=d)
        use_move(b, a, am(bp=200))
        self.assertTrue(d.fainted)
        self.assertTrue(a.fainted)
        a2, d2 = mk("A2", types=("Bug",)), mk("D2", hp=10)
        b = battle([a2], [d2], rng=rng1())
        b.add_volatile(d2, "destinybond", source=d2)
        b.before_move(d2, am())                                            # usar outro golpe desfaz
        use_move(b, a2, am(bp=200))
        self.assertFalse(a2.fainted)

    def test_residual_volatiles(self):
        p = mk("P", hp=160); p.hp = 100
        b = battle([p], [mk("O")])
        b.add_volatile(p, "aquaring"); b.add_volatile(p, "ingrain")
        b.end_of_turn()
        self.assertEqual(p.hp, 120)
        self.assertFalse(b.can_switch(p))                                  # Ingrain prende
        q = mk("Q", hp=160)
        b2 = battle([mk("O")], [q])
        b2.add_volatile(q, "saltcure")
        b2.end_of_turn()
        self.assertEqual(q.hp, 160 - 20)
        w = mk("W", hp=160, types=("Water",)); b3 = battle([mk("O")], [w]); b3.add_volatile(w, "saltcure")
        b3.end_of_turn()
        self.assertEqual(w.hp, 160 - 40)

    def test_heal_block_lock_on_minimize_imprison(self):
        p = mk("P", hp=160); p.hp = 50
        b = battle([mk("O")], [p])
        b.add_volatile(p, "healblock", source=b.sides[0].active[0])
        self.assertEqual(b.heal(p, 40), 0)
        self.assertFalse(b.before_move(p, st("Recover", flags={"heal": 1})))
        a, d = mk("A", types=("Bug",)), mk("D", hp=500)
        b = battle([a], [d], rng=rng1())
        self.assertIsNot(b.get_accuracy(am("Thunder", accuracy=30), a, d), True)
        use_move(b, a, st("Lock-On", target="normal", accuracy=True), chosen_target=d)
        self.assertIs(b.get_accuracy(am("Thunder", accuracy=30), a, d), True)
        self.assertNotIn("lockon", d.volatiles)                           # o volátil fica em quem usou
        b = battle([a], [d])
        b.add_volatile(d, "minimize", source=d)
        self.assertIs(b.get_accuracy(am("Stomp", accuracy=50), a, d), True)
        self.assertEqual(b.run_event("modify_damage", attacker=a, defender=d, move=am("Stomp"), relay=100), 200)
        self.assertEqual(b.run_event("modify_damage", attacker=a, defender=d, move=am("Tackle"), relay=100), 100)
        imp, foe = mk("I"), mk("F")
        imp.moves = [am("Tackle"), am("Slam")]
        b = battle([imp], [foe])
        b.add_volatile(imp, "imprison", source=imp)
        self.assertFalse(b.before_move(foe, am("Tackle")))
        self.assertTrue(b.before_move(foe, am("Quick Attack")))

    def test_roost_removes_flying(self):
        f = mk("F", types=("Flying", "Normal")); a = mk("A")
        b = battle([a], [f])
        self.assertEqual(b.type_effectiveness("Ground", f), 0)
        b.add_volatile(f, "roost", source=f)
        self.assertEqual(f.current_types(), ["Normal"])
        self.assertEqual(b.type_effectiveness("Ground", f), 1)
        pf = mk("PF", types=("Flying",)); pf.volatiles["roost"] = {}
        self.assertEqual(pf.current_types(), ["Normal"])
        self.assertEqual(f.types, ["Flying", "Normal"])                   # tipos de verdade não mudam


class TestTeamAndTypeMoves(unittest.TestCase):
    def test_heal_bell_refresh(self):
        a, ally, bench, foe = mk("A"), mk("Al"), mk("B"), mk("F")
        ally.status, bench.status = "par", "brn"
        b = battle([a, ally, bench], [foe], active=2, rng=rng1())
        use_move(b, a, st("Heal Bell", "Normal", target="allyTeam"))
        self.assertEqual((ally.status, bench.status), (None, None))
        sp = mk("S", ability="Soundproof"); sp.status = "psn"
        b = battle([a, sp], [foe], active=2, rng=rng1())
        use_move(b, a, st("Heal Bell", "Normal", target="allyTeam"))
        self.assertEqual(sp.status, "psn")                                # Soundproof ativo ignora
        a.status = "brn"
        use_move(b, a, st("Refresh", "Normal", target="self"))
        self.assertIsNone(a.status)
        self.assertTrue(use_move(b, a, st("Refresh", "Normal", target="self")).failed)

    def test_type_changing_moves(self):
        a, d = mk("A"), mk("D", types=("Fire", "Flying"), hp=500)
        b = battle([a], [d], rng=rng1())
        use_move(b, a, st("Soak", "Water"))
        self.assertEqual(d.types, ["Water"])
        self.assertTrue(use_move(b, a, st("Soak", "Water")).failed)
        use_move(b, a, st("Forest's Curse", "Grass"))
        self.assertEqual(d.types, ["Water", "Grass"])
        self.assertTrue(use_move(b, a, st("Forest's Curse", "Grass")).failed)
        use_move(b, a, st("Trick-or-Treat", "Ghost"))
        self.assertEqual(d.types, ["Water", "Grass", "Ghost"])

    def test_ability_moves(self):
        a, d = mk("A", ability="Intimidate"), mk("D", ability="Levitate", hp=500)
        b = battle([a], [d], rng=rng1())
        use_move(b, a, st("Simple Beam", "Normal"))
        self.assertEqual(d.ability, "simple")
        self.assertTrue(use_move(b, a, st("Simple Beam", "Normal")).failed)
        use_move(b, a, st("Worry Seed", "Grass"))
        self.assertEqual(d.ability, "insomnia")
        use_move(b, a, st("Entrainment", "Normal"))
        self.assertEqual(d.ability, "intimidate")
        a2, d2 = mk("A2", ability="Static"), mk("D2", ability="Levitate", hp=500)
        b = battle([a2], [d2], rng=rng1())
        use_move(b, a2, st("Skill Swap", "Psychic"))
        self.assertEqual((a2.ability, d2.ability), ("levitate", "static"))
        use_move(b, a2, st("Role Play", "Psychic"))
        self.assertEqual(a2.ability, "static")
        bad = mk("Mt", ability="Multitype", hp=500); b = battle([a2], [bad], rng=rng1())
        self.assertTrue(use_move(b, a2, st("Skill Swap", "Psychic")).failed)       # imutável

    def test_core_enforcer_swaps_boosts_psych_up_flux(self):
        a, d = mk("A", types=("Bug",)), mk("D", ability="Levitate", hp=500)
        b = battle([a], [d], rng=rng1())
        use_move(b, a, am("Core Enforcer", "Dragon", "Special", 100))
        self.assertNotIn("gastroacid", d.volatiles)
        d.moved_this_turn = True
        use_move(b, a, am("Core Enforcer", "Dragon", "Special", 100))
        self.assertIn("gastroacid", d.volatiles)
        self.assertIsNone(b.ability_of(d))
        a.boosts.update({"atk": 2, "def": 1}); d.boosts.update({"atk": -1, "def": 3, "spa": 1})
        use_move(b, a, st("Guard Swap", "Psychic"))
        self.assertEqual((a.boosts["def"], d.boosts["def"]), (3, 1))
        use_move(b, a, st("Power Swap", "Psychic"))
        self.assertEqual((a.boosts["atk"], d.boosts["atk"], a.boosts["spa"]), (-1, 2, 1))
        use_move(b, a, st("Psych Up", "Normal"))
        self.assertEqual(a.boosts, d.boosts)
        p1, p2 = mk("P1", ability="Plus"), mk("P2", ability="Minus")
        b = battle([p1, p2], [mk("F")], active=2, rng=rng1())
        use_move(b, p1, st("Magnetic Flux", "Steel", target="allySide"))
        self.assertEqual((p1.boosts["def"], p2.boosts["spd"]), (1, 1))
        use_move(b, p1, st("Gear Up", "Steel", target="allySide"))
        self.assertEqual((p1.boosts["atk"], p2.boosts["spa"]), (1, 1))


class TestTurnAbilities(unittest.TestCase):
    def test_analytic(self):
        an, foe = mk("An", ability="Analytic", types=("Bug",), spe=10), mk("F", spe=200, hp=900)
        b = battle([an], [foe], rng=rng1())
        b.turn_pending = {foe}
        self.assertEqual(b.run_event("base_power", attacker=an, defender=foe, move=am(), relay=100), 100)
        b.turn_pending = set()
        self.assertEqual(b.run_event("base_power", attacker=an, defender=foe, move=am(), relay=100), 130)
        b.turn_pending = {an}                                              # só ele mesmo pendente
        self.assertEqual(b.run_event("base_power", attacker=an, defender=foe, move=am(), relay=100), 130)

    def test_analytic_in_real_turn(self):
        an, foe = mk("An", ability="Analytic", types=("Bug",), spe=10, hp=500), mk("F", spe=200, hp=900, types=("Bug",))
        b = battle([an], [foe], rng=rng1())
        run_turn(b, [mv(an, am(bp=100)), mv(foe, st("Splash", target="self"))])
        boosted = 900 - foe.hp
        an2, foe2 = mk("An", ability="Analytic", types=("Bug",), spe=300, hp=500), mk("F", spe=200, hp=900, types=("Bug",))
        b = battle([an2], [foe2], rng=rng1())
        run_turn(b, [mv(an2, am(bp=100)), mv(foe2, st("Splash", target="self"))])
        self.assertGreater(boosted, 900 - foe2.hp)


if __name__ == "__main__":
    unittest.main()
