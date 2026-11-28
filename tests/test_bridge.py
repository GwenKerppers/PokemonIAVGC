"""Ponte: políticas (aleatória e heurística), runner de partidas e o main.py novo."""
import contextlib
import io
import random
import unittest

import vgc_ai.engine.items  # noqa: F401
from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.bridge.policy import (HeuristicPolicy, Policy, RandomPolicy, expected_damage_fraction,
                                  make_policy, score_move)
from vgc_ai.bridge.runner import play_match, run_series
from vgc_ai.engine.actions import legal_actions
from vgc_ai.engine.turn import Action


def hit(name, type_="Normal", cat="Physical", bp=60, **kw):
    return move(name, type_, cat, bp, accuracy=kw.pop("accuracy", True), **kw)


def status(name, **kw):
    return move(name, "Normal", "Status", 0, accuracy=True, **kw)


def fighter(name, moves, types=("Water",), **kw):
    p = mk(name, types=types, **kw)
    p.moves = moves
    return p


class TestInterface(unittest.TestCase):
    def test_base_policy_is_abstract_but_selects_team(self):
        pol = Policy()
        with self.assertRaises(NotImplementedError):
            pol.choose_actions(None, 0)
        self.assertEqual(pol.select_team([1, 2, 3, 4, 5, 6], 4), [1, 2, 3, 4])

    def test_make_policy(self):
        self.assertIsInstance(make_policy("random", random.Random(1)), RandomPolicy)
        self.assertIsInstance(make_policy("heuristic"), HeuristicPolicy)
        with self.assertRaises(ValueError):
            make_policy("nope")


class TestRandomPolicy(unittest.TestCase):
    def build(self):
        a1 = fighter("A1", [hit("Tackle"), hit("Ember", "Fire", "Special")])
        a2 = fighter("A2", [hit("Slam"), status("Growl", target="allAdjacentFoes")])
        r = fighter("R", [hit("Peck")])
        f1, f2 = fighter("F1", [hit("Tackle")]), fighter("F2", [hit("Tackle")])
        return battle([a1, a2, r], [f1, f2], rng=FixedRng(1, roll=0), active=2), a1, a2

    def test_one_legal_action_per_active_pokemon(self):
        b, a1, a2 = self.build()
        acts = RandomPolicy(random.Random(3)).choose_actions(b, 0)
        self.assertEqual([a.pokemon for a in acts], [a1, a2])
        for act in acts:
            self.assertIn(act.kind, ("move", "switch"))

    def test_partners_never_switch_to_the_same_reserve(self):
        for seed in range(40):
            b, a1, a2 = self.build()
            acts = RandomPolicy(random.Random(seed), switch_chance=1.0).choose_actions(b, 0)
            targets = [a.switch_to for a in acts if a.kind == "switch"]
            self.assertEqual(len(targets), len({id(t) for t in targets}))

    def test_deterministic_with_the_same_seed(self):
        b, _, _ = self.build()
        one = [(a.kind, getattr(a.move, "id", None), a.terastallize) for a in RandomPolicy(random.Random(9)).choose_actions(b, 0)]
        two = [(a.kind, getattr(a.move, "id", None), a.terastallize) for a in RandomPolicy(random.Random(9)).choose_actions(b, 0)]
        self.assertEqual(one, two)

    def test_select_team_picks_a_subset(self):
        pool = list(range(6))
        picked = RandomPolicy(random.Random(1)).select_team(pool, 4)
        self.assertEqual(len(picked), 4)
        self.assertTrue(set(picked) <= set(pool))


class TestExpectedDamage(unittest.TestCase):
    def setUp(self):
        self.atk = fighter("A", [], types=("Normal",))
        self.grass = mk("G", types=("Grass",), hp=300)
        self.water = mk("W", types=("Water",), hp=300)
        self.b = battle([self.atk], [self.grass], rng=FixedRng(0))

    def test_type_effectiveness_orders_damage(self):
        fire = hit("Ember", "Fire", "Special", 60)
        se = expected_damage_fraction(self.b, self.atk, self.grass, fire)
        neutral = expected_damage_fraction(self.b, self.atk, self.grass, hit("Tackle", "Normal", "Special", 60))
        resisted = expected_damage_fraction(self.b, self.atk, self.water, fire)
        self.assertGreater(se, neutral)
        self.assertGreater(neutral, resisted)

    def test_stab_accuracy_and_status(self):
        neutral = mk("N", types=("Normal",), hp=300)
        stab = expected_damage_fraction(self.b, self.atk, neutral, hit("Tackle", "Normal", "Special", 60))
        plain = expected_damage_fraction(self.b, self.atk, neutral, hit("Surf", "Water", "Special", 60))
        self.assertAlmostEqual(stab / plain, 1.5, places=1)       # STAB do Normal
        sure = expected_damage_fraction(self.b, self.atk, self.grass, hit("Sure", "Normal", "Special", 60))
        shaky = expected_damage_fraction(self.b, self.atk, self.grass,
                                         hit("Shaky", "Normal", "Special", 60, accuracy=50))
        self.assertAlmostEqual(shaky, sure / 2, places=6)
        self.assertEqual(expected_damage_fraction(self.b, self.atk, self.grass, status("Growl")), 0.0)

    def test_capped_by_remaining_hp_and_fixed_damage(self):
        self.grass.hp = 10
        frac = expected_damage_fraction(self.b, self.atk, self.grass, hit("Big", "Normal", "Special", 200))
        self.assertAlmostEqual(frac, 10 / 300)
        self.grass.hp = 300
        sw = hit("Seismic Toss", "Fighting", bp=0, damage_fixed="level")
        self.assertAlmostEqual(expected_damage_fraction(self.b, self.atk, self.grass, sw), 50 / 300)

    def test_evaluation_has_no_side_effects(self):
        d = mk("D", types=("Grass",), item="Occa Berry", hp=300)
        b = battle([self.atk], [d], rng=random.Random(5))
        before = (b.rng.getstate(), d.hp, d.item, len(b.logs), dict(d.boosts))
        for m in (hit("Ember", "Fire", "Special", 120), hit("Slash"), status("Growl")):
            expected_damage_fraction(b, self.atk, d, m)
        self.assertEqual(before, (b.rng.getstate(), d.hp, d.item, len(b.logs), dict(d.boosts)))


class TestHeuristicChoices(unittest.TestCase):
    def choose(self, b, side=0):
        return HeuristicPolicy().choose_actions(b, side)

    def test_prefers_super_effective_move(self):
        a = fighter("A", [hit("Surf", "Water", "Special", 60), hit("Ember", "Fire", "Special", 60)], types=("Normal",))
        f = mk("F", types=("Grass",), hp=300)
        act = self.choose(battle([a], [f], rng=FixedRng(0)))[0]
        self.assertEqual(act.move.id, "ember")

    def test_heals_when_low_and_attacks_when_healthy(self):
        a = fighter("A", [hit("Tackle", bp=40), status("Recover", target="self", heal=[1, 2])], hp=200)
        f = mk("F", hp=900)
        b = battle([a], [f], rng=FixedRng(0))
        self.assertEqual(self.choose(b)[0].move.id, "tackle")
        a.hp = 30
        self.assertEqual(self.choose(b)[0].move.id, "recover")

    def test_never_picks_the_ally_as_target_of_an_attack(self):
        a1 = fighter("A1", [hit("Slam", bp=100)])
        a2 = fighter("A2", [hit("Tackle", bp=40)])
        f1, f2 = mk("F1", hp=300), mk("F2", hp=300)
        b = battle([a1, a2], [f1, f2], rng=FixedRng(0), active=2)
        for act in self.choose(b):
            self.assertIn(act.target, (f1, f2))

    def test_switches_when_no_move_does_anything(self):
        a = fighter("A", [hit("Tackle"), hit("Slam")], types=("Normal",))
        reserve = fighter("R", [hit("Shadow Ball", "Ghost", "Special", 80)], types=("Ghost",))
        ghost = mk("G", types=("Ghost",), hp=300)
        b = battle([a, reserve], [ghost], rng=FixedRng(0))
        act = self.choose(b)[0]
        self.assertEqual((act.kind, act.switch_to), ("switch", reserve))

    def test_stays_in_when_a_move_works(self):
        a = fighter("A", [hit("Tackle", bp=80)])
        reserve = fighter("R", [hit("Slam", bp=100)])
        b = battle([a, reserve], [mk("F", hp=300)], rng=FixedRng(0))
        self.assertEqual(self.choose(b)[0].kind, "move")

    def test_terastallizes_only_when_the_best_move_matches_the_tera_type(self):
        a = fighter("A", [hit("Ember", "Fire", "Special", 90), hit("Tackle", bp=30)], types=("Normal",))
        a.tera_type = "Fire"
        f = mk("F", types=("Grass",), hp=300)
        self.assertTrue(self.choose(battle([a], [f], rng=FixedRng(0)))[0].terastallize)
        a2 = fighter("A2", [hit("Ember", "Fire", "Special", 90)], types=("Normal",))
        a2.tera_type = "Water"
        self.assertFalse(self.choose(battle([a2], [mk("F2", types=("Grass",), hp=300)], rng=FixedRng(0)))[0].terastallize)

    def test_choose_actions_does_not_change_the_battle(self):
        a = fighter("A", [hit("Ember", "Fire", "Special", 90), hit("Tackle")], types=("Normal",))
        a.tera_type = "Fire"
        d = mk("D", types=("Grass",), item="Occa Berry", hp=300)
        b = battle([a], [d], rng=random.Random(2))
        before = (b.rng.getstate(), a.hp, d.hp, d.item, len(b.logs), a.pp)
        self.choose(b)
        self.assertEqual(before, (b.rng.getstate(), a.hp, d.hp, d.item, len(b.logs), a.pp))

    def test_replacement_picks_the_best_matchup(self):
        weak = fighter("Weak", [hit("Surf", "Water", "Special", 60)])
        strong = fighter("Strong", [hit("Ember", "Fire", "Special", 60)])
        grass = mk("F", types=("Grass",), hp=300)
        b = battle([mk("X"), weak, strong], [grass], rng=FixedRng(0))
        chosen = HeuristicPolicy().choose_replacement(b, 0, 0, [weak, strong])
        self.assertIs(chosen, strong)

    def test_score_move_penalizes_hitting_the_ally(self):
        a1 = fighter("A1", [hit("Slam", bp=100)])
        a2 = mk("A2", hp=300)
        f = mk("F1", hp=300)
        b = battle([a1, a2], [f, mk("F2")], rng=FixedRng(0), active=2)
        acts = [a for a in legal_actions(b, a1, include_tera=False) if a.kind == "move"]
        by_target = {a.target.name: score_move(b, a1, a) for a in acts}
        self.assertLess(by_target["A2"], 0)
        self.assertGreater(by_target["F1"], 0)


class TestRunner(unittest.TestCase):
    def test_play_match_finishes_and_is_deterministic(self):
        def run():
            return play_match((HeuristicPolicy(), RandomPolicy(random.Random(4))), seed=21, format="singles")
        a, b = run(), run()
        self.assertTrue(a.finished)
        self.assertIn(a.winner, (0, 1, -1))
        self.assertEqual((a.winner, a.turns, a.teams), (b.winner, b.turns, b.teams))

    def test_bring_is_honored(self):
        res = play_match((HeuristicPolicy(), HeuristicPolicy()), seed=3, format="doubles", pool_size=6, bring=4)
        self.assertEqual([len(t) for t in res.teams], [4, 4])

    def test_doubles_match_runs(self):
        res = play_match((RandomPolicy(random.Random(1)), RandomPolicy(random.Random(2))), seed=8, format="doubles")
        self.assertTrue(res.finished)

    def test_series_tally_and_side_swap(self):
        out = run_series(lambda rng: HeuristicPolicy(), lambda rng: RandomPolicy(rng), 6, seed=50, format="singles")
        self.assertEqual(out["a"] + out["b"] + out["draws"] + out["unfinished"], 6)

    def test_heuristic_beats_random(self):
        for fmt in ("singles", "doubles"):
            out = run_series(lambda rng: HeuristicPolicy(), lambda rng: RandomPolicy(rng), 16, seed=100, format=fmt)
            self.assertGreater(out["a"], out["b"], (fmt, out))


class TestMain(unittest.TestCase):
    def test_default_runs_the_engine(self):
        import main as entry
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            tally = entry.main(["--battles", "2", "--format", "singles", "--p1", "random", "--p2", "random"])
        self.assertEqual(tally["matches"], 2)
        self.assertIn("vitórias", buf.getvalue())

    def test_unknown_policy_is_reported(self):
        import main as entry
        with self.assertRaises(ValueError):
            with contextlib.redirect_stdout(io.StringIO()):
                entry.main(["--battles", "1", "--p1", "nope"])

    def test_parser_defaults_and_legacy_flag(self):
        import main as entry
        args = entry.build_parser().parse_args([])
        self.assertEqual((args.format, args.p1, args.p2, args.legacy), ("doubles", "heuristic", "random", False))
        self.assertTrue(entry.build_parser().parse_args(["--legacy"]).legacy)

    def test_importing_main_does_not_load_the_legacy_stack(self):
        import sys
        import main  # noqa: F401
        self.assertNotIn("tensorflow", sys.modules)
        self.assertNotIn("firebase_admin", sys.modules)


if __name__ == "__main__":
    unittest.main()
