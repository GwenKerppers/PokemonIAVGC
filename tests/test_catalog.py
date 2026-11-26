import unittest

from vgc_ai.engine.catalog import abilities_from_pokedex, is_current
from vgc_ai.engine.coverage import ability_coverage, render_markdown
from vgc_ai.engine.move import Move


SAMPLE_MOVE = {
    "num": 85, "accuracy": 100, "basePower": 90, "category": "Special",
    "name": "Thunderbolt", "pp": 15, "priority": 0,
    "flags": {"protect": 1, "mirror": 1},
    "secondary": {"chance": 10, "status": "par"}, "target": "normal", "type": "Electric",
}


class TestParseShowdownJs(unittest.TestCase):
    def test_parses_exports_assignment(self):
        from vgc_ai.engine.catalog import parse_showdown_js
        text = 'exports.BattleItems = {"leftovers":{"name":"Leftovers","num":234}};\n'
        self.assertEqual(parse_showdown_js(text), {"leftovers": {"name": "Leftovers", "num": 234}})

    def test_parses_js_literal_with_unquoted_keys(self):
        from vgc_ai.engine.catalog import parse_showdown_js
        text = ('exports.BattleItems = {leftovers:{name:"Leftovers",num:234,fling:{basePower:10},'
                'desc:"Heals 1/16: each turn, {ok}, a:b, [x],",isNonstandard:null,flag:true,'
                'tags:[1,2,],},\n1:{name:\'Quoted \\\'one\\\'\',},};')
        data = parse_showdown_js(text)
        self.assertEqual(data["leftovers"]["name"], "Leftovers")
        self.assertEqual(data["leftovers"]["fling"], {"basePower": 10})
        self.assertEqual(data["leftovers"]["desc"], "Heals 1/16: each turn, {ok}, a:b, [x],")
        self.assertIsNone(data["leftovers"]["isNonstandard"])
        self.assertIs(data["leftovers"]["flag"], True)
        self.assertEqual(data["leftovers"]["tags"], [1, 2])
        self.assertEqual(data["1"]["name"], "Quoted 'one'")

    def test_rejects_garbage_with_context(self):
        from vgc_ai.engine.catalog import parse_showdown_js
        with self.assertRaises(ValueError):
            parse_showdown_js("sem objeto")
        with self.assertRaises(ValueError) as ctx:
            parse_showdown_js("exports.X = {a:function(){return 1}};")
        self.assertIn("perto de", str(ctx.exception))


class TestCatalog(unittest.TestCase):
    def test_move_from_showdown(self):
        m = Move.from_showdown(SAMPLE_MOVE)
        self.assertEqual((m.id, m.type, m.category, m.base_power), ("thunderbolt", "Electric", "Special", 90))
        self.assertEqual(m.secondary["status"], "par")
        self.assertFalse(m.flags.get("contact"))

    def test_is_current(self):
        self.assertTrue(is_current({"name": "x"}))
        self.assertFalse(is_current({"name": "x", "isNonstandard": "Past"}))
        self.assertFalse(is_current({"name": "x", "isZ": "electriumz"}))
        self.assertFalse(is_current({"name": "x", "isMax": True}))

    def test_coverage(self):
        catalog = {
            "intimidate": {"name": "Intimidate"},
            "levitate": {"name": "Levitate"},
            "teraformzero": {"name": "Teraform Zero"},     # implementada com pendência
            "fake": {"name": "Fake Ability", "shortDesc": "inexistente"},   # faltando
        }
        cov = ability_coverage(catalog)
        self.assertIn("Intimidate", cov["done"])
        self.assertEqual([n for n, _ in cov["pending"]], ["Teraform Zero"])
        self.assertEqual([n for n, _ in cov["missing"]], ["Fake Ability"])
        md = render_markdown(cov, total_moves=900)
        self.assertIn("Faltando", md)
        self.assertIn("Fake Ability", md)


class TestAbilitiesFromPokedex(unittest.TestCase):
    def test_derive(self):
        dex = {
            "bulbasaur": {"name": "Bulbasaur", "abilities": {"0": "Overgrow", "H": "Chlorophyll"}},
            "venusaur": {"name": "Venusaur", "abilities": {"0": "Overgrow", "H": "Chlorophyll"}},
            "arbok": {"name": "Arbok", "abilities": {"0": "Intimidate", "1": "Shed Skin", "H": "Unnerve"}},
            "pikachucosplay": {"name": "Pikachu-Cosplay", "isNonstandard": "Past",
                               "abilities": {"0": "Lightning Rod"}},
            "noabil": {"name": "NoAbil"},
        }
        out = abilities_from_pokedex(dex)
        self.assertEqual(set(out), {"overgrow", "chlorophyll", "intimidate", "shedskin", "unnerve"})
        self.assertEqual(out["overgrow"]["name"], "Overgrow")
        self.assertEqual(out["overgrow"]["species"], ["Bulbasaur", "Venusaur"])


if __name__ == "__main__":
    unittest.main()


class TestMoveCoverage(unittest.TestCase):
    def test_classify(self):
        from vgc_ai.engine.move_coverage import classify_moves, render_markdown
        moves = {
            "tackle": {"name": "Tackle", "basePower": 40, "type": "Normal", "category": "Physical",
                       "accuracy": 100, "flags": {"contact": 1}, "target": "normal", "num": 33},
            "protect": {"name": "Protect", "category": "Status", "target": "self",
                        "stallingMove": True, "volatileStatus": "protect", "condition": {}},
            "fakeout": {"name": "Fake Out", "basePower": 40, "category": "Physical", "priority": 3},
            "aquaring": {"name": "Aqua Ring", "category": "Status", "volatileStatus": "aquaring",
                         "condition": {}},
            "knockoff": {"name": "Knock Off", "basePower": 65, "category": "Physical"},
            "odd": {"name": "Odd", "category": "Status", "weirdKey": 1},
            "old": {"name": "Old", "isNonstandard": "Past", "category": "Status"},
        }
        c = classify_moves(moves, conditions={"protect"}, specials={"fakeout"})
        self.assertEqual(c["total"], 6)                       # "Old" é excluído
        self.assertEqual(c["ready_data"], ["Protect", "Tackle"])
        self.assertEqual(c["ready_special"], ["Fake Out"])
        self.assertEqual(set(c["pending"]), {"Aqua Ring", "Knock Off", "Odd"})
        self.assertIn("condição `aquaring`", c["pending"]["Aqua Ring"])
        self.assertIn("regra própria (lista manual)", c["pending"]["Knock Off"])
        self.assertIn("campo `weirdKey`", c["pending"]["Odd"])
        self.assertIn("weirdKey", render_markdown(c))
