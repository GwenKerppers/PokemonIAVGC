import unittest

from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine.executor import run_move, use_move
from vgc_ai.engine.special_moves import SPECIAL_MOVES


def am(name="Hit", type_="Normal", cat="Physical", bp=100, **kw):
    return move(name, type_, cat, bp, accuracy=kw.pop("accuracy", True), **kw)


def st(name="Status", type_="Normal", **kw):
    return move(name, type_, "Status", 0, accuracy=kw.pop("accuracy", True), **kw)


def duel(a_kw=None, d_kw=None, rng=None):
    a = mk("A", **{"types": ("Bug",), **(a_kw or {})})
    d = mk("D", **{"hp": 500, **(d_kw or {})})
    return battle([a], [d], rng=rng or FixedRng(1, roll=0)), a, d


def bp(name, b, a, d, m=None):
    from vgc_ai.engine.registry import to_id
    return SPECIAL_MOVES[to_id(name)].base_power(b, a, d, m or am(name))


class TestStateMoves(unittest.TestCase):
    def test_fake_out_first_turn_only(self):
        b, a, d = duel()
        fo = am("Fake Out", bp=40, priority=3, secondary={"chance": 100, "volatileStatus": "flinch"})
        r = run_move(b, a, fo)
        self.assertFalse(r.failed)
        self.assertIn("flinch", d.volatiles)
        self.assertTrue(run_move(b, a, fo).failed)
        b.switch_out(a, replacement=mk("B"))
        a.fainted = False
        self.assertEqual(a.move_actions, 0)

    def test_belly_drum(self):
        b, a, d = duel()
        bd = st("Belly Drum", target="self")
        use_move(b, a, bd)
        self.assertEqual((a.hp, a.boosts["atk"]), (100, 6))
        self.assertTrue(use_move(b, a, bd).failed)                  # HP <= metade
        b, a, d = duel(); a.boosts["atk"] = 6
        self.assertTrue(use_move(b, a, bd).failed)

    def test_haze_and_clear_smog(self):
        b, a, d = duel()
        a.boosts["atk"], d.boosts["def"] = 3, -2
        use_move(b, a, st("Haze", "Ice", target="all"))
        self.assertEqual((a.boosts["atk"], d.boosts["def"]), (0, 0))
        d.boosts["spe"] = 4
        use_move(b, a, am("Clear Smog", "Poison", "Special", 50))
        self.assertEqual(d.boosts["spe"], 0)

    def test_rest(self):
        b, a, d = duel()
        a.hp = 50; a.status = "brn"
        r = use_move(b, a, st("Rest", "Psychic", target="self"))
        self.assertFalse(r.failed)
        self.assertEqual((a.hp, a.status, a.status_state["turns"]), (200, "slp", 3))
        self.assertTrue(use_move(b, a, st("Rest", "Psychic", target="self")).failed)   # já dorme
        b, a, d = duel()
        self.assertTrue(use_move(b, a, st("Rest", "Psychic", target="self")).failed)   # HP cheio
        b, a, d = duel(a_kw={"ability": "Insomnia"})
        a.hp = 50; a.status = "brn"
        self.assertTrue(use_move(b, a, st("Rest", "Psychic", target="self")).failed)
        self.assertEqual(a.status, "brn")                                              # nada mudou

    def test_pain_split(self):
        b, a, d = duel()
        a.hp = 50
        use_move(b, a, am("Pain Split", "Normal", "Status", 0))
        self.assertEqual((a.hp, d.hp), (200, 275))                  # média 275, limitada ao máximo de A

    def test_growth_weather(self):
        b, a, d = duel()
        g = st("Growth", target="self", boosts={"atk": 1, "spa": 1})
        use_move(b, a, g)
        self.assertEqual((a.boosts["atk"], a.boosts["spa"]), (1, 1))
        b.field_weather = "sunnyday"
        use_move(b, a, g)
        self.assertEqual((a.boosts["atk"], a.boosts["spa"]), (3, 3))

    def test_acupressure(self):
        b, a, d = duel()
        use_move(b, a, st("Acupressure", target="adjacentAllyOrSelf"), chosen_target=a)
        self.assertEqual(sum(a.boosts.values()), 2)

    def test_weather_heal_moves(self):
        for weather, hp in ((None, 100), ("sunnyday", 133), ("raindance", 50)):
            b, a, d = duel(a_kw={"hp": 200}); a.hp = 1
            b.field_weather = weather or ""
            use_move(b, a, st("Moonlight", "Fairy", target="self"))
            self.assertEqual(a.hp, 1 + hp, weather)
        b, a, d = duel(); a.hp = 1; b.field_weather = "sandstorm"
        use_move(b, a, st("Shore Up", "Ground", target="self"))
        self.assertEqual(a.hp, 1 + 133)

    def test_defog_and_rapid_spin(self):
        b, a, d = duel()
        d.side.conditions.update({"reflect": {}, "stealthrock": {}, "spikes": {"layers": 1}})
        a.side.conditions.update({"stealthrock": {}, "reflect": {}})
        b.terrain = "grassyterrain"
        use_move(b, a, st("Defog", "Flying", boosts={"evasion": -1}))
        self.assertEqual(d.side.conditions, {})
        self.assertEqual(list(a.side.conditions), ["reflect"])      # tela própria fica
        self.assertEqual(b.terrain, "")
        self.assertEqual(d.boosts["evasion"], -1)
        b, a, d = duel()
        a.side.conditions.update({"spikes": {"layers": 2}, "stickyweb": {}})
        a.volatiles.update({"leechseed": {}, "partiallytrapped": {}})
        use_move(b, a, am("Rapid Spin", bp=50, self_effect={"boosts": {"spe": 1}}))
        self.assertEqual(a.side.conditions, {})
        self.assertEqual(a.volatiles, {})
        self.assertEqual(a.boosts["spe"], 1)


class TestDamageCallbacks(unittest.TestCase):
    def test_super_fang_endeavor_final_gambit(self):
        b, a, d = duel()
        use_move(b, a, am("Super Fang", bp=0))
        self.assertEqual(d.hp, 250)
        d.hp = 1
        use_move(b, a, am("Super Fang", bp=0))
        self.assertTrue(d.fainted or d.hp >= 0)
        b, a, d = duel(); a.hp = 50
        r = use_move(b, a, am("Endeavor", bp=0))
        self.assertEqual(d.hp, 50)
        r = use_move(b, a, am("Endeavor", bp=0))
        self.assertTrue(r.failed)                                   # alvo já não tem mais HP que o usuário
        b, a, d = duel(); a.hp = 120
        use_move(b, a, am("Final Gambit", "Fighting", "Special", 0, selfdestruct="ifHit"))
        self.assertEqual(d.hp, 380)
        self.assertTrue(a.fainted)

    def test_ghost_immunity_still_applies(self):
        b, a, d = duel(d_kw={"types": ("Ghost",)})
        r = use_move(b, a, am("Super Fang", bp=0))
        self.assertTrue(r.hits[0].immune)


class TestBasePowerMoves(unittest.TestCase):
    def setUp(self):
        self.b, self.a, self.d = duel()

    def test_condition_based(self):
        self.assertEqual(bp("Facade", self.b, self.a, self.d, am("Facade", bp=70)), 70)
        self.a.status = "par"
        self.assertEqual(bp("Facade", self.b, self.a, self.d, am("Facade", bp=70)), 140)
        self.a.status = "slp"
        self.assertEqual(bp("Facade", self.b, self.a, self.d, am("Facade", bp=70)), 70)
        self.assertEqual(bp("Venoshock", self.b, self.a, self.d, am("V", bp=65)), 65)
        self.d.status = "tox"
        self.assertEqual(bp("Venoshock", self.b, self.a, self.d, am("V", bp=65)), 130)
        self.assertEqual(bp("Hex", self.b, self.a, self.d, am("H", bp=65)), 130)
        self.d.status = None
        self.d.hp = 250
        self.assertEqual(bp("Brine", self.b, self.a, self.d, am("B", bp=65)), 130)
        self.d.hp = 251
        self.assertEqual(bp("Brine", self.b, self.a, self.d, am("B", bp=65)), 65)
        self.assertEqual(bp("Acrobatics", self.b, self.a, self.d, am("A", bp=55)), 110)
        self.a.item = "leftovers"
        self.assertEqual(bp("Acrobatics", self.b, self.a, self.d, am("A", bp=55)), 55)

    def test_weight_moves(self):
        for w, expected in ((99, 20), (100, 40), (250, 60), (500, 80), (1000, 100), (2000, 120)):
            self.d.weight = w
            self.assertEqual(bp("Low Kick", self.b, self.a, self.d), expected, w)
            self.assertEqual(bp("Grass Knot", self.b, self.a, self.d), expected, w)
        self.d.weight = 100
        for aw, expected in ((600, 120), (450, 100), (320, 80), (210, 60), (150, 40)):
            self.a.weight = aw
            self.assertEqual(bp("Heavy Slam", self.b, self.a, self.d), expected, aw)
        self.d.ability = "heavymetal"
        self.a.weight = 600
        self.assertEqual(bp("Heavy Slam", self.b, self.a, self.d), 80)     # alvo pesa 200: razão 3

    def test_speed_moves(self):
        self.a.stats["spe"], self.d.stats["spe"] = 50, 100
        self.assertEqual(bp("Gyro Ball", self.b, self.a, self.d), 51)
        self.a.stats["spe"], self.d.stats["spe"] = 10, 400
        self.assertEqual(bp("Gyro Ball", self.b, self.a, self.d), 150)
        for aspe, expected in ((400, 150), (300, 120), (200, 80), (100, 60), (50, 40)):
            self.a.stats["spe"], self.d.stats["spe"] = aspe, 100
            self.assertEqual(bp("Electro Ball", self.b, self.a, self.d), expected, aspe)

    def test_hp_scaled(self):
        for hp, expected in ((200, 150), (100, 75), (1, 1)):
            self.a.hp = hp
            self.assertEqual(bp("Eruption", self.b, self.a, self.d), expected, hp)
            self.assertEqual(bp("Water Spout", self.b, self.a, self.d), expected, hp)
        self.d.hp = 250
        self.assertEqual(bp("Wring Out", self.b, self.a, self.d), 60)
        self.assertEqual(bp("Crush Grip", self.b, self.a, self.d), 60)
        for hp, expected in ((4, 200), (20, 150), (40, 100), (70, 80), (100, 40), (200, 20)):
            self.a.hp = hp
            self.assertEqual(bp("Flail", self.b, self.a, self.d), expected, hp)
            self.assertEqual(bp("Reversal", self.b, self.a, self.d), expected, hp)

    def test_boost_based(self):
        self.a.boosts.update({"atk": 2, "def": 1, "spe": -3})
        self.assertEqual(bp("Stored Power", self.b, self.a, self.d), 80)
        self.assertEqual(bp("Power Trip", self.b, self.a, self.d), 80)
        self.d.boosts["atk"] = 3
        self.assertEqual(bp("Punishment", self.b, self.a, self.d), 120)
        self.d.boosts["atk"] = 6
        self.d.boosts["def"] = 6
        self.d.boosts["spa"] = 6
        self.assertEqual(bp("Punishment", self.b, self.a, self.d), 200)
        self.assertEqual(bp("Return", self.b, self.a, self.d), 102)
        self.assertEqual(bp("Frustration", self.b, self.a, self.d), 102)

    def test_weather_ball_and_terrain_pulse(self):
        wb = am("Weather Ball", bp=50)
        for weather, t in (("sunnyday", "Fire"), ("raindance", "Water"), ("sandstorm", "Rock"), ("snow", "Ice")):
            b, a, d = duel(); b.field_weather = weather
            use_move(b, a, wb)
            self.assertEqual(d.hp < 500, True)
            pm = b.prepare_move(a, wb)
            SPECIAL_MOVES["weatherball"].on_modify_move(b, a, pm)
            self.assertEqual((pm.type, pm.base_power), (t, 100), weather)
        b, a, d = duel()
        pm = b.prepare_move(a, wb)
        SPECIAL_MOVES["weatherball"].on_modify_move(b, a, pm)
        self.assertEqual((pm.type, pm.base_power), ("Normal", 50))
        tp = am("Terrain Pulse", bp=50)
        b.terrain = "grassyterrain"
        pm = b.prepare_move(a, tp)
        SPECIAL_MOVES["terrainpulse"].on_modify_move(b, a, pm)
        self.assertEqual((pm.type, pm.base_power), ("Grass", 100))
        fly = mk("F", types=("Flying",)); b2 = battle([fly], [mk("D")]); b2.terrain = "grassyterrain"
        pm = b2.prepare_move(fly, tp)
        SPECIAL_MOVES["terrainpulse"].on_modify_move(b2, fly, pm)
        self.assertEqual((pm.type, pm.base_power), ("Normal", 50))           # não aterrado

    def test_triple_hits(self):
        m = am("Triple Axel", "Ice", bp=20, multihit=3)
        for hit, expected in ((1, 20), (2, 40), (3, 60)):
            m.hit_number = hit
            self.assertEqual(bp("Triple Axel", self.b, self.a, self.d, m), expected)
        m = am("Triple Kick", "Fighting", bp=10, multihit=3)
        m.hit_number = 3
        self.assertEqual(bp("Triple Kick", self.b, self.a, self.d, m), 30)

    def test_power_goes_through_damage_calc(self):
        b, a, d = duel()
        use_move(b, a, am("Facade", bp=70))
        normal = 500 - d.hp
        d.hp = 500
        a.status = "par"
        use_move(b, a, am("Facade", bp=70))
        self.assertGreater(500 - d.hp, normal)


if __name__ == "__main__":
    unittest.main()
