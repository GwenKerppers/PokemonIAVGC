"""legal_actions: golpes com PP e alvos, Struggle, trava, golpe obrigatório, trocas e Tera."""
import unittest

import vgc_ai.engine.items  # noqa: F401
from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine.actions import (legal_actions, legal_replacements, move_targets, pp_left,
                                   struggle_move, usable_moves)
from vgc_ai.engine.executor import use_move
from vgc_ai.engine.turn import run_turn


def hit(name, type_="Normal", cat="Physical", bp=60, **kw):
    return move(name, type_, cat, bp, accuracy=kw.pop("accuracy", True), **kw)


def status(name, **kw):
    return move(name, "Normal", "Status", 0, accuracy=True, **kw)


def team_member(name="P", moves=None, **kw):
    p = mk(name, **kw)
    p.moves = moves if moves is not None else [hit("Tackle", pp=35), hit("Ember", "Fire", "Special", 40, pp=25),
                                               status("Growl", target="allAdjacentFoes"), status("Rest", target="self")]
    return p


def kinds(actions):
    return [(a.kind, getattr(a.move, "id", None) or getattr(a.switch_to, "name", None), a.terastallize) for a in actions]


class TestMoves(unittest.TestCase):
    def test_one_action_per_move_in_singles(self):
        p = team_member()
        b = battle([p], [mk("F")])
        acts = legal_actions(b, p, include_tera=False)
        self.assertEqual([a.move.id for a in acts], ["tackle", "ember", "growl", "rest"])
        self.assertTrue(all(a.kind == "move" and not a.terastallize for a in acts))

    def test_tera_variants_only_when_available(self):
        p = team_member()
        p.tera_type = "Fire"
        b = battle([p], [mk("F")])
        acts = legal_actions(b, p)
        self.assertEqual(sum(a.terastallize for a in acts), 4)
        b.terastallize(p)
        self.assertFalse(any(a.terastallize for a in legal_actions(b, p)))
        q = team_member("Q")
        self.assertFalse(any(a.terastallize for a in legal_actions(battle([q], [mk("F2")]), q)))

    def test_moves_without_pp_are_excluded(self):
        p = team_member()
        b = battle([p], [mk("F")])
        p.pp = {"tackle": 0, "ember": 3, "growl": 0}
        self.assertEqual([m.id for m in usable_moves(b, p)], ["ember", "rest"])
        self.assertEqual(pp_left(p, p.moves[3]), 5)                       # sem entrada: PP base do golpe

    def test_struggle_when_nothing_is_usable(self):
        p = team_member(moves=[hit("Tackle", pp=1)])
        b = battle([p], [mk("F")])
        p.pp = {"tackle": 0}
        acts = legal_actions(b, p, include_tera=False)
        self.assertEqual([a.move.id for a in acts], ["struggle"])
        s = struggle_move(b)
        self.assertTrue(s.struggle_recoil)

    def test_struggle_actually_runs(self):
        p, d = team_member(moves=[hit("Tackle", pp=1)], hp=400), mk("D", hp=900)
        b = battle([p], [d], rng=FixedRng(1, roll=0))
        p.pp = {"tackle": 0}
        act = legal_actions(b, p, include_tera=False)[0]
        use_move(b, p, act.move)
        self.assertLess(d.hp, 900)
        self.assertEqual(p.hp, 300)                                       # recuo de 1/4

    def test_disabled_moves_are_excluded(self):
        p = team_member()
        p.item = "choicescarf"
        b = battle([p], [mk("F")], rng=FixedRng(1, roll=0))
        use_move(b, p, p.moves[0])
        self.assertEqual([a.move.id for a in legal_actions(b, p, include_tera=False)], ["tackle"])

    def test_assault_vest_removes_status_moves(self):
        p = team_member()
        p.item = "assaultvest"
        b = battle([p], [mk("F")])
        self.assertEqual([a.move.id for a in legal_actions(b, p, include_tera=False)], ["tackle", "ember"])

    def test_taunt_removes_status_moves(self):
        p = team_member()
        b = battle([p], [mk("F")])
        b.add_volatile(p, "taunt", source=b.sides[1].active[0], effect="taunt")
        ids = [a.move.id for a in legal_actions(b, p, include_tera=False)]
        self.assertNotIn("growl", ids)
        self.assertIn("tackle", ids)


class TestForcedMoves(unittest.TestCase):
    def test_locked_move_is_the_only_action_and_cannot_switch(self):
        p, r = team_member(), mk("R")
        b = battle([p, r], [mk("F")])
        p.volatiles["lockedmove"] = {"turns": 2, "move": "ember"}
        acts = legal_actions(b, p, include_tera=False)
        self.assertEqual(kinds(acts), [("move", "ember", False)])

    def test_two_turn_move_in_progress(self):
        p = team_member(moves=[hit("Solar Beam", "Grass", "Special", 120), hit("Tackle")])
        b = battle([p, mk("R")], [mk("F")])
        p.volatiles["twoturnmove"] = {"turns": 1, "move": "solarbeam"}
        self.assertEqual([a.move.id for a in legal_actions(b, p, include_tera=False)], ["solarbeam"])

    def test_encore(self):
        p = team_member()
        b = battle([p], [mk("F")])
        p.volatiles["encore"] = {"turns": 3, "move": "growl"}
        self.assertEqual([a.move.id for a in legal_actions(b, p, include_tera=False)], ["growl"])


class TestSwitches(unittest.TestCase):
    def test_switch_to_each_healthy_reserve(self):
        p, r1, r2, dead = team_member(), mk("R1"), mk("R2"), mk("Dead")
        dead.fainted, dead.hp = True, 0
        b = battle([p, r1, r2, dead], [mk("F")])
        sw = [a for a in legal_actions(b, p) if a.kind == "switch"]
        self.assertEqual([a.switch_to.name for a in sw], ["R1", "R2"])

    def test_trapped_pokemon_cannot_switch(self):
        p, r = team_member(), mk("R")
        foe = mk("Trapper", ability="Arena Trap")
        b = battle([p, r], [foe])
        self.assertFalse(any(a.kind == "switch" for a in legal_actions(b, p)))
        ghost = team_member("Ghost", types=("Ghost",))
        b2 = battle([ghost, mk("R2")], [mk("Trapper2", ability="Arena Trap")])
        self.assertTrue(any(a.kind == "switch" for a in legal_actions(b2, ghost)))

    def test_partner_switch_targets_are_excluded(self):
        a1, a2, r1, r2 = team_member("A1"), team_member("A2"), mk("R1"), mk("R2")
        b = battle([a1, a2, r1, r2], [mk("F1"), mk("F2")], active=2)
        first = [x for x in legal_actions(b, a1) if x.kind == "switch"]
        self.assertEqual({x.switch_to.name for x in first}, {"R1", "R2"})
        second = [x for x in legal_actions(b, a2, taken_switches=[r1]) if x.kind == "switch"]
        self.assertEqual({x.switch_to.name for x in second}, {"R2"})

    def test_no_reserves_no_switches(self):
        p = team_member()
        b = battle([p], [mk("F")])
        self.assertFalse(any(a.kind == "switch" for a in legal_actions(b, p)))

    def test_replacements(self):
        p, r = team_member(), mk("R")
        b = battle([p, r], [mk("F")])
        self.assertEqual([q.name for q in legal_replacements(b, b.sides[0])], ["R"])


class TestTargets(unittest.TestCase):
    def setUp(self):
        self.a1, self.a2 = team_member("A1"), team_member("A2")
        self.f1, self.f2 = mk("F1"), mk("F2")
        self.b = battle([self.a1, self.a2], [self.f1, self.f2], active=2)

    def targets(self, target_kind):
        return move_targets(self.b, self.a1, hit("M", target=target_kind))

    def test_normal_can_hit_foes_and_ally(self):
        self.assertEqual({t.name for t in self.targets("normal")}, {"F1", "F2", "A2"})

    def test_adjacent_foe_only_foes(self):
        self.assertEqual({t.name for t in self.targets("adjacentFoe")}, {"F1", "F2"})

    def test_ally_and_self_targets(self):
        self.assertEqual([t.name for t in self.targets("adjacentAlly")], ["A2"])
        self.assertEqual({t.name for t in self.targets("adjacentAllyOrSelf")}, {"A2", "A1"})

    def test_no_choice_targets(self):
        for kind in ("self", "allAdjacentFoes", "allAdjacent", "all", "foeSide", "allySide", "randomNormal"):
            self.assertEqual(self.targets(kind), [None], kind)

    def test_fainted_foe_is_not_a_target(self):
        self.f2.fainted, self.f2.hp = True, 0
        self.assertEqual({t.name for t in self.targets("normal")}, {"F1", "A2"})

    def test_ally_move_without_ally_has_a_single_no_target_action(self):
        p = team_member()
        b = battle([p], [mk("F")])
        self.assertEqual(move_targets(b, p, hit("Helping Hand", target="adjacentAlly")), [None])

    def test_one_action_per_target_in_doubles(self):
        acts = legal_actions(self.b, self.a1, include_tera=False)
        tackle = [a for a in acts if a.move.id == "tackle"]
        self.assertEqual({a.target.name for a in tackle}, {"F1", "F2", "A2"})
        growl = [a for a in acts if a.move.id == "growl"]
        self.assertEqual(len(growl), 1)


class TestEveryActionRuns(unittest.TestCase):
    def test_all_legal_actions_execute_in_a_turn(self):
        for kind in range(3):
            a1, a2, r = team_member("A1"), team_member("A2"), team_member("R")
            b = battle([a1, a2, r], [team_member("F1"), team_member("F2"), team_member("R2")],
                       rng=FixedRng(1, roll=0), active=2)
            b.begin_turn()
            acts = [legal_actions(b, a1)[kind], legal_actions(b, a2, taken_switches=[])[kind]]
            if acts[0].kind == "switch" and acts[1].kind == "switch" and acts[0].switch_to is acts[1].switch_to:
                continue
            run_turn(b, acts)


if __name__ == "__main__":
    unittest.main()
