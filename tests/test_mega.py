"""Mega Evolution (Pokémon Champions): dados da forma, regras do ruleset, efeitos, ordem no turno e ações."""
import random
import unittest

import vgc_ai.engine.items  # noqa: F401
from tests.helpers import FixedRng, battle, mk, move
from vgc_ai.bridge.policy import HeuristicPolicy, RandomPolicy
from vgc_ai.engine import catalog
from vgc_ai.engine.actions import legal_actions
from vgc_ai.engine.megas import MegaForme, attach_mega, mega_forme_for
from vgc_ai.engine.observe import encode_action, feature_names, legal_mask, observe
from vgc_ai.engine.rules import CHAMPIONS, GEN9, Rules, current_rules, rules_for
from vgc_ai.engine.simulate import random_actions
from vgc_ai.engine.stats import compute_stats
from vgc_ai.engine.turn import Action, run_turn

MEGA_BASE = {"hp": 65, "atk": 154, "def": 60, "spa": 75, "spd": 60, "spe": 151}      # Mega Absol Z


def hit(name="Hit", bp=60, **kw):
    return move(name, "Normal", "Physical", bp, accuracy=kw.pop("accuracy", True), **kw)


def M(name="Absol", stone="absolitez", mega_ability="sharpness", types=("Dark",), **kw):
    """Pokémon que segura a Mega Stone de sua forma Mega."""
    p = mk(name, types=types, item=stone, **kw)
    p.moves = [hit("Slam")]
    p.mega = MegaForme(species=name + "-Mega", stone=stone, types=("Dark", "Ghost"), base_stats=dict(MEGA_BASE),
                       ability=mega_ability, weight=490)
    return p


def champions_battle(p1, p2, rng=None, active=1):
    b = battle(p1, p2, rng=rng or FixedRng(0, roll=0), active=active)
    b.rules = CHAMPIONS
    return b


class TestRules(unittest.TestCase):
    def test_rulesets(self):
        self.assertEqual((GEN9.terastallization, GEN9.mega_evolution), (True, False))
        self.assertEqual((CHAMPIONS.terastallization, CHAMPIONS.mega_evolution), (False, True))
        self.assertIs(rules_for("champions"), CHAMPIONS)
        with self.assertRaises(ValueError):
            rules_for("inexistente")

    def test_battle_uses_the_active_catalog_ruleset(self):
        self.assertIs(current_rules(), GEN9)
        self.assertIs(battle(mk("A"), mk("B")).rules, GEN9)
        with catalog.using_ruleset("champions"):
            self.assertIs(battle(mk("A"), mk("B")).rules, CHAMPIONS)

    def test_gen9_has_no_mega_and_champions_has_no_tera(self):
        a = M()
        a.tera_type = "Fire"
        b = battle([a], [mk("D")])
        self.assertFalse(b.can_mega_evolve(a))
        self.assertTrue(M().mega is not None)
        c = champions_battle([a], [mk("D")])
        self.assertTrue(c.can_mega_evolve(a))
        self.assertFalse(c.can_terastallize(a))
        plain = mk("P")
        plain.tera_type = "Fire"
        self.assertFalse(champions_battle([plain], [mk("D")]).can_terastallize(plain))     # nem sem Mega: o Tera está desligado

    def test_a_mega_holder_never_terastallizes_even_if_both_exist(self):
        both = Rules("hibrido", terastallization=True, mega_evolution=True)
        a, other = M("A"), mk("O")
        a.tera_type = other.tera_type = "Fire"
        b = battle([a, other], [mk("D1"), mk("D2")], active=2)
        b.rules = both
        self.assertFalse(b.can_terastallize(a))
        self.assertTrue(b.can_terastallize(other))
        b.mega_evolve(a)                                   # mesmo depois: no Showdown ele continua sem Tera
        self.assertFalse(b.can_terastallize(a))


class TestMegaData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with catalog.using_ruleset("champions"):
            cls.dex = catalog.load_json("pokedex")
            cls.items = catalog.load_json("items")

    def test_mega_absol_z_from_the_catalog(self):
        mega = mega_forme_for("Absol", "Absolite Z", self.dex, self.items)
        self.assertEqual((mega.species, mega.stone, mega.types, mega.ability), ("Absol-Mega-Z", "absolitez", ("Dark", "Ghost"), "sharpness"))
        self.assertEqual(mega.base_stats, MEGA_BASE)
        self.assertGreater(mega.weight, 0)

    def test_stone_must_match_the_species(self):
        self.assertIsNone(mega_forme_for("Garchomp", "absolitez", self.dex, self.items))
        self.assertIsNone(mega_forme_for("Absol", "leftovers", self.dex, self.items))
        self.assertIsNone(mega_forme_for("Absol", "", self.dex, self.items))
        self.assertIsNone(mega_forme_for("Absol", None, self.dex, self.items))

    def test_shared_stone_maps_by_species_name(self):
        male = mega_forme_for("Meowstic", "meowsticite", self.dex, self.items)
        female = mega_forme_for("Meowstic-F", "meowsticite", self.dex, self.items)
        self.assertEqual((male.species, female.species), ("Meowstic-M-Mega", "Meowstic-F-Mega"))

    def test_attach_mega(self):
        p = mk("Absol", types=("Dark",), item="Absolite Z")
        self.assertIsNotNone(attach_mega(p, self.dex, self.items))
        self.assertEqual(p.mega.species, "Absol-Mega-Z")
        q = mk("Absol", types=("Dark",), item="leftovers")
        self.assertIsNone(attach_mega(q, self.dex, self.items))

    def test_every_legal_mega_of_the_regulation_resolves(self):
        with catalog.using_ruleset("champions"):
            reg = catalog.load_regulation()                      # a regulação mais recente (M-D)
        for mega_id in reg["megas"]:
            entry = self.dex[mega_id]
            base = entry["changesFrom"]
            stone = entry["requiredItem"]
            forme = mega_forme_for(base, stone, self.dex, self.items)
            self.assertIsNotNone(forme, mega_id)
            self.assertEqual(forme.species, entry["name"])
            self.assertTrue(forme.ability, mega_id)


class TestMegaEvolve(unittest.TestCase):
    def test_effects(self):
        a = M(spe=50)
        a.hp = 150                                              # 50 de dano já sofrido
        old_max = a.max_hp
        b = champions_battle([a], [mk("D")])
        self.assertTrue(b.mega_evolve(a))
        expected = compute_stats(MEGA_BASE, None, None, "Hardy", a.level)
        self.assertEqual(a.species, "Absol-Mega")
        self.assertEqual((a.types, a.base_types), (["Dark", "Ghost"], ["Dark", "Ghost"]))
        self.assertEqual(a.weight, 490)
        self.assertEqual({k: a.stats[k] for k in ("atk", "def", "spa", "spd", "spe")},
                         {k: expected[k] for k in ("atk", "def", "spa", "spd", "spe")})
        self.assertEqual(a.max_hp, expected["hp"])
        self.assertEqual(a.hp, max(1, expected["hp"] - (old_max - 150)))     # mantém o dano sofrido, não a proporção
        self.assertEqual(a.ability, "sharpness")
        self.assertTrue(a.mega_evolved and a.side.mega_used)
        self.assertEqual(a.base_stats, MEGA_BASE)

    def test_new_ability_starts_right_away(self):
        a = M(mega_ability="intimidate")
        foe = mk("Foe")
        b = champions_battle([a], [foe])
        b.mega_evolve(a)
        self.assertEqual(foe.boosts["atk"], -1)                 # Intimidate da Mega entrou em vigor

    def test_fires_the_mega_event_and_logs(self):
        a = M()
        b = champions_battle([a], [mk("D")])
        b.mega_evolve(a)
        self.assertTrue(any("Mega Evolução" in line for line in b.logs))

    def test_only_once_per_side_and_battle(self):
        a, a2 = M("A", "stonea"), M("B", "stoneb")
        foe, foe2 = M("F", "stonef"), mk("G")
        b = champions_battle([a, a2], [foe, foe2], active=2)
        self.assertTrue(b.mega_evolve(a))
        self.assertFalse(b.can_mega_evolve(a2))                 # o lado já usou
        self.assertFalse(b.mega_evolve(a2))
        self.assertFalse(b.mega_evolve(a))                      # nem o mesmo Pokémon de novo
        self.assertTrue(b.can_mega_evolve(foe))                 # o outro lado tem a sua

    def test_needs_the_matching_stone_and_blocks_other_cases(self):
        a = M()
        b = champions_battle([a], [mk("D")])
        b.set_item(a, "leftovers")
        self.assertFalse(b.can_mega_evolve(a))                  # item trocado/tirado: sem Mega
        self.assertFalse(champions_battle([mk("Plain")], [mk("D")]).can_mega_evolve(mk("Plain")))
        fainted = M()
        fainted.fainted = True
        self.assertFalse(champions_battle([fainted], [mk("D")]).can_mega_evolve(fainted))

    def test_klutz_embargo_and_magic_room_do_not_stop_the_mega(self):
        a = M(ability="klutz")
        b = champions_battle([a], [mk("D")])
        self.assertTrue(b.ignoring_item(a))
        self.assertFalse(b.has_item(a, "absolitez"))
        self.assertTrue(b.can_mega_evolve(a))
        c = M()
        d = champions_battle([c], [mk("D")])
        c.volatiles["embargo"] = {}
        d.pseudo_weather["magicroom"] = {}
        self.assertTrue(d.can_mega_evolve(c))

    def test_stone_cannot_be_taken_from_its_species(self):
        a = M()
        b = champions_battle([a], [mk("Thief")])
        self.assertFalse(b.item_removable(a))
        self.assertFalse(b.can_take_item(a, b.sides[1].active[0]))
        self.assertEqual(b.steal_item(a, b.sides[1].active[0]), "")
        self.assertEqual(a.item, "absolitez")
        b.mega_evolve(a)
        self.assertFalse(b.can_take_item(a))                    # nem depois de evoluir (como o onTakeItem do Showdown)

    def test_mega_is_permanent_after_switching_out_and_fainting(self):
        a, r = M(), mk("Reserve")
        b = champions_battle([a, r], [mk("D")])
        b.mega_evolve(a)
        b.switch_out(a, replacement=r)
        b.switch_out(r, replacement=a)
        self.assertEqual((a.species, a.types, a.ability), ("Absol-Mega", ["Dark", "Ghost"], "sharpness"))
        self.assertTrue(a.mega_evolved)
        a.hp, a.fainted = 0, True                               # desmaiou: a forma Mega continua
        self.assertEqual(a.species, "Absol-Mega")
        self.assertEqual(a.base_stats, MEGA_BASE)

    def test_recalc_stats_hp_modes(self):
        p = mk("X", hp=200)
        p.hp = 150
        p.recalc_stats({"hp": 100, "atk": 100, "def": 100, "spa": 100, "spd": 100, "spe": 100}, hp=True, hp_mode="difference")
        new_max = compute_stats({"hp": 100, "atk": 100, "def": 100, "spa": 100, "spd": 100, "spe": 100}, None, None, "Hardy", 50)["hp"]
        self.assertEqual((p.max_hp, p.hp), (new_max, new_max - 50))
        q = mk("Y", hp=200)
        q.hp = 150
        q.recalc_stats({"hp": 100, "atk": 100, "def": 100, "spa": 100, "spd": 100, "spe": 100}, hp=True)      # proporcional
        self.assertEqual(q.hp, max(1, 150 * new_max // 200))


class TestMegaInTheTurn(unittest.TestCase):
    def test_mega_happens_before_the_move_and_uses_mega_stats(self):
        def damage(mega):
            a = M(spe=50)
            foe = mk("Foe", spe=10)
            b = champions_battle([a], [foe])
            before = foe.hp
            run_turn(b, [Action("move", a, move=a.moves[0], target=foe, mega=mega),
                         Action("move", foe, move=hit("Wait", bp=0), target=a)])
            return before - foe.hp, a
        plain, _ = damage(False)
        boosted, a = damage(True)
        self.assertGreater(boosted, plain)                      # a Mega (Atk 154 de base) bate mais forte no mesmo turno
        self.assertTrue(a.mega_evolved)

    def test_gen9_move_order_is_not_recalculated_after_the_mega(self):
        a = M(spe=50)                                           # mais lento antes da Mega (150 de Speed base depois)
        foe = mk("Foe", spe=100)
        b = champions_battle([a], [foe])
        mine, theirs = hit("Mine"), hit("Theirs")
        run_turn(b, [Action("move", a, move=mine, target=foe, mega=True), Action("move", foe, move=theirs, target=a)])
        self.assertEqual(b.turn_moves, ["theirs", "mine"])      # a fila já estava montada com a Speed antiga

    def test_two_megas_in_the_same_turn_go_by_speed_and_trick_room_reverses(self):
        def order(trick_room):
            a, foe = M("Fast", "stonea", spe=120), M("Slow", "stoneb", spe=80)
            b = champions_battle([a], [foe])
            if trick_room:
                b.pseudo_weather["trickroom"] = {}
            run_turn(b, [Action("move", a, move=a.moves[0], target=foe, mega=True),
                         Action("move", foe, move=foe.moves[0], target=a, mega=True)])
            return [line for line in b.logs if "Mega Evolução" in line]
        self.assertTrue(order(False)[0].startswith("Fast"))
        self.assertTrue(order(True)[0].startswith("Slow"))

    def test_second_request_on_the_same_side_is_ignored(self):
        a, a2 = M("A", "stonea", spe=120), M("B", "stoneb", spe=100)
        foes = [mk("F1"), mk("F2")]
        b = champions_battle([a, a2], foes, active=2)
        run_turn(b, [Action("move", a, move=a.moves[0], target=foes[0], mega=True),
                     Action("move", a2, move=a2.moves[0], target=foes[0], mega=True),
                     Action("move", foes[0], move=hit("X"), target=a), Action("move", foes[1], move=hit("Y"), target=a)])
        self.assertEqual((a.mega_evolved, a2.mega_evolved), (True, False))

    def test_a_fainted_or_switched_out_pokemon_does_not_evolve(self):
        a, r = M(), mk("R")
        foe = mk("Foe")
        b = champions_battle([a, r], [foe])
        run_turn(b, [Action("switch", a, switch_to=r), Action("move", foe, move=hit("X"), target=r)])
        self.assertFalse(a.mega_evolved)


class TestMegaActions(unittest.TestCase):
    def test_every_move_gets_a_mega_variant(self):
        a = M()
        b = champions_battle([a], [mk("D")])
        options = legal_actions(b, a)
        self.assertEqual(sum(1 for o in options if o.kind == "move" and o.mega), sum(1 for o in options if o.kind == "move" and not o.mega))
        self.assertFalse(any(o.terastallize for o in options))

    def test_mega_actions_can_be_excluded(self):
        a = M()
        b = champions_battle([a], [mk("D")])
        self.assertFalse(any(o.mega for o in legal_actions(b, a, include_mega=False)))
        self.assertFalse(any(o.mega for o in legal_actions(b, a, mega_taken=True)))
        self.assertFalse(any(o.mega for o in legal_actions(battle([a], [mk("D")]), a)))       # jogo base: sem Mega
        b.mega_evolve(a)
        self.assertFalse(any(o.mega for o in legal_actions(b, a)))

    def test_mega_shares_the_special_bit_with_tera_in_the_action_space(self):
        a = M()
        b = champions_battle([a], [mk("D")])
        plain = next(o for o in legal_actions(b, a) if o.kind == "move" and not o.mega)
        mega = next(o for o in legal_actions(b, a) if o.kind == "move" and o.mega)
        self.assertEqual(encode_action(b, a, mega), encode_action(b, a, plain) + 1)
        mask, by_index = legal_mask(b, a)
        self.assertEqual(sum(mask), len(by_index))
        self.assertTrue(by_index[encode_action(b, a, mega)].mega)
        mask2, _ = legal_mask(b, a, include_mega=False)
        self.assertLess(sum(mask2), sum(mask))
        mask3, _ = legal_mask(b, a, mega_taken=True)
        self.assertEqual(mask2, mask3)


class TestMegaObservation(unittest.TestCase):
    def values(self, b, p, side=0):
        return dict(zip(feature_names(), observe(b, side, p)))

    def test_flags_follow_the_mega_state(self):
        a, foe = M(), M("Foe", "stonef")
        b = champions_battle([a], [foe])
        v = self.values(b, a)
        self.assertEqual((v["ativo.mega_pedra"], v["ativo.mega_evoluido"]), (1.0, 0.0))
        self.assertEqual((v["adv0.mega_pedra"], v["mega_disponivel.meu"], v["mega_disponivel.adv"]), (1.0, 1.0, 1.0))
        self.assertEqual((v["tera_disponivel.meu"], v["tera_disponivel.adv"]), (0.0, 0.0))        # Champions: sem Tera
        b.mega_evolve(a)
        v = self.values(b, a)
        self.assertEqual((v["ativo.mega_pedra"], v["ativo.mega_evoluido"]), (0.0, 1.0))
        self.assertEqual((v["mega_disponivel.meu"], v["mega_disponivel.adv"]), (0.0, 1.0))
        self.assertEqual(self.values(b, foe, side=1)["adv0.mega_evoluido"], 1.0)

    def test_gen9_has_tera_flags_on_and_mega_flags_off(self):
        a = mk("A")
        a.tera_type = "Fire"
        b = battle([a], [mk("D")])
        v = self.values(b, a)
        self.assertEqual((v["tera_disponivel.meu"], v["mega_disponivel.meu"]), (1.0, 0.0))


class TestMegaPolicies(unittest.TestCase):
    def test_heuristic_evolves_with_the_chosen_move(self):
        a = M()
        foe = mk("Foe")
        b = champions_battle([a], [foe])
        choice = HeuristicPolicy().choose_for(b, a, legal_actions(b, a))
        self.assertTrue(choice.mega)
        b.mega_evolve(a)
        self.assertFalse(HeuristicPolicy().choose_for(b, a, legal_actions(b, a)).mega)

    def test_only_one_ally_picks_the_mega_in_doubles(self):
        a, a2 = M("A", "stonea"), M("B", "stoneb")
        b = champions_battle([a, a2], [mk("F1"), mk("F2")], active=2)
        for policy in (HeuristicPolicy(), RandomPolicy(random.Random(1), tera_chance=1.0, switch_chance=0.0)):
            actions = policy.choose_actions(b, 0)
            self.assertEqual(len(actions), 2)
            self.assertEqual(sum(1 for x in actions if x.mega), 1, policy.name)

    def test_random_actions_respect_the_one_mega_rule(self):
        a, a2 = M("A", "stonea"), M("B", "stoneb")
        b = champions_battle([a, a2], [mk("F1"), mk("F2")], active=2)
        for seed in range(20):
            actions = random_actions(b, random.Random(seed), tera_chance=1.0, switch_chance=0.0)
            self.assertLessEqual(sum(1 for x in actions if x.mega), 1)


class TestMegaBattles(unittest.TestCase):
    def test_random_doubles_battles_with_megas_finish_without_errors(self):
        for seed in range(6):
            rng = random.Random(seed)
            team1 = [M(f"A{i}", f"stone{i}a", spe=60 + 10 * i) for i in range(3)]
            team2 = [M(f"B{i}", f"stone{i}b", spe=65 + 10 * i) for i in range(3)]
            b = champions_battle(team1, team2, rng=rng, active=2)
            for _ in range(60):
                result = run_turn(b, random_actions(b, rng, tera_chance=0.6))
                for si, slot in result.needs_switch:
                    options = b.available_switches(b.sides[si])
                    if options:
                        b.replace_fainted(b.sides[si], slot, rng.choice(options))
                if result.winner is not None:
                    break
            for side in b.sides:
                evolved = [p for p in side.team if p.mega_evolved]
                self.assertLessEqual(len(evolved), 1, seed)
                self.assertEqual(side.mega_used, bool(evolved), seed)


if __name__ == "__main__":
    unittest.main()
