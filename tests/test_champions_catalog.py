"""Catálogo do Pokémon Champions (data/catalog/champions/) e seletor de ruleset do `catalog.py`.

Os números esperados vêm de fontes externas: a página de regulações do Victory Road (M-C: 29 Pokémon
e 6 Megas novas em relação à M-B) e as páginas de stats das Megas (Mega Absol Z: 65/154/60/75/60/151).
"""
import unittest

from vgc_ai.engine import catalog
from vgc_ai.engine.registry import to_id

# Megas que entraram na regulação M-C (Absol Z, Salamence, Garchomp Z, Lucario Z, Golisopod, Baxcalibur)
M_C_NEW_MEGAS = {"absolmegaz", "salamencemega", "garchompmegaz", "lucariomegaz", "golisopodmega", "baxcaliburmega"}
# Regulação M-D (a partir de 2026-12-02): 24 Pokémon e 4 Megas novas (Heatran, Latias, Latios e Tatsugiri, que tem 3 formas)
M_D_NEW_MEGAS = {"heatranmega", "latiasmega", "latiosmega", "tatsugiricurlymega", "tatsugiridroopymega", "tatsugiristretchymega"}
M_D_NEW_SPECIES = {"cobalion", "cryogonal", "dondozo", "flamigo", "flygon", "grafaiai", "greninjabond", "grumpig", "heatran", "kecleon",
                   "latias", "latios", "porygonz", "regice", "regidrago", "regieleki", "regigigas", "regirock", "registeel", "seviper",
                   "tatsugiri", "tatsugiridroopy", "tatsugiristretchy", "terrakion", "virizion", "zangoose"}
M_C_BANNED_ITEMS = {"adrenalineorb", "assaultvest", "choiceband", "choicespecs", "flameorb", "heatranite", "latiasite", "latiosite",
                    "mirrorherb", "tatsugirinite", "toxicorb", "weaknesspolicy"}


class ChampionsCatalogCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.previous = catalog.set_ruleset("champions")
        cls.dex = catalog.load_json("pokedex")
        cls.items = catalog.load_json("items")
        cls.moves = catalog.load_json("moves")
        cls.learnsets = catalog.load_json("learnsets")
        cls.meta = catalog.load_meta()
        cls.mb = catalog.load_regulation("M-B")
        cls.mc = catalog.load_regulation("M-C")
        cls.md = catalog.load_regulation("M-D")

    @classmethod
    def tearDownClass(cls):
        catalog.set_ruleset(cls.previous)


class TestRulesetSelector(unittest.TestCase):
    def test_default_is_gen9_and_context_manager_restores(self):
        before = catalog.get_ruleset()
        with catalog.using_ruleset("champions"):
            self.assertEqual(catalog.get_ruleset(), "champions")
            self.assertEqual(catalog.catalog_dir(), catalog.CATALOG_DIR / "champions")
            with catalog.using_ruleset("gen9"):
                self.assertEqual(catalog.catalog_dir(), catalog.CATALOG_DIR)
            self.assertEqual(catalog.get_ruleset(), "champions")
        self.assertEqual(catalog.get_ruleset(), before)

    def test_restores_even_when_the_block_fails(self):
        before = catalog.get_ruleset()
        with self.assertRaises(RuntimeError):
            with catalog.using_ruleset("champions"):
                raise RuntimeError("falha qualquer")
        self.assertEqual(catalog.get_ruleset(), before)

    def test_unknown_ruleset_is_rejected_and_keeps_the_current_one(self):
        before = catalog.get_ruleset()
        with self.assertRaises(ValueError):
            catalog.set_ruleset("inexistente")
        self.assertEqual(catalog.get_ruleset(), before)

    def test_each_ruleset_reads_its_own_files(self):
        gen9 = catalog.load_json("moves", ruleset="gen9")
        champions = catalog.load_json("moves", ruleset="champions")
        self.assertIn("maxpp", champions["tackle"])          # só o catálogo do Champions traz o PP máximo
        self.assertNotIn("maxpp", gen9["tackle"])

    def test_missing_file_message_points_to_the_right_script(self):
        with self.assertRaises(FileNotFoundError) as ctx:
            catalog.load_json("nao_existe", ruleset="champions")
        self.assertIn("build_champions_catalog.py", str(ctx.exception))
        with self.assertRaises(FileNotFoundError) as ctx:
            catalog.load_json("nao_existe", ruleset="gen9")
        self.assertIn("build_catalog.py", str(ctx.exception))


class TestMetaAndRegulations(ChampionsCatalogCase):
    def test_meta_pins_the_showdown_commit(self):
        self.assertRegex(self.meta["showdown_commit"], r"^[0-9a-f]{40}$")
        self.assertRegex(self.meta["showdown_commit_date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual([r["id"] for r in self.meta["regulations"]], ["M-B", "M-C", "M-D"])
        self.assertEqual(self.meta["main_mod"], "champions")

    def test_mechanics_summary(self):
        mech = self.meta["mechanics"]
        self.assertFalse(mech["terastallization"])                # Champions M-B/M-C: só Mega Evolution
        self.assertEqual((mech["stat_points_total"], mech["stat_points_per_stat"]), (66, 32))

    def test_regulation_rules(self):
        for reg in (self.mb, self.mc, self.md):
            self.assertEqual(reg["game_type"], "doubles")
            self.assertEqual((reg["level"], reg["team_size"], reg["picked_team_size"]), (50, 6, 4))
            self.assertTrue(reg["species_clause"] and reg["item_clause"])
            self.assertFalse(reg["terastallization"])
            self.assertTrue(reg["mega_evolution"])
        self.assertEqual(catalog.load_regulation()["id"], "M-D")           # a padrão é a mais recente

    def test_unknown_regulation_is_rejected(self):
        with self.assertRaises(ValueError):
            catalog.load_regulation("M-Z")

    def test_m_c_adds_29_pokemon_and_the_6_new_megas_over_m_b(self):
        new_species = set(self.mc["species"]) - set(self.mb["species"])
        new_megas = set(self.mc["megas"]) - set(self.mb["megas"])
        self.assertEqual(len(new_species), 29)
        self.assertEqual(new_megas, M_C_NEW_MEGAS)
        self.assertLessEqual(set(self.mb["species"]), set(self.mc["species"]))      # nada saiu
        self.assertLessEqual(set(self.mb["megas"]), set(self.mc["megas"]))

    def test_m_d_adds_24_pokemon_and_4_megas_over_m_c(self):
        new_species = set(self.md["species"]) - set(self.mc["species"])
        new_megas = set(self.md["megas"]) - set(self.mc["megas"])
        self.assertEqual(new_species, M_D_NEW_SPECIES)
        self.assertEqual(new_megas, M_D_NEW_MEGAS)
        # contando Tatsugiri como um Pokémon só (3 formas): 24 Pokémon e 4 Megas, como no Victory Road
        self.assertEqual(len({s for s in new_species if not s.startswith("tatsugiri")}) + 1, 24)
        self.assertEqual(len({m.replace("curly", "").replace("droopy", "").replace("stretchy", "") for m in new_megas}), 4)
        self.assertLessEqual(set(self.mc["species"]), set(self.md["species"]))             # nada saiu
        self.assertLessEqual(set(self.mc["megas"]), set(self.md["megas"]))

    def test_m_c_pool_is_frozen_and_bans_the_items_added_in_m_d(self):
        self.assertEqual(self.mc["pool_source"], "frozen")
        self.assertRegex(self.mc["frozen_from_commit"], r"^[0-9a-f]{40}$")
        self.assertEqual(set(self.mc["banned_items"]), M_C_BANNED_ITEMS)
        self.assertEqual(self.md["banned_items"], [])
        self.assertEqual(self.md["pool_source"], "showdown-validator")
        for stone in ("heatranite", "latiasite", "latiosite", "tatsugirinite"):            # as pedras das 4 Megas novas da M-D
            self.assertIn(stone, self.items)
            self.assertIn(stone, self.mc["banned_items"])
        for stone in (m_stone for m_stone in M_C_BANNED_ITEMS):
            self.assertIn(stone, self.items, stone)

    def test_spot_checks_of_the_pool(self):
        self.assertIn("rillaboom", self.mc["species"])
        self.assertNotIn("rillaboom", self.mb["species"])
        self.assertIn("garchomp", self.mb["species"])
        for reg in (self.mb, self.mc, self.md):
            self.assertTrue(all(sid in self.dex for sid in reg["species"] + reg["megas"]), reg["id"])


class TestMegasAndItems(ChampionsCatalogCase):
    def test_every_legal_mega_is_consistent_with_its_stone_and_base_species(self):
        for mega_id in self.md["megas"]:
            mega = self.dex[mega_id]
            self.assertTrue(mega["isMega"], mega_id)
            stone = self.items.get(to_id(mega["requiredItem"]))
            self.assertIsNotNone(stone, f"{mega_id}: pedra {mega['requiredItem']} fora do catálogo")
            self.assertIn(mega["name"], stone["megaStone"].values(), mega_id)         # a pedra aponta para esta Mega
            self.assertIn(to_id(mega["changesFrom"]), self.md["species"], mega_id)    # e a forma original é legal

    def test_floette_mega_comes_from_floette_eternal(self):
        self.assertEqual(self.dex["floettemega"]["changesFrom"], "Floette-Eternal")
        self.assertIn("floetteeternal", self.mc["species"])

    def test_meowstic_share_one_stone(self):
        stone = self.items["meowsticite"]["megaStone"]
        self.assertEqual(stone, {"Meowstic": "Meowstic-M-Mega", "Meowstic-F": "Meowstic-F-Mega"})

    def test_mega_absol_z_matches_independent_sources(self):
        absol = self.dex["absolmegaz"]
        self.assertEqual(absol["types"], ["Dark", "Ghost"])
        self.assertEqual(absol["baseStats"], {"hp": 65, "atk": 154, "def": 60, "spa": 75, "spd": 60, "spe": 151})
        self.assertEqual(sum(absol["baseStats"].values()), 565)
        self.assertEqual(list(absol["abilities"].values()), ["Sharpness"])
        self.assertEqual(absol["requiredItem"], "Absolite Z")

    def test_z_megas_exist_with_their_stones(self):
        for mega, stone in (("garchompmegaz", "garchompitez"), ("lucariomegaz", "lucarionitez"), ("absolmegaz", "absolitez")):
            self.assertIn(mega, self.dex)
            self.assertIn(stone, self.items)
            self.assertNotIn(self.items[stone].get("isNonstandard"), catalog.EXCLUDED_NONSTANDARD)

    def test_mega_stones_survive_the_current_filter(self):
        current = catalog.load_items()
        stones = [i for i in current.values() if i.get("megaStone")]
        self.assertGreaterEqual(len(stones), 81)


class TestDataConsistency(ChampionsCatalogCase):
    def test_champions_movepool_differs_from_the_main_games(self):
        garchomp = self.learnsets["garchomp"]["learnset"]
        self.assertNotIn("nastyplot", garchomp)               # tinha no Legends Z-A, não no Champions

    def test_every_legal_species_has_a_learnset(self):
        for sid in self.md["species"]:
            base = to_id(self.dex[sid]["baseSpecies"])
            self.assertTrue(sid in self.learnsets or base in self.learnsets, sid)

    def test_pp_follows_the_champions_formula(self):
        for mid, move in self.moves.items():
            if move.get("noPPBoosts"):
                self.assertEqual(move["maxpp"], move["pp"], mid)
            else:
                self.assertEqual(move["maxpp"], (move["pp"] // 5 + 1) * 4, mid)
        self.assertEqual((self.moves["protect"]["pp"], self.moves["protect"]["maxpp"]), (5, 8))
        self.assertEqual((self.moves["fakeout"]["pp"], self.moves["fakeout"]["maxpp"]), (10, 12))
        self.assertEqual(self.moves["tackle"]["maxpp"], 20)

    def test_default_noise_fields_were_removed_from_moves(self):
        for mid, move in self.moves.items():
            for key in ("baseMoveType", "spreadHit", "forceSTAB", "ignoreOffensive"):
                self.assertNotIn(key, move, mid)

    def test_all_moves_load_through_the_engine(self):
        loaded = catalog.load_moves()
        self.assertIn("protect", loaded)
        self.assertGreater(len(loaded), 400)

    def test_new_champions_abilities_exist(self):
        abilities = catalog.load_json("abilities")
        for ability in ("dragonize", "firemane", "megasol", "piercingdrill", "spicyspray"):
            self.assertIn(ability, abilities)
        names = {to_id(n) for sid in self.md["megas"] for n in self.dex[sid]["abilities"].values()}
        self.assertLessEqual({"dragonize", "firemane", "megasol", "piercingdrill", "spicyspray"}, names)


if __name__ == "__main__":
    unittest.main()
