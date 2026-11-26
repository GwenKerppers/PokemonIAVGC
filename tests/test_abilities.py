import unittest

from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine.registry import ABILITIES


class TestWeatherTerrain(unittest.TestCase):
    def test_setters(self):
        for name, w in [("Drizzle", "raindance"), ("Drought", "sunnyday"),
                        ("Sand Stream", "sandstorm"), ("Snow Warning", "snow")]:
            b = battle([mk("S", ability=name)], [mk("O")])
            b.start()
            self.assertEqual(b.field_weather, w)
            self.assertEqual(b.weather_turns, 5)
        b = battle([mk("S", ability="Electric Surge")], [mk("O")])
        b.start()
        self.assertEqual(b.terrain, "electricterrain")

    def test_rain_lasts_five_turns_heals_four(self):
        dish = mk("D", ability="Rain Dish", hp=160)
        dish.hp = 100
        b = battle([mk("S", ability="Drizzle")], [dish])
        b.start()
        for _ in range(4):
            b.end_of_turn()
        self.assertEqual(dish.hp, 100 + 4 * 10)
        self.assertEqual(b.field_weather, "raindance")
        b.end_of_turn()
        self.assertEqual(b.field_weather, "")
        self.assertEqual(dish.hp, 140)

    def test_primal_blocks_and_ends(self):
        dl = mk("D", ability="Desolate Land")
        dz = mk("Z", ability="Drizzle")
        b = battle([dl], [dz])
        b.start()
        self.assertEqual(b.field_weather, "desolateland")
        self.assertIsNone(b.weather_turns)
        b.switch_out(dl)
        self.assertEqual(b.field_weather, "")

    def test_primal_stays_with_second_holder(self):
        a, c = mk("A", ability="Primordial Sea"), mk("C", ability="Primordial Sea")
        b = battle([a, c], [mk("O"), mk("O2")], active=2)
        b.start()
        b.switch_out(a)
        self.assertEqual(b.field_weather, "primordialsea")
        b.switch_out(c)
        self.assertEqual(b.field_weather, "")
        self.assertEqual(b.sides[0].active, [None, None])

    def test_cloud_nine(self):
        b = battle([mk("S", ability="Drought")], [mk("C", ability="Cloud Nine"),])
        sw = b.sides[1].active[0]
        b.start()
        self.assertEqual(b.field_weather, "sunnyday")
        self.assertEqual(b.weather(), "")

    def test_chlorophyll_and_orichalcum(self):
        c = mk("C", ability="Chlorophyll")
        b = battle([c], [mk("O", ability="Drought")])
        b.start()
        self.assertEqual(b.get_stat(c, "spe"), 200)
        o = mk("Ori", ability="Orichalcum Pulse")
        b2 = battle([o], [mk("X")])
        b2.start()
        self.assertEqual(b2.get_stat(o, "atk"), 133)

    def test_hadron_and_surge_surfer(self):
        h = mk("H", ability="Hadron Engine")
        s = mk("S", ability="Surge Surfer")
        b = battle([h], [s])
        b.start()
        self.assertEqual(b.get_stat(h, "spa"), 133)
        self.assertEqual(b.get_stat(s, "spe"), 200)

    def test_sandstorm_chip_and_immunities(self):
        rock, ground, normal = mk("R", types=("Rock",)), mk("G", types=("Ground",)), mk("N")
        coat = mk("C", ability="Overcoat")
        rush = mk("SR", ability="Sand Rush")
        mg = mk("MG", ability="Magic Guard")
        b = battle([mk("S", ability="Sand Stream"), rock, ground, normal],
                   [coat, rush, mg, mk("X")], active=4)
        # 4 ativos por lado só funciona com 4 no time
        b.start()
        b.end_of_turn()
        self.assertEqual(normal.hp, 200 - 12)           # 200//16
        for p in (rock, ground, coat, rush, mg):
            self.assertEqual(p.hp, 200)


class TestIntimidateFamily(unittest.TestCase):
    def setUp(self):
        self.intim = mk("I", ability="Intimidate")

    def _run(self, foe):
        b = battle([self.intim], [foe])
        b.start()
        return b

    def test_plain(self):
        foe = mk("F")
        self._run(foe)
        self.assertEqual(foe.boosts["atk"], -1)

    def test_blockers(self):
        for ab in ("Clear Body", "White Smoke", "Full Metal Body", "Hyper Cutter",
                   "Inner Focus", "Oblivious", "Own Tempo", "Scrappy"):
            foe = mk("F", ability=ab)
            self._run(foe)
            self.assertEqual(foe.boosts["atk"], 0, ab)

    def test_big_pecks_does_not_block_atk(self):
        foe = mk("F", ability="Big Pecks")
        self._run(foe)
        self.assertEqual(foe.boosts["atk"], -1)

    def test_guard_dog_contrary_simple(self):
        f = mk("F", ability="Guard Dog"); self._run(f); self.assertEqual(f.boosts["atk"], 1)
        f = mk("F", ability="Contrary"); self._run(f); self.assertEqual(f.boosts["atk"], 1)
        f = mk("F", ability="Simple"); self._run(f); self.assertEqual(f.boosts["atk"], -2)

    def test_defiant_competitive_rattled(self):
        f = mk("F", ability="Defiant"); self._run(f); self.assertEqual(f.boosts["atk"], 1)   # -1 +2
        f = mk("F", ability="Competitive"); self._run(f)
        self.assertEqual((f.boosts["atk"], f.boosts["spa"]), (-1, 2))
        f = mk("F", ability="Rattled"); self._run(f)
        self.assertEqual((f.boosts["atk"], f.boosts["spe"]), (-1, 1))

    def test_contrary_does_not_trigger_defiant_logic(self):
        # Contrary + Defiant não existe junto; garante que Defiant só reage a queda real
        f = mk("F", ability="Defiant")
        b = battle([mk("A")], [f])
        b.boost(f, {"atk": 1}, source=b.sides[0].active[0])
        self.assertEqual(f.boosts["atk"], 1)

    def test_mirror_armor(self):
        f = mk("F", ability="Mirror Armor")
        b = self._run(f)
        self.assertEqual(f.boosts["atk"], 0)
        self.assertEqual(self.intim.boosts["atk"], -1)

    def test_substitute_blocks(self):
        f = mk("F")
        f.volatiles["substitute"] = {}
        self._run(f)
        self.assertEqual(f.boosts["atk"], 0)

    def test_self_drop_not_blocked(self):
        cb = mk("C", ability="Clear Body")
        b = battle([mk("A")], [cb])
        b.boost(cb, {"atk": -2}, source=cb, effect="closecombat")
        self.assertEqual(cb.boosts["atk"], -2)

    def test_move_drop_and_mold_breaker(self):
        cb = mk("C", ability="Clear Body")
        mb = mk("M", ability="Mold Breaker")
        b = battle([mb], [cb])
        b.boost(cb, {"atk": -1}, source=mb, effect="growl", move=move("Growl", "Normal", "Status", 0))
        self.assertEqual(cb.boosts["atk"], -1)
        cb2 = mk("C2", ability="Clear Body")
        b2 = battle([mk("A")], [cb2])
        b2.boost(cb2, {"atk": -1}, source=b2.sides[0].active[0], effect="growl",
                 move=move("Growl", "Normal", "Status", 0))
        self.assertEqual(cb2.boosts["atk"], 0)

    def test_keen_eye_and_hyper_cutter_scope(self):
        k = mk("K", ability="Keen Eye")
        b = battle([mk("A")], [k])
        a = b.sides[0].active[0]
        b.boost(k, {"accuracy": -1, "atk": -1}, source=a)
        self.assertEqual((k.boosts["accuracy"], k.boosts["atk"]), (0, -1))

    def test_stat_cap(self):
        p = mk("P")
        b = battle([mk("A")], [p])
        b.boost(p, {"atk": 5}); b.boost(p, {"atk": 5})
        self.assertEqual(p.boosts["atk"], 6)


class TestAbsorbers(unittest.TestCase):
    def _hit(self, defender, mv, atk=None):
        atk = atk or mk("A")
        b = battle([atk], [defender])
        return b, b.run_event("try_hit", attacker=atk, defender=defender, move=mv)

    def test_volt_absorb(self):
        d = mk("D", ability="Volt Absorb", hp=200)
        d.hp = 100
        b, r = self._hit(d, move("Thunderbolt", "Electric", "Special", 90))
        self.assertIs(r, False)
        self.assertEqual(d.hp, 150)
        d.hp = 200
        _, r = self._hit(d, move("Thunderbolt", "Electric", "Special", 90))
        self.assertIs(r, False)                      # imune mesmo com HP cheio

    def test_other_types_pass(self):
        d = mk("D", ability="Volt Absorb")
        _, r = self._hit(d, move("Surf", "Water", "Special", 90))
        self.assertTrue(r)

    def test_stat_absorbers(self):
        cases = [("Lightning Rod", "Electric", "spa", 1), ("Storm Drain", "Water", "spa", 1),
                 ("Motor Drive", "Electric", "spe", 1), ("Sap Sipper", "Grass", "atk", 1),
                 ("Well-Baked Body", "Fire", "def", 2)]
        for ab, t, stat, n in cases:
            d = mk("D", ability=ab)
            _, r = self._hit(d, move("X", t, "Special", 80))
            self.assertIs(r, False, ab)
            self.assertEqual(d.boosts[stat], n, ab)

    def test_flash_fire(self):
        d = mk("D", ability="Flash Fire")
        b, r = self._hit(d, move("Flamethrower", "Fire", "Special", 90))
        self.assertIs(r, False)
        self.assertIn("flashfire", d.volatiles)
        self.assertEqual(b.get_stat(d, "spa", attacker=d, defender=b.sides[0].active[0],
                                    move=move("Ember", "Fire", "Special", 40)), 150)
        self.assertEqual(b.get_stat(d, "spa", attacker=d, defender=b.sides[0].active[0],
                                    move=move("Surf", "Water", "Special", 90)), 100)

    def test_mold_breaker_bypasses(self):
        d = mk("D", ability="Volt Absorb")
        atk = mk("M", ability="Mold Breaker")
        _, r = self._hit(d, move("Thunderbolt", "Electric", "Special", 90), atk)
        self.assertTrue(r)
        self.assertEqual(d.hp, 200)

    def test_soundproof_bulletproof(self):
        d = mk("D", ability="Soundproof")
        _, r = self._hit(d, move("Hyper Voice", "Normal", "Special", 90, flags={"sound": 1}))
        self.assertIs(r, False)
        d = mk("D", ability="Bulletproof")
        _, r = self._hit(d, move("Shadow Ball", "Ghost", "Special", 80, flags={"bullet": 1}))
        self.assertIs(r, False)

    def test_dazzling_blocks_priority_for_ally_too(self):
        daz, other = mk("Daz", ability="Dazzling"), mk("Oth")
        atk = mk("A")
        b = battle([atk], [daz, other], active=2)
        fake = move("Fake Out", "Normal", "Physical", 40, priority=3)
        self.assertIs(b.run_event("try_hit", attacker=atk, defender=other, move=fake), False)
        self.assertIs(b.run_event("try_hit", attacker=atk, defender=daz, move=fake), False)
        normal = move("Tackle", priority=0)
        self.assertTrue(b.run_event("try_hit", attacker=atk, defender=daz, move=normal))
        # o próprio aliado do portador, atacando, não é bloqueado
        self.assertTrue(b.run_event("try_hit", attacker=other, defender=daz, move=fake))

    def test_dry_skin(self):
        d = mk("D", ability="Dry Skin", hp=160)
        d.hp = 80
        b = battle([mk("S", ability="Drizzle")], [d])
        b.start()
        b.end_of_turn()
        self.assertEqual(d.hp, 100)                       # +1/8 na chuva
        b.field_weather = "sunnyday"
        b.end_of_turn()
        self.assertEqual(d.hp, 80)                        # -1/8 no sol
        chain_mod = b.run_event("base_power", attacker=b.sides[0].active[0], defender=d,
                                move=move("Ember", "Fire", "Special", 100), relay=100)
        self.assertEqual(chain_mod, 125)

    def test_levitate_core(self):
        d = mk("D", ability="Levitate")
        b = battle([mk("A")], [d])
        self.assertEqual(b.type_effectiveness("Ground", d), 0)


class TestContact(unittest.TestCase):
    CONTACT = {"contact": 1}

    def _hit(self, ability_name, rng=0, flags=None, damage=30, atk_ability="", mv=None, **kw):
        d = mk("D", ability=ability_name)
        a = mk("A", ability=atk_ability)
        b = battle([a], [d], rng=FixedRng(rng))
        mv = mv or move("Tackle", flags=flags if flags is not None else self.CONTACT)
        b.run_event("damaging_hit", attacker=a, defender=d, move=mv, damage=damage, **kw)
        return b, a, d

    def test_status_abilities(self):
        for ab, st in (("Static", "par"), ("Poison Point", "psn"), ("Flame Body", "brn")):
            _, a, _ = self._hit(ab)
            self.assertEqual(a.status, st, ab)
            _, a, _ = self._hit(ab, rng=99)
            self.assertIsNone(a.status, ab)
            _, a, _ = self._hit(ab, flags={})
            self.assertIsNone(a.status, ab)
            _, a, _ = self._hit(ab, atk_ability="Long Reach")
            self.assertIsNone(a.status, ab)

    def test_type_immunities_to_status(self):
        d = mk("D", ability="Static")
        a = mk("A", types=("Electric",))
        b = battle([a], [d])
        b.run_event("damaging_hit", attacker=a, defender=d, move=move(flags=self.CONTACT), damage=10)
        self.assertIsNone(a.status)

    def test_effect_spore(self):
        for r, st in ((0, "slp"), (11, "par"), (21, "psn"), (30, None)):
            _, a, _ = self._hit("Effect Spore", rng=r)
            self.assertEqual(a.status, st, r)
        d = mk("D", ability="Effect Spore")
        a = mk("A", types=("Grass",))
        b = battle([a], [d])
        b.run_event("damaging_hit", attacker=a, defender=d, move=move(flags=self.CONTACT), damage=10)
        self.assertIsNone(a.status)

    def test_rough_skin_and_magic_guard(self):
        _, a, _ = self._hit("Rough Skin")
        self.assertEqual(a.hp, 200 - 25)
        _, a, _ = self._hit("Iron Barbs", atk_ability="Magic Guard")
        self.assertEqual(a.hp, 200)

    def test_gooey_and_cotton_down(self):
        _, a, _ = self._hit("Gooey")
        self.assertEqual(a.boosts["spe"], -1)
        d = mk("D", ability="Cotton Down")
        a, c = mk("A"), mk("C")
        b = battle([a, c], [d], active=2)
        b.run_event("damaging_hit", attacker=a, defender=d, move=move(), damage=5)
        self.assertEqual((a.boosts["spe"], c.boosts["spe"], d.boosts["spe"]), (-1, -1, 0))

    def test_mummy(self):
        _, a, _ = self._hit("Mummy")
        self.assertEqual(a.ability, "mummy")
        _, a, _ = self._hit("Mummy", atk_ability="Comatose")
        self.assertEqual(a.ability, "comatose")

    def test_on_hit_boosts(self):
        _, _, d = self._hit("Stamina"); self.assertEqual(d.boosts["def"], 1)
        _, _, d = self._hit("Weak Armor", mv=move(cat="Physical"))
        self.assertEqual((d.boosts["def"], d.boosts["spe"]), (-1, 2))
        _, _, d = self._hit("Weak Armor", mv=move(cat="Special"))
        self.assertEqual((d.boosts["def"], d.boosts["spe"]), (0, 0))
        _, _, d = self._hit("Justified", mv=move(type_="Dark")); self.assertEqual(d.boosts["atk"], 1)
        _, _, d = self._hit("Justified", mv=move(type_="Fire")); self.assertEqual(d.boosts["atk"], 0)
        _, _, d = self._hit("Rattled", mv=move(type_="Ghost")); self.assertEqual(d.boosts["spe"], 1)
        _, _, d = self._hit("Steam Engine", mv=move(type_="Water")); self.assertEqual(d.boosts["spe"], 6)
        _, _, d = self._hit("Water Compaction", mv=move(type_="Water")); self.assertEqual(d.boosts["def"], 2)

    def test_anger_point_needs_crit(self):
        _, _, d = self._hit("Anger Point", crit=True); self.assertEqual(d.boosts["atk"], 6)
        _, _, d = self._hit("Anger Point"); self.assertEqual(d.boosts["atk"], 0)

    def test_berserk_threshold(self):
        d = mk("D", ability="Berserk", hp=200)
        a = mk("A")
        b = battle([a], [d])
        d.hp = 90                         # caiu de 140 para 90 -> cruzou 50%
        b.run_event("damaging_hit", attacker=a, defender=d, move=move(), damage=50)
        self.assertEqual(d.boosts["spa"], 1)
        d2 = mk("D2", ability="Berserk", hp=200)
        d2.hp = 60                        # já estava abaixo de 50%
        b.run_event("damaging_hit", attacker=a, defender=d2, move=move(), damage=20)
        self.assertEqual(d2.boosts["spa"], 0)

    def test_color_change_sand_spit(self):
        _, _, d = self._hit("Color Change", mv=move(type_="Fire"))
        self.assertEqual(d.types, ["Fire"])
        b, _, _ = self._hit("Sand Spit")
        self.assertEqual(b.field_weather, "sandstorm")
        b, _, _ = self._hit("Seed Sower")
        self.assertEqual(b.terrain, "grassyterrain")

    def test_aftermath_innards(self):
        d = mk("D", ability="Aftermath"); a = mk("A")
        b = battle([a], [d])
        d.hp = 0; d.fainted = True
        b.run_event("damaging_hit", attacker=a, defender=d, move=move(flags=self.CONTACT), damage=10)
        self.assertEqual(a.hp, 150)
        damp = mk("Damp", ability="Damp")
        d = mk("D2", ability="Aftermath"); a = mk("A2")
        b = battle([a, damp], [d], active=2)
        d.hp = 0; d.fainted = True
        b.run_event("damaging_hit", attacker=a, defender=d, move=move(flags=self.CONTACT), damage=10)
        self.assertEqual(a.hp, 200)
        d = mk("D3", ability="Innards Out"); a = mk("A3")
        b = battle([a], [d])
        d.hp = 0; d.fainted = True
        b.run_event("damaging_hit", attacker=a, defender=d, move=move(), damage=40, hp_before=35)
        self.assertEqual(a.hp, 165)


class TestPowerAndDamage(unittest.TestCase):
    def bp(self, ab, mv, bp, defender_ab="", **kw):
        a, d = mk("A", ability=ab), mk("D", ability=defender_ab)
        b = battle([a], [d])
        mv = b.prepare_move(a, mv)
        return b.run_event("base_power", attacker=a, defender=d, move=mv, relay=bp)

    def test_technician(self):
        self.assertEqual(self.bp("Technician", move("Bite", bp=60), 60), 90)
        self.assertEqual(self.bp("Technician", move("Surf", bp=61), 61), 61)

    def test_flag_boosters(self):
        self.assertEqual(self.bp("Iron Fist", move(flags={"punch": 1}), 100), 120)
        self.assertEqual(self.bp("Iron Fist", move(flags={}), 100), 100)
        self.assertEqual(self.bp("Strong Jaw", move(flags={"bite": 1}), 100), 150)
        self.assertEqual(self.bp("Tough Claws", move(flags={"contact": 1}), 100), 130)
        self.assertEqual(self.bp("Sharpness", move(flags={"slicing": 1}), 100), 150)
        self.assertEqual(self.bp("Mega Launcher", move(flags={"pulse": 1}), 100), 150)
        self.assertEqual(self.bp("Reckless", move(recoil=[1, 3]), 100), 120)

    def test_sheer_force(self):
        m = move("Flamethrower", "Fire", "Special", 90, secondary={"chance": 10, "status": "brn"})
        a = mk("A", ability="Sheer Force"); d = mk("D")
        b = battle([a], [d])
        pm = b.prepare_move(a, m)
        self.assertIsNone(pm.secondary)
        self.assertTrue(pm.has_sheer_force)
        self.assertIsNotNone(m.secondary)                    # o original não é alterado
        self.assertEqual(b.run_event("base_power", attacker=a, defender=d, move=pm, relay=100), 130)
        plain = b.prepare_move(a, move("Tackle"))
        self.assertEqual(b.run_event("base_power", attacker=a, defender=d, move=plain, relay=100), 100)

    def test_type_changers(self):
        for ab, t in (("Pixilate", "Fairy"), ("Aerilate", "Flying"),
                      ("Refrigerate", "Ice"), ("Galvanize", "Electric")):
            a, d = mk("A", ability=ab), mk("D")
            b = battle([a], [d])
            m = b.prepare_move(a, move("Hyper Voice", "Normal", "Special", 100))
            self.assertEqual(m.type, t, ab)
            self.assertEqual(b.run_event("base_power", attacker=a, defender=d, move=m, relay=100), 120)
            fire = b.prepare_move(a, move("Ember", "Fire", "Special", 100))
            self.assertEqual(fire.type, "Fire")
            self.assertEqual(b.run_event("base_power", attacker=a, defender=d, move=fire, relay=100), 100)
            jd = b.prepare_move(a, move("Judgment", "Normal", "Special", 100))
            self.assertEqual(jd.type, "Normal")

    def test_normalize_and_liquid_voice(self):
        a, d = mk("A", ability="Normalize"), mk("D")
        b = battle([a], [d])
        m = b.prepare_move(a, move("Ember", "Fire", "Special", 100))
        self.assertEqual(m.type, "Normal")
        self.assertEqual(b.run_event("base_power", attacker=a, defender=d, move=m, relay=100), 120)
        a = mk("L", ability="Liquid Voice"); b = battle([a], [d])
        m = b.prepare_move(a, move("Hyper Voice", "Normal", "Special", 90, flags={"sound": 1}))
        self.assertEqual(m.type, "Water")

    def test_attack_side_reducers(self):
        a = mk("A"); d = mk("TF", ability="Thick Fat")
        b = battle([a], [d])
        self.assertEqual(b.get_stat(a, "spa", attacker=a, defender=d, move=move("Ember", "Fire", "Special")), 50)
        self.assertEqual(b.get_stat(a, "spa", attacker=a, defender=d, move=move("Surf", "Water", "Special")), 100)
        wb = mk("WB", ability="Water Bubble")
        b = battle([wb], [mk("O")])
        self.assertEqual(b.get_stat(wb, "spa", attacker=wb, defender=b.sides[1].active[0],
                                    move=move("Surf", "Water", "Special")), 200)

    def test_final_damage_modifiers(self):
        def dmg(def_ab, mv, dmg=100, **kw):
            a, d = mk("A"), mk("D", ability=def_ab)
            b = battle([a], [d])
            return b.run_event("modify_damage", attacker=a, defender=d, move=mv, relay=dmg, **kw)
        self.assertEqual(dmg("Filter", move(), type_mod=1), 75)
        self.assertEqual(dmg("Filter", move(), type_mod=0), 100)
        self.assertEqual(dmg("Solid Rock", move(), type_mod=2), 75)
        self.assertEqual(dmg("Prism Armor", move(), type_mod=1), 75)
        self.assertEqual(dmg("Multiscale", move()), 50)
        self.assertEqual(dmg("Ice Scales", move(cat="Special")), 50)
        self.assertEqual(dmg("Ice Scales", move(cat="Physical")), 100)
        self.assertEqual(dmg("Punk Rock", move(flags={"sound": 1})), 50)
        self.assertEqual(dmg("Fluffy", move(flags={"contact": 1})), 50)
        self.assertEqual(dmg("Fluffy", move(type_="Fire", flags={"contact": 1})), 100)
        self.assertEqual(dmg("Fluffy", move(type_="Fire")), 200)

    def test_multiscale_only_full_hp(self):
        a, d = mk("A"), mk("D", ability="Multiscale")
        b = battle([a], [d])
        d.hp = 199
        self.assertEqual(b.run_event("modify_damage", attacker=a, defender=d, move=move(), relay=100), 100)

    def test_attacker_side_damage(self):
        def dmg(att_ab, **kw):
            a, d = mk("A", ability=att_ab), mk("D")
            b = battle([a], [d])
            return b.run_event("modify_damage", attacker=a, defender=d, move=move(), relay=100, **kw)
        self.assertEqual(dmg("Tinted Lens", type_mod=-1), 200)
        self.assertEqual(dmg("Tinted Lens", type_mod=0), 100)
        self.assertEqual(dmg("Neuroforce", type_mod=1), 125)
        self.assertEqual(dmg("Sniper", crit=True), 150)
        self.assertEqual(dmg("Sniper"), 100)

    def test_friend_guard(self):
        a, d, ally = mk("A"), mk("D"), mk("F", ability="Friend Guard")
        b = battle([a], [d, ally], active=2)
        self.assertEqual(b.run_event("modify_damage", attacker=a, defender=d, move=move(), relay=100), 75)
        self.assertEqual(b.run_event("modify_damage", attacker=a, defender=ally, move=move(), relay=100), 100)

    def test_mold_breaker_vs_filter(self):
        a, d = mk("A", ability="Mold Breaker"), mk("D", ability="Filter")
        b = battle([a], [d])
        self.assertEqual(b.run_event("modify_damage", attacker=a, defender=d, move=move(),
                                     relay=100, type_mod=1), 100)

    def test_misc_stat_abilities(self):
        def stat(ab, st, **setup):
            p = mk("P", ability=ab)
            b = battle([p], [mk("O")])
            for k, v in setup.items():
                setattr(p, k, v)
            return b.get_stat(p, st)
        self.assertEqual(stat("Guts", "atk", status="brn"), 150)
        self.assertEqual(stat("Guts", "atk"), 100)
        self.assertEqual(stat("Marvel Scale", "def", status="psn"), 150)
        self.assertEqual(stat("Fur Coat", "def"), 200)
        self.assertEqual(stat("Pure Power", "atk"), 200)
        self.assertEqual(stat("Hustle", "atk"), 150)
        self.assertEqual(stat("Defeatist", "atk", hp=100), 50)
        self.assertEqual(stat("Defeatist", "atk", hp=101), 100)
        self.assertEqual(stat("Slow Start", "spe", active_turns=4), 50)
        self.assertEqual(stat("Slow Start", "spe", active_turns=5), 100)

    def test_plus_minus(self):
        p, m = mk("P", ability="Plus"), mk("M", ability="Minus")
        b = battle([p, m], [mk("O")], active=2)
        self.assertEqual(b.get_stat(p, "spa"), 150)
        lone = mk("L", ability="Plus")
        b2 = battle([lone, mk("N")], [mk("O")], active=2)
        self.assertEqual(b2.get_stat(lone, "spa"), 100)

    def test_marvel_scale_vs_mold_breaker(self):
        d = mk("D", ability="Marvel Scale")
        d.status = "psn"
        a = mk("A", ability="Mold Breaker")
        b = battle([a], [d])
        self.assertEqual(b.get_stat(d, "def", attacker=a, defender=d, move=move()), 100)
        self.assertEqual(b.get_stat(d, "def"), 150)


class TestPriority(unittest.TestCase):
    def test_gale_wings_and_triage(self):
        a = mk("A", ability="Gale Wings"); d = mk("D")
        b = battle([a], [d])
        fly = move("Brave Bird", "Flying", bp=120)
        self.assertEqual(b.get_priority(a, fly), 1)
        a.hp = 199
        self.assertEqual(b.get_priority(a, fly), 0)
        t = mk("T", ability="Triage"); b = battle([t], [d])
        self.assertEqual(b.get_priority(t, move("Drain Punch", flags={"heal": 1})), 3)
        self.assertEqual(b.get_priority(t, move("Tackle")), 0)


class TestStatusImmunities(unittest.TestCase):
    def test_type_immunities(self):
        a = mk("A")
        for t, st in (("Fire", "brn"), ("Electric", "par"), ("Poison", "psn"),
                      ("Steel", "tox"), ("Ice", "frz")):
            d = mk("D", types=(t,))
            b = battle([a], [d])
            self.assertFalse(b.set_status(d, st), (t, st))
        d = mk("D", types=("Normal",))
        self.assertTrue(battle([a], [d]).set_status(d, "brn"))

    def test_corrosion(self):
        a = mk("A", ability="Corrosion"); d = mk("D", types=("Poison",))
        b = battle([a], [d])
        self.assertTrue(b.set_status(d, "psn", source=a))

    def test_terrain_and_sun(self):
        d = mk("D")
        b = battle([mk("A")], [d])
        b.terrain = "electricterrain"
        self.assertFalse(b.set_status(d, "slp"))
        self.assertTrue(b.set_status(d, "brn"))
        d2 = mk("D2"); b = battle([mk("A")], [d2]); b.terrain = "mistyterrain"
        self.assertFalse(b.set_status(d2, "par"))
        d3 = mk("D3"); b = battle([mk("A")], [d3]); b.field_weather = "sunnyday"
        self.assertFalse(b.set_status(d3, "frz"))

    def test_ability_blocks(self):
        cases = [("Immunity", "psn", True), ("Immunity", "tox", True), ("Immunity", "brn", False),
                 ("Limber", "par", True), ("Insomnia", "slp", True), ("Vital Spirit", "slp", True),
                 ("Water Veil", "brn", True), ("Magma Armor", "frz", True), ("Purifying Salt", "slp", True),
                 ("Comatose", "par", True), ("Water Bubble", "brn", True), ("Thermal Exchange", "brn", True)]
        for ab, st, blocked in cases:
            d = mk("D", ability=ab)
            b = battle([mk("A")], [d])
            self.assertEqual(not b.set_status(d, st), blocked, (ab, st))

    def test_leaf_guard_and_veils(self):
        d = mk("D", ability="Leaf Guard")
        b = battle([mk("A")], [d]); b.field_weather = "sunnyday"
        self.assertFalse(b.set_status(d, "par"))
        b.field_weather = "raindance"
        self.assertTrue(b.set_status(d, "par"))
        v, ally = mk("V", ability="Pastel Veil"), mk("Al")
        b = battle([mk("A")], [v, ally], active=2)
        self.assertFalse(b.set_status(ally, "psn"))
        self.assertFalse(b.set_status(v, "tox"))
        self.assertTrue(b.set_status(ally, "brn"))
        sv, ally = mk("S", ability="Sweet Veil"), mk("Al")
        b = battle([mk("A")], [sv, ally], active=2)
        self.assertFalse(b.set_status(ally, "slp"))

    def test_flower_veil(self):
        fv, grass = mk("F", ability="Flower Veil"), mk("G", types=("Grass",))
        a = mk("A")
        b = battle([a], [fv, grass], active=2)
        self.assertFalse(b.set_status(grass, "par"))
        self.assertTrue(b.set_status(fv, "par"))
        b.boost(grass, {"atk": -1}, source=a)
        self.assertEqual(grass.boosts["atk"], 0)

    def test_mold_breaker_vs_limber(self):
        a = mk("A", ability="Mold Breaker"); d = mk("D", ability="Limber")
        b = battle([a], [d])
        self.assertTrue(b.set_status(d, "par", source=a, move=move("Thunder Wave", "Electric", "Status", 0)))

    def test_own_tempo_inner_focus_volatiles(self):
        d = mk("D", ability="Own Tempo"); b = battle([mk("A")], [d])
        self.assertFalse(b.add_volatile(d, "confusion"))
        self.assertTrue(b.add_volatile(d, "taunt"))
        d = mk("D", ability="Inner Focus"); b = battle([mk("A")], [d])
        self.assertFalse(b.add_volatile(d, "flinch"))

    def test_switch_in_cures(self):
        d = mk("D", ability="Limber"); d.status = "par"
        b = battle([mk("A")], [d])
        b.start()
        self.assertIsNone(d.status)

    def test_safeguard_infiltrator(self):
        d = mk("D"); a = mk("A")
        b = battle([a], [d]); d.side.conditions["safeguard"] = {}
        self.assertFalse(b.set_status(d, "par", source=a))
        inf = mk("I", ability="Infiltrator")
        b2 = battle([inf], [d])
        self.assertTrue(b2.set_status(d, "par", source=inf))


class TestResidual(unittest.TestCase):
    def test_speed_boost_skips_first_turn(self):
        p = mk("P", ability="Speed Boost")
        b = battle([p], [mk("O")])
        b.end_of_turn()
        self.assertEqual(p.boosts["spe"], 0)
        b.end_of_turn()
        self.assertEqual(p.boosts["spe"], 1)

    def test_poison_heal_and_toxic(self):
        p = mk("P", ability="Poison Heal", hp=160); p.hp = 100; p.status = "tox"
        b = battle([p], [mk("O")])
        b.end_of_turn()
        self.assertEqual(p.hp, 120)                       # curou 1/8, não tomou dano
        n = mk("N", hp=160); n.status = "tox"
        b = battle([n], [mk("O")])
        b.end_of_turn(); self.assertEqual(n.hp, 150)      # 1/16
        b.end_of_turn(); self.assertEqual(n.hp, 130)      # 2/16
        b.end_of_turn(); self.assertEqual(n.hp, 100)      # 3/16

    def test_magic_guard_status(self):
        p = mk("P", ability="Magic Guard"); p.status = "psn"
        b = battle([p], [mk("O")])
        b.end_of_turn()
        self.assertEqual(p.hp, 200)

    def test_burn_and_heatproof(self):
        p = mk("P", hp=160); p.status = "brn"
        h = mk("H", ability="Heatproof", hp=160); h.status = "brn"
        b = battle([p], [h])
        b.end_of_turn()
        self.assertEqual(p.hp, 150)
        self.assertEqual(h.hp, 155)

    def test_shed_skin_hydration_healer(self):
        p = mk("P", ability="Shed Skin"); p.status = "par"
        b = battle([p], [mk("O")], rng=FixedRng(0)); b.end_of_turn()
        self.assertIsNone(p.status)
        p = mk("P", ability="Shed Skin"); p.status = "par"
        b = battle([p], [mk("O")], rng=FixedRng(99)); b.end_of_turn()
        self.assertEqual(p.status, "par")
        h = mk("H", ability="Hydration"); h.status = "brn"
        b = battle([h], [mk("O")]); b.field_weather = "raindance"; b.weather_turns = 5
        b.end_of_turn()
        self.assertIsNone(h.status)
        he, al = mk("He", ability="Healer"), mk("Al"); al.status = "slp"
        b = battle([he, al], [mk("O")], active=2); b.end_of_turn()
        self.assertIsNone(al.status)

    def test_moody_and_bad_dreams(self):
        p = mk("P", ability="Moody")
        b = battle([p], [mk("O")])
        b.end_of_turn()
        self.assertEqual(p.boosts["atk"], 2)               # RNG fixo escolhe o primeiro
        self.assertEqual(p.boosts["def"], -1)
        bd = mk("B", ability="Bad Dreams"); foe = mk("F", hp=160); foe.status = "slp"
        b = battle([bd], [foe]); b.end_of_turn()
        self.assertEqual(foe.hp, 140)

    def test_solar_power_and_ice_body(self):
        sp = mk("SP", ability="Solar Power", hp=160)
        b = battle([sp], [mk("O", ability="Drought")]); b.start()
        self.assertEqual(b.get_stat(sp, "spa"), 150)
        b.end_of_turn()
        self.assertEqual(sp.hp, 140)
        ib = mk("IB", ability="Ice Body", hp=160); ib.hp = 100
        b = battle([ib], [mk("O", ability="Snow Warning")]); b.start(); b.end_of_turn()
        self.assertEqual(ib.hp, 110)

    def test_faint_by_residual(self):
        p = mk("P", hp=20); p.hp = 1; p.status = "brn"
        b = battle([p], [mk("O")])
        b.end_of_turn()
        self.assertTrue(p.fainted)
        self.assertEqual(p.hp, 0)


class TestMisc(unittest.TestCase):
    def test_download(self):
        d = mk("D", ability="Download")
        low_def = mk("F", **{"def": 50}, spd=100)
        b = battle([d], [low_def]); b.start()
        self.assertEqual((d.boosts["atk"], d.boosts["spa"]), (1, 0))
        high_def = mk("F2", **{"def": 100}, spd=50)
        b = battle([mk("D2", ability="Download")], [high_def]); b.start()
        self.assertEqual(b.sides[0].active[0].boosts["spa"], 1)

    def test_intrepid_sword_once(self):
        s = mk("S", ability="Intrepid Sword")
        b = battle([s, mk("B")], [mk("O")])
        b.start()
        self.assertEqual(s.boosts["atk"], 1)
        b.switch_out(s)
        b.run_event("switch_in", subject=s, only=s)
        self.assertEqual(s.boosts["atk"], 0)               # boosts zeraram; não ganha de novo

    def test_neutralizing_gas(self):
        lev = mk("L", ability="Levitate")
        ng = mk("N", ability="Neutralizing Gas")
        b = battle([lev], [ng])
        self.assertEqual(b.type_effectiveness("Ground", lev), 1)
        # ao sair, Intimidate de aliado volta a disparar
        intim = mk("I", ability="Intimidate"); foe = mk("F")
        ng2 = mk("N2", ability="Neutralizing Gas")
        b = battle([intim, mk("Z")], [foe, ng2], active=2)
        b.start()
        self.assertEqual(foe.boosts["atk"], 0)             # Intimidate foi anulado
        b.switch_out(ng2)
        self.assertEqual(foe.boosts["atk"], -1)            # voltou a valer ao sair

    def test_pending_is_declared(self):
        self.assertTrue(ABILITIES["teraformzero"].pending)
        self.assertFalse(ABILITIES["comatose"].pending)
        self.assertFalse(ABILITIES["pressure"].pending)


if __name__ == "__main__":
    unittest.main()
