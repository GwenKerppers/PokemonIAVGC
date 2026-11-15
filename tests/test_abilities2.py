import unittest

from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine.move import Move


class TestAllySupport(unittest.TestCase):
    def bp(self, holder_ab, mv, who="ally"):
        holder, other, foe = mk("H", ability=holder_ab), mk("Al"), mk("F")
        b = battle([holder, other], [foe], active=2)
        attacker = other if who == "ally" else holder
        return b.run_event("base_power", attacker=attacker, defender=foe, move=mv, relay=100)

    def test_battery_power_spot_steely_spirit(self):
        sp = move("X", cat="Special"); ph = move("Y", cat="Physical")
        self.assertEqual(self.bp("Battery", sp), 130)
        self.assertEqual(self.bp("Battery", ph), 100)
        self.assertEqual(self.bp("Battery", sp, who="self"), 100)          # não afeta o próprio
        self.assertEqual(self.bp("Power Spot", ph), 130)
        self.assertEqual(self.bp("Power Spot", ph, who="self"), 100)
        steel = move("Z", type_="Steel")
        self.assertEqual(self.bp("Steely Spirit", steel), 150)
        self.assertEqual(self.bp("Steely Spirit", steel, who="self"), 150)  # afeta o próprio
        self.assertEqual(self.bp("Steely Spirit", ph), 100)

    def test_hospitality_costar_curious(self):
        h, ally = mk("H", ability="Hospitality"), mk("Al"); ally.hp = 100
        b = battle([h, ally], [mk("F")], active=2); b.start()
        self.assertEqual(ally.hp, 150)
        c, ally = mk("C", ability="Costar"), mk("Al")
        ally.boosts["atk"] = 2; ally.volatiles["focusenergy"] = {}
        b = battle([ally, c], [mk("F")], active=2)
        b.run_event("switch_in", subject=c, only=c)
        self.assertEqual(c.boosts["atk"], 2)
        self.assertIn("focusenergy", c.volatiles)
        m, ally = mk("M", ability="Curious Medicine"), mk("Al")
        ally.boosts["spa"] = 3
        b = battle([m, ally], [mk("F")], active=2); b.start()
        self.assertEqual(ally.boosts["spa"], 0)

    def test_supersweet_syrup_once(self):
        s = mk("S", ability="Supersweet Syrup"); foe = mk("F")
        b = battle([s, mk("B")], [foe]); b.start()
        self.assertEqual(foe.boosts["evasion"], -1)
        b.run_event("switch_in", subject=s, only=s)
        self.assertEqual(foe.boosts["evasion"], -1)

    def test_aroma_veil_and_telepathy_good_as_gold(self):
        av, ally = mk("AV", ability="Aroma Veil"), mk("Al")
        b = battle([mk("A")], [av, ally], active=2)
        a = b.sides[0].active[0]
        mv = move("Taunt", cat="Status")
        self.assertFalse(b.add_volatile(ally, "taunt", source=a, move=mv))
        self.assertFalse(b.add_volatile(av, "torment", source=a, move=mv))
        self.assertTrue(b.add_volatile(ally, "confusion", source=a, move=mv))
        tele, ally = mk("T", ability="Telepathy"), mk("Al")
        b = battle([mk("A")], [tele, ally], active=2)
        dmg = move("Earthquake", "Ground", "Physical", 100)
        self.assertIs(b.run_event("try_hit", attacker=ally, defender=tele, move=dmg), False)
        self.assertTrue(b.run_event("try_hit", attacker=b.sides[0].active[0], defender=tele, move=dmg))
        gg = mk("G", ability="Good as Gold")
        b = battle([mk("A")], [gg])
        st = move("Toxic", cat="Status")
        self.assertIs(b.run_event("try_hit", attacker=b.sides[0].active[0], defender=gg, move=st), False)
        self.assertTrue(b.run_event("try_hit", attacker=b.sides[0].active[0], defender=gg, move=move()))

    def test_info_abilities_do_not_crash(self):
        for ab in ("Anticipation", "Forewarn", "Frisk", "Honey Gather", "Run Away"):
            foe = mk("F", item="Leftovers"); foe.moves = [move("Tackle", bp=40)]
            b = battle([mk("I", ability=ab)], [foe]); b.start()


class TestCritTrapMisc(unittest.TestCase):
    def test_crit_block_and_mold_breaker(self):
        a, d = mk("A"), mk("D", ability="Battle Armor")
        b = battle([a], [d])
        self.assertFalse(b.can_crit(move(), a, d))
        mb = mk("M", ability="Mold Breaker"); b = battle([mb], [d])
        self.assertTrue(b.can_crit(move(), mb, d))

    def test_crit_ratio(self):
        a, d = mk("A", ability="Super Luck"), mk("D")
        b = battle([a], [d])
        self.assertEqual(b.get_crit_ratio(move(crit_ratio=1), a, d), 2)
        m, d2 = mk("M", ability="Merciless"), mk("D2")
        b = battle([m], [d2])
        self.assertEqual(b.get_crit_ratio(move(), m, d2), 1)
        d2.status = "psn"
        self.assertEqual(b.get_crit_ratio(move(), m, d2), 5)

    def test_adaptability_stab(self):
        a = mk("A", types=("Fire",), ability="Adaptability"); b = battle([a], [mk("D")])
        self.assertEqual(b.get_stab(a, move(type_="Fire")), 2)
        self.assertEqual(b.get_stab(a, move(type_="Water")), 1.0)
        n = mk("N", types=("Fire",)); b = battle([n], [mk("D")])
        self.assertEqual(b.get_stab(n, move(type_="Fire")), 1.5)

    def test_serene_grace_and_deepcopy(self):
        sec = {"chance": 10, "status": "par"}
        orig = move("Thunderbolt", "Electric", "Special", 90, secondary=sec)
        a = mk("A", ability="Serene Grace"); b = battle([a], [mk("D")])
        pm = b.prepare_move(a, orig)
        self.assertEqual(pm.secondary["chance"], 20)
        self.assertEqual(orig.secondary["chance"], 10)           # original intacto

    def test_stench(self):
        a = mk("A", ability="Stench"); b = battle([a], [mk("D")])
        pm = b.prepare_move(a, move("Tackle"))
        self.assertEqual(pm.secondaries, [{"chance": 10, "volatileStatus": "flinch"}])
        pm = b.prepare_move(a, move("Swords Dance", cat="Status", bp=0))
        self.assertFalse(pm.get_secondaries())
        bite = move("Bite", secondary={"chance": 30, "volatileStatus": "flinch"})
        self.assertEqual(b.prepare_move(a, bite).get_secondaries(), [{"chance": 30, "volatileStatus": "flinch"}])

    def test_shield_dust(self):
        a, d = mk("A"), mk("D", ability="Shield Dust"); b = battle([a], [d])
        secs = [{"chance": 10, "status": "brn"}, {"self": {"boosts": {"atk": 1}}, "chance": 100}]
        out = b.run_event("modify_secondaries", attacker=a, defender=d, move=move(), relay=secs)
        self.assertEqual(out, [secs[1]])

    def test_trap_abilities(self):
        at, g, fly = mk("AT", ability="Arena Trap"), mk("G"), mk("F", types=("Flying",))
        self.assertFalse(battle([at], [g]).can_switch(g))
        self.assertTrue(battle([at], [fly]).can_switch(fly))
        gh = mk("Gh", types=("Ghost",))
        self.assertTrue(battle([at], [gh]).can_switch(gh))
        st = mk("ST", ability="Shadow Tag"); other = mk("O")
        self.assertFalse(battle([st], [other]).can_switch(other))
        st2 = mk("ST2", ability="Shadow Tag")
        self.assertTrue(battle([st], [st2]).can_switch(st2))
        mp, steel = mk("MP", ability="Magnet Pull"), mk("S", types=("Steel",))
        self.assertFalse(battle([mp], [steel]).can_switch(steel))
        self.assertTrue(battle([mp], [mk("N")]).can_switch(g))
        # o próprio portador pode trocar; aliado do portador também
        self.assertTrue(battle([at], [g]).can_switch(at))

    def test_trap_mold_breaker_not_relevant_and_gas(self):
        at, g, ng = mk("AT", ability="Arena Trap"), mk("G"), mk("NG", ability="Neutralizing Gas")
        b = battle([at, ng], [g], active=2)
        self.assertTrue(b.can_switch(g))                    # Neutralizing Gas anula Arena Trap

    def test_suction_cups_guard_dog(self):
        b = battle([mk("A")], [mk("S", ability="Suction Cups")])
        self.assertFalse(b.can_drag_out(b.sides[1].active[0]))
        b = battle([mk("A")], [mk("G", ability="Guard Dog")])
        self.assertFalse(b.can_drag_out(b.sides[1].active[0]))
        b = battle([mk("A")], [mk("N")])
        self.assertTrue(b.can_drag_out(b.sides[1].active[0]))

    def test_weight(self):
        h, l = mk("H", ability="Heavy Metal"), mk("L", ability="Light Metal")
        b = battle([h], [l])
        self.assertEqual(b.get_weight(h), 200)
        self.assertEqual(b.get_weight(l), 50)
        l.weight = 1
        self.assertEqual(b.get_weight(l), 1)

    def test_sturdy(self):
        d = mk("D", ability="Sturdy", hp=100)
        b = battle([mk("A")], [d])
        self.assertEqual(b.damage(d, 250, effect_type="move"), 99)
        self.assertEqual(d.hp, 1)
        self.assertFalse(d.fainted)
        b.damage(d, 50, effect_type="move")                # já não está com HP cheio
        self.assertTrue(d.fainted)
        d2 = mk("D2", ability="Sturdy", hp=100)
        b = battle([mk("A")], [d2]); b.damage(d2, 250, effect_type="weather")
        self.assertTrue(d2.fainted)                        # só vale contra golpes
        d3 = mk("D3", ability="Sturdy"); a = mk("A")
        b = battle([a], [d3])
        self.assertIs(b.run_event("try_hit", attacker=a, defender=d3, move=move("Fissure", "Ground", ohko=True)), False)

    def test_tangled_feet_and_stakeout(self):
        d = mk("D", ability="Tangled Feet"); a = mk("A")
        b = battle([a], [d])
        self.assertEqual(b.get_accuracy(move("Thunder", accuracy=100), a, d), 100)
        d.volatiles["confusion"] = {}
        self.assertEqual(b.get_accuracy(move("Thunder", accuracy=100), a, d), 50)
        s, foe = mk("S", ability="Stakeout"), mk("F")
        b = battle([s], [foe])
        self.assertEqual(b.get_stat(s, "atk", attacker=s, defender=foe, move=move()), 200)   # recém-entrou
        foe.active_turns = 1
        self.assertEqual(b.get_stat(s, "atk", attacker=s, defender=foe, move=move()), 100)

    def test_pinch_abilities_and_type_boosts(self):
        def stat(ab, t, hp):
            p = mk("P", ability=ab, hp=300); p.hp = hp
            b = battle([p], [mk("O")])
            return b.get_stat(p, "atk", attacker=p, defender=b.sides[1].active[0], move=move(type_=t))
        self.assertEqual(stat("Blaze", "Fire", 100), 150)
        self.assertEqual(stat("Blaze", "Fire", 101), 100)
        self.assertEqual(stat("Blaze", "Water", 50), 100)
        self.assertEqual(stat("Torrent", "Water", 100), 150)
        self.assertEqual(stat("Overgrow", "Grass", 100), 150)
        self.assertEqual(stat("Swarm", "Bug", 100), 150)
        self.assertEqual(stat("Dragon's Maw", "Dragon", 300), 150)
        self.assertEqual(stat("Rocky Payload", "Rock", 300), 150)
        self.assertEqual(stat("Transistor", "Electric", 300), 130)
        self.assertEqual(stat("Transistor", "Fire", 300), 100)

    def test_eye_abilities(self):
        for ab in ("Illuminate", "Mind's Eye", "Keen Eye"):
            k = mk("K", ability=ab); a = mk("A")
            b = battle([a], [k])
            b.boost(k, {"accuracy": -1}, source=a)
            self.assertEqual(k.boosts["accuracy"], 0, ab)
            d = mk("D"); d.boosts["evasion"] = 6
            b2 = battle([k], [d])
            self.assertEqual(b2.get_accuracy(move("T", accuracy=90), k, d), 90, ab)


class TestMoveHooks(unittest.TestCase):
    def test_rock_head(self):
        p = mk("P", ability="Rock Head", hp=100)
        b = battle([p], [mk("O")])
        self.assertEqual(b.damage(p, 25, effect="recoil", effect_type="other"), 0)
        self.assertEqual(p.hp, 100)
        self.assertEqual(b.damage(p, 25, effect="struggle", effect_type="other"), 25)

    def test_skill_link(self):
        a = mk("A", ability="Skill Link"); b = battle([a], [mk("D")])
        pm = b.prepare_move(a, move("Bullet Seed", multihit=[2, 5]))
        self.assertEqual(pm.multihit, 5)
        pm = b.prepare_move(a, move("Triple Axel", multihit=3))
        self.assertEqual(pm.multihit, 3)

    def test_protean_once_per_entry(self):
        p = mk("P", types=("Normal",), ability="Protean"); b = battle([p], [mk("D")])
        b.run_event("prepare_hit", subject=p, attacker=p, move=move("Ember", "Fire"))
        self.assertEqual(p.types, ["Fire"])
        b.run_event("prepare_hit", subject=p, attacker=p, move=move("Surf", "Water"))
        self.assertEqual(p.types, ["Fire"])                  # só uma vez
        b.run_event("switch_in", subject=p, only=p)
        b.run_event("prepare_hit", subject=p, attacker=p, move=move("Surf", "Water"))
        self.assertEqual(p.types, ["Water"])
        l = mk("L", types=("Normal",), ability="Libero"); b = battle([l], [mk("D")])
        b.run_event("prepare_hit", subject=l, attacker=l, move=move("Ember", "Fire"))
        self.assertEqual(l.types, ["Fire"])


class TestKosAndCopies(unittest.TestCase):
    def test_moxie_and_neighs(self):
        for ab, stat in (("Moxie", "atk"), ("Chilling Neigh", "atk"), ("Grim Neigh", "spa"),
                         ("As One (Glastrier)", "atk"), ("As One (Spectrier)", "spa")):
            a, v = mk("A", ability=ab), mk("V", hp=10)
            b = battle([a], [v])
            b.damage(v, 50, source=a, effect_type="move")
            self.assertTrue(v.fainted)
            self.assertEqual(a.boosts[stat], 1, ab)
        a, v = mk("A", ability="Moxie"), mk("V", hp=10)       # só vale para golpes
        b = battle([a], [v]); b.damage(v, 50, source=a, effect_type="weather")
        self.assertEqual(a.boosts["atk"], 0)

    def test_soul_heart(self):
        sh = mk("SH", ability="Soul-Heart"); v = mk("V", hp=10)
        b = battle([sh], [v]); b.damage(v, 50, effect_type="weather")
        self.assertEqual(sh.boosts["spa"], 1)

    def test_natural_cure_and_regenerator(self):
        nc = mk("NC", ability="Natural Cure"); nc.status = "par"
        b = battle([nc, mk("B")], [mk("O")])
        b.switch_out(nc, replacement=b.sides[0].team[1])
        self.assertIsNone(nc.status)
        rg = mk("RG", ability="Regenerator", hp=150); rg.hp = 30
        b = battle([rg, mk("B")], [mk("O")])
        b.switch_out(rg, replacement=b.sides[0].team[1])
        self.assertEqual(rg.hp, 80)
        # não dispara ao desmaiar
        nc2 = mk("NC2", ability="Natural Cure", hp=10); nc2.status = "par"
        b = battle([nc2], [mk("O")]); b.damage(nc2, 50)
        self.assertEqual(nc2.status, "par")

    def test_trace(self):
        t, foe = mk("T", ability="Trace"), mk("F", ability="Intimidate")
        b = battle([t], [foe]); b.start()
        self.assertEqual(t.ability, "intimidate")
        self.assertEqual(foe.boosts["atk"], -1)            # Intimidate copiado já disparou
        t2, foe2 = mk("T2", ability="Trace"), mk("F2", ability="Multitype")
        b = battle([t2], [foe2]); b.start()
        self.assertEqual(t2.ability, "trace")               # não copia proibidas

    def test_receiver(self):
        r, ally, foe = mk("R", ability="Receiver"), mk("Al", ability="Intimidate", hp=10), mk("F")
        b = battle([r, ally], [foe], active=2)
        b.damage(ally, 99, effect_type="weather")
        self.assertEqual(r.ability, "intimidate")
        self.assertEqual(foe.boosts["atk"], -1)

    def test_synchronize(self):
        sy, atk = mk("S", ability="Synchronize"), mk("A")
        b = battle([atk], [sy])
        b.set_status(sy, "brn", source=atk)
        self.assertEqual(atk.status, "brn")
        sy2, atk2 = mk("S2", ability="Synchronize"), mk("A2")
        b = battle([atk2], [sy2]); b.set_status(sy2, "slp", source=atk2)
        self.assertIsNone(atk2.status)                       # sono não é repassado
        a3, s3 = mk("A3", ability="Synchronize"), mk("S3", ability="Synchronize")
        b = battle([a3], [s3]); b.set_status(s3, "par", source=a3)
        self.assertEqual((a3.status, s3.status), ("par", "par"))    # sem laço infinito

    def test_liquid_ooze(self):
        lo, drainer = mk("LO", ability="Liquid Ooze"), mk("D", hp=100); drainer.hp = 50
        b = battle([drainer], [lo])
        b.heal(drainer, 30, source=lo, effect="drain")
        self.assertEqual(drainer.hp, 20)
        drainer.hp = 100
        b.heal(drainer, 30, source=lo, effect="drain")
        self.assertEqual(drainer.hp, 70)                     # funciona mesmo com HP cheio
        b.heal(drainer, 10, source=None, effect="leftovers")
        self.assertEqual(drainer.hp, 80)

    def test_touch_and_chain(self):
        a, d = mk("A", ability="Poison Touch"), mk("D")
        b = battle([a], [d], rng=FixedRng(0))
        b.run_event("damaging_hit", attacker=a, defender=d, move=move(flags={"contact": 1}), damage=5)
        self.assertEqual(d.status, "psn")
        a, d = mk("A", ability="Poison Touch"), mk("D")
        b = battle([a], [d], rng=FixedRng(0))
        b.run_event("damaging_hit", attacker=a, defender=d, move=move(flags={}), damage=5)
        self.assertIsNone(d.status)
        a, d = mk("A", ability="Toxic Chain"), mk("D")
        b = battle([a], [d], rng=FixedRng(0))
        b.run_event("damaging_hit", attacker=a, defender=d, move=move(flags={}), damage=5)
        self.assertEqual(d.status, "tox")

    def test_poison_puppeteer(self):
        pp = mk("Pecharunt", ability="Poison Puppeteer"); foe = mk("F")
        b = battle([pp], [foe])
        b.set_status(foe, "psn", source=pp, move=move("Malignant Chain", "Poison", "Special", 100))
        self.assertIn("confusion", foe.volatiles)
        pp2 = mk("Other", ability="Poison Puppeteer"); f2 = mk("F2")
        b = battle([pp2], [f2]); b.set_status(f2, "psn", source=pp2, move=move())
        self.assertNotIn("confusion", f2.volatiles)

    def test_cute_charm(self):
        d, a = mk("D", ability="Cute Charm"), mk("A")
        d.gender, a.gender = "F", "M"
        b = battle([a], [d], rng=FixedRng(0))
        b.run_event("damaging_hit", attacker=a, defender=d, move=move(flags={"contact": 1}), damage=5)
        self.assertIn("attract", a.volatiles)
        d, a = mk("D", ability="Cute Charm"), mk("A")
        d.gender, a.gender = "F", "F"
        b = battle([a], [d], rng=FixedRng(0))
        b.run_event("damaging_hit", attacker=a, defender=d, move=move(flags={"contact": 1}), damage=5)
        self.assertNotIn("attract", a.volatiles)

    def test_charge_and_toxic_debris(self):
        d, a = mk("D", ability="Electromorphosis"), mk("A")
        b = battle([a], [d])
        b.run_event("damaging_hit", attacker=a, defender=d, move=move(), damage=5)
        self.assertIn("charge", d.volatiles)
        d, a = mk("D", ability="Wind Power"), mk("A")
        b = battle([a], [d])
        b.run_event("damaging_hit", attacker=a, defender=d, move=move(flags={}), damage=5)
        self.assertNotIn("charge", d.volatiles)
        b.run_event("damaging_hit", attacker=a, defender=d, move=move(flags={"wind": 1}), damage=5)
        self.assertIn("charge", d.volatiles)
        d, a = mk("D", ability="Toxic Debris"), mk("A")
        b = battle([a], [d])
        for _ in range(3):
            b.run_event("damaging_hit", attacker=a, defender=d, move=move(cat="Physical"), damage=5)
        self.assertEqual(a.side.conditions["toxicspikes"]["layers"], 2)


class TestRuinParadox(unittest.TestCase):
    def test_ruin_affects_others_only(self):
        for ab, stat in (("Tablets of Ruin", "atk"), ("Sword of Ruin", "def"),
                         ("Vessel of Ruin", "spa"), ("Beads of Ruin", "spd")):
            h, o = mk("H", ability=ab), mk("O")
            b = battle([h], [o])
            self.assertEqual(b.get_stat(o, stat), 75, ab)
            self.assertEqual(b.get_stat(h, stat), 100, ab)

    def test_ruin_does_not_stack(self):
        a, c, o = mk("A", ability="Sword of Ruin"), mk("C", ability="Sword of Ruin"), mk("O")
        b = battle([a, c], [o], active=2)
        self.assertEqual(b.get_stat(o, "def"), 75)
        self.assertEqual(b.get_stat(a, "def"), 100)

    def test_protosynthesis_locks_highest_stat(self):
        p = mk("P", ability="Protosynthesis", atk=120, spa=100)
        b = battle([p], [mk("D", ability="Drought")]); b.start()
        self.assertEqual(p.ability_state["paradox"], "atk")
        self.assertEqual(b.get_stat(p, "atk"), 156)           # 120 * 1.3
        self.assertEqual(b.get_stat(p, "spa"), 100)
        p.boosts["spa"] = 6                                    # não troca depois de travado
        self.assertEqual(p.ability_state["paradox"], "atk")
        b.clear_weather()
        self.assertEqual(b.get_stat(p, "atk"), 120)

    def test_protosynthesis_speed_and_quark_drive(self):
        p = mk("P", ability="Protosynthesis", spe=200, atk=100)
        b = battle([p], [mk("D", ability="Drought")]); b.start()
        self.assertEqual(b.get_stat(p, "spe"), 300)
        q = mk("Q", ability="Quark Drive", spa=150)
        b = battle([q], [mk("E", ability="Electric Surge")]); b.start()
        self.assertEqual(b.get_stat(q, "spa"), 195)
        self.assertEqual(b.get_stat(q, "atk"), 100)

    def test_protosynthesis_activates_when_weather_arrives_later(self):
        p = mk("P", ability="Protosynthesis")
        b = battle([p], [mk("O")]); b.start()
        self.assertNotIn("paradox", p.ability_state)
        b.set_weather("sunnyday")
        self.assertIn("paradox", p.ability_state)

    def test_supreme_overlord(self):
        s = mk("S", ability="Supreme Overlord")
        dead1, dead2 = mk("D1"), mk("D2"); dead1.fainted = dead2.fainted = True
        b = battle([s, dead1, dead2], [mk("O")]); b.start()
        self.assertEqual(s.ability_state["fallen"], 2)
        self.assertEqual(b.run_event("base_power", attacker=s, defender=b.sides[1].active[0],
                                     move=move(), relay=100), 120)     # 4915/4096


if __name__ == "__main__":
    unittest.main()
