"""Fumaça do motor: batalhas completas com times gerados e política aleatória."""
import unittest

import vgc_ai.engine.abilities  # noqa: F401
from vgc_ai.engine import catalog
from vgc_ai.engine.simulate import play_random_battle
from vgc_ai.engine.teams import TeamGenerator


@unittest.skipUnless(catalog.CATALOG_DIR.exists(), "catálogo ausente")
class TestRandomBattles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.generator = TeamGenerator()
        cls.moves = catalog.load_moves()

    def play(self, seed, active):
        return play_random_battle(seed, active_count=active, moves=self.moves, items={},
                                  generator=self.generator)

    def test_singles_battles_finish_without_errors(self):
        for seed in range(6):
            out = self.play(seed, 1)
            self.assertTrue(out.finished, seed)
            self.assertIn(out.winner, (0, 1, -1))

    def test_doubles_battles_finish_without_errors(self):
        for seed in range(100, 106):
            out = self.play(seed, 2)
            self.assertTrue(out.finished, seed)

    def test_same_seed_same_outcome(self):
        a, b = self.play(42, 2), self.play(42, 2)
        self.assertEqual((a.turns, a.winner), (b.turns, b.winner))


if __name__ == "__main__":
    unittest.main()
