"""Gerador de times pelo catálogo: legalidade, determinismo e fumaça de batalha."""
import random
import unittest

import vgc_ai.engine.abilities  # noqa: F401
from vgc_ai.engine import catalog
from vgc_ai.engine.move import Move
from vgc_ai.engine.registry import ABILITIES, ITEMS, to_id
from vgc_ai.engine.stats import compute_stats
from vgc_ai.engine.teams import TYPES, TeamGenerator, random_evs


def mv(name, cat="Physical", bp=50):
    return Move(id=to_id(name), name=name, type="Normal", category=cat, base_power=bp, flags={})


MOVES = {m.id: m for m in (mv("Tackle"), mv("Scratch"), mv("Growl", "Status", 0), mv("Slam", bp=80),
                           mv("Swords Dance", "Status", 0), mv("Hyper Beam", "Special", 150),
                           mv("Gen8Only"), mv("Pending Move"))}

DEX = {
    "baby": {"name": "Baby", "types": ["Normal"], "baseStats": dict(hp=40, atk=40, **{"def": 40}, spa=40, spd=40, spe=40),
             "abilities": {"0": "Pressure"}, "weightkg": 5, "evos": ["Mid"]},
    "mid": {"name": "Mid", "types": ["Normal"], "baseStats": dict(hp=60, atk=60, **{"def": 60}, spa=60, spd=60, spe=60),
            "abilities": {"0": "Intimidate", "H": "Not A Real Ability"}, "weightkg": 20, "prevo": "Baby", "evos": ["Big"]},
    "big": {"name": "Big", "types": ["Normal", "Fire"], "baseStats": dict(hp=80, atk=100, **{"def": 80}, spa=60, spd=80, spe=70),
            "abilities": {"0": "Blaze", "S": "Intimidate"}, "weightkg": 100.5, "prevo": "Mid"},
    "legend": {"name": "Legend", "types": ["Psychic"], "baseStats": dict(hp=100, atk=100, **{"def": 100}, spa=100, spd=100, spe=100),
               "abilities": {"0": "Pressure"}, "weightkg": 50, "tags": ["Restricted Legendary"]},
    "cosmetic": {"name": "Cosmetic", "color": "Red"},
    "ghost": {"name": "Ghost-Battle", "types": ["Ghost"], "baseStats": dict(hp=50, atk=50, **{"def": 50}, spa=50, spd=50, spe=50),
              "abilities": {"0": "Pressure"}, "weightkg": 1, "battleOnly": "Ghost"},
    "wellspringmon": {"name": "Wellspringmon", "baseSpecies": "Big", "types": ["Water"],
                      "baseStats": dict(hp=80, atk=120, **{"def": 84}, spa=60, spd=96, spe=110),
                      "abilities": {"0": "Water Absorb"}, "weightkg": 39.8, "requiredItem": "Wellspring Mask"},
    "silly": {"name": "Silly", "types": ["Normal"], "baseStats": dict(hp=50, atk=50, **{"def": 50}, spa=50, spd=50, spe=50),
              "abilities": {"0": "Pressure"}, "weightkg": 2, "requiredItem": "Silvally Memory Nope"},
}
LEARN = {
    "baby": {"learnset": {"tackle": ["9L1"], "growl": ["9L1"], "gen8only": ["8M"], "pendingmove": ["9M"]}},
    "mid": {"learnset": {"scratch": ["9L5"]}},
    "big": {"learnset": {"slam": ["9M"], "swordsdance": ["9M", "8M"], "hyperbeam": ["9M"]}},
    "legend": {"learnset": {"tackle": ["9L1"]}},
    "wellspringmon": {"learnset": {"tackle": ["9L1"]}},
    "silly": {"learnset": {"tackle": ["9L1"]}},
}


def gen(seed=1, **kw):
    kw.setdefault("include_nfe", False)
    return TeamGenerator(random.Random(seed), pokedex=DEX, learnsets=LEARN, moves=MOVES,
                         unsupported_moves={"pendingmove"}, **kw)


class TestPool(unittest.TestCase):
    def test_pool_filters(self):
        g = gen()
        self.assertEqual(sorted(g.pool), ["big", "wellspringmon"])      # sem NFE, banido, cosmético, battleOnly, item inexistente

    def test_include_nfe_and_banned_overrides(self):
        g = gen(include_nfe=True, banned_tags=(), banned_ids=("Mid",))
        self.assertEqual(sorted(g.pool), ["baby", "big", "legend", "wellspringmon"])

    def test_learnset_inherits_prevos_gen9_only_and_skips_unsupported(self):
        g = gen()
        self.assertEqual(g.legal_moves("big"),
                         ["growl", "hyperbeam", "scratch", "slam", "swordsdance", "tackle"])
        self.assertNotIn("gen8only", g.legal_moves("big"))
        self.assertNotIn("pendingmove", g.legal_moves("big"))

    def test_forme_without_own_learnset_uses_base(self):
        d = dict(DEX)
        d["bigformex"] = dict(DEX["big"], name="Big-X", baseSpecies="Big", forme="X")
        g = TeamGenerator(random.Random(1), pokedex=d, learnsets=LEARN, moves=MOVES, include_nfe=False)
        self.assertIn("bigformex", g.pool)


class TestPokemon(unittest.TestCase):
    def test_builds_a_legal_pokemon(self):
        g = gen()
        p = g.pokemon("big")
        self.assertEqual((p.name, p.species, p.level, p.types), ("Big", "Big", 50, ["Normal", "Fire"]))
        self.assertEqual(p.weight, 1005)
        self.assertIn(p.ability, ("blaze",))                            # 'S' fora; só implementadas
        self.assertEqual(len(p.moves), 4)
        self.assertEqual(len({m.id for m in p.moves}), 4)
        self.assertIn(p.tera_type, TYPES)
        self.assertIn(p.item, ITEMS)
        self.assertEqual(p.stats, compute_stats(p.base_stats, p.ivs, p.evs, p.nature, 50))
        self.assertTrue(all(v == 31 for v in p.ivs.values()))

    def test_evs_follow_the_project_pattern(self):
        rng = random.Random(3)
        for _ in range(50):
            evs = random_evs(rng)
            self.assertEqual(sum(evs.values()), 510)
            self.assertEqual(sorted(evs.values(), reverse=True)[:2], [252, 252])
            self.assertTrue(all(0 <= v <= 252 for v in evs.values()))

    def test_required_item_is_given(self):
        p = gen().pokemon("wellspringmon")
        self.assertEqual(p.item, "wellspringmask")

    def test_item_not_bound_to_species_in_the_random_pool(self):
        g = gen(seed=5)
        names = {to_id(n) for n in g._item_pool(set())}
        for bound in ("adamantorb", "lightball", "souldew", "wellspringmask", "boosterenergy", "rustedsword"):
            self.assertNotIn(bound, names)
        self.assertIn("leftovers", names)

    def test_status_only_picks_get_an_attack(self):
        status_only = {k: v for k, v in MOVES.items()}
        learn = {"big": {"learnset": {"growl": ["9L1"], "swordsdance": ["9L1"], "slam": ["9L1"], "tackle": ["9L1"],
                                       "scratch": ["9L1"]}}}
        dex = {"big": DEX["big"]}
        for seed in range(30):
            g = TeamGenerator(random.Random(seed), pokedex=dex, learnsets=learn, moves=status_only)
            p = g.pokemon("big")
            self.assertTrue(any(m.category != "Status" for m in p.moves))

    def test_fewer_than_four_legal_moves_is_fine(self):
        learn = {"big": {"learnset": {"tackle": ["9L1"], "growl": ["9L1"]}}}
        g = TeamGenerator(random.Random(1), pokedex={"big": DEX["big"]}, learnsets=learn, moves=MOVES)
        self.assertEqual(len(g.pokemon("big").moves), 2)

    def test_deterministic_with_same_seed(self):
        a, b = gen(7).pokemon("big"), gen(7).pokemon("big")
        self.assertEqual((a.ability, a.item, a.nature, a.tera_type, a.evs, [m.id for m in a.moves]),
                         (b.ability, b.item, b.nature, b.tera_type, b.evs, [m.id for m in b.moves]))


class TestTeam(unittest.TestCase):
    def test_no_repeated_species_or_items(self):
        d = {f"s{i}": dict(DEX["big"], name=f"S{i}", num=i) for i in range(10)}
        learn = {k: LEARN["big"] for k in d}
        g = TeamGenerator(random.Random(2), pokedex=d, learnsets=learn, moves=MOVES)
        t = g.team(6)
        self.assertEqual(len({p.name for p in t}), 6)
        self.assertEqual(len({p.item for p in t}), 6)

    def test_too_small_pool_raises(self):
        with self.assertRaises(RuntimeError):
            gen().team(6)


@unittest.skipUnless(catalog.CATALOG_DIR.exists(), "catálogo ausente")
class TestRealCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = TeamGenerator(random.Random(11))

    def test_pool_is_large_and_clean(self):
        self.assertGreater(len(self.g.pool), 400)
        for sid in self.g.pool:
            e = self.g.pokedex[sid]
            self.assertNotIn("Restricted Legendary", e.get("tags", []))
            self.assertNotIn("Mythical", e.get("tags", []))
            self.assertFalse(e.get("evos"))

    def test_generated_teams_are_legal(self):
        for seed in range(60):
            g = TeamGenerator(random.Random(seed)) if seed == 0 else self.g
            team = g.team(6)
            self.assertEqual(len({p.species for p in team}), 6)
            self.assertEqual(len({p.item for p in team}), 6)
            for p in team:
                sid = to_id(p.species)
                entry = g.pokedex[sid]
                self.assertIn(p.ability, {to_id(n) for n in entry["abilities"].values()})
                self.assertGreaterEqual(len(p.moves), 1)
                self.assertLessEqual(len(p.moves), 4)
                legal = set(g.legal_moves(sid))
                self.assertTrue(all(m.id in legal for m in p.moves), p.name)
                self.assertIn(p.item, ITEMS)
                self.assertTrue(all(v > 0 for v in p.stats.values()))
                self.assertEqual(p.stats, compute_stats(p.base_stats, p.ivs, p.evs, p.nature, 50))
                req = g._required_items(entry)
                if req:
                    self.assertIn(p.item, req)

    def test_only_implemented_abilities_when_possible(self):
        picked = [g_p.ability for g_p in (self.g.pokemon() for _ in range(300))]
        share = sum(1 for a in picked if a in ABILITIES) / len(picked)
        self.assertGreater(share, 0.9)


if __name__ == "__main__":
    unittest.main()
