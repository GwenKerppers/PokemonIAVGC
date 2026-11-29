"""Codificação para IA: espaço de ações com máscara e vetor de observação."""
import math
import random
import unittest

import vgc_ai.engine.items  # noqa: F401
from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.engine import catalog
from vgc_ai.engine.actions import legal_actions
from vgc_ai.engine.battle import Battle
from vgc_ai.engine.executor import use_move
from vgc_ai.engine.observe import (ACTION_SIZE, MOVE_ACTIONS, OBS_SIZE, decode_action, encode_action,
                                   feature_names, legal_mask, observe, reserve_list, target_code)
from vgc_ai.engine.teams import TYPES, TeamGenerator
from vgc_ai.engine.turn import run_turn


def hit(name, type_="Normal", cat="Physical", bp=60, **kw):
    return move(name, type_, cat, bp, accuracy=kw.pop("accuracy", True), **kw)


def status(name, **kw):
    return move(name, "Normal", "Status", 0, accuracy=True, **kw)


def mon(name, moves=None, **kw):
    p = mk(name, **kw)
    p.moves = moves if moves is not None else [hit("Tackle", pp=35), hit("Ember", "Fire", "Special", 40, pp=25),
                                               status("Growl", target="allAdjacentFoes"), status("Rest", target="self")]
    return p


class TestShape(unittest.TestCase):
    def test_sizes_and_names(self):
        self.assertEqual(ACTION_SIZE, 37)
        self.assertEqual(MOVE_ACTIONS, 32)
        self.assertEqual(len(feature_names()), OBS_SIZE)
        self.assertEqual(len(set(feature_names())), OBS_SIZE)               # nomes únicos

    def test_observation_has_the_declared_size_and_range(self):
        a, f = mon("A"), mon("F")
        b = battle([a, mon("R")], [f], rng=FixedRng(1))
        vec = observe(b, 0, a)
        self.assertEqual(len(vec), OBS_SIZE)
        self.assertTrue(all(math.isfinite(x) and -1.0 <= x <= 1.0 for x in vec))


class TestActionCodes(unittest.TestCase):
    def setUp(self):
        self.a1, self.a2 = mon("A1"), mon("A2")
        self.f1, self.f2 = mon("F1"), mon("F2")
        self.r1, self.r2 = mon("R1"), mon("R2")
        self.b = battle([self.a1, self.a2, self.r1, self.r2], [self.f1, self.f2], rng=FixedRng(1, roll=0), active=2)

    def by_move(self, p, move_id, target=None, tera=False):
        for a in legal_actions(self.b, p):
            if a.kind == "move" and a.move.id == move_id and a.target is target and a.terastallize == tera:
                return a
        raise AssertionError("ação não encontrada")

    def test_target_codes(self):
        self.assertEqual(target_code(self.a1, self.f1), 0)
        self.assertEqual(target_code(self.a1, self.f2), 1)
        self.assertEqual(target_code(self.a1, self.a2), 2)
        self.assertEqual(target_code(self.a1, None), 3)
        self.assertEqual(target_code(self.a1, self.a1), 3)

    def test_move_index_layout(self):
        self.assertEqual(encode_action(self.b, self.a1, self.by_move(self.a1, "tackle", self.f1)), 0 * 8 + 0 * 2)
        self.assertEqual(encode_action(self.b, self.a1, self.by_move(self.a1, "tackle", self.f2)), 0 * 8 + 1 * 2)
        self.assertEqual(encode_action(self.b, self.a1, self.by_move(self.a1, "tackle", self.a2)), 0 * 8 + 2 * 2)
        self.assertEqual(encode_action(self.b, self.a1, self.by_move(self.a1, "ember", self.f2)), 1 * 8 + 1 * 2)
        self.assertEqual(encode_action(self.b, self.a1, self.by_move(self.a1, "growl")), 2 * 8 + 3 * 2)
        self.assertEqual(encode_action(self.b, self.a1, self.by_move(self.a1, "rest")), 3 * 8 + 3 * 2)

    def test_tera_bit(self):
        self.a1.tera_type = "Fire"
        act = self.by_move(self.a1, "ember", self.f1, tera=True)
        self.assertEqual(encode_action(self.b, self.a1, act), 1 * 8 + 0 * 2 + 1)

    def test_switch_index_is_the_reserve_position(self):
        sw = [a for a in legal_actions(self.b, self.a1) if a.kind == "switch"]
        self.assertEqual([encode_action(self.b, self.a1, a) for a in sw], [32, 33])
        self.assertEqual(reserve_list(self.b.sides[0]), [self.r1, self.r2])

    def test_struggle_uses_slot_zero(self):
        p = mon("S", moves=[hit("Tackle", pp=1)])
        b = battle([p], [mon("F")], rng=FixedRng(1))
        p.pp = {"tackle": 0}
        mask, by_index = legal_mask(b, p, include_tera=False)
        self.assertEqual(sum(mask), 1)
        (idx,) = by_index
        self.assertEqual(by_index[idx].move.id, "struggle")
        self.assertEqual(idx, 0 * 8 + 3 * 2 + 0)                       # slot 0, sem escolha de alvo (código 3)

    def test_mask_decode_roundtrip_and_no_collisions(self):
        mask, by_index = legal_mask(self.b, self.a1)
        actions = legal_actions(self.b, self.a1)
        self.assertEqual(sum(mask), len(actions))                      # nenhuma colisão de índices
        for idx, a in by_index.items():
            self.assertEqual(mask[idx], 1)
            self.assertIs(decode_action(by_index, idx), a)
        with self.assertRaises(KeyError):
            decode_action(by_index, 36)

    def test_taken_switches_are_masked(self):
        mask, _ = legal_mask(self.b, self.a2, taken_switches=[self.r1])
        self.assertEqual((mask[32], mask[33]), (0, 1))


class TestObservationContent(unittest.TestCase):
    def names_at(self, vec):
        return dict(zip(feature_names(), vec))

    def test_hp_types_status_and_boosts(self):
        a = mon("A", types=("Fire", "Flying"), hp=200)
        f = mon("F", types=("Water",), hp=200)
        a.hp = 50
        a.boosts["atk"] = 2
        a.boosts["spe"] = -6
        b = battle([a], [f], rng=FixedRng(1))
        b.set_status(a, "par")
        v = self.names_at(observe(b, 0, a))
        self.assertEqual(v["ativo.presente"], 1.0)
        self.assertAlmostEqual(v["ativo.hp"], 0.25)
        self.assertEqual((v["ativo.tipo.Fire"], v["ativo.tipo.Flying"], v["ativo.tipo.Water"]), (1.0, 1.0, 0.0))
        self.assertAlmostEqual(v["ativo.estagio.atk"], 2 / 6)
        self.assertEqual(v["ativo.estagio.spe"], -1.0)
        self.assertEqual((v["ativo.status.par"], v["ativo.status.brn"]), (1.0, 0.0))
        self.assertEqual(v["adv0.tipo.Water"], 1.0)
        self.assertEqual(v["adv1.presente"], 0.0)                       # singles: segundo adversário vazio
        self.assertEqual(v["aliado.presente"], 0.0)

    def test_field_and_side_conditions(self):
        a, f = mon("A"), mon("F")
        b = battle([a], [f], rng=FixedRng(1))
        b.set_weather("raindance", effect="t")
        b.set_terrain("grassyterrain", effect="t")
        b.pseudo_weather["trickroom"] = {"turns": 3}
        b.add_side_condition(b.sides[0], "reflect", source=a)
        b.add_side_condition(b.sides[1], "stealthrock", source=a)
        b.add_side_condition(b.sides[1], "spikes", source=a)
        b.add_side_condition(b.sides[1], "spikes", source=a)
        v = self.names_at(observe(b, 0, a))
        self.assertEqual((v["clima.raindance"], v["clima.sunnyday"]), (1.0, 0.0))
        self.assertEqual(v["terreno.grassyterrain"], 1.0)
        self.assertEqual(v["trickroom"], 1.0)
        self.assertEqual(v["meu_lado.reflect"], 1.0)
        self.assertEqual(v["lado_adv.reflect"], 0.0)
        self.assertEqual(v["lado_adv.stealthrock"], 1.0)
        self.assertAlmostEqual(v["lado_adv.spikes"], 2 / 3)

    def test_move_block_and_expected_damage(self):
        a = mon("A", moves=[hit("Ember", "Fire", "Special", 90, pp=25, priority=1), status("Growl")], types=("Normal",))
        f = mon("F", types=("Grass",), hp=300)
        b = battle([a], [f], rng=FixedRng(1))
        v = self.names_at(observe(b, 0, a))
        self.assertEqual(v["golpe0.usavel"], 1.0)
        self.assertEqual(v["golpe0.tipo.Fire"], 1.0)
        self.assertAlmostEqual(v["golpe0.poder"], 0.6)
        self.assertEqual(v["golpe0.cat.Special"], 1.0)
        self.assertAlmostEqual(v["golpe0.prioridade"], 1 / 3)
        self.assertGreater(v["golpe0.dano_foe0"], 0.0)
        self.assertEqual(v["golpe0.dano_foe1"], 0.0)
        self.assertEqual(v["golpe1.cat.Status"], 1.0)
        self.assertEqual(v["golpe1.dano_foe0"], 0.0)
        self.assertEqual(v["golpe2.usavel"], 0.0)                       # slot vazio

    def test_pp_and_disabled_moves_are_reflected(self):
        a = mon("A", moves=[hit("Tackle", pp=10), hit("Ember", "Fire", "Special", 40, pp=10)])
        b = battle([a], [mon("F")], rng=FixedRng(1))
        a.pp = {"tackle": 0, "ember": 5}
        v = self.names_at(observe(b, 0, a))
        self.assertEqual((v["golpe0.usavel"], v["golpe0.pp"]), (0.0, 0.0))
        self.assertEqual((v["golpe1.usavel"], v["golpe1.pp"]), (1.0, 0.5))

    def test_reserves_and_tera_availability(self):
        a, r1, r2 = mon("A"), mon("R1", types=("Grass",), hp=200), mon("R2")
        a.tera_type = "Dragon"
        r2.fainted, r2.hp = True, 0
        r1.hp = 100
        b = battle([a, r1, r2], [mon("F")], rng=FixedRng(1))
        v = self.names_at(observe(b, 0, a))
        self.assertEqual((v["reserva0.viva"], v["reserva0.hp"], v["reserva0.tipo.Grass"]), (1.0, 0.5, 1.0))
        self.assertEqual(v["reserva1.viva"], 0.0)
        self.assertEqual(v["reserva2.viva"], 0.0)                       # sem reserva nesse índice
        self.assertEqual(v["ativo.tera_tipo.Dragon"], 1.0)
        self.assertEqual(v["tera_disponivel.meu"], 1.0)
        b.sides[0].tera_used = True
        self.assertEqual(self.names_at(observe(b, 0, a))["tera_disponivel.meu"], 0.0)

    def test_terastallized_pokemon_shows_its_tera_type(self):
        a = mon("A", types=("Water",))
        a.tera_type = "Fire"
        b = battle([a], [mon("F")], rng=FixedRng(1))
        b.terastallize(a)
        v = self.names_at(observe(b, 0, a))
        self.assertEqual((v["ativo.terastalizado"], v["ativo.tipo.Fire"], v["ativo.tipo.Water"]), (1.0, 1.0, 0.0))
        self.assertEqual(v["ativo.tera_tipo.Fire"], 0.0)                # já revelado, não é mais "secreto"

    def test_observation_is_perspective_dependent(self):
        a, f = mon("A", types=("Fire",)), mon("F", types=("Water",))
        b = battle([a], [f], rng=FixedRng(1))
        mine, theirs = observe(b, 0, a), observe(b, 1, f)
        self.assertNotEqual(mine, theirs)
        self.assertEqual(self.names_at(theirs)["ativo.tipo.Water"], 1.0)

    def test_changes_when_hp_changes_and_has_no_side_effects(self):
        a, f = mon("A"), mon("F", hp=300, item="Occa Berry")
        b = battle([a], [f], rng=random.Random(4))
        before_state = (b.rng.getstate(), len(b.logs), f.item, f.hp, dict(a.boosts))
        v1 = observe(b, 0, a)
        self.assertEqual(before_state, (b.rng.getstate(), len(b.logs), f.item, f.hp, dict(a.boosts)))
        f.hp = 100
        self.assertNotEqual(v1, observe(b, 0, a))


class TestEndToEndWithRandomBattles(unittest.TestCase):
    """Propriedade: em batalhas reais, todo índice legal decodifica e a observação é válida."""

    def play(self, seed, active):
        rng = random.Random(seed)
        gen = TeamGenerator(random.Random(seed))
        b = Battle(gen.team(4), gen.team(4), active_count=active, rng=random.Random(seed + 7))
        b.catalog_moves = catalog.load_moves()
        b.start()
        checked = 0
        for _ in range(60):
            b.begin_turn()
            actions = []
            for si, side in enumerate(b.sides):
                taken = []
                for p in side.active:
                    if p is None or p.fainted or not p.moves:
                        continue
                    mask, by_index = legal_mask(b, p, taken_switches=taken)
                    legal = legal_actions(b, p, taken_switches=taken)
                    self.assertEqual(sum(mask), len(legal))
                    self.assertGreater(sum(mask), 0)
                    vec = observe(b, si, p)
                    self.assertEqual(len(vec), OBS_SIZE)
                    self.assertTrue(all(math.isfinite(x) and -1.0 <= x <= 1.0 for x in vec))
                    idx = rng.choice([i for i, m in enumerate(mask) if m])
                    choice = decode_action(by_index, idx)
                    if choice.kind == "switch":
                        taken.append(choice.switch_to)
                    actions.append(choice)
                    checked += 1
            res = run_turn(b, actions)
            if res.winner is not None:
                break
            for si, slot in res.needs_switch:
                side = b.sides[si]
                options = b.available_switches(side)
                if options and (side.active[slot] is None or side.active[slot].fainted):
                    b.replace_fainted(side, slot, rng.choice(options))
        return checked

    def test_singles_and_doubles(self):
        total = sum(self.play(seed, active) for seed in range(6) for active in (1, 2))
        self.assertGreater(total, 150)


if __name__ == "__main__":
    unittest.main()
