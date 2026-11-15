import unittest

from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine.damage import calc_damage
from vgc_ai.engine.executor import resolve_targets, use_move
from vgc_ai.engine.move import Move


def atk_move(name="Hit", type_="Normal", cat="Physical", bp=100, **kw):
    return move(name, type_, cat, bp, accuracy=kw.pop("accuracy", True), **kw)


class TestDamageFormula(unittest.TestCase):
    """Valores calculados à mão seguindo a ordem de passos do jogo (nível 50, stats 100)."""

    def setUp(self):
        self.a, self.d = mk("A", types=("Water",)), mk("D", types=("Fire",))
        self.b = battle([self.a], [self.d], rng=FixedRng(0))        # rolagem máxima (100%)

    def dmg(self, mv, **kw):
        return calc_damage(self.b, self.a, self.d, mv, **kw)[0]

    def test_base_no_modifiers(self):
        # floor(floor(22*100*100/100)/50)+2 = 46; Normal sem STAB e sem fraqueza
        self.assertEqual(self.dmg(atk_move()), 46)

    def test_random_roll_min(self):
        self.b.rng = FixedRng(15)                                    # 85%
        self.assertEqual(self.dmg(atk_move()), 39)                   # 46*85//100

    def test_stab_and_effectiveness(self):
        self.assertEqual(self.dmg(atk_move(type_="Water")), 69 * 2)  # STAB 1.5 = 69; Água x Fogo = x2
        self.assertEqual(self.dmg(atk_move(type_="Grass")), 46 // 2) # Grama x Fogo = x0.5

    def test_crit_burn_spread(self):
        self.assertEqual(self.dmg(atk_move(), crit=True), 69)        # 46 * 1.5
        self.a.status = "brn"
        self.assertEqual(self.dmg(atk_move()), 23)                   # queimadura x0.5
        self.assertEqual(self.dmg(atk_move("Facade")), 90)           # Facade: poder dobrado e sem a queda da queimadura
        self.a.status = None
        self.assertEqual(self.dmg(atk_move(), spread=True), 34)      # 46 * 0.75 = 34.5 -> 34

    def test_special_uses_spa_spd(self):
        self.d.stats["spd"] = 200
        self.assertEqual(self.dmg(atk_move(cat="Special")), (22 * 100 * 100 // 200) // 50 + 2)

    def test_weather(self):
        self.d.types = ["Normal"]
        self.b.field_weather = "sunnyday"
        self.assertEqual(self.dmg(atk_move(type_="Fire")), 69)       # x1.5
        self.assertEqual(self.dmg(atk_move(type_="Water")), 34)       # 46 x0.5 = 23, depois STAB 1.5
        self.b.field_weather = "raindance"
        self.assertEqual(self.dmg(atk_move(type_="Fire")), 23)       # x0.5
        self.assertEqual(self.dmg(atk_move(type_="Water")), 103)      # 46 x1.5 = 69, depois STAB 1.5
        self.b.field_weather = "sandstorm"
        self.assertEqual(self.dmg(atk_move(type_="Fire")), 46)       # outros climas não mexem

    def test_immune_returns_zero(self):
        ghost = mk("G", types=("Ghost",))
        b = battle([self.a], [ghost])
        self.assertEqual(calc_damage(b, self.a, ghost, atk_move())[0], 0)

    def test_crit_ignores_defense_boost_and_negative_attack(self):
        self.d.boosts["def"] = 6
        base = self.dmg(atk_move(), crit=True)
        self.assertEqual(base, 69)                                   # ignorou +6 de Defesa
        self.assertLess(self.dmg(atk_move()), 20)                    # sem crítico, conta
        self.a.boosts["atk"] = -6
        self.d.boosts["def"] = 0
        self.assertEqual(self.dmg(atk_move(), crit=True), 69)        # ignorou -6 de Ataque

    def test_override_stats(self):
        self.a.stats["def"] = 200
        bp = atk_move("Body Press", "Fighting", override_offensive_stat="def")
        base = ((22 * 100 * 200 // 100) // 50) + 2
        self.assertEqual(self.dmg(bp), base)                         # usa a Defesa de quem ataca
        self.d.stats["atk"] = 300
        foul = atk_move("Foul Play", "Dark", override_offensive_pokemon="target")
        self.assertEqual(self.dmg(foul), ((22 * 100 * 300 // 100) // 50) + 2)

    def test_screens(self):
        self.d.side.conditions["reflect"] = {"turns": 5}
        self.assertEqual(self.dmg(atk_move()), 23)                   # singles: x0.5
        self.assertEqual(self.dmg(atk_move(), crit=True), 69)        # crítico ignora tela
        self.assertEqual(self.dmg(atk_move(cat="Special")), 46)      # Reflect só físico
        ab = mk("I", types=("Water",), ability="Infiltrator")
        b = battle([ab], [self.d], rng=FixedRng(0))
        self.d.side.conditions["reflect"] = {"turns": 5}
        self.assertEqual(calc_damage(b, ab, self.d, atk_move())[0], 46)

    def test_screens_doubles(self):
        a, d, d2 = mk("A", types=("Bug",)), mk("D"), mk("D2")
        b = battle([a], [d, d2], rng=FixedRng(0), active=2)
        d.side.conditions["lightscreen"] = {"turns": 5}
        got = calc_damage(b, a, d, atk_move(cat="Special"))[0]
        self.assertEqual(got, (46 * 2732 + 2047) // 4096)            # 31: x2732/4096 em duplas
        self.assertEqual(calc_damage(b, a, d, atk_move(cat="Physical"))[0], 46)

    def test_sandstorm_and_snow_defense_boosts(self):
        rock = mk("R", types=("Rock",)); ice = mk("I", types=("Ice",))
        b = battle([rock], [ice]); b.field_weather = "sandstorm"
        self.assertEqual(b.get_stat(rock, "spd"), 150)
        self.assertEqual(b.get_stat(rock, "def"), 100)
        b.field_weather = "snow"
        self.assertEqual(b.get_stat(ice, "def"), 150)

    def test_scrappy_delta_stream_guts(self):
        ghost = mk("G", types=("Ghost",))
        s = mk("S", types=("Bug",), ability="Scrappy")
        b = battle([s], [ghost], rng=FixedRng(0))
        self.assertEqual(calc_damage(b, s, ghost, atk_move(type_="Normal"))[0], 46)   # acerta Fantasma
        self.assertEqual(calc_damage(b, s, ghost, atk_move(type_="Fighting"))[0], 46)
        self.assertEqual(calc_damage(b, s, ghost, atk_move(type_="Ground"))[0], 46)   # Terra x Fantasma = 1x
        plain = mk("P", types=("Bug",))
        b = battle([plain], [ghost], rng=FixedRng(0))
        self.assertEqual(calc_damage(b, plain, ghost, atk_move(type_="Normal"))[0], 0)
        fly, a = mk("F", types=("Flying",)), mk("A", types=("Bug",))
        b = battle([a], [fly], rng=FixedRng(0))
        self.assertEqual(calc_damage(b, a, fly, atk_move(type_="Rock"))[1], 1)        # super efetivo
        b.field_weather = "deltastream"
        self.assertEqual(calc_damage(b, a, fly, atk_move(type_="Rock"))[1], 0)        # Delta Stream anula
        g = mk("Guts", types=("Bug",), ability="Guts"); g.status = "brn"
        d = mk("D")
        b = battle([g], [d], rng=FixedRng(0))
        self.assertEqual(calc_damage(b, g, d, atk_move())[0], 68)    # Atk x1.5 e sem queda da queimadura
        n = mk("N", types=("Bug",)); n.status = "brn"
        b = battle([n], [mk("D2")], rng=FixedRng(0))
        self.assertEqual(calc_damage(b, n, b.sides[1].active[0], atk_move())[0], 23)

class TestExecutor(unittest.TestCase):
    def run_move(self, mv, a=None, d=None, rng=1, **kw):
        # rng=1: acerta tudo (precisão, secundários) mas não dá crítico; rolagem de dano máxima
        a, d = a or mk("A", types=("Bug",)), d or mk("D", hp=500)
        b = battle([a], [d], rng=FixedRng(rng, roll=0))
        return b, a, d, use_move(b, a, mv, **kw)

    def test_damage_applies_and_reports(self):
        b, a, d, r = self.run_move(atk_move())
        self.assertEqual(d.hp, 500 - 46)
        self.assertEqual(r.total_damage, 46)
        self.assertFalse(r.failed)

    def test_miss(self):
        b, a, d, r = self.run_move(atk_move(accuracy=90), rng=99)
        self.assertEqual(d.hp, 500)
        self.assertTrue(r.hits[0].missed)
        self.assertTrue(r.failed)

    def test_immune_and_absorb(self):
        ghost = mk("G", types=("Ghost",), hp=500)
        _, _, d, r = self.run_move(atk_move(), d=ghost)
        self.assertTrue(r.hits[0].immune)
        volt = mk("V", ability="Volt Absorb", hp=500); volt.hp = 300
        _, _, d, r = self.run_move(atk_move(type_="Electric"), d=volt)
        self.assertTrue(r.hits[0].blocked)
        self.assertEqual(d.hp, 300 + 125)

    def test_contact_ability_via_executor(self):
        st = mk("S", ability="Static", hp=500)
        _, a, _, _ = self.run_move(atk_move(flags={"contact": 1}), d=st)
        self.assertEqual(a.status, "par")

    def test_multihit(self):
        b, a, d, r = self.run_move(atk_move(bp=25, multihit=[2, 5]))
        self.assertEqual(r.hits[0].hits, 2)
        sl = mk("SL", ability="Skill Link")
        b, a, d, r = self.run_move(atk_move(bp=25, multihit=[2, 5]), a=sl)
        self.assertEqual(r.hits[0].hits, 5)

    def test_multihit_stops_on_faint(self):
        weak = mk("W", hp=10)
        b, a, d, r = self.run_move(atk_move(bp=100, multihit=3), d=weak)
        self.assertEqual(r.hits[0].hits, 1)

    def test_secondaries(self):
        mv = atk_move(secondary={"chance": 30, "status": "brn"})
        _, _, d, _ = self.run_move(mv, rng=0)
        self.assertEqual(d.status, "brn")
        _, _, d, _ = self.run_move(mv, rng=99)
        self.assertIsNone(d.status)
        sf = atk_move(secondary={"chance": 30, "status": "brn"})
        _, _, d, _ = self.run_move(sf, a=mk("A", ability="Sheer Force"), rng=0)
        self.assertIsNone(d.status)                                  # Sheer Force remove
        _, _, d, _ = self.run_move(mv, d=mk("SD", ability="Shield Dust", hp=500), rng=0)
        self.assertIsNone(d.status)                                  # Shield Dust bloqueia

    def test_secondary_boost_and_self(self):
        mv = atk_move(secondary={"chance": 100, "boosts": {"def": -1}})
        _, _, d, _ = self.run_move(mv)
        self.assertEqual(d.boosts["def"], -1)
        mv = atk_move(secondary={"chance": 100, "self": {"boosts": {"atk": 1}}})
        _, a, _, _ = self.run_move(mv)
        self.assertEqual(a.boosts["atk"], 1)

    def test_self_effect_close_combat(self):
        mv = atk_move("Close Combat", "Fighting", self_effect={"boosts": {"def": -1, "spd": -1}})
        _, a, _, _ = self.run_move(mv)
        self.assertEqual((a.boosts["def"], a.boosts["spd"]), (-1, -1))
        cb = mk("CB", ability="Clear Body")
        _, a, _, _ = self.run_move(mv, a=cb)
        self.assertEqual(cb.boosts["def"], -1)                       # queda própria não é bloqueada

    def test_drain_recoil(self):
        a = mk("A", types=("Bug",), hp=200); a.hp = 100
        _, a, d, r = self.run_move(atk_move(drain=[1, 2]), a=a)
        self.assertEqual(a.hp, 100 + 23)                             # round(46/2)
        a = mk("A", types=("Bug",), hp=200)
        _, a, d, r = self.run_move(atk_move(recoil=[1, 3]), a=a)
        self.assertEqual(a.hp, 200 - 15)                             # round(46/3)
        rh = mk("RH", types=("Bug",), ability="Rock Head", hp=200)
        _, a, d, r = self.run_move(atk_move(recoil=[1, 3]), a=rh)
        self.assertEqual(a.hp, 200)
        lo = mk("LO", ability="Liquid Ooze", hp=500)
        a = mk("A", types=("Bug",), hp=200); a.hp = 100
        _, a, d, r = self.run_move(atk_move(drain=[1, 2]), a=a, d=lo)
        self.assertEqual(a.hp, 100 - 23)

    def test_crash_and_selfdestruct(self):
        _, a, _, r = self.run_move(atk_move("High Jump Kick", accuracy=90, has_crash_damage=True), rng=99)
        self.assertEqual(a.hp, 100)
        _, a, d, r = self.run_move(atk_move("Explosion", selfdestruct="always"))
        self.assertTrue(a.fainted)
        _, a, d, r = self.run_move(atk_move("Explosion", selfdestruct="always"),
                                   d=mk("DM", ability="Damp", hp=500))
        self.assertFalse(a.fainted)                                  # Damp impede
        self.assertTrue(r.failed)

    def test_ohko_and_fixed(self):
        b, a, d, r = self.run_move(atk_move("Fissure", "Ground", accuracy=30, ohko=True), rng=0)
        self.assertTrue(d.fainted)
        b, a, d, r = self.run_move(atk_move("Fissure", "Ground", accuracy=30, ohko=True), rng=99)
        self.assertFalse(d.fainted)
        d = mk("D", hp=500); d.level = 60
        b, a, d, r = self.run_move(atk_move("Fissure", "Ground", accuracy=30, ohko=True), d=d)
        self.assertTrue(r.hits[0].immune)
        b, a, d, r = self.run_move(atk_move("Seismic Toss", "Fighting", bp=0, damage_fixed="level"))
        self.assertEqual(500 - d.hp, 50)
        b, a, d, r = self.run_move(atk_move("Dragon Rage", "Dragon", bp=0, damage_fixed=40))
        self.assertEqual(500 - d.hp, 40)

    def test_sturdy_and_moxie_through_executor(self):
        st = mk("S", ability="Sturdy", hp=40)
        _, _, d, _ = self.run_move(atk_move(bp=200), d=st)
        self.assertEqual(d.hp, 1)
        mx = mk("M", ability="Moxie")
        weak = mk("W", hp=10)
        _, a, d, _ = self.run_move(atk_move(), a=mx, d=weak)
        self.assertEqual(a.boosts["atk"], 1)

    def test_pp_and_pressure(self):
        mv = atk_move("Tackle", pp=10)
        a = mk("A", ability=""); a.moves = [mv]
        b, a, d, r = self.run_move(mv, a=a)
        self.assertEqual(a.pp["tackle"], 9)
        a2 = mk("A2"); a2.moves = [mv]
        b, a2, d, r = self.run_move(mv, a=a2, d=mk("P", ability="Pressure", hp=500))
        self.assertEqual(a2.pp["tackle"], 8)

    def test_weather_blocks(self):
        b = battle([mk("A")], [mk("D", hp=500)])
        b.field_weather = "desolateland"
        r = use_move(b, b.sides[0].active[0], atk_move(type_="Water"))
        self.assertTrue(r.failed)
        r = use_move(b, b.sides[0].active[0], atk_move(type_="Fire"))
        self.assertFalse(r.failed)

    def test_spread_move(self):
        a, d1, d2 = mk("A", types=("Bug",)), mk("D1", hp=500), mk("D2", hp=500)
        b = battle([a], [d1, d2], rng=FixedRng(1, roll=0), active=2)
        r = use_move(b, a, atk_move("Rock Slide", bp=100, target="allAdjacentFoes"))
        self.assertEqual((500 - d1.hp, 500 - d2.hp), (34, 34))

    def test_redirection(self):
        a, d1, lr = mk("A"), mk("D1", hp=500), mk("LR", ability="Lightning Rod", hp=500)
        b = battle([a], [d1, lr], rng=FixedRng(0), active=2)
        r = use_move(b, a, atk_move("Thunderbolt", "Electric", "Special", 90, target="normal"),
                     chosen_target=d1)
        self.assertEqual(d1.hp, 500)
        self.assertEqual(lr.boosts["spa"], 1)
        b = battle([mk("S", ability="Stalwart")], [d1, lr], rng=FixedRng(0), active=2)
        s = b.sides[0].active[0]
        use_move(b, s, atk_move("Thunderbolt", "Electric", "Special", 90, target="normal"), chosen_target=d1)
        self.assertLess(d1.hp, 500)
        mb = mk("MB", ability="Mold Breaker")
        b = battle([mb], [d1, lr], rng=FixedRng(0), active=2)
        d1.hp = 500
        use_move(b, mb, atk_move("Thunderbolt", "Electric", "Special", 90, target="normal"), chosen_target=d1)
        self.assertLess(d1.hp, 500)

    def test_resolve_targets(self):
        a, al, f1, f2 = mk("A"), mk("Al"), mk("F1"), mk("F2")
        b = battle([a, al], [f1, f2], active=2)
        self.assertEqual(resolve_targets(b, a, move(target="self")), [a])
        self.assertEqual(resolve_targets(b, a, move(target="allAdjacentFoes")), [f1, f2])
        self.assertEqual(set(resolve_targets(b, a, move(target="allAdjacent"))), {al, f1, f2})
        self.assertEqual(resolve_targets(b, a, move(target="adjacentAlly")), [al])
        self.assertEqual(resolve_targets(b, a, move(target="normal"), chosen=f2), [f2])
        f2.fainted = True
        self.assertEqual(resolve_targets(b, a, move(target="normal"), chosen=f2), [f1])


class TestStatusAndFieldMoves(unittest.TestCase):
    def setUp(self):
        self.a, self.d = mk("A"), mk("D", hp=500)
        self.b = battle([self.a], [self.d], rng=FixedRng(0))

    def use(self, mv, **kw):
        return use_move(self.b, self.a, mv, **kw)

    def test_boost_moves(self):
        sd = move("Swords Dance", cat="Status", bp=0, target="self", boosts={"atk": 2}, accuracy=True)
        self.assertFalse(self.use(sd).failed)
        self.assertEqual(self.a.boosts["atk"], 2)
        self.a.boosts["atk"] = 6
        self.assertTrue(self.use(sd).failed)                          # não sobe mais
        growl = move("Growl", cat="Status", bp=0, boosts={"atk": -1}, accuracy=100)
        self.use(growl)
        self.assertEqual(self.d.boosts["atk"], -1)

    def test_status_moves(self):
        twave = move("Thunder Wave", "Electric", "Status", 0, status="par", accuracy=90)
        self.use(twave)
        self.assertEqual(self.d.status, "par")
        self.assertTrue(self.use(twave).failed)                       # já paralisado

    def test_thunder_wave_vs_ground(self):
        g = mk("G", types=("Ground",))
        b = battle([self.a], [g]); tw = move("Thunder Wave", "Electric", "Status", 0, status="par")
        r = use_move(b, self.a, tw)
        self.assertTrue(r.hits[0].immune)

    def test_heal_and_fail_at_full(self):
        rec = move("Recover", cat="Status", bp=0, target="self", heal=[1, 2], accuracy=True)
        self.a.hp = 100
        self.use(rec)
        self.assertEqual(self.a.hp, 200)
        self.a.hp = 200
        self.assertTrue(self.use(rec).failed)

    def test_prankster_status_vs_dark(self):
        pr = mk("P", ability="Prankster")
        dk = mk("D", types=("Dark",), hp=500)
        b = battle([pr], [dk])
        r = use_move(b, pr, move("Will-O-Wisp", "Fire", "Status", 0, status="brn", accuracy=85, priority=0))
        self.assertTrue(r.hits[0].immune)

    def test_weather_terrain_moves(self):
        rd = move("Rain Dance", "Water", "Status", 0, target="all", weather="RainDance", accuracy=True)
        self.use(rd)
        self.assertEqual(self.b.field_weather, "raindance")
        self.assertTrue(self.use(rd).failed)
        et = move("Electric Terrain", "Electric", "Status", 0, target="all", terrain="electricterrain")
        self.use(et)
        self.assertEqual(self.b.terrain, "electricterrain")

    def test_trick_room_toggle_and_gravity(self):
        tr = move("Trick Room", "Psychic", "Status", 0, target="all", pseudo_weather="trickroom", priority=-7)
        self.use(tr)
        self.assertIn("trickroom", self.b.pseudo_weather)
        self.use(tr)
        self.assertNotIn("trickroom", self.b.pseudo_weather)
        gr = move("Gravity", "Psychic", "Status", 0, target="all", pseudo_weather="gravity")
        self.use(gr)
        self.assertEqual(self.b.pseudo_weather["gravity"]["turns"], 5)

    def test_side_conditions_and_duration(self):
        tw = move("Tailwind", "Flying", "Status", 0, target="allySide", side_condition="tailwind")
        self.use(tw)
        self.assertEqual(self.a.side.conditions["tailwind"]["turns"], 4)
        self.assertEqual(self.b.get_stat(self.a, "spe"), 200)
        for _ in range(4):
            self.b.end_of_turn()
        self.assertNotIn("tailwind", self.a.side.conditions)
        sr = move("Stealth Rock", "Rock", "Status", 0, target="foeSide", side_condition="stealthrock")
        self.use(sr)
        self.assertIn("stealthrock", self.d.side.conditions)
        self.assertTrue(self.use(sr).failed)

    def test_aurora_veil_needs_snow(self):
        av = move("Aurora Veil", "Ice", "Status", 0, target="allySide", side_condition="auroraveil")
        self.assertTrue(self.use(av).failed)
        self.b.field_weather = "snow"
        self.assertFalse(self.use(av).failed)

    def test_wind_rider_on_tailwind(self):
        wr = mk("WR", ability="Wind Rider")
        a = mk("A")
        b = battle([a, wr], [mk("D")], active=2)
        use_move(b, a, move("Tailwind", "Flying", "Status", 0, target="allySide", side_condition="tailwind"))
        self.assertEqual(wr.boosts["atk"], 1)

    def test_self_switch_and_force_switch_flags(self):
        r = self.use(atk_move("U-turn", "Bug", bp=70, self_switch=True))
        self.assertTrue(r.self_switch)
        r = self.use(atk_move("Dragon Tail", "Dragon", bp=60, force_switch=True))
        self.assertEqual(r.force_switch, [self.d])


class TestHazardsAndConditions(unittest.TestCase):
    def switch_in(self, p, cond, layers=1):
        incoming = p
        a = mk("Active")
        b = battle([a, incoming], [mk("F")], rng=FixedRng(0))
        b.add_side_condition(a.side, cond)
        for _ in range(layers - 1):
            b.add_side_condition(a.side, cond)
        b.switch_out(a, replacement=incoming)
        return b

    def test_stealth_rock(self):
        p = mk("P", hp=160, types=("Fire", "Flying"))
        self.switch_in(p, "stealthrock")
        self.assertEqual(p.hp, 160 - 80)                              # x4 -> 1/2
        q = mk("Q", hp=160, types=("Steel",))
        self.switch_in(q, "stealthrock")
        self.assertEqual(q.hp, 160 - 10)                              # x0.5 -> 1/16

    def test_spikes_layers_and_flying(self):
        for layers, loss in ((1, 20), (2, 26), (3, 40)):
            p = mk("P", hp=160)
            self.switch_in(p, "spikes", layers)
            self.assertEqual(160 - p.hp, loss, layers)                # 160*3/24, 4/24 (26), 6/24
        f = mk("F", hp=160, types=("Flying",))
        self.switch_in(f, "spikes", 3)
        self.assertEqual(f.hp, 160)

    def test_toxic_spikes(self):
        p = mk("P"); self.switch_in(p, "toxicspikes"); self.assertEqual(p.status, "psn")
        p = mk("P"); self.switch_in(p, "toxicspikes", 2); self.assertEqual(p.status, "tox")
        pois = mk("Po", types=("Poison",))
        b = self.switch_in(pois, "toxicspikes")
        self.assertIsNone(pois.status)
        self.assertNotIn("toxicspikes", pois.side.conditions)         # absorvido

    def test_sticky_web_and_boots(self):
        p = mk("P"); self.switch_in(p, "stickyweb"); self.assertEqual(p.boosts["spe"], -1)
        boots = mk("B", item="Heavy-Duty Boots", hp=160)
        self.switch_in(boots, "stealthrock")
        self.assertEqual(boots.hp, 160)
        mg = mk("MG", ability="Magic Guard", hp=160)
        self.switch_in(mg, "stealthrock")
        self.assertEqual(mg.hp, 160)

    def test_mist_and_lucky_chant(self):
        a, d = mk("A"), mk("D")
        b = battle([a], [d])
        d.side.conditions["mist"] = {"turns": 5}
        b.boost(d, {"atk": -1}, source=a)
        self.assertEqual(d.boosts["atk"], 0)
        b.boost(d, {"atk": 1}, source=a)
        self.assertEqual(d.boosts["atk"], 1)
        d.side.conditions["luckychant"] = {"turns": 5}
        self.assertFalse(b.can_crit(move(), a, d))
        self.assertTrue(b.can_crit(move(), d, a))

    def test_toxic_debris_places_spikes(self):
        td, a = mk("TD", ability="Toxic Debris", hp=500), mk("A")
        b = battle([a], [td], rng=FixedRng(0))
        use_move(b, a, atk_move(cat="Physical"))
        self.assertIn("toxicspikes", a.side.conditions)


class TestRealDataShape(unittest.TestCase):
    def test_from_showdown_new_fields(self):
        raw = {"name": "Seismic Toss", "type": "Fighting", "category": "Physical", "basePower": 0,
               "accuracy": 100, "damage": "level", "flags": {"contact": 1}, "target": "normal", "pp": 20}
        m = Move.from_showdown(raw)
        self.assertEqual((m.damage_fixed, m.pp), ("level", 20))
        raw = {"name": "Body Press", "type": "Fighting", "category": "Physical", "basePower": 80,
               "overrideOffensiveStat": "def", "accuracy": 100, "flags": {}, "target": "normal"}
        self.assertEqual(Move.from_showdown(raw).override_offensive_stat, "def")
        raw = {"name": "U-turn", "type": "Bug", "category": "Physical", "basePower": 70, "selfSwitch": True,
               "accuracy": 100, "flags": {}, "target": "normal"}
        self.assertTrue(Move.from_showdown(raw).self_switch)


if __name__ == "__main__":
    unittest.main()
