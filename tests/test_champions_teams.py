"""Stat Points, PP do Champions e o gerador de times do Champions (`ChampionsTeamGenerator`)."""
import random
import unittest

import numpy as np

import vgc_ai.engine.items  # noqa: F401
from vgc_ai.bridge.policy import HeuristicPolicy, RandomPolicy
from vgc_ai.bridge.runner import play_match
from vgc_ai.engine import catalog
from vgc_ai.engine.rules import CHAMPIONS
from vgc_ai.engine.stats import (STAT_IDS, STAT_POINTS_MAX, STAT_POINTS_TOTAL, compute_stats, compute_stats_sp,
                                 validate_stat_points)
from vgc_ai.engine.teams import ChampionsTeamGenerator, TeamGenerator, battle_data, new_generator, random_stat_points
from vgc_ai.rl.env import BattleEnv

MEGA_ABSOL_Z = {"hp": 65, "atk": 154, "def": 60, "spa": 75, "spd": 60, "spe": 151}


class TestStatPoints(unittest.TestCase):
    def test_formula_matches_the_showdown_mod(self):
        # HP = base + SP + 75; demais = base + SP + 20, depois a natureza (+10% / -10%, truncado)
        stats = compute_stats_sp(MEGA_ABSOL_Z, {"atk": 32, "spe": 32, "hp": 2}, "Jolly")
        self.assertEqual(stats, {"hp": 142, "atk": 206, "def": 80, "spa": 85, "spd": 80, "spe": 223})
        neutral = compute_stats_sp(MEGA_ABSOL_Z, None, "Hardy")
        self.assertEqual(neutral, {"hp": 140, "atk": 174, "def": 80, "spa": 95, "spd": 80, "spe": 171})

    def test_each_stat_point_adds_one_to_the_stat(self):
        a, b = compute_stats_sp(MEGA_ABSOL_Z, {"atk": 10}), compute_stats_sp(MEGA_ABSOL_Z, {"atk": 11})
        self.assertEqual(b["atk"] - a["atk"], 1)
        self.assertEqual(compute_stats_sp(MEGA_ABSOL_Z, {"hp": 32})["hp"] - compute_stats_sp(MEGA_ABSOL_Z)["hp"], 32)

    def test_max_investment_is_about_the_same_as_252_evs_at_level_50(self):
        # 32 Stat Points dão praticamente o que 252 EVs davam no nível 50 (e o total é 66, no lugar de 508)
        sp = compute_stats_sp(MEGA_ABSOL_Z, {"atk": 32})["atk"]
        ev = compute_stats(MEGA_ABSOL_Z, None, {"atk": 252})["atk"]
        self.assertLessEqual(abs(sp - ev), 1)

    def test_validation(self):
        validate_stat_points({"atk": 32, "spe": 32, "hp": 2})
        for bad in ({"atk": 33}, {"atk": -1}, {"atk": 32, "spe": 32, "hp": 3}, {"nope": 1}):
            with self.assertRaises(ValueError):
                validate_stat_points(bad)
        with self.assertRaises(ValueError):
            compute_stats_sp(MEGA_ABSOL_Z, None, "Inexistente")

    def test_random_stat_points_follow_the_competitive_pattern(self):
        rng = random.Random(0)
        for _ in range(200):
            sp = random_stat_points(rng)
            validate_stat_points(sp)
            self.assertEqual(sum(sp.values()), STAT_POINTS_TOTAL)
            self.assertEqual(sorted(sp.values())[-2:], [STAT_POINTS_MAX, STAT_POINTS_MAX])
            self.assertEqual(sorted(sp.values()).count(2), 1)
            self.assertEqual(set(sp), set(STAT_IDS))


class TestChampionsPP(unittest.TestCase):
    def test_moves_use_the_champions_max_pp(self):
        with catalog.using_ruleset("champions"):
            moves = catalog.load_moves()
        self.assertEqual((moves["protect"].pp, moves["fakeout"].pp, moves["earthquake"].pp), (8, 12, 12))
        self.assertEqual(catalog.load_moves()["protect"].pp, 10)           # o jogo base não muda


class TestChampionsGenerator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gen = ChampionsTeamGenerator(random.Random(0))
        cls.reg = cls.gen.regulation
        cls.items = cls.gen.catalog_items
        with catalog.using_ruleset("champions"):
            cls.learn = catalog.load_json("learnsets")

    def teams(self, n, gen=None, size=6, seed=0):
        gen = gen or self.gen
        gen.rng = random.Random(seed)
        return [gen.team(size) for _ in range(n)]

    def test_default_regulation_is_the_latest(self):
        self.assertEqual(self.reg["id"], "M-D")
        self.assertIs(self.gen.rules, CHAMPIONS)

    def test_team_is_legal(self):
        for team in self.teams(40):
            self.assertEqual(len(team), 6)
            nums = [self.gen.pokedex[next(s for s, e in self.gen.pokedex.items() if e["name"] == p.species)]["num"] for p in team]
            self.assertEqual(len(set(nums)), 6)                                         # Species Clause
            self.assertEqual(len({p.item for p in team}), 6)                            # Item Clause
            for p in team:
                self.assertEqual(p.level, 50)
                self.assertIsNone(p.tera_type)                                          # Champions: sem Tera
                self.assertTrue(1 <= len(p.moves) <= 4)
                self.assertIn(p.item, self.reg["items"] if not p.mega else [p.mega.stone])

    def test_stats_come_from_stat_points(self):
        for p in self.teams(10)[0]:
            validate_stat_points(p.stat_points)
            self.assertEqual(sum(p.stat_points.values()), STAT_POINTS_TOTAL)
            expected = compute_stats_sp(p.base_stats, p.stat_points, p.nature)
            self.assertEqual({k: p.stats[k] for k in expected}, expected)
            self.assertEqual(p.max_hp, expected["hp"])
            self.assertTrue(all(v == 31 for v in p.ivs.values()))

    def test_moves_are_from_the_champions_learnset_with_champions_pp(self):
        with catalog.using_ruleset("champions"):
            champions_moves = catalog.load_moves()
        for team in self.teams(20):
            for p in team:
                sid = next(s for s, e in self.gen.pokedex.items() if e["name"] == p.species)
                legal = set(self.gen.legal_moves(sid))
                for m in p.moves:
                    self.assertIn(m.id, legal, p.species)
                    self.assertEqual(m.pp, champions_moves[m.id].pp)

    def test_every_mega_holder_has_a_linked_mega_forme(self):
        holders = 0
        for team in self.teams(60):
            megas = [p for p in team if p.mega]
            self.assertLessEqual(len(megas), self.gen.max_megas)
            for p in megas:
                holders += 1
                self.assertEqual(p.item, p.mega.stone)
                self.assertTrue(p.mega.ability)
                self.assertNotEqual(p.mega.species, p.species)
            for p in team:
                if not p.mega:
                    self.assertFalse(self.items.get(p.item, {}).get("megaStone"), p.species)   # nenhuma pedra solta
        self.assertGreater(holders, 30)

    def test_mega_chance_controls_the_team_composition(self):
        none = ChampionsTeamGenerator(random.Random(1), mega_chance=0.0)
        self.assertTrue(all(not p.mega for t in self.teams(15, none) for p in t))
        always = ChampionsTeamGenerator(random.Random(1), mega_chance=1.0)
        self.assertTrue(all(sum(1 for p in t if p.mega) == 1 for t in self.teams(15, always)))
        two = ChampionsTeamGenerator(random.Random(1), mega_chance=1.0, max_megas=2)
        counts = {sum(1 for p in t if p.mega) for t in self.teams(60, two)}
        self.assertEqual(counts, {1, 2})

    def test_same_seed_same_team(self):
        a = [(p.species, p.item, p.ability, p.nature, tuple(m.id for m in p.moves)) for p in self.teams(1, seed=7)[0]]
        b = [(p.species, p.item, p.ability, p.nature, tuple(m.id for m in p.moves)) for p in self.teams(1, seed=7)[0]]
        self.assertEqual(a, b)

    def test_only_species_with_an_implemented_ability_are_drawn(self):
        from vgc_ai.engine.registry import ABILITIES, to_id
        for sid in self.gen.pool:
            names = [n for slot, n in self.gen.pokedex[sid]["abilities"].items() if slot != "S"]
            self.assertTrue(any(to_id(n) in ABILITIES for n in names), sid)

    def test_older_regulations_exclude_what_came_later(self):
        mc = ChampionsTeamGenerator(random.Random(2), regulation="M-C", mega_chance=1.0)
        later = {"heatran", "latias", "latios", "tatsugiri", "regigigas", "flygon"}
        banned = set(mc.regulation["banned_items"])
        self.assertTrue(banned)
        for team in self.teams(60, mc):
            for p in team:
                self.assertNotIn(p.species.lower().replace("-", ""), later)
                self.assertNotIn(p.item, banned)
                if p.mega:
                    self.assertNotIn(p.mega.stone, {"heatranite", "latiasite", "latiosite", "tatsugirinite"})
        mb = ChampionsTeamGenerator(random.Random(2), regulation="M-B")
        self.assertNotIn("rillaboom", mb.pokedex)
        with self.assertRaises(ValueError):
            ChampionsTeamGenerator(regulation="M-Z")


class TestGeneratorFactoryAndBattles(unittest.TestCase):
    def test_factory_follows_the_active_ruleset(self):
        self.assertIsInstance(new_generator(), TeamGenerator)
        self.assertNotIsInstance(new_generator(), ChampionsTeamGenerator)
        with catalog.using_ruleset("champions"):
            gen = new_generator(random.Random(0))
        self.assertIsInstance(gen, ChampionsTeamGenerator)

    def test_battle_data(self):
        base = TeamGenerator(random.Random(0))
        rules, moves, items = battle_data(base)
        self.assertIsNone(rules)
        self.assertIn("protect", moves)
        self.assertIsNone(items)
        champions = ChampionsTeamGenerator(random.Random(0))
        rules, moves, items = battle_data(champions)
        self.assertIs(rules, CHAMPIONS)
        self.assertEqual(moves["protect"].pp, 8)
        self.assertIn("absolitez", items)

    def test_full_matches_with_megas_finish(self):
        gen = ChampionsTeamGenerator(random.Random(0), mega_chance=1.0)
        for seed in range(8):
            policies = (HeuristicPolicy(), RandomPolicy(random.Random(seed)))
            result = play_match(policies, seed=seed, format="doubles", generator=gen)
            self.assertTrue(result.finished, seed)

    def test_env_uses_the_champions_rules_and_runs_an_episode(self):
        env = BattleEnv(format="doubles", opponent="heuristic", generator=ChampionsTeamGenerator(random.Random(0), mega_chance=1.0))
        obs, mask = env.reset(seed=3)
        self.assertIs(env.battle.rules, CHAMPIONS)
        done, steps = False, 0
        while not done and steps < 600:
            obs, mask, _, done, _ = env.step(int(np.flatnonzero(mask)[0]))
            steps += 1
        self.assertTrue(done)


class TestCommandLine(unittest.TestCase):
    def setUp(self):
        self.previous = catalog.get_ruleset()

    def tearDown(self):
        catalog.set_ruleset(self.previous)

    def test_main_runs_matches_in_the_champions_ruleset(self):
        import io
        from contextlib import redirect_stdout
        import main
        buf = io.StringIO()
        with redirect_stdout(buf):
            tally = main.main(["--ruleset", "champions", "--regulation", "M-C", "--battles", "4", "--seed", "5"])
        self.assertEqual(tally["matches"], 4)
        self.assertEqual(tally["unfinished"], 0)
        self.assertIn("champions, M-C", buf.getvalue())

    def test_main_rejects_an_unknown_regulation_and_a_regulation_without_champions(self):
        import io
        from contextlib import redirect_stdout
        import main
        with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            main.main(["--ruleset", "champions", "--regulation", "M-Z", "--battles", "1"])
        catalog.set_ruleset("gen9")
        with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
            main.main(["--ruleset", "gen9", "--regulation", "M-C", "--battles", "1"])

    def test_train_script_rejects_regulation_without_champions_and_unknown_regulation(self):
        import io
        from contextlib import redirect_stderr
        from scripts import train_dqn
        for bad in (["--ruleset", "gen9", "--regulation", "M-C"], ["--ruleset", "champions", "--regulation", "M-Z"]):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                train_dqn.main(bad + ["--episodes", "0"])
            catalog.set_ruleset("gen9")

    def test_train_script_runs_in_the_champions_ruleset(self):
        import io
        import tempfile
        from contextlib import redirect_stdout
        from pathlib import Path
        from scripts import train_dqn
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            agent = train_dqn.main(["--ruleset", "champions", "--episodes", "3", "--hidden", "16", "--eval-n", "2",
                                    "--format", "singles", "--out", str(Path(tmp) / "m.npz")])
        self.assertGreater(len(agent.buffer), 0)


if __name__ == "__main__":
    unittest.main()
